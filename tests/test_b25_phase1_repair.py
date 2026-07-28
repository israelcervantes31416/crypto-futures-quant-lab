"""Phase 1 gate: the evaluator must tell the statistical truth.

Each test targets exactly one of the audited B24 defects, and the mutation tests
at the bottom re-introduce each defect deliberately and require detection.  The
mission forbids advancing to alpha research until this file passes.
"""
from __future__ import annotations

import hashlib
import json
import unittest

import numpy as np

from b25engine.audit import audit_replay
from b25engine.clock import ABSOLUTE_HARD_CAP_MS, HARD_CAP_BARS, M15_MS
from b25engine.costs import (
    B25CostError,
    BASE_TAKER_EXECUTABLE,
    participation_of,
    plan_size,
    quantize_down,
    steps_off_grid,
)
from b25engine.replay import EvaluationMode, ReplayConfig, run_replay
from b25engine.stats import B25StatsError, cscv_pbo, deflated_sharpe_ratio
from b25engine.synthetic import build_context, build_panel, build_signals, two_folds

SYMBOLS = ("AAAUSDT",)
BARS_PER_FOLD = 96 * 12  # twelve days each


def _kill_then_profit_prices() -> np.ndarray:
    """Fold 0 gaps down hard enough to breach the drawdown kill; fold 1 trends up."""
    total = 8 + 2 * BARS_PER_FOLD
    close = np.full((total, 1), 100.0)
    # Fold 0: a violent gap down every two days, so the first trade is a disaster.
    for day in range(1, 12, 2):
        bar = 8 + day * 96
        close[bar:, 0] *= 0.55
    # Fold 1 restarts at a clean level and trends steadily upward.
    second = 8 + BARS_PER_FOLD
    close[second:, 0] = 100.0 * (
        1.0 + 0.0004 * np.arange(total - second, dtype=np.float64)
    )
    return close


def _config(**overrides) -> ReplayConfig:
    base = dict(
        initial_equity_usdt=5_000.0,
        risk_fraction_per_position=0.02,
        maximum_notional_fraction=0.50,
        maximum_positions=1,
        maximum_same_direction=1,
        maximum_aggregate_absolute_beta=50.0,
        minimum_stop_fraction=0.07,
        maximum_stop_fraction=0.07,
        minimum_notional_usdt=10.0,
    )
    base.update(overrides)
    return ReplayConfig(**base)


def _run(mode: EvaluationMode, *, config: ReplayConfig | None = None, **signal_kwargs):
    close = _kill_then_profit_prices()
    panel = build_panel(close, symbols=SYMBOLS)
    folds = two_folds(BARS_PER_FOLD)
    context = build_context(panel)
    signals = build_signals(panel, folds, mu=0.02, **signal_kwargs)
    result = run_replay(
        panel,
        signals,
        context,
        candidate_id="TEST",
        scenario=BASE_TAKER_EXECUTABLE,
        mode=mode,
        config=config or _config(),
    )
    return panel, context, signals, result


class FoldIsolationTest(unittest.TestCase):
    """B24 defect 1: one global kill switch contaminated every later fold."""

    def test_kill_in_fold_zero_does_not_silence_fold_one(self):
        _, _, _, isolated = _run(EvaluationMode.FOLD_ISOLATED)
        _, _, _, continuous = _run(EvaluationMode.CONTINUOUS_CAPITAL)

        isolated_fold_one = [t for t in isolated.trades if t.fold == 1]
        continuous_fold_one = [t for t in continuous.trades if t.fold == 1]

        self.assertTrue(
            any(t.fold == 0 for t in isolated.trades),
            "fold 0 must trade before it is killed",
        )
        self.assertGreater(
            len(isolated_fold_one),
            0,
            "FOLD_ISOLATED must let fold 1 trade on its own capital",
        )
        self.assertGreater(
            len(isolated_fold_one),
            len(continuous_fold_one),
            "the two modes must differ once fold 0 has been killed",
        )
        self.assertGreater(
            sum(t.net_usdt for t in isolated_fold_one),
            0.0,
            "fold 1 is profitable in isolation by construction",
        )

    def test_every_isolated_fold_starts_from_the_same_equity(self):
        _, _, _, isolated = _run(EvaluationMode.FOLD_ISOLATED)
        values = set(isolated.fold_initial_equity.values())
        self.assertEqual(len(values), 1)
        self.assertAlmostEqual(next(iter(values)), 5_000.0, places=9)

    def test_continuous_mode_carries_capital_forward(self):
        _, _, _, continuous = _run(EvaluationMode.CONTINUOUS_CAPITAL)
        initial = continuous.fold_initial_equity
        self.assertIn(1, initial)
        self.assertLess(
            initial[1], 5_000.0, "continuous capital must inherit fold 0 losses"
        )


class CostDimensionTest(unittest.TestCase):
    """B24 defect 2: a fraction of equity was passed into the impact term."""

    def test_participation_rejects_an_equity_fraction(self):
        with self.assertRaises(B25CostError):
            participation_of(quote_notional=625.0, bar_quote_volume=0.125)

    def test_participation_is_notional_over_quote_volume(self):
        value = participation_of(quote_notional=2_500.0, bar_quote_volume=5_000_000.0)
        self.assertAlmostEqual(value, 0.0005, places=12)

    def test_sizing_pipeline_orders_the_constraints(self):
        plan = plan_size(
            scenario=BASE_TAKER_EXECUTABLE,
            equity=5_000.0,
            price=100.0,
            bar_quote_volume=1.0e9,
            stop_fraction=0.02,
            risk_fraction_per_position=0.0035,
            maximum_notional_fraction=0.125,
            quantity_step=0.001,
            minimum_notional_usdt=100.0,
        )
        # risk/stop = 875 which is below the 625 exposure cap, so risk does not bind.
        self.assertEqual(plan.binding_constraint, "EXPOSURE")
        self.assertAlmostEqual(plan.quote_notional, 625.0, places=6)
        self.assertAlmostEqual(plan.participation, 625.0 / 1.0e9, places=15)

    def test_liquidity_can_bind_before_exposure(self):
        plan = plan_size(
            scenario=BASE_TAKER_EXECUTABLE,
            equity=5_000.0,
            price=100.0,
            bar_quote_volume=100_000.0,
            stop_fraction=0.02,
            risk_fraction_per_position=0.0035,
            maximum_notional_fraction=0.125,
            quantity_step=0.001,
            minimum_notional_usdt=10.0,
        )
        self.assertEqual(plan.binding_constraint, "LIQUIDITY")
        self.assertAlmostEqual(plan.quote_notional, 100.0, places=6)

    def test_pretrade_and_fill_costs_agree_within_estimation_error(self):
        _, _, _, result = _run(EvaluationMode.FOLD_ISOLATED)
        self.assertTrue(result.trades)
        self.assertLess(
            abs(result.diagnostics["cost_estimate_error_bps_mean"]),
            5.0,
            "planned and realised round-trip cost must be the same function",
        )


class QuantizationTest(unittest.TestCase):
    """B24 defect 7: re-flooring a legal quantity reported a step violation."""

    def test_binary_float_does_not_drop_a_step(self):
        self.assertAlmostEqual(quantize_down(0.123, 0.001), 0.123, places=12)
        self.assertAlmostEqual(quantize_down(1.005, 0.001), 1.005, places=12)
        self.assertAlmostEqual(quantize_down(0.0009, 0.001), 0.0, places=12)

    @staticmethod
    def _b24_check(quantity: float, step: float = 0.001) -> bool:
        """The B24 audit test, reproduced verbatim from b24alpha/audit.py."""
        quantized = np.floor(quantity / step + 1e-12) * step
        return bool(np.isclose(quantized, quantity, atol=1e-12))

    def test_b24_check_false_positives_on_a_legal_quantity(self):
        """A quantity B24's own quantizer produced is rejected by B24's own audit.

        Found empirically: notional 497.31426728481154 over price
        15.515077813399182 quantizes to 32.053, whose double representation
        divides to 32052.999999999996, so re-flooring drops one step.
        """
        legal = float(np.floor(497.31426728481154 / 15.515077813399182 / 0.001 + 1e-12) * 0.001)
        self.assertAlmostEqual(legal, 32.053, places=9)
        self.assertFalse(self._b24_check(legal), "expected the B24 false positive")
        self.assertLessEqual(steps_off_grid(quantize_down(legal, 0.001), 0.001), 1e-9)

    def test_b24_check_false_negatives_on_a_real_violation(self):
        """Worse than the false positive: np.isclose's default rtol swamps the step.

        At quantity 50 the tolerance is 5e-4, half the step size; at 10,000 it is
        100 steps.  A genuine half-step violation is silently accepted.
        """
        for magnitude in (50.0, 500.0, 5_000.0, 50_000.0):
            illegal = magnitude + 0.0005
            self.assertTrue(
                self._b24_check(illegal),
                f"expected B24 to wrongly accept {illegal}",
            )
            self.assertGreater(
                steps_off_grid(illegal, 0.001),
                1e-6,
                "the repaired check must flag a half-step violation at any scale",
            )

    def test_repaired_check_is_scale_free_over_the_whole_grid(self):
        step = 0.001
        for units in (1, 123, 32_053, 50_000, 1_234_567):
            legal = quantize_down(units * step, step)
            self.assertLessEqual(steps_off_grid(legal, step), 1e-9)
            self.assertGreater(steps_off_grid(legal + step / 2.0, step), 1e-6)

    def test_genuine_violation_is_still_detected(self):
        self.assertGreater(steps_off_grid(0.1235, 0.001), 0.4)


class ExchangeClockTest(unittest.TestCase):
    """B24 defects 3 and 5: the clock and funding must not depend on data gaps."""

    def _gapped_panel(self):
        total = 8 + 2 * BARS_PER_FOLD
        close = np.full((total, 1), 100.0)
        close[8 + 96:, 0] = 101.0
        # Blank every bar from 20 bars after the first entry until well past the cap.
        first_entry = 8 + 4
        gap = slice(first_entry + 20, first_entry + HARD_CAP_BARS + 40)
        close[gap, 0] = np.nan
        funding = np.zeros((total, 1))
        # A settlement lands inside the blackout: it must still be charged.
        funding[first_entry + 30, 0] = 0.0005
        panel = build_panel(close, symbols=SYMBOLS, funding=funding)
        return panel, first_entry

    def test_no_position_outlives_the_23_hour_cap_across_a_gap(self):
        panel, _ = self._gapped_panel()
        folds = two_folds(BARS_PER_FOLD)
        result = run_replay(
            panel,
            build_signals(panel, folds, mu=0.02),
            build_context(panel),
            candidate_id="GAP",
            scenario=BASE_TAKER_EXECUTABLE,
            mode=EvaluationMode.FOLD_ISOLATED,
            config=_config(),
        )
        self.assertTrue(result.trades)
        worst = max(trade.age_ms for trade in result.trades)
        self.assertLessEqual(
            worst,
            ABSOLUTE_HARD_CAP_MS,
            "a missing bar must not extend a position beyond 23 hours",
        )

    def test_funding_settles_inside_a_blackout(self):
        panel, _ = self._gapped_panel()
        folds = two_folds(BARS_PER_FOLD)
        result = run_replay(
            panel,
            build_signals(panel, folds, mu=0.02),
            build_context(panel),
            candidate_id="GAP",
            scenario=BASE_TAKER_EXECUTABLE,
            mode=EvaluationMode.FOLD_ISOLATED,
            config=_config(),
        )
        self.assertGreater(
            result.diagnostics["funding_events_in_gaps"],
            0,
            "the settlement inside the blackout must have been charged",
        )
        charged = [t for t in result.trades if t.funding_events > 0]
        self.assertTrue(charged)
        self.assertGreater(charged[0].funding_usdt, 0.0)

    def test_frozen_clock_would_have_violated_the_cap(self):
        panel, _ = self._gapped_panel()
        folds = two_folds(BARS_PER_FOLD)
        result = run_replay(
            panel,
            build_signals(panel, folds, mu=0.02),
            build_context(panel),
            candidate_id="GAP",
            scenario=BASE_TAKER_EXECUTABLE,
            mode=EvaluationMode.FOLD_ISOLATED,
            config=_config(mutation_freeze_clock_in_gaps=True),
        )
        stale = result.diagnostics["stale_price_exits"]
        self.assertGreater(
            stale,
            0,
            "with a frozen clock only the unconditional backstop can close the trade",
        )


class LedgerAuditTest(unittest.TestCase):
    def test_audit_recomputes_from_primitives_and_passes(self):
        panel, context, _, result = _run(EvaluationMode.FOLD_ISOLATED)
        report = audit_replay(
            result,
            panel,
            scenario=BASE_TAKER_EXECUTABLE,
            config=_config(),
            context=context,
        )
        self.assertTrue(report["valid"], report)
        self.assertEqual(report["quantity_step_violations"], 0)
        self.assertEqual(report["hard_cap_violations"], 0)
        self.assertEqual(report["same_close_entries"], 0)

    def test_audit_rejects_close_to_close_execution(self):
        close = _kill_then_profit_prices()
        panel = build_panel(close, symbols=SYMBOLS)
        folds = two_folds(BARS_PER_FOLD)
        context = build_context(panel)
        config = _config(mutation_close_to_close_execution=True)
        result = run_replay(
            panel,
            build_signals(panel, folds, mu=0.02),
            context,
            candidate_id="MUT",
            scenario=BASE_TAKER_EXECUTABLE,
            mode=EvaluationMode.FOLD_ISOLATED,
            config=config,
        )
        report = audit_replay(
            result, panel, scenario=BASE_TAKER_EXECUTABLE, config=config, context=context
        )
        self.assertFalse(
            report["valid"],
            "executing at the signal close must be caught by the audit",
        )

    def test_audit_rejects_relaxed_quantization(self):
        close = _kill_then_profit_prices()
        panel = build_panel(close, symbols=SYMBOLS)
        folds = two_folds(BARS_PER_FOLD)
        context = build_context(panel)
        config = _config(mutation_relax_quantization=True)
        result = run_replay(
            panel,
            build_signals(panel, folds, mu=0.02),
            context,
            candidate_id="MUT",
            scenario=BASE_TAKER_EXECUTABLE,
            mode=EvaluationMode.FOLD_ISOLATED,
            config=config,
        )
        report = audit_replay(
            result, panel, scenario=BASE_TAKER_EXECUTABLE, config=config, context=context
        )
        self.assertFalse(
            report["valid"], "a sub-step quantity must be a step violation"
        )

    def test_audit_rejects_equity_fraction_participation(self):
        close = _kill_then_profit_prices()
        panel = build_panel(close, symbols=SYMBOLS)
        folds = two_folds(BARS_PER_FOLD)
        context = build_context(panel)
        config = _config(mutation_participation_as_equity_fraction=True)
        result = run_replay(
            panel,
            build_signals(panel, folds, mu=0.02),
            context,
            candidate_id="MUT",
            scenario=BASE_TAKER_EXECUTABLE,
            mode=EvaluationMode.FOLD_ISOLATED,
            config=config,
        )
        report = audit_replay(
            result, panel, scenario=BASE_TAKER_EXECUTABLE, config=config, context=context
        )
        self.assertFalse(
            report["valid"],
            "an equity fraction in the impact term must not reconcile",
        )

    def test_audit_rejects_funding_skipped_in_gaps(self):
        total = 8 + 2 * BARS_PER_FOLD
        close = np.full((total, 1), 100.0)
        close[8 + 96:, 0] = 101.0
        first_entry = 8 + 4
        close[first_entry + 10: first_entry + 40, 0] = np.nan
        funding = np.zeros((total, 1))
        funding[first_entry + 20, 0] = 0.001
        panel = build_panel(close, symbols=SYMBOLS, funding=funding)
        folds = two_folds(BARS_PER_FOLD)
        context = build_context(panel)
        config = _config(mutation_skip_funding_in_gaps=True)
        result = run_replay(
            panel,
            build_signals(panel, folds, mu=0.02),
            context,
            candidate_id="MUT",
            scenario=BASE_TAKER_EXECUTABLE,
            mode=EvaluationMode.FOLD_ISOLATED,
            config=config,
        )
        report = audit_replay(
            result, panel, scenario=BASE_TAKER_EXECUTABLE, config=config, context=context
        )
        self.assertGreater(
            report["maximum_funding_recomputation_error"],
            0.0,
            "skipping a settlement must break the funding reconciliation",
        )
        self.assertFalse(report["valid"])

    def test_audit_rejects_kill_propagation_in_isolated_mode(self):
        close = _kill_then_profit_prices()
        panel = build_panel(close, symbols=SYMBOLS)
        folds = two_folds(BARS_PER_FOLD)
        context = build_context(panel)
        config = _config(mutation_propagate_kill_across_folds=True)
        result = run_replay(
            panel,
            build_signals(panel, folds, mu=0.02),
            context,
            candidate_id="MUT",
            scenario=BASE_TAKER_EXECUTABLE,
            mode=EvaluationMode.FOLD_ISOLATED,
            config=config,
        )
        report = audit_replay(
            result, panel, scenario=BASE_TAKER_EXECUTABLE, config=config, context=context
        )
        self.assertFalse(
            report["valid"],
            "folds that do not start from the initial equity are not isolated",
        )
        self.assertFalse(report["fold_isolation_valid"])


class DeterminismTest(unittest.TestCase):
    def _fingerprint(self, result) -> str:
        payload = [
            [
                trade.fold,
                trade.symbol,
                trade.side,
                trade.entry_index,
                trade.exit_index,
                round(trade.quantity, 12),
                round(trade.net_usdt, 9),
                trade.exit_reason,
            ]
            for trade in result.trades
        ]
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()

    def test_same_configuration_gives_an_identical_ledger(self):
        _, _, _, first = _run(EvaluationMode.FOLD_ISOLATED)
        _, _, _, second = _run(EvaluationMode.FOLD_ISOLATED)
        self.assertEqual(self._fingerprint(first), self._fingerprint(second))
        self.assertEqual(len(first.trades), len(second.trades))
        np.testing.assert_allclose(first.equity_curve, second.equity_curve)


class MultiplicityTest(unittest.TestCase):
    """B24 defect 8: a leave-one-fold-out ranking was reported as PBO."""

    def test_cscv_refuses_a_single_trial(self):
        with self.assertRaises(B25StatsError):
            cscv_pbo(np.random.default_rng(0).standard_normal((64, 1)))

    def test_cscv_refuses_an_odd_number_of_slices(self):
        with self.assertRaises(B25StatsError):
            cscv_pbo(np.random.default_rng(0).standard_normal((64, 3)), slices=7)

    def test_cscv_reports_high_overfitting_for_pure_noise(self):
        matrix = np.random.default_rng(11).standard_normal((240, 12))
        result = cscv_pbo(matrix, slices=8)
        self.assertEqual(result.combinations, 70)
        self.assertGreater(result.probability_of_backtest_overfitting, 0.25)

    def test_cscv_reports_low_overfitting_for_a_dominant_trial(self):
        generator = np.random.default_rng(5)
        matrix = generator.standard_normal((240, 8)) * 0.2
        matrix[:, 3] += 1.0
        result = cscv_pbo(matrix, slices=8)
        self.assertLess(result.probability_of_backtest_overfitting, 0.10)

    def test_deflated_sharpe_penalises_many_trials(self):
        generator = np.random.default_rng(3)
        returns = generator.standard_normal(500) * 0.01 + 0.0012
        few = deflated_sharpe_ratio(
            returns, trial_sharpes=np.array([0.12, 0.05, 0.02])
        )
        many = deflated_sharpe_ratio(
            returns, trial_sharpes=generator.standard_normal(400) * 0.10
        )
        self.assertGreater(few.deflated_sharpe_ratio, many.deflated_sharpe_ratio)
        self.assertGreater(many.expected_maximum_sharpe, few.expected_maximum_sharpe)


if __name__ == "__main__":
    unittest.main()
