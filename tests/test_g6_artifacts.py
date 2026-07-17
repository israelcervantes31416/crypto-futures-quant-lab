"""Bundles G6 content-addressed: inventario exacto y hashes deterministas."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from g5eval.errors import ProtocolViolation
from g6eval import protocol
from g6eval.result_writer import verify_bundle, write_bundle


def artifacts() -> dict[str, object]:
    return {name: {"name": name, "payload": [1, 2, 3]}
            for name in protocol.RESULT_ARTIFACTS}


class ArtifactTests(unittest.TestCase):
    def test_completed_requires_full_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            partial = artifacts()
            del partial["classification"]
            with self.assertRaises(ProtocolViolation):
                write_bundle(Path(tmp) / "b", partial)
            extra = artifacts()
            extra["extra"] = {}
            with self.assertRaises(ProtocolViolation):
                write_bundle(Path(tmp) / "b", extra)
            manifest = write_bundle(Path(tmp) / "b", artifacts())
            self.assertEqual(len(manifest["artifacts"]),
                             len(protocol.RESULT_ARTIFACTS))
            verify_bundle(Path(tmp) / "b")

    def test_fabricated_or_tampered_manifest_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "b"
            write_bundle(target, artifacts())
            manifest_path = target / "manifest.json"
            manifest = json.loads(manifest_path.read_bytes())
            manifest["artifacts"][0]["sha256"] = "00" * 64
            manifest_path.write_text(json.dumps(manifest), encoding="ascii")
            with self.assertRaises(ProtocolViolation):
                verify_bundle(target)

    def test_undeclared_files_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "b"
            write_bundle(target, artifacts())
            (target / "smuggled.json").write_text("{}", encoding="ascii")
            with self.assertRaises(ProtocolViolation):
                verify_bundle(target)

    def test_hashes_are_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = write_bundle(Path(tmp) / "a", artifacts())
            second = write_bundle(Path(tmp) / "b", artifacts())
            self.assertEqual(first["manifest_logical_sha256"],
                             second["manifest_logical_sha256"])
            with self.assertRaises(ProtocolViolation):
                write_bundle(Path(tmp) / "a", artifacts())


if __name__ == "__main__":
    unittest.main()
