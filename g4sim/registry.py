"""Append-only, hash-chained, fsync'd TrialRegistry."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from .types import (InvariantBreach, RESULT_CLASSIFICATION, RunState,
                    TrialCategory, canonical_json_bytes, logical_hash)


@dataclass(frozen=True)
class TrialRecord:
    trial_id: str
    category: str
    parent_trial_id: str | None
    protocol_version: str
    risk_profile_version: str
    config_hash: str
    synthetic_data_hash: str
    g3_manifest_reference: str | None
    code_commit: str
    environment_hash: str
    seed: int
    generator: str
    created_at: str
    started_at: str | None
    completed_at: str | None
    status: str
    gate_authorization: str
    purpose: str
    result_classification: str
    error: str | None
    artifacts: tuple[str, ...]
    revision: int
    previous_record_hash: str | None
    record_hash: str


def _record_body(record: TrialRecord) -> dict[str, Any]:
    body = dict(record.__dict__)
    body.pop("record_hash")
    return body


class TrialRegistry:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.lock_path = path.with_suffix(path.suffix + ".lock")
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _read(self) -> list[TrialRecord]:
        if not self.path.exists():
            return []
        raw = self.path.read_bytes()
        if raw and not raw.endswith(b"\n"):
            raise InvariantBreach("registry is truncated")
        records: list[TrialRecord] = []
        for number, line in enumerate(raw.splitlines(), start=1):
            try:
                payload = json.loads(line)
                payload["artifacts"] = tuple(payload.get("artifacts", []))
                records.append(TrialRecord(**payload))
            except (json.JSONDecodeError, TypeError, KeyError) as exc:
                raise InvariantBreach(f"registry record {number} invalid") from exc
        return records

    def verify(self) -> tuple[TrialRecord, ...]:
        records = self._read()
        previous: str | None = None
        seen_reservations: set[str] = set()
        last_revision: dict[str, int] = {}
        for record in records:
            if record.previous_record_hash != previous:
                raise InvariantBreach("registry hash chain broken")
            if logical_hash(_record_body(record)) != record.record_hash:
                raise InvariantBreach("registry historical edit detected")
            expected_revision = last_revision.get(record.trial_id, -1) + 1
            if record.revision != expected_revision:
                raise InvariantBreach("registry revision gap")
            if record.revision == 0:
                if record.trial_id in seen_reservations or record.status != "RESERVED":
                    raise InvariantBreach("invalid duplicate/non-reservation genesis")
                seen_reservations.add(record.trial_id)
            if record.result_classification != RESULT_CLASSIFICATION:
                raise InvariantBreach("registry classification is not mechanical")
            last_revision[record.trial_id] = record.revision
            previous = record.record_hash
        return tuple(records)

    def _append(self, body: dict[str, Any]) -> TrialRecord:
        try:
            fd = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError as exc:
            raise InvariantBreach("registry is locked by another writer") from exc
        os.close(fd)
        try:
            existing = self.verify()
            prior_revisions = [record.revision for record in existing
                               if record.trial_id == body["trial_id"]]
            expected_revision = (max(prior_revisions) + 1
                                 if prior_revisions else 0)
            if body.get("revision") != expected_revision:
                raise InvariantBreach("stale or duplicate registry revision")
            body["previous_record_hash"] = existing[-1].record_hash if existing else None
            body["record_hash"] = logical_hash(body)
            record = TrialRecord(**body)
            new_bytes = (self.path.read_bytes() if self.path.exists() else b"") + canonical_json_bytes(record)
            temp = self.path.with_suffix(self.path.suffix + ".part")
            if temp.exists():
                raise InvariantBreach("stale registry partial exists")
            with temp.open("xb") as stream:
                stream.write(new_bytes)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, self.path)
            self.verify()
            return record
        finally:
            self.lock_path.unlink(missing_ok=True)

    def reserve(self, *, trial_id: str, category: TrialCategory,
                parent_trial_id: str | None, protocol_version: str,
                risk_profile_version: str, config_hash: str,
                synthetic_data_hash: str, code_commit: str,
                environment_hash: str, seed: int, generator: str,
                created_at: str, purpose: str,
                gate_authorization: str,
                g3_manifest_reference: str | None = None) -> TrialRecord:
        records = self.verify()
        if any(record.trial_id == trial_id for record in records):
            raise InvariantBreach("trial already reserved")
        if category is TrialCategory.TECHNICAL_RETRY:
            if not parent_trial_id or not any(r.trial_id == parent_trial_id for r in records):
                raise InvariantBreach("technical retry parent missing")
        body = {
            "trial_id": trial_id, "category": category.value,
            "parent_trial_id": parent_trial_id,
            "protocol_version": protocol_version,
            "risk_profile_version": risk_profile_version,
            "config_hash": config_hash, "synthetic_data_hash": synthetic_data_hash,
            "g3_manifest_reference": g3_manifest_reference,
            "code_commit": code_commit, "environment_hash": environment_hash,
            "seed": seed, "generator": generator, "created_at": created_at,
            "started_at": None, "completed_at": None, "status": "RESERVED",
            "gate_authorization": gate_authorization, "purpose": purpose,
            "result_classification": RESULT_CLASSIFICATION, "error": None,
            "artifacts": (), "revision": 0,
        }
        return self._append(body)

    def transition(self, trial_id: str, *, status: str, timestamp: str,
                   error: str | None = None, artifacts: tuple[str, ...] = ()) -> TrialRecord:
        records = self.verify()
        prior = next((record for record in reversed(records) if record.trial_id == trial_id), None)
        if prior is None:
            raise InvariantBreach("trial must be reserved before calculation")
        allowed = {
            "RESERVED": {"RUNNING", "FAILED_CLOSED"},
            "RUNNING": {"COMPLETED", "DEGRADED", "PAUSED", "FAILED_CLOSED"},
            "DEGRADED": {"COMPLETED", "PAUSED", "FAILED_CLOSED"},
            "PAUSED": {"FAILED_CLOSED"},
        }
        if status not in allowed.get(prior.status, set()):
            raise InvariantBreach("invalid registry state transition")
        body = _record_body(prior)
        body.pop("previous_record_hash")
        body["revision"] = prior.revision + 1
        body["status"] = status
        body["started_at"] = timestamp if prior.started_at is None else prior.started_at
        if status in {"COMPLETED", "FAILED_CLOSED"}:
            body["completed_at"] = timestamp
        body["error"] = error
        body["artifacts"] = artifacts
        return self._append(body)
