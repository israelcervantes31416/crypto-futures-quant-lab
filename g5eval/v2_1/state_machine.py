"""Reachable, exact-once v2.1 protocol and gate state machine."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from g5eval.errors import ProtocolViolation

from .canonical import atomic_write, canonical_bytes, logical_hash
from .registry import FileLock

STATES = (
    "V2_1_DRAFT",
    "V2_1_HUMAN_RATIFIED",
    "V2_1_FROZEN",
    "V2_1_INDEPENDENT_AUDIT_PASSED",
    "V2_1_PRETRIAL_FROZEN",
    "V2_1_TRIAL_AUTHORIZED",
    "V2_1_N1_RESERVED",
    "V2_1_TRIAL_EXECUTED",
    "V2_1_RESULTS_AUDITED",
    "G5_CLOSED",
)

REQUIRED_EVIDENCE = {
    "V2_1_DRAFT": ("candidate_config_sha256",),
    "V2_1_HUMAN_RATIFIED": ("ratification_sha256",),
    "V2_1_FROZEN": ("frozen_sha256", "final_config_sha256"),
    "V2_1_INDEPENDENT_AUDIT_PASSED": ("independent_audit_sha256",),
    "V2_1_PRETRIAL_FROZEN": ("pretrial_freeze_sha256",),
    "V2_1_TRIAL_AUTHORIZED": ("trial_authorization_sha256",),
    "V2_1_N1_RESERVED": ("trial_registry_sha256",),
    "V2_1_TRIAL_EXECUTED": ("result_manifest_sha256",),
    "V2_1_RESULTS_AUDITED": ("post_result_audit_sha256",),
    "G5_CLOSED": ("closure_sha256", "classification"),
}


@dataclass(frozen=True)
class TransitionRecord:
    sequence: int
    from_state: str | None
    to_state: str
    evidence: dict[str, str]
    previous_hash: str | None
    record_hash: str


def _body(record: TransitionRecord) -> dict:
    return {
        "sequence": record.sequence,
        "from_state": record.from_state,
        "to_state": record.to_state,
        "evidence": record.evidence,
        "previous_hash": record.previous_hash,
    }


class V21StateMachine:
    def __init__(self, path: Path) -> None:
        self.path = path

    def verify(self) -> tuple[TransitionRecord, ...]:
        if not self.path.exists():
            return ()
        records: list[TransitionRecord] = []
        previous_hash: str | None = None
        previous_state: str | None = None
        for sequence, line in enumerate(self.path.read_text("ascii").splitlines()):
            item = json.loads(line)
            record = TransitionRecord(**item)
            if record.sequence != sequence or record.previous_hash != previous_hash:
                raise ProtocolViolation("state transition chain/order mismatch")
            if record.from_state != previous_state:
                raise ProtocolViolation("state transition compare-and-set mismatch")
            expected_index = sequence
            if expected_index >= len(STATES) or record.to_state != STATES[expected_index]:
                raise ProtocolViolation("state jump or injected state")
            missing = [key for key in REQUIRED_EVIDENCE[record.to_state]
                       if not record.evidence.get(key)]
            if missing:
                raise ProtocolViolation(f"state evidence missing: {missing}")
            if logical_hash(_body(record)) != record.record_hash:
                raise ProtocolViolation("state transition hash mismatch")
            records.append(record)
            previous_hash = record.record_hash
            previous_state = record.to_state
        return tuple(records)

    @property
    def state(self) -> str | None:
        records = self.verify()
        return records[-1].to_state if records else None

    def transition(self, expected_state: str | None, to_state: str,
                   evidence: dict[str, str]) -> TransitionRecord:
        with FileLock(self.path.with_suffix(".lock")):
            records = self.verify()
            current = records[-1].to_state if records else None
            if current != expected_state:
                raise ProtocolViolation("state compare-and-set failed")
            next_index = 0 if current is None else STATES.index(current) + 1
            if next_index >= len(STATES) or STATES[next_index] != to_state:
                raise ProtocolViolation("state transition is not the unique next edge")
            missing = [key for key in REQUIRED_EVIDENCE[to_state]
                       if not evidence.get(key)]
            if missing:
                raise ProtocolViolation(f"state evidence missing: {missing}")
            body = {
                "sequence": len(records), "from_state": current,
                "to_state": to_state, "evidence": dict(evidence),
                "previous_hash": records[-1].record_hash if records else None,
            }
            record = TransitionRecord(**body, record_hash=logical_hash(body))
            data = b"".join(canonical_bytes(item.__dict__) for item in (*records, record))
            atomic_write(self.path, data)
            return record
