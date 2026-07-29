"""B21.3.1 — proof that the risk overlay is wired, not merely present.

In B21.3 the adaptive policy implemented loss_state, current_level,
adding_to_loser and the beta / expected-shortfall penalties, but
``FrozenChampion.evaluate`` never passed them and the runtime never supplied
the context keys they were read from.  The parameters existed and were dead.
These tests assert the values that actually arrive at the policy.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from b21_3bot.risk_analytics import PortfolioRiskAnalytics
from b21_3bot.runtime import Runtime
from b21_3bot.safety import PositionRisk
from b21_3bot.strategy import (
    AdaptiveLeveragePolicy, FrozenChampion, LossDiscipline,
    net_edge_lower_bound)
from b21_3bot.telemetry import ClosedTrade

from tests.test_b21_3_1_lifecycle_recovery import (
    SLOT_1600, histories_at, latest_for)


def closed(net_pnl: float, symbol="BTCUSDT") -> ClosedTrade:
    return ClosedTrade(
        trade_id=f"c-{net_pnl}", signal_event_id="s", decision_id="d",
        symbol=symbol, side="LONG", engine="E", entry_regime="DIRECTIONAL",
        exit_regime="DIRECTIONAL", entry_time_ms=SLOT_1600,
        exit_time_ms=SLOT_1600 + 3_600_000, duration_ms=3_600_000,
        entry_price=100.0, exit_price=99.0, quantity=0.01,
        gross_pnl=net_pnl, fees=0.0, funding=0.0, slippage=0.0,
        net_pnl=net_pnl, r_multiple=-1.0, mae=net_pnl, mfe=0.0,
        time_to_mae_ms=0, time_to_mfe_ms=0, capture_ratio=None,
        exit_reason="EXIT_STOP", opportunity_cost=0.0,
        possible_runner_lost=False, demo_anomaly=None)


class PortfolioContextTests(unittest.TestCase):
    def _runtime(self, directory) -> Runtime:
        runtime = Runtime(root=Path(directory))
        for symbol, history in histories_at(SLOT_1600).items():
            runtime.market.seed(symbol, history)
            runtime.market.latest[symbol].update(latest_for(history))
        return runtime

    def test_context_reports_measured_losses_not_defaults(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = self._runtime(directory)
            runtime.account["equity"] = 4_900.0
            runtime.day_start_equity = 5_000.0
            runtime.peak_equity = 5_200.0
            runtime.drawdown = 0.06
            runtime.ledger.closed.extend(
                [closed(5.0), closed(-1.0), closed(-2.0), closed(-3.0)])
            context = runtime._portfolio_context()
            self.assertAlmostEqual(context["drawdown"], 0.06)
            self.assertAlmostEqual(context["daily_return"], -0.02, places=6)
            self.assertEqual(context["consecutive_losses"], 3)
            self.assertLess(
                context["loss_state"], 0.0,
                "a real loss must produce a negative loss_state")

    def test_losing_open_position_is_reported_for_add_to_loser(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = self._runtime(directory)
            runtime.account["equity"] = 5_000.0
            runtime.risk.positions["BTCUSDT"] = PositionRisk(
                symbol="BTCUSDT", side="LONG", notional=100.0,
                open_risk_fraction=0.01, first_fill_ms=SLOT_1600,
                entry_price=100.0, current_price=95.0, leverage_level=3)
            runtime.risk.positions["ETHUSDT"] = PositionRisk(
                symbol="ETHUSDT", side="LONG", notional=100.0,
                open_risk_fraction=0.01, first_fill_ms=SLOT_1600,
                entry_price=100.0, current_price=105.0, leverage_level=2)
            context = runtime._portfolio_context()
            self.assertEqual(context["losing_symbols"], ["BTCUSDT"])
            self.assertEqual(context["current_level"], 3)
            self.assertEqual(sorted(context["open_levels"]), [2, 3])

    def test_drawdown_lowers_the_effective_level_end_to_end(self):
        """Loss -> lower cap -> lower level, through production functions."""
        with tempfile.TemporaryDirectory() as directory:
            runtime = self._runtime(directory)
            runtime.account["equity"] = 5_000.0
            runtime.day_start_equity = 5_000.0
            clean = runtime._portfolio_context()
            discipline = LossDiscipline()
            policy = AdaptiveLeveragePolicy()
            clean_cap = discipline.maximum_level(
                drawdown=clean["drawdown"],
                daily_return=clean["daily_return"],
                consecutive_losses=clean["consecutive_losses"])
            clean_level = policy.select(
                0.95, net_edge=0.01, net_edge_lower_bound=0.005,
                maximum_level_allowed=clean_cap["maximum_level_allowed"],
                loss_state=clean["loss_state"],
                current_level=clean["current_level"])["level"]

            runtime.drawdown = 0.07
            runtime.account["equity"] = 4_850.0
            runtime.ledger.closed.extend([closed(-1.0), closed(-2.0)])
            hurt = runtime._portfolio_context()
            hurt_cap = discipline.maximum_level(
                drawdown=hurt["drawdown"],
                daily_return=hurt["daily_return"],
                consecutive_losses=hurt["consecutive_losses"])
            hurt_level = policy.select(
                0.95, net_edge=0.01, net_edge_lower_bound=0.005,
                maximum_level_allowed=hurt_cap["maximum_level_allowed"],
                loss_state=hurt["loss_state"],
                current_level=hurt["current_level"])["level"]

            self.assertLess(
                hurt_cap["maximum_level_allowed"],
                clean_cap["maximum_level_allowed"])
            self.assertLess(hurt_level, clean_level)

    def test_losses_can_never_raise_the_level(self):
        policy = AdaptiveLeveragePolicy()
        baseline = policy.select(
            0.95, net_edge=0.01, net_edge_lower_bound=0.005)["level"]
        for drawdown, daily, streak in (
                (0.0, 0.0, 0), (0.01, -0.005, 1), (0.05, -0.02, 3),
                (0.10, -0.04, 6), (0.30, -0.10, 12)):
            cap = LossDiscipline().maximum_level(
                drawdown=drawdown, daily_return=daily,
                consecutive_losses=streak)
            level = policy.select(
                0.95, net_edge=0.01, net_edge_lower_bound=0.005,
                maximum_level_allowed=cap["maximum_level_allowed"],
                loss_state=-drawdown, current_level=None)["level"]
            self.assertLessEqual(
                level, baseline,
                "no loss configuration may exceed the clean baseline")


class SignalPathWiringTests(unittest.TestCase):
    def test_execute_signal_passes_real_risk_values_to_the_policy(self):
        """Captures the kwargs that actually reach the policy."""
        with tempfile.TemporaryDirectory() as directory:
            runtime = Runtime(root=Path(directory))
            for symbol, history in histories_at(SLOT_1600).items():
                runtime.market.seed(symbol, history)
                runtime.market.latest[symbol].update(latest_for(history))
            runtime.account["equity"] = 5_000.0
            runtime.day_start_equity = 5_000.0
            runtime.drawdown = 0.05
            runtime.ledger.closed.extend([closed(-1.0), closed(-2.0)])
            runtime.risk.positions["ETHUSDT"] = PositionRisk(
                symbol="ETHUSDT", side="LONG", notional=100.0,
                open_risk_fraction=0.01, first_fill_ms=SLOT_1600,
                entry_price=100.0, current_price=95.0, leverage_level=2)

            captured = {}
            original = runtime.champion.leverage_policy.select

            def capture(quality, **kwargs):
                captured.update(kwargs)
                return original(quality, **kwargs)

            runtime.champion.leverage_policy.select = capture

            histories = histories_at(SLOT_1600)
            decision = runtime.champion.evaluate(
                histories, runtime.market.latest, SLOT_1600,
                eligible_symbols=set(histories),
                portfolio_context=runtime._portfolio_context())
            self.assertTrue(
                decision.entry_signals,
                "fixture must produce an entry signal to exercise the path")
            self.assertIn("loss_state", captured)
            self.assertLess(
                captured["loss_state"], 0.0,
                "the champion must receive the measured loss_state")
            self.assertIsNotNone(captured["maximum_level_allowed"])
            self.assertLess(captured["maximum_level_allowed"], 5)
            self.assertIsNotNone(captured["net_edge_lower_bound"])
            self.assertEqual(captured["current_level"], 2)
            self.assertIn("adding_to_loser", captured)


class AggregateBetaTests(unittest.TestCase):
    def test_aggregate_beta_is_exposure_weighted_not_candidate_beta(self):
        analytics = PortfolioRiskAnalytics()
        histories = histories_at(SLOT_1600)
        weights = {"ETHUSDT": 0.20}
        result = analytics.evaluate(
            histories, weights, candidate_symbol="BTCUSDT",
            candidate_weight=0.20)
        self.assertIn("aggregate_beta_btc_after", result)
        self.assertTrue(result["candidate_beta_is_not_the_portfolio_beta"])
        per_symbol = result["per_symbol_beta"]
        expected = sum(
            row["weight"] * row["beta_btc"] for row in per_symbol.values())
        self.assertAlmostEqual(
            result["aggregate_beta_btc_after"], expected, places=12)
        self.assertGreaterEqual(len(per_symbol), 2)

    def test_offsetting_exposure_reduces_the_aggregate_beta(self):
        analytics = PortfolioRiskAnalytics()
        histories = histories_at(SLOT_1600)
        same_side = analytics.evaluate(
            histories, {"ETHUSDT": 0.20},
            candidate_symbol="BTCUSDT", candidate_weight=0.20)
        opposed = analytics.evaluate(
            histories, {"ETHUSDT": -0.20},
            candidate_symbol="BTCUSDT", candidate_weight=0.20)
        self.assertLess(
            abs(opposed["aggregate_beta_btc_after"]),
            abs(same_side["aggregate_beta_btc_after"]),
            "a hedged book must report a smaller aggregate factor bet")


class EdgeSafetyMarginTests(unittest.TestCase):
    def test_lower_bound_is_below_the_point_estimate(self):
        bound = net_edge_lower_bound(
            gross_edge=0.004, estimated_cost=0.0014, uncertainty=0.4)
        self.assertLess(bound, 0.004 - 0.0014)

    def test_thin_edge_over_costs_yields_a_negative_lower_bound(self):
        bound = net_edge_lower_bound(
            gross_edge=0.00145, estimated_cost=0.0014, uncertainty=0.5)
        self.assertLess(
            bound, 0.0,
            "an edge barely above modelled costs must not clear the bound")

    def test_quality_score_is_labelled_a_heuristic_index(self):
        histories = histories_at(SLOT_1600)
        champion = FrozenChampion(symbol_order=tuple(sorted(histories)))
        decision = champion.evaluate(
            histories, {s: latest_for(h) for s, h in histories.items()},
            SLOT_1600, eligible_symbols=set(histories))
        for row in decision.ranking:
            self.assertTrue(row.raw_score_not_probability)
        for signal in decision.entry_signals:
            self.assertTrue(
                signal.quality_components["raw_score_not_probability"])


if __name__ == "__main__":
    unittest.main()
