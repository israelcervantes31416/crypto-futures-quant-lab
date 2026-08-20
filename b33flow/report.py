"""Assemble the terminal B33 evidence from the artefacts that actually exist.

Nothing here computes an economic claim.  It reads the reproducible artefacts,
hashes them, and refuses to emit a terminal state that the artefacts do not
support.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .contracts import (
    canonical_json_bytes,
    contract_hash,
    load_contract,
    mission_hash,
    sha256_file,
    source_hash,
)
from .paths import data_root, research_root

REPO_ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_DIR = REPO_ROOT / "docs/evidence"

TERMINAL_CONFIRMED_SHADOW = "B33_CONFIRMED_AND_SHADOW_RUNNING"
TERMINAL_CONFIRMED_BLOCKED = "B33_CONFIRMED_SHADOW_BLOCKED"
TERMINAL_DEMO_ELIGIBLE = "B33_DEMO_ELIGIBLE_AWAITING_AUTHORIZATION"
TERMINAL_NO_PASS = "B33_ECONOMIC_NO_PASS_AFTER_NEW_INFORMATION_SEARCH"
TERMINAL_BLOCKED = "B33_BLOCKED_BY_REQUIRED_EVENT_DATA_OR_COMPUTE"


def _read(path: Path) -> dict | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _artifact(path: Path, role: str) -> dict:
    """Record an artifact relative to whichever root contains it.

    External research artifacts are relative to the B33 data root and in-repo
    ones to the repository, so the manifest stays readable and portable while
    still binding every file by hash.
    """
    root = data_root()
    try:
        relative = path.relative_to(root)
        base = "data_root"
    except ValueError:
        try:
            relative = path.relative_to(REPO_ROOT)
            base = "repo_root"
        except ValueError:
            relative = path
            base = "absolute"
    return {
        "path": str(relative).replace("\\", "/"),
        "base": base,
        "role": role,
        "exists": path.exists(),
        "bytes": path.stat().st_size if path.exists() else 0,
        "sha256": sha256_file(path) if path.exists() else None,
    }


def build_result(*, shadow_started: bool = False) -> dict:
    contract = load_contract()
    root = research_root()
    gate = _read(data_root() / "data_gate.json")
    panel = _read(data_root() / "panel" / "panel_report.json")
    mechanism = _read(root / "mechanism_study.json")
    development = _read(root / "development_result.json")
    registry = _read(root / "trial_registry.json")
    selection = _read(root / "selection_result.json")
    confirmation = _read(root / "confirmation_result.json")
    leverage = _read(root / "leverage_profiles.json")

    if gate is None or gate.get("status") != "PASS":
        state = TERMINAL_BLOCKED
        reason = (
            "the verifiable data gate did not pass"
            if gate
            else "the verifiable data gate was never produced"
        )
    elif development is None or selection is None:
        state = TERMINAL_BLOCKED
        reason = "DEVELOPMENT or SELECTION artefacts are missing"
    elif selection.get("eligible_count", 0) == 0:
        state = TERMINAL_NO_PASS
        reason = "no candidate cleared the immutable selection floor in full"
    elif confirmation is None:
        state = TERMINAL_NO_PASS
        reason = "CONFIRMATION was never opened"
    elif not confirmation.get("passed"):
        state = TERMINAL_NO_PASS
        reason = "CONFIRMATION did not hold the confirmed floor"
    elif shadow_started:
        state = TERMINAL_CONFIRMED_SHADOW
        reason = "confirmed and shadow running with orders blocked"
    else:
        state = TERMINAL_CONFIRMED_BLOCKED
        reason = "confirmed but shadow not started"

    if state not in contract["terminal_states"]:
        raise RuntimeError(f"{state} is not an authorised terminal state")

    failure_cause = None
    if state == TERMINAL_NO_PASS and selection is not None:
        failure_cause = _classify_failure(selection, mechanism)

    payload = {
        "schema": "b33-final-result-v1",
        "mission": "B33",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "final_status": state,
        "reason": reason,
        "profitable_strategy_demonstrated": state.startswith("B33_CONFIRMED")
        or state == TERMINAL_DEMO_ELIGIBLE,
        "mission_sha256": mission_hash(),
        "contract_sha256": contract_hash(),
        "source_sha256": source_hash(),
        "data": {
            "market": contract["market"],
            "spot_used": False,
            "credentials_used": False,
            "orders_transmitted": False,
            "maker_modelled": False,
            "gate_status": gate.get("status") if gate else None,
            "gate_sha256": sha256_file(data_root() / "data_gate.json")
            if (data_root() / "data_gate.json").exists()
            else None,
            "availability_probe": gate.get("availability_probe") if gate else None,
            "window": contract["panel"],
            "splits": contract["splits"],
            "symbols": contract["universe"]["symbols"],
            "panel_bars": (
                next(iter(panel["symbols"].values()))["bars"] if panel else None
            ),
        },
        "development": {
            "trials": development.get("trials") if development else None,
            "survivors": development.get("survivors") if development else None,
            "survivors_by_family": development.get("survivors_by_family")
            if development
            else None,
            "exact_replay_candidates": development.get("exact_replay_candidates")
            if development
            else None,
            "finalists": len(development.get("finalists", [])) if development else 0,
            "failed_trials_preserved": True,
            # Many grid points collapse onto identical campaign sets, because an
            # exit that never binds makes its parameter inert.  The Deflated
            # Sharpe is deflated by the nominal count, which is the conservative
            # choice; the distinct count is recorded so the gap is visible.
            "distinct_realised_outcomes": _distinct_outcomes(registry),
        },
        "selection": {
            "eligible_count": selection.get("eligible_count") if selection else None,
            "confirmation_opened": bool(confirmation),
            "failed_criteria_histogram": _failure_histogram(selection)
            if selection
            else None,
        },
        "confirmation": {
            "opened": bool(confirmation),
            "passed": confirmation.get("passed") if confirmation else False,
            "champion": confirmation.get("champion_identity") if confirmation else None,
        },
        "leverage_profiles": leverage.get("profiles") if leverage else None,
        "failure_cause": failure_cause,
        "shadow_started": shadow_started,
        "demo": "BLOCKED — explicit human authorization required",
        "mainnet": "BLOCKED",
    }
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    (EVIDENCE_DIR / "B33_FINAL_RESULT.json").write_bytes(canonical_json_bytes(payload))
    return payload


def _distinct_outcomes(registry: dict | None) -> int | None:
    if not registry:
        return None
    seen = {
        (
            row["screen"].get("campaigns", 0),
            round(float(row["screen"].get("net_quote", 0.0)), 4),
        )
        for row in registry.get("trials", [])
    }
    return len(seen)


def _failure_histogram(selection: dict) -> dict[str, int]:
    out: dict[str, int] = {}
    for row in selection.get("finalists", []):
        for name in row.get("failed", []):
            out[name] = out.get(name, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


def _classify_failure(selection: dict, mechanism: dict | None) -> dict:
    """Record whether B33 died of missing data, no gross edge, cost, instability or risk."""
    histogram = _failure_histogram(selection)
    finalists = selection.get("finalists", [])
    if not finalists:
        return {
            "primary": "NO_SURVIVING_CANDIDATE",
            "detail": "DEVELOPMENT produced no candidate with positive exact-replay net PnL",
        }
    gross_positive = sum(
        1 for row in finalists if row.get("adverse", {}).get("gross_quote", 0.0) > 0
    )
    net_positive = sum(
        1 for row in finalists if row.get("adverse", {}).get("net_quote", 0.0) > 0
    )
    if gross_positive and not net_positive:
        primary = "COSTS"
    elif not gross_positive:
        primary = "NO_GROSS_EDGE"
    elif any(
        name in histogram
        for name in ("both_halves_positive", "positive_quarters", "symbol_dependence")
    ):
        primary = "INSTABILITY"
    elif any(
        name in histogram
        for name in ("max_drawdown", "expected_shortfall", "risk_of_ruin")
    ):
        primary = "RISK"
    else:
        primary = "MULTIPLE_TESTING_OR_INCREMENTAL_VALUE"
    return {
        "primary": primary,
        "finalists": len(finalists),
        "gross_positive_finalists": gross_positive,
        "net_positive_finalists": net_positive,
        "failed_criteria_histogram": histogram,
        "mechanism_rows": len(mechanism.get("rows", [])) if mechanism else 0,
    }


def build_manifest() -> dict:
    root = research_root()
    artifacts = [
        _artifact(data_root() / "data_gate.json", "verifiable data gate"),
        _artifact(data_root() / "panel" / "panel_report.json", "causal five-minute panel"),
        _artifact(data_root() / "raw" / "acquisition_journal.json", "checksum-verified acquisition"),
        _artifact(root / "mechanism_study.json", "mechanism studies before modelling"),
        _artifact(root / "trial_registry.json", "complete trial registry including failures"),
        _artifact(root / "development_result.json", "DEVELOPMENT screening and finalists"),
        _artifact(root / "development_exact_replay.json", "DEVELOPMENT exact replay"),
        _artifact(root / "selection_result.json", "SELECTION floor, nulls and ablations"),
        _artifact(root / "confirmation_result.json", "single-use CONFIRMATION"),
        _artifact(root / "leverage_profiles.json", "commercial leverage envelopes"),
        _artifact(EVIDENCE_DIR / "B33_FINAL_RESULT.json", "terminal result"),
    ]
    artifacts.extend(
        _artifact(path, "campaign ledger")
        for path in sorted((root / "ledgers").glob("*.csv"))
    )
    source_files = sorted((REPO_ROOT / "b33flow").glob("*.py"))
    payload = {
        "schema": "b33-artifact-manifest-v1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "mission_sha256": mission_hash(),
        "contract_sha256": contract_hash(),
        "source_sha256": source_hash(),
        "source_files": [
            {"path": f"b33flow/{path.name}", "sha256": sha256_file(path)}
            for path in source_files
        ],
        "tests": [
            {"path": f"tests/{name}", "sha256": sha256_file(REPO_ROOT / "tests" / name)}
            for name in (
                "test_b33_flow_positioning.py",
                "test_b33_leverage_and_health.py",
                "test_b33_shadow.py",
            )
            if (REPO_ROOT / "tests" / name).exists()
        ],
        "artifacts": artifacts,
    }
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    (EVIDENCE_DIR / "B33_ARTIFACT_MANIFEST.json").write_bytes(
        canonical_json_bytes(payload)
    )
    return payload
