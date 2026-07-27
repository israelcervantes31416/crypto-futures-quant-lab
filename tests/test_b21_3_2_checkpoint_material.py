"""B21.3.2 — a checkpoint written by different code is superseded, not fatal.

The guard compared the whole ``operational_hashes`` dict, including
``git_commit``, and raised.  Two consequences, both observed for real:

* committing a document — which cannot change one byte of executed code — made
  the checkpoint unresumable, and that is how the hold probe's restart leg
  refused to resume and left a real protected position open on Binance Demo;
* raising on a genuine code change would turn every upgrade with state on disk
  into a supervisor crash loop, which is fatal to a mandate to operate
  persistently.

Now only CODE identity binds; a mismatch preserves the checkpoint beside the
journal and rebuilds state from the journal, which the contract declares to be
the durable authority. Nothing is deleted.

The comparison is exercised by changing what the runtime reports *now*, never by
forging the checkpoint file: the file carries its own integrity hash, so a forged
one would fail a different guard and prove nothing about this one.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import b21_3bot.runtime as runtime_module
from b21_3bot.runtime import (
    Runtime, RuntimeErrorB21, _binding_hashes, _operational_hashes)

from tests.test_b21_3_1_lifecycle_recovery import (
    SLOT_1615, make_runtime, seed_open_position)


class CheckpointMaterialTests(unittest.TestCase):
    def _checkpointed(self, directory: Path):
        runtime, values = make_runtime(directory, SLOT_1615)
        seed_open_position(runtime, values, initial_risk_usdt=0.01 * 2.0)
        runtime._sync_position_records()
        runtime._checkpoint()
        return runtime

    def _reload_reporting(self, directory: Path, hashes: dict):
        original = runtime_module._operational_hashes
        runtime_module._operational_hashes = lambda: hashes
        try:
            recovered = Runtime(
                root=directory, now_ms=lambda: SLOT_1615 + 60_000)
            recovered._restore_checkpoint(recovered.checkpoint.load())
            return recovered
        finally:
            runtime_module._operational_hashes = original

    def test_a_commit_alone_still_restores_the_checkpoint(self):
        """The exact scenario that orphaned a live position on Demo."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._checkpointed(root)
            recovered = self._reload_reporting(
                root, {**_operational_hashes(), "git_commit": "0" * 40})
            self.assertIn(
                "BTCUSDT", recovered.ledger.open,
                "a documentation commit must not discard live state")
            self.assertFalse(
                sorted(root.glob("checkpoint.superseded-*.json")),
                "nothing was superseded, because no code changed")

    def test_a_code_change_supersedes_instead_of_raising(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._checkpointed(root)
            recovered = self._reload_reporting(
                root, {**_operational_hashes(), "package_sha256": "1" * 64})
            preserved = sorted(root.glob("checkpoint.superseded-*.json"))
            self.assertTrue(
                preserved,
                "the superseded checkpoint must be preserved, never deleted")
            self.assertTrue(
                (root / "checkpoint.json").is_file(),
                "the original file is preserved too")
            self.assertIsNotNone(recovered)

    def test_the_supersession_is_journalled_with_both_fingerprints(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._checkpointed(root)
            recovered = self._reload_reporting(
                root,
                {**_operational_hashes(),
                 "adapter_api_contract_sha256": "2" * 64})
            rows = [
                row["payload"] for row in recovered.journal.records()
                if row["kind"] == "RISK"
                and row["payload"].get("reason")
                == "OPERATIONAL_MATERIAL_CHANGED"]
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["state_source"], "JOURNAL")
            self.assertIn("preserved_as", rows[0])
            self.assertNotEqual(
                rows[0]["stored"], rows[0]["current"],
                "both fingerprints must be recorded so the change is auditable")
            self.assertEqual(
                recovered.journal.verify()["status"], "PASS")

    def test_every_code_hash_supersedes(self):
        for field in ("package_sha256", "config_sha256", "champion_sha256",
                      "schema_sha256", "adapter_api_contract_sha256"):
            with self.subTest(field=field):
                with tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    self._checkpointed(root)
                    self._reload_reporting(
                        root, {**_operational_hashes(), field: "3" * 64})
                    self.assertTrue(
                        sorted(root.glob("checkpoint.superseded-*.json")),
                        f"{field} determines behaviour and must supersede")

    def test_a_checkpoint_off_the_journal_chain_still_raises(self):
        """Anchoring is a different property and must stay fatal."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime = self._checkpointed(root)
            loaded = runtime.checkpoint.load()
            loaded["journal_hash"] = "f" * 64
            fresh = Runtime(root=root, now_ms=lambda: SLOT_1615 + 60_000)
            with self.assertRaises(RuntimeErrorB21):
                fresh._restore_checkpoint(loaded)

    def test_binding_scope_is_shared_with_the_gate(self):
        current = _operational_hashes()
        self.assertNotIn("git_commit", _binding_hashes(current))
        for field in ("package_sha256", "config_sha256", "champion_sha256",
                      "schema_sha256", "adapter_api_contract_sha256"):
            self.assertIn(field, _binding_hashes(current))


if __name__ == "__main__":
    unittest.main()
