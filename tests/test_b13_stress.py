from __future__ import annotations

import json
import unittest
from pathlib import Path
from unittest import mock

from b13bot import stress


class TestB13StressTape(unittest.TestCase):
    def test_out_of_order_injections_meet_exact_target_despite_gaps(self):
        symbols = ["AAAUSDT", "BBBUSDT"]
        slots = [
            stress.RUN_START_MS + i * stress.M15
            for i in range(96)
        ]
        bars = {
            symbol: {
                slot: {"open_time": slot}
                for slot in (
                    [stress.RUN_START_MS - 2 * stress.M15,
                     stress.RUN_START_MS - stress.M15]
                    + slots
                )
            }
            for symbol in symbols
        }
        gaps = {(symbols[0], slots[20]), (symbols[1], slots[40])}
        targets = {
            "duplicates": 10,
            "out_of_order": 25,
            "timeouts": 5,
            "actual_restarts": 2,
            "recoveries": 5,
        }

        with mock.patch.object(stress, "RUN_DAYS", 1):
            _, stats = stress.build_tape(
                {"bars": bars}, symbols, inject=True, targets=targets,
                gaps_recoverable=gaps, gaps_unrecoverable=set())

        self.assertEqual(stats["ooo_actions"], targets["out_of_order"])

    def test_full_result_meets_exact_mandate_and_is_deterministic(self):
        path = Path(
            "docs/gates/b13/evidence/B13_STRESS_RESULT_2026-07-24.json")
        result = json.loads(path.read_text(encoding="utf-8"))

        self.assertEqual(result["classification"], "STRESS_PASS")
        self.assertEqual(result["failed"], [])
        self.assertEqual(result["repeat"], 2)
        self.assertTrue(result["determinism_two_passes"])
        self.assertTrue(all(result["checks"].values()))
        self.assertGreaterEqual(result["stressed"]["events_delivered"], 500_000)
        self.assertGreaterEqual(result["stressed"]["disconnects"], 5_000)
        self.assertGreaterEqual(result["stressed"]["recoveries_total"], 1_000)
        self.assertGreaterEqual(result["tape_injections"]["dup_actions"], 50_000)
        self.assertGreaterEqual(result["tape_injections"]["ooo_actions"], 10_000)
        self.assertGreaterEqual(result["stressed"]["missing_bars"], 1_000)
        self.assertGreaterEqual(
            result["isolated"]["rate_limits"]["http_429"], 1_000)
        self.assertGreaterEqual(
            result["isolated"]["rate_limits"]["http_418"], 100)
        self.assertGreaterEqual(
            result["isolated"]["execution_lifecycle"]["partial_fills"], 1_000)
        self.assertGreaterEqual(
            result["isolated"]["execution_lifecycle"]["cancel_replace"], 500)


if __name__ == "__main__":
    unittest.main()
