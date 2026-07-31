"""Focal tests for the B33 futures flow and positioning engine.

These tests are deliberately synthetic and offline: they assert the causal and
accounting invariants that decide whether an economic claim is admissible, not
the value of any particular claim.
"""
from __future__ import annotations

import json
import unittest

import numpy as np

from b33flow.contracts import load_contract
from b33flow.costs import CostScenario, fee_quote, fill_price, impact_bps
from b33flow.economics import compute_metrics, selection_checks
from b33flow.engine import (
    ACTIONS,
    FAMILY_B,
    FAMILY_OHLCV,
    PolicyParams,
    Position,
    build_signals,
    decide,
)
from b33flow.features import (
    FeatureSet,
    build_features,
    finite_or,
    positioning_state,
    rolling_sum,
    settled_funding_series,
    zscore,
)
from b33flow.grid import full_grid
from b33flow.replay import run_replay
from b33flow.screen import next_true_index

BAR_MS = 300_000


class _Panel:
    """Minimal stand-in for a loaded five-minute panel."""

    def __init__(
        self, n: int, *, seed: int = 7, drift: float = 0.0, crash_at: int | None = None
    ) -> None:
        rng = np.random.default_rng(seed)
        self.symbol = "TESTUSDT"
        self.grid = np.arange(0, n * BAR_MS, BAR_MS, dtype=np.int64)
        steps = rng.normal(drift, 0.002, size=n)
        if crash_at is not None:
            steps[crash_at:] = -0.01
        close = 100.0 * np.exp(np.cumsum(steps))
        open_ = np.concatenate(([100.0], close[:-1]))
        volume = rng.uniform(50.0, 150.0, size=n)
        self.values = {
            "open": open_,
            "high": np.maximum(open_, close) * 1.001,
            "low": np.minimum(open_, close) * 0.999,
            "close": close,
            "volume": volume,
            "quote_volume": volume * close,
            "trades": rng.integers(50, 500, size=n).astype(float),
            "taker_buy_base": volume * rng.uniform(0.3, 0.7, size=n),
            "taker_buy_quote": volume * close * 0.5,
            "open_interest": 1000.0 * np.exp(np.cumsum(rng.normal(0, 0.001, size=n))),
            "open_interest_value": 1e5 * np.ones(n),
            "toptrader_account_ratio": rng.uniform(0.8, 1.2, size=n),
            "toptrader_position_ratio": rng.uniform(0.8, 1.2, size=n),
            "global_account_ratio": rng.uniform(0.8, 1.2, size=n),
            "taker_volume_ratio": rng.uniform(0.5, 1.5, size=n),
            "premium": rng.normal(0, 0.0004, size=n),
            "mark": close,
        }
        self.funding_time = np.arange(0, n * BAR_MS, 96 * BAR_MS, dtype=np.int64)
        self.funding_rate = np.full(self.funding_time.size, 0.0001)
        self.funding_interval = np.full(self.funding_time.size, 8.0)


def _features(n: int = 6000, **kwargs) -> FeatureSet:
    contract = load_contract()
    return build_features(_Panel(n, **kwargs), contract)


class TestCausality(unittest.TestCase):
    def test_rolling_sum_never_reads_the_future(self) -> None:
        values = np.arange(10.0)
        out = rolling_sum(values, 3)
        self.assertTrue(np.isnan(out[0]) and np.isnan(out[1]))
        self.assertEqual(out[2], 0 + 1 + 2)
        self.assertEqual(out[9], 7 + 8 + 9)

    def test_zscore_excludes_the_current_observation(self) -> None:
        rng = np.random.default_rng(3)
        values = np.concatenate((rng.normal(0.0, 1.0, size=60), [10.0]))
        out = zscore(values, 30)
        self.assertTrue(np.isnan(out[10]))
        self.assertGreater(out[60], 5.0)

    def test_zscore_refuses_a_degenerate_window(self) -> None:
        out = zscore(np.concatenate((np.zeros(60), [10.0])), 30)
        self.assertTrue(np.isnan(out[60]))

    def test_finite_or_kills_infinities(self) -> None:
        values = np.array([1.0, np.inf, -np.inf, np.nan])
        self.assertTrue(np.all(np.isfinite(finite_or(values))))
        self.assertEqual(float(np.sum(finite_or(values))), 1.0)

    def test_truncating_the_future_does_not_change_past_features(self) -> None:
        full = _features(4000)
        cut = 3000
        contract = load_contract()
        truncated_panel = _Panel(4000)
        for key in truncated_panel.values:
            truncated_panel.values[key] = truncated_panel.values[key][:cut]
        truncated_panel.grid = truncated_panel.grid[:cut]
        keep = truncated_panel.funding_time < truncated_panel.grid[-1]
        truncated_panel.funding_time = truncated_panel.funding_time[keep]
        truncated_panel.funding_rate = truncated_panel.funding_rate[keep]
        truncated = build_features(truncated_panel, contract)
        for name in ("ret_4h", "d_oi_4h", "premium_z", "funding_last"):
            a = full.get(name)[: cut - 1]
            b = truncated.get(name)[: cut - 1]
            both = np.isfinite(a) & np.isfinite(b)
            np.testing.assert_allclose(a[both], b[both], rtol=1e-9, atol=1e-12)

    def test_open_interest_is_lagged_one_full_bar(self) -> None:
        fs = _features(3000)
        panel = _Panel(3000)
        oi = fs.get("open_interest")
        np.testing.assert_allclose(oi[1:], panel.values["open_interest"][:-1])
        self.assertTrue(np.isnan(oi[0]))

    def test_next_true_index_is_forward_looking_only_for_exits(self) -> None:
        flags = np.array([False, False, True, False, True])
        np.testing.assert_array_equal(next_true_index(flags), [2, 2, 2, 4, 4])


class TestPositioningStates(unittest.TestCase):
    def test_four_quadrants(self) -> None:
        ret = np.array([0.01, 0.01, -0.01, -0.01, 0.0, np.nan])
        d_oi = np.array([0.01, -0.01, 0.01, -0.01, 0.01, 0.01])
        state = positioning_state(ret, d_oi)
        np.testing.assert_array_equal(state, [0, 1, 2, 3, -1, -1])

    def test_missing_open_interest_is_not_a_state(self) -> None:
        ret = np.array([0.01, 0.01])
        d_oi = np.array([np.nan, 0.01])
        np.testing.assert_array_equal(positioning_state(ret, d_oi), [-1, 0])


class TestFunding(unittest.TestCase):
    def test_settled_funding_lands_in_the_bar_that_contains_it(self) -> None:
        grid = np.arange(0, 5 * BAR_MS, BAR_MS, dtype=np.int64)
        times = np.array([BAR_MS + 10, 3 * BAR_MS], dtype=np.int64)
        rates = np.array([0.0002, -0.0001])
        charged, last = settled_funding_series(grid, times, rates)
        np.testing.assert_allclose(charged, [0.0, 0.0002, 0.0, -0.0001, 0.0])
        self.assertTrue(np.isnan(last[0]))
        self.assertAlmostEqual(last[1], 0.0002)
        self.assertAlmostEqual(last[4], -0.0001)

    def test_gaps_are_not_zero_events(self) -> None:
        grid = np.arange(0, 4 * BAR_MS, BAR_MS, dtype=np.int64)
        charged, last = settled_funding_series(
            grid, np.zeros(0, dtype=np.int64), np.zeros(0)
        )
        self.assertTrue(np.all(charged == 0.0))
        self.assertTrue(np.all(np.isnan(last)))


class TestCosts(unittest.TestCase):
    def setUp(self) -> None:
        self.contract = load_contract()

    def test_maker_is_forbidden_by_contract(self) -> None:
        self.assertFalse(self.contract["execution"]["maker_allowed"])

    def test_round_trip_counts_the_spread_once(self) -> None:
        scenario = CostScenario.from_contract(self.contract, "adverse")
        expected = 2 * (5.5 + 1.0 + 1.5)
        self.assertAlmostEqual(scenario.round_trip_bps, expected)

    def test_fill_price_is_always_adverse(self) -> None:
        scenario = CostScenario.from_contract(self.contract, "base")
        buy = fill_price(100.0, 1, 0.0, 1e9, scenario)
        sell = fill_price(100.0, -1, 0.0, 1e9, scenario)
        self.assertGreater(buy, 100.0)
        self.assertLess(sell, 100.0)

    def test_fee_is_charged_on_executed_notional(self) -> None:
        scenario = CostScenario.from_contract(self.contract, "base")
        self.assertAlmostEqual(fee_quote(10_000.0, scenario), 10_000.0 * 5.0e-4)

    def test_impact_grows_with_participation(self) -> None:
        scenario = CostScenario.from_contract(self.contract, "base")
        low = impact_bps(100.0, 1e6, scenario)
        high = impact_bps(10_000.0, 1e6, scenario)
        self.assertLess(low, high)
        self.assertAlmostEqual(impact_bps(0.0, 0.0, scenario), 0.0)

    def test_scenarios_are_monotonically_worse(self) -> None:
        names = ("base", "adverse", "perturbed", "severe")
        scenarios = [CostScenario.from_contract(self.contract, n) for n in names]
        costs = [s.round_trip_bps for s in scenarios]
        latencies = [s.latency_bars for s in scenarios]
        self.assertEqual(costs, sorted(costs))
        self.assertEqual(latencies, sorted(latencies))
        self.assertEqual(len(set(costs)), len(costs))

    def test_perturbation_is_small_and_plausible(self) -> None:
        adverse = CostScenario.from_contract(self.contract, "adverse")
        perturbed = CostScenario.from_contract(self.contract, "perturbed")
        delta = perturbed.round_trip_bps - adverse.round_trip_bps
        self.assertGreater(delta, 0.0)
        self.assertLessEqual(delta, 4.0)
        self.assertEqual(perturbed.latency_bars, adverse.latency_bars + 1)


def _policy(**kwargs) -> PolicyParams:
    defaults = dict(
        family=FAMILY_B,
        lookback="1h",
        entry_state="NEW_LONGS",
        side=1,
        move_threshold_sigma=0.5,
        d_oi_threshold=0.0,
        max_hold_bars=48,
        exit_on_state_flip=True,
        catastrophic_stop_fraction=0.12,
        unit_fraction=0.10,
    )
    defaults.update(kwargs)
    return PolicyParams(**defaults)


class TestPolicy(unittest.TestCase):
    def test_every_action_is_declared(self) -> None:
        self.assertEqual(len(set(ACTIONS)), 8)

    def test_flat_when_no_signal(self) -> None:
        fs = _features(2000)
        params = _policy()
        signals = build_signals(fs, params)
        signals.entry[:] = False
        action = decide(
            100, Position(), signals, params,
            stop_hit=False, take_profit_hit=False, risk_veto=False,
        )
        self.assertEqual(action, "FLAT")

    def test_risk_veto_blocks_entry(self) -> None:
        fs = _features(2000)
        params = _policy()
        signals = build_signals(fs, params)
        signals.entry[:] = True
        action = decide(
            100, Position(), signals, params,
            stop_hit=False, take_profit_hit=False, risk_veto=True,
        )
        self.assertEqual(action, "FLAT")

    def test_short_entry_uses_the_declared_side(self) -> None:
        fs = _features(2000)
        params = _policy(side=-1)
        signals = build_signals(fs, params)
        signals.entry[:] = True
        action = decide(
            100, Position(), signals, params,
            stop_hit=False, take_profit_hit=False, risk_veto=False,
        )
        self.assertEqual(action, "OPEN_SHORT")

    def test_stop_dominates_every_other_action(self) -> None:
        fs = _features(2000)
        params = _policy()
        signals = build_signals(fs, params)
        signals.entry[:] = True
        signals.active[:] = True
        position = Position(side=1, units=1, quote=1000.0, entry_price=100.0, entry_index=99)
        action = decide(
            100, position, signals, params,
            stop_hit=True, take_profit_hit=False, risk_veto=False,
        )
        self.assertEqual(action, "CLOSE")

    def test_max_hold_forces_a_close(self) -> None:
        fs = _features(2000)
        params = _policy(max_hold_bars=10)
        signals = build_signals(fs, params)
        signals.active[:] = True
        signals.flip[:] = False
        position = Position(side=1, units=1, quote=1000.0, entry_price=100.0, entry_index=50)
        self.assertEqual(
            decide(60, position, signals, params,
                   stop_hit=False, take_profit_hit=False, risk_veto=False),
            "CLOSE",
        )

    def test_flip_reverses_only_when_enabled(self) -> None:
        fs = _features(2000)
        signals = build_signals(fs, _policy())
        signals.usable[:] = True
        signals.active[:] = True
        signals.flip[:] = True
        position = Position(side=1, units=1, quote=1000.0, entry_price=100.0, entry_index=90)
        self.assertEqual(
            decide(100, position, signals, _policy(exit_on_state_flip=True),
                   stop_hit=False, take_profit_hit=False, risk_veto=False),
            "REVERSE",
        )
        signals.active[100] = False
        self.assertEqual(
            decide(100, position, signals, _policy(exit_on_state_flip=False),
                   stop_hit=False, take_profit_hit=False, risk_veto=False),
            "CLOSE",
        )

    def test_ohlcv_control_ignores_open_interest(self) -> None:
        fs = _features(6000)
        params = _policy(move_threshold_sigma=1.0)
        control = _policy(family=FAMILY_OHLCV, move_threshold_sigma=1.0)
        positional = build_signals(fs, params)
        price_only = build_signals(fs, control)
        self.assertTrue(np.all(positional.entry[price_only.entry == False] == False))
        self.assertGreaterEqual(int(price_only.entry.sum()), int(positional.entry.sum()))


class TestReplay(unittest.TestCase):
    def setUp(self) -> None:
        self.contract = load_contract()
        self.scenario = CostScenario.from_contract(self.contract, "base")

    def _run(self, params: PolicyParams, n: int = 6000, **panel_kwargs):
        fs = _features(n, **panel_kwargs)
        masks = {fs.symbol: np.ones(fs.grid.size, dtype=bool)}
        return run_replay({fs.symbol: fs}, params, self.scenario, self.contract, masks), fs

    def test_fill_never_uses_the_deciding_observation(self) -> None:
        params = _policy(move_threshold_sigma=0.5)
        result, fs = self._run(params)
        self.assertTrue(result.campaigns)
        for campaign in result.campaigns:
            self.assertGreater(campaign.close_index, campaign.open_index)
            fill_index = campaign.open_index + self.scenario.latency_bars
            self.assertLessEqual(fill_index, campaign.close_index)
            self.assertNotAlmostEqual(
                campaign.entry_price, float(fs.close[campaign.open_index]), places=9
            )

    def test_costs_are_strictly_positive_and_net_is_gross_minus_costs(self) -> None:
        params = _policy(move_threshold_sigma=0.5)
        result, _ = self._run(params)
        for campaign in result.campaigns:
            self.assertGreater(campaign.fees_quote, 0.0)
            self.assertGreater(campaign.spread_slippage_quote, 0.0)
            self.assertAlmostEqual(
                campaign.net_quote,
                campaign.gross_quote
                - campaign.fees_quote
                - campaign.spread_slippage_quote
                - campaign.funding_quote,
                places=9,
            )

    def test_long_pays_positive_funding_and_short_receives_it(self) -> None:
        # The synthetic panel settles a constant positive rate, so the sign of a
        # campaign's funding must follow the side it actually held, including the
        # mirrored campaigns a REVERSE creates.
        result, _ = self._run(
            _policy(side=1, max_hold_bars=288, exit_on_state_flip=True), n=8000
        )
        longs = [c.funding_quote for c in result.campaigns if c.side == 1]
        shorts = [c.funding_quote for c in result.campaigns if c.side == -1]
        self.assertTrue(longs and shorts)
        self.assertGreater(sum(longs), 0.0)
        self.assertLess(sum(shorts), 0.0)
        self.assertTrue(all(value >= 0.0 for value in longs))
        self.assertTrue(all(value <= 0.0 for value in shorts))

    def test_exposure_never_exceeds_the_declared_cap(self) -> None:
        params = _policy(move_threshold_sigma=0.0, unit_fraction=0.10)
        result, _ = self._run(params)
        cap = (
            self.contract["risk"]["per_symbol_exposure_cap"]
            * self.contract["risk"]["reference_capital"]
        )
        for campaign in result.campaigns:
            self.assertLessEqual(campaign.entry_quote, cap + 1e-6)

    def test_catastrophic_stop_bounds_the_worst_campaign(self) -> None:
        params = _policy(
            side=1,
            catastrophic_stop_fraction=0.02,
            max_hold_bars=4000,
            exit_on_state_flip=False,
            move_threshold_sigma=0.0,
        )
        result, _ = self._run(params, n=8000, crash_at=6000)
        stopped = [c for c in result.campaigns if c.exit_reason == "CATASTROPHIC_STOP"]
        self.assertTrue(stopped, "a monotonic crash must trigger the catastrophic stop")
        for campaign in stopped:
            loss_fraction = -campaign.gross_quote / max(campaign.entry_quote, 1e-9)
            self.assertLess(loss_fraction, 0.25)

    def test_no_position_survives_the_window(self) -> None:
        params = _policy(move_threshold_sigma=0.0, max_hold_bars=5000)
        result, _ = self._run(params)
        self.assertTrue(all(c.close_index >= 0 for c in result.campaigns))

    def test_actions_are_all_from_the_declared_alphabet(self) -> None:
        params = _policy(move_threshold_sigma=0.5)
        result, _ = self._run(params)
        self.assertTrue(set(result.actions).issubset(set(ACTIONS)))

    def test_reverse_opens_the_mirrored_side(self) -> None:
        params = _policy(
            side=1, move_threshold_sigma=0.3, exit_on_state_flip=True, max_hold_bars=2000
        )
        result, _ = self._run(params, n=8000)
        self.assertGreater(result.actions["REVERSE"], 0)
        sides = {c.side for c in result.campaigns}
        self.assertIn(1, sides)
        self.assertIn(-1, sides, "a REVERSE must actually open the opposite side")

    def test_reversed_campaigns_pay_their_own_round_trip(self) -> None:
        params = _policy(
            side=1, move_threshold_sigma=0.3, exit_on_state_flip=True, max_hold_bars=2000
        )
        result, _ = self._run(params, n=8000)
        mirrored = [c for c in result.campaigns if c.side == -1]
        self.assertTrue(mirrored)
        for campaign in mirrored:
            self.assertGreater(campaign.fees_quote, 0.0)
            self.assertGreater(campaign.spread_slippage_quote, 0.0)
            self.assertGreater(campaign.close_index, campaign.open_index)


class TestSelectionFloor(unittest.TestCase):
    def setUp(self) -> None:
        self.contract = load_contract()
        self.floor = self.contract["selection_floor"]

    def test_floor_is_immutable_and_complete(self) -> None:
        self.assertTrue(self.floor["immutable"])
        for key in (
            "adverse_profit_factor_min",
            "max_drawdown_fraction_of_reference_capital",
            "expected_shortfall_975_daily_fraction",
            "annual_risk_of_ruin_max_exclusive",
            "max_single_month_share_of_net_pnl",
        ):
            self.assertIn(key, self.floor)

    def test_a_losing_candidate_cannot_pass(self) -> None:
        metrics = {
            "campaigns": 200,
            "net_quote": -1.0,
            "profit_factor": 0.9,
            "net_expectancy_quote": -0.01,
            "chronological_halves": {"first": -1.0, "second": 0.0},
            "positive_quarters": 1,
            "total_quarters": 6,
            "max_drawdown_fraction": 0.5,
            "expected_shortfall_975_daily_fraction": 0.1,
            "risk_of_ruin": 0.5,
            "net_without_best_trade": -2.0,
            "net_without_best_day": -2.0,
            "net_without_best_week": -2.0,
            "net_without_best_month": -2.0,
            "max_month_share_of_net": None,
            "net_without_best_symbol": -2.0,
        }
        checks = selection_checks(metrics, self.floor, 100_000.0)
        self.assertFalse(all(checks.values()))
        for economic in (
            "adverse_net_pnl_positive",
            "adverse_profit_factor",
            "adverse_net_expectancy_positive",
            "both_halves_positive",
            "positive_quarters",
            "max_drawdown",
            "expected_shortfall",
            "risk_of_ruin",
            "leave_best_trade_positive",
            "month_concentration",
            "symbol_dependence",
        ):
            self.assertFalse(checks[economic], economic)

    def test_multiple_testing_gate_needs_a_deflated_sharpe(self) -> None:
        metrics = {
            "campaigns": 200,
            "net_quote": 1.0,
            "profit_factor": 2.0,
            "net_expectancy_quote": 0.01,
            "chronological_halves": {"first": 1.0, "second": 1.0},
            "positive_quarters": 6,
            "total_quarters": 6,
            "max_drawdown_fraction": 0.01,
            "expected_shortfall_975_daily_fraction": 0.001,
            "risk_of_ruin": 0.0,
            "net_without_best_trade": 1.0,
            "net_without_best_day": 1.0,
            "net_without_best_week": 1.0,
            "net_without_best_month": 1.0,
            "max_month_share_of_net": 0.2,
            "net_without_best_symbol": 1.0,
        }
        self.assertFalse(selection_checks(metrics, self.floor, 100_000.0)["multiple_testing_adjusted"])
        metrics["deflated_sharpe"] = {
            "interpretable": True,
            "deflated_sharpe_probability": 0.90,
        }
        self.assertFalse(selection_checks(metrics, self.floor, 100_000.0)["multiple_testing_adjusted"])
        metrics["deflated_sharpe"]["deflated_sharpe_probability"] = 0.97
        self.assertTrue(selection_checks(metrics, self.floor, 100_000.0)["multiple_testing_adjusted"])

    def test_quarter_rule_scales_proportionally(self) -> None:
        metrics = {
            "campaigns": 200,
            "net_quote": 1.0,
            "profit_factor": 2.0,
            "net_expectancy_quote": 0.01,
            "chronological_halves": {"first": 1.0, "second": 1.0},
            "positive_quarters": 3,
            "total_quarters": 4,
            "max_drawdown_fraction": 0.01,
            "expected_shortfall_975_daily_fraction": 0.001,
            "risk_of_ruin": 0.0,
            "net_without_best_trade": 1.0,
            "net_without_best_day": 1.0,
            "net_without_best_week": 1.0,
            "net_without_best_month": 1.0,
            "max_month_share_of_net": 0.2,
            "net_without_best_symbol": 1.0,
        }
        self.assertTrue(selection_checks(metrics, self.floor, 100_000.0)["positive_quarters"])
        metrics["positive_quarters"] = 2
        self.assertFalse(selection_checks(metrics, self.floor, 100_000.0)["positive_quarters"])


class TestContractGuards(unittest.TestCase):
    def test_no_leverage_before_confirmation(self) -> None:
        contract = load_contract()
        self.assertFalse(contract["risk"]["leverage_allowed_before_confirmation"])

    def test_no_spot_no_credentials_no_orders(self) -> None:
        contract = load_contract()
        self.assertFalse(contract["spot_allowed"])
        self.assertFalse(contract["credentials_allowed"])
        self.assertFalse(contract["orders_allowed"])

    def test_reinforcement_learning_is_forbidden(self) -> None:
        self.assertFalse(load_contract()["reinforcement_learning_allowed"])

    def test_grid_respects_the_screening_budget(self) -> None:
        contract = load_contract()
        self.assertLessEqual(len(full_grid()), contract["limits"]["max_screening_trials"])

    def test_liquidation_and_book_ticker_are_declared_unavailable(self) -> None:
        contract = load_contract()
        self.assertIn("FUTURES_UM_LIQUIDATION_SNAPSHOT", contract["unavailable_sources"])
        self.assertIn("FUTURES_UM_BOOK_TICKER", contract["unavailable_sources"])

    def test_terminal_states_are_exactly_the_authorised_five(self) -> None:
        contract = load_contract()
        self.assertEqual(len(contract["terminal_states"]), 5)
        self.assertIn("B33_ECONOMIC_NO_PASS_AFTER_NEW_INFORMATION_SEARCH", contract["terminal_states"])


class TestMetrics(unittest.TestCase):
    def test_metrics_survive_an_empty_replay(self) -> None:
        from b33flow.replay import ReplayResult

        empty = ReplayResult(
            campaigns=[], daily_pnl={}, actions={}, abstentions=0,
            fill_requests=0, filled_requests=0, partial_requests=0,
            cancelled_quote=0.0, reference_capital=100_000.0, scenario="ADVERSE",
        )
        metrics = compute_metrics(empty)
        self.assertEqual(metrics["campaigns"], 0)
        self.assertEqual(metrics["net_quote"], 0.0)
        self.assertEqual(metrics["taker_fill_fraction"], 1.0)
        self.assertEqual(metrics["maker_fill_fraction"], 0.0)


if __name__ == "__main__":
    unittest.main()


class TestEvidenceSerialisation(unittest.TestCase):
    """Evidence that cannot be written is not evidence."""

    def test_numpy_scalars_never_block_an_artifact(self) -> None:
        from b33flow.contracts import canonical_json_bytes

        payload = {
            "bool": np.bool_(True),
            "float": np.float32(1.5),
            "int": np.int64(7),
            "nested": {"checks": {"a": np.bool_(False)}},
        }
        decoded = json.loads(canonical_json_bytes(payload))
        self.assertIs(decoded["bool"], True)
        self.assertAlmostEqual(decoded["float"], 1.5)
        self.assertEqual(decoded["int"], 7)
        self.assertIs(decoded["nested"]["checks"]["a"], False)

    def test_unserialisable_objects_still_raise(self) -> None:
        from b33flow.contracts import canonical_json_bytes

        with self.assertRaises(TypeError):
            canonical_json_bytes({"bad": object()})

    def test_selection_checks_return_plain_bools(self) -> None:
        from b33flow.contracts import canonical_json_bytes

        metrics = {
            "campaigns": 200,
            "net_quote": np.float64(1.0),
            "profit_factor": np.float64(2.0),
            "net_expectancy_quote": np.float64(0.01),
            "chronological_halves": {"first": 1.0, "second": 1.0},
            "positive_quarters": 6,
            "total_quarters": 6,
            "max_drawdown_fraction": np.float64(0.01),
            "expected_shortfall_975_daily_fraction": np.float64(0.001),
            "risk_of_ruin": np.float64(0.0),
            "net_without_best_trade": np.float64(1.0),
            "net_without_best_day": np.float64(1.0),
            "net_without_best_week": np.float64(1.0),
            "net_without_best_month": np.float64(1.0),
            "max_month_share_of_net": 0.2,
            "net_without_best_symbol": np.float64(1.0),
        }
        checks = selection_checks(metrics, load_contract()["selection_floor"], 100_000.0)
        self.assertTrue(all(type(v) is bool for v in checks.values()))
        canonical_json_bytes(checks)
