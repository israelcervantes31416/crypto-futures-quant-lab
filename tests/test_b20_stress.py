from __future__ import annotations

import unittest

from b20bot.stress import LEVEL_EVENTS, run_stress


class TestB20Stress(unittest.TestCase):
    def test_quick_stress_is_deterministic_and_fail_closed(self):
        result = run_stress("quick")
        self.assertEqual(result["classification"], "STRESS_PASS")
        self.assertEqual(
            result["events_submitted"], LEVEL_EVENTS["quick"])
        self.assertGreater(result["out_of_order_events"], 0)
        self.assertGreater(result["duplicate_events"], 0)
        self.assertTrue(all(result["checks"].values()))
        self.assertEqual(
            result["pnl_classification"],
            "EXECUTION_STRESS_NOT_ALPHA")
        self.assertFalse(
            result["profitable_strategy_demonstrated"])


if __name__ == "__main__":
    unittest.main()
