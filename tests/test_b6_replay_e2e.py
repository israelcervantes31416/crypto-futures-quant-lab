"""Pruebas focales B6.3 — replay end-to-end y validación de la evidencia.

Offline y deterministas. No red, exchanges, testnet ni live. Los escenarios
prueban infraestructura, no rentabilidad.
"""
from __future__ import annotations

import copy
import json
import shutil
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from b6paper import config as cfg
from b6paper import public_train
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
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.output = scenarios.run_all_scenarios(
            runs_root=Path(cls.tmp.name), root=ROOT)

    def test_all_mandatory_scenarios_pass(self):
        self.assertTrue(self.output["all_pass"])
        covered = {item["scenario"] for item in self.output["scenarios"]}
        self.assertEqual(covered, set(scenarios.SCENARIOS))
        for item in self.output["scenarios"]:
            self.assertEqual(item["state"], "PASS", f"{item['scenario']}: {item['failures']}")

    def test_flat_public_replay_uses_pinned_real_train_bars(self):
        flat = next(s for s in self.output["scenarios"]
                    if s["scenario"] == "SCENARIO_FLAT_PUBLIC_REPLAY")
        ref = flat["input_reference"]
        self.assertEqual(ref["source_kind"], "PUBLIC_LOCAL_TRAIN_BARS")
        self.assertIs(ref["public_real_bars_used"], True)
        self.assertIs(ref["builtin_fixture_used"], False)
        self.assertEqual(ref["dataset_id"], public_train.DATASET_ID)
        self.assertEqual(ref["manifest_sha256"], public_train.MANIFEST_SHA256)
        self.assertEqual(ref["split"], "TRAIN")
        self.assertEqual(ref["symbols"], ["BTCUSDT", "ETHUSDT"])
        self.assertEqual(ref["interval"], "15m")
        self.assertEqual(ref["start_timestamp_utc"], "2026-01-19T00:00:00Z")
        self.assertEqual(ref["end_timestamp_utc"], "2026-01-19T01:45:00Z")
        self.assertEqual(ref["bars_per_symbol"], 8)
        self.assertEqual(ref["total_bars"], 16)
        self.assertEqual(ref["source_files"], list(public_train.SOURCE_FILES))
        self.assertNotIn(str(ROOT), json.dumps(ref))
        written = json.loads(
            (Path(self.tmp.name) / "b63-flat-public" / "input_reference.json").read_text(
                encoding="utf-8"))
        self.assertEqual(written, ref)
        self.assertEqual(flat["order_count"], 0)
        self.assertEqual(flat["fill_count"], 0)
        self.assertEqual(flat["overnight_positions"], 0)
        self.assertEqual(flat["final_positions"], {"BTCUSDT": 0, "ETHUSDT": 0})
        self.assertEqual(flat["reconciliation_state"], "RECONCILIATION_PASS")

    def test_builtin_fixture_is_synthetic_only(self):
        fixture = scenarios.synthetic_public_schema_window()
        self.assertEqual(len(fixture), 16)
        self.assertEqual({row["symbol"] for row in fixture}, set(scenarios.SYMBOLS))
        with mock.patch(
                "b6paper.scenarios.load_public_train_window",
                side_effect=public_train.PublicTrainReplayError("dataset absent")):
            with tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(public_train.PublicTrainReplayError):
                    scenarios.run_all_scenarios(runs_root=Path(tmp), root=ROOT)


class PublicTrainGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.window = public_train.load_public_train_window(root=ROOT)

    def test_canonical_window_has_exact_order_and_counts(self):
        records = list(self.window.records)
        self.assertEqual(len(records), 16)
        for index in range(8):
            pair = records[index * 2:(index + 1) * 2]
            self.assertEqual([row["symbol"] for row in pair], ["BTCUSDT", "ETHUSDT"])
            self.assertEqual(
                {row["bar_open_ms"] for row in pair},
                {public_train.START_MS + index * public_train.INTERVAL_MS})
            self.assertEqual({row["split_label"] for row in pair}, {"TRAIN"})

    def test_spec_rejects_wrong_dataset_manifest_split_symbols_interval_and_window(self):
        mutations = (
            {"dataset_id": "wrong"},
            {"manifest_sha256": "0" * 64},
            {"symbols": ("BTCUSDT",)},
            {"interval": "5m"},
            {"interval_ms": 300000},
            {"start_ms": 1783296000000, "end_ms": 1783302300000},
        )
        for changes in mutations:
            with self.subTest(changes=changes):
                with self.assertRaises(public_train.PublicTrainReplayError):
                    public_train.load_public_train_window(
                        root=ROOT, spec=replace(public_train.CANONICAL_SPEC, **changes))
        for split in ("VALIDATION", "TEST", "OOS"):
            with self.subTest(split=split):
                with self.assertRaises(public_train.PublicTrainReplayError):
                    public_train.load_public_train_window(
                        root=ROOT,
                        spec=replace(public_train.CANONICAL_SPEC, split=split))

    def test_absent_dataset_and_forbidden_paths_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "empty"
            with self.assertRaises(public_train.PublicTrainReplayError):
                public_train.load_public_train_window(
                    root=ROOT, b34_output_root=empty)
            for split_name in ("VALIDATION", "TEST", "OOS"):
                with self.subTest(split_name=split_name):
                    with self.assertRaises(public_train.PublicTrainReplayError):
                        public_train.load_public_train_window(
                            root=ROOT,
                            b34_output_root=Path(tmp) / split_name / "b34")

    def _copy_metadata(self, destination_root: Path) -> tuple[Path, Path]:
        source = (ROOT / "data" / "track_b" / "b34" / "analytic"
                  / public_train.DATASET_ID)
        destination = destination_root / "analytic" / public_train.DATASET_ID
        (destination / "bars").mkdir(parents=True)
        shutil.copyfile(source / "analytic_manifest.json",
                        destination / "analytic_manifest.json")
        shutil.copyfile(source / "split_manifest.json",
                        destination / "split_manifest.json")
        return source, destination

    def test_missing_source_file_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            output_root = Path(tmp) / "b34"
            self._copy_metadata(output_root)
            with self.assertRaisesRegex(
                    public_train.PublicTrainReplayError, "source file is missing"):
                public_train.load_public_train_window(
                    root=ROOT, b34_output_root=output_root)

    def test_wrong_source_hash_with_same_size_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            output_root = Path(tmp) / "b34"
            source, destination = self._copy_metadata(output_root)
            target = destination / "bars" / "BTCUSDT_15m.csv"
            shutil.copyfile(source / "bars" / "BTCUSDT_15m.csv", target)
            with target.open("r+b") as handle:
                handle.seek(-1, 2)
                final = handle.read(1)
                handle.seek(-1, 2)
                handle.write(b"X" if final != b"X" else b"Y")
            self.assertEqual(
                target.stat().st_size,
                next(item["byte_size"] for item in public_train.SOURCE_FILES
                     if item["symbol"] == "BTCUSDT"))
            with self.assertRaisesRegex(
                    public_train.PublicTrainReplayError, "SHA-256 differs"):
                public_train.load_public_train_window(
                    root=ROOT, b34_output_root=output_root)

    def test_wrong_manifest_hash_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            output_root = Path(tmp) / "b34"
            _, destination = self._copy_metadata(output_root)
            manifest = destination / "analytic_manifest.json"
            with manifest.open("r+b") as handle:
                handle.seek(-1, 2)
                final = handle.read(1)
                handle.seek(-1, 2)
                handle.write(b"X" if final != b"X" else b"Y")
            with self.assertRaises(public_train.PublicTrainReplayError):
                public_train.load_public_train_window(
                    root=ROOT, b34_output_root=output_root)

    def test_duplicate_disorder_invalid_ohlc_missing_symbol_and_non_train_reject(self):
        base = [dict(row) for row in self.window.records]
        mutations = []
        duplicate = copy.deepcopy(base)
        duplicate[2] = dict(duplicate[0])
        mutations.append(duplicate)
        disordered = copy.deepcopy(base)
        disordered[2], disordered[4] = disordered[4], disordered[2]
        mutations.append(disordered)
        invalid = copy.deepcopy(base)
        invalid[0]["open"] = "NaN"
        mutations.append(invalid)
        missing_symbol = copy.deepcopy(base)
        missing_symbol[1]["symbol"] = "BTCUSDT"
        mutations.append(missing_symbol)
        for split in ("VALIDATION", "TEST", "OOS"):
            rows = copy.deepcopy(base)
            rows[0]["split_label"] = split
            mutations.append(rows)
        for index, records in enumerate(mutations):
            with self.subTest(index=index):
                with self.assertRaises(public_train.PublicTrainReplayError):
                    public_train.validate_public_train_records(records)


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
        self.assertIs(self.evidence["public_real_bars_used"], True)
        self.assertIs(self.evidence["builtin_fixture_used"], False)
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

    def test_committed_evidence_matches_a_fresh_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            fresh = scenarios.run_all_scenarios(runs_root=Path(tmp), root=ROOT)
        rebuilt = scenarios.build_evidence(
            fresh, result_id="B6-PAPER-LOCAL-V1-RESULT-2026-07-22")
        self.assertEqual(rebuilt, self.evidence)

    def test_closeout_distinguishes_complete_from_testnet_blocked(self):
        text = CLOSEOUT.read_text(encoding="utf-8")
        self.assertIn("B6_PAPER_LOCAL_COMPLETE", text)
        self.assertIn("B6_TESTNET_BLOCKED", text)
        self.assertIn(cfg.FROZEN_CONFIG_SHA256, text)


if __name__ == "__main__":
    unittest.main()
