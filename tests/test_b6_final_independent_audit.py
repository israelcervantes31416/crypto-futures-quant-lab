"""Guards focales de la auditoría final y release B6 paper local v0.1.0."""
from __future__ import annotations

import ast
import json
import subprocess
import unittest
from pathlib import Path

from b2data import artifacts as art
from b6paper import public_train, scenarios
from b6paper.replay import FORBIDDEN_SPLITS, ReplayBarSource, ReplayError


ROOT = Path(__file__).resolve().parents[1]
AUDIT_PATH = ROOT / "docs/audits/B6_FINAL_INDEPENDENT_AUDIT_2026-07-22.json"
SCHEMA_PATH = ROOT / "schemas/b6_final_independent_audit.schema.json"
EVIDENCE_PATH = ROOT / "docs/gates/b6/evidence/B6_PAPER_LOCAL_V1_RESULT_2026-07-22.json"
RELEASE_PATH = ROOT / "docs/releases/V0_1_0_PAPER_LOCAL_RELEASE_NOTES.md"
PR6_OID = "f5a416ab2757825814972b1e2962691c107c10d4"
PR7_OID = "f3954d44857eb376a325885f28567b9d8ce63f34"
G5_CLOSURE_OID = "a37d4b7310d09b6e1348c0cb8a8528f47f985786"


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


class AuditArtifactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = load_json(AUDIT_PATH)
        cls.schema = load_json(SCHEMA_PATH)

    def test_audit_validates_against_schema_and_is_canonical(self):
        self.assertEqual(art.validate_json_schema(self.audit, self.schema), [])
        expected = (json.dumps(
            self.audit, sort_keys=True, indent=2, ensure_ascii=True) + "\n").encode("ascii")
        self.assertEqual(AUDIT_PATH.read_bytes(), expected)

    def test_release_approval_has_no_open_blocking_or_major_findings(self):
        self.assertEqual(self.audit["final_verdict"], "PASS")
        self.assertEqual(self.audit["blocking_findings"], 0)
        self.assertEqual(self.audit["major_findings"], 0)
        self.assertEqual(self.audit["findings_open"], 0)
        self.assertEqual(self.audit["full_suite_failures"], 0)
        self.assertEqual(self.audit["full_suite_errors"], 0)
        self.assertGreater(self.audit["full_suite_tests"], 0)

    def test_release_is_strictly_paper_local(self):
        self.assertTrue(self.audit["release_safe_for_paper_local_only"])
        for key in (
                "validation_consumed", "test_consumed", "oos_consumed",
                "testnet_used", "live_used", "real_orders_sent",
                "real_money_used", "profitable_strategy_demonstrated",
                "testnet_authorized", "live_authorized"):
            self.assertIs(self.audit[key], False, key)

    def test_all_mandatory_operational_controls_pass(self):
        for key in (
                "validator_pass", "deterministic_replay_pass", "forced_flat_pass",
                "recovery_pass", "reconciliation_pass", "journal_integrity_pass",
                "public_train_replay_pass", "no_network_path_pass"):
            self.assertIs(self.audit[key], True, key)


class HistoricalIntegrityTests(unittest.TestCase):
    def _is_ancestor(self, ancestor: str, descendant: str) -> bool:
        return subprocess.run(
            ["git", "merge-base", "--is-ancestor", ancestor, descendant],
            cwd=ROOT).returncode == 0

    def test_pr6_pr7_use_immutable_commit_identity(self):
        audit = load_json(AUDIT_PATH)["historical_integrity"]
        self.assertEqual(audit["pr6_head_oid"], PR6_OID)
        self.assertEqual(audit["pr7_head_oid"], PR7_OID)
        self.assertEqual(audit["g5_closure_merge_oid"], G5_CLOSURE_OID)
        self.assertFalse(audit["remote_ref_dependency"])
        for oid in (PR6_OID, PR7_OID, G5_CLOSURE_OID):
            resolved = subprocess.check_output(
                ["git", "rev-parse", oid], cwd=ROOT, text=True).strip()
            self.assertEqual(resolved, oid)
        self.assertTrue(self._is_ancestor(PR6_OID, PR7_OID))
        self.assertTrue(self._is_ancestor(PR7_OID, G5_CLOSURE_OID))

    def test_historical_guards_do_not_use_ephemeral_remote_branches(self):
        source = (ROOT / "tests/test_g5_v2_candidate.py").read_text(encoding="utf-8")
        pr6_ref = "/".join(("origin", "gate", "g5-selection-trial"))
        pr7_ref = "/".join(("origin", "research", "g5-point-in-time-evidence"))
        self.assertNotIn(pr6_ref, source)
        self.assertNotIn(pr7_ref, source)
        self.assertIn(PR6_OID, source)
        self.assertIn(PR7_OID, source)


class IsolationAndDataTests(unittest.TestCase):
    def test_b6paper_has_no_network_imports_or_order_endpoints(self):
        forbidden_imports = {
            "requests", "httpx", "aiohttp", "urllib", "socket", "websocket",
            "websockets", "ccxt", "http", "ssl",
        }
        endpoint_tokens = [
            "".join(("/fapi/v1/", "order")),
            "".join(("/api/v5/", "trade")),
            "".join(("listen", "key")),
            "".join(("api", "_key")),
            "".join(("binance", ".com")),
            "".join(("okx", ".com")),
        ]
        for path in sorted((ROOT / "b6paper").glob("*.py")):
            source = path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(path))
            roots = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    roots.update(alias.name.split(".")[0] for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    roots.add(node.module.split(".")[0])
            self.assertFalse(roots & forbidden_imports, path.name)
            lowered = source.casefold()
            for token in endpoint_tokens:
                self.assertNotIn(token, lowered, path.name)

    def test_validation_test_oos_are_rejected_without_consumption(self):
        self.assertEqual(FORBIDDEN_SPLITS, {"VALIDATION", "TEST", "OOS"})
        record = {
            "symbol": "BTCUSDT", "bar_open_ms": public_train.START_MS,
            "open": "1", "high": "1", "low": "1", "close": "1",
        }
        for split in ("VALIDATION", "TEST", "OOS"):
            with self.subTest(split=split), self.assertRaises(ReplayError):
                ReplayBarSource(
                    [dict(record, split_label=split)], symbols=["BTCUSDT"],
                    interval_ms=public_train.INTERVAL_MS)

    def test_committed_public_train_identity_is_exact(self):
        evidence = load_json(EVIDENCE_PATH)
        flat = next(item for item in evidence["scenarios"]
                    if item["scenario"] == "SCENARIO_FLAT_PUBLIC_REPLAY")
        reference = flat["input_reference"]
        self.assertEqual(reference["dataset_id"], public_train.DATASET_ID)
        self.assertEqual(reference["manifest_sha256"], public_train.MANIFEST_SHA256)
        self.assertEqual(reference["symbols"], ["BTCUSDT", "ETHUSDT"])
        self.assertEqual(reference["interval"], "15m")
        self.assertEqual(reference["split"], "TRAIN")
        self.assertTrue(reference["public_real_bars_used"])
        self.assertFalse(reference["builtin_fixture_used"])

    def test_committed_scenarios_cover_operational_controls(self):
        evidence = load_json(EVIDENCE_PATH)
        by_name = {item["scenario"]: item for item in evidence["scenarios"]}
        self.assertEqual(set(by_name), set(scenarios.SCENARIOS))
        self.assertTrue(all(item["state"] == "PASS" for item in by_name.values()))
        self.assertEqual(
            by_name["SCENARIO_FORCED_FLAT"]["overnight_positions"], 0)
        self.assertTrue(by_name["SCENARIO_KILL_SWITCH"]["kill_switch_state"]["active"])
        reconciliation = by_name["SCENARIO_RECONCILIATION_FAILURE"]
        self.assertEqual(reconciliation["reconciliation_state"], "RECONCILIATION_FAIL")
        self.assertEqual(
            reconciliation["kill_switch_state"]["reason"], "RECONCILIATION_FAIL")
        for name in (
                "SCENARIO_CRASH_AFTER_ORDER_ACCEPTED", "SCENARIO_CRASH_AFTER_FILL",
                "SCENARIO_DETERMINISM"):
            self.assertEqual(by_name[name]["state"], "PASS")


class CanonicalReleaseTests(unittest.TestCase):
    def test_state_roadmap_and_release_are_coherent(self):
        state = (ROOT / "docs/core/CURRENT_STATE.md").read_text(encoding="utf-8")
        roadmap = (ROOT / "docs/roadmap/INTRADAY_AUTOMATION_ROADMAP.md").read_text(
            encoding="utf-8")
        release = RELEASE_PATH.read_text(encoding="utf-8")
        for text in (state, roadmap):
            self.assertIn("FINAL_AUDIT_PASS", text)
            self.assertIn("RELEASE_CANDIDATE_v0.1.0-paper-local", text)
            self.assertIn("B6_PAPER_LOCAL_COMPLETE", text)
            self.assertIn("CLOSED_NO_PASS", text)
        self.assertIn("estrategia rentable no demostrada", release)
        self.assertIn("No autoriza operar capital.", release)
        for forbidden in ("VALIDATION", "TEST", "OOS"):
            self.assertFalse(load_json(AUDIT_PATH)[forbidden.casefold() + "_consumed"])


if __name__ == "__main__":
    unittest.main()
