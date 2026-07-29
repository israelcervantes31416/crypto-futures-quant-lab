from __future__ import annotations

import unittest

from b20bot.alpha import AlphaEnsemble, build_engines
from b20bot.types import (
    DataQuality, FeatureSnapshot, MarketRegime, Regime)


def snapshot(symbol: str, score_offset=0.0, *,
             quality=DataQuality.GOOD) -> FeatureSnapshot:
    values = {
        "last_price": 100.0 + score_offset,
        "bid_price": 99.9, "ask_price": 100.1,
        "return_15m": 0.004 + score_offset * 0.0001,
        "return_30m": 0.006 + score_offset * 0.0001,
        "return_60m": 0.008 + score_offset * 0.0002,
        "return_120m": 0.010 + score_offset * 0.0002,
        "return_240m": 0.016 + score_offset * 0.0005,
        "return_480m": 0.024 + score_offset * 0.0005,
        "realized_volatility": 0.012, "atr": 1.0,
        "range": 0.006, "relative_volume": 1.6,
        "liquidity": 2.0, "distance_to_vwap": 0.01,
        "funding": 0.0001, "basis_premium": 0.001,
        "open_interest": 1_000_000,
        "open_interest_change": 0.03,
        "liquidations": -250_000,
        "order_flow_imbalance": 0.5,
        "microprice": 100.05, "depth": 1000,
        "buyer_seller_delta": 100, "spread": 0.002,
        "dynamic_beta": 1.1, "data_quality": 1.0,
    }
    return FeatureSnapshot(
        symbol=symbol, decision_time_ms=1_800_000_000_000,
        values=values, quality=quality, freshness_ms=0,
        sources=("TEST",), evidence_label="KNOWN_HISTORICAL_DEVELOPMENT")


class TestEightAlphaFamilies(unittest.TestCase):
    def setUp(self):
        symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "ADAUSDT"]
        self.context = {
            symbol: snapshot(symbol, index)
            for index, symbol in enumerate(symbols)}

    def test_registry_is_exact_and_homogeneous(self):
        engines = build_engines()
        self.assertEqual(len(engines), 8)
        self.assertEqual(len({engine.engine_id for engine in engines}), 8)
        expected = {
            "MOMENTUM_MULTI_HORIZON",
            "BREAKOUT_AFTER_COMPRESSION",
            "CROSS_SECTIONAL_RELATIVE_MOMENTUM",
            "REGIME_CONDITIONAL_MEAN_REVERSION",
            "FUNDING_BASIS_OPEN_INTEREST",
            "LIQUIDATION_EXPANSION",
            "ORDER_FLOW_IMBALANCE_MICROPRICE",
            "BTC_ETH_PROPAGATION",
        }
        self.assertEqual({engine.engine_id for engine in engines}, expected)
        regime = MarketRegime(
            Regime.EXPANSION, 0.8, 0.1, ("test",),
            1_800_000_000_000)
        outputs = [
            engine.evaluate(
                "SOLUSDT", self.context["SOLUSDT"], self.context, regime)
            for engine in engines]
        for output in outputs:
            self.assertEqual(output.symbol, "SOLUSDT")
            self.assertGreaterEqual(output.score, -1)
            self.assertLessEqual(output.score, 1)
            self.assertGreater(output.horizon_minutes, 0)
            self.assertIsInstance(output.data_used, tuple)
            self.assertGreaterEqual(output.uncertainty, 0)
            self.assertGreaterEqual(output.expected_cost, 0)
            self.assertEqual(
                output.data_quality, DataQuality.GOOD)
        roles = {output.engine_id: output.role for output in outputs}
        for engine_id in (
            "FUNDING_BASIS_OPEN_INTEREST", "LIQUIDATION_EXPANSION",
            "ORDER_FLOW_IMBALANCE_MICROPRICE", "BTC_ETH_PROPAGATION"):
            self.assertEqual(roles[engine_id], "SHADOW_CHALLENGER")

    def test_regime_conditioned_reversion_abstains_outside_range(self):
        engine = next(
            row for row in build_engines()
            if row.engine_id == "REGIME_CONDITIONAL_MEAN_REVERSION")
        trend = MarketRegime(
            Regime.STRONG_UPTREND, 0.8, 0.1, (), 1)
        result = engine.evaluate(
            "SOLUSDT", self.context["SOLUSDT"], self.context, trend)
        self.assertEqual(result.direction.value, "FLAT")
        self.assertEqual(
            result.abstention_reason, "RANGE_REGIME_NOT_CONFIRMED")

    def test_stale_and_gap_always_abstain(self):
        regime = MarketRegime(Regime.EXPANSION, 0.8, 0.1, (), 1)
        for quality, reason in (
            (DataQuality.STALE, "STALE_DATA"),
            (DataQuality.GAP, "DATA_GAP"),
        ):
            bad = snapshot("SOLUSDT", quality=quality)
            for engine in build_engines():
                result = engine.evaluate(
                    "SOLUSDT", bad, {**self.context, "SOLUSDT": bad},
                    regime)
                self.assertEqual(result.direction.value, "FLAT")
                self.assertEqual(result.abstention_reason, reason)

    def test_clusters_prevent_correlated_score_double_count(self):
        ensemble = AlphaEnsemble()
        regime = MarketRegime(Regime.EXPANSION, 0.8, 0.1, (), 1)
        signals = ensemble.evaluate_all(self.context, regime)["SOLUSDT"]
        score, clusters = ensemble.aggregate(signals)
        self.assertIn("TREND_PRICE", clusters)
        trend_signals = [
            row.score for row in signals
            if row.engine_id in {
                "MOMENTUM_MULTI_HORIZON",
                "BREAKOUT_AFTER_COMPRESSION"}
            and not row.abstention_reason]
        if trend_signals:
            self.assertAlmostEqual(
                clusters["TREND_PRICE"],
                sum(trend_signals) / len(trend_signals))
        ablation = ensemble.ablation(signals)
        self.assertEqual(
            set(ablation), {engine.engine_id for engine in ensemble.engines})
        self.assertGreaterEqual(score, -1)
        self.assertLessEqual(score, 1)


if __name__ == "__main__":
    unittest.main()
