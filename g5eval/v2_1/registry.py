"""Atomic compare-and-set TrialRegistry with internally derived readiness."""
from __future__ import annotations

import json
import os
import tempfile
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from g5eval.errors import ProtocolViolation

from .canonical import (atomic_write, canonical_bytes, fsync_directory,
                        logical_hash, sha256_file)
from .guards import TrialReadinessVerifier


class FileLock(AbstractContextManager["FileLock"]):
    def __init__(self, path: Path) -> None:
        self.path = path
        self.fd: int | None = None

    def __enter__(self) -> "FileLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(self.fd, str(os.getpid()).encode("ascii"))
            os.fsync(self.fd)
            fsync_directory(self.path.parent)
        except FileExistsError as exc:
            raise ProtocolViolation("trial registry lock is already held") from exc
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        if self.fd is not None:
            os.close(self.fd)
        try:
            self.path.unlink()
            fsync_directory(self.path.parent)
        except FileNotFoundError:
            pass


@dataclass(frozen=True)
class TrialRecord:
    revision: int
    trial_id: str
    status: str
    attempt: int
    budget_before: int
    budget_after: int
    timestamp_utc: str
    readiness_hash: str
    execution_commit: str
    economic_output_present: bool
    result_manifest_sha256: str | None
    classification: str | None
    error: str | None
    retryable: bool
    previous_hash: str | None
    record_hash: str


def _body(record: TrialRecord) -> dict:
    value = record.__dict__.copy()
    value.pop("record_hash")
    return value


class V21TrialRegistry:
    REGISTRY_REL = "docs/gates/g5/runtime_v2_1/trial_registry.jsonl"
    STATE_REL = "docs/gates/g5/runtime_v2_1/state_transitions.jsonl"

    def __init__(self, root: Path) -> None:
        self.root = root
        self.path = root / self.REGISTRY_REL
        self.lock_path = self.path.with_suffix(".lock")
        self.state_path = root / self.STATE_REL

    def verify(self) -> tuple[TrialRecord, ...]:
        if not self.path.exists():
            return ()
        records: list[TrialRecord] = []
        previous: str | None = None
        allowed = {"RESERVED": {"RUNNING", "FAILED_CLOSED"},
                   "RUNNING": {"COMPLETED", "FAILED_CLOSED"},
                   "FAILED_CLOSED": {"RETRY_RUNNING"},
                   "RETRY_RUNNING": {"COMPLETED", "FAILED_CLOSED"}}
        for revision, line in enumerate(self.path.read_text("ascii").splitlines()):
            record = TrialRecord(**json.loads(line))
            if record.revision != revision or record.previous_hash != previous:
                raise ProtocolViolation("trial registry chain/order mismatch")
            if revision == 0:
                if (record.status != "RESERVED" or record.attempt != 0 or
                        record.budget_before != 1 or record.budget_after != 0):
                    raise ProtocolViolation("first registry record is not the N=1 reservation")
            else:
                prior = records[-1]
                if record.trial_id != prior.trial_id or record.status not in allowed.get(prior.status, set()):
                    raise ProtocolViolation("invalid trial registry transition")
                if record.budget_before != 0 or record.budget_after != 0:
                    raise ProtocolViolation("consumed budget changed")
                if record.status == "RETRY_RUNNING":
                    if (prior.status != "FAILED_CLOSED" or prior.economic_output_present
                            or not prior.retryable or prior.attempt != 0 or
                            record.attempt != 1):
                        raise ProtocolViolation("technical retry policy violated")
                elif record.attempt != prior.attempt:
                    raise ProtocolViolation("unexpected attempt counter change")
            if logical_hash(_body(record)) != record.record_hash:
                raise ProtocolViolation("trial registry hash mismatch")
            records.append(record)
            previous = record.record_hash
        return tuple(records)

    def _replace(self, records: tuple[TrialRecord, ...]) -> None:
        data = b"".join(canonical_bytes(record.__dict__) for record in records)
        atomic_write(self.path, data)

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    def reserve(self) -> TrialRecord:
        """No READY/boolean argument exists: all readiness is re-derived here."""
        with FileLock(self.lock_path):
            records = self.verify()
            if records:
                raise ProtocolViolation("N=1 is already reserved or consumed")
            attestation = TrialReadinessVerifier(self.root).verify()
            from .state_machine import V21StateMachine
            machine = V21StateMachine(self.state_path)
            if machine.state != "V2_1_TRIAL_AUTHORIZED":
                raise ProtocolViolation("protocol state is not TRIAL_AUTHORIZED")
            body = {
                "revision": 0, "trial_id": attestation.trial_id,
                "status": "RESERVED", "attempt": 0,
                "budget_before": 1, "budget_after": 0,
                "timestamp_utc": self._now(),
                "readiness_hash": attestation.attestation_hash,
                "execution_commit": attestation.execution_commit,
                "economic_output_present": False,
                "result_manifest_sha256": None, "classification": None,
                "error": None, "retryable": False, "previous_hash": None,
            }
            record = TrialRecord(**body, record_hash=logical_hash(body))
            self._replace((record,))
            machine.transition(
                "V2_1_TRIAL_AUTHORIZED", "V2_1_N1_RESERVED",
                {"trial_registry_sha256": sha256_file(self.path)})
            return record

    def transition(self, status: str, *, economic_output_present: bool = False,
                   result_manifest_sha256: str | None = None,
                   classification: str | None = None,
                   error: str | None = None,
                   retryable: bool = False) -> TrialRecord:
        with FileLock(self.lock_path):
            records = self.verify()
            if not records:
                raise ProtocolViolation("trial must be reserved first")
            prior = records[-1]
            allowed = {"RESERVED": {"RUNNING", "FAILED_CLOSED"},
                       "RUNNING": {"COMPLETED", "FAILED_CLOSED"},
                       "RETRY_RUNNING": {"COMPLETED", "FAILED_CLOSED"}}
            if status not in allowed.get(prior.status, set()):
                raise ProtocolViolation("invalid or repeated trial transition")
            if status == "COMPLETED" and (not economic_output_present or
                                           not result_manifest_sha256 or
                                           classification not in {"POSITIVE", "NEGATIVE", "INCONCLUSIVE"}):
                raise ProtocolViolation("completed trial requires final economic result")
            if retryable and (status != "FAILED_CLOSED" or
                              economic_output_present or not error):
                raise ProtocolViolation("retryable is limited to zero-output technical failure")
            body = {
                "revision": len(records), "trial_id": prior.trial_id,
                "status": status, "attempt": prior.attempt,
                "budget_before": 0, "budget_after": 0,
                "timestamp_utc": self._now(),
                "readiness_hash": prior.readiness_hash,
                "execution_commit": prior.execution_commit,
                "economic_output_present": economic_output_present,
                "result_manifest_sha256": result_manifest_sha256,
                "classification": classification, "error": error,
                "retryable": retryable,
                "previous_hash": prior.record_hash,
            }
            record = TrialRecord(**body, record_hash=logical_hash(body))
            self._replace((*records, record))
            if status == "COMPLETED":
                from .state_machine import V21StateMachine
                machine = V21StateMachine(self.state_path)
                machine.transition(
                    "V2_1_N1_RESERVED", "V2_1_TRIAL_EXECUTED",
                    {"result_manifest_sha256": result_manifest_sha256 or ""})
            return record

    def retry(self) -> TrialRecord:
        """One same-trial retry, only after a zero-output technical failure."""
        with FileLock(self.lock_path):
            records = self.verify()
            if not records or records[-1].status != "FAILED_CLOSED":
                raise ProtocolViolation("technical retry requires FAILED_CLOSED")
            prior = records[-1]
            if (prior.economic_output_present or not prior.retryable or
                    prior.attempt != 0):
                raise ProtocolViolation("technical retry budget exhausted or output exists")
            attestation = TrialReadinessVerifier(self.root).verify(
                allow_reserved_runtime=True)
            if (attestation.attestation_hash != prior.readiness_hash or
                    attestation.execution_commit != prior.execution_commit or
                    attestation.trial_id != prior.trial_id):
                raise ProtocolViolation("technical retry readiness/source changed")
            result_parent = self.root / "artifacts/g5/v2_1/results" / prior.trial_id
            if result_parent.exists():
                raise ProtocolViolation("technical retry prohibited after result artifact")
            body = {
                "revision": len(records), "trial_id": prior.trial_id,
                "status": "RETRY_RUNNING", "attempt": 1,
                "budget_before": 0, "budget_after": 0,
                "timestamp_utc": self._now(),
                "readiness_hash": prior.readiness_hash,
                "execution_commit": prior.execution_commit,
                "economic_output_present": False,
                "result_manifest_sha256": None, "classification": None,
                "error": None, "retryable": False,
                "previous_hash": prior.record_hash,
            }
            record = TrialRecord(**body, record_hash=logical_hash(body))
            self._replace((*records, record))
            return record

    def state(self) -> dict:
        records = self.verify()
        if not records:
            return {"reserved": False, "executed": False, "budget_remaining": 1,
                    "results_present": False, "status": "UNRESERVED"}
        last = records[-1]
        return {"reserved": True, "executed": last.status == "COMPLETED",
                "budget_remaining": 0,
                "results_present": any(record.economic_output_present for record in records),
                "status": last.status, "trial_id": last.trial_id,
                "readiness_hash": last.readiness_hash,
                "execution_commit": last.execution_commit,
                "registry_sha256": sha256_file(self.path)}
