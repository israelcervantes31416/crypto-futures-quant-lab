from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from g5eval.errors import ProtocolViolation
from g5eval.v2_1.canonical import (atomic_write, canonical_bytes, normalize,
                                  sha256_file)
from g5eval.v2_1.data_access import AccessRecorder
from g5eval.v2_1.guards import ReadinessAttestation
from g5eval.v2_1 import protocol
from g5eval.v2_1.registry import FileLock, V21TrialRegistry
from g5eval.v2_1.result_writer import ResultWriter, TechnicalFailure
from g5eval.v2_1.runner import SelectionTrialRunner
from g5eval.v2_1.state_machine import EVIDENCE_PATHS, STATES, V21StateMachine

from tests.v21_fixtures import complete_synthetic_inputs


def attestation() -> ReadinessAttestation:
    digest = "a" * 64
    return ReadinessAttestation(
        trial_id="g5-v2.1-syntheticexactonce", execution_commit="a" * 40,
        source_commit="a" * 40, source_tree_sha256=digest,
        frozen_sha256=digest, final_config_sha256=digest,
        ratification_sha256=digest, independent_audit_sha256=digest,
        pretrial_freeze_sha256=digest, trial_authorization_sha256=digest,
        input_manifest_sha256=digest, partition_policy_sha256=digest,
        source_policy_sha256=digest, eligibility_sha256=digest,
        validation_report_sha256=digest,
        readiness_access_log_sha256=digest)


class FakeVerifier:
    def __init__(self, root):
        self.root = root

    def verify(self, **_kwargs):
        return attestation()


def authorize_state(root: Path) -> None:
    machine = V21StateMachine(root / V21TrialRegistry.STATE_REL)
    evidence = {}
    for key in (
            "candidate_config_sha256", "ratification_sha256", "frozen_sha256",
            "final_config_sha256", "independent_audit_sha256",
            "pretrial_freeze_sha256", "trial_authorization_sha256"):
        path = root / EVIDENCE_PATHS[key]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{key}\n", encoding="utf-8")
        evidence[key] = sha256_file(path)
    previous = None
    for state in STATES[:6]:
        machine.transition(previous, state, evidence)
        previous = state


class RegistrySecurityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        authorize_state(self.root)
        self.registry = V21TrialRegistry(self.root)
        self.patcher = patch("g5eval.v2_1.registry.TrialReadinessVerifier", FakeVerifier)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        self.temp.cleanup()

    def test_ready_cannot_be_injected(self):
        with self.assertRaises(TypeError):
            self.registry.reserve(READY=True)  # type: ignore[call-arg]

    def test_reservation_is_compare_and_set_and_second_fails(self):
        first = self.registry.reserve()
        self.assertEqual((first.budget_before, first.budget_after), (1, 0))
        control = json.loads(self.registry.path.read_text("ascii"))
        self.assertEqual(control["trial_records"][-1]["status"], "RESERVED")
        self.assertEqual(control["state_records"][-1]["to_state"],
                         "V2_1_N1_RESERVED")
        with self.assertRaises(ProtocolViolation):
            self.registry.reserve()

    def test_lock_rejects_concurrent_writer(self):
        with FileLock(self.registry.lock_path):
            with self.assertRaises(ProtocolViolation):
                self.registry.reserve()

    def test_minimal_manifest_cannot_mark_trial_executed(self):
        reserved = self.registry.reserve()
        self.registry.transition("RUNNING")
        result_path, _manifest, manifest_sha = ResultWriter(
            self.root / "artifacts/g5/v2_1/results").write(
                reserved.trial_id, {"classification": {
                    "classification": "INCONCLUSIVE"}})
        self.assertTrue(result_path.is_dir())
        with self.assertRaises(ProtocolViolation):
            self.registry.transition("COMPLETED", economic_output_present=True,
                                     result_manifest_sha256=manifest_sha,
                                     classification="INCONCLUSIVE")
        control = json.loads(self.registry.path.read_text("ascii"))
        self.assertEqual(control["trial_records"][-1]["status"], "RUNNING")
        self.assertEqual(control["state_records"][-1]["to_state"],
                         "V2_1_N1_RESERVED")

    def test_completed_rejects_nonexistent_result_manifest(self):
        self.registry.reserve()
        self.registry.transition("RUNNING")
        with self.assertRaises((FileNotFoundError, ProtocolViolation)):
            self.registry.transition(
                "COMPLETED", economic_output_present=True,
                result_manifest_sha256="b" * 64,
                classification="INCONCLUSIVE")

    def test_completed_rejects_classification_mismatch(self):
        reserved = self.registry.reserve()
        self.registry.transition("RUNNING")
        _path, _manifest, manifest_sha = ResultWriter(
            self.root / "artifacts/g5/v2_1/results").write(
                reserved.trial_id,
                {"classification": {"classification": "NEGATIVE"}})
        with self.assertRaises(ProtocolViolation):
            self.registry.transition(
                "COMPLETED", economic_output_present=True,
                result_manifest_sha256=manifest_sha,
                classification="INCONCLUSIVE")

    def test_full_inventory_still_requires_independent_reclassification(self):
        reserved = self.registry.reserve()
        running = self.registry.transition("RUNNING")
        outputs = {name: {key: [] for key in protocol.REPLICA_KEYS}
                   for name in ("decisions", "fills", "funding", "equity")}
        summaries = {}
        for key in protocol.REPLICA_KEYS:
            variant, scenario, interval = key.split("__")
            summaries[key] = {
                "variant": variant, "scenario": scenario, "interval": interval,
                "decision_count": 0, "fill_count": 0,
                "funding_event_count": 0, "equity_snapshot_count": 0,
                "return_count": 0, "return_timestamps": [],
                "invalid_intervals": 0, "non_evaluable_reasons": {},
                "invalidity_flags": [], "complete_30d_blocks": 0,
                "lower95": None, "upper95": None, "observed_mean_30d": None,
                "final_equity": None, "realized_pnl": None,
                "unrealized_pnl": None, "fees": None, "funding": None,
                "gross_multiple": None, "ledger_hash": "a" * 64,
                "event_order_hash": "b" * 64,
            }
        access_path = (self.root / "artifacts/g5/v2_1/access" /
                       f"{reserved.trial_id}.attempt-0.jsonl")
        recorder = AccessRecorder(access_path)
        recorder.record("open", "development/synthetic.jsonl", "ALLOW",
                        "synthetic semantic fixture")
        artifacts = {
            "run_manifest": {
                "schema_version": "g5.v2_1.run_manifest.v1",
                "trial_id": reserved.trial_id, "protocol_version": "2.1",
                "start_status": running.status,
                "registry_started_at_utc": running.timestamp_utc,
                "input_id": protocol.SEALED_INPUT_ID,
                "input_manifest_sha256": running.input_manifest_sha256,
                "partitions": ["warmup", "development"],
                "locked_partitions": ["validation", "test"],
                "scenarios": list(protocol.SCENARIOS),
                "variants": list(protocol.VARIANTS),
                "intervals": list(protocol.INTERVALS),
                "fee_one_way": normalize(protocol.FEE),
                "shortfall_one_way": normalize(protocol.SHORTFALL),
                "funding_series_policy": "same_G3_series_all_scenarios",
                "exit_status": "COMPLETED", "error": None,
            },
            "classification": {"classification": "POSITIVE"},
            "replica_summary": summaries,
            **outputs,
            "partition_access_log": {
                "policy_sha256": running.partition_policy_sha256,
                "persistent_path": access_path.relative_to(self.root).as_posix(),
                "persistent_sha256": sha256_file(access_path),
                "chain_hash": recorder.chain_hash,
                "records": recorder.as_json(), "forbidden_access_count": 0,
            },
        }
        _path, _manifest, manifest_sha = ResultWriter(
            self.root / "artifacts/g5/v2_1/results").write(
                reserved.trial_id, artifacts)
        with self.assertRaises(ProtocolViolation):
            self.registry.transition(
                "COMPLETED", economic_output_present=True,
                result_manifest_sha256=manifest_sha, classification="POSITIVE")

    def test_retry_is_same_trial_once_and_only_before_output(self):
        reserved = self.registry.reserve()
        self.registry.transition("RUNNING")
        self.registry.transition("FAILED_CLOSED", error="synthetic technical failure",
                                 failure_kind="RESULT_STORE_TECHNICAL_FAILURE",
                                 retryable=True)
        retry = self.registry.retry()
        self.assertEqual(retry.trial_id, reserved.trial_id)
        self.assertEqual(retry.attempt, 1)
        self.registry.transition("FAILED_CLOSED", error="second failure",
                                 failure_kind="RESULT_STORE_TECHNICAL_FAILURE",
                                 retryable=True)
        with self.assertRaises(ProtocolViolation):
            self.registry.retry()

    def test_generic_failure_cannot_be_marked_retryable(self):
        self.registry.reserve()
        self.registry.transition("RUNNING")
        with self.assertRaises(ProtocolViolation):
            self.registry.transition("FAILED_CLOSED", error="input permission",
                                     failure_kind="NONRETRYABLE_PROTOCOL_FAILURE",
                                     retryable=True)

    def test_registry_edit_is_detected(self):
        self.registry.reserve()
        text = self.registry.path.read_text("ascii").replace("RESERVED", "RUNNING")
        self.registry.path.write_text(text, encoding="ascii")
        with self.assertRaises(ProtocolViolation):
            self.registry.verify()

    def test_state_evidence_requires_real_sha256_artifact(self):
        self.registry.reserve()
        path = self.root / EVIDENCE_PATHS["trial_authorization_sha256"]
        path.write_text("tampered\n", encoding="utf-8")
        with self.assertRaises(ProtocolViolation):
            self.registry.verify()


class ResultWriterTests(unittest.TestCase):
    def test_content_addressed_atomic_no_overwrite_and_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            writer = ResultWriter(Path(tmp))
            path, manifest, manifest_hash = writer.write(
                "g5-v2.1-synthetic", {"metrics": {"equity": "10000.00"}})
            self.assertEqual(ResultWriter.verify(path), manifest)
            self.assertEqual(len(manifest_hash), 64)
            with self.assertRaises(ProtocolViolation):
                writer.write("g5-v2.1-synthetic", {"metrics": {"equity": "0"}})
            artifact = path / manifest["artifacts"][0]["path"]
            artifact.write_bytes(artifact.read_bytes() + b" ")
            with self.assertRaises(ProtocolViolation):
                ResultWriter.verify(path)

    def test_unsafe_result_path_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ProtocolViolation):
                ResultWriter(Path(tmp)).write(
                    "g5-v2.1-synthetic", {"../escape": {"x": 1}})

    def test_post_rename_fsync_failure_reconciles_visible_valid_bundle(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp)
            trial_id = "g5-v2.1-postrename"

            def fail_after_publish(_path):
                if (parent / trial_id).is_dir():
                    raise OSError("synthetic post-rename fsync failure")

            with patch("g5eval.v2_1.result_writer.fsync_directory",
                       side_effect=fail_after_publish):
                path, manifest, digest = ResultWriter(parent).write(
                    trial_id, {"metrics": {"equity": "10000"}})
            self.assertEqual(ResultWriter.verify(path), manifest)
            self.assertEqual(sha256_file(path / "manifest.json"), digest)

    def test_claim_fsync_failure_cleans_claim_and_allows_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp)
            trial_id = "g5-v2.1-claimfsync"
            from g5eval.v2_1 import result_writer
            original = result_writer.fsync_directory
            calls = 0

            def fail_first(path):
                nonlocal calls
                calls += 1
                if calls == 1:
                    raise OSError("synthetic claim fsync failure")
                return original(path)

            with patch("g5eval.v2_1.result_writer.fsync_directory",
                       side_effect=fail_first):
                with self.assertRaises(TechnicalFailure):
                    ResultWriter(parent).write(
                        trial_id, {"metrics": {"equity": "10000"}})
            self.assertFalse((parent / f".{trial_id}.claim").exists())
            path, _manifest, _digest = ResultWriter(parent).write(
                trial_id, {"metrics": {"equity": "10000"}})
            self.assertTrue(path.is_dir())

    def test_extra_result_file_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path, _manifest, _digest = ResultWriter(Path(tmp)).write(
                "g5-v2.1-extra", {"metrics": {"equity": "10000"}})
            (path / "extra.json").write_text("{}\n", encoding="ascii")
            with self.assertRaises(ProtocolViolation):
                ResultWriter.verify(path)


class ExplicitStateMachineTests(unittest.TestCase):
    def test_only_unique_reachable_chain_is_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            machine = V21StateMachine(Path(tmp) / "state.jsonl")
            previous = None
            digest = "a" * 64
            evidence = {
                "candidate_config_sha256": digest, "ratification_sha256": digest,
                "frozen_sha256": digest, "final_config_sha256": digest,
                "independent_audit_sha256": digest,
                "pretrial_freeze_sha256": digest,
                "trial_authorization_sha256": digest,
                "trial_record_sha256": digest,
                "result_manifest_sha256": digest,
                "post_result_audit_sha256": digest,
                "closure_sha256": digest, "classification": "INCONCLUSIVE",
            }
            for state in STATES[:6]:
                machine.transition(previous, state, evidence)
                previous = state
            document = machine.load_document()
            document["trial_records"].append({"status": "RESERVED",
                                               "record_hash": digest})
            V21StateMachine.append_to_document(
                document, previous, "V2_1_N1_RESERVED", evidence)
            previous = "V2_1_N1_RESERVED"
            document["trial_records"].append({"status": "COMPLETED",
                                               "result_manifest_sha256": digest})
            for state in STATES[7:]:
                V21StateMachine.append_to_document(document, previous, state, evidence)
                previous = state
            atomic_write(machine.path, canonical_bytes(document))
            self.assertEqual(machine.state, "G5_CLOSED")
            with self.assertRaises(ProtocolViolation):
                machine.transition("G5_CLOSED", "G5_CLOSED", evidence)

    def test_jump_and_forged_expected_state_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            machine = V21StateMachine(Path(tmp) / "state.jsonl")
            with self.assertRaises(ProtocolViolation):
                machine.transition(None, "V2_1_FROZEN", {
                    "frozen_sha256": "a" * 64,
                    "final_config_sha256": "a" * 64})
            machine.transition(None, "V2_1_DRAFT", {
                "candidate_config_sha256": "a" * 64})
            with self.assertRaises(ProtocolViolation):
                machine.transition(None, "V2_1_HUMAN_RATIFIED",
                                   {"ratification_sha256": "a" * 64})


class EndToEndSyntheticExactOnceTests(unittest.TestCase):
    def test_negative_control_permutes_complete_primary_weight_blocks_only(self):
        step = 14_400_000
        decisions = []
        for index in range(365):
            block = index // 180
            decisions.append(SimpleNamespace(
                timestamp=(index + 1) * step,
                weights={"BTCUSDT": Decimal(block + 1) / Decimal("10"),
                         "ETHUSDT": -Decimal(block + 1) / Decimal("10")}))
        mapped = SelectionTrialRunner._negative_control_weights(
            SimpleNamespace(decisions=decisions), "4h")
        self.assertEqual(len(mapped), 360)
        self.assertNotIn(361 * step, mapped)
        self.assertTrue(all(value in ({"BTCUSDT": Decimal("0.1"),
                                      "ETHUSDT": Decimal("-0.1")},
                                     {"BTCUSDT": Decimal("0.2"),
                                      "ETHUSDT": Decimal("-0.2")})
                            for value in mapped.values()))
        first_block = [mapped[(index + 1) * step] for index in range(180)]
        self.assertTrue(all(value == {"BTCUSDT": Decimal("0.2"),
                                      "ETHUSDT": Decimal("-0.2")}
                            for value in first_block))

    def test_negative_control_requires_two_complete_blocks(self):
        step = 14_400_000
        decisions = [SimpleNamespace(
            timestamp=(index + 1) * step,
            weights={"BTCUSDT": Decimal("0.1"),
                     "ETHUSDT": Decimal("-0.1")})
            for index in range(180)]
        self.assertEqual(SelectionTrialRunner._negative_control_weights(
            SimpleNamespace(decisions=decisions), "4h"), {})

    def test_negative_control_uses_exact_frozen_seed_for_multiple_blocks(self):
        step = 14_400_000
        block_count = 5
        decisions = [SimpleNamespace(
            timestamp=(index + 1) * step,
            weights={"BTCUSDT": Decimal(index // 180 + 1),
                     "ETHUSDT": -Decimal(index // 180 + 1)})
            for index in range(180 * block_count)]
        mapped = SelectionTrialRunner._negative_control_weights(
            SimpleNamespace(decisions=decisions), "4h")
        seed = int.from_bytes(hashlib.sha256(
            protocol.NEGATIVE_CONTROL_SEED_MATERIAL.encode("ascii")).digest(),
                              "big")
        expected_offset = 1 + seed % (block_count - 1)
        self.assertEqual(mapped[step]["BTCUSDT"], Decimal(1 + expected_offset))
        self.assertNotEqual(expected_offset, 0)

    def test_runner_writes_once_and_second_run_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            authorize_state(root)
            runner = SelectionTrialRunner(root)
            bars, funding = complete_synthetic_inputs()
            recorder = AccessRecorder(
                root / "artifacts/g5/v2_1/access/"
                "g5-v2.1-syntheticexactonce.attempt-0.jsonl")
            recorder.record("open", "development/synthetic.jsonl", "ALLOW", "fixture")
            synthetic_manifest = {
                "input_id": protocol.SEALED_INPUT_ID,
                "eligibility": {
                    "listing_time": {"BTCUSDT": 0, "ETHUSDT": 0},
                    "delisting_time": {"BTCUSDT": None, "ETHUSDT": None}},
            }
            runner._load_inputs = lambda _running: (  # type: ignore[method-assign]
                bars, funding, recorder, synthetic_manifest, "a" * 64, "a" * 64)
            with patch("g5eval.v2_1.registry.TrialReadinessVerifier", FakeVerifier), \
                    patch("g5eval.v2_1.runner.TrialReadinessVerifier", FakeVerifier):
                runner.registry.reserve()
                path, report = runner.execute()
            self.assertEqual(report["classification"]["classification"], "INCONCLUSIVE")
            self.assertEqual(len(report["replica_summary"]), 42)
            self.assertIn("negative_control__stress__1d", report["replica_summary"])
            self.assertIn("flat_cash__base__4h", report["replica_summary"])
            self.assertTrue((path / "manifest.json").is_file())
            self.assertEqual(runner.registry.state()["status"], "COMPLETED")
            with self.assertRaises(ProtocolViolation):
                runner.execute()


if __name__ == "__main__":
    unittest.main()
