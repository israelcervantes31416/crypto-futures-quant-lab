from __future__ import annotations

import contextlib
import ctypes
import json
import os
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


def _link_directory(link: Path, target: Path) -> None:
    """Create a directory link without requiring elevation on Windows."""
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


def _unlink_directory(link: Path) -> None:
    if os.name == "nt":
        os.rmdir(link)
    else:
        link.unlink()


def _windows_short_path(path: Path) -> Path:
    """Return the 8.3 spelling reported by Windows for an existing path."""
    get_short_path = ctypes.WinDLL("kernel32", use_last_error=True).GetShortPathNameW
    size = get_short_path(str(path), None, 0)
    if not size:
        raise ctypes.WinError(ctypes.get_last_error())
    buffer = ctypes.create_unicode_buffer(size)
    if not get_short_path(str(path), buffer, size):
        raise ctypes.WinError(ctypes.get_last_error())
    return Path(buffer.value)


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


class StageStorePathTests(unittest.TestCase):
    """One physical runtime root has one identity, and writes stay inside it."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name).resolve()

    def _link(self, link: Path, target: Path) -> None:
        _link_directory(link, target)
        self.addCleanup(_unlink_directory, link)

    def _assert_same_store(self, first_root: Path, second_root: Path) -> None:
        """Persist through one spelling, then recover and resume through another."""
        first = _store(first_root)
        first.begin(STAGES[0], input_hashes={"freeze": "x"})
        artifact = first.persist_json("nested/freeze.json", {"verified": True})
        self.assertEqual(artifact.path, "artifacts/nested/freeze.json")
        first.complete(
            STAGES[0],
            started_at="2026-07-28T00:00:00Z",
            input_hashes={"freeze": "x"},
            artifacts=[artifact],
            row_counts={"freeze_records": 1},
            candidate_ids=("C1", "C2"),
            fold_ids=(0, 1),
        )
        sidecar = first.root / "artifacts/nested/freeze.json.artifact.json"
        published = sidecar.read_bytes()

        second = _store(second_root)
        self.assertEqual(second.resume(), [STAGES[0]])
        self.assertEqual(second.artifact("nested/freeze.json"), artifact)
        self.assertEqual(second.load_json("nested/freeze.json"), {"verified": True})
        self.assertEqual(
            second.persist_json("nested/freeze.json", {"verified": True}), artifact
        )
        self.assertEqual(sidecar.read_bytes(), published)

    def test_relative_and_absolute_roots_share_descriptors(self):
        with contextlib.chdir(self.base):
            self._assert_same_store(Path("runtime"), self.base / "runtime")

    def test_linked_and_physical_roots_share_descriptors(self):
        physical = self.base / "physical"
        physical.mkdir()
        self._link(self.base / "alias", physical)
        self._assert_same_store(self.base / "alias", physical)

    @unittest.skipUnless(os.name == "nt", "8.3 aliases exist only on Windows")
    def test_windows_short_and_long_roots_share_descriptors(self):
        for name, short_first in (("short alias first", True), ("long name first", False)):
            with self.subTest(name):
                long_root = self.base / name
                long_root.mkdir()
                short_root = _windows_short_path(long_root)
                if short_root == long_root:
                    self.skipTest("this volume does not generate 8.3 short names")
                roots = (short_root, long_root) if short_first else (long_root, short_root)
                self._assert_same_store(*roots)

    def test_escaping_names_are_rejected_before_any_write(self):
        store = _store(self.base / "runtime")
        outside = self.base / "outside.json"
        before = sorted(self.base.rglob("*"))
        for relative in (
            "../outside.json",
            "../../outside.json",
            "nested/../../../outside.json",
            str(outside),
            ".",
            "",
        ):
            with self.subTest(relative=relative):
                with self.assertRaises(B26DurabilityError):
                    store.persist_json(relative, {"escaped": True})
                with self.assertRaises(B26DurabilityError):
                    store.artifact(relative)
        self.assertEqual(sorted(self.base.rglob("*")), before)

    def test_link_below_artifacts_cannot_redirect_a_write(self):
        store = _store(self.base / "runtime")
        store.persist_json("kept.json", {"ok": True})
        outside = self.base / "outside"
        outside.mkdir()
        self._link(store.artifact_root / "link", outside)
        with self.assertRaises(B26DurabilityError):
            store.persist_json("link/escaped.json", {"escaped": True})
        self.assertEqual(list(outside.iterdir()), [])

    def test_linked_artifact_directory_cannot_redirect_a_write(self):
        store = _store(self.base / "runtime")
        outside = self.base / "outside"
        outside.mkdir()
        self._link(store.artifact_root, outside)
        with self.assertRaises(B26DurabilityError):
            store.persist_json("escaped.json", {"escaped": True})
        self.assertEqual(list(outside.iterdir()), [])

    def test_sidecar_cannot_redirect_a_verified_read(self):
        store = _store(self.base / "runtime")
        store.persist_json("first.json", {"value": 1})
        store.persist_json("second.json", {"value": 2})
        sidecar = store.artifact_root / "first.json.artifact.json"
        descriptor = json.loads(sidecar.read_text(encoding="utf-8"))
        descriptor["path"] = "artifacts/second.json"
        sidecar.write_text(json.dumps(descriptor), encoding="utf-8")
        with self.assertRaises(B26DurabilityError):
            store.load_json("first.json")


if __name__ == "__main__":
    unittest.main()
