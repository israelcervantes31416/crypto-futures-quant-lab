"""Máquina de estados G6: cadena única hash-encadenada con evidencia SHA-256."""
from __future__ import annotations

import re
from dataclasses import dataclass

from g5eval.errors import ProtocolViolation
from g5eval.v2_1.canonical import logical_hash

from . import protocol

REQUIRED_EVIDENCE = {
    "G6_DRAFT": ("candidate_config_sha256",),
    "G6_HUMAN_RATIFIED": ("ratification_sha256",),
    "G6_FROZEN": ("frozen_sha256", "final_config_sha256"),
    "G6_INDEPENDENT_AUDIT_PASSED": ("independent_audit_sha256",),
    "G6_EVALUABILITY_DIAGNOSED": ("evaluability_report_sha256",),
    "G6_VALIDATION_AUTHORIZED": ("validation_authorization_sha256",),
    "G6_VALIDATION_EXECUTED": ("validation_result_manifest_sha256",),
    "G6_RESULTS_AUDITED": ("post_result_audit_sha256",),
    "G6_TEST_OPEN_AUTHORIZED": ("test_opening_attestation_sha256",),
    "G6_TEST_EXECUTED": ("test_result_manifest_sha256",),
    "G6_TEST_AUDITED": ("test_post_result_audit_sha256",),
    "G6_CLOSED": ("closure_sha256", "classification"),
}

# La rama de test es OPCIONAL: tras G6_RESULTS_AUDITED puede cerrarse
# directamente (FAIL/INCONCLUSIVE/NON_EVALUABLE) o continuar a test solo con
# attestation completa. Toda otra transición es única.
ALLOWED_EDGES: dict[str | None, tuple[str, ...]] = {None: ("G6_DRAFT",)}
for _i, _state in enumerate(protocol.STATES[:-1]):
    ALLOWED_EDGES[_state] = (protocol.STATES[_i + 1],)
ALLOWED_EDGES["G6_RESULTS_AUDITED"] = ("G6_TEST_OPEN_AUTHORIZED", "G6_CLOSED")
ALLOWED_EDGES["G6_EVALUABILITY_DIAGNOSED"] = ("G6_VALIDATION_AUTHORIZED",
                                              "G6_CLOSED")
ALLOWED_EDGES["G6_CLOSED"] = ()


@dataclass(frozen=True)
class TransitionRecord:
    sequence: int
    from_state: str | None
    to_state: str
    evidence: dict[str, str]
    previous_hash: str | None
    record_hash: str


def _body(record: TransitionRecord) -> dict:
    return {"sequence": record.sequence, "from_state": record.from_state,
            "to_state": record.to_state, "evidence": record.evidence,
            "previous_hash": record.previous_hash}


def verify_records(items: list[dict]) -> tuple[TransitionRecord, ...]:
    records: list[TransitionRecord] = []
    previous_hash: str | None = None
    previous_state: str | None = None
    for sequence, item in enumerate(items):
        record = TransitionRecord(**item)
        if record.sequence != sequence or record.previous_hash != previous_hash:
            raise ProtocolViolation("G6 state chain/order mismatch")
        if record.from_state != previous_state:
            raise ProtocolViolation("G6 state compare-and-set mismatch")
        if record.to_state not in ALLOWED_EDGES.get(previous_state, ()):
            raise ProtocolViolation("G6 state jump or injected state")
        missing = [key for key in REQUIRED_EVIDENCE[record.to_state]
                   if not record.evidence.get(key)]
        if missing:
            raise ProtocolViolation(f"G6 state evidence missing: {missing}")
        for key, value in record.evidence.items():
            if key == "classification":
                if value not in protocol.CLASSIFICATIONS:
                    raise ProtocolViolation("G6 closure classification invalid")
            elif re.fullmatch(r"[0-9a-f]{64}", value) is None:
                raise ProtocolViolation(f"G6 evidence is not SHA-256: {key}")
        if (record.to_state == "G6_CLOSED" and
                previous_state == "G6_EVALUABILITY_DIAGNOSED" and
                record.evidence.get("classification") != "NON_EVALUABLE"):
            raise ProtocolViolation(
                "closing from evaluability requires NON_EVALUABLE")
        if logical_hash(_body(record)) != record.record_hash:
            raise ProtocolViolation("G6 state record hash mismatch")
        records.append(record)
        previous_hash = record.record_hash
        previous_state = record.to_state
    return tuple(records)


def append(items: list[dict], expected_state: str | None, to_state: str,
           evidence: dict[str, str]) -> TransitionRecord:
    records = verify_records(items)
    current = records[-1].to_state if records else None
    if current != expected_state:
        raise ProtocolViolation("G6 state compare-and-set failed")
    if to_state not in ALLOWED_EDGES.get(current, ()):
        raise ProtocolViolation("G6 transition is not an allowed edge")
    body = {"sequence": len(records), "from_state": current,
            "to_state": to_state, "evidence": dict(evidence),
            "previous_hash": records[-1].record_hash if records else None}
    record = TransitionRecord(**body, record_hash=logical_hash(body))
    # Transaccional: se valida sobre una copia; un rechazo no muta la cadena.
    verify_records(items + [record.__dict__])
    items.append(record.__dict__)
    return record
