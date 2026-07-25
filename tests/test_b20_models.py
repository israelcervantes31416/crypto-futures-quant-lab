from __future__ import annotations

import unittest

import numpy as np

from b20bot.alpha import AlphaEnsemble
from b20bot.models import (
    GradientBoostedStumps, OnlineIsotonicBins, OnlineLogisticRidge,
    ProbabilisticEstimator, RollingConformal, SequentialEWMAChallenger)
from b20bot.regime import RegimeDetector
from b20bot.types import DataQuality, FeatureSnapshot, Regime
from tests.test_b20_alpha import snapshot


class TestRegimeDetector(unittest.TestCase):
    def test_btc_eth_and_breadth_drive_strong_trend(self):
        rows = {}
        for index in range(30):
            symbol = (
                "BTCUSDT" if index == 0 else
                "ETHUSDT" if index == 1 else f"S{index}USDT")
            row = snapshot(symbol, index)
            values = dict(row.values)
            values["return_240m"] = 0.025 if index == 0 else 0.018
            values["return_60m"] = 0.008
            values["relative_volume"] = 1.1
            rows[symbol] = FeatureSnapshot(
                symbol, row.decision_time_ms, values,
                DataQuality.GOOD, 0, ("TEST",))
        regime = RegimeDetector().detect(rows, 1_800_000_000_000)
        self.assertEqual(regime.regime, Regime.STRONG_UPTREND)
        self.assertGreater(regime.confidence, 0.5)
        self.assertTrue(any("btc_4h" in item for item in regime.drivers))

    def test_missing_factor_is_uncertain(self):
        only_eth = {"ETHUSDT": snapshot("ETHUSDT")}
        regime = RegimeDetector().detect(only_eth, 1)
        self.assertEqual(regime.regime, Regime.UNCERTAIN)
        self.assertEqual(regime.transition_probability, 1.0)


class TestModelHierarchy(unittest.TestCase):
    def test_online_logistic_learns(self):
        model = OnlineLogisticRidge(2, learning_rate=0.2)
        before = model.predict_proba([1, 1])
        for _ in range(100):
            model.update([1, 1], 1)
            model.update([-1, -1], 0)
        self.assertGreater(model.predict_proba([1, 1]), before)
        self.assertLess(model.predict_proba([-1, -1]), 0.5)

    def test_tabular_stumps_beat_constant_direction(self):
        x = np.array([[-2], [-1], [-0.5], [0.5], [1], [2]], dtype=float)
        y = np.array([0, 0, 0, 1, 1, 1], dtype=float)
        model = GradientBoostedStumps(
            estimators=20, learning_rate=0.5).fit(x, y)
        probability = model.predict_proba([[-1.5], [1.5]])
        self.assertLess(probability[0], probability[1])

    def test_calibration_conformal_and_sequential_challenger(self):
        calibration = OnlineIsotonicBins(5)
        for index in range(100):
            p = (index + 0.5) / 100
            calibration.update(p, int(p > 0.5))
        self.assertLessEqual(
            calibration.calibrate(0.2), calibration.calibrate(0.8))
        conformal = RollingConformal(alpha=0.1)
        for value in range(100):
            conformal.update(0.0, value / 10_000)
        self.assertGreater(conformal.radius(), 0)
        sequential = SequentialEWMAChallenger()
        sequential.update("BTCUSDT", 0.01)
        self.assertEqual(sequential.role, "SHADOW_CHALLENGER")
        self.assertGreater(sequential.forecast("BTCUSDT")[0], 0)

    def test_forecast_has_probabilities_costs_uncertainty_and_label(self):
        context = {
            "BTCUSDT": snapshot("BTCUSDT", 0),
            "ETHUSDT": snapshot("ETHUSDT", 1),
            "SOLUSDT": snapshot("SOLUSDT", 2),
        }
        regime = RegimeDetector().detect(context, 1_800_000_000_000)
        ensemble = AlphaEnsemble()
        signals = ensemble.evaluate_all(context, regime)["SOLUSDT"]
        score, _ = ensemble.aggregate(signals)
        estimator = ProbabilisticEstimator()
        forecast = estimator.forecast(
            "SOLUSDT", context["SOLUSDT"], signals, score,
            1_800_000_000_000)
        self.assertAlmostEqual(
            forecast.p_long_net + forecast.p_short_net
            + forecast.p_abstain, 1.0)
        self.assertGreaterEqual(forecast.expected_fee, 0)
        self.assertGreaterEqual(forecast.expected_spread, 0)
        self.assertGreaterEqual(forecast.expected_slippage, 0)
        self.assertGreaterEqual(forecast.uncertainty, 0)
        self.assertEqual(
            forecast.evidence_label, "KNOWN_HISTORICAL_DEVELOPMENT")
        self.assertIn("WARMUP", forecast.model_id)


if __name__ == "__main__":
    unittest.main()
