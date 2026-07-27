"""B21.3.2 — economic parity between replay and runtime.

B21.3.1 established lifecycle parity only and declared
``economic_parity_established=false``.  Parity of *arithmetic* is now
structural: the replay drives the runtime's own ``EconomicLedger`` and the
runtime's own ``PortfolioRiskAnalytics.size``, so fee, funding, slippage and
P&L cannot diverge by construction.  What these tests verify is that the
structural claim actually holds, that the exchange-side model (quantisation,
minimum notional, leverage brackets, partial fills) is enforced, and that the
resulting economics are computed the way the reported metrics claim.
"""
from __future__ import annotations

import math
import unittest

from b21_3bot.replay import (
    CostModel, EconomicReplay, ExchangeFilters, LifecycleReplay)
from b21_3bot.risk_analytics import PortfolioRiskAnalytics
from b21_3bot.telemetry import EconomicLedger, OpenTrade

SLOT = 20_500 * 86_400_000 + 64 * 900_000
M15 = 900_000
HOUR = 3_600_000


class _Plan:
    def __init__(self, symbol, side, *, level=3, leverage=4):
        self.symbol = symbol
        self.side = side
        self.leverage_level = level
        self.leverage = leverage


def replay(**kwargs) -> EconomicReplay:
    return EconomicReplay(symbols=("BTCUSDT", "ETHUSDT"), **kwargs)


class SharedAccountingTests(unittest.TestCase):
    def test_replay_uses_the_runtime_ledger_type(self):
        engine = replay()
        self.assertIsInstance(engine.ledger, EconomicLedger)
        self.assertIsInstance(engine.analytics, PortfolioRiskAnalytics)

    def test_net_pnl_matches_the_runtime_ledger_arithmetic(self):
        """Same fills through the ledger must give the same net P&L."""
        engine = replay()
        opened = engine.open_economic(
            _Plan("BTCUSDT", "LONG"), price=100.0, volatility=0.004,
            quote_volume=50_000_000.0, slot_ms=SLOT)
        self.assertIsNotNone(opened)
        trade = opened["trade"]
        engine.close_economic(
            "BTCUSDT", price=104.0, slot_ms=SLOT + 4 * HOUR,
            exit_reason="EXIT_MAX_HORIZON")
        closed = engine.ledger.closed[-1]

        # independent recomputation through a fresh runtime ledger
        mirror = EconomicLedger()
        mirror_trade = OpenTrade(**{
            **trade.__dict__, "fees": trade.fees, "slippage": trade.slippage})
        mirror.open_trade(mirror_trade)
        exit_notional = trade.quantity * 104.0
        mirror_closed = mirror.close_trade(
            "BTCUSDT", exit_time_ms=SLOT + 4 * HOUR, exit_price=104.0,
            exit_regime="REPLAY", exit_reason="EXIT_MAX_HORIZON",
            fees=trade.fees + engine.costs.fee(exit_notional),
            funding=engine.costs.funding(exit_notional, 4 * HOUR),
            slippage=trade.slippage + engine.costs.slippage(exit_notional))
        self.assertAlmostEqual(
            closed.net_pnl, mirror_closed.net_pnl, places=12)
        self.assertAlmostEqual(
            closed.gross_pnl, mirror_closed.gross_pnl, places=12)
        self.assertAlmostEqual(closed.fees, mirror_closed.fees, places=12)
        self.assertAlmostEqual(
            closed.funding, mirror_closed.funding, places=12)
        self.assertAlmostEqual(
            closed.slippage, mirror_closed.slippage, places=12)

    def test_costs_reduce_net_below_gross(self):
        engine = replay()
        engine.open_economic(
            _Plan("BTCUSDT", "LONG"), price=100.0, volatility=0.004,
            quote_volume=50_000_000.0, slot_ms=SLOT)
        engine.close_economic(
            "BTCUSDT", price=101.0, slot_ms=SLOT + 2 * HOUR,
            exit_reason="EXIT_MAX_HORIZON")
        closed = engine.ledger.closed[-1]
        self.assertLess(closed.net_pnl, closed.gross_pnl)
        self.assertGreater(closed.fees, 0.0)
        self.assertGreater(closed.slippage, 0.0)
        self.assertGreater(closed.funding, 0.0)

    def test_short_side_pnl_has_the_correct_sign(self):
        engine = replay()
        engine.open_economic(
            _Plan("BTCUSDT", "SHORT"), price=100.0, volatility=0.004,
            quote_volume=50_000_000.0, slot_ms=SLOT)
        engine.close_economic(
            "BTCUSDT", price=96.0, slot_ms=SLOT + 2 * HOUR,
            exit_reason="EXIT_MAX_HORIZON")
        closed = engine.ledger.closed[-1]
        self.assertGreater(
            closed.gross_pnl, 0.0,
            "a SHORT that falls must be a gross profit")


class ExchangeConstraintTests(unittest.TestCase):
    def test_quantity_is_quantised_to_the_step(self):
        engine = replay(filters=ExchangeFilters(step_size=0.01))
        opened = engine.open_economic(
            _Plan("BTCUSDT", "LONG"), price=100.0, volatility=0.004,
            quote_volume=50_000_000.0, slot_ms=SLOT)
        quantity = opened["trade"].quantity
        self.assertAlmostEqual(
            quantity, round(quantity / 0.01) * 0.01, places=9)

    def test_below_minimum_notional_is_rejected_not_traded(self):
        engine = replay(
            filters=ExchangeFilters(minimum_notional=10_000_000.0))
        opened = engine.open_economic(
            _Plan("BTCUSDT", "LONG"), price=100.0, volatility=0.004,
            quote_volume=50_000_000.0, slot_ms=SLOT)
        self.assertIsNone(opened)
        self.assertEqual(engine.ledger.open, {})
        self.assertEqual(
            engine.rejected[-1]["reason"], "BELOW_MIN_NOTIONAL")

    def test_leverage_bracket_caps_the_applied_leverage(self):
        engine = replay(filters=ExchangeFilters(maximum_leverage=2))
        opened = engine.open_economic(
            _Plan("BTCUSDT", "LONG", level=5, leverage=6), price=100.0,
            volatility=0.004, quote_volume=50_000_000.0, slot_ms=SLOT)
        self.assertEqual(opened["trade"].leverage, 2)
        self.assertAlmostEqual(
            opened["trade"].initial_margin_usdt,
            opened["notional"] / 2, places=9)

    def test_partial_fill_reduces_the_position_and_is_flagged(self):
        engine = replay(partial_fill_fraction=0.4)
        opened = engine.open_economic(
            _Plan("BTCUSDT", "LONG"), price=100.0, volatility=0.004,
            quote_volume=50_000_000.0, slot_ms=SLOT)
        self.assertTrue(opened["partial"])
        self.assertLess(
            opened["trade"].quantity, opened["sizing"]["quantity"])

    def test_liquidity_cap_limits_the_notional(self):
        big = replay()
        small = replay()
        rich = big.open_economic(
            _Plan("BTCUSDT", "LONG"), price=100.0, volatility=0.004,
            quote_volume=500_000_000.0, slot_ms=SLOT)
        thin = small.open_economic(
            _Plan("BTCUSDT", "LONG"), price=100.0, volatility=0.004,
            quote_volume=100_000.0, slot_ms=SLOT)
        self.assertIsNotNone(rich)
        if thin is not None:
            self.assertLess(thin["notional"], rich["notional"])
        else:
            self.assertTrue(small.rejected)

    def test_level_zero_never_opens(self):
        engine = replay()
        self.assertIsNone(
            engine.open_economic(
                _Plan("BTCUSDT", "LONG", level=0, leverage=1), price=100.0,
                volatility=0.004, quote_volume=50_000_000.0, slot_ms=SLOT))


class ReportedMetricsTests(unittest.TestCase):
    def _two_trades(self, engine, first_exit, second_exit):
        engine.open_economic(
            _Plan("BTCUSDT", "LONG"), price=100.0, volatility=0.004,
            quote_volume=50_000_000.0, slot_ms=SLOT)
        engine.close_economic(
            "BTCUSDT", price=first_exit, slot_ms=SLOT + 2 * HOUR,
            exit_reason="EXIT_MAX_HORIZON")
        engine.open_economic(
            _Plan("ETHUSDT", "LONG"), price=50.0, volatility=0.004,
            quote_volume=50_000_000.0, slot_ms=SLOT + 3 * HOUR)
        engine.close_economic(
            "ETHUSDT", price=second_exit, slot_ms=SLOT + 5 * HOUR,
            exit_reason="EXIT_MAX_HORIZON")

    def test_expectancy_profit_factor_and_drawdown_are_consistent(self):
        engine = replay()
        self._two_trades(engine, 106.0, 48.0)
        report = engine.economic_report()
        closed = engine.ledger.closed
        net = sum(row.net_pnl for row in closed)
        self.assertEqual(report["round_trips"], 2)
        self.assertAlmostEqual(report["net_pnl"], net, places=12)
        self.assertAlmostEqual(report["expectancy"], net / 2, places=12)
        wins = sum(row.net_pnl for row in closed if row.net_pnl > 0)
        losses = -sum(row.net_pnl for row in closed if row.net_pnl < 0)
        self.assertAlmostEqual(
            report["profit_factor"], wins / losses, places=12)
        self.assertGreaterEqual(report["max_drawdown_fraction"], 0.0)
        self.assertEqual(report["long_round_trips"], 2)
        self.assertEqual(report["short_round_trips"], 0)

    def test_all_losses_give_profit_factor_zero_and_negative_net(self):
        engine = replay()
        self._two_trades(engine, 97.0, 48.0)
        report = engine.economic_report()
        self.assertLess(report["net_pnl"], 0.0)
        self.assertEqual(report["profit_factor"], 0.0)
        self.assertGreater(report["max_drawdown_fraction"], 0.0)

    def test_stressed_costs_worsen_the_result(self):
        base = replay()
        stressed = replay(costs=CostModel().stressed(1.5))
        for engine in (base, stressed):
            self._two_trades(engine, 101.0, 50.5)
        self.assertLess(
            stressed.economic_report()["net_pnl"],
            base.economic_report()["net_pnl"],
            "costs x1.5 must reduce net P&L, never improve it")

    def test_parity_claim_is_asserted_with_its_basis(self):
        report = replay().economic_report()
        self.assertTrue(report["economic_parity_established"])
        self.assertIn("EconomicLedger", report["economic_parity_basis"])

    def test_lifecycle_replay_still_declares_no_economic_parity(self):
        """The lifecycle-only replay must not overclaim."""
        lifecycle = LifecycleReplay(symbols=("BTCUSDT", "ETHUSDT"))
        self.assertFalse(
            lifecycle.report()["economic_parity_established"])


class DeterminismTests(unittest.TestCase):
    def test_identical_inputs_give_identical_economics(self):
        def run():
            engine = replay()
            engine.open_economic(
                _Plan("BTCUSDT", "LONG"), price=100.0, volatility=0.004,
                quote_volume=50_000_000.0, slot_ms=SLOT)
            engine.close_economic(
                "BTCUSDT", price=103.0, slot_ms=SLOT + 3 * HOUR,
                exit_reason="EXIT_MAX_HORIZON")
            report = engine.economic_report()
            return (report["net_pnl"], report["expectancy"],
                    report["profit_factor"])

        self.assertEqual(run(), run())

    def test_no_nan_or_inf_in_reported_economics(self):
        engine = replay()
        engine.open_economic(
            _Plan("BTCUSDT", "LONG"), price=100.0, volatility=0.004,
            quote_volume=50_000_000.0, slot_ms=SLOT)
        engine.close_economic(
            "BTCUSDT", price=100.0, slot_ms=SLOT + HOUR,
            exit_reason="EXIT_MAX_HORIZON")
        report = engine.economic_report()
        for key in ("net_pnl", "expectancy", "max_drawdown_fraction",
                    "calmar", "win_rate"):
            self.assertTrue(
                math.isfinite(float(report[key])), f"{key} is not finite")


if __name__ == "__main__":
    unittest.main()
