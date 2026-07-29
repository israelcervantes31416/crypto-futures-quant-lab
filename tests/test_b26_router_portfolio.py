from __future__ import annotations

import unittest

import numpy as np

from b26engine.portfolio import greedy_select, robust_mean_cvar_select
from b26engine.router import apply_router, fit_router


class B26RouterTests(unittest.TestCase):
    def test_router_uses_all_horizons_and_normalized_oof_weights(self):
        generator = np.random.default_rng(2601)
        horizons, experts, observations, regimes = 4, 3, 1200, 4
        regime = generator.dirichlet(np.ones(regimes), size=observations)
        outcomes = generator.normal(0.0, 0.01, size=(horizons, observations))
        predictions = generator.normal(
            0.0, 0.002, size=(horizons, experts, observations)
        )
        predictions[0, 0] += 0.3 * outcomes[0]
        predictions[2, 1] += 0.2 * outcomes[2]
        costs = np.full(observations, 0.0005)
        compatibility = np.ones((regimes, experts))
        fit = fit_router(
            predictions=predictions,
            outcomes=outcomes,
            costs=costs,
            regime_probabilities=regime,
            compatibility=compatibility,
            minimum_effective_samples=50,
        )
        np.testing.assert_allclose(fit.expert_weights.sum(axis=-1), 1.0)
        np.testing.assert_allclose(fit.horizon_weights.sum(axis=-1), 1.0)
        self.assertEqual(fit.diagnostics["fit_source"], "INNER_VALIDATION_OOF_ONLY")
        se = np.full_like(predictions, 0.001)
        sigma = np.full_like(predictions, 0.01)
        mu, se_mu, scale, horizon_weight, diagnostic = apply_router(
            mu=predictions,
            se_mu=se,
            sigma=sigma,
            regime_probabilities=regime,
            fit=fit,
        )
        self.assertEqual(mu.shape, (observations,))
        self.assertTrue(np.isfinite(mu).all())
        np.testing.assert_allclose(horizon_weight.sum(axis=0), 1.0)
        self.assertTrue(diagnostic["all_horizons_jointly_combined"])

    def test_out_of_domain_expert_gets_zero_weight(self):
        generator = np.random.default_rng(2602)
        predictions = generator.normal(size=(4, 2, 600)) * 0.001
        outcomes = generator.normal(size=(4, 600)) * 0.01
        regimes = np.full((600, 2), 0.5)
        compatibility = np.ones((2, 2))
        compatibility[:, 1] = 0.0
        fit = fit_router(
            predictions=predictions,
            outcomes=outcomes,
            costs=np.zeros(600),
            regime_probabilities=regimes,
            compatibility=compatibility,
            minimum_effective_samples=20,
        )
        self.assertTrue((fit.expert_weights[:, :, 1] == 0.0).all())


class B26PortfolioTests(unittest.TestCase):
    def test_robust_optimizer_can_reject_high_mean_tail_risk(self):
        mean = np.array([0.10, 0.08, 0.07])
        scenarios = np.tile(mean, (100, 1))
        scenarios[:10, 0] = -3.0
        robust = robust_mean_cvar_select(
            mean,
            scenarios,
            maximum_positions=2,
            cvar_aversion=1.0,
            concentration_aversion=0.0,
            alpha=0.10,
        )
        self.assertNotIn(0, robust.indices)
        self.assertEqual(greedy_select(mean, maximum_positions=2), (0, 1))

    def test_flat_is_available_when_all_objectives_are_bad(self):
        mean = np.array([-0.1, -0.2])
        scenarios = np.tile(mean, (20, 1))
        choice = robust_mean_cvar_select(mean, scenarios)
        self.assertEqual(choice.indices, ())
        self.assertEqual(choice.objective, 0.0)


if __name__ == "__main__":
    unittest.main()
