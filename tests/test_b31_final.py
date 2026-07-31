"""Focal tests for the B31 final-candidate surface.

These cover the properties whose failure would have silently manufactured a winner:
contract and isolation integrity, causality of the state, the execution semantics that
forbid an instantaneous fill at the signal price, correct barrier ordering and daily flat,
the one-position book, cost monotonicity in volatility, and the acceptance arithmetic.
"""
from __future__ import annotations

import math
import unittest
from dataclasses import replace

import numpy as np

from b31final.contracts import (
    TERMINAL_STATES,
    ContractError,
    contract_hash,
    load_contract,
    source_hash,
)
from b31final.data import MINUTE_MS, Minutes
from b31final.economics import (
    block_bootstrap_mean,
    evaluate,
    expected_shortfall,
    risk_of_ruin,
    stress,
)
from b31final.execution import CostModel, funding_cost_bps, run_portfolio, settle
from b31final.paths import data_root
from b31final.policy import Candidate, State, eligible


def minute_panel(prices: dict[str, list[float]], start_ms: int = 0) -> Minutes:
    """A synthetic one-minute panel where open == high == low == close per minute."""
    symbols = tuple(prices)
    length = len(next(iter(prices.values())))
    array = np.column_stack([np.asarray(prices[s], dtype=float) for s in symbols])
    return Minutes(
        dataset_id="synthetic", panel_file_sha256="0" * 64, symbols=symbols,
        opens=np.arange(start_ms, start_ms + length * MINUTE_MS, MINUTE_MS, dtype=np.int64),
        open_=array.copy(), high=array.copy(), low=array.copy(), close=array.copy(),
    )


class ContractIntegrity(unittest.TestCase):
    def test_contract_loads_and_is_declared_before_selection(self):
        contract = load_contract()
        self.assertTrue(contract["declared_before_selection_and_confirmation"])
        self.assertEqual(tuple(contract["terminal_states"]), TERMINAL_STATES)

    def test_safety_flags_are_all_false(self):
        safety = load_contract()["safety"]
        for flag in ("mainnet_authenticated", "real_money", "orders_transmitted",
                     "credentials_used", "b27_state_shared"):
            self.assertFalse(safety[flag], flag)
        self.assertEqual(safety["sealed_splits_opened"], [])

    def test_chronological_blocks_are_disjoint_and_ordered(self):
        chronology = load_contract()["chronology"]
        blocks = [chronology[n] for n in ("development", "selection", "confirmation")]
        for earlier, later in zip(blocks, blocks[1:]):
            self.assertLess(earlier["last"], later["first"])
        self.assertTrue(chronology["confirmation_single_use"])

    def test_core_signal_has_no_fitted_parameters(self):
        state = load_contract()["state"]
        self.assertEqual(state["free_parameters_in_the_core_signal"], 0)
        self.assertTrue(state["direction_is_not_fitted"])

    def test_candidate_set_is_bounded_and_unique(self):
        candidates = load_contract()["candidates"]
        self.assertTrue(candidates["selection_is_bounded"])
        ids = [row["id"] for row in candidates["set"]]
        self.assertEqual(len(set(ids)), len(ids))
        self.assertLessEqual(len(ids), 8)

    def test_risk_controls_cannot_be_disabled_in_the_contract(self):
        risk = load_contract()["risk"]
        for flag in ("hard_stop_is_mandatory", "no_leverage_rescue", "no_overnight",
                     "mandatory_daily_flat", "one_position_only"):
            self.assertTrue(risk[flag], flag)

    def test_unlevered_single_position_within_capital(self):
        economics = load_contract()["economics"]
        self.assertFalse(economics["leverage"])
        self.assertEqual(economics["maximum_positions"], 1)
        self.assertLessEqual(
            economics["notional_per_trade_usdt"], economics["starting_capital_usdt"]
        )

    def test_adverse_scenario_at_least_doubles_variable_cost(self):
        self.assertGreaterEqual(
            load_contract()["economics"]["adverse_variable_cost_multiplier"], 2.0
        )

    def test_hashes_are_stable(self):
        self.assertEqual(contract_hash(), contract_hash())
        self.assertEqual(len(source_hash()), 64)


class Isolation(unittest.TestCase):
    def test_data_root_is_b31_and_not_another_campaign(self):
        root = data_root()
        self.assertEqual(root.name, "b31")
        forbidden = {"b27_shadow", "b27_shadow_quarantine", "b24", "b29", "b30"}
        self.assertFalse({p.lower() for p in root.parts} & forbidden)

    def test_a_forbidden_data_root_is_refused(self):
        import os

        from b31final import paths

        previous = os.environ.get("B31_DATA_ROOT")
        os.environ["B31_DATA_ROOT"] = str(
            paths.Path.home() / "TradingData" / "crypto-futures-quant-lab-data"
            / "track_b" / "b27_shadow"
        )
        try:
            with self.assertRaises(RuntimeError):
                paths.data_root()
        finally:
            if previous is None:
                del os.environ["B31_DATA_ROOT"]
            else:
                os.environ["B31_DATA_ROOT"] = previous

    def test_screening_loader_refuses_sealed_splits(self):
        from b25engine.data import SealedSplitAccessError, load_sealed_panel

        with self.assertRaises(SealedSplitAccessError):
            load_sealed_panel("TEST", verify_hashes=False)
        with self.assertRaises(SealedSplitAccessError):
            load_sealed_panel("VALIDATION", verify_hashes=False)


class CostModelBehaviour(unittest.TestCase):
    def setUp(self):
        self.costs = CostModel.from_contract(
            load_contract()["economics"], median_sigma_bar=0.0030
        )

    def test_cost_rises_with_volatility(self):
        low = self.costs.total_bps(np.array([0.0015]))
        median = self.costs.total_bps(np.array([0.0030]))
        high = self.costs.total_bps(np.array([0.0120]))
        self.assertLess(low[0], median[0])
        self.assertLess(median[0], high[0])

    def test_at_median_volatility_the_cost_matches_prior_campaigns(self):
        self.assertAlmostEqual(float(self.costs.total_bps(np.array([0.0030]))[0]), 13.0)

    def test_multiplier_is_capped(self):
        cap = load_contract()["economics"]["variable_cost_multiplier_cap"]
        self.assertAlmostEqual(
            float(self.costs.multiplier(np.array([10.0]))[0]), float(cap)
        )

    def test_adverse_is_strictly_more_expensive(self):
        sigma = np.array([0.0090])
        self.assertGreater(
            float(self.costs.total_bps(sigma, adverse=True)[0]),
            float(self.costs.total_bps(sigma)[0]),
        )


class ExecutionSemantics(unittest.TestCase):
    """The rules that stop a backtest from trading at a price it could not have had."""

    def test_fill_is_never_the_signal_bar_price(self):
        # minute 0 is the decision close; a one-minute latency must fill at minute 1
        prices = {"BTCUSDT": [100.0, 110.0, 110.0, 110.0, 110.0]}
        panel = minute_panel(prices)
        fill = settle(panel, 0, decision_close_ms=0, side=1, hold_minutes=3,
                      hard_stop_bps=10_000.0, latency_minutes=1)
        self.assertIsNotNone(fill)
        self.assertEqual(fill.entry_price, 110.0)
        self.assertNotEqual(fill.entry_price, 100.0)

    def test_zero_latency_still_fills_after_the_decision_close(self):
        prices = {"BTCUSDT": [100.0, 101.0, 102.0, 103.0]}
        panel = minute_panel(prices)
        fill = settle(panel, 0, decision_close_ms=0, side=1, hold_minutes=2,
                      hard_stop_bps=10_000.0, latency_minutes=0)
        self.assertEqual(fill.entry_price, 100.0)
        self.assertEqual(fill.exit_price, 102.0)

    def test_long_gross_is_positive_when_price_rises(self):
        panel = minute_panel({"BTCUSDT": [100.0, 100.0, 101.0]})
        fill = settle(panel, 0, decision_close_ms=0, side=1, hold_minutes=1,
                      hard_stop_bps=10_000.0, latency_minutes=1)
        self.assertGreater(fill.gross_bps, 0.0)

    def test_short_gross_is_positive_when_price_falls(self):
        panel = minute_panel({"BTCUSDT": [100.0, 100.0, 99.0]})
        fill = settle(panel, 0, decision_close_ms=0, side=-1, hold_minutes=1,
                      hard_stop_bps=10_000.0, latency_minutes=1)
        self.assertGreater(fill.gross_bps, 0.0)

    def test_hard_stop_triggers_before_the_horizon(self):
        # a long entered at 100 that dips to 95 must stop, not ride to the horizon at 120
        prices = {"BTCUSDT": [100.0, 100.0, 95.0, 120.0, 120.0]}
        panel = minute_panel(prices)
        fill = settle(panel, 0, decision_close_ms=0, side=1, hold_minutes=3,
                      hard_stop_bps=200.0, latency_minutes=1)
        self.assertEqual(fill.exit_reason, "hard_stop")
        self.assertLess(fill.gross_bps, 0.0)
        self.assertLess(fill.minutes_held, 3)

    def test_stop_for_a_short_triggers_on_a_rise(self):
        prices = {"BTCUSDT": [100.0, 100.0, 105.0, 80.0, 80.0]}
        panel = minute_panel(prices)
        fill = settle(panel, 0, decision_close_ms=0, side=-1, hold_minutes=3,
                      hard_stop_bps=200.0, latency_minutes=1)
        self.assertEqual(fill.exit_reason, "hard_stop")
        self.assertLess(fill.gross_bps, 0.0)

    def test_the_entry_minute_extreme_cannot_stop_us_out_at_entry(self):
        array = np.array([[100.0], [100.0], [100.0]])
        panel = Minutes(
            dataset_id="s", panel_file_sha256="0" * 64, symbols=("BTCUSDT",),
            opens=np.arange(0, 3 * MINUTE_MS, MINUTE_MS, dtype=np.int64),
            open_=array.copy(), high=array + 50.0, low=array - 50.0, close=array.copy(),
        )
        fill = settle(panel, 0, decision_close_ms=0, side=1, hold_minutes=1,
                      hard_stop_bps=100.0, latency_minutes=1)
        # the *next* minute's low still breaches, but not the entry minute itself
        self.assertIsNotNone(fill)
        self.assertEqual(fill.exit_reason, "hard_stop")

    def test_position_never_survives_mandatory_daily_flat(self):
        # decision at 23:00, four-hour hold: the exit must clamp to 00:00, not 03:00
        day = 86_400_000
        length = 6 * 60
        prices = {"BTCUSDT": [100.0] * length}
        panel = minute_panel(prices, start_ms=day - 2 * 3_600_000)
        decision_close = day - 3_600_000        # 23:00 UTC
        fill = settle(panel, 0, decision_close_ms=decision_close, side=1,
                      hold_minutes=240, hard_stop_bps=10_000.0, latency_minutes=1)
        self.assertIsNotNone(fill)
        self.assertLessEqual(fill.exit_ms, day)
        self.assertEqual(fill.exit_ms // day, 0 if fill.exit_ms < day else 1)
        self.assertLess(fill.minutes_held, 240)

    def test_missing_minutes_refuse_a_fill_rather_than_inventing_one(self):
        prices = {"BTCUSDT": [100.0, 100.0, float("nan"), 100.0]}
        panel = minute_panel(prices)
        fill = settle(panel, 0, decision_close_ms=0, side=1, hold_minutes=2,
                      hard_stop_bps=10_000.0, latency_minutes=1)
        self.assertIsNone(fill)

    def test_worst_case_entry_is_never_better_than_the_actual_entry(self):
        array = np.array([[100.0], [100.0], [101.0], [101.0]])
        panel = Minutes(
            dataset_id="s", panel_file_sha256="0" * 64, symbols=("BTCUSDT",),
            opens=np.arange(0, 4 * MINUTE_MS, MINUTE_MS, dtype=np.int64),
            open_=array.copy(), high=array + 1.0, low=array - 1.0, close=array.copy(),
        )
        fill = settle(panel, 0, decision_close_ms=0, side=1, hold_minutes=2,
                      hard_stop_bps=10_000.0, latency_minutes=1)
        self.assertLessEqual(fill.worst_case_gross_bps, fill.gross_bps + 1e-9)


class Funding(unittest.TestCase):
    def test_only_stamps_inside_the_hold_are_charged(self):
        stamps = np.array([50, 150, 250], dtype=np.int64)
        rates = np.array([0.0001, 0.0001, 0.0001])
        self.assertAlmostEqual(
            funding_cost_bps(stamps, rates, 1, entry_ms=100, exit_ms=200), 1.0, places=6
        )

    def test_a_short_receives_when_the_rate_is_positive(self):
        stamps = np.array([150], dtype=np.int64)
        rates = np.array([0.0001])
        self.assertLess(funding_cost_bps(stamps, rates, -1, 100, 200), 0.0)

    def test_no_stamps_means_no_cost(self):
        self.assertEqual(
            funding_cost_bps(np.zeros(0, np.int64), np.zeros(0), 1, 0, 10**12), 0.0
        )


class OnePositionBook(unittest.TestCase):
    def _panel(self):
        return minute_panel({"BTCUSDT": [100.0] * 600, "ETHUSDT": [50.0] * 600})

    def _costs(self):
        return CostModel.from_contract(load_contract()["economics"], 0.0030)

    def test_a_signal_arriving_while_busy_is_skipped_not_queued(self):
        panel = self._panel()
        chances = [
            {"symbol": "BTCUSDT", "side": 1, "decision_close_ms": 0,
             "sigma_bar": 0.003, "percentile": 0.96, "trend": -0.01},
            {"symbol": "ETHUSDT", "side": 1, "decision_close_ms": 30 * MINUTE_MS,
             "sigma_bar": 0.003, "percentile": 0.96, "trend": -0.01},
            {"symbol": "BTCUSDT", "side": 1, "decision_close_ms": 300 * MINUTE_MS,
             "sigma_bar": 0.003, "percentile": 0.96, "trend": -0.01},
        ]
        trades = run_portfolio(
            chances, panel, {}, self._costs(), hold_minutes=240,
            hard_stop_bps=300.0, latency_minutes=1, notional=100.0,
            daily_loss_limit=1e9,
        )
        self.assertEqual(len(trades), 2)
        self.assertEqual(trades[0]["symbol"], "BTCUSDT")
        self.assertGreaterEqual(trades[1]["decision_close_ms"], trades[0]["exit_ms"])

    def test_the_daily_loss_limit_stops_trading_for_the_day(self):
        falling = [100.0] * 2 + [90.0] * 598
        panel = minute_panel({"BTCUSDT": falling})
        chances = [
            {"symbol": "BTCUSDT", "side": 1, "decision_close_ms": i * 300 * MINUTE_MS,
             "sigma_bar": 0.003, "percentile": 0.96, "trend": -0.01}
            for i in range(2)
        ]
        unlimited = run_portfolio(
            chances, panel, {}, self._costs(), hold_minutes=240, hard_stop_bps=10_000.0,
            latency_minutes=1, notional=100.0, daily_loss_limit=1e9,
        )
        limited = run_portfolio(
            chances, panel, {}, self._costs(), hold_minutes=240, hard_stop_bps=10_000.0,
            latency_minutes=1, notional=100.0, daily_loss_limit=0.5,
        )
        self.assertGreater(len(unlimited), len(limited))

    def test_costs_are_always_charged(self):
        panel = self._panel()
        chances = [{"symbol": "BTCUSDT", "side": 1, "decision_close_ms": 0,
                    "sigma_bar": 0.003, "percentile": 0.96, "trend": -0.01}]
        trades = run_portfolio(
            chances, panel, {}, self._costs(), hold_minutes=60, hard_stop_bps=10_000.0,
            latency_minutes=1, notional=100.0, daily_loss_limit=1e9,
        )
        trade = trades[0]
        self.assertGreater(trade["fee_bps"], 0.0)
        self.assertGreater(trade["variable_bps"], 0.0)
        self.assertLess(trade["net_bps"], trade["gross_bps"])
        self.assertLessEqual(trade["adverse_net_bps"], trade["net_bps"] + 1e-9)


class Eligibility(unittest.TestCase):
    def _state(self, bar_of_day):
        n = len(bar_of_day)
        return State(
            at=np.arange(n), symbols=("BTCUSDT",), columns=np.array([0]),
            log_variance=np.zeros((n, 1)), sigma_bar=np.full((n, 1), 0.003),
            trend=np.full((n, 1), -0.01), direction=np.ones((n, 1)),
            tradable=np.ones((n, 1), dtype=bool),
            bar_of_day=np.asarray(bar_of_day), day=np.zeros(n, dtype=np.int64),
            decision_close_ms=np.arange(n, dtype=np.int64) * 900_000,
        )

    def test_the_full_horizon_must_fit_before_daily_flat(self):
        contract = load_contract()
        candidate = Candidate("T", "expanding", 0.95, 4, 300.0)
        state = self._state([0, 60, 79, 80, 95])
        percentile = np.full((5, 1), 0.99)
        allowed = eligible(state, percentile, candidate, contract)
        # 16 bars of hold: bar 79 leaves exactly 16, bar 80 leaves 15
        self.assertTrue(bool(allowed[0, 0]))
        self.assertTrue(bool(allowed[2, 0]))
        self.assertFalse(bool(allowed[3, 0]))
        self.assertFalse(bool(allowed[4, 0]))

    def test_the_gate_quantile_is_respected(self):
        contract = load_contract()
        candidate = Candidate("T", "expanding", 0.95, 4, 300.0)
        state = self._state([0, 0, 0])
        percentile = np.array([[0.94], [0.95], [0.99]])
        allowed = eligible(state, percentile, candidate, contract)
        self.assertFalse(bool(allowed[0, 0]))
        self.assertTrue(bool(allowed[1, 0]))
        self.assertTrue(bool(allowed[2, 0]))

    def test_a_zero_direction_is_never_eligible(self):
        contract = load_contract()
        candidate = Candidate("T", "expanding", 0.95, 4, 300.0)
        state = self._state([0])
        state = replace(state, direction=np.zeros((1, 1)))
        allowed = eligible(state, np.full((1, 1), 0.99), candidate, contract)
        self.assertFalse(bool(allowed[0, 0]))


class AcceptanceArithmetic(unittest.TestCase):
    def _trade(self, net_bps, *, symbol="BTCUSDT", side=1, date="2024-01-01",
               month="2024-01", day=0):
        return {
            "symbol": symbol, "side": side, "net_bps": net_bps,
            "gross_bps": net_bps + 15.0, "worst_case_gross_bps": net_bps + 10.0,
            "fee_bps": 10.0, "variable_bps": 5.0, "variable_bps_adverse": 10.0,
            "funding_bps": 0.0, "notional": 100.0,
            "net_pnl": net_bps * 0.01, "gross_pnl": (net_bps + 15.0) * 0.01,
            "adverse_net_pnl": (net_bps - 5.0) * 0.01,
            "minutes_held": 240, "exit_reason": "horizon", "sigma_bar_bps": 30.0,
            "volatility_percentile": 0.96, "trend_bps": -50.0,
            "mae_bps": -100.0, "mfe_bps": 100.0,
            "day": day, "month": month, "date": date,
        }

    def test_a_losing_book_is_never_eligible(self):
        trades = [self._trade(-20.0, day=i, date=f"2024-01-{i+1:02d}") for i in range(60)]
        report = evaluate(trades, load_contract(), label="t")
        self.assertFalse(report["eligible"])
        self.assertFalse(report["acceptance_checks"]["positive_net"])

    def test_single_symbol_dependence_fails_the_floor(self):
        trades = [self._trade(50.0, symbol="ETHUSDT", day=i, date=f"2024-01-{i%28+1:02d}")
                  for i in range(45)]
        trades += [self._trade(-5.0, symbol="BTCUSDT", day=100 + i,
                               date=f"2024-02-{i%28+1:02d}") for i in range(10)]
        report = evaluate(trades, load_contract(), label="t")
        self.assertFalse(report["acceptance_checks"]["positive_without_best_symbol"])

    def test_too_few_trades_fails_the_floor(self):
        trades = [self._trade(50.0, day=i, date=f"2024-01-{i+1:02d}") for i in range(5)]
        report = evaluate(trades, load_contract(), label="t")
        self.assertFalse(report["acceptance_checks"]["minimum_closed_trades"])

    def test_empty_book_is_not_eligible(self):
        report = evaluate([], load_contract(), label="t")
        self.assertFalse(report["eligible"])
        self.assertEqual(report["closed_trades"], 0)


class Inference(unittest.TestCase):
    def test_day_clustering_widens_the_error_versus_naive_iid(self):
        rng = np.random.default_rng(5)
        per_day = rng.normal(0.0, 1.0, 200)
        values = np.repeat(per_day, 30)          # 30 identical trades per day
        days = np.repeat(np.arange(200), 30)
        clustered = block_bootstrap_mean(values, days, replicates=800, seed=1)
        naive = values.std(ddof=1) / math.sqrt(values.size)
        self.assertGreater(clustered["standard_error"], naive * 3)

    def test_ruin_detects_a_ruinous_sequence(self):
        losses = np.full(60, -4.0)
        days = np.repeat(np.arange(20), 3)
        report = risk_of_ruin(losses, days, capital=250.0, floor=150.0,
                              replicates=200, seed=1)
        self.assertGreater(report["probability_below_floor"], 0.9)

    def test_expected_shortfall_is_a_loss_magnitude(self):
        values = np.concatenate([np.full(95, 1.0), np.full(5, -10.0)])
        self.assertGreater(expected_shortfall(values, 0.95), 5.0)

    def test_stress_reports_leave_one_out_and_worst_case_fill(self):
        base = AcceptanceArithmetic()._trade
        trades = [base(20.0, day=i, date=f"2024-01-{i%28+1:02d}") for i in range(30)]
        report = stress(trades, load_contract())
        self.assertIn("minimum_leave_one_day_out", report)
        self.assertIn("worst_case_fill_net_pnl", report)
        self.assertLessEqual(report["worst_case_fill_net_pnl"], report["net_pnl"])


class RecordedOutcome(unittest.TestCase):
    """The delivered result must record a failure honestly, not a promotion."""

    def _result(self):
        import json

        from b31final.paths import research_root

        path = research_root() / "final_result.json"
        if not path.is_file():
            self.skipTest("no result present in this environment")
        return json.loads(path.read_text(encoding="utf-8"))

    def test_final_state_is_authorised(self):
        self.assertIn(self._result()["final_state"], TERMINAL_STATES)

    def test_no_profitability_is_claimed(self):
        result = self._result()
        self.assertFalse(result["profitable_strategy_demonstrated"])
        self.assertFalse(result["orders_transmitted"])
        self.assertFalse(result["mainnet_authenticated"])
        self.assertFalse(result["real_money"])
        self.assertEqual(result["sealed_splits_opened"], [])
        self.assertFalse(result["b27_prospective_outcomes_used"])

    def test_a_failed_confirmation_is_not_marked_accepted(self):
        result = self._result()
        if result["accepted"]:
            self.skipTest("this environment recorded an accepted candidate")
        self.assertFalse(result["confirmation"]["eligible"])
        self.assertTrue(
            [k for k, v in result["confirmation"]["acceptance_checks"].items() if not v]
        )

    def test_the_first_confirmation_was_preserved(self):
        from b31final.paths import research_root

        preserved = research_root() / "PRESERVED_first_confirmation_result.json"
        if not (research_root() / "final_result.json").is_file():
            self.skipTest("no result present in this environment")
        self.assertTrue(preserved.is_file(), "the failed frozen result must be preserved")


if __name__ == "__main__":
    unittest.main()
