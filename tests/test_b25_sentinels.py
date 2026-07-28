"""The falsification probes themselves must be correct.

A sentinel that does not actually leak, or a permutation that does not actually
destroy the signal, would silently certify a broken harness.
"""
from __future__ import annotations

import unittest

import numpy as np

from b25engine.campaign import SCALE_DESIGN_NAMES, shift_features_into_the_future
from b25engine.model import block_permute


class FutureShiftTest(unittest.TestCase):
    def test_only_the_named_arrays_move_and_they_move_one_bar(self):
        features = {
            "a": np.arange(20, dtype=np.float32).reshape(10, 2),
            "b": np.arange(100, 120, dtype=np.float32).reshape(10, 2),
        }
        shifted = shift_features_into_the_future(features, ("a",))
        np.testing.assert_array_equal(shifted["b"], features["b"])
        np.testing.assert_array_equal(shifted["a"][:-1], features["a"][1:])
        self.assertTrue(np.isnan(shifted["a"][-1]).all())

    def test_the_original_dictionary_is_not_mutated(self):
        features = {"a": np.arange(20, dtype=np.float32).reshape(10, 2)}
        original = features["a"].copy()
        shift_features_into_the_future(features, ("a",))
        np.testing.assert_array_equal(features["a"], original)

    def test_scale_design_names_are_declared(self):
        self.assertIn("ewma_vol_24h", SCALE_DESIGN_NAMES)
        self.assertIn("log_rv_daily", SCALE_DESIGN_NAMES)


class BlockPermutationTest(unittest.TestCase):
    def test_permutation_preserves_the_multiset_but_moves_blocks(self):
        rows, columns = 500, 4
        target = np.arange(rows * columns, dtype=np.float64)
        permuted = block_permute(target, rows, columns, seed=1)
        self.assertEqual(permuted.size, target.size)
        np.testing.assert_array_equal(np.sort(permuted), np.sort(target))
        self.assertFalse(np.array_equal(permuted, target))

    def test_permutation_keeps_each_timestamp_cross_section_together(self):
        """A whole bar moves as one row, so the cross-section is not scrambled."""
        rows, columns = 400, 5
        target = np.repeat(np.arange(rows, dtype=np.float64), columns)
        permuted = block_permute(target, rows, columns, seed=2)
        reshaped = permuted.reshape(rows, columns)
        for index in range(rows):
            self.assertEqual(len(set(reshaped[index].tolist())), 1)

    def test_permutation_destroys_the_relationship_with_a_feature(self):
        rows, columns = 2_000, 8
        generator = np.random.default_rng(5)
        feature = generator.standard_normal(rows * columns)
        target = 0.9 * feature + generator.standard_normal(rows * columns) * 0.1
        before = abs(float(np.corrcoef(feature, target)[0, 1]))
        after = abs(
            float(
                np.corrcoef(feature, block_permute(target, rows, columns, seed=7))[0, 1]
            )
        )
        self.assertGreater(before, 0.8)
        self.assertLess(after, 0.15)

    def test_permutation_is_deterministic_for_a_given_seed(self):
        rows, columns = 300, 3
        target = np.arange(rows * columns, dtype=np.float64)
        first = block_permute(target, rows, columns, seed=11)
        second = block_permute(target, rows, columns, seed=11)
        np.testing.assert_array_equal(first, second)
        third = block_permute(target, rows, columns, seed=12)
        self.assertFalse(np.array_equal(first, third))


if __name__ == "__main__":
    unittest.main()
