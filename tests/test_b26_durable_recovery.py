from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from b26engine.durable import (
    B26DurabilityError,
    STAGES,
    StageStore,
    atomic_write,
)


def _store(root: Path, **overrides) -> StageStore:
    values = {
        "protocol_sha256": "p" * 64,
        "code_sha256": "c" * 64,
        "data_sha256": "d" * 64,
        "candidate_ids": ("C1", "C2"),
        "fold_ids": (0, 1),
    }
    values.update(overrides)
    return StageStore(root, **values)


class DurableWriteTests(unittest.TestCase):
    def test_atomic_write_never_overwrites_different_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "artifact.json"
            first = atomic_write(path, b"one\n")
            self.assertEqual(first, atomic_write(path, b"one\n"))
            with self.assertRaises(B26DurabilityError):
                atomic_write(path, b"two\n")
            self.assertEqual(path.read_bytes(), b"one\n")
            self.assertEqual(list(path.parent.glob("*.tmp")), [])

    def test_failed_publish_does_not_create_completed_stage(self):
        with tempfile.TemporaryDirectory() as directory:
            store = _store(Path(directory))
            store.begin(STAGES[0], input_hashes={"freeze": "x"})
            artifact = store.persist_json("freeze.json", {"ok": True})
            with patch(
                "b26engine.durable.sha256_file", return_value="wrong"
            ):
                with self.assertRaises(B26DurabilityError):
                    store.complete(
                        STAGES[0],
                        started_at="2026-07-28T00:00:00Z",
                        input_hashes={"freeze": "x"},
                        artifacts=[artifact],
                        row_counts={"rows": 1},
                        candidate_ids=("C1", "C2"),
                        fold_ids=(0, 1),
                    )
            self.assertFalse(store.stage_path(STAGES[0]).exists())


class StageMachineTests(unittest.TestCase):
    def _complete_zero(self, store: StageStore):
        store.begin(STAGES[0], input_hashes={"freeze": "x"})
        artifact = store.persist_json("freeze.json", {"verified": True})
        return store.complete(
            STAGES[0],
            started_at="2026-07-28T00:00:00Z",
            input_hashes={"freeze": "x"},
            artifacts=[artifact],
            row_counts={"freeze_records": 1},
            candidate_ids=("C1", "C2"),
            fold_ids=(0, 1),
        )

    def test_stage_order_is_mandatory(self):
        with tempfile.TemporaryDirectory() as directory:
            store = _store(Path(directory))
            with self.assertRaises(B26DurabilityError):
                store.begin(STAGES[1], input_hashes={})
            self._complete_zero(store)
            store.begin(STAGES[1], input_hashes={"previous": "ok"})

    def test_complete_stage_has_all_required_fields_and_hashes(self):
        with tempfile.TemporaryDirectory() as directory:
            store = _store(Path(directory))
            record = self._complete_zero(store)
            for name in (
                "status",
                "started_at",
                "completed_at",
                "input_hashes",
                "output_hashes",
                "row_counts",
                "candidate_ids",
                "fold_ids",
                "deterministic_checksum",
                "failure_reason",
            ):
                self.assertIn(name, record)
            self.assertEqual(store.verify_stage(STAGES[0]), record)

    def test_resume_requires_identical_binding_and_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = _store(root)
            self._complete_zero(first)
            second = _store(root)
            self.assertEqual(second.resume(), [STAGES[0]])
            with self.assertRaises(B26DurabilityError):
                _store(root, code_sha256="z" * 64)
            journal = [
                json.loads(line)
                for line in (root / "journal.jsonl").read_text().splitlines()
            ]
            self.assertEqual(journal[-1]["event"], "RESUME_VERIFIED")

    def test_corrupt_completed_artifact_blocks_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = _store(root)
            record = self._complete_zero(store)
            artifact = root / record["artifacts"][0]["path"]
            artifact.write_text("corrupt", encoding="utf-8")
            with self.assertRaises(B26DurabilityError):
                _store(root).resume()

    def test_pickle_output_is_exactly_recoverable(self):
        with tempfile.TemporaryDirectory() as directory:
            store = _store(Path(directory))
            value = {"folds": [0, 1], "ledger": [(1, 2.5), (2, -0.5)]}
            artifact = store.persist_pickle("replay.pkl", value)
            self.assertEqual(artifact.kind, "python-pickle-v5")
            self.assertEqual(store.load_pickle("replay.pkl"), value)

    def test_partial_artifact_can_be_reused_but_is_not_a_complete_stage(self):
        with tempfile.TemporaryDirectory() as directory:
            store = _store(Path(directory))
            artifact = store.persist_json("partial/C1.json", {"rows": 10})
            same = store.persist_json("partial/C1.json", {"rows": 10})
            self.assertEqual(artifact, same)
            self.assertFalse(store.completed(STAGES[0]))

    def test_failure_reason_is_append_only_journal_event(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = _store(root)
            store.fail(STAGES[0], RuntimeError("boom"))
            event = json.loads((root / "journal.jsonl").read_text().strip())
            self.assertEqual(event["event"], "STAGE_FAILED")
            self.assertIn("RuntimeError: boom", event["failure_reason"])


if __name__ == "__main__":
    unittest.main()
