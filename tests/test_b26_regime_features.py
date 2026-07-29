from __future__ import annotations

import unittest

import numpy as np

from b26engine.regime import REGIME_INDEX, RegimeConfig, infer_regime
from b26engine.survival import competing_hazards


class B26RegimeTests(unittest.TestCase):
    def test_probabilities_are_causal_normalized_and_non_degenerate(self):
        generator = np.random.default_rng(26)
        returns = generator.normal(0.0, 0.001, size=(1200, 4))
        returns[500:900, 0] += 0.00035
        returns[500:900, 1] -= 0.00040
        active = np.ones_like(returns, dtype=bool)
        result = infer_regime(returns, active=active)
        self.assertLess(
            np.max(np.abs(result.probabilities.sum(axis=-1) - 1.0)), 1e-6
        )
        self.assertGreater(result.diagnostics["nonzero_states"], 2)
        self.assertGreater(
            result.probabilities[800:, 0, REGIME_INDEX["TREND_UP"]].mean(),
            result.probabilities[800:, 0, REGIME_INDEX["TREND_DOWN"]].mean(),
        )
        self.assertGreater(
            result.probabilities[800:, 1, REGIME_INDEX["TREND_DOWN"]].mean(),
            result.probabilities[800:, 1, REGIME_INDEX["TREND_UP"]].mean(),
        )

    def test_same_horizon_scaling_is_invariant_to_return_units(self):
        generator = np.random.default_rng(27)
        returns = generator.normal(0.0, 0.001, size=(900, 2))
        active = np.ones_like(returns, dtype=bool)
        first = infer_regime(returns, active=active)
        second = infer_regime(returns * 100.0, active=active)
        self.assertLess(
            np.nanmax(np.abs(first.probabilities - second.probabilities)), 1e-5
        )

    def test_missing_history_is_unknown_and_not_tradable(self):
        returns = np.full((500, 2), np.nan)
        active = np.ones_like(returns, dtype=bool)
        result = infer_regime(returns, active=active)
        self.assertTrue(
            (
                result.probabilities[
                    :, :, REGIME_INDEX["UNKNOWN"]
                ]
                > 0.4
            ).all()
        )
        self.assertFalse(result.tradable.any())

    def test_future_mutation_changes_only_from_mutation_forward(self):
        generator = np.random.default_rng(28)
        returns = generator.normal(0.0, 0.001, size=(900, 2))
        active = np.ones_like(returns, dtype=bool)
        original = infer_regime(returns, active=active)
        mutated = returns.copy()
        mutated[700:] += 0.01
        changed = infer_regime(mutated, active=active)
        np.testing.assert_array_equal(
            original.probabilities[:700], changed.probabilities[:700]
        )


class B26SurvivalTests(unittest.TestCase):
    def test_hazards_sum_with_survival_and_are_monotone(self):
        low = competing_hazards(
            stop_probability=np.array([0.1]),
            signal_to_noise=np.array([2.0]),
            transition_probability=np.array([0.1]),
            stress_probability=np.array([0.1]),
            liquidity_deterioration=np.array([0.0]),
        )
        high = competing_hazards(
            stop_probability=np.array([0.9]),
            signal_to_noise=np.array([0.0]),
            transition_probability=np.array([0.9]),
            stress_probability=np.array([0.9]),
            liquidity_deterioration=np.array([5.0]),
        )
        self.assertGreater(low.survival[0], high.survival[0])
        for value in (
            low.stop_first
            + low.edge_decay_first
            + low.regime_break_first
            + low.liquidity_break_first
            + low.time_cap_first
            + low.survival
        ):
            self.assertAlmostEqual(float(value), 1.0, places=12)


if __name__ == "__main__":
    unittest.main()
