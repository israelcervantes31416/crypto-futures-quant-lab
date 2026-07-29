from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from b21_1bot.stress import run_stress


class StressTests(unittest.TestCase):
    def test_deterministic_stress_has_no_economic_credit(self):
        with tempfile.TemporaryDirectory() as directory:
            first = run_stress(
                events=2_000, output_root=Path(directory))
            second = run_stress(
                events=2_000, output_root=Path(directory))
        self.assertEqual(first["status"], "PASS")
        self.assertEqual(
            first["event_sha256"], second["event_sha256"])
        self.assertEqual(
            first["classification"], "SYNTHETIC_STRESS_NOT_ALPHA")
        self.assertEqual(first["orders_sent_demo"], 0)
        self.assertFalse(first["economic_credit"])
        self.assertFalse(first["profitable_strategy_demonstrated"])
