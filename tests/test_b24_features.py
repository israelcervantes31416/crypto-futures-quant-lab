import unittest

import numpy as np

from b24alpha.features import build_features
from tests.test_b24_replay import synthetic_panel


class B24FeatureCausalityTests(unittest.TestCase):
    def test_future_price_mutation_does_not_change_past_features(self):
        panel = synthetic_panel(bars=4_000)
        original, _ = build_features(panel)
        cutoff = 3_200
        mutated_panel = synthetic_panel(bars=4_000)
        for field in ("open", "high", "low", "close", "mark_close", "index_close"):
            mutated_panel.arrays[field][cutoff + 1:] *= 10.0
        mutated, _ = build_features(mutated_panel)
        for name in original:
            np.testing.assert_allclose(
                original[name][cutoff],
                mutated[name][cutoff],
                equal_nan=True,
                err_msg=name,
            )


if __name__ == "__main__":
    unittest.main()
