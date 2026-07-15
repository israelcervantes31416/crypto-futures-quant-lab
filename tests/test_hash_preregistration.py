from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bibliografia"))

import hash_preregistration as hash_cli  # noqa: E402
import validate_research as validator  # noqa: E402


def draft_state() -> dict[str, object]:
    return {
        "schema_version": "1.2",
        "gate": "G2",
        "preregistration_id": "G2-CRYPTO-PERP-MVP",
        "preregistration_version": "0.1-draft",
        "status": "G2_READY_FOR_HUMAN_RATIFICATION",
        "ratified": False,
        "frozen": False,
        "g3_transition_authorized": False,
        "document_path": "docs/gates/g2/G2_PREREGISTRATION_TEMPLATE.md",
        "hash_algorithm": "SHA-256",
        "hash_path": None,
        "hash_value": None,
        "freeze_version": None,
        "created_at": "2026-07-13",
        "ratified_at": None,
        "frozen_at": None,
        "g3_authorized_at": None,
        "ratification_authority": "USER",
        "ratification_record_path": None,
        "freeze_record_path": None,
        "g3_authorization_record_path": None,
        "unresolved_decisions": list(validator.G2_UNRESOLVED),
        "next_allowed_gate": None,
        "g3_blocked": True,
        "results_present": False,
        "backtests_authorized": False,
        "signals_authorized": False,
        "test_final_locked": True,
        "testnet_authorized": False,
        "live_authorized": False,
        "real_money_authorized": False,
    }


def ratified_state() -> dict[str, object]:
    state = draft_state()
    state.update(
        status="G2_RATIFIED_PENDING_FREEZE",
        ratified=True,
        preregistration_version="1.0-ratified",
        ratified_at="2026-07-14T12:00:00+00:00",
        ratification_record_path="docs/gates/g2/G2_RATIFICATION_RECORD.md",
        unresolved_decisions=[],
    )
    return state


def frozen_state() -> dict[str, object]:
    state = ratified_state()
    state.update(
        status="G2_RATIFIED_AND_FROZEN",
        frozen=True,
        preregistration_version="1.0",
        document_path="docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.md",
        hash_path="docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.sha256",
        hash_value="0" * 64,
        freeze_version="1.0",
        frozen_at="2026-07-14T12:05:00+00:00",
        freeze_record_path="docs/gates/g2/freezes/G2_FREEZE_2026-07-14.md",
    )
    return state


def authorized_state() -> dict[str, object]:
    state = frozen_state()
    state.update(
        status="G2_CLOSED_G3_AUTHORIZED",
        g3_transition_authorized=True,
        g3_authorized_at="2026-07-14T13:00:00+00:00",
        g3_authorization_record_path="docs/gates/g3/G3_TRANSITION_AUTHORIZATION.md",
        g3_blocked=False,
        next_allowed_gate="G3",
    )
    return state


class HashPreregistrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "docs" / "gates" / "g2").mkdir(parents=True)
        self.source = "docs/gates/g2/template.md"
        self.manifest = "docs/gates/g2/template.sha256"
        (self.root / self.source).write_bytes(b"line one\r\nline two\n")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def run_cli(self, argv: list[str]) -> int:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return hash_cli.main(argv, root=self.root)

    def write_manifest(self, data: bytes) -> None:
        (self.root / self.manifest).write_bytes(data)

    def test_01_generation_hashes_exact_bytes(self) -> None:
        self.assertEqual(self.run_cli(["generate", self.source, "--output", self.manifest]), 0)
        expected = hash_cli.sha256_exact(self.root / self.source)
        self.assertEqual(
            (self.root / self.manifest).read_bytes(),
            f"{expected}  {self.source}\n".encode("ascii"),
        )

    def test_02_verification_accepts_unchanged_file(self) -> None:
        hash_cli.generate_manifest(self.root, self.source, self.manifest)
        self.assertEqual(self.run_cli(["verify", self.manifest]), 0)

    def test_03_verification_detects_modified_document(self) -> None:
        hash_cli.generate_manifest(self.root, self.source, self.manifest)
        (self.root / self.source).write_bytes(b"modified")
        self.assertEqual(self.run_cli(["verify", self.manifest]), 1)

    def test_04_generation_rejects_missing_source(self) -> None:
        self.assertEqual(
            self.run_cli(["generate", "missing.md", "--output", self.manifest]), 1
        )

    def test_05_verification_rejects_malformed_manifest(self) -> None:
        self.write_manifest(b"not-a-manifest\n")
        self.assertEqual(self.run_cli(["verify", self.manifest]), 1)

    def test_06_verification_rejects_invalid_uppercase_hash(self) -> None:
        self.write_manifest(f"{'A' * 64}  {self.source}\n".encode("ascii"))
        self.assertEqual(self.run_cli(["verify", self.manifest]), 1)

    def test_07_verification_rejects_traversal(self) -> None:
        self.write_manifest(f"{'0' * 64}  ../outside.md\n".encode("ascii"))
        self.assertEqual(self.run_cli(["verify", self.manifest]), 1)

    def test_08_verification_rejects_absolute_path(self) -> None:
        absolute = (self.root / self.source).resolve().as_posix()
        self.write_manifest(f"{'0' * 64}  {absolute}\n".encode("ascii"))
        self.assertEqual(self.run_cli(["verify", self.manifest]), 1)

    def test_09_verification_rejects_noncanonical_path(self) -> None:
        raw = "docs/gates/g2/./template.md"
        self.write_manifest(f"{'0' * 64}  {raw}\n".encode("ascii"))
        self.assertEqual(self.run_cli(["verify", self.manifest]), 1)

    def test_10_generation_rejects_source_equal_to_output(self) -> None:
        self.assertEqual(
            self.run_cli(["generate", self.source, "--output", self.source]), 1
        )

    def test_11_generation_rejects_missing_parent(self) -> None:
        self.assertEqual(
            self.run_cli(["generate", self.source, "--output", "missing/out.sha256"]), 1
        )

    def test_12_existing_manifest_is_not_overwritten(self) -> None:
        original = b"immutable manifest bytes\n"
        self.write_manifest(original)
        self.assertEqual(
            self.run_cli(["generate", self.source, "--output", self.manifest]), 1
        )
        self.assertEqual((self.root / self.manifest).read_bytes(), original)

    def test_13_verification_rejects_multiple_lines(self) -> None:
        line = f"{'0' * 64}  {self.source}\n".encode("ascii")
        self.write_manifest(line + line)
        self.assertEqual(self.run_cli(["verify", self.manifest]), 1)

    def test_14_verification_rejects_non_ascii_manifest(self) -> None:
        self.write_manifest(b"\xff\xfe\n")
        self.assertEqual(self.run_cli(["verify", self.manifest]), 1)

    def test_15_verification_rejects_missing_target(self) -> None:
        self.write_manifest(f"{'0' * 64}  docs/gates/g2/missing.md\n".encode("ascii"))
        self.assertEqual(self.run_cli(["verify", self.manifest]), 1)

    def test_symlink_escape_is_rejected_when_supported(self) -> None:
        with tempfile.TemporaryDirectory() as outside_temp:
            outside = Path(outside_temp) / "outside.md"
            outside.write_bytes(b"outside")
            link = self.root / "docs" / "gates" / "g2" / "link.md"
            try:
                link.symlink_to(outside)
            except (OSError, NotImplementedError) as exc:
                self.skipTest(f"symlinks unavailable: {exc}")
            self.write_manifest(f"{'0' * 64}  docs/gates/g2/link.md\n".encode("ascii"))
            self.assertEqual(self.run_cli(["verify", self.manifest]), 1)


class PreregistrationStateTests(unittest.TestCase):
    def assert_valid(self, state: dict[str, object]) -> None:
        self.assertEqual(validator.validate_preregistration_state(state), [])

    def assert_invalid(self, state: dict[str, object], fragment: str) -> None:
        errors = validator.validate_preregistration_state(state)
        self.assertTrue(any(fragment in error for error in errors), errors)

    def test_16_draft_is_valid(self) -> None:
        self.assert_valid(draft_state())

    def test_17_ratified_pending_freeze_is_valid(self) -> None:
        self.assert_valid(ratified_state())

    def test_18_frozen_with_g3_blocked_is_valid(self) -> None:
        self.assert_valid(frozen_state())

    def test_19_separately_authorized_g3_is_valid(self) -> None:
        self.assert_valid(authorized_state())

    def test_20_frozen_without_ratification_is_invalid(self) -> None:
        state = frozen_state()
        state["ratified"] = False
        self.assert_invalid(state, "ratified is incompatible")

    def test_21_g3_authorized_without_freeze_is_invalid(self) -> None:
        state = authorized_state()
        state["frozen"] = False
        self.assert_invalid(state, "frozen is incompatible")

    def test_22_pending_decisions_after_ratification_are_invalid(self) -> None:
        state = ratified_state()
        state["unresolved_decisions"] = list(validator.G2_UNRESOLVED)
        self.assert_invalid(state, "unresolved_decisions")

    def test_23_empty_decisions_before_ratification_are_invalid(self) -> None:
        state = draft_state()
        state["unresolved_decisions"] = []
        self.assert_invalid(state, "unresolved_decisions")

    def test_24_hash_in_draft_is_invalid(self) -> None:
        state = draft_state()
        state["hash_value"] = "0" * 64
        self.assert_invalid(state, "hash_value must be null")

    def test_25_next_gate_without_authorization_is_invalid(self) -> None:
        state = frozen_state()
        state["next_allowed_gate"] = "G3"
        self.assert_invalid(state, "next_allowed_gate is incompatible")

    def test_26_freeze_cannot_unlock_g3_automatically(self) -> None:
        state = frozen_state()
        state["g3_blocked"] = False
        state["next_allowed_gate"] = "G3"
        self.assert_invalid(state, "g3_blocked is incompatible")

    def test_27_required_dates_and_references_cannot_be_missing(self) -> None:
        state = ratified_state()
        state["ratified_at"] = None
        state["ratification_record_path"] = None
        self.assert_invalid(state, "ratified_at is required")
        self.assert_invalid(state, "ratification_record_path is required")


if __name__ == "__main__":
    unittest.main()
