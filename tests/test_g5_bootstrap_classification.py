"""G5: bootstrap estructural congelado y clasificación trivalente exacta."""
from __future__ import annotations

import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from g5eval import protocol
from g5eval.bootstrap import (Sha256Counter, compose_30d, moving_block_bootstrap,
                              percentile_linear)
from g5eval.classification import ClassificationInput, ClassificationResult, classify
from g5eval.errors import ProtocolViolation


class BootstrapContractTests(unittest.TestCase):
    def test_geometric_composition_oracle(self):
        returns = [0.001] * 360 + [0.5]   # cola incompleta se descarta
        composed = compose_30d(returns)
        self.assertEqual(len(composed), 2)
        expected = (1.001 ** 180) - 1
        for value in composed:
            self.assertAlmostEqual(value, expected, places=12)

    def test_constant_series_produces_degenerate_interval(self):
        series = tuple(Decimal("0.001") for _ in range(360))
        result = moving_block_bootstrap(series, replications=50)
        expected = (1.001 ** 180) - 1
        self.assertAlmostEqual(result.lower, expected, places=10)
        self.assertAlmostEqual(result.upper, expected, places=10)
        self.assertEqual(result.n_input, 360)

    def test_direct_4h_mean_is_forbidden_by_contract(self):
        self.assertTrue(protocol.BOOTSTRAP_FORBID_DIRECT_4H_MEAN)
        series = tuple(Decimal("0.001") for _ in range(360))
        result = moving_block_bootstrap(series, replications=10)
        naive_mean = 0.001
        self.assertGreater(result.lower, naive_mean * 10,
                           "la media replicada debe ser 30d compuesta, no media 4h")

    def test_same_seed_reproduces_exactly(self):
        series = tuple(Decimal(str(0.0001 * ((i % 7) - 3))) for i in range(540))
        first = moving_block_bootstrap(series, replications=30)
        second = moving_block_bootstrap(series, replications=30)
        self.assertEqual(first.lower, second.lower)
        self.assertEqual(first.upper, second.upper)
        self.assertEqual(first.seed, protocol.bootstrap_seed())
        self.assertEqual(first.generator, "sha256-counter-v1")

    def test_input_shorter_than_block_fails_closed(self):
        with self.assertRaises(ProtocolViolation):
            moving_block_bootstrap(tuple(Decimal("0.001") for _ in range(179)),
                                   replications=5)

    def test_replications_default_is_frozen_10000(self):
        self.assertEqual(protocol.BOOTSTRAP_REPLICATIONS, 10_000)
        self.assertEqual(protocol.BOOTSTRAP_BLOCK_LENGTH, 180)
        self.assertEqual([str(p) for p in protocol.BOOTSTRAP_PERCENTILES],
                         ["2.5", "97.5"])

    def test_percentile_linear_oracle(self):
        values = [1.0, 2.0, 3.0, 4.0]
        self.assertAlmostEqual(percentile_linear(values, Decimal("50")), 2.5)
        self.assertAlmostEqual(percentile_linear(values, Decimal("2.5")), 1.075)

    def test_prng_rejection_sampling_is_unbiased_bound(self):
        rng = Sha256Counter(1234)
        draws = {rng.next_below(3) for _ in range(64)}
        self.assertEqual(draws, {0, 1, 2})


class ClassificationTests(unittest.TestCase):
    def _inputs(self, **overrides) -> ClassificationInput:
        base = dict(lower95_base=Decimal("0.01"), upper95_base=Decimal("0.05"),
                    observed_mean_base=Decimal("0.03"),
                    mean_delta_k=Decimal("0.002"), adverse_mean=Decimal("0.01"),
                    evaluable_blocks=15,
                    fee_backfill_turnover_fraction=Decimal("0.0"))
        base.update(overrides)
        return ClassificationInput(**base)

    def test_positive_requires_three_simultaneous_conditions(self):
        result = classify(self._inputs())
        self.assertEqual(result.classification, protocol.POSITIVE)
        self.assertTrue(result.experiment_valid)

    def test_negative_only_if_upper_bound_nonpositive(self):
        result = classify(self._inputs(lower95_base=Decimal("-0.05"),
                                       upper95_base=Decimal("-0.001"),
                                       observed_mean_base=Decimal("-0.02")))
        self.assertEqual(result.classification, protocol.NEGATIVE)

    def test_positive_base_below_delta_is_inconclusive(self):
        result = classify(self._inputs(observed_mean_base=Decimal("0.001")))
        self.assertEqual(result.classification, protocol.INCONCLUSIVE)

    def test_adverse_nonpositive_blocks_positive_not_negative(self):
        result = classify(self._inputs(adverse_mean=Decimal("-0.001")))
        self.assertEqual(result.classification, protocol.INCONCLUSIVE)

    def test_less_than_12_blocks_forces_inconclusive(self):
        result = classify(self._inputs(evaluable_blocks=11))
        self.assertEqual(result.classification, protocol.INCONCLUSIVE)

    def test_backfill_over_20_percent_forces_inconclusive_never_negative(self):
        result = classify(self._inputs(
            lower95_base=Decimal("-0.05"), upper95_base=Decimal("-0.01"),
            observed_mean_base=Decimal("-0.02"),
            fee_backfill_turnover_fraction=Decimal("0.21")))
        self.assertEqual(result.classification, protocol.INCONCLUSIVE)

    def test_invalidity_flags_mark_experiment_invalid(self):
        result = classify(self._inputs(invalidity_flags=("costo critico ausente",)))
        self.assertFalse(result.experiment_valid)
        self.assertEqual(result.classification, protocol.INCONCLUSIVE)

    def test_interval_straddling_zero_is_inconclusive(self):
        result = classify(self._inputs(lower95_base=Decimal("-0.01"),
                                       upper95_base=Decimal("0.01"),
                                       observed_mean_base=Decimal("0.0")))
        self.assertEqual(result.classification, protocol.INCONCLUSIVE)

    def test_result_type_is_closed(self):
        self.assertIsInstance(classify(self._inputs()), ClassificationResult)


if __name__ == "__main__":
    unittest.main()
