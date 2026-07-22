"""Pruebas focales B6.3 — replay end-to-end y validación de la evidencia.

Offline y deterministas. No red, exchanges, testnet ni live. Los escenarios
prueban infraestructura, no rentabilidad.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from b6paper import config as cfg
from b6paper import scenarios

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs" / "gates" / "b6" / "evidence" / "B6_PAPER_LOCAL_V1_RESULT_2026-07-22.json"
CLOSEOUT = ROOT / "docs" / "gates" / "b6" / "decisions" / "B6_PAPER_LOCAL_V1_CLOSEOUT_2026-07-22.md"

SAFETY_FALSE = (
    "economic_strategy_used", "economic_evaluation_performed", "validation_consumed",
    "test_consumed", "oos_consumed", "network_used", "testnet_used", "live_used",
    "real_orders_sent", "real_money_used",
)


class ScenarioRunnerTests(unittest.TestCase):
    def test_all_mandatory_scenarios_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = scenarios.run_all_scenarios(runs_root=Path(tmp), root=ROOT)
        self.assertTrue(output["all_pass"])
        covered = {item["scenario"] for item in output["scenarios"]}
        self.assertEqual(covered, set(scenarios.SCENARIOS))
        for item in output["scenarios"]:
            self.assertEqual(item["state"], "PASS", f"{item['scenario']}: {item['failures']}")

    def test_flat_public_replay_uses_deterministic_public_window(self):
        window = scenarios.public_window()
        self.assertEqual(len(window), 16)  # 8 barras x 2 símbolos
        self.assertEqual({r["symbol"] for r in window}, set(scenarios.SYMBOLS))
        with tempfile.TemporaryDirectory() as tmp:
            output = scenarios.run_all_scenarios(runs_root=Path(tmp), root=ROOT)
        flat = next(s for s in output["scenarios"] if s["scenario"] == "SCENARIO_FLAT_PUBLIC_REPLAY")
        self.assertEqual(flat["order_count"], 0)
        self.assertEqual(flat["fill_count"], 0)
        self.assertEqual(flat["overnight_positions"], 0)


class EvidenceDocumentTests(unittest.TestCase):
    def setUp(self):
        self.evidence = json.loads(EVIDENCE.read_text(encoding="utf-8"))

    def test_evidence_is_canonical_bytes(self):
        canonical = (json.dumps(self.evidence, sort_keys=True, indent=2, ensure_ascii=True) + "\n").encode("ascii")
        self.assertEqual(EVIDENCE.read_bytes(), canonical)

    def test_evidence_declares_complete_infrastructure_only(self):
        self.assertEqual(self.evidence["schema"], "track-b-b6-paper-local-v1-result")
        self.assertEqual(self.evidence["state"], "COMPLETE")
        self.assertEqual(self.evidence["system_id"], "B6-PAPER-LOCAL-V1")
        self.assertEqual(self.evidence["mode"], "PAPER_LOCAL")
        self.assertIs(self.evidence["b61_foundation_complete"], True)
        self.assertIs(self.evidence["b62_risk_reconciliation_complete"], True)
        self.assertIs(self.evidence["b63_replay_e2e_complete"], True)
        for flag in SAFETY_FALSE:
            self.assertIs(self.evidence[flag], False, flag)

    def test_evidence_covers_all_scenarios_passing(self):
        covered = {s["scenario"] for s in self.evidence["scenarios"]}
        self.assertEqual(covered, set(scenarios.SCENARIOS))
        for s in self.evidence["scenarios"]:
            self.assertEqual(s["state"], "PASS", s["scenario"])
            for key in ("input_content_sha256", "event_count", "order_count", "fill_count",
                        "duplicate_count", "final_positions", "overnight_positions",
                        "kill_switch_state", "reconciliation_state", "artifact_manifest_sha256",
                        "deterministic_content_sha256", "failures"):
                self.assertIn(key, s, f"{s['scenario']} missing {key}")

    def test_evidence_hashes_are_reproducible(self):
        # Recorre los escenarios de nuevo y confirma que los hashes deterministas y
        # de identidad de entrada coinciden con la evidencia comprometida.
        with tempfile.TemporaryDirectory() as tmp:
            fresh = scenarios.run_all_scenarios(runs_root=Path(tmp), root=ROOT)
        fresh_by_id = {s["scenario"]: s for s in fresh["scenarios"]}
        for committed in self.evidence["scenarios"]:
            live = fresh_by_id[committed["scenario"]]
            self.assertEqual(live["input_content_sha256"], committed["input_content_sha256"], committed["scenario"])
            self.assertEqual(live["deterministic_content_sha256"], committed["deterministic_content_sha256"], committed["scenario"])
            self.assertEqual(live["artifact_manifest_sha256"], committed["artifact_manifest_sha256"], committed["scenario"])

    def test_closeout_distinguishes_complete_from_testnet_blocked(self):
        text = CLOSEOUT.read_text(encoding="utf-8")
        self.assertIn("B6_PAPER_LOCAL_COMPLETE", text)
        self.assertIn("B6_TESTNET_BLOCKED", text)
        self.assertIn(cfg.FROZEN_CONFIG_SHA256, text)


if __name__ == "__main__":
    unittest.main()
