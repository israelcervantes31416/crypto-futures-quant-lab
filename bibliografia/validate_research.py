"""Read-only consistency checks for the post-G1 research dossier.

Modes:
  repo       checks only reproducible, Git-tracked repository state.
  local-full adds ignored downloads, local-only material and backup integrity.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import subprocess
from collections import Counter
from pathlib import Path
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parent.parent
ALLOWED_LEDGER_STATES = {
    "COMPLETE_ARTICLE",
    "RELEVANT_CHAPTERS_COMPLETE",
    "DIRECTED_READING",
    "PARTIAL",
    "UNREADABLE",
    "ACCESS_PENDING",
    "VERIFIED_METADATA_ONLY",
}
ALLOWED_TRACKED_BINARIES = {
    "docs/source_material/Marco de investigación a fondo.pdf",
    "docs/source_material/MVP Trading Cuantitativo en Python.pdf",
}
PRIVATE_BINARY_SUFFIXES = {
    ".pdf", ".epub", ".mobi", ".jpg", ".jpeg", ".png", ".doc", ".docx"
}
TEXT_SUFFIXES = {
    ".md", ".py", ".csv", ".bib", ".txt", ".json", ".yml", ".yaml", ".toml", ".ini", ".cfg"
}
LOCAL_EXCLUDED_PREFIXES = (
    "_baseline_original", "_pre_claude_review", "_archive_deprecated",
    "_pre_v12_cleanup", "_pre_expert_consolidation", ".git", ".claude",
)
EXPECTED_PYTHON_FILES = {
    "bibliografia/hash_preregistration.py",
    "bibliografia/validate_research.py",
    "tests/test_hash_preregistration.py",
}
G2_UNRESOLVED = ["O-06", "O-07", "O-08", "O-10", "O-11", "O-12", "O-13", "O-14"]
G1_PROTECTED_BLOCK_HASHES = {
    "D-20": "C519D2566E534774F48D9982306756C6607A5D157062D90EB62E32F22A826B66",
    "D-21": "79BB55098A03BC6540D1EDBD085F29ADA1EFED5697013C5D97F09080F9CA1E2A",
    "D-22": "79FAA0B538688CBAD7DA5EDE7575B078EF8B5B2783CF22F9043C384F30546118",
}


class Results:
    def __init__(self) -> None:
        self.failures: list[str] = []
        self.warnings: list[str] = []
        self.info: list[str] = []

    def check(self, condition: bool, message: str) -> None:
        if not condition:
            self.failures.append(message)

    def warn(self, condition: bool, message: str) -> None:
        if not condition:
            self.warnings.append(message)


def digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest().upper()


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="strict")


def git_tracked(results: Results) -> set[str]:
    try:
        process = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=ROOT,
            check=True,
            capture_output=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        results.failures.append(f"git ls-files failed: {exc}")
        return set()
    return {item.decode("utf-8").replace("\\", "/") for item in process.stdout.split(b"\0") if item}


def bib_entries(text: str) -> list[tuple[str, str, dict[str, str]]]:
    starts = list(re.finditer(r"(?m)^@(\w+)\s*\{\s*([^,\s]+)\s*,", text))
    parsed: list[tuple[str, str, dict[str, str]]] = []
    for index, match in enumerate(starts):
        end = starts[index + 1].start() if index + 1 < len(starts) else len(text)
        body = text[match.end():end]
        fields = {
            name.lower(): value.strip()
            for name, value in re.findall(
                r"(?m)^\s*(\w+)\s*=\s*\{([^}]*(?:\}[^,\n]*)?)\}\s*,?", body
            )
        }
        parsed.append((match.group(1).lower(), match.group(2), fields))
    return parsed


def tracked_paths(tracked: set[str], suffixes: set[str] | None = None) -> list[Path]:
    paths: list[Path] = []
    for rel in sorted(tracked):
        path = ROOT / rel
        if not path.is_file():
            continue
        if suffixes is None or path.suffix.lower() in suffixes:
            paths.append(path)
    return paths


def is_active_local(path: Path) -> bool:
    rel = path.relative_to(ROOT).as_posix()
    return not rel.startswith(LOCAL_EXCLUDED_PREFIXES)


def check_bibtex_and_citations(results: Results, tracked: set[str]) -> tuple[int, int]:
    bib_path = ROOT / "references.bib"
    results.check("references.bib" in tracked and bib_path.is_file(), "references.bib is not tracked/present")
    if not bib_path.is_file():
        return 0, 0

    entries = bib_entries(read_text(bib_path))
    keys = [key for _, key, _ in entries]
    results.check(not [key for key, count in Counter(keys).items() if count > 1], "duplicate BibTeX key")

    dois: list[str] = []
    for entry_type, key, fields in entries:
        required = {"author", "title", "year"}
        if entry_type == "article":
            required |= {"journal", "volume", "pages"}
        elif entry_type == "book":
            required.add("publisher")
        elif entry_type == "techreport":
            required.add("institution")
        results.check(required <= fields.keys(), f"missing required BibTeX field: {key}")
        if "doi" in fields:
            dois.append(fields["doi"].lower().removeprefix("https://doi.org/"))
    results.check(not [doi for doi, count in Counter(dois).items() if count > 1], "duplicate DOI")

    cited: set[str] = set()
    for path in tracked_paths(tracked, {".md"}):
        for group in re.findall(r"\[\s*@([^\]]+)\]", read_text(path)):
            cited |= set(re.findall(r"@?([A-Za-z][A-Za-z0-9_:-]*)", group))
    results.check(not (cited - set(keys)), f"orphan citations: {sorted(cited - set(keys))}")
    results.check(not (set(keys) - cited), f"unused entries: {sorted(set(keys) - cited)}")
    return len(entries), len(cited)


def load_download_manifest(results: Results) -> list[dict[str, str]]:
    path = ROOT / "bibliografia" / "sources_manifest.csv"
    if not path.is_file():
        results.failures.append("missing bibliografia/sources_manifest.csv")
        return []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    required = {"title", "sha256", "size_bytes", "relative_path", "verification_status"}
    results.check(bool(rows) and required <= set(rows[0]), "download manifest missing required columns")
    results.check(len(rows) == 27, f"expected 27 download rows, found {len(rows)}")
    relative_paths = [row.get("relative_path", "") for row in rows]
    hashes = [row.get("sha256", "").upper() for row in rows]
    results.check(not [item for item, count in Counter(relative_paths).items() if count > 1], "duplicate download path")
    results.check(not [item for item, count in Counter(hashes).items() if count > 1], "duplicate download SHA-256")
    for row in rows:
        rel = row.get("relative_path", "")
        sha = row.get("sha256", "")
        size = row.get("size_bytes", "")
        results.check(bool(rel) and not Path(rel).is_absolute() and ".." not in Path(rel).parts, f"unsafe download path: {rel}")
        results.check(bool(re.fullmatch(r"[A-Fa-f0-9]{64}", sha)), f"invalid manifest SHA-256: {rel}")
        results.check(size.isdigit(), f"invalid manifest size: {rel}")
    return rows


def check_structure_and_decisions(results: Results, tracked: set[str]) -> tuple[int, int, int]:
    expected_root = {
        "01_EXECUTIVE_SUMMARY.md", "02_DECISIONS.md", "03_BIBLIOGRAPHY.md",
        "04_OPEN_DECISIONS.md", "05_SOURCE_TRACEABILITY.md", "AGENTS.md", "README.md",
    }
    root_markdown = {path.name for path in ROOT.glob("*.md") if path.is_file()}
    results.check(root_markdown == expected_root, f"unexpected root markdown set: {sorted(root_markdown)}")
    for rel in (
        ".gitignore", ".gitattributes",
        "docs/research/CRYPTO_FUTURES_DUE_DILIGENCE.md",
        "docs/research/MVP_STRATEGY_AND_FREQUENCY.md",
        "docs/architecture/SYSTEM_BLUEPRINT.md",
        "docs/architecture/LEVERAGE_AND_RISK_POLICY.md",
        "docs/architecture/COST_MODEL_SPEC.md",
        "docs/roadmaps/ROADMAP.md",
        "docs/decisions/G1_RATIFICATION_TEMPLATE.md",
        "docs/history/CHANGELOG_POST_G1.md",
        "bibliografia/REDISTRIBUTION_POLICY.md",
        "bibliografia/user_provided/inbox/README.md",
        "bibliografia/user_provided/manifests/manual_bibliography_manifest.csv",
        "bibliografia/user_provided/manifests/rename_log.json",
        "docs/audit/v1/00_AUDIT_REPORT.md",
        "docs/audit/v1_1/06_CLAUDE_REVIEW_REPORT.md",
        "docs/history/CHANGELOG_RESEARCH_V1.md",
        "docs/knowledge/QUANT_CRYPTO_FUTURES_DOMAIN_DOSSIER.md",
        "docs/knowledge/QUANT_RESEARCH_METHODS_PLAYBOOK.md",
        "docs/knowledge/READING_LEDGER.md",
        "docs/knowledge/G2_READINESS_BRIEF.md",
        "docs/evidence/BINANCE_USDM_AUTHENTICATED_ACCESS_2026-07-13.md",
        "docs/preregistration/README.md",
        "docs/preregistration/G2_PREREGISTRATION_TEMPLATE.md",
        "docs/preregistration/G2_DECISION_PACKET.md",
        "docs/preregistration/G2_PREREGISTRATION_STATUS.json",
        "bibliografia/hash_preregistration.py",
        "tests/test_hash_preregistration.py",
    ):
        results.check(rel in tracked and (ROOT / rel).is_file(), f"missing/untracked expected file: {rel}")

    for stale in ("00_RESEARCH_MERGE_PLAN.md", "bibliografia/BIBLIOGRAPHY_CONSISTENCY_REPORT.md"):
        results.check(stale not in tracked and not (ROOT / stale).exists(), f"archived file still active: {stale}")

    decisions_path = ROOT / "02_DECISIONS.md"
    if not decisions_path.is_file():
        results.failures.append("missing 02_DECISIONS.md")
        return 0, 0, 0
    decisions = read_text(decisions_path)
    blocks = re.split(r"(?m)(?=^## D-\d+ —)", decisions)[1:]
    labels = [
        "Estado", "Fecha", "Problema", "Alternativas", "Evidencia", "Decisión", "Justificación",
        "Consecuencias", "Riesgos", "Condición de reversión", "Impacto arquitectónico",
        "Pruebas necesarias", "Ratificación requerida",
    ]
    results.check(len(blocks) == 22, f"expected 22 ADR, found {len(blocks)}")
    for block in blocks:
        match = re.search(r"D-\d+", block)
        decision = match.group(0) if match else "unknown ADR"
        for label in labels:
            results.check(f"**{label}:**" in block, f"{decision} missing {label}")

    for decision, expected_hash in G1_PROTECTED_BLOCK_HASHES.items():
        match = re.search(rf"(?ms)^## {decision} —.*?(?=^## |\Z)", decisions)
        results.check(bool(match), f"missing protected decision block: {decision}")
        if match:
            actual_hash = hashlib.sha256(match.group(0).encode("utf-8")).hexdigest().upper()
            results.check(
                actual_hash == expected_hash,
                f"protected decision changed without a new ratified ADR: {decision}",
            )

    open_path = ROOT / "04_OPEN_DECISIONS.md"
    if not open_path.is_file():
        results.failures.append("missing 04_OPEN_DECISIONS.md")
        return len(blocks), 0, 0
    open_doc = read_text(open_path)
    rows = re.findall(r"(?m)^\|\s*(O-\d+)\s*\|", open_doc)
    results.check(len(rows) == 20, f"expected 20 open-decision rows, found {len(rows)}")
    results.check(len(set(rows)) == len(rows), "duplicate open decision IDs")
    resolved = len(re.findall(r"(?m)^\|\s*O-\d+\s*\|[^|]*\|\s*RESUELTA", open_doc))
    results.check(resolved >= 9, f"expected >=9 resolved decisions, found {resolved}")
    return len(blocks), len(rows), resolved


def check_notes_and_ledger(results: Results, tracked: set[str]) -> tuple[int, int]:
    p0_notes = sorted((ROOT / "bibliografia" / "notes").glob("*.md"))
    results.check(len(p0_notes) == 6, f"expected 6 P0 notes, found {len(p0_notes)}")
    for note in p0_notes:
        rel = note.relative_to(ROOT).as_posix()
        results.check(rel in tracked, f"P0 note is not tracked: {rel}")
        fields = {int(number) for number in re.findall(r"(?m)^(\d+)\.\s+\*\*", read_text(note))}
        results.check(fields == set(range(1, 19)), f"incomplete P0 note: {note.name}")

    manual_notes = sorted((ROOT / "bibliografia" / "notes" / "manual").glob("*.md"))
    results.check(len(manual_notes) >= 4, f"expected >=4 manual notes, found {len(manual_notes)}")
    for note in manual_notes:
        rel = note.relative_to(ROOT).as_posix()
        results.check(rel in tracked, f"manual note is not tracked: {rel}")
        numbers = [int(number) for number in re.findall(r"(?m)^(\d+)\.\s+\*\*", read_text(note))]
        results.check(numbers == list(range(1, 26)), f"manual note must have exactly ordered fields 1..25: {note.name}")

    ledger_path = ROOT / "docs" / "knowledge" / "READING_LEDGER.md"
    if not ledger_path.is_file():
        results.failures.append("missing READING_LEDGER.md")
        return len(p0_notes), len(manual_notes)
    ledger = read_text(ledger_path)
    for note_ref in sorted(set(re.findall(r"`(notes/(?:manual/)?[^`]+\.md)`", ledger))):
        note_path = ROOT / "bibliografia" / note_ref
        results.check(note_path.is_file(), f"ledger cites missing note: {note_ref}")
        results.check(note_path.relative_to(ROOT).as_posix() in tracked, f"ledger cites untracked note: {note_ref}")

    for line_number, line in enumerate(ledger.splitlines(), start=1):
        if not line.startswith("|") or re.match(r"^\|\s*[-:]+", line):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if not cells or cells[0].lower() in {"clave", "fuente"}:
            continue
        state_cell = cells[2] if len(cells) >= 4 else cells[1] if len(cells) >= 3 else ""
        state = state_cell.strip("`")
        results.check(state in ALLOWED_LEDGER_STATES, f"invalid ledger state at line {line_number}: {state_cell}")
        if state == "COMPLETE_ARTICLE":
            refs = re.findall(r"`(notes/(?:manual/)?[^`]+\.md)`", line)
            results.check(bool(refs), f"COMPLETE_ARTICLE without note at ledger line {line_number}")
    return len(p0_notes), len(manual_notes)


def check_markdown_links(results: Results, tracked: set[str]) -> None:
    link_pattern = re.compile(r"!?\[[^\]]*\]\((<[^>]+>|[^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\)")
    for path in tracked_paths(tracked, {".md"}):
        text = read_text(path)
        for match in link_pattern.finditer(text):
            raw = match.group(1).strip("<>")
            if raw.startswith("#"):
                continue
            parsed = urlsplit(raw)
            if parsed.scheme or raw.startswith("//"):
                continue
            target_text = unquote(raw.split("#", 1)[0])
            if not target_text:
                continue
            target = (ROOT / target_text.lstrip("/")) if target_text.startswith("/") else (path.parent / target_text)
            results.check(target.exists(), f"broken Markdown link in {path.relative_to(ROOT)}: {raw}")


def check_post_g1_language(results: Results, tracked: set[str]) -> None:
    canonical = [
        "01_EXECUTIVE_SUMMARY.md", "02_DECISIONS.md", "04_OPEN_DECISIONS.md",
        "05_SOURCE_TRACEABILITY.md", "README.md", "AGENTS.md", "docs/history/CHANGELOG_POST_G1.md",
    ]
    for rel in canonical:
        path = ROOT / rel
        if path.is_file():
            results.check("g1 cerrado y ratificado" in read_text(path).lower(), f"missing post-G1 marker in {rel}")

    current_markdown = [
        path for path in tracked_paths(tracked, {".md"})
        if not path.relative_to(ROOT).as_posix().startswith(("docs/audit/", "docs/history/", "docs/handoffs/"))
    ]
    forbidden = {
        r"g1\s+ratificado\s+en\s+rama": "G1 ratificado en rama",
        r"g1\s+cerrado\s+en\s+rama": "G1 cerrado en rama",
        r"d-16\s+abierta": "D-16 abierta",
    }
    for path in current_markdown:
        text = read_text(path)
        for pattern, label in forbidden.items():
            results.check(not re.search(pattern, text, flags=re.IGNORECASE), f"obsolete active phrase '{label}' in {path.relative_to(ROOT)}")

    readme = read_text(ROOT / "README.md")
    brief = read_text(ROOT / "docs" / "knowledge" / "G2_READINESS_BRIEF.md")
    results.check(
        "G2_READY_FOR_HUMAN_RATIFICATION / NO ABIERTO" in readme,
        "README must mark G2 ready for human ratification but not open",
    )
    results.check(
        "Estado actual: G2_READY_FOR_HUMAN_RATIFICATION" in brief,
        "G2 brief must mark readiness for human ratification",
    )


def check_preregistration(results: Results, tracked: set[str]) -> None:
    status_rel = "docs/preregistration/G2_PREREGISTRATION_STATUS.json"
    template_rel = "docs/preregistration/G2_PREREGISTRATION_TEMPLATE.md"
    packet_rel = "docs/preregistration/G2_DECISION_PACKET.md"
    evidence_rel = "docs/evidence/BINANCE_USDM_AUTHENTICATED_ACCESS_2026-07-13.md"
    reserved_hash_rel = "docs/preregistration/G2_PREREGISTRATION_FROZEN.sha256"
    for rel in (status_rel, template_rel, packet_rel, evidence_rel):
        results.check(rel in tracked and (ROOT / rel).is_file(), f"missing/untracked G2 artifact: {rel}")
    if not (ROOT / status_rel).is_file():
        return

    try:
        status = json.loads(read_text(ROOT / status_rel))
    except (json.JSONDecodeError, UnicodeError) as exc:
        results.failures.append(f"invalid G2 status JSON: {exc}")
        return
    required_keys = {
        "schema_version", "gate", "preregistration_id", "preregistration_version", "status",
        "ratified", "frozen", "document_path", "hash_algorithm", "hash_path", "hash_value",
        "created_at", "ratified_at", "frozen_at", "ratification_authority",
        "unresolved_decisions", "next_allowed_gate", "g3_blocked",
    }
    results.check(set(status) == required_keys, f"G2 status schema keys differ: {sorted(set(status) ^ required_keys)}")
    results.check(status.get("schema_version") == "1.0", "unsupported G2 status schema_version")
    results.check(status.get("gate") == "G2", "G2 status gate must be G2")
    results.check(status.get("preregistration_id") == "G2-CRYPTO-PERP-MVP", "unexpected preregistration_id")
    results.check(status.get("hash_algorithm") == "SHA-256", "G2 hash algorithm must be SHA-256")
    results.check(status.get("document_path") == template_rel, "G2 document_path must reference canonical template")
    results.check(status.get("ratification_authority") == "USER", "G2 ratification authority must be USER")
    results.check(status.get("unresolved_decisions") == G2_UNRESOLVED, "G2 unresolved decision catalog changed")
    results.check(isinstance(status.get("ratified"), bool), "G2 ratified must be boolean")
    results.check(isinstance(status.get("frozen"), bool), "G2 frozen must be boolean")
    results.check(isinstance(status.get("g3_blocked"), bool), "G2 g3_blocked must be boolean")

    ratified = status.get("ratified") is True
    frozen = status.get("frozen") is True
    results.check(not frozen or ratified, "unratified G2 preregistration cannot be frozen")
    if not ratified:
        results.check(status.get("status") == "G2_READY_FOR_HUMAN_RATIFICATION", "unratified G2 has invalid status")
        results.check(status.get("ratified_at") is None, "unratified G2 cannot have ratified_at")
    if not frozen:
        results.check(status.get("hash_path") is None, "unfrozen G2 cannot have hash_path")
        results.check(status.get("hash_value") is None, "unfrozen G2 cannot have hash_value")
        results.check(status.get("frozen_at") is None, "unfrozen G2 cannot have frozen_at")
        results.check(reserved_hash_rel not in tracked, "draft G2 cannot track a final hash manifest")
        results.check(not (ROOT / reserved_hash_rel).exists(), "draft G2 cannot contain a final hash manifest")
    results.check(status.get("g3_blocked") is (not (ratified and frozen)), "G3 block is inconsistent with G2 ratification/freeze")
    expected_next = "G3" if ratified and frozen else None
    results.check(status.get("next_allowed_gate") == expected_next, "next_allowed_gate is inconsistent")

    if frozen:
        hash_rel = status.get("hash_path")
        hash_value = status.get("hash_value")
        results.check(hash_rel == reserved_hash_rel, "frozen G2 must use the reserved manifest path")
        results.check(bool(re.fullmatch(r"[0-9a-f]{64}", str(hash_value))), "frozen G2 hash_value must be lowercase SHA-256")
        if hash_rel == reserved_hash_rel and (ROOT / hash_rel).is_file():
            manifest_lines = read_text(ROOT / hash_rel).splitlines()
            results.check(len(manifest_lines) == 1, "G2 hash manifest must contain exactly one line")
            expected_line = f"{hash_value}  {template_rel}"
            results.check(manifest_lines == [expected_line], "G2 hash manifest differs from status/template")
            results.check(digest(ROOT / template_rel).lower() == hash_value, "G2 template hash mismatch")
        else:
            results.failures.append("frozen G2 hash manifest is missing")

    if (ROOT / template_rel).is_file():
        template = read_text(ROOT / template_rel)
        results.check("PREREGISTRATION_STATE: DRAFT_UNRATIFIED" in template if not ratified else True, "draft template marker missing")
        results.check("RESULTS_PRESENT: false" in template, "template must explicitly state no results")
        results.check("G3_BLOCKED: true" in template if not (ratified and frozen) else True, "template must block G3 before freeze")
        results.check("NOT_AVAILABLE_NO_EXPERIMENT_RUN" in template, "template conclusion must remain unavailable")
        results.check("PENDING_HUMAN_RATIFICATION" in template if not ratified else True, "draft template lacks human placeholders")
        required_template_fields = (
            "**Gate:**", "**Fecha de ratificación:**", "**Autor de preparación:**",
            "**Regla de inclusión ex ante:**", "**Regla de exclusión ex ante:**",
            "**Tratamiento de listings:**", "**Tratamiento de delistings:**",
            "**Activos sin historia suficiente:**", "**Datos permitidos:**", "**Datos prohibidos:**",
            "**Timestamps y zona horaria:**", "**Regla de conocimiento point-in-time:**",
            "**Latencia de disponibilidad:**", "**Features permitidas:**",
            "**Transformaciones permitidas:**", "**Warm-up separado de evaluación:**",
            "**Reglas de entrada:**", "**Reglas de salida:**", "**Reglas de permanencia/holding:**",
            "**Función objetivo:**", "**Métricas primarias:**", "**Métricas secundarias:**",
            "**Validación temporal (sin random split):**", "**TrialRegistry y campos obligatorios:**",
            "**Impacto de mercado y umbral de materialidad:**",
            "**Redondeo de precio/cantidad/nocional:**", "**Control negativo y semillas:**",
            "**Protocolo de cambios materiales:**", "**SHA-256 final:**",
        )
        for field in required_template_fields:
            results.check(field in template, f"G2 template missing required field: {field}")
        forbidden_empirical = [
            r"RESULTS_PRESENT:\s*true", r"Sharpe\s+observado\s*[:=]\s*[-+0-9]",
            r"P&L\s+observado\s*[:=]\s*[-+0-9]", r"alpha\s+(confirmad[oa]|demostrad[oa])",
        ]
        for pattern in forbidden_empirical:
            results.check(not re.search(pattern, template, flags=re.IGNORECASE), f"template contains premature empirical result: {pattern}")

    if (ROOT / packet_rel).is_file():
        packet = read_text(ROOT / packet_rel)
        for decision in G2_UNRESOLVED:
            results.check(f"## {decision} —" in packet, f"decision packet missing section {decision}")
            match = re.search(rf"(?ms)^## {decision} —.*?(?=^## |\Z)", packet)
            if match:
                for label in (
                    "**Pregunta:**", "**Alternativas:**", "**Evidencia disponible:**",
                    "**Ventajas:**", "**Riesgos:**", "**Limitaciones:**",
                    "**Recomendación técnica:**", "**Opción que selecciona el usuario:**",
                    "**Consecuencias para módulos/pruebas:**", "**Estado:**",
                ):
                    results.check(label in match.group(0), f"{decision} decision packet missing {label}")
        results.check(packet.count("PENDING_HUMAN_RATIFICATION") >= len(G2_UNRESOLVED), "decision packet may imply premature resolution")

    if (ROOT / evidence_rel).is_file():
        evidence = read_text(ROOT / evidence_rel)
        for marker in ("USER_ATTESTED", "AUTHENTICATED_UI_OBSERVATION", "SCREENSHOTS_REVIEWED_OUTSIDE_REPOSITORY"):
            results.check(marker in evidence, f"Binance evidence missing class: {marker}")
        for marker in ("[HECHO", "[DECISIÓN]", "[INFERENCIA]", "[LIMITACIÓN]", "[PROHIBICIÓN]"):
            results.check(marker in evidence, f"Binance evidence missing epistemic label: {marker}")
        amount_pattern = re.compile(r"(?i)(?:\b(?:USDT|MXN|USD)\s*[-+]?\d|\b[-+]?\d[\d.,]*\s*(?:USDT|MXN|USD)\b)")
        results.check(not amount_pattern.search(evidence), "Binance evidence contains a private monetary amount")
        results.check("20x" in evidence and "no son parámetros del proyecto" in evidence, "UI leverage value must be explicitly non-normative")


def check_security_and_tracked_files(results: Results, tracked: set[str]) -> None:
    private = sorted(
        rel for rel in tracked
        if Path(rel).suffix.lower() in PRIVATE_BINARY_SUFFIXES and rel not in ALLOWED_TRACKED_BINARIES
    )
    results.check(not private, f"tracked private binary files: {private}")
    for allowed in ALLOWED_TRACKED_BINARIES:
        results.check(allowed in tracked, f"allowed historical PDF is unexpectedly untracked/missing: {allowed}")

    python_files = {rel for rel in tracked if Path(rel).suffix.lower() == ".py"}
    results.check(python_files == EXPECTED_PYTHON_FILES, f"unexpected Python files (trading code prohibited): {sorted(python_files)}")

    secret_patterns = [
        re.compile(r"(?i)api[_-]?key\s*[:=]\s*[\"']?[A-Za-z0-9/+_\-]{16,}"),
        re.compile(r"(?i)(secret|token)\s*[:=]\s*[\"']?[A-Za-z0-9._/+\-]{16,}"),
        re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----"),
        re.compile(r"AKIA[0-9A-Z]{16}"),
        re.compile(r"(?i)(mnemonic|seed phrase)\s*[:=]"),
    ]
    for path in tracked_paths(tracked, TEXT_SUFFIXES):
        text = path.read_text(encoding="utf-8", errors="ignore")
        for pattern in secret_patterns:
            if pattern.search(text):
                results.failures.append(f"possible secret pattern in {path.relative_to(ROOT)} (redacted)")
                break

    env_files = [rel for rel in tracked if Path(rel).name.startswith(".env") and Path(rel).name != ".env.example"]
    results.check(not env_files, f"tracked environment files: {env_files}")

    config_suffixes = {".py", ".json", ".yml", ".yaml", ".toml", ".ini", ".cfg"}
    live_endpoint_patterns = [
        re.compile(r"(?i)https?://(?:api|fapi|dapi|stream|fstream)\.binance\.com"),
        re.compile(r"(?i)https?://(?:www\.)?okx\.com/api"),
        re.compile(r"(?i)https?://api\.bybit\.com"),
        re.compile(r"(?i)wss://(?:stream|fstream)\.binance\.com"),
    ]
    for path in tracked_paths(tracked, config_suffixes):
        text = path.read_text(encoding="utf-8", errors="ignore")
        if any(pattern.search(text) for pattern in live_endpoint_patterns):
            results.failures.append(f"live endpoint configured in {path.relative_to(ROOT)}")


def verify_file_against_row(results: Results, path: Path, sha: str, size: str, label: str) -> None:
    results.check(path.is_file(), f"missing local file: {label}")
    if not path.is_file():
        return
    try:
        expected_size = int(size)
    except ValueError:
        results.failures.append(f"invalid expected size for {label}")
        return
    results.check(path.stat().st_size == expected_size, f"size mismatch: {label}")
    results.check(digest(path) == sha.upper(), f"hash mismatch: {label}")
    if path.suffix.lower() == ".pdf":
        with path.open("rb") as stream:
            results.check(stream.read(5) == b"%PDF-", f"bad PDF header: {label}")


def verify_pipe_manifest(results: Results, backup: Path, manifest_name: str) -> None:
    manifest = backup / manifest_name
    results.check(manifest.is_file(), f"missing backup manifest: {backup.name}/{manifest_name}")
    if not manifest.is_file():
        return
    for line_number, line in enumerate(read_text(manifest).splitlines(), start=1):
        if not line or line.startswith("#"):
            continue
        parts = line.split("|")
        results.check(len(parts) >= 4, f"malformed backup manifest line: {manifest}:{line_number}")
        if len(parts) < 4:
            continue
        sha, size, rel = parts[0], parts[1], parts[-1]
        results.check(bool(re.fullmatch(r"[A-Fa-f0-9]{64}", sha)), f"invalid backup hash: {manifest}:{line_number}")
        verify_file_against_row(results, backup / rel, sha, size, f"{backup.name}/{rel}")


def check_local_full(results: Results, downloads: list[dict[str, str]]) -> None:
    for row in downloads:
        rel = row["relative_path"]
        verify_file_against_row(
            results,
            ROOT / "bibliografia" / rel,
            row["sha256"],
            row["size_bytes"],
            f"bibliografia/{rel}",
        )

    manual_manifest_path = ROOT / "bibliografia" / "user_provided" / "manifests" / "manual_bibliography_manifest.csv"
    with manual_manifest_path.open(encoding="utf-8-sig", newline="") as stream:
        manual_rows = list(csv.DictReader(stream))
    results.check(bool(manual_rows), "manual bibliography manifest is empty")
    for row in manual_rows:
        rel = row.get("new_path", "")
        if not rel:
            results.failures.append("manual bibliography row without new_path")
            continue
        verify_file_against_row(results, ROOT / rel, row.get("sha256", ""), row.get("size_bytes", ""), rel)
        provenance = " ".join((row.get("recommended_action", ""), row.get("notes", ""))).lower()
        if "procedencia" in provenance and "confirm" in provenance:
            results.warn(False, f"local provenance confirmation pending: {rel}")

    backup_specs = [
        ("_pre_claude_review_*", "PRE_REVIEW_MANIFEST.txt"),
        ("_pre_v12_cleanup_*", "PRE_V12_MANIFEST.txt"),
        ("_pre_expert_consolidation_*", "PRE_CONSOLIDATION_MANIFEST.txt"),
    ]
    for pattern, manifest_name in backup_specs:
        backups = sorted(path for path in ROOT.glob(pattern) if path.is_dir())
        results.check(bool(backups), f"missing local backup: {pattern}")
        for backup in backups:
            verify_pipe_manifest(results, backup, manifest_name)

    archives = sorted(path for path in ROOT.glob("_archive_deprecated_*") if path.is_dir())
    results.check(bool(archives), "missing deprecated archive backup")
    for archive in archives:
        manifest = archive / "ARCHIVE_MANIFEST.md"
        results.check(manifest.is_file(), f"archive without manifest: {archive.name}")
        if not manifest.is_file():
            continue
        for line in read_text(manifest).splitlines():
            if not line.startswith("|") or "SHA-256" in line or re.match(r"^\|\s*[-:]+", line):
                continue
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if len(cells) < 3 or not re.fullmatch(r"[A-Fa-f0-9]{64}", cells[2]):
                continue
            target = archive / cells[0]
            results.check(target.is_file(), f"archived file missing: {archive.name}/{cells[0]}")
            if target.is_file():
                results.check(digest(target) == cells[2].upper(), f"archive hash mismatch: {archive.name}/{cells[0]}")

    baseline_dirs = sorted(path for path in ROOT.glob("_baseline_original_*") if path.is_dir())
    results.check(bool(baseline_dirs), "missing original baseline backup")
    original_pdfs = ["Marco de investigación a fondo.pdf", "MVP Trading Cuantitativo en Python.pdf"]
    for baseline in baseline_dirs:
        for name in ["01_EXECUTIVE_SUMMARY.md", "02_DECISIONS.md", "03_BIBLIOGRAPHY.md", "references.bib", *original_pdfs]:
            results.check((baseline / name).is_file(), f"missing baseline file: {baseline.name}/{name}")
        for name in original_pdfs:
            baseline_pdf = baseline / name
            active_pdf = ROOT / "docs" / "source_material" / name
            if baseline_pdf.is_file() and active_pdf.is_file():
                results.check(digest(active_pdf) == digest(baseline_pdf), f"historical source PDF changed: {name}")

    # Preserve the original validator's local safety sweep without making repo mode
    # depend on ignored files. Backups and editor-local state remain excluded.
    local_python = [
        path.relative_to(ROOT).as_posix()
        for path in ROOT.rglob("*.py")
        if path.is_file() and is_active_local(path)
    ]
    results.check(set(local_python) == EXPECTED_PYTHON_FILES, f"unexpected local Python files: {local_python}")

    secret_patterns = [
        re.compile(r"(?i)api[_-]?key\s*[:=]\s*[\"']?[A-Za-z0-9/+_\-]{16,}"),
        re.compile(r"(?i)(secret|token)\s*[:=]\s*[\"']?[A-Za-z0-9._/+\-]{16,}"),
        re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----"),
        re.compile(r"AKIA[0-9A-Z]{16}"),
        re.compile(r"(?i)(mnemonic|seed phrase)\s*[:=]"),
    ]
    live_endpoint_patterns = [
        re.compile(r"(?i)https?://(?:api|fapi|dapi|stream|fstream)\.binance\.com"),
        re.compile(r"(?i)https?://(?:www\.)?okx\.com/api"),
        re.compile(r"(?i)https?://api\.bybit\.com"),
        re.compile(r"(?i)wss://(?:stream|fstream)\.binance\.com"),
    ]
    config_suffixes = {".py", ".json", ".yml", ".yaml", ".toml", ".ini", ".cfg"}
    for path in ROOT.rglob("*"):
        if not path.is_file() or not is_active_local(path):
            continue
        if path.suffix.lower() in TEXT_SUFFIXES:
            text = path.read_text(encoding="utf-8", errors="ignore")
            if any(pattern.search(text) for pattern in secret_patterns):
                results.failures.append(f"possible secret pattern in local file {path.relative_to(ROOT)} (redacted)")
            if path.suffix.lower() in config_suffixes and any(pattern.search(text) for pattern in live_endpoint_patterns):
                results.failures.append(f"live endpoint configured in local file {path.relative_to(ROOT)}")
        if path.name.startswith(".env") and path.name != ".env.example":
            results.failures.append(f"local environment file present: {path.relative_to(ROOT)}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("repo", "local-full"), default="repo")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    results = Results()
    tracked = git_tracked(results)

    entry_count, cited_count = check_bibtex_and_citations(results, tracked)
    downloads = load_download_manifest(results)
    adr_count, decision_rows, resolved = check_structure_and_decisions(results, tracked)
    p0_count, manual_count = check_notes_and_ledger(results, tracked)
    check_markdown_links(results, tracked)
    check_post_g1_language(results, tracked)
    check_preregistration(results, tracked)
    check_security_and_tracked_files(results, tracked)
    if args.mode == "local-full":
        check_local_full(results, downloads)
    else:
        results.info.append("repo mode: ignored/local-only files and backups intentionally not inspected")

    if results.failures:
        status = "FAIL"
    elif results.warnings:
        status = "PASS WITH WARNINGS"
    else:
        status = "PASS"

    print(
        f"{status} [{args.mode}]: {entry_count} BibTeX entries; {cited_count} cited keys; "
        f"{len(downloads)} manifest downloads; {adr_count} ADR; {p0_count} P0 notes; "
        f"{manual_count} manual notes; {decision_rows} decision rows ({resolved} resolved)"
    )
    for message in results.failures:
        print(f"- {message}")
    for message in results.warnings:
        print(f"~ {message}")
    for message in results.info:
        print(f"i {message}")
    return 1 if results.failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
