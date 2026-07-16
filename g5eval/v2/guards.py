"""Hard guard while frozen v2 awaits independent audit and trial authority."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from g5eval.errors import GateBlockedG5, ProtocolViolation

from . import protocol
from .ratification import validate_final_bundle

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
        validate_final_bundle(self.root)
        status = protocol.load_frozen_status(self.root)
        state = readiness or RatificationReadiness(
            human_ratification_present=status.get("human_ratified") is True,
            frozen_hash_present=status.get("frozen") is True,
            independent_audit_passed=status.get("independent_audit_passed") is True,
            final_config_sha256=status.get("final_config_sha256"),
            tests_and_validators_green=status.get("tests_and_validators_green") is True,
        )
        config = protocol.load_final_config(self.root)
        missing = []
        if not state.human_ratification_present:
            missing.append("human_ratification")
        if not state.frozen_hash_present:
            missing.append("frozen_v2_hash")
        if status.get("independent_audit_completed") is True \
                and status.get("independent_audit_verdict") == "FAIL":
            missing.extend(("independent_audit_failed", "new_protocol_version"))
        elif not state.independent_audit_passed:
            missing.append("independent_audit")
        if state.final_config_sha256 != protocol.final_config_sha256(self.root):
            missing.append("final_config_match")
        if not state.tests_and_validators_green:
            missing.append("tests_and_validators")
        if config.get("candidate") is not False or config.get("human_ratified") is not True:
            raise ProtocolViolation("unexpected frozen protocol state")
        if config.get("frozen") is not True:
            missing.append("final_frozen_config")
        if config.get("v2_trial_authorized") is not True:
            missing.append("separate_trial_authorization")
        return tuple(missing)

    def assert_action_allowed(self, action: str,
                              readiness: RatificationReadiness | None = None) -> None:
        if action not in PROTECTED_ACTIONS:
            raise ProtocolViolation(f"unknown guarded action: {action}")
        missing = self.missing_requirements(readiness)
        if missing:
            raise GateBlockedG5(
                f"frozen v2 blocks {action}: missing {', '.join(missing)}; "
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
