"""Read-only consistency checks for the research dossier (v1.2)."""
from __future__ import annotations

import csv
import hashlib
import re
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
BASELINE = ROOT / "_baseline_original_20260711_111802"
EXCLUDED_PREFIXES = ("_baseline_original", "_pre_claude_review", "_archive_deprecated", "_pre_v12_cleanup", "_pre_expert_consolidation", ".claude")


def is_active(path: Path) -> bool:
    rel = path.relative_to(ROOT)
    return not str(rel).startswith(EXCLUDED_PREFIXES)


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def bib_entries(text: str):
    starts = list(re.finditer(r"(?m)^@(\w+)\s*\{\s*([^,\s]+)\s*,", text))
    parsed = []
    for index, match in enumerate(starts):
        end = starts[index + 1].start() if index + 1 < len(starts) else len(text)
        body = text[match.end():end]
        fields = {name.lower(): value.strip() for name, value in re.findall(
            r"(?m)^\s*(\w+)\s*=\s*\{([^}]*(?:\}[^,\n]*)?)\}\s*,?", body
        )}
        parsed.append((match.group(1).lower(), match.group(2), fields))
    return parsed


def check(condition: bool, message: str, failures: list[str]):
    if not condition:
        failures.append(message)


def main() -> int:
    failures: list[str] = []
    warnings: list[str] = []

    # --- BibTeX ---
    entries = bib_entries((ROOT / "references.bib").read_text(encoding="utf-8"))
    keys = [key for _, key, _ in entries]
    check(not [k for k, n in Counter(keys).items() if n > 1], "duplicate BibTeX key", failures)
    dois = []
    for entry_type, key, fields in entries:
        required = {"author", "title", "year"}
        required |= {"journal", "volume", "pages"} if entry_type == "article" else set()
        required |= {"publisher"} if entry_type == "book" else set()
        required |= {"institution"} if entry_type == "techreport" else set()
        check(required <= fields.keys(), f"missing required field: {key}", failures)
        if "doi" in fields:
            dois.append(fields["doi"].lower().removeprefix("https://doi.org/"))
    check(not [d for d, n in Counter(dois).items() if n > 1], "duplicate DOI", failures)

    # --- citations across active markdown ---
    cited = set()
    markdown = [p for p in ROOT.rglob("*.md") if is_active(p)]
    for path in markdown:
        for group in re.findall(r"\[\s*@([^\]]+)\]", path.read_text(encoding="utf-8")):
            cited |= set(re.findall(r"@?([A-Za-z][A-Za-z0-9_:-]*)", group))
    check(not (cited - set(keys)), f"orphan citations: {sorted(cited - set(keys))}", failures)
    check(not (set(keys) - cited), f"unused entries: {sorted(set(keys) - cited)}", failures)

    # --- downloads manifest ---
    with (ROOT / "bibliografia" / "sources_manifest.csv").open(encoding="utf-8-sig", newline="") as stream:
        manifest = list(csv.DictReader(stream))
    for row in manifest:
        path = ROOT / "bibliografia" / row["relative_path"]
        check(path.exists(), f"missing download: {row['relative_path']}", failures)
        if not path.exists():
            continue
        check(path.stat().st_size == int(row["size_bytes"]), f"size mismatch: {path.name}", failures)
        check(digest(path) == row["sha256"].upper(), f"hash mismatch: {path.name}", failures)
        check(path.suffix.lower() != ".pdf" or path.read_bytes()[:5] == b"%PDF-", f"bad PDF: {path.name}", failures)

    # --- baseline integrity; original PDFs now live in docs/source_material/ ---
    initial_docs = ["01_EXECUTIVE_SUMMARY.md", "02_DECISIONS.md", "03_BIBLIOGRAPHY.md", "references.bib"]
    original_pdfs = ["Marco de investigación a fondo.pdf", "MVP Trading Cuantitativo en Python.pdf"]
    for name in initial_docs + original_pdfs:
        check((BASELINE / name).exists(), f"missing baseline: {name}", failures)
    for name in original_pdfs:
        active_pdf = ROOT / "docs" / "source_material" / name
        check(active_pdf.exists(), f"missing original PDF: docs/source_material/{name}", failures)
        if active_pdf.exists():
            check(digest(active_pdf) == digest(BASELINE / name), f"original PDF changed: {name}", failures)

    # --- ADR ---
    decisions = (ROOT / "02_DECISIONS.md").read_text(encoding="utf-8")
    blocks = re.split(r"(?m)(?=^## D-\d+ —)", decisions)[1:]
    labels = [
        "Estado", "Fecha", "Problema", "Alternativas", "Evidencia", "Decisión", "Justificación",
        "Consecuencias", "Riesgos", "Condición de reversión", "Impacto arquitectónico",
        "Pruebas necesarias", "Ratificación requerida",
    ]
    check(len(blocks) == 22, f"expected 22 ADR, found {len(blocks)}", failures)
    for block in blocks:
        decision = re.search(r"D-\d+", block).group(0)
        for label in labels:
            check(f"**{label}:**" in block, f"{decision} missing {label}", failures)

    # --- P0 notes ---
    notes = sorted((ROOT / "bibliografia" / "notes").glob("*.md"))
    check(len(notes) == 6, f"expected 6 P0 notes, found {len(notes)}", failures)
    for note in notes:
        present = {int(n) for n in re.findall(r"(?m)^(\d+)\.\s+\*\*", note.read_text(encoding="utf-8"))}
        check(present == set(range(1, 19)), f"incomplete P0 note: {note.name}", failures)

    # --- open decisions: 20 unique IDs, >=6 resolved ---
    open_doc = (ROOT / "04_OPEN_DECISIONS.md").read_text(encoding="utf-8")
    open_dec = re.findall(r"(?m)^\|\s*(O-\d+)\s*\|", open_doc)
    check(len(open_dec) == 20, f"expected 20 open-decision rows, found {len(open_dec)}", failures)
    check(len(set(open_dec)) == len(open_dec), "duplicate open decision IDs", failures)
    resolved = len(re.findall(r"(?m)^\|\s*O-\d+\s*\|[^|]*\|\s*RESUELTA", open_doc))
    check(resolved >= 9, f"expected >=9 resolved decisions (v1.2: 6, G1: 3), found {resolved}", failures)

    # --- archived docs stay out of active tree ---
    for stale in ("00_RESEARCH_MERGE_PLAN.md", "bibliografia/BIBLIOGRAPHY_CONSISTENCY_REPORT.md"):
        check(not (ROOT / stale).exists(), f"archived file still active: {stale}", failures)

    # --- backups with manifests ---
    pre = sorted(ROOT.glob("_pre_claude_review_*"))
    check(bool(pre) and (pre[0] / "PRE_REVIEW_MANIFEST.txt").exists(), "missing pre-review backup manifest", failures)
    pre12 = sorted(ROOT.glob("_pre_v12_cleanup_*"))
    check(bool(pre12) and (pre12[0] / "PRE_V12_MANIFEST.txt").exists(), "missing pre-v12 backup manifest", failures)
    for arc in sorted(ROOT.glob("_archive_deprecated_*")):
        check((arc / "ARCHIVE_MANIFEST.md").exists(), f"archive without manifest: {arc.name}", failures)

    # --- v1.2: root hygiene ---
    root_md = sorted(p.name for p in ROOT.glob("*.md"))
    expected_root = ["01_EXECUTIVE_SUMMARY.md", "02_DECISIONS.md", "03_BIBLIOGRAPHY.md",
                     "04_OPEN_DECISIONS.md", "05_SOURCE_TRACEABILITY.md", "AGENTS.md", "README.md"]
    check(root_md == expected_root, f"unexpected root markdown set: {root_md}", failures)
    for cfg in (".gitignore", ".gitattributes"):
        check((ROOT / cfg).exists(), f"missing {cfg}", failures)
    # G0 cerrado por el usuario (2026-07): el repositorio Git ya existe legítimamente.
    check((ROOT / ".git").exists(), "missing .git (G0 was closed; repository expected)", failures)

    # --- v1.2: expected structure files ---
    expected_files = [
        "docs/research/CRYPTO_FUTURES_DUE_DILIGENCE.md",
        "docs/research/MVP_STRATEGY_AND_FREQUENCY.md",
        "docs/architecture/SYSTEM_BLUEPRINT.md",
        "docs/architecture/LEVERAGE_AND_RISK_POLICY.md",
        "docs/architecture/COST_MODEL_SPEC.md",
        "docs/roadmaps/ROADMAP.md",
        "bibliografia/REDISTRIBUTION_POLICY.md",
        "bibliografia/user_provided/inbox/README.md",
        "bibliografia/user_provided/manifests/manual_bibliography_manifest.csv",
        "bibliografia/user_provided/manifests/rename_log.json",
        "docs/audit/v1/00_AUDIT_REPORT.md",
        "docs/audit/v1_1/06_CLAUDE_REVIEW_REPORT.md",
        "docs/history/CHANGELOG_RESEARCH_V1.md",
        "AGENTS.md",
        "docs/knowledge/QUANT_CRYPTO_FUTURES_DOMAIN_DOSSIER.md",
        "docs/knowledge/QUANT_RESEARCH_METHODS_PLAYBOOK.md",
        "docs/knowledge/READING_LEDGER.md",
        "docs/knowledge/G2_READINESS_BRIEF.md",
    ]
    manual_notes = list((ROOT / "bibliografia" / "notes" / "manual").glob("*.md"))
    check(len(manual_notes) >= 4, f"expected >=4 manual notes, found {len(manual_notes)}", failures)
    for rel in expected_files:
        check((ROOT / rel).exists(), f"missing expected file: {rel}", failures)

    # --- v1.2: no trading code, no secrets ---
    py_files = [p for p in ROOT.rglob("*.py") if is_active(p)]
    allowed_py = {ROOT / "bibliografia" / "validate_research.py"}
    extra_py = [str(p.relative_to(ROOT)) for p in py_files if p not in allowed_py]
    check(not extra_py, f"unexpected python files (no trading code allowed): {extra_py}", failures)

    secret_patterns = [
        re.compile(r'(?i)api[_-]?key\s*[:=]\s*["\']?[A-Za-z0-9/+_\-]{16,}'),
        re.compile(r'(?i)(secret|token)\s*[:=]\s*["\']?[A-Za-z0-9._/+\-]{16,}'),
        re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----"),
        re.compile(r"AKIA[0-9A-Z]{16}"),
        re.compile(r"(?i)(mnemonic|seed phrase)\s*[:=]"),
    ]
    for path in [p for p in ROOT.rglob("*") if p.is_file() and is_active(p)
                 and p.suffix.lower() in (".md", ".py", ".csv", ".bib", ".txt", ".json", ".yml", ".yaml", ".toml")]:
        text = path.read_text(encoding="utf-8", errors="ignore")
        for rx in secret_patterns:
            if rx.search(text):
                failures.append(f"possible secret pattern in {path.relative_to(ROOT)} (redacted)")
                break
    for env in ROOT.rglob(".env*"):
        if is_active(env) and env.name != ".env.example":
            failures.append(f"env file present: {env.relative_to(ROOT)}")

    status = "PASS" if not failures else "FAIL"
    print(f"{status}: {len(entries)} BibTeX entries; {len(cited)} cited keys; {len(manifest)} downloads; "
          f"{len(blocks)} ADR; {len(notes)} P0 notes; {len(open_dec)} decision rows ({resolved} resolved)")
    for failure in failures:
        print(f"- {failure}")
    for warning in warnings:
        print(f"~ {warning}")
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
