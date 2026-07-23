"""B8.4 — pruebas focales de readonly/canary Demo y su evidencia.

No tocan credenciales reales ni la red: usan archivos temporales y mocks. La
ejecución autenticada real (readonly) y el canary quedan fuera de la suite.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import unittest

from b2data import artifacts as art
from b8realtime.demo_auth import (CONFIRMATION_NAME, CONFIRMATION_VALUE,
                                   DemoCredentialError, EnvFileCredentialProvider)

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = REPO_ROOT / "schemas" / "track_b_b8_demo_canary_result.schema.json"
EVIDENCE_PATH = REPO_ROOT / "docs" / "gates" / "b8" / "evidence" / "B8_DEMO_CANARY_RESULT_2026-07-22.json"


def _write_env(directory: str, body: str) -> Path:
    path = Path(directory) / "binance-demo.env"
    path.write_text(body, encoding="utf-8")
    return path


class B8DemoConfirmationFileTests(unittest.TestCase):
    def test_three_variable_file_loads_and_marks_confirmation(self):
        with tempfile.TemporaryDirectory() as temp:
            path = _write_env(
                temp,
                "BINANCE_DEMO_API_KEY=unit-key\n"
                "BINANCE_DEMO_API_SECRET=unit-sec\n"
                f"{CONFIRMATION_NAME}={CONFIRMATION_VALUE}\n",
            )
            provider = EnvFileCredentialProvider(path)
            credentials = provider.load()
            self.assertTrue(provider.confirmation_present)
            self.assertNotIn("unit", repr(credentials))
            self.assertNotIn("unit", str(credentials))

    def test_two_variable_file_still_loads_without_confirmation(self):
        with tempfile.TemporaryDirectory() as temp:
            path = _write_env(
                temp,
                "BINANCE_DEMO_API_KEY=unit-key\nBINANCE_DEMO_API_SECRET=unit-sec\n",
            )
            provider = EnvFileCredentialProvider(path)
            provider.load()
            self.assertFalse(provider.confirmation_present)

    def test_wrong_confirmation_value_is_rejected_fail_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            path = _write_env(
                temp,
                "BINANCE_DEMO_API_KEY=unit-key\n"
                "BINANCE_DEMO_API_SECRET=unit-sec\n"
                f"{CONFIRMATION_NAME}=I_WANT_REAL_MONEY\n",
            )
            with self.assertRaisesRegex(DemoCredentialError, "confirmation token"):
                EnvFileCredentialProvider(path).load()

    def test_duplicate_confirmation_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = _write_env(
                temp,
                "BINANCE_DEMO_API_KEY=unit-key\n"
                "BINANCE_DEMO_API_SECRET=unit-sec\n"
                f"{CONFIRMATION_NAME}={CONFIRMATION_VALUE}\n"
                f"{CONFIRMATION_NAME}={CONFIRMATION_VALUE}\n",
            )
            with self.assertRaises(DemoCredentialError):
                EnvFileCredentialProvider(path).load()

    def test_ambiguous_name_still_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = _write_env(
                temp,
                "BINANCE_API_KEY=prohibited\nBINANCE_DEMO_API_SECRET=x\n",
            )
            with self.assertRaisesRegex(DemoCredentialError, "ambiguous"):
                EnvFileCredentialProvider(path).load()

    def test_export_confirmation_bridges_file_token_to_env(self):
        with tempfile.TemporaryDirectory() as temp:
            path = _write_env(
                temp,
                "BINANCE_DEMO_API_KEY=unit-key\n"
                "BINANCE_DEMO_API_SECRET=unit-sec\n"
                f"{CONFIRMATION_NAME}={CONFIRMATION_VALUE}\n",
            )
            provider = EnvFileCredentialProvider(path)
            provider.load()
            previous = os.environ.get(CONFIRMATION_NAME)
            try:
                os.environ.pop(CONFIRMATION_NAME, None)
                self.assertTrue(provider.export_confirmation())
                self.assertEqual(os.environ.get(CONFIRMATION_NAME), CONFIRMATION_VALUE)
            finally:
                if previous is None:
                    os.environ.pop(CONFIRMATION_NAME, None)
                else:
                    os.environ[CONFIRMATION_NAME] = previous

    def test_export_confirmation_noop_without_file_token(self):
        with tempfile.TemporaryDirectory() as temp:
            path = _write_env(
                temp,
                "BINANCE_DEMO_API_KEY=unit-key\nBINANCE_DEMO_API_SECRET=unit-sec\n",
            )
            provider = EnvFileCredentialProvider(path)
            provider.load()
            previous = os.environ.get(CONFIRMATION_NAME)
            try:
                os.environ.pop(CONFIRMATION_NAME, None)
                self.assertFalse(provider.export_confirmation())
                self.assertIsNone(os.environ.get(CONFIRMATION_NAME))
            finally:
                if previous is not None:
                    os.environ[CONFIRMATION_NAME] = previous


class B8DemoCanaryEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        self.evidence = json.loads(EVIDENCE_PATH.read_text(encoding="utf-8"))

    def test_evidence_validates_against_schema(self):
        errors = art.validate_json_schema(self.evidence, self.schema)
        self.assertEqual(errors, [], f"evidence schema errors: {errors[:5]}")

    def test_readonly_recorded_pass_and_flat(self):
        readonly = self.evidence["readonly"]
        self.assertTrue(readonly["executed"])
        self.assertEqual(readonly["result"], "PASS")
        self.assertEqual(readonly["orders_submitted"], 0)
        self.assertTrue(readonly["positions_flat"])
        self.assertEqual(readonly["open_orders_count"], 0)
        self.assertEqual(readonly["position_mode"], "ONE_WAY")

    def test_canary_not_executed_and_slot_intact(self):
        canary = self.evidence["canary"]
        self.assertFalse(canary["executed"])
        self.assertEqual(canary["attempts_started"], 0)
        self.assertTrue(canary["rerun_allowed"])
        self.assertFalse(canary["exact_once_slot_consumed"])
        self.assertTrue(all(canary["preconditions_met"].values()))

    def test_safety_invariants_all_false_except_flat(self):
        safety = self.evidence["safety_invariants"]
        self.assertFalse(safety["real_money_used"])
        self.assertFalse(safety["mainnet_authenticated_requests"])
        self.assertFalse(safety["mainnet_orders"])
        self.assertFalse(safety["validation_consumed"])
        self.assertFalse(safety["test_consumed"])
        self.assertFalse(safety["oos_consumed"])
        self.assertFalse(safety["economic_strategy_used"])
        self.assertTrue(safety["position_final_flat"])


if __name__ == "__main__":
    unittest.main()
