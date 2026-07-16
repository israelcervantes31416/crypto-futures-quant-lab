"""Unique v2.1 protocol chain embedded in the atomic runtime control file."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from g5eval.errors import ProtocolViolation

from .canonical import atomic_write, canonical_bytes, logical_hash, sha256_file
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
    "V2_1_N1_RESERVED": ("trial_record_sha256",),
    "V2_1_TRIAL_EXECUTED": ("result_manifest_sha256",),
    "V2_1_RESULTS_AUDITED": ("post_result_audit_sha256",),
    "G5_CLOSED": ("closure_sha256", "classification"),
}

EVIDENCE_PATHS = {
    "candidate_config_sha256": "configs/g5/v2.1/g5_evaluation_v2_1_candidate.json",
    "ratification_sha256": "docs/gates/g2/ratifications/G2_V2_1_RATIFICATION.json",
    "frozen_sha256": "docs/gates/g2/frozen/G2_PREREGISTRATION_v2.1.md",
    "final_config_sha256": "configs/g5/v2.1/g5_evaluation_v2_1_final.json",
    "independent_audit_sha256": "docs/audits/G2_V2_1_INDEPENDENT_FINAL_AUDIT.json",
    "pretrial_freeze_sha256": "docs/gates/g5/pretrial_v2_1/G5_V2_1_PRETRIAL_FREEZE.json",
    "trial_authorization_sha256": "docs/gates/g5/authorizations/G5_V2_1_TRIAL_AUTHORIZATION_2026-07-16.json",
    "post_result_audit_sha256": "docs/audits/G5_V2_1_POST_RESULT_INDEPENDENT_AUDIT.json",
    "closure_sha256": "docs/gates/g5/closures/G5_V2_1_CLOSURE_2026-07-16.json",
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


def empty_control() -> dict:
    return {
        "schema_version": "g5.v2_1.runtime_control.v1",
        "state_records": [],
        "trial_records": [],
    }


class V21StateMachine:
    def __init__(self, path: Path, *, root: Path | None = None) -> None:
        self.path = path
        self.root = root

    def load_document(self) -> dict:
        if not self.path.exists():
            return empty_control()
        try:
            document = json.loads(self.path.read_text("ascii"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ProtocolViolation("runtime control is not canonical JSON") from exc
        if (set(document) != {"schema_version", "state_records", "trial_records"} or
                document.get("schema_version") != "g5.v2_1.runtime_control.v1" or
                not isinstance(document.get("state_records"), list) or
                not isinstance(document.get("trial_records"), list)):
            raise ProtocolViolation("runtime control schema mismatch")
        return document

    @staticmethod
    def verify_records(items: list[dict], *, root: Path | None = None,
                       trial_records: list[dict] | None = None) -> tuple[TransitionRecord, ...]:
        records: list[TransitionRecord] = []
        previous_hash: str | None = None
        previous_state: str | None = None
        for sequence, item in enumerate(items):
            record = TransitionRecord(**item)
            if record.sequence != sequence or record.previous_hash != previous_hash:
                raise ProtocolViolation("state transition chain/order mismatch")
            if record.from_state != previous_state:
                raise ProtocolViolation("state transition compare-and-set mismatch")
            if sequence >= len(STATES) or record.to_state != STATES[sequence]:
                raise ProtocolViolation("state jump or injected state")
            missing = [key for key in REQUIRED_EVIDENCE[record.to_state]
                       if not record.evidence.get(key)]
            if missing:
                raise ProtocolViolation(f"state evidence missing: {missing}")
            for key, value in record.evidence.items():
                if key == "classification":
                    if value not in {"POSITIVE", "NEGATIVE", "INCONCLUSIVE"}:
                        raise ProtocolViolation("invalid closure classification")
                elif re.fullmatch(r"[0-9a-f]{64}", value) is None:
                    raise ProtocolViolation(f"state evidence is not SHA-256: {key}")
                if root is not None and key in EVIDENCE_PATHS:
                    path = root / EVIDENCE_PATHS[key]
                    if not path.is_file() or sha256_file(path) != value:
                        raise ProtocolViolation(f"state evidence artifact mismatch: {key}")
            if record.to_state == "V2_1_N1_RESERVED":
                trials = trial_records or []
                bound = [item for item in trials
                         if item.get("record_hash") == record.evidence["trial_record_sha256"]]
                if len(bound) != 1 or bound[0].get("status") != "RESERVED":
                    raise ProtocolViolation("N=1 state is not bound to RESERVED record")
            if record.to_state == "V2_1_TRIAL_EXECUTED":
                trials = trial_records or []
                bound = [item for item in trials
                         if item.get("status") == "COMPLETED" and
                         item.get("result_manifest_sha256") ==
                         record.evidence["result_manifest_sha256"]]
                if len(bound) != 1:
                    raise ProtocolViolation("executed state is not bound to result record")
                if root is not None:
                    from .result_writer import ResultWriter
                    result_path = (root / "artifacts/g5/v2_1/results" /
                                   bound[0]["trial_id"])
                    ResultWriter.verify(result_path)
                    if (sha256_file(result_path / "manifest.json") !=
                            record.evidence["result_manifest_sha256"]):
                        raise ProtocolViolation(
                            "executed state result artifact mismatch")
            if logical_hash(_body(record)) != record.record_hash:
                raise ProtocolViolation("state transition hash mismatch")
            records.append(record)
            previous_hash = record.record_hash
            previous_state = record.to_state
        return tuple(records)

    @staticmethod
    def append_to_document(document: dict, expected_state: str | None,
                           to_state: str, evidence: dict[str, str]) -> TransitionRecord:
        records = V21StateMachine.verify_records(
            document["state_records"], trial_records=document["trial_records"])
        current = records[-1].to_state if records else None
        if current != expected_state:
            raise ProtocolViolation("state compare-and-set failed")
        next_index = 0 if current is None else STATES.index(current) + 1
        if next_index >= len(STATES) or STATES[next_index] != to_state:
            raise ProtocolViolation("state transition is not the unique next edge")
        missing = [key for key in REQUIRED_EVIDENCE[to_state] if not evidence.get(key)]
        if missing:
            raise ProtocolViolation(f"state evidence missing: {missing}")
        body = {
            "sequence": len(records), "from_state": current,
            "to_state": to_state, "evidence": dict(evidence),
            "previous_hash": records[-1].record_hash if records else None,
        }
        record = TransitionRecord(**body, record_hash=logical_hash(body))
        document["state_records"].append(record.__dict__)
        V21StateMachine.verify_records(
            document["state_records"], trial_records=document["trial_records"])
        return record

    def verify(self) -> tuple[TransitionRecord, ...]:
        document = self.load_document()
        return self.verify_records(document["state_records"], root=self.root,
                                   trial_records=document["trial_records"])

    @property
    def state(self) -> str | None:
        records = self.verify()
        return records[-1].to_state if records else None

    def transition(self, expected_state: str | None, to_state: str,
                   evidence: dict[str, str]) -> TransitionRecord:
        with FileLock(self.path.with_suffix(".lock")):
            document = self.load_document()
            self.verify_records(document["state_records"], root=self.root,
                                trial_records=document["trial_records"])
            record = self.append_to_document(document, expected_state, to_state, evidence)
            atomic_write(self.path, canonical_bytes(document))
            return record
