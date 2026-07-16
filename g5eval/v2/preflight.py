"""Read-only preflight for the v2 candidate; verdict can only be BLOCKED."""
from __future__ import annotations

from pathlib import Path

from .guards import V2CandidateGuard
from .ratification import validate_candidate_bundle


def run_candidate_preflight(root: Path) -> dict:
    bundle = validate_candidate_bundle(root)
    guard = V2CandidateGuard(root).verify_all_blocked()
    return {
        "schema_version": "g5.v2_candidate_preflight.v1",
        "verdict": "BLOCKED_PENDING_HUMAN_RATIFICATION_FREEZE_AND_AUDIT",
        "candidate": bundle,
        "guard": guard,
        "trial_reserved": False,
        "trial_executed": False,
        "trial_budget_remaining": 1,
        "validation_open": False,
        "test_final_locked": True,
        "g6_authorized": False,
    }
