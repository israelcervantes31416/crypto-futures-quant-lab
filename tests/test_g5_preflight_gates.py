"""G5: preflight fail-closed (bloqueo real y READY sintético), guardias de
gate, seguridad (red/endpoints/testnet/live) y mutación post-freeze."""
from __future__ import annotations

import ast
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import g5_fixtures as fx

from g5eval import protocol
from g5eval.errors import G5Error, GateBlockedG5
from g5eval.preflight import Preflight, gate_execution
from g5eval.pretrial import build_freeze_payload, environment_hash, write_freeze

G5_SOURCES = sorted((ROOT / "g5eval").rglob("*.py"))


class RealRepoBlockerTests(unittest.TestCase):
    """La determinación de bloqueo sobre el repositorio y datos reales."""

    @classmethod
    def setUpClass(cls):
        if not (ROOT / "data/normalized").exists():
            raise unittest.SkipTest("dataset real G3 no presente")
        cls.report = Preflight(ROOT).run()

    def test_verdict_is_blocked(self):
        self.assertEqual(self.report.verdict, "BLOCKED")

    def test_blockers_are_exactly_the_three_missing_pit_sources(self):
        codes = sorted({b.code for b in self.report.blockers})
        self.assertEqual(codes, ["G5-BLK-001", "G5-BLK-002", "G5-BLK-003"])

    def test_every_non_cost_check_passes(self):
        failed = [c.check_id for c in self.report.checks if not c.ok]
        self.assertEqual(sorted(failed), ["cost-fee-point-in-time",
                                          "cost-shortfall-development",
                                          "cost-specs-point-in-time"])

    def test_blockers_cite_frozen_clauses_and_unblock_path(self):
        for blocker in self.report.blockers:
            self.assertIn("frozen", blocker.frozen_clause)
            self.assertTrue(blocker.unblock_requirement.startswith("acto humano"))

    def test_gate_execution_fails_closed_and_preserves_budget(self):
        with self.assertRaises(GateBlockedG5) as ctx:
            gate_execution(self.report)
        self.assertIn("N=1 permanece intacto", str(ctx.exception))

    def test_freeze_is_impossible_while_blocked(self):
        with self.assertRaises(GateBlockedG5):
            build_freeze_payload(
                root=ROOT, report=self.report, branch="gate/g5-selection-trial",
                code_commit="0" * 40, split_manifest_hash="c" * 64,
                g5_config_hash="b" * 64, g4_profile_hash="a" * 64,
                g3_logical_hash="e" * 64, data_manifest_hash="d" * 64,
                timestamp_utc="2026-07-15T00:00:00Z")


def build_synthetic_ready_root(temp: Path) -> Path:
    """Raíz sintética completa donde el preflight alcanza READY."""
    root = temp / "repo"
    for rel in ("docs/gates/g2/frozen", "docs/gates/g3", "docs/gates/g4",
                "docs/gates/g5/authorizations", "configs/g4", "configs/g5",
                "artifacts/g5/registry"):
        (root / rel).mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.md",
                root / "docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.md")
    for rel in ("docs/gates/g3/G3_STATUS.json", "docs/gates/g4/G4_STATUS.json",
                "configs/g4/g4_simulation_profile_v1.json",
                "docs/gates/g5/G5_STATUS.json",
                "docs/gates/g5/authorizations/G5_AUTHORIZATION_2026-07-15.md"):
        shutil.copy(ROOT / rel, root / rel)

    data_root = root / "data"
    cutoff = fx.T0 + 200 * fx.DAY_MS
    n_bars = 200 * 6
    artifacts = {}
    universe = ["BTCUSDT", "ETHUSDT"]
    for symbol in universe:
        bars_4h = [fx.bar_record(symbol, i, "100") for i in range(n_bars)]
        artifacts[f"bars.{symbol}.4h"] = fx.write_artifact(
            data_root, venue="binance_usdm", dataset="bars", symbol=symbol,
            leaf="4h", records=bars_4h)
        spec_record = {
            "venue": "binance_usdm", "symbol": symbol,
            "instrument_id": f"binance_usdm:{symbol}:perp",
            "event_time": fx.T0, "observed_at": fx.T0, "available_time": fx.T0,
            "valid_from": fx.T0, "valid_to": None, "status": "TRADING",
            "tick_size": "0.1", "step_size": "0.001", "min_qty": "0.001",
            "min_notional": "10", "record_id": f"spec.{symbol}",
            "ingested_at": fx.T0, "schema_version": "instrument_specs.v1",
        }
        artifacts[f"instrument_specs.{symbol}"] = fx.write_artifact(
            data_root, venue="binance_usdm", dataset="instrument_specs",
            symbol=symbol, leaf="na", records=[spec_record])

    from g3data.runmanifest import RunManifest
    run_id = "g3run-synthetic-ready"
    manifest = RunManifest(data_root, run_id)
    manifest.create(run_started_at_ms=fx.T0, data_cutoff_ms=cutoff,
                    active_venue="binance_usdm", symbols=universe,
                    intervals=["4h"], config_path="synthetic", config_hash="0" * 64,
                    adapter_versions={"binance_usdm": "fixture/1"}, git_head=None)
    for i in range(4):
        manifest.add_snapshot({"snapshot_id": f"snap-{i}",
                               "source_byte_hash": hashlib.sha256(
                                   f"snap-{i}".encode()).hexdigest()})
    for key, art in artifacts.items():
        manifest.add_normalized({"path": f"normalized/{key}",
                                 "normalized_logical_hash":
                                     art["normalized_logical_hash"]})
    manifest.finish("COMPLETED")
    summary = manifest.logical_summary_hash()

    config = json.loads((ROOT / "configs/g5/g5_evaluation_config.json")
                        .read_text(encoding="utf-8"))
    config["g3_identity"].update({
        "run_id": run_id, "data_cutoff_ms": cutoff,
        "logical_summary_hash": summary, "raw_snapshot_count": 4,
        "normalized_artifact_count": len(artifacts)})
    config["coverage_start_ms"] = fx.T0
    config["expected_artifacts"] = {
        key: {"normalized_logical_hash": art["normalized_logical_hash"],
              "record_count": art["record_count"]}
        for key, art in artifacts.items()}
    provenance = {"source_url": "synthetic-fixture-local", "as_of_utc": "2020-09-01T00:00:00Z",
                  "observed_at_utc": "2020-09-01T00:00:00Z", "sha256": "f" * 64,
                  "venue": "synthetic", "detail": "fixture"}
    config["cost_calibrations"] = {
        "fee_taker": {s: {"taker_rate": "0.0005", "provenance": provenance,
                          "point_in_time": True, "label": None} for s in universe},
        "shortfall_one_way_development": {
            s: {"p50": "0.0001", "p90": "0.0003", "worst": "0.001",
                "sample_window_start_ms": fx.T0,
                "sample_window_end_ms": fx.T0 + fx.DAY_MS,
                "buckets_covered": [0, 1, 2, 3, 4, 5],
                "provenance": provenance} for s in universe},
        "funding_payer_percentiles_development": {"p90": "0.0002", "p99": "0.0005"},
    }
    (root / "configs/g5/g5_evaluation_config.json").write_text(
        json.dumps(config, sort_keys=True, indent=1), encoding="utf-8")
    return root


class SyntheticReadyRootTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = build_synthetic_ready_root(Path(self.temp.name))

    def tearDown(self):
        self.temp.cleanup()

    def test_ready_when_all_pit_sources_exist(self):
        report = Preflight(self.root).run()
        failed = [c for c in report.checks if not c.ok]
        self.assertEqual(report.verdict, "READY",
                         f"failed={[(c.check_id, c.detail) for c in failed]} "
                         f"blockers={[b.code for b in report.blockers]}")
        gate_execution(report)   # no debe lanzar

    def test_corrupted_artifact_blocks(self):
        path = (self.root / "data/normalized/binance_usdm/bars/BTCUSDT"
                / "BTCUSDT.4h.bars.manifest.json")
        data = json.loads(path.read_text(encoding="utf-8"))
        data["normalized_logical_hash"] = "0" * 64
        path.write_text(json.dumps(data, sort_keys=True), encoding="utf-8")
        report = Preflight(self.root).run()
        self.assertEqual(report.verdict, "BLOCKED")

    def test_tampered_frozen_blocks(self):
        frozen = self.root / "docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.md"
        frozen.write_bytes(frozen.read_bytes() + b"\n")
        report = Preflight(self.root).run()
        self.assertEqual(report.verdict, "BLOCKED")
        self.assertIn("frozen-g2-hash",
                      [c.check_id for c in report.checks if not c.ok])

    def test_g4_not_closed_blocks(self):
        status_path = self.root / "docs/gates/g4/G4_STATUS.json"
        status = json.loads(status_path.read_text(encoding="utf-8"))
        status["status"] = "G4_IN_PROGRESS_G5_BLOCKED"
        status["g4_closed"] = False
        status_path.write_text(json.dumps(status, sort_keys=True), encoding="utf-8")
        report = Preflight(self.root).run()
        self.assertEqual(report.verdict, "BLOCKED")


class PostFreezeMutationTests(unittest.TestCase):
    def test_source_tree_hash_detects_any_tracked_mutation(self):
        from g5eval.pretrial import source_tree_hash
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "r"
            repo.mkdir()
            (repo / "a.py").write_text("x = 1\n", encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
            subprocess.run(["git", "add", "a.py"], cwd=repo, check=True)
            first = source_tree_hash(repo)
            second = source_tree_hash(repo)
            self.assertEqual(first, second)
            (repo / "a.py").write_text("x = 2\n", encoding="utf-8")
            self.assertNotEqual(source_tree_hash(repo), first)

    def test_freeze_file_is_never_rewritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            payload = {"schema_version": "g5.pretrial_freeze.v1", "x": 1}
            write_freeze(root, payload, date_utc="2026-07-15")
            with self.assertRaises(G5Error):
                write_freeze(root, payload, date_utc="2026-07-15")

    def test_environment_hash_is_deterministic(self):
        self.assertEqual(environment_hash(), environment_hash())


class SecurityGuardTests(unittest.TestCase):
    FORBIDDEN_IMPORTS = {"socket", "urllib", "http", "requests", "aiohttp",
                         "websocket", "websockets", "ssl", "ftplib", "smtplib"}
    PRIVATE_ENDPOINT = re.compile(
        r"(listenKey|X-MBX-APIKEY|OK-ACCESS-KEY|/fapi/v1/order|/api/v5/trade)",
        re.IGNORECASE)
    SECRET_PATTERN = re.compile(
        r"(api[_-]?key|secret|token|password)\s*[:=]\s*['\"][A-Za-z0-9+/]{16,}",
        re.IGNORECASE)

    def test_no_network_imports_in_g5eval(self):
        for src in G5_SOURCES:
            tree = ast.parse(src.read_text(encoding="utf-8"), filename=str(src))
            imports = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imports.update(alias.name.split(".")[0] for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imports.add(node.module.split(".")[0])
            with self.subTest(module=src.name):
                self.assertFalse(imports & self.FORBIDDEN_IMPORTS,
                                 imports & self.FORBIDDEN_IMPORTS)

    def test_no_private_endpoints_in_g5eval(self):
        for src in G5_SOURCES:
            self.assertIsNone(self.PRIVATE_ENDPOINT.search(
                src.read_text(encoding="utf-8")), src.name)

    def test_no_hardcoded_secrets_in_g5eval(self):
        for src in G5_SOURCES:
            self.assertIsNone(self.SECRET_PATTERN.search(
                src.read_text(encoding="utf-8")), src.name)

    def test_no_testnet_or_live_identifiers(self):
        pattern = re.compile(
            r"def\s+\w*(testnet|live_|send_order|place_order|submit_order)\w*|"
            r"class\s+\w*(Testnet|Live|OrderTransport)\w*")
        for src in G5_SOURCES:
            self.assertIsNone(pattern.search(src.read_text(encoding="utf-8")),
                              src.name)

    def test_wall_clock_free_domain_modules(self):
        boundary = {"cli.py", "preflight.py", "pretrial.py", "registry.py",
                    "splitbuild.py"}
        for src in G5_SOURCES:
            if src.name in boundary:
                continue
            tree = ast.parse(src.read_text(encoding="utf-8"), filename=str(src))
            imports = {alias.name.split(".")[0] for node in ast.walk(tree)
                       if isinstance(node, ast.Import) for alias in node.names}
            imports |= {node.module.split(".")[0] for node in ast.walk(tree)
                        if isinstance(node, ast.ImportFrom) and node.module}
            with self.subTest(module=src.name):
                self.assertFalse(imports & {"time", "datetime", "random"})


class GateStatusGuardTests(unittest.TestCase):
    def test_frozen_g2_intact(self):
        frozen = ROOT / "docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.md"
        digest = hashlib.sha256(frozen.read_bytes()).hexdigest()
        self.assertEqual(digest, protocol.FROZEN_G2_SHA)

    def test_g5_status_invariants(self):
        status = json.loads((ROOT / "docs/gates/g5/G5_STATUS.json")
                            .read_text(encoding="utf-8"))
        self.assertTrue(status["g5_authorized"])
        self.assertEqual(status["authorization_authority"], "USER")
        closed = (status["status"] ==
                  "G5_V2_1_TRIAL_EXECUTED_INCONCLUSIVE_G5_CLOSED_G6_BLOCKED")
        self.assertTrue(status["test_final_locked"])
        self.assertFalse(status["validation_open"])
        self.assertFalse(status["g6_authorized"])
        self.assertEqual(status["g5_closed"], closed)
        self.assertIsNone(status["next_allowed_gate"])
        self.assertFalse(status["testnet_authorized"])
        self.assertFalse(status["live_authorized"])
        self.assertFalse(status["real_money_authorized"])
        self.assertFalse(status["optimization_performed"])
        self.assertEqual(status["allowed_partition"], "development")
        self.assertEqual(status["locked_partitions"], ["validation", "test"])
        self.assertIn(status["status"], {
            "G5_V2_1_CORRECTED_AFTER_ROUND3_PENDING_REFREEZE_AND_REAUDIT_N1_INTACT_G6_BLOCKED",
            "G5_V2_1_CORRECTED_AFTER_ROUND4_PENDING_REFREEZE_AND_REAUDIT_N1_INTACT_G6_BLOCKED",
            "G5_V2_1_REFROZEN_PENDING_FOURTH_INDEPENDENT_AUDIT_N1_INTACT_G6_BLOCKED",
            "G5_V2_1_REFROZEN_PENDING_FIFTH_INDEPENDENT_AUDIT_N1_INTACT_G6_BLOCKED",
            "G5_V2_1_FIFTH_AUDIT_PASSED_N1_INTACT_TRIAL_NOT_AUTHORIZED_G6_BLOCKED",
            "G5_PRETRIAL_FROZEN_G6_BLOCKED",
            "G5_V2_1_TRIAL_EXECUTED_INCONCLUSIVE_G5_CLOSED_G6_BLOCKED",
        })
        self.assertEqual(status["selection_trial_reserved"], closed)
        self.assertEqual(status["selection_trial_executed"], closed)
        self.assertEqual(status["selection_trial_budget_remaining"],
                         0 if closed else 1)
        self.assertTrue(status["v1_frozen_unchanged"])
        self.assertTrue(status["v1_closed_as_not_executable"])
        self.assertFalse(status["v2_draft"])
        self.assertTrue(status["v2_source_draft_preserved"])
        self.assertTrue(status["v2_human_ratified"])
        self.assertTrue(status["v2_frozen"])
        self.assertFalse(status["v2_independent_audit_passed"])
        self.assertTrue(status["v2_independent_audit_completed"])
        self.assertEqual(status["v2_independent_audit_verdict"], "FAIL")
        self.assertFalse(status["v2_trial_authorized"])
        self.assertTrue(status["v2_1_human_ratified"])
        self.assertTrue(status["v2_1_implemented"])
        refrozen = status["status"].startswith("G5_V2_1_REFROZEN_")
        passed = (status["status"].startswith("G5_V2_1_FIFTH_AUDIT_PASSED_") or
                  status["status"] == "G5_PRETRIAL_FROZEN_G6_BLOCKED" or closed)
        self.assertEqual(status["v2_1_frozen"], refrozen or passed)
        self.assertEqual(status["v2_1_refreeze_required"],
                         not (refrozen or passed))
        self.assertTrue(status["v2_1_preliminary_freeze_preserved"])
        self.assertEqual(status["v2_1_independent_audit_completed"],
                         passed or not refrozen)
        self.assertEqual(status["v2_1_independent_audit_verdict"],
                         "PASS" if passed else (
                             None if refrozen else (
                                 "FAIL_ROUND4" if "ROUND4" in status["status"]
                                 else "FAIL_ROUND3")))
        self.assertEqual(status["v2_1_independent_audit_passed"], passed)
        self.assertEqual(status["v2_1_selection_trial_reserved"], closed)
        self.assertEqual(status["v2_1_selection_trial_budget_remaining"],
                         0 if closed else 1)

    def test_g4_status_untouched(self):
        status = json.loads((ROOT / "docs/gates/g4/G4_STATUS.json")
                            .read_text(encoding="utf-8"))
        self.assertEqual(status["status"], "G4_CLOSED_G5_BLOCKED")
        self.assertFalse(status["g5_authorized"])
        self.assertIsNone(status["next_allowed_gate"])

    def test_artifacts_and_data_not_tracked(self):
        out = subprocess.run(["git", "ls-files"], capture_output=True, text=True,
                             cwd=ROOT)
        offenders = [f for f in out.stdout.splitlines()
                     if f.startswith(("artifacts/g5/", "data/raw", "data/normalized",
                                      "data/runs", "data/quarantine"))]
        self.assertEqual(offenders, [])
        ignored = subprocess.run(["git", "check-ignore", "artifacts/g5/probe"],
                                 capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(ignored.returncode, 0)


if __name__ == "__main__":
    unittest.main()
