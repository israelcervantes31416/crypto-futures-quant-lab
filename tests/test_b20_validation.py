from __future__ import annotations

import unittest

from b20bot.validation import (
    ENGINE_IDS, assert_causal_folds, purged_folds)


class TestB20ValidationContract(unittest.TestCase):
    def test_exact_eight_engine_ablation_contract(self):
        self.assertEqual(len(ENGINE_IDS), 8)
        self.assertEqual(len(set(ENGINE_IDS)), 8)

    def test_walk_forward_is_purged_and_embargoed(self):
        folds = purged_folds(
            20_000, warmup=100, minimum_train=1000,
            count=5, purge=96, embargo=96, maximum_horizon=32)
        assert_causal_folds(folds, maximum_horizon=32)
        self.assertEqual(len(folds), 5)
        for fold in folds:
            self.assertLessEqual(
                fold.train_cutoff + 96 + 96 + 32,
                fold.test_start)

    def test_fold_builder_is_deterministic(self):
        first = purged_folds(10_000, count=4)
        second = purged_folds(10_000, count=4)
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
