from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bibliografia"))

import validate_research as validator  # noqa: E402


def canonical_text() -> str:
    return """# Document

**Estado:** ACTIVE_CANONICAL
**Canónico para:** test authority
**Autoridad:** test
**Última revisión:** 2026-07-14
**Sustituye:** none
**No contiene:** results
"""


def record(path: str, canonical_for: str = "unique authority") -> dict[str, object]:
    return {
        "path": path,
        "title": "Test",
        "canonical_for": canonical_for,
        "status": "ACTIVE_CANONICAL",
        "authority": "test",
        "required_for_tasks": ["test"],
        "supersedes": [],
        "last_reviewed": "2026-07-14",
        "gate": "GLOBAL",
        "validation_ids": ["TEST-001"],
    }


class CanonicalManifestTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "docs").mkdir()
        (self.root / "docs" / "one.md").write_text(canonical_text(), encoding="utf-8")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_manifest_valid(self) -> None:
        manifest = {"schema_version": "1.0", "documents": [record("docs/one.md")]}
        self.assertEqual(validator.validate_canonical_manifest(manifest, self.root), [])

    def test_missing_document_is_rejected(self) -> None:
        manifest = {"schema_version": "1.0", "documents": [record("docs/missing.md")]}
        self.assertTrue(any("missing" in error for error in validator.validate_canonical_manifest(manifest, self.root)))

    def test_duplicate_authority_is_rejected(self) -> None:
        (self.root / "docs" / "two.md").write_text(canonical_text(), encoding="utf-8")
        manifest = {
            "schema_version": "1.0",
            "documents": [record("docs/one.md", "same"), record("docs/two.md", "same")],
        }
        self.assertIn("duplicate canonical authority", validator.validate_canonical_manifest(manifest, self.root))

    def test_missing_metadata_is_rejected(self) -> None:
        (self.root / "docs" / "one.md").write_text("# Bare\n", encoding="utf-8")
        manifest = {"schema_version": "1.0", "documents": [record("docs/one.md")]}
        self.assertTrue(any("metadata" in error for error in validator.validate_canonical_manifest(manifest, self.root)))


class DocumentationPolicyTests(unittest.TestCase):
    def test_active_archive_link_requires_lineage_section(self) -> None:
        bad = "# Active\n\n## Details\n\n[old](../archive/old.md)\n"
        good = "# Active\n\n## Linaje histórico\n\n[old](../archive/old.md)\n"
        self.assertTrue(validator.validate_active_archive_links(bad))
        self.assertEqual(validator.validate_active_archive_links(good), [])

    def test_archive_banner_is_required(self) -> None:
        self.assertTrue(validator.validate_archive_banner("# Old\n"))
        valid = (
            "> HISTÓRICO / NO OPERATIVO.\n"
            "> No usar como instrucción actual.\n"
            "> Sustituido por: `docs/DOCS_INDEX.md`.\n"
        )
        self.assertEqual(validator.validate_archive_banner(valid), [])

    def test_claude_import_is_required(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "AGENTS.md").write_text("# Agents\n", encoding="utf-8")
            (root / "CLAUDE.md").write_text("# Missing import\n", encoding="utf-8")
            (root / "README.md").write_text("# Readme\n", encoding="utf-8")
            (root / "docs").mkdir()
            (root / "docs" / "CLAUDE.md").write_text("@AGENTS.md\n", encoding="utf-8")
            self.assertTrue(any("import" in error for error in validator.validate_agent_entrypoints(root)))

    def test_oversized_agents_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "AGENTS.md").write_text("\n".join(["line"] * 161), encoding="utf-8")
            (root / "CLAUDE.md").write_text("@AGENTS.md\n", encoding="utf-8")
            (root / "README.md").write_text("# Readme\n", encoding="utf-8")
            (root / "docs").mkdir()
            (root / "docs" / "CLAUDE.md").write_text("@AGENTS.md\n", encoding="utf-8")
            self.assertTrue(any("160" in error for error in validator.validate_agent_entrypoints(root)))

    def test_moved_routes_exist_and_legacy_routes_do_not(self) -> None:
        self.assertTrue((ROOT / "docs" / "core" / "DECISIONS.md").is_file())
        self.assertTrue((ROOT / "docs" / "gates" / "g2" / "README.md").is_file())
        self.assertFalse((ROOT / "02_DECISIONS.md").exists())
        self.assertFalse((ROOT / "docs" / "preregistration").exists())


class GateAndSkillTests(unittest.TestCase):
    def test_incoherent_g2_is_rejected(self) -> None:
        state = json.loads((ROOT / "docs" / "gates" / "g2" / "G2_PREREGISTRATION_STATUS.json").read_text(encoding="utf-8"))
        state["frozen"] = True
        self.assertTrue(validator.validate_preregistration_state(state))

    def test_altered_g1_decision_is_rejected(self) -> None:
        current = (ROOT / "docs" / "core" / "DECISIONS.md").read_text(encoding="utf-8")
        tagged = subprocess.check_output(["git", "show", "g1-ratified:02_DECISIONS.md"], cwd=ROOT).decode("utf-8")
        self.assertEqual(validator.validate_g1_protected_decisions(current, tagged), [])
        altered = current.replace("el contrato del MVP es el **perpetuo", "el contrato del MVP NO es el **perpetuo", 1)
        self.assertTrue(any("D-20" in error for error in validator.validate_g1_protected_decisions(altered, tagged)))

    def test_malformed_skill_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / ".agents" / "skills" / "bad" / "SKILL.md"
            path.parent.mkdir(parents=True)
            path.write_text("# No frontmatter\n", encoding="utf-8")
            self.assertTrue(validator.validate_skill_file(path, root))

    def test_missing_skill_workflow_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / ".agents" / "skills" / "demo" / "SKILL.md"
            path.parent.mkdir(parents=True)
            path.write_text(
                "---\nname: demo\ndescription: Use for a sufficiently detailed repository audit workflow.\n---\n\n"
                "Read `../../../docs/workflows/MISSING.md`. Run validator and `git diff --check`. Never authorize gates.\n",
                encoding="utf-8",
            )
            self.assertTrue(any("workflow missing" in error for error in validator.validate_skill_file(path, root)))


class EvidenceCoverageTests(unittest.TestCase):
    def test_evidence_map_cannot_overstate_ledger(self) -> None:
        ledger = "| Clave | P | Estado real | Cobertura |\n|---|---|---|---|\n| source2026 | P1 | DIRECTED_READING | nota |\n"
        valid = "| Fuente | Evidencia | Cobertura |\n|---|---|---|\n| Source [@source2026] | x | DIRECTED_READING + nota |\n"
        invalid = valid.replace("DIRECTED_READING", "COMPLETE_ARTICLE")
        self.assertEqual(validator.validate_evidence_map_coverage(valid, ledger), [])
        self.assertTrue(validator.validate_evidence_map_coverage(invalid, ledger))

    def test_unledgered_source_must_be_explicit(self) -> None:
        evidence = "| Fuente | Evidencia | Cobertura |\n|---|---|---|\n| Source [@missing2026] | x | AVAILABLE |\n"
        self.assertTrue(any("NOT_LEDGERED" in error for error in validator.validate_evidence_map_coverage(evidence, "")))


class ArchiveIndexTests(unittest.TestCase):
    def test_archive_inventory_and_hash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archived = root / "docs" / "archive" / "old.md"
            archived.parent.mkdir(parents=True)
            archived.write_text("historical\n", encoding="utf-8")
            sha = hashlib.sha256(archived.read_bytes()).hexdigest()
            tracked = {"docs/archive/ARCHIVE_INDEX.md", "docs/archive/old.md"}
            index = (
                "| Original | Archived | Class | Date | Canon | Extracted | Reason | SHA | Commit |\n"
                "|---|---|---|---|---|---|---|---|---|\n"
                f"| `old.md` | `docs/archive/old.md` | LEGACY | 2026-07-14 | `docs/x.md` | x | x | `{sha}` | `abc` |\n"
            )
            self.assertEqual(validator.validate_archive_index(index, root, tracked), [])
            archived.write_text("changed\n", encoding="utf-8")
            self.assertTrue(any("hash mismatch" in error for error in validator.validate_archive_index(index, root, tracked)))


if __name__ == "__main__":
    unittest.main()
