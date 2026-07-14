from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bibliografia"))

import hash_preregistration as hash_cli  # noqa: E402


class HashPreregistrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "docs" / "preregistration").mkdir(parents=True)
        self.source = "docs/preregistration/template.md"
        self.manifest = "docs/preregistration/template.sha256"
        (self.root / self.source).write_bytes(b"line one\r\nline two\n")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_generate_hashes_exact_bytes_and_writes_canonical_manifest(self) -> None:
        code = hash_cli.main(
            ["generate", self.source, "--output", self.manifest], root=self.root
        )
        self.assertEqual(code, 0)
        expected = hash_cli.sha256_exact(self.root / self.source)
        self.assertEqual(
            (self.root / self.manifest).read_bytes(),
            f"{expected}  {self.source}\n".encode("ascii"),
        )

    def test_verify_accepts_unchanged_file(self) -> None:
        hash_cli.generate_manifest(self.root, self.source, self.manifest)
        self.assertEqual(hash_cli.main(["verify", self.manifest], root=self.root), 0)

    def test_verify_rejects_modified_file(self) -> None:
        hash_cli.generate_manifest(self.root, self.source, self.manifest)
        (self.root / self.source).write_bytes(b"modified")
        self.assertEqual(hash_cli.main(["verify", self.manifest], root=self.root), 1)

    def test_generate_rejects_nonexistent_source(self) -> None:
        self.assertEqual(
            hash_cli.main(
                ["generate", "missing.md", "--output", self.manifest], root=self.root
            ),
            1,
        )

    def test_verify_rejects_invalid_hash_and_format(self) -> None:
        (self.root / self.manifest).write_text(
            f"{'A' * 64} {self.source}\n", encoding="ascii"
        )
        self.assertEqual(hash_cli.main(["verify", self.manifest], root=self.root), 1)

    def test_verify_rejects_unsafe_or_noncanonical_path(self) -> None:
        (self.root / self.manifest).write_text(
            f"{'0' * 64}  ../outside.md\n", encoding="ascii"
        )
        self.assertEqual(hash_cli.main(["verify", self.manifest], root=self.root), 1)
        absolute = (self.root / self.source).resolve().as_posix()
        (self.root / self.manifest).write_text(
            f"{'0' * 64}  {absolute}\n", encoding="ascii"
        )
        self.assertEqual(hash_cli.main(["verify", self.manifest], root=self.root), 1)


if __name__ == "__main__":
    unittest.main()
