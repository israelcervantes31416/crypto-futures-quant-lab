from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from g5eval.errors import ProtocolViolation
from g5eval.v2_1.data_access import AccessRecorder
from g5eval.v2_1.guards import ReadinessAttestation
from g5eval.v2_1.registry import FileLock, V21TrialRegistry
from g5eval.v2_1.result_writer import ResultWriter
from g5eval.v2_1.runner import SelectionTrialRunner
from g5eval.v2_1.state_machine import STATES, V21StateMachine

from tests.v21_fixtures import complete_synthetic_inputs


def attestation() -> ReadinessAttestation:
    digest = "a" * 64
    return ReadinessAttestation(
        trial_id="g5-v2.1-syntheticexactonce", execution_commit=digest,
        source_commit=digest, source_tree_sha256=digest,
        frozen_sha256=digest, final_config_sha256=digest,
        ratification_sha256=digest, independent_audit_sha256=digest,
        pretrial_freeze_sha256=digest, trial_authorization_sha256=digest,
        input_manifest_sha256=digest, partition_policy_sha256=digest,
        validation_report_sha256=digest)


class FakeVerifier:
    def __init__(self, root):
        self.root = root

    def verify(self, **_kwargs):
        return attestation()


def authorize_state(root: Path) -> None:
    machine = V21StateMachine(root / V21TrialRegistry.STATE_REL)
    evidence = {
        "candidate_config_sha256": "a", "ratification_sha256": "a",
        "frozen_sha256": "a", "final_config_sha256": "a",
        "independent_audit_sha256": "a", "pretrial_freeze_sha256": "a",
        "trial_authorization_sha256": "a",
    }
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
        with self.assertRaises(ProtocolViolation):
            self.registry.reserve()

    def test_lock_rejects_concurrent_writer(self):
        with FileLock(self.registry.lock_path):
            with self.assertRaises(ProtocolViolation):
                self.registry.reserve()

    def test_second_execution_transition_fails(self):
        self.registry.reserve()
        self.registry.transition("RUNNING")
        self.registry.transition("COMPLETED", economic_output_present=True,
                                 result_manifest_sha256="b" * 64,
                                 classification="INCONCLUSIVE")
        with self.assertRaises(ProtocolViolation):
            self.registry.transition("COMPLETED", economic_output_present=True,
                                     result_manifest_sha256="b" * 64,
                                     classification="INCONCLUSIVE")

    def test_retry_is_same_trial_once_and_only_before_output(self):
        reserved = self.registry.reserve()
        self.registry.transition("RUNNING")
        self.registry.transition("FAILED_CLOSED", error="synthetic technical failure",
                                 retryable=True)
        retry = self.registry.retry()
        self.assertEqual(retry.trial_id, reserved.trial_id)
        self.assertEqual(retry.attempt, 1)
        self.registry.transition("FAILED_CLOSED", error="second failure",
                                 retryable=True)
        with self.assertRaises(ProtocolViolation):
            self.registry.retry()

    def test_registry_edit_is_detected(self):
        self.registry.reserve()
        text = self.registry.path.read_text("ascii").replace("RESERVED", "RUNNING")
        self.registry.path.write_text(text, encoding="ascii")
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
            with self.assertRaises(FileExistsError):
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


class ExplicitStateMachineTests(unittest.TestCase):
    def test_only_unique_reachable_chain_is_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            machine = V21StateMachine(Path(tmp) / "state.jsonl")
            previous = None
            evidence = {
                "candidate_config_sha256": "a", "ratification_sha256": "a",
                "frozen_sha256": "a", "final_config_sha256": "a",
                "independent_audit_sha256": "a", "pretrial_freeze_sha256": "a",
                "trial_authorization_sha256": "a", "trial_registry_sha256": "a",
                "result_manifest_sha256": "a", "post_result_audit_sha256": "a",
                "closure_sha256": "a", "classification": "INCONCLUSIVE",
            }
            for state in STATES:
                machine.transition(previous, state, evidence)
                previous = state
            self.assertEqual(machine.state, "G5_CLOSED")
            with self.assertRaises(ProtocolViolation):
                machine.transition("G5_CLOSED", "G5_CLOSED", evidence)

    def test_jump_and_forged_expected_state_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            machine = V21StateMachine(Path(tmp) / "state.jsonl")
            with self.assertRaises(ProtocolViolation):
                machine.transition(None, "V2_1_FROZEN", {"frozen_sha256": "a",
                                                          "final_config_sha256": "a"})
            machine.transition(None, "V2_1_DRAFT", {"candidate_config_sha256": "a"})
            with self.assertRaises(ProtocolViolation):
                machine.transition(None, "V2_1_HUMAN_RATIFIED",
                                   {"ratification_sha256": "a"})


class EndToEndSyntheticExactOnceTests(unittest.TestCase):
    def test_runner_writes_once_and_second_run_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            authorize_state(root)
            runner = SelectionTrialRunner(root)
            bars, funding = complete_synthetic_inputs()
            recorder = AccessRecorder()
            synthetic_manifest = {
                "input_id": "synthetic-input",
                "eligibility": {"listing_time": {"BTCUSDT": 0, "ETHUSDT": 0}},
            }
            runner._load_inputs = lambda: (  # type: ignore[method-assign]
                bars, funding, recorder, synthetic_manifest, "c" * 64, "d" * 64)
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
