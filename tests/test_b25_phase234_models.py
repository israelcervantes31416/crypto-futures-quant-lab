"""Phases 2-4: executable labels, honest uncertainty, real stochastic processes.

These tests defend the claims the mission requires B25 to make, in particular that
the state-space layer is not a renamed rolling regression and that the predictive
uncertainty is a calibrated distribution rather than RMSE / sqrt(n).
"""
from __future__ import annotations

import unittest

import numpy as np

from b25engine.calibration import (
    brier_score,
    coverage,
    expected_calibration_error,
    pinball_loss,
)
from b25engine.distribution import (
    PredictiveDistribution,
    ResidualLaw,
    constant_scale,
    fit_mean_model,
    fit_scale_model,
)
from b25engine.labels import build_labels
from b25engine.model import forward_open_return
from b25engine.regime import PageHinkleyConfig, page_hinkley
from b25engine.statespace import SwitchingDLMConfig, run_switching_dlm
from b25engine.synthetic import build_panel
from b25engine.volatility import ewma_volatility, har_components


class ExecutableLabelTest(unittest.TestCase):
    """B24 defect 4: the target was close-to-close but the economics is next-open."""

    def _panel(self):
        bars = 400
        close = np.linspace(100.0, 140.0, bars).reshape(-1, 1)
        # Opens deliberately differ from closes so the two label conventions differ.
        open_ = close * 0.99
        high = np.fmax(open_, close) * 1.01
        low = np.fmin(open_, close) * 0.99
        return build_panel(
            close, symbols=("AAAUSDT",), open_=open_, high=high, low=low
        )

    def test_label_measures_open_to_open_not_close_to_close(self):
        panel = self._panel()
        open_ = panel.field("open")
        close = panel.field("close")
        horizon = 16
        decision = 100
        execution = decision + 1
        forward = forward_open_return(open_.astype(np.float64), horizon)
        executable = forward[execution, 0]
        close_to_close = close[decision + horizon, 0] / close[decision, 0] - 1.0
        self.assertAlmostEqual(
            executable,
            open_[execution + horizon, 0] / open_[execution, 0] - 1.0,
            places=12,
        )
        self.assertNotAlmostEqual(executable, close_to_close, places=6)

    def test_path_labels_are_taken_from_the_holding_window(self):
        panel = self._panel()
        rows = np.array([100, 150], dtype=np.int64)
        stop = np.full((rows.size, 1), 0.05)
        labels = build_labels(panel, rows, stop_fraction=stop, horizons=(16,))
        label = labels[16]
        high = panel.field("high")
        low = panel.field("low")
        open_ = panel.field("open")
        expected_mfe = high[100: 100 + 17, 0].max() / open_[100, 0] - 1.0
        expected_mae = low[100: 100 + 17, 0].min() / open_[100, 0] - 1.0
        self.assertAlmostEqual(label.mfe_fraction[0, 0], expected_mfe, places=10)
        self.assertAlmostEqual(label.mae_fraction[0, 0], expected_mae, places=10)

    def test_stop_hit_label_fires_only_when_the_barrier_is_touched(self):
        bars = 200
        close = np.full((bars, 1), 100.0)
        close[120:, 0] = 50.0  # a 50% collapse well past any plausible stop
        panel = build_panel(close, symbols=("AAAUSDT",))
        rows = np.array([100, 150], dtype=np.int64)
        stop = np.full((rows.size, 1), 0.05)
        labels = build_labels(panel, rows, stop_fraction=stop, horizons=(48,))
        label = labels[48]
        self.assertTrue(bool(label.long_stop_hit[0, 0]))
        self.assertFalse(bool(label.long_stop_hit[1, 0]))
        self.assertTrue(np.isfinite(label.bars_to_adverse_threshold[0, 0]))

    def test_no_label_exceeds_the_absolute_cap(self):
        panel = self._panel()
        rows = np.array([100], dtype=np.int64)
        stop = np.full((1, 1), 0.05)
        with self.assertRaises(Exception):
            build_labels(panel, rows, stop_fraction=stop, horizons=(200,))


class StateSpaceTest(unittest.TestCase):
    """B24 defect 9: a 30-day rolling OLS beta was labelled a dynamic factor."""

    @staticmethod
    def _rolling_beta(asset: np.ndarray, factor: np.ndarray, window: int) -> np.ndarray:
        out = np.full(asset.shape[0], np.nan)
        for index in range(window, asset.shape[0]):
            x = factor[index - window: index]
            y = asset[index - window: index]
            valid = np.isfinite(x) & np.isfinite(y)
            if valid.sum() < window // 2:
                continue
            variance = np.var(x[valid])
            if variance <= 1e-18:
                continue
            out[index] = np.cov(x[valid], y[valid], bias=True)[0, 1] / variance
        return out

    def test_kalman_tracks_a_beta_break_faster_than_rolling_ols(self):
        bars = 6_000
        generator = np.random.default_rng(4)
        factor = generator.standard_normal(bars) * 0.004
        true_beta = np.where(np.arange(bars) < bars // 2, 0.4, 1.8)
        noise = generator.standard_normal(bars) * 0.0015
        asset = true_beta * factor + noise
        returns = np.column_stack([asset, factor, factor * 0.5])
        factor_returns = np.column_stack([factor, np.zeros(bars)])

        state = run_switching_dlm(
            returns,
            factor_returns,
            config=SwitchingDLMConfig(beta_process_variance=1e-6),
        )
        kalman = state.beta_btc[:, 0]
        rolling = self._rolling_beta(asset, factor, 2_880)

        window = slice(bars // 2 + 200, bars // 2 + 1_500)
        kalman_error = np.nanmean(np.abs(kalman[window] - true_beta[window]))
        rolling_error = np.nanmean(np.abs(rolling[window] - true_beta[window]))
        self.assertLess(
            kalman_error,
            rolling_error,
            "the state-space filter must adapt to a break faster than rolling OLS",
        )

    def test_state_uncertainty_grows_when_a_symbol_stops_trading(self):
        bars = 3_000
        generator = np.random.default_rng(9)
        factor = generator.standard_normal(bars) * 0.004
        asset = 1.0 * factor + generator.standard_normal(bars) * 0.001
        asset[1_500:2_500] = np.nan  # a delisting-style blackout
        returns = np.column_stack([asset, factor])
        state = run_switching_dlm(
            returns, np.column_stack([factor, np.zeros(bars)])
        )
        before = state.beta_state_uncertainty[1_499, 0]
        after = state.beta_state_uncertainty[2_499, 0]
        self.assertGreater(
            after, before, "a gap must inflate state uncertainty, not freeze it"
        )

    def test_turbulent_posterior_reacts_to_a_variance_burst(self):
        bars = 6_000
        generator = np.random.default_rng(13)
        factor = generator.standard_normal(bars) * 0.004
        noise = generator.standard_normal(bars) * 0.001
        noise[3_000:3_600] *= 12.0
        asset = factor + noise
        state = run_switching_dlm(
            np.column_stack([asset, factor]),
            np.column_stack([factor, np.zeros(bars)]),
        )
        calm = np.nanmean(state.turbulent_posterior[2_000:2_900, 0])
        burst = np.nanmean(state.turbulent_posterior[3_100:3_600, 0])
        self.assertGreater(burst, calm + 0.10)


class UncertaintyTest(unittest.TestCase):
    """B24 defect 3: RMSE/sqrt(n) plus ensemble MAD is not a predictive interval."""

    def _clustered_sample(self, clusters: int = 200, per_cluster: int = 40):
        """A panel slice: 40 symbols per timestamp sharing both factor and shock.

        The regressor must carry a cluster-common component, not just the error.
        If only the error were shared, the per-cluster score sums would not
        accumulate and clustering would legitimately change nothing -- which is the
        opposite of the real panel, where every symbol at time t loads on the same
        market factor.
        """
        generator = np.random.default_rng(21)
        cluster_ids = np.repeat(np.arange(clusters), per_cluster)
        shared_shock = np.repeat(generator.standard_normal(clusters) * 0.02, per_cluster)
        common_factor = np.repeat(generator.standard_normal(clusters), per_cluster)
        x = generator.standard_normal((clusters * per_cluster, 3)) * 0.3
        x[:, 0] += common_factor
        y = (
            0.001 * x[:, 0]
            + shared_shock
            + generator.standard_normal(x.shape[0]) * 0.002
        )
        return x, y, cluster_ids

    def test_cluster_robust_error_exceeds_the_iid_error_under_clustering(self):
        x, y, clusters = self._clustered_sample()
        model = fit_mean_model(
            x, y, clusters, names=("a", "b", "c"), ridge=1.0, minimum_samples=1_000
        )
        probe = np.zeros((1, 3))
        probe[0, 0] = 1.0
        robust = float(model.mean_standard_error(probe)[0])

        naive = np.full(x.shape[0], 0, dtype=np.int64)
        iid_model = fit_mean_model(
            x,
            y,
            np.arange(x.shape[0]),
            names=("a", "b", "c"),
            ridge=1.0,
            minimum_samples=1_000,
            minimum_clusters=10,
        )
        iid = float(iid_model.mean_standard_error(probe)[0])
        self.assertGreater(
            robust,
            iid * 2.0,
            "ignoring time clustering must understate the standard error",
        )
        del naive

    def test_rmse_over_sqrt_n_cannot_bound_a_return_outcome(self):
        """The B24 term is smaller than the predictive spread by ~sqrt(n).

        B24 subtracted ``residual_rmse / sqrt(n)`` from the point forecast and
        treated the difference as a lower bound on the *return*.  A bound on an
        outcome needs roughly 1.64 predictive standard deviations; the term used is
        the standard error of a mean, which shrinks with the sample size while the
        predictive spread does not.
        """
        x, y, clusters = self._clustered_sample()
        model = fit_mean_model(
            x, y, clusters, names=("a", "b", "c"), ridge=1.0, minimum_samples=1_000
        )
        b24_style = model.residual_scale / np.sqrt(model.samples)
        predictive_bound = 1.6449 * model.residual_scale
        ratio = predictive_bound / b24_style
        self.assertGreater(
            ratio,
            50.0,
            "the B24 term must be shown to be orders of magnitude too small "
            "to bound an outcome",
        )
        self.assertAlmostEqual(ratio / np.sqrt(model.samples), 1.6449, delta=0.01)

    def test_conformal_law_delivers_its_nominal_coverage(self):
        generator = np.random.default_rng(33)
        calibration_residual = generator.standard_normal(20_000) * 0.03
        sigma = np.full(20_000, 0.03)
        law = ResidualLaw.from_residuals(
            calibration_residual, sigma, source="unit-test"
        )
        fresh = generator.standard_normal(40_000) * 0.03
        distribution = PredictiveDistribution(
            mu=np.zeros(40_000),
            sigma=np.full(40_000, 0.03),
            se_mu=np.full(40_000, 0.001),
            law=law,
        )
        report = coverage(
            fresh, distribution.quantile(0.05), distribution.quantile(0.95)
        )
        self.assertAlmostEqual(report["coverage"], 0.90, delta=0.02)

    def test_probability_above_is_calibrated(self):
        generator = np.random.default_rng(41)
        residual = generator.standard_normal(20_000)
        law = ResidualLaw.from_residuals(
            residual, np.ones(20_000), source="unit-test"
        )
        mu = generator.standard_normal(30_000) * 0.01
        sigma = np.full(30_000, 0.02)
        outcome = mu + generator.standard_normal(30_000) * 0.02
        distribution = PredictiveDistribution(
            mu=mu, sigma=sigma, se_mu=np.full(30_000, 0.001), law=law
        )
        threshold = np.zeros(30_000)
        probability = distribution.probability_above(threshold)
        event = (outcome > threshold).astype(float)
        self.assertLess(expected_calibration_error(probability, event), 0.03)
        self.assertLess(brier_score(probability, event), 0.26)

    def test_shrinkage_pulls_a_noisy_mean_toward_zero(self):
        law = ResidualLaw.from_residuals(
            np.random.default_rng(1).standard_normal(5_000),
            np.ones(5_000),
            source="unit-test",
        )
        noisy = PredictiveDistribution(
            mu=np.array([0.001]),
            sigma=np.array([0.02]),
            se_mu=np.array([0.010]),
            law=law,
        )
        confident = PredictiveDistribution(
            mu=np.array([0.001]),
            sigma=np.array([0.02]),
            se_mu=np.array([0.0001]),
            law=law,
        )
        self.assertLess(abs(noisy.shrunk_mean()[0]), abs(confident.shrunk_mean()[0]))
        self.assertLess(abs(noisy.shrunk_mean()[0]), 0.0002)


class ConditionalScaleTest(unittest.TestCase):
    def test_har_scale_beats_a_constant_scale_under_volatility_clustering(self):
        generator = np.random.default_rng(77)
        bars = 40_000
        state = np.exp(np.cumsum(generator.standard_normal(bars) * 0.02) * 0.5)
        state = state / state.mean()
        residual = generator.standard_normal(bars) * 0.02 * state
        design = np.column_stack(
            [
                np.log(state**2),
                np.log(state**2) + generator.standard_normal(bars) * 0.05,
                np.log(state**2) + generator.standard_normal(bars) * 0.10,
                np.log(state**2),
            ]
        )
        har = fit_scale_model(design, residual, kind="HAR")
        flat = constant_scale(residual, design.shape[1])
        har_sigma = har.sigma(design)
        flat_sigma = flat.sigma(design)

        def qlike(sigma: np.ndarray) -> float:
            """The proper loss for a variance forecast; squared error is not."""
            variance = np.maximum(sigma**2, 1e-24)
            return float(np.mean(np.log(variance) + residual**2 / variance))

        self.assertLess(qlike(har_sigma), qlike(flat_sigma))
        # Both are calibrated unconditionally by construction; the whole point of a
        # conditional scale is calibration *within* volatility states.
        self.assertAlmostEqual(float(np.std(residual / har_sigma)), 1.0, delta=0.05)
        buckets = np.quantile(state, [0.0, 0.25, 0.5, 0.75, 1.0])
        slot = np.clip(np.digitize(state, buckets[1:-1]), 0, 3)
        har_error = 0.0
        flat_error = 0.0
        for index in range(4):
            mask = slot == index
            har_error += abs(float(np.std(residual[mask] / har_sigma[mask])) - 1.0)
            flat_error += abs(float(np.std(residual[mask] / flat_sigma[mask])) - 1.0)
        self.assertLess(
            har_error,
            flat_error,
            "the conditional scale must be calibrated within volatility states",
        )

    def test_ewma_volatility_holds_state_across_a_gap(self):
        returns = np.full((500, 1), 0.001)
        returns[200:300, 0] = np.nan
        volatility = ewma_volatility(returns, half_life_bars=48)
        self.assertTrue(np.isfinite(volatility[250, 0]))
        self.assertAlmostEqual(volatility[250, 0], volatility[199, 0], places=9)

    def test_har_components_are_causal(self):
        returns = np.zeros((500, 1))
        returns[400, 0] = 0.5
        components = har_components(returns)
        self.assertAlmostEqual(components["rv_daily"][399, 0], 0.0, places=12)
        self.assertGreater(components["rv_daily"][400, 0], 0.2)


class RegimeTest(unittest.TestCase):
    def test_page_hinkley_detects_a_mean_shift(self):
        bars = 4_000
        generator = np.random.default_rng(5)
        series = generator.standard_normal((bars, 1))
        series[2_000:, 0] += 1.2
        detection = page_hinkley(series, config=PageHinkleyConfig())
        before = float(np.nanmean(detection.break_intensity[1_500:1_950, 0]))
        after = float(np.nanmean(detection.break_intensity[2_200:2_600, 0]))
        self.assertGreater(after, before + 0.20)

    def test_break_intensity_is_bounded(self):
        generator = np.random.default_rng(6)
        series = generator.standard_normal((2_000, 3)) * 10.0
        detection = page_hinkley(series)
        finite = detection.break_intensity[np.isfinite(detection.break_intensity)]
        self.assertGreaterEqual(finite.min(), 0.0)
        self.assertLessEqual(finite.max(), 1.0)


class MetricPrimitiveTest(unittest.TestCase):
    def test_pinball_loss_is_minimised_at_the_true_quantile(self):
        generator = np.random.default_rng(2)
        sample = generator.standard_normal(200_000)
        true_quantile = float(np.quantile(sample, 0.25))
        best = pinball_loss(sample, np.full(sample.size, true_quantile), 0.25)
        worse = pinball_loss(sample, np.full(sample.size, true_quantile + 0.5), 0.25)
        self.assertLess(best, worse)


if __name__ == "__main__":
    unittest.main()
