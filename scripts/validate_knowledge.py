"""Read-only validator for the derived Markdown knowledge layer.

Structure is checked here, and so are two cross-authority assertions.  The
difference matters: the 2026-08-29 reconciliation passed every structural check
and still left four contradictions standing, because nothing ever compared what
a derived page *claims* against the canonical file its own ``sources:`` names.
``check_canonical_assertions`` closes that gap for the two claims that drifted
in practice -- the successor repository and the archive state label -- and reads
both expected values out of ``docs/CURRENT_STATE.md`` at run time, so correcting
the canon propagates instead of forking.
"""

from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import unquote


ROOT = Path(__file__).resolve().parents[1]
KNOWLEDGE = ROOT / "01_KNOWLEDGE"
PORTAL_PAGES = {
    ROOT / "00_HOME" / "START_HERE.md",
    ROOT / "00_HOME" / "WORKSPACE_MAP.md",
    ROOT / "00_HOME" / "CURRENT_STATE.md",
    ROOT / "00_HOME" / "OBSIDIAN_GUIDE.md",
    ROOT / "00_HOME" / "MIGRATION_REPORT.md",
}
REQUIRED_PAGES = {
    ROOT / relative
    for relative in (
        "00_HOME/START_HERE.md",
        "00_HOME/WORKSPACE_MAP.md",
        "00_HOME/CURRENT_STATE.md",
        "00_HOME/OBSIDIAN_GUIDE.md",
        "00_HOME/MIGRATION_REPORT.md",
        "01_KNOWLEDGE/INDEX.md",
        "01_KNOWLEDGE/MOC.md",
        "01_KNOWLEDGE/LOG.md",
        "01_KNOWLEDGE/00_inbox/README.md",
        "01_KNOWLEDGE/10_sources/README.md",
        "01_KNOWLEDGE/10_sources/SOURCE_REGISTRY.md",
        "01_KNOWLEDGE/10_sources/accepted/README.md",
        "01_KNOWLEDGE/10_sources/attachments/README.md",
        "01_KNOWLEDGE/20_wiki/authority/AUTHORITY_HIERARCHY.md",
        "01_KNOWLEDGE/20_wiki/authority/CURRENT_PROJECT_STATE.md",
        "01_KNOWLEDGE/20_wiki/campaigns/CAMPAIGN_INDEX.md",
        "01_KNOWLEDGE/20_wiki/campaigns/NO_PASS_REGISTRY.md",
        "01_KNOWLEDGE/20_wiki/RESEARCH_PIPELINE.md",
        "01_KNOWLEDGE/20_wiki/architecture/SYSTEM_MAP.md",
        "01_KNOWLEDGE/20_wiki/methods/RESEARCH_METHODS_INDEX.md",
        "01_KNOWLEDGE/20_wiki/backtesting/BACKTESTING_INDEX.md",
        "01_KNOWLEDGE/20_wiki/validation/STATISTICAL_VALIDATION_INDEX.md",
        "01_KNOWLEDGE/20_wiki/capabilities/PRESERVED_CAPABILITIES_INDEX.md",
        "01_KNOWLEDGE/20_wiki/strategies/STRATEGY_INDEX.md",
        "01_KNOWLEDGE/20_wiki/execution/EXECUTION_INDEX.md",
        "01_KNOWLEDGE/20_wiki/risk/RISK_INDEX.md",
        "01_KNOWLEDGE/20_wiki/accounting/ACCOUNTING_INDEX.md",
        "01_KNOWLEDGE/20_wiki/datasets/DATASET_INDEX.md",
        "01_KNOWLEDGE/20_wiki/failures/FAILURE_REGISTRY.md",
        "01_KNOWLEDGE/20_wiki/concepts/CONCEPT_INDEX.md",
        "01_KNOWLEDGE/30_decisions/DECISION_LOG.md",
        "01_KNOWLEDGE/30_decisions/CONFLICT_LOG.md",
        "01_KNOWLEDGE/40_research/RESEARCH_INDEX.md",
        "01_KNOWLEDGE/40_research/RESEARCH_JOURNEY.md",
        "01_KNOWLEDGE/50_templates/SOURCE.md",
        "01_KNOWLEDGE/50_templates/CAMPAIGN.md",
        "01_KNOWLEDGE/50_templates/DECISION.md",
        "01_KNOWLEDGE/50_templates/HYPOTHESIS.md",
        "01_KNOWLEDGE/50_templates/DATASET.md",
        "01_KNOWLEDGE/50_templates/INCIDENT.md",
        "01_KNOWLEDGE/50_templates/CONCEPT.md",
        "01_KNOWLEDGE/90_logs/README.md",
    )
}
REQUIRED_KEYS = {
    "id",
    "type",
    "status",
    "authority",
    "created",
    "updated",
    "sources",
    "related",
    "tags",
    "aliases",
}
ALLOWED_STATUSES = {
    "ACTIVE",
    "PASS",
    "NO_PASS",
    "INCONCLUSIVE",
    "SUPERSEDED",
    "PROPOSED",
    "DRAFT",
    "UNVERIFIED",
    "ARCHIVED",
}
ALLOWED_TYPES = {
    "authority",
    "campaign",
    "strategy",
    "component",
    "decision",
    "hypothesis",
    "dataset",
    "source",
    "incident",
    "failure",
    "concept",
    "research",
    "index",
    "log",
}
CANONICAL_STATE = ROOT / "docs" / "CURRENT_STATE.md"
CANONICAL_SUCCESSOR = re.compile(r"contin[uú]a en `([^`]+)`")
CANONICAL_STATE_LABEL = re.compile(r"^\*\*Estado:\*\*\s*(\S+)\s*$", re.MULTILINE)
SUCCESSOR_TOKEN = re.compile(r"`([A-Za-z0-9._-]*autonomous-alpha)`")
STATE_LABEL_TOKEN = re.compile(r"`(ARCHIVED_[A-Z0-9_]+)`")
# Append-only records deliberately quote superseded values: that is what makes
# them a history.  They are exempt from assertion checks, never from structure.
HISTORICAL_LOGS = {
    KNOWLEDGE / "LOG.md",
    KNOWLEDGE / "30_decisions" / "CONFLICT_LOG.md",
    KNOWLEDGE / "30_decisions" / "DECISION_LOG.md",
}
MARKDOWN_LINK = re.compile(r"(?<!!)\[[^\]]+\]\(([^)]+)\)")
WIKILINK = re.compile(r"\[\[([^\]]+)\]\]")
EXTERNAL_SCHEMES = ("http://", "https://", "mailto:", "obsidian:")


def git_ignored(paths: list[Path]) -> set[Path]:
    """Return the subset of paths Git ignores.

    The derived layer that this validator governs is the versioned one.  Local
    only material - for example notes about the successor project - is ignored on
    purpose and must not make the lint result depend on one machine's contents.
    Any Git failure yields an empty set so the validator still runs standalone.
    """
    if not paths:
        return set()
    try:
        completed = subprocess.run(
            ["git", "check-ignore", "--stdin", "-z"],
            cwd=ROOT,
            input="\0".join(str(path) for path in paths),
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return set()
    if completed.returncode not in {0, 1}:
        return set()
    ignored: set[Path] = set()
    for entry in completed.stdout.split("\0"):
        candidate = entry.strip()
        if candidate:
            ignored.add((ROOT / candidate).resolve())
    return ignored


def markdown_files() -> list[Path]:
    files: list[Path] = []
    if KNOWLEDGE.exists():
        for current, dirs, names in os.walk(KNOWLEDGE, followlinks=False):
            dirs[:] = [
                name
                for name in dirs
                if not (Path(current) / name).is_symlink()
            ]
            files.extend(
                Path(current) / name
                for name in names
                if name.lower().endswith(".md")
            )
    files.extend(path for path in PORTAL_PAGES if path.exists())
    unique = sorted(set(files))
    ignored = git_ignored(unique)
    return [path for path in unique if path.resolve() not in ignored]


def parse_scalar(value: str):
    value = value.strip()
    if value.startswith("[") and value.endswith("]"):
        try:
            parsed = ast.literal_eval(value)
        except (SyntaxError, ValueError):
            return None
        return parsed if isinstance(parsed, list) else None
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        return value[1:-1]
    return value


def parse_frontmatter(path: Path, text: str, errors: list[str]) -> dict:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        errors.append(f"{path.relative_to(ROOT)}: missing frontmatter")
        return {}
    try:
        end = next(
            index for index, line in enumerate(lines[1:], start=1)
            if line.strip() == "---"
        )
    except StopIteration:
        errors.append(f"{path.relative_to(ROOT)}: unterminated frontmatter")
        return {}

    data: dict[str, object] = {}
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if ":" not in line:
            errors.append(
                f"{path.relative_to(ROOT)}: invalid frontmatter line: {line}"
            )
            continue
        key, value = line.split(":", 1)
        data[key.strip()] = parse_scalar(value)
    return data


def local_target(source: Path, raw_target: str) -> Path | None:
    target = unquote(raw_target.strip().strip("<>"))
    if not target or target.startswith("#") or target.lower().startswith(
        EXTERNAL_SCHEMES
    ):
        return None
    target = target.split("#", 1)[0]
    if not target:
        return None
    candidate = Path(target)
    if candidate.is_absolute():
        return candidate
    return (source.parent / candidate).resolve()


def resolve_wikilink(
    source: Path,
    raw_target: str,
    by_stem: dict[str, list[Path]],
) -> tuple[Path | None, str | None]:
    target = raw_target.split("|", 1)[0].split("#", 1)[0].strip()
    if not target:
        return None, None
    direct = source.parent / target
    candidates = [direct, direct.with_suffix(".md")]
    for candidate in candidates:
        if candidate.exists():
            return candidate.resolve(), None
    root_candidate = KNOWLEDGE / target
    for candidate in (root_candidate, root_candidate.with_suffix(".md")):
        if candidate.exists():
            return candidate.resolve(), None
    matches = by_stem.get(Path(target).stem.casefold(), [])
    if len(matches) == 1:
        return matches[0].resolve(), None
    if len(matches) > 1:
        return None, f"ambiguous Wikilink [[{raw_target}]]"
    return None, f"unresolved Wikilink [[{raw_target}]]"


def check_canonical_assertions(texts: dict[Path, str]) -> list[str]:
    """Compare derived claims against the canon they restate.

    Both expected values come from ``docs/CURRENT_STATE.md``.  A page may omit
    either claim; it may not contradict one.
    """
    errors: list[str] = []
    try:
        canon = CANONICAL_STATE.read_text(encoding="utf-8-sig")
    except OSError:
        return [f"{CANONICAL_STATE.relative_to(ROOT)}: canonical state is unreadable"]

    successor_match = CANONICAL_SUCCESSOR.search(canon)
    label_match = CANONICAL_STATE_LABEL.search(canon)
    if successor_match is None:
        errors.append(
            f"{CANONICAL_STATE.relative_to(ROOT)}: no successor repository found"
        )
    if label_match is None:
        errors.append(
            f"{CANONICAL_STATE.relative_to(ROOT)}: no archive state label found"
        )
    if errors:
        return errors

    successor = successor_match.group(1)
    label = label_match.group(1)

    for path, text in sorted(texts.items()):
        if path in HISTORICAL_LOGS:
            continue
        relative = path.relative_to(ROOT)
        for found in sorted(set(SUCCESSOR_TOKEN.findall(text))):
            if found != successor:
                errors.append(
                    f"{relative}: names successor {found!r} but "
                    f"docs/CURRENT_STATE.md names {successor!r}"
                )
        for found in sorted(set(STATE_LABEL_TOKEN.findall(text))):
            if found != label:
                errors.append(
                    f"{relative}: quotes archive state {found!r} but "
                    f"docs/CURRENT_STATE.md carries {label!r}"
                )
    return errors


def validate() -> list[str]:
    errors: list[str] = []
    files = markdown_files()
    if not KNOWLEDGE.exists():
        return ["01_KNOWLEDGE: directory does not exist"]
    for required in sorted(REQUIRED_PAGES):
        if not required.is_file():
            errors.append(
                f"{required.relative_to(ROOT)}: required page is missing"
            )

    texts: dict[Path, str] = {}
    metadata: dict[Path, dict] = {}
    by_stem: dict[str, list[Path]] = defaultdict(list)
    ids: Counter[str] = Counter()

    for path in files:
        try:
            text = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError as exc:
            errors.append(f"{path.relative_to(ROOT)}: not UTF-8: {exc}")
            continue
        texts[path] = text
        by_stem[path.stem.casefold()].append(path)
        data = parse_frontmatter(path, text, errors)
        metadata[path] = data

        missing = REQUIRED_KEYS - data.keys()
        if missing:
            errors.append(
                f"{path.relative_to(ROOT)}: missing keys {sorted(missing)}"
            )
            continue
        page_id = str(data["id"]).strip()
        if not page_id:
            errors.append(f"{path.relative_to(ROOT)}: empty id")
        else:
            ids[page_id] += 1
        if data["status"] not in ALLOWED_STATUSES:
            errors.append(
                f"{path.relative_to(ROOT)}: invalid status {data['status']!r}"
            )
        if data["type"] not in ALLOWED_TYPES:
            errors.append(
                f"{path.relative_to(ROOT)}: invalid type {data['type']!r}"
            )
        if data["authority"] != "derived":
            errors.append(
                f"{path.relative_to(ROOT)}: authority must be derived"
            )
        for key in ("sources", "related", "tags", "aliases"):
            if not isinstance(data[key], list):
                errors.append(
                    f"{path.relative_to(ROOT)}: {key} must be an inline list"
                )
        if isinstance(data.get("sources"), list):
            for raw_source in data["sources"]:
                source_value = str(raw_source)
                if source_value.lower().startswith(EXTERNAL_SCHEMES):
                    continue
                candidate = (ROOT / source_value).resolve()
                try:
                    candidate.relative_to(ROOT)
                except ValueError:
                    errors.append(
                        f"{path.relative_to(ROOT)}: source escapes repository: "
                        f"{source_value}"
                    )
                    continue
                if not candidate.exists():
                    errors.append(
                        f"{path.relative_to(ROOT)}: missing source {source_value}"
                    )

    for page_id, count in sorted(ids.items()):
        if count > 1:
            errors.append(f"duplicate id {page_id!r}: {count} pages")

    inbound: Counter[Path] = Counter()
    for path, text in texts.items():
        for raw_target in MARKDOWN_LINK.findall(text):
            target = local_target(path, raw_target)
            if target is None:
                continue
            try:
                target.relative_to(ROOT)
            except ValueError:
                errors.append(
                    f"{path.relative_to(ROOT)}: link escapes repository: "
                    f"{raw_target}"
                )
                continue
            if not target.exists():
                errors.append(
                    f"{path.relative_to(ROOT)}: broken link {raw_target}"
                )
            else:
                inbound[target.resolve()] += 1

        for raw_target in WIKILINK.findall(text):
            target, issue = resolve_wikilink(path, raw_target, by_stem)
            if issue:
                errors.append(f"{path.relative_to(ROOT)}: {issue}")
            elif target is not None:
                inbound[target] += 1

    wiki = KNOWLEDGE / "20_wiki"
    for path in files:
        try:
            path.relative_to(wiki)
        except ValueError:
            continue
        if path.name in {"INDEX.md", "README.md", "LOG.md"}:
            continue
        tags = metadata.get(path, {}).get("tags", [])
        if isinstance(tags, list) and "entrypoint" in tags:
            continue
        if inbound[path.resolve()] == 0:
            errors.append(f"{path.relative_to(ROOT)}: orphan wiki page")

    errors.extend(check_canonical_assertions(texts))

    return sorted(set(errors))


def main() -> int:
    errors = validate()
    if errors:
        print(f"Knowledge validation failed with {len(errors)} finding(s):")
        for error in errors:
            print(f"- {error}")
        return 1
    print("Knowledge validation passed.")
    print(f"Validated {len(markdown_files())} derived Markdown pages.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
