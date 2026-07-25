from __future__ import annotations

import unittest

from b20bot.alpha import AlphaEnsemble
from b20bot.models import ProbabilisticEstimator
from b20bot.portfolio import (
    PortfolioAllocator, PortfolioRiskMonitor)
from b20bot.ranking import RankingEngine
from b20bot.regime import RegimeDetector
from b20bot.types import (
    DataQuality, Direction, FeatureSnapshot, MarketRegime,
    ProbabilisticForecast, Regime)
from tests.test_b20_alpha import snapshot


def profitable_forecast(symbol: str, decision_time=1_800_000_000_000):
    return ProbabilisticForecast(
        symbol=symbol, horizon_minutes=240,
        p_long_net=0.80, p_short_net=0.10, p_abstain=0.10,
        expected_gross_return=0.02,
        expected_fee=0.0005, expected_spread=0.0002,
        expected_slippage=0.0002, expected_funding=0.0001,
        expected_net_return=0.019,
        adverse_percentile=-0.002, expected_shortfall=0.002,
        calibrated_confidence=0.80, uncertainty=0.10,
        valid_until_ms=decision_time + 240 * 60_000,
        model_id="TEST", evidence_label="REALTIME_FORWARD")


class TestGlobalRanking(unittest.TestCase):
    def setUp(self):
        self.context = {
            "BTCUSDT": snapshot("BTCUSDT", 0),
            "ETHUSDT": snapshot("ETHUSDT", 1),
            "SOLUSDT": snapshot("SOLUSDT", 2),
            "ADAUSDT": snapshot("ADAUSDT", -1),
        }
        self.regime = MarketRegime(
            Regime.EXPANSION, 0.8, 0.1, (), 1_800_000_000_000)
        self.signals = AlphaEnsemble().evaluate_all(
            self.context, self.regime)

    def test_all_symbols_ranked_and_reasons_auditable(self):
        forecasts = {
            symbol: profitable_forecast(symbol)
            for symbol in self.context}
        rows = RankingEngine().rank(
            self.context, self.signals, forecasts, self.regime)
        self.assertEqual(
            {row.symbol for row in rows}, set(self.context))
        self.assertEqual(
            [row.rank for row in rows], list(range(1, len(rows) + 1)))
        for row in rows:
            self.assertEqual(
                set(row.engine_scores),
                {signal.engine_id for signal in self.signals[row.symbol]})
            self.assertEqual(
                row.net_edge,
                abs(row.expected_return) - row.expected_cost
                - sum(row.penalties.values()))
            self.assertIsNotNone(
                row.operate_reason if row.decision != Direction.FLAT
                else row.reject_reason)

    def test_cost_gate_blocks_visual_edge(self):
        forecasts = {
            symbol: profitable_forecast(symbol)
            for symbol in self.context}
        weak = forecasts["BTCUSDT"]
        forecasts["BTCUSDT"] = ProbabilisticForecast(
            **{**weak.to_dict(),
               "expected_gross_return": 0.0015,
               "expected_fee": 0.0005,
               "expected_spread": 0.0002,
               "expected_slippage": 0.0001,
               "expected_funding": 0.0,
               "expected_shortfall": 0.0,
               "uncertainty": 0.0})
        rows = RankingEngine(
            risk_penalty=0, uncertainty_penalty=0,
            correlation_penalty=0, liquidity_penalty=0,
            cost_safety_multiplier=2).rank(
                self.context, self.signals, forecasts, self.regime)
        btc = next(row for row in rows if row.symbol == "BTCUSDT")
        self.assertEqual(btc.decision, Direction.FLAT)
        self.assertEqual(btc.reject_reason, "EDGE_COST_SAFETY_GATE")

    def test_stale_symbol_is_ranked_but_rejected(self):
        stale = self.context["SOLUSDT"]
        self.context["SOLUSDT"] = FeatureSnapshot(
            stale.symbol, stale.decision_time_ms, stale.values,
            DataQuality.STALE, 20_000, stale.sources)
        forecasts = {
            symbol: profitable_forecast(symbol)
            for symbol in self.context}
        rows = RankingEngine().rank(
            self.context, self.signals, forecasts, self.regime)
        sol = next(row for row in rows if row.symbol == "SOLUSDT")
        self.assertEqual(sol.decision, Direction.FLAT)
        self.assertEqual(sol.reject_reason, "DATA_STALE")


class TestPortfolio(unittest.TestCase):
    def test_allocation_respects_global_limits_and_derives_leverage(self):
        context = {
            symbol: snapshot(symbol, index)
            for index, symbol in enumerate((
                "BTCUSDT", "ETHUSDT", "SOLUSDT", "ADAUSDT",
                "BNBUSDT", "LINKUSDT", "AVAXUSDT"))}
        regime = MarketRegime(
            Regime.EXPANSION, 0.8, 0.1, (), 1_800_000_000_000)
        signals = AlphaEnsemble().evaluate_all(context, regime)
        forecasts = {
            symbol: profitable_forecast(symbol)
            for symbol in context}
        rows = RankingEngine().rank(
            context, signals, forecasts, regime)
        allocator = PortfolioAllocator(
            maximum_open_risk=0.03, maximum_positions=5,
            maximum_symbol_notional=0.25)
        allocations = allocator.allocate(
            rows, context, forecasts, equity=5_000)
        self.assertLessEqual(len(allocations), 5)
        self.assertLessEqual(
            sum(row.risk_fraction for row in allocations), 0.03 + 1e-12)
        for row in allocations:
            self.assertLessEqual(row.notional, 5_000 * 0.25)
            self.assertAlmostEqual(
                row.margin * row.leverage, row.notional)
            self.assertGreaterEqual(row.leverage, 2)
            self.assertLessEqual(row.leverage, 10)
            self.assertGreater(row.stop_distance_fraction, 0)

    def test_daily_loss_and_drawdown_kill(self):
        monitor = PortfolioRiskMonitor(
            daily_loss_stop=0.05, campaign_drawdown_stop=0.10)
        monitor.initialize(5_000)
        self.assertEqual(monitor.check(4_900), (True, None))
        self.assertEqual(
            monitor.check(4_749),
            (False, "DAILY_LOSS_HARD_STOP"))

    def test_daily_loss_baseline_resets_at_utc_day_boundary(self):
        day = 1_800_000_000_000 // 86_400_000
        monitor = PortfolioRiskMonitor(
            daily_loss_stop=0.05, campaign_drawdown_stop=0.10)
        monitor.initialize(5_000, day * 86_400_000)
        self.assertEqual(
            monitor.check(4_749, day * 86_400_000 + 60_000),
            (False, "DAILY_LOSS_HARD_STOP"))
        self.assertEqual(
            monitor.check(4_749, (day + 1) * 86_400_000),
            (True, None))


if __name__ == "__main__":
    unittest.main()
