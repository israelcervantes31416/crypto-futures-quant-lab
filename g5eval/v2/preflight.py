"""Read-only preflight for frozen v2; verdict can only be BLOCKED."""
from __future__ import annotations

from pathlib import Path

from .guards import V2CandidateGuard
from .ratification import validate_final_bundle


def run_candidate_preflight(root: Path) -> dict:
    bundle = validate_final_bundle(root)
    guard = V2CandidateGuard(root).verify_all_blocked()
    verdict = ("BLOCKED_INDEPENDENT_AUDIT_FAILED_N1_INTACT"
               if bundle["verdict"] == "VALID_FROZEN_INDEPENDENT_AUDIT_FAILED_N1_INTACT"
               else "BLOCKED_PENDING_INDEPENDENT_AUDIT_AND_SEPARATE_TRIAL_AUTHORIZATION")
    return {
        "schema_version": "g5.v2_frozen_preflight.v1",
        "verdict": verdict,
        "frozen_protocol": bundle,
        "guard": guard,
        "trial_reserved": False,
        "trial_executed": False,
        "trial_budget_remaining": 1,
        "validation_open": False,
        "test_final_locked": True,
        "g6_authorized": False,
    }
