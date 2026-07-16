"""Hard guard for every prohibited transition while v2 is a candidate."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from g5eval.errors import GateBlockedG5, ProtocolViolation

from . import protocol
from .ratification import validate_candidate_bundle

PROTECTED_ACTIONS = frozenset({
    "freeze-pretrial",
    "reserve-selection-trial",
    "execute-selection-trial",
    "open-validation",
    "open-test",
    "run-g6",
    "connect-testnet",
    "live",
})


@dataclass(frozen=True)
class RatificationReadiness:
    human_ratification_present: bool = False
    frozen_hash_present: bool = False
    independent_audit_passed: bool = False
    final_config_sha256: str | None = None
    tests_and_validators_green: bool = False


class V2CandidateGuard:
    def __init__(self, root: Path = protocol.ROOT) -> None:
        self.root = root

    def missing_requirements(self, readiness: RatificationReadiness | None = None) -> tuple[str, ...]:
        state = readiness or RatificationReadiness()
        config = protocol.load_candidate_config(self.root)
        validate_candidate_bundle(self.root)
        missing = []
        if not state.human_ratification_present:
            missing.append("human_ratification")
        if not state.frozen_hash_present:
            missing.append("frozen_v2_hash")
        if not state.independent_audit_passed:
            missing.append("independent_audit")
        if state.final_config_sha256 != protocol.candidate_config_sha256(self.root):
            missing.append("final_config_match")
        if not state.tests_and_validators_green:
            missing.append("tests_and_validators")
        if config.get("candidate") is not True or config.get("human_ratified") is not False:
            raise ProtocolViolation("unexpected candidate state")
        # Even synthetic all-true readiness cannot convert this draft into a
        # final config; a future versioned state transition is required.
        if config.get("frozen") is not True:
            missing.append("final_frozen_config")
        return tuple(missing)

    def assert_action_allowed(self, action: str,
                              readiness: RatificationReadiness | None = None) -> None:
        if action not in PROTECTED_ACTIONS:
            raise ProtocolViolation(f"unknown guarded action: {action}")
        missing = self.missing_requirements(readiness)
        if missing:
            raise GateBlockedG5(
                f"v2 candidate blocks {action}: missing {', '.join(missing)}; "
                "no freeze/reservation/execution/gate transition is available")

    def verify_all_blocked(self) -> dict:
        blocked = []
        for action in sorted(PROTECTED_ACTIONS):
            try:
                self.assert_action_allowed(action)
            except GateBlockedG5:
                blocked.append(action)
        return {"blocked_actions": blocked,
                "all_blocked": set(blocked) == set(PROTECTED_ACTIONS),
                "missing_requirements": list(self.missing_requirements())}
