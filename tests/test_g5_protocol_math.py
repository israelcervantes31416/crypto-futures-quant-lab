"""G5: oráculos manuales de dirección, warm-up, sigma, banda y pesos."""
from __future__ import annotations

import math
import statistics
import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import g5_fixtures as fx

from g5eval import protocol
from g5eval.band import band_value
from g5eval.direction import (FLAT, LONG, SHORT, benchmark_state_from_r90,
                              r90_log_return, state_from_r90)
from g5eval.errors import MissingPointInTimeSource
from g5eval.volatility import sigma30
from g5eval.weights import inverse_vol_weights


class DirectionTests(unittest.TestCase):
    def test_r90_manual_oracle(self):
        closes = tuple(Decimal(100) for _ in range(540)) + (Decimal(110),)
        value = r90_log_return(closes, 540, "4h")
        self.assertAlmostEqual(float(value), math.log(110 / 100), places=12)

    def test_warmup_90_days_returns_none(self):
        closes = tuple(Decimal(100) for _ in range(540))
        self.assertIsNone(r90_log_return(closes, 539, "4h"))

    def test_exact_endpoint_is_540_bars(self):
        closes = tuple(Decimal(100 + i) for i in range(600))
        value = r90_log_return(closes, 560, "4h")
        expected = math.log(float(closes[560]) / float(closes[20]))
        self.assertAlmostEqual(float(value), expected, places=12)

    def test_long_when_r90_above_band(self):
        self.assertEqual(state_from_r90(Decimal("0.01"), Decimal("0.001"), True), LONG)

    def test_short_when_r90_below_minus_band(self):
        self.assertEqual(state_from_r90(Decimal("-0.01"), Decimal("0.001"), True), SHORT)

    def test_flat_inside_band_no_hysteresis(self):
        self.assertEqual(state_from_r90(Decimal("0.0005"), Decimal("0.001"), True), FLAT)
        self.assertEqual(state_from_r90(Decimal("-0.0009"), Decimal("0.001"), True), FLAT)

    def test_flat_when_sigma_invalid(self):
        self.assertEqual(state_from_r90(Decimal("0.5"), Decimal("0.001"), False), FLAT)

    def test_band_allows_and_vetoes_entry(self):
        calibration = fx.calibrations()
        band = band_value(calibration.fees["BTCUSDT"], calibration.shortfalls["BTCUSDT"])
        self.assertEqual(band, Decimal("0.0016"))   # 2*fee + 2*p90
        self.assertEqual(state_from_r90(Decimal("0.0017"), band, True), LONG)
        self.assertEqual(state_from_r90(Decimal("0.0015"), band, True), FLAT)

    def test_benchmark_no_band_sign_rule(self):
        self.assertEqual(benchmark_state_from_r90(Decimal("0.0001"), True), LONG)
        self.assertEqual(benchmark_state_from_r90(Decimal("-0.0001"), True), SHORT)
        self.assertEqual(benchmark_state_from_r90(Decimal(0), True), FLAT)
        self.assertEqual(benchmark_state_from_r90(Decimal("0.5"), False), FLAT)


class SigmaTests(unittest.TestCase):
    def test_sigma30_manual_oracle(self):
        closes = tuple(fx.wobble(181))
        sigma = sigma30(closes, 180, "4h")
        log_returns = [math.log(float(closes[i + 1]) / float(closes[i]))
                       for i in range(180)]
        self.assertAlmostEqual(float(sigma), statistics.stdev(log_returns), places=12)

    def test_sigma30_requires_full_window(self):
        closes = tuple(Decimal(100) for _ in range(180))
        self.assertIsNone(sigma30(closes, 179, "4h"))

    def test_sigma30_zero_variance_is_invalid(self):
        closes = tuple(Decimal(100) for _ in range(181))
        self.assertIsNone(sigma30(closes, 180, "4h"))

    def test_sigma30_nonpositive_close_is_invalid(self):
        closes = tuple(fx.wobble(181))
        closes = closes[:50] + (Decimal(0),) + closes[51:]
        self.assertIsNone(sigma30(closes, 180, "4h"))


class WeightTests(unittest.TestCase):
    def test_two_actives_manual_oracle(self):
        weights = inverse_vol_weights(
            {"BTCUSDT": LONG, "ETHUSDT": SHORT},
            {"BTCUSDT": Decimal("0.01"), "ETHUSDT": Decimal("0.02")})
        self.assertAlmostEqual(float(weights["BTCUSDT"]), 2 / 3, places=12)
        self.assertAlmostEqual(float(weights["ETHUSDT"]), -1 / 3, places=12)
        gross = abs(weights["BTCUSDT"]) + abs(weights["ETHUSDT"])
        self.assertAlmostEqual(float(gross), 1.0, places=20)

    def test_single_active_gets_unit_weight(self):
        weights = inverse_vol_weights(
            {"BTCUSDT": LONG, "ETHUSDT": FLAT},
            {"BTCUSDT": Decimal("0.05"), "ETHUSDT": Decimal("0.02")})
        self.assertEqual(weights["BTCUSDT"], Decimal(1))
        self.assertEqual(weights["ETHUSDT"], Decimal(0))

    def test_ineligible_symbol_weight_zero(self):
        weights = inverse_vol_weights(
            {"BTCUSDT": LONG, "ETHUSDT": FLAT},
            {"BTCUSDT": Decimal("0.05"), "ETHUSDT": None})
        self.assertEqual(weights["ETHUSDT"], Decimal(0))

    def test_both_ineligible_all_zero(self):
        weights = inverse_vol_weights({"BTCUSDT": FLAT, "ETHUSDT": FLAT},
                                      {"BTCUSDT": None, "ETHUSDT": None})
        self.assertEqual(set(weights.values()), {Decimal(0)})


class BandProvenanceTests(unittest.TestCase):
    def test_missing_fee_source_blocks(self):
        empty = fx.CostCalibrationSet()
        with self.assertRaises(MissingPointInTimeSource) as ctx:
            empty.require_fee("BTCUSDT", fx.T0)
        self.assertEqual(ctx.exception.code, "G5-BLK-001")

    def test_missing_shortfall_blocks(self):
        empty = fx.CostCalibrationSet()
        with self.assertRaises(MissingPointInTimeSource) as ctx:
            empty.require_shortfall("BTCUSDT", fx.T0, fx.T0, fx.T0 + fx.DAY_MS)
        self.assertEqual(ctx.exception.code, "G5-BLK-002")

    def test_shortfall_outside_development_blocks(self):
        calibration = fx.calibrations(window=(fx.T0 + 100 * fx.DAY_MS,
                                              fx.T0 + 101 * fx.DAY_MS))
        with self.assertRaises(MissingPointInTimeSource):
            calibration.require_shortfall("BTCUSDT", fx.T0 + 200 * fx.DAY_MS,
                                          fx.T0, fx.T0 + 50 * fx.DAY_MS)

    def test_shortfall_after_decision_blocks(self):
        calibration = fx.calibrations(window=(fx.T0, fx.T0 + 10 * fx.DAY_MS))
        with self.assertRaises(MissingPointInTimeSource):
            calibration.require_shortfall("BTCUSDT", fx.T0 + fx.DAY_MS,
                                          fx.T0, fx.T0 + 50 * fx.DAY_MS)


class SeedTests(unittest.TestCase):
    def test_bootstrap_seed_matches_sha256_oracle(self):
        import hashlib
        digest = hashlib.sha256(b"G2-CRYPTO-PERP-MVP|O-11|v0.2").digest()
        self.assertEqual(protocol.bootstrap_seed(),
                         int.from_bytes(digest[:8], "big"))

    def test_control_seed_is_per_symbol_and_deterministic(self):
        import hashlib
        digest = hashlib.sha256(b"G2-CRYPTO-PERP-MVP|O-10|BTCUSDT|v0.2").digest()
        self.assertEqual(protocol.control_seed("BTCUSDT"),
                         int.from_bytes(digest[:8], "big"))
        self.assertNotEqual(protocol.control_seed("BTCUSDT"),
                            protocol.control_seed("ETHUSDT"))

    def test_protocol_hash_is_stable(self):
        self.assertEqual(protocol.protocol_hash(), protocol.protocol_hash())


if __name__ == "__main__":
    unittest.main()
