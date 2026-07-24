"""Guards focales de la preselección B13A (sin cargar el dataset real)."""
from __future__ import annotations

import unittest

import numpy as np

from b13bot.aggressive import build_decided, load_preregistration


class TestB13APreregistration(unittest.TestCase):
    def test_exactly_four_variants_in_required_order(self):
        document, digest = load_preregistration()
        self.assertEqual(len(digest), 64)
        self.assertEqual(
            [v["variant_id"] for v in document["variants"]],
            ["A_BASELINE_12S", "B_LOWER_THRESHOLD",
             "C_MULTI_WINDOW", "D_RANKED_ENSEMBLE"])
        self.assertEqual(document["data_label"], "KNOWN_HISTORICAL_DEVELOPMENT")
        self.assertFalse(document["oos_claim"])

    def test_multi_window_is_predefined_to_three_hours(self):
        document, _ = load_preregistration()
        variant = document["variants"][2]
        self.assertEqual(variant["day_tsmom"]["hours_utc"], [8, 12, 16])
        self.assertEqual(len(variant["day_tsmom"]["hours_utc"]), 3)

    def test_build_decided_rejects_no_registered_kind(self):
        with self.assertRaises(KeyError):
            build_decided({"kind": "FIFTH_VARIANT"}, {
                "mats": {"close": np.zeros((2, 1))}})


if __name__ == "__main__":
    unittest.main()
