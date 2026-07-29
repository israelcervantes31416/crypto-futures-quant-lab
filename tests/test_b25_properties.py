"""Property-based checks over randomised inputs with fixed seeds.

Unit tests pin behaviour at chosen points; these assert invariants that must hold
everywhere in the input space, which is where the interesting failures live (a gap
in an unlucky place, a price that makes the quantity grid awkward, a liquidity
level that makes a different constraint bind).
"""
from __future__ import annotations

import unittest

import numpy as np

from b25engine.clock import ABSOLUTE_HARD_CAP_MS, HARD_CAP_BARS
from b25engine.audit import audit_replay
from b25engine.costs import (
    ADVERSE_EXECUTABLE,
    BASE_TAKER_EXECUTABLE,
    HYBRID_MAKER_TAKER_EXECUTABLE,
    on_step_grid,
    participation_of,
    plan_size,
    quantize_down,
)
from b25engine.replay import EvaluationMode, ReplayConfig, run_replay
from b25engine.synthetic import build_context, build_panel, build_signals, two_folds

SCENARIOS = (BASE_TAKER_EXECUTABLE, HYBRID_MAKER_TAKER_EXECUTABLE, ADVERSE_EXECUTABLE)


class SizingInvariantTest(unittest.TestCase):
    def test_plan_never_breaches_any_of_the_three_caps(self):
        generator = np.random.default_rng(101)
        for _ in range(20_000):
            scenario = SCENARIOS[int(generator.integers(0, len(SCENARIOS)))]
            equity = float(generator.uniform(500.0, 200_000.0))
            price = float(10.0 ** generator.uniform(-4.0, 5.0))
            volume = float(10.0 ** generator.uniform(2.0, 10.0))
            stop = float(generator.uniform(0.005, 0.15))
            risk = float(generator.uniform(0.0005, 0.02))
            exposure = float(generator.uniform(0.02, 0.5))
            step = float(10.0 ** generator.integers(-4, 1))
            plan = plan_size(
                scenario=scenario,
                equity=equity,
                price=price,
                bar_quote_volume=volume,
                stop_fraction=stop,
                risk_fraction_per_position=risk,
                maximum_notional_fraction=exposure,
                quantity_step=step,
                minimum_notional_usdt=10.0,
            )
            if not plan.admissible:
                continue
            tolerance = price * step + 1e-9
            self.assertLessEqual(
                plan.quote_notional, equity * exposure + tolerance, "exposure cap"
            )
            self.assertLessEqual(
                plan.quote_notional,
                equity * risk / stop + tolerance,
                "risk cap",
            )
            self.assertLessEqual(
                plan.quote_notional,
                volume
                * scenario.liquidity_participation_cap
                * scenario.fill_capacity_multiplier
                + tolerance,
                "liquidity cap",
            )
            self.assertTrue(on_step_grid(plan.quantity, step))
            self.assertAlmostEqual(
                plan.participation,
                plan.quote_notional / volume,
                delta=1e-12,
            )

    def test_quantize_down_is_idempotent_and_never_rounds_up(self):
        generator = np.random.default_rng(202)
        for _ in range(50_000):
            value = float(10.0 ** generator.uniform(-5.0, 7.0))
            step = float(10.0 ** generator.integers(-4, 1))
            first = quantize_down(value, step)
            self.assertLessEqual(first, value + step * 1e-9)
            self.assertEqual(
                quantize_down(first, step),
                first,
                f"quantize_down is not idempotent at {value} step {step}",
            )
            self.assertTrue(on_step_grid(first, step))
            # And a genuine half-step violation must still be rejected at any scale.
            self.assertFalse(on_step_grid(first + step / 2.0, step))

    def test_participation_is_monotone_in_notional(self):
        generator = np.random.default_rng(303)
        for _ in range(5_000):
            volume = float(10.0 ** generator.uniform(3.0, 10.0))
            small = float(generator.uniform(1.0, 1_000.0))
            large = small * float(generator.uniform(1.01, 100.0))
            self.assertLess(
                participation_of(quote_notional=small, bar_quote_volume=volume),
                participation_of(quote_notional=large, bar_quote_volume=volume),
            )


class ReplayInvariantTest(unittest.TestCase):
    """Invariants that must hold for any panel, including nasty ones."""

    BARS_PER_FOLD = 96 * 10

    def _random_panel(self, generator):
        total = 8 + 2 * self.BARS_PER_FOLD
        steps = generator.standard_normal(total) * 0.004
        close = 100.0 * np.exp(np.cumsum(steps))
        open_ = close * (1.0 + generator.standard_normal(total) * 0.001)
        high = np.fmax(open_, close) * (
            1.0 + np.abs(generator.standard_normal(total)) * 0.003
        )
        low = np.fmin(open_, close) * (
            1.0 - np.abs(generator.standard_normal(total)) * 0.003
        )
        # Random blackouts, including ones long enough to swallow the hard cap.
        for _ in range(int(generator.integers(1, 6))):
            start = int(generator.integers(8, total - 10))
            length = int(generator.integers(1, HARD_CAP_BARS * 2))
            end = min(total, start + length)
            close[start:end] = np.nan
            open_[start:end] = np.nan
            high[start:end] = np.nan
            low[start:end] = np.nan
        funding = np.zeros(total)
        settlements = generator.integers(8, total, size=int(generator.integers(0, 40)))
        funding[settlements] = generator.standard_normal(settlements.size) * 0.0004
        return build_panel(
            close.reshape(-1, 1),
            symbols=("AAAUSDT",),
            open_=open_.reshape(-1, 1),
            high=high.reshape(-1, 1),
            low=low.reshape(-1, 1),
            funding=funding.reshape(-1, 1),
        )

    def test_no_position_ever_outlives_the_cap_and_the_ledger_always_closes(self):
        generator = np.random.default_rng(404)
        folds = two_folds(self.BARS_PER_FOLD)
        config = ReplayConfig(
            risk_fraction_per_position=0.01,
            maximum_notional_fraction=0.4,
            maximum_positions=1,
            maximum_same_direction=1,
            maximum_aggregate_absolute_beta=50.0,
            minimum_stop_fraction=0.03,
            maximum_stop_fraction=0.09,
            minimum_notional_usdt=10.0,
        )
        traded = 0
        for trial in range(25):
            panel = self._random_panel(generator)
            context = build_context(panel)
            mu = float(generator.choice([-0.03, -0.015, 0.015, 0.03]))
            signals = build_signals(panel, folds, mu=mu, se_mu=0.001, sigma=0.02)
            for mode in (
                EvaluationMode.FOLD_ISOLATED,
                EvaluationMode.CONTINUOUS_CAPITAL,
            ):
                result = run_replay(
                    panel,
                    signals,
                    context,
                    candidate_id=f"PROP{trial}",
                    scenario=BASE_TAKER_EXECUTABLE,
                    mode=mode,
                    config=config,
                )
                traded += len(result.trades)
                for trade in result.trades:
                    self.assertLessEqual(
                        trade.age_ms,
                        ABSOLUTE_HARD_CAP_MS,
                        f"trial {trial}: position lived {trade.age_ms} ms",
                    )
                    self.assertGreater(trade.entry_index, trade.signal_index)
                    self.assertGreater(trade.quantity, 0.0)
                    self.assertTrue(
                        on_step_grid(trade.quantity, config.quantity_step)
                    )
                    self.assertAlmostEqual(
                        trade.net_usdt,
                        trade.gross_usdt
                        - trade.fees_usdt
                        - trade.execution_usdt
                        - trade.funding_usdt,
                        places=9,
                    )
                # The strongest available invariant: the independent audit, which
                # rebuilds every component from panel primitives, must reconcile on
                # an adversarially gappy panel too.
                report = audit_replay(
                    result,
                    panel,
                    scenario=BASE_TAKER_EXECUTABLE,
                    config=config,
                    context=context,
                )
                self.assertTrue(
                    report["valid"],
                    f"trial {trial} mode {mode.value}: {report}",
                )
        self.assertGreater(traded, 0, "the property run must actually trade")

    def test_isolated_folds_are_independent_of_what_happened_before(self):
        """Fold 1's trades must not change when fold 0's prices change."""
        generator = np.random.default_rng(505)
        folds = two_folds(self.BARS_PER_FOLD)
        config = ReplayConfig(
            maximum_positions=1,
            maximum_same_direction=1,
            maximum_aggregate_absolute_beta=50.0,
            minimum_notional_usdt=10.0,
        )
        base = self._random_panel(generator)
        second_start = 8 + self.BARS_PER_FOLD

        def run(panel):
            signals = build_signals(panel, folds, mu=0.02, se_mu=0.001, sigma=0.02)
            return run_replay(
                panel,
                signals,
                build_context(panel),
                candidate_id="IND",
                scenario=BASE_TAKER_EXECUTABLE,
                mode=EvaluationMode.FOLD_ISOLATED,
                config=config,
            )

        first = run(base)
        arrays = {name: value.copy() for name, value in base.arrays.items()}
        for name in ("open", "high", "low", "close"):
            arrays[name][:second_start] *= 0.5
        perturbed = build_panel(
            arrays["close"],
            symbols=base.symbols,
            open_=arrays["open"],
            high=arrays["high"],
            low=arrays["low"],
            funding=arrays["funding_applied"],
        )
        second = run(perturbed)

        def fingerprint(result):
            return [
                (t.entry_index, t.exit_index, t.side, round(t.net_usdt, 9))
                for t in result.trades
                if t.fold == 1
            ]

        self.assertEqual(
            fingerprint(first),
            fingerprint(second),
            "fold 1 must be untouched by fold 0's history in FOLD_ISOLATED",
        )


if __name__ == "__main__":
    unittest.main()
