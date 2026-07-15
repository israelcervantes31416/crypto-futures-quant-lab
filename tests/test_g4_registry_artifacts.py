from __future__ import annotations

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from g4sim.artifacts import ArtifactStore, safe_relative
from g4sim.registry import TrialRegistry
from g4sim.types import InvariantBreach, TrialCategory


def reserve(registry: TrialRegistry, trial_id="trial-1",
            category=TrialCategory.MECHANICAL_FIXTURE, parent=None):
    return registry.reserve(
        trial_id=trial_id, category=category, parent_trial_id=parent,
        protocol_version="g4.v1", risk_profile_version="g4-risk.v1",
        config_hash="config", synthetic_data_hash="fixture",
        code_commit="abc123", environment_hash="env", seed=1,
        generator="fixed", created_at="2026-07-15T00:00:00Z",
        purpose="mechanical fixture", gate_authorization="USER:G4",
    )


class TrialRegistryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "registry.jsonl"
        self.registry = TrialRegistry(self.path)

    def test_reservation_precedes_running_and_completion(self):
        reserve(self.registry)
        self.registry.transition("trial-1", status="RUNNING",
                                 timestamp="2026-07-15T00:01:00Z")
        final = self.registry.transition("trial-1", status="COMPLETED",
                                         timestamp="2026-07-15T00:02:00Z",
                                         artifacts=("trial-1/result.json",))
        records = self.registry.verify()
        self.assertEqual([r.status for r in records], ["RESERVED", "RUNNING", "COMPLETED"])
        self.assertEqual(final.revision, 2)
        self.assertEqual(final.started_at, "2026-07-15T00:01:00Z")
        self.assertEqual(final.completed_at, "2026-07-15T00:02:00Z")

    def test_calculation_without_reservation_is_rejected(self):
        with self.assertRaisesRegex(InvariantBreach, "reserved before"):
            self.registry.transition("missing", status="RUNNING", timestamp="now")

    def test_duplicate_trial_reservation_is_rejected(self):
        reserve(self.registry)
        with self.assertRaisesRegex(InvariantBreach, "already reserved"):
            reserve(self.registry)

    def test_invalid_state_transition_is_rejected(self):
        reserve(self.registry)
        with self.assertRaisesRegex(InvariantBreach, "invalid registry state"):
            self.registry.transition("trial-1", status="COMPLETED", timestamp="now")

    def test_technical_retry_requires_traced_parent(self):
        with self.assertRaisesRegex(InvariantBreach, "parent missing"):
            reserve(self.registry, "retry", TrialCategory.TECHNICAL_RETRY, "missing")
        reserve(self.registry, "parent")
        retry = reserve(self.registry, "retry", TrialCategory.TECHNICAL_RETRY, "parent")
        self.assertEqual(retry.parent_trial_id, "parent")

    def test_truncated_last_line_fails_closed(self):
        reserve(self.registry)
        self.path.write_bytes(self.path.read_bytes().rstrip(b"\n"))
        with self.assertRaisesRegex(InvariantBreach, "truncated"):
            self.registry.verify()

    def test_historical_edit_fails_closed(self):
        reserve(self.registry)
        payload = json.loads(self.path.read_text().splitlines()[0])
        payload["purpose"] = "edited"
        self.path.write_text(json.dumps(payload) + "\n", encoding="utf-8")
        with self.assertRaisesRegex(InvariantBreach, "historical edit"):
            self.registry.verify()

    def test_existing_lock_rejects_concurrent_writer(self):
        self.registry.lock_path.write_text("locked", encoding="utf-8")
        with self.assertRaisesRegex(InvariantBreach, "locked"):
            reserve(self.registry)

    def test_stale_partial_rejects_atomic_append(self):
        partial = self.path.with_suffix(self.path.suffix + ".part")
        partial.write_text("stale", encoding="utf-8")
        with self.assertRaisesRegex(InvariantBreach, "stale registry partial"):
            reserve(self.registry)

    def test_failed_closed_is_terminal(self):
        reserve(self.registry)
        final = self.registry.transition("trial-1", status="FAILED_CLOSED",
                                         timestamp="now", error="injected")
        self.assertEqual(final.error, "injected")
        with self.assertRaises(InvariantBreach):
            self.registry.transition("trial-1", status="RUNNING", timestamp="later")


class ArtifactStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = ArtifactStore(Path(self.tmp.name))

    def test_safe_relative_rejects_traversal_absolute_backslash_and_empty(self):
        for value in ("../escape", "/absolute", "a\\b", ""):
            with self.subTest(value=value), self.assertRaises(InvariantBreach):
                safe_relative(value)

    def test_canonical_write_and_manifest_verify(self):
        record = self.store.write_json("trial/result.json", {"b": 2, "a": 1})
        self.store.verify_manifest([record])
        self.assertEqual((Path(self.tmp.name) / "trial/result.json").read_text(),
                         '{"a":1,"b":2}\n')

    def test_conflicting_overwrite_is_rejected(self):
        self.store.write_json("result.json", {"value": 1})
        with self.assertRaisesRegex(InvariantBreach, "overwrite conflict"):
            self.store.write_json("result.json", {"value": 2})

    def test_idempotent_same_payload_is_allowed(self):
        one = self.store.write_json("result.json", {"value": 1})
        two = self.store.write_json("result.json", {"value": 1})
        self.assertEqual(one, two)

    def test_stale_partial_is_rejected(self):
        (Path(self.tmp.name) / "result.json.part").write_text("stale")
        with self.assertRaisesRegex(InvariantBreach, "stale artifact partial"):
            self.store.write_json("result.json", {"value": 1})

    def test_orphan_artifact_is_rejected(self):
        record = self.store.write_json("result.json", {"value": 1})
        (Path(self.tmp.name) / "orphan.txt").write_text("orphan")
        with self.assertRaisesRegex(InvariantBreach, "orphan"):
            self.store.verify_manifest([record])

    def test_missing_or_tampered_artifact_is_rejected(self):
        record = self.store.write_json("result.json", {"value": 1})
        (Path(self.tmp.name) / "result.json").write_text("tampered")
        with self.assertRaisesRegex(InvariantBreach, "size mismatch|hash mismatch"):
            self.store.verify_manifest([record])


if __name__ == "__main__":
    unittest.main()
