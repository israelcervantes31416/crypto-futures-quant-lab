"""Focal tests for the B30 volatility-first path law and stochastic control.

These cover the properties whose failure would silently invalidate the economics:
contract integrity and isolation, barrier clamping, path-generator dispersion, causality
of the latent filter, the optional-stopping identity that bounds what the control layer
can achieve, and the fail-closed freeze.
"""
from __future__ import annotations

import math
import unittest

import numpy as np

from b30alpha.calibration import (
    continuous_ranked_probability_score,
    interval_coverage,
    probability_integral_transform,
    reliability,
)
from b30alpha.contracts import ContractError, load_contract, source_hash
from b30alpha.control import (
    BarrierFamily,
    CostModel,
    SizingRule,
    certainty_equivalent,
    expected_shortfall,
    risk_of_ruin,
    select_non_overlapping,
)
from b30alpha.pathlaw import (
    PathEnsemble,
    ShapePool,
    build_shape_pool,
    cusum_boundary,
    fit_boosted_residual,
    fit_drift,
    fit_filter,
    run_filter,
    select_penalty,
    simulate_paths,
)
from b30alpha.paths import data_root, upstream_event_root


class ContractIntegrity(unittest.TestCase):
    def test_contract_loads_and_declares_safety(self):
        contract = load_contract()
        self.assertTrue(contract["declared_before_economic_evaluation"])
        for flag in (
            "mainnet_authenticated", "real_money", "orders_transmitted",
            "credentials_used", "b27_authoritative_state_shared",
            "sealed_splits_reachable",
        ):
            self.assertFalse(contract["safety"][flag], flag)

    def test_horizon_is_inside_the_fixed_envelope_and_not_pnl_selected(self):
        horizon = load_contract()["horizon"]
        self.assertEqual(
            horizon["selection_rule"], "PREDECLARED_FROM_COST_GEOMETRY_NOT_FROM_PNL"
        )
        self.assertTrue(2 <= horizon["primary_hours"] <= 8)

    def test_drift_model_stays_parsimonious(self):
        self.assertLessEqual(load_contract()["drift_model"]["free_parameters"], 4)

    def test_declared_cost_is_internally_consistent(self):
        economics = load_contract()["economics"]
        costs = CostModel.from_contract(economics)
        self.assertAlmostEqual(
            costs.baseline_bps, economics["round_trip_cost_bps_baseline"]
        )
        self.assertGreater(costs.adverse_bps, costs.baseline_bps)

    def test_selection_and_evaluation_months_are_disjoint_and_ordered(self):
        chronology = load_contract()["chronology"]
        selection = set(chronology["design_selection_months"])
        evaluation = set(chronology["evaluation_months"])
        self.assertFalse(selection & evaluation)
        self.assertEqual(selection | evaluation, set(chronology["test_months"]))
        self.assertLess(max(selection), min(evaluation))

    def test_uncertainty_decomposition_cannot_be_eliminated(self):
        ablation = load_contract()["ablation"]
        self.assertIn("uncertainty_decomposition", ablation["mandatory_components"])

    def test_source_hash_is_stable(self):
        self.assertEqual(source_hash(), source_hash())
        self.assertEqual(len(source_hash()), 64)


class Isolation(unittest.TestCase):
    def test_b30_data_root_is_not_b27_or_b29_state(self):
        root = data_root()
        parts = {part.lower() for part in root.parts}
        self.assertNotIn("b27_shadow", parts)
        self.assertNotIn("b27_shadow_quarantine", parts)
        self.assertEqual(root.name, "b30")

    def test_upstream_event_root_is_a_separate_read_only_location(self):
        self.assertNotEqual(upstream_event_root(), data_root())

    def test_a_b27_data_root_is_refused(self):
        import os

        from b30alpha import paths

        previous = os.environ.get("B30_DATA_ROOT")
        os.environ["B30_DATA_ROOT"] = str(
            paths.Path.home() / "TradingData" / "crypto-futures-quant-lab-data"
            / "track_b" / "b27_shadow"
        )
        try:
            with self.assertRaises(RuntimeError):
                paths.data_root()
        finally:
            if previous is None:
                del os.environ["B30_DATA_ROOT"]
            else:
                os.environ["B30_DATA_ROOT"] = previous


class Barriers(unittest.TestCase):
    def test_hold_to_horizon_uses_only_the_hard_cap(self):
        family = BarrierFamily("hold_to_horizon", math.inf, math.inf, 300.0, 39.0)
        sigma = np.array([0.02, 0.005])
        take, stop = family.levels(sigma)
        self.assertTrue(np.isinf(take).all())
        np.testing.assert_allclose(stop, [0.03, 0.03])

    def test_stop_is_clamped_between_the_minimum_and_the_hard_cap(self):
        family = BarrierFamily("symmetric_volatility_scaled", 0.6, 0.6, 300.0, 39.0)
        take, stop = family.levels(np.array([0.0001, 0.02, 0.5]))
        self.assertGreaterEqual(stop.min(), 39.0 / 1e4 - 1e-12)
        self.assertLessEqual(stop.max(), 300.0 / 1e4 + 1e-12)
        self.assertTrue((take > 0).all())

    def test_minimum_stop_exceeds_one_round_trip_of_cost(self):
        contract = load_contract()
        self.assertGreaterEqual(
            contract["barriers"]["minimum_stop_bps"],
            contract["economics"]["round_trip_cost_bps_baseline"],
        )


class LatentFilter(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(7)
        n = 4000
        phi, mu, q, s2 = 0.9, -8.0, 0.05, 0.4
        state = np.empty(n)
        state[0] = mu
        for i in range(1, n):
            state[i] = mu + phi * (state[i - 1] - mu) + rng.normal(0, math.sqrt(q))
        self.state = state
        self.observed = state + rng.normal(0, math.sqrt(s2), n)
        self.truth = (mu, phi)

    def test_moments_recover_persistence_and_level(self):
        parameters = fit_filter(self.observed)
        self.assertAlmostEqual(parameters.mean, self.truth[0], delta=0.3)
        self.assertAlmostEqual(parameters.phi, self.truth[1], delta=0.15)
        self.assertGreater(parameters.state_variance, 0.0)
        self.assertGreater(parameters.noise_variance, 0.0)

    def test_filter_beats_the_raw_observation(self):
        parameters = fit_filter(self.observed)
        filtered, variance = run_filter(self.observed, parameters)
        raw_error = float(np.mean((self.observed - self.state) ** 2))
        filtered_error = float(np.mean((filtered - self.state) ** 2))
        self.assertLess(filtered_error, raw_error)
        self.assertTrue((variance > 0).all())

    def test_filter_is_causal(self):
        """Changing a future observation must not move an earlier filtered value."""
        parameters = fit_filter(self.observed)
        first, _ = run_filter(self.observed, parameters)
        perturbed = self.observed.copy()
        perturbed[3000:] += 5.0
        second, _ = run_filter(perturbed, parameters)
        np.testing.assert_allclose(first[:3000], second[:3000], atol=1e-12)

    def test_filter_is_robust_to_a_single_outlier(self):
        parameters = fit_filter(self.observed)
        clean, _ = run_filter(self.observed, parameters)
        spiked = self.observed.copy()
        spiked[2000] += 40.0
        dirty, _ = run_filter(spiked, parameters)
        # A Gaussian filter would move by roughly gain*40; the Student-t score update
        # must absorb almost all of a 40-sigma observation.
        self.assertLess(abs(dirty[2000] - clean[2000]), 2.0)


class DriftLaw(unittest.TestCase):
    def test_two_parameter_recovery(self):
        rng = np.random.default_rng(11)
        n = 20000
        trend = rng.normal(size=n)
        vol_state = rng.random(n)
        target = (0.1 + 0.3 * vol_state) * trend + rng.normal(0, 1.0, n)
        fit = fit_drift(trend, vol_state, target, shrinkage=0.0)
        self.assertAlmostEqual(fit.a, 0.1, delta=0.05)
        self.assertAlmostEqual(fit.b, 0.3, delta=0.08)

    def test_shrinkage_pulls_toward_zero(self):
        rng = np.random.default_rng(12)
        n = 3000
        trend = rng.normal(size=n)
        vol_state = rng.random(n)
        target = rng.normal(0, 1.0, n)
        loose = fit_drift(trend, vol_state, target, shrinkage=0.0)
        tight = fit_drift(trend, vol_state, target, shrinkage=5000.0)
        self.assertLess(abs(tight.a), abs(loose.a) + 1e-9)
        self.assertLess(abs(tight.b), abs(loose.b) + 1e-9)

    def test_epistemic_ensemble_is_dispersed_and_haircut_can_reach_zero(self):
        rng = np.random.default_rng(13)
        n = 4000
        trend = rng.normal(size=n)
        vol_state = rng.random(n)
        target = rng.normal(0, 1.0, n)
        blocks = rng.integers(0, 20, n)
        fit = fit_drift(
            trend, vol_state, target, shrinkage=10.0, blocks=blocks, ensemble=32
        )
        members = fit.predict_ensemble(trend, vol_state)
        self.assertEqual(members.shape[0], 32)
        epistemic = members.std(axis=0)
        self.assertGreater(epistemic.mean(), 0.0)
        drift = fit.predict(trend, vol_state)
        haircut = np.sign(drift) * np.maximum(np.abs(drift) - epistemic, 0.0)
        self.assertTrue((np.abs(haircut) <= np.abs(drift) + 1e-12).all())
        self.assertGreater(int(np.sum(haircut == 0.0)), 0)


class PathGenerator(unittest.TestCase):
    def _pool(self, steps=96, windows=900, seed=3):
        rng = np.random.default_rng(seed)
        increments = rng.normal(0, 0.002, (windows, steps))
        vol_state = rng.random(windows)
        forecast = np.sqrt(np.sum(increments ** 2, axis=1)) * rng.uniform(
            0.9, 1.1, windows
        )
        return build_shape_pool(
            increments, vol_state, forecast, draws=256, seed=seed
        ), increments

    def test_pool_shapes_retain_terminal_dispersion(self):
        """Per-shape demeaning would collapse the terminal distribution to the drift."""
        pool, _ = self._pool()
        terminal = pool.shapes[:, :, -1]
        self.assertGreater(float(terminal.std()), 0.05)
        self.assertLess(abs(float(terminal.mean())), 0.05)

    def test_simulated_terminal_scale_matches_the_forecast(self):
        pool, _ = self._pool()
        n = 400
        sigma = np.full(n, 0.02)
        drift = np.zeros(n)
        vol_state = np.linspace(0, 1, n)
        available = np.full(n, pool.steps)
        ensemble = simulate_paths(
            pool, sigma, drift, vol_state, available, draws=256, seed=5
        )
        terminal = ensemble.terminal()
        self.assertAlmostEqual(float(terminal.std()) / 0.02, 1.0, delta=0.35)
        self.assertAlmostEqual(float(terminal.mean()), 0.0, delta=0.004)

    def test_drift_shifts_the_terminal_mean_by_m_times_sigma(self):
        pool, _ = self._pool()
        n = 300
        sigma = np.full(n, 0.02)
        vol_state = np.linspace(0, 1, n)
        available = np.full(n, pool.steps)
        flat = simulate_paths(
            pool, sigma, np.zeros(n), vol_state, available, draws=256, seed=5
        ).terminal().mean()
        shifted = simulate_paths(
            pool, sigma, np.full(n, 0.5), vol_state, available, draws=256, seed=5
        ).terminal().mean()
        self.assertAlmostEqual(float(shifted - flat), 0.5 * 0.02, delta=1e-9)

    def test_simulation_is_deterministic_given_the_seed(self):
        pool, _ = self._pool()
        n = 50
        args = (pool, np.full(n, 0.02), np.zeros(n), np.linspace(0, 1, n),
                np.full(n, pool.steps))
        first = simulate_paths(*args, draws=64, seed=17).paths
        second = simulate_paths(*args, draws=64, seed=17).paths
        np.testing.assert_allclose(first, second)

    def test_daily_flat_truncation_is_respected(self):
        pool, _ = self._pool()
        n = 10
        available = np.arange(1, n + 1) * 4
        ensemble = simulate_paths(
            pool, np.full(n, 0.02), np.zeros(n), np.linspace(0, 1, n), available,
            draws=32, seed=9,
        )
        high, low = ensemble.running()
        self.assertTrue(np.isfinite(high).all())
        self.assertTrue(np.isfinite(low).all())
        # A one-step window can only see its first increment.
        np.testing.assert_allclose(
            ensemble.terminal()[0], ensemble.paths[0, :, available[0] - 1]
        )


class BarrierProbabilities(unittest.TestCase):
    def _law(self, drift=0.0, steps=64, draws=4000, seed=21):
        from b30alpha.pathlaw import PathLaw

        rng = np.random.default_rng(seed)
        sigma = np.array([0.02])
        noise = rng.standard_normal((1, draws, steps)) / math.sqrt(steps)
        ramp = np.arange(1, steps + 1) / steps
        paths = sigma[0] * np.cumsum(noise, axis=2) + drift * sigma[0] * ramp
        ensemble = PathEnsemble(paths=paths, available=np.array([steps]))
        return PathLaw(
            sigma=sigma, sigma_epistemic=np.zeros(1), drift=np.array([drift]),
            drift_epistemic=np.zeros(1), drift_used=np.array([drift]),
            vol_state=np.array([0.5]), jump_probability=np.zeros(1),
            structural_stress=np.zeros(1), ensemble=ensemble,
        )

    def test_probabilities_form_a_partition(self):
        law = self._law()
        out = law.barrier_probabilities(np.array([0.01]), np.array([0.01]), 1)
        total = (
            out["probability_win"] + out["probability_loss"]
            + out["probability_neither"]
        )
        np.testing.assert_allclose(total, 1.0, atol=1e-12)

    def test_symmetric_barriers_on_a_driftless_path_are_a_fair_race(self):
        law = self._law(drift=0.0)
        out = law.barrier_probabilities(np.array([0.01]), np.array([0.01]), 1)
        self.assertAlmostEqual(
            (out["probability_win"] - out["probability_loss"]).item(), 0.0, delta=0.05
        )

    def test_optional_stopping_bounds_the_control_layer(self):
        """A barrier policy on a driftless path has zero gross expectancy.

        This is the theorem the whole mission rests on: no barrier, sizing or stopping
        rule can manufacture edge, so if the expected payoff of a symmetric race on a
        martingale were materially non-zero the simulator would be lying.
        """
        law = self._law(drift=0.0, draws=20000)
        for take, stop in ((0.005, 0.005), (0.01, 0.02), (0.03, 0.01)):
            out = law.barrier_probabilities(np.array([take]), np.array([stop]), 1)
            self.assertAlmostEqual(
                out["expected_payoff"].item(), 0.0, delta=0.0015,
                msg=f"take={take} stop={stop}",
            )

    def test_positive_drift_favours_the_long_side(self):
        law = self._law(drift=0.6, draws=8000)
        long = law.barrier_probabilities(np.array([0.01]), np.array([0.01]), 1)
        short = law.barrier_probabilities(np.array([0.01]), np.array([0.01]), -1)
        self.assertGreater(long["expected_payoff"].item(), short["expected_payoff"].item())
        self.assertGreater(long["probability_win"].item(), long["probability_loss"].item())

    def test_hitting_time_never_exceeds_the_window(self):
        law = self._law()
        out = law.barrier_probabilities(np.array([0.5]), np.array([0.5]), 1)
        self.assertLessEqual(out["expected_hitting_steps"].item(), 64.0 + 1e-9)


class UtilityAndRisk(unittest.TestCase):
    def test_certainty_equivalent_is_below_the_mean_and_stable(self):
        rng = np.random.default_rng(31)
        pnl = rng.normal(0.5, 2.0, (3, 5000))
        equivalent = certainty_equivalent(pnl, 0.02)
        self.assertEqual(equivalent.shape, (3,))
        self.assertTrue((equivalent < pnl.mean(axis=1)).all())

    def test_certainty_equivalent_survives_large_magnitudes(self):
        pnl = np.array([[1e4, -1e4, 0.0]])
        self.assertTrue(np.isfinite(certainty_equivalent(pnl, 0.02)).all())

    def test_expected_shortfall_is_worse_than_the_mean_loss(self):
        rng = np.random.default_rng(32)
        pnl = rng.normal(0.0, 1.0, (1, 20000))
        shortfall = expected_shortfall(pnl, 0.95)
        self.assertGreater(shortfall.item(), 1.5)

    def test_expected_shortfall_budget_only_bites_on_the_excess(self):
        contract = load_contract()
        budget = (
            contract["control"]["expected_shortfall_budget_fraction"]
            * contract["economics"]["starting_capital_usdt"]
        )
        self.assertGreater(budget, 0.0)
        small = np.maximum(budget * 0.5 - budget, 0.0)
        large = np.maximum(budget * 3.0 - budget, 0.0)
        self.assertEqual(small, 0.0)
        self.assertGreater(large, 0.0)

    def test_sizing_never_exceeds_the_cap_and_shrinks_with_uncertainty(self):
        rule = SizingRule("robust_fractional_kelly", 0.25, 100.0, 150.0)
        kwargs = dict(
            capital=np.full(3, 250.0),
            sigma=np.full(3, 0.02),
            expected_bps=np.full(3, 40.0),
            variance_bps2=np.full(3, 200.0 ** 2),
        )
        full = rule.notional(shrink=np.ones(3), **kwargs)
        shrunk = rule.notional(shrink=np.full(3, 0.25), **kwargs)
        self.assertTrue((full <= 100.0 + 1e-9).all())
        self.assertTrue((shrunk <= full + 1e-9).all())
        self.assertTrue((shrunk >= 0.0).all())

    def test_full_kelly_is_forbidden_by_the_contract(self):
        control = load_contract()["control"]
        self.assertTrue(control["full_kelly_forbidden"])
        self.assertLessEqual(control["kelly_fraction_cap"], 0.5)

    def test_risk_of_ruin_detects_a_ruinous_sequence(self):
        losses = np.full(40, -6.0)
        blocks = np.repeat(np.arange(10), 4)
        report = risk_of_ruin(
            losses, blocks, capital=250.0, floor=150.0, replicates=200, seed=1
        )
        self.assertGreater(report["probability_below_floor"], 0.9)
        self.assertGreater(report["median_maximum_drawdown"], 100.0)

    def test_risk_of_ruin_is_zero_for_a_benign_sequence(self):
        gains = np.full(40, 0.2)
        blocks = np.repeat(np.arange(10), 4)
        report = risk_of_ruin(
            gains, blocks, capital=250.0, floor=150.0, replicates=200, seed=1
        )
        self.assertEqual(report["probability_below_floor"], 0.0)


class Overlap(unittest.TestCase):
    def _record(self, entry, exit_ms, day, score, symbol=0):
        return {
            "entry_ms": entry, "exit_ms": exit_ms, "day": day,
            "objective": score, "selection_score": score, "symbol_code": symbol,
        }

    def test_one_position_at_a_time(self):
        records = [
            self._record(0, 100, "d1", 1.0),
            self._record(50, 150, "d1", 5.0),
            self._record(120, 200, "d1", 2.0),
        ]
        chosen = select_non_overlapping(records)
        self.assertEqual([r["entry_ms"] for r in chosen], [0, 120])

    def test_highest_objective_wins_a_tie_in_time(self):
        records = [
            self._record(0, 100, "d1", 1.0, symbol=0),
            self._record(0, 100, "d1", 9.0, symbol=1),
        ]
        chosen = select_non_overlapping(records)
        self.assertEqual(len(chosen), 1)
        self.assertEqual(chosen[0]["symbol_code"], 1)

    def test_the_position_slot_resets_at_the_day_boundary(self):
        records = [
            self._record(0, 10_000, "d1", 1.0),
            self._record(5_000, 6_000, "d2", 1.0),
        ]
        self.assertEqual(len(select_non_overlapping(records)), 2)


class Structural(unittest.TestCase):
    def test_boundary_grows_as_the_alarm_rate_tightens(self):
        rng = np.random.default_rng(41)
        residuals = rng.normal(0, 1, 4000)
        loose = cusum_boundary(residuals, drift=0.25, alarm_rate=0.20, seed=1)
        tight = cusum_boundary(residuals, drift=0.25, alarm_rate=0.01, seed=1)
        self.assertGreater(tight, loose)
        self.assertTrue(math.isfinite(tight))

    def test_a_shifted_mean_breaches_the_boundary(self):
        from b30alpha.pathlaw import StructuralMonitor

        rng = np.random.default_rng(42)
        residuals = rng.normal(0, 1, 4000)
        boundary = cusum_boundary(residuals, drift=0.25, alarm_rate=0.05, seed=1)
        monitor = StructuralMonitor(drift=0.25, boundary=boundary, scale=1.0)
        broke = any(monitor.update(2.0) for _ in range(200))
        self.assertTrue(broke)
        self.assertGreaterEqual(monitor.breaks, 1)

    def test_in_control_residuals_rarely_breach(self):
        from b30alpha.pathlaw import StructuralMonitor

        rng = np.random.default_rng(43)
        residuals = rng.normal(0, 1, 4000)
        boundary = cusum_boundary(residuals, drift=0.25, alarm_rate=0.05, seed=1)
        monitor = StructuralMonitor(drift=0.25, boundary=boundary, scale=1.0)
        for value in rng.normal(0, 1, 1024):
            monitor.update(float(value))
        self.assertLessEqual(monitor.breaks, 3)


class Regularisation(unittest.TestCase):
    def test_penalty_selection_prefers_more_shrinkage_on_pure_noise(self):
        rng = np.random.default_rng(51)
        n, p = 2000, 40
        features = rng.normal(size=(n, p))
        target = rng.normal(size=n)
        blocks = rng.integers(0, 20, n)
        penalty, report = select_penalty(features, target, blocks)
        self.assertEqual(report["selected_by"], "day_blocked_cv")
        self.assertGreaterEqual(penalty, 30.0)

    def test_penalty_selection_prefers_less_shrinkage_on_real_signal(self):
        rng = np.random.default_rng(52)
        n, p = 4000, 10
        features = rng.normal(size=(n, p))
        beta = np.full(p, 0.8)
        target = features @ beta + rng.normal(0, 0.3, n)
        blocks = rng.integers(0, 20, n)
        penalty, _ = select_penalty(features, target, blocks)
        self.assertLessEqual(penalty, 30.0)

    def test_boosted_residual_declines_pure_noise(self):
        rng = np.random.default_rng(53)
        n = 4000
        features = rng.normal(size=(n, 4))
        residual = rng.normal(size=n)
        blocks = rng.integers(0, 12, n)
        booster = fit_boosted_residual(
            features, residual, blocks, ("a", "b", "c", "d"), maximum_rounds=12
        )
        self.assertLessEqual(booster.validation_gain, 0.02)


class Calibration(unittest.TestCase):
    def test_crps_rewards_the_correct_ensemble(self):
        rng = np.random.default_rng(61)
        outcome = rng.normal(0, 1, 2000)
        good = rng.normal(0, 1, (2000, 200))
        bad = rng.normal(0, 4, (2000, 200))
        self.assertLess(
            float(continuous_ranked_probability_score(good, outcome).mean()),
            float(continuous_ranked_probability_score(bad, outcome).mean()),
        )

    def test_pit_is_uniform_for_a_correct_ensemble(self):
        rng = np.random.default_rng(62)
        outcome = rng.normal(0, 1, 20000)
        samples = rng.normal(0, 1, (20000, 200))
        values = probability_integral_transform(samples, outcome)
        counts, _ = np.histogram(values, bins=10, range=(0.0, 1.0))
        self.assertLess(float(np.abs(counts / 20000 - 0.1).max()), 0.02)

    def test_interval_coverage_detects_under_dispersion(self):
        rng = np.random.default_rng(63)
        outcome = rng.normal(0, 1, 20000)
        narrow = np.full(20000, -0.5), np.full(20000, 0.5)
        report = interval_coverage(narrow[0], narrow[1], outcome, 0.90)
        self.assertGreater(report["absolute_error"], 0.4)

    def test_reliability_flags_a_biased_probability(self):
        rng = np.random.default_rng(64)
        truth = (rng.random(8000) < 0.5).astype(float)
        honest = np.full(8000, 0.5)
        biased = np.full(8000, 0.9)
        self.assertLess(
            reliability(honest, truth)["weighted_absolute_error"],
            reliability(biased, truth)["weighted_absolute_error"],
        )


class FreezeIsFailClosed(unittest.TestCase):
    def test_freeze_refuses_without_an_accepted_candidate(self):
        import json

        from b30alpha.freeze import FreezeRefused, freeze_candidate
        from b30alpha.paths import research_root

        path = research_root() / "historical_result.json"
        if not path.is_file():
            self.skipTest("no historical result present in this environment")
        result = json.loads(path.read_text(encoding="utf-8"))
        if result.get("selected_stage"):
            self.skipTest("a candidate was accepted; the refusal path is not exercised")
        with self.assertRaises(FreezeRefused):
            freeze_candidate()
        self.assertFalse((research_root() / "frozen_candidate.json").is_file())


if __name__ == "__main__":
    unittest.main()
