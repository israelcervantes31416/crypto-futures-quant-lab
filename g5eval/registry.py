"""TrialRegistry G5: append-only, hash encadenado, presupuesto N=1 (D-29).

Modelado sobre el registro cerrado de G4 (mismo patrón de atomicidad, lock y
hash chain) con el esquema G5: categoría `selection_trial` única e
irrepetible, benchmark y escenarios como `mandatory_robustness` /
`control_replica` del MISMO trial, y `technical_retry` gobernado (frozen §11):
solo si no se produjo resultado económico válido y sin alterar entradas
lógicas. Los resultados negativos, inconclusos y fallos permanecen trazables.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from g4sim.types import canonical_json_bytes, logical_hash

from . import protocol
from .errors import G5Error, TrialBudgetExhausted

VALID_CATEGORIES = frozenset(protocol.TRIAL_CATEGORIES)
ECONOMIC_OUTPUT_STATUSES = frozenset({"COMPLETED"})


@dataclass(frozen=True)
class G5TrialRecord:
    trial_id: str
    category: str
    parent_trial_id: str | None
    authorization: str
    protocol_hash: str
    frozen_g2_hash: str
    g3_run_id: str
    g3_logical_hash: str
    g4_config_hash: str
    g5_config_hash: str
    split_manifest_hash: str
    allowed_partitions: tuple[str, ...]
    locked_partitions: tuple[str, ...]
    code_commit: str
    source_tree_hash: str
    environment_hash: str
    seed: int
    generator: str
    created_at: str
    started_at: str | None
    completed_at: str | None
    status: str
    result_classification: str
    economic_output_valid: bool | None
    classification_outcome: str | None
    purpose: str
    error: str | None
    artifacts: tuple[str, ...]
    revision: int
    previous_record_hash: str | None
    record_hash: str


def _body(record: G5TrialRecord) -> dict[str, Any]:
    body = dict(record.__dict__)
    body.pop("record_hash")
    return body


class G5TrialRegistry:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.lock_path = path.with_suffix(path.suffix + ".lock")
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _read(self) -> list[G5TrialRecord]:
        if not self.path.exists():
            return []
        raw = self.path.read_bytes()
        if raw and not raw.endswith(b"\n"):
            raise G5Error("registry is truncated")
        records: list[G5TrialRecord] = []
        for number, line in enumerate(raw.splitlines(), start=1):
            try:
                payload = json.loads(line)
                for key in ("allowed_partitions", "locked_partitions", "artifacts"):
                    payload[key] = tuple(payload.get(key, []))
                records.append(G5TrialRecord(**payload))
            except (json.JSONDecodeError, TypeError, KeyError) as exc:
                raise G5Error(f"registry record {number} invalid") from exc
        return records

    def verify(self) -> tuple[G5TrialRecord, ...]:
        records = self._read()
        previous: str | None = None
        selection_geneses = 0
        last_revision: dict[str, int] = {}
        categories: dict[str, str] = {}
        for record in records:
            if record.previous_record_hash != previous:
                raise G5Error("registry hash chain broken")
            if logical_hash(_body(record)) != record.record_hash:
                raise G5Error("registry historical edit detected")
            if record.category not in VALID_CATEGORIES:
                raise G5Error(f"invalid trial category: {record.category}")
            if record.result_classification != protocol.G5_RESULT_CLASSIFICATION:
                raise G5Error("registry classification must be G5_MARKET_EVALUATION")
            expected_revision = last_revision.get(record.trial_id, -1) + 1
            if record.revision != expected_revision:
                raise G5Error("registry revision gap")
            if record.revision == 0:
                if record.status != "RESERVED":
                    raise G5Error("genesis must be a reservation")
                if record.category == "selection_trial":
                    selection_geneses += 1
                    if selection_geneses > protocol.SELECTION_TRIAL_BUDGET:
                        raise G5Error("second selection_trial violates N=1")
                categories[record.trial_id] = record.category
            last_revision[record.trial_id] = record.revision
            previous = record.record_hash
        return tuple(records)

    def selection_trial_state(self) -> dict[str, Any]:
        records = self.verify()
        latest: dict[str, G5TrialRecord] = {}
        for record in records:
            latest[record.trial_id] = record
        selection = [r for r in latest.values() if r.category == "selection_trial"]
        consumed = any(r.economic_output_valid for r in selection)
        return {
            "reserved": bool(selection),
            "consumed": consumed,
            "budget_remaining": protocol.SELECTION_TRIAL_BUDGET - (1 if consumed else 0),
            "records": selection,
        }

    def _append(self, body: dict[str, Any]) -> G5TrialRecord:
        try:
            fd = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError as exc:
            raise G5Error("registry is locked by another writer") from exc
        os.close(fd)
        try:
            existing = self.verify()
            prior = [r.revision for r in existing if r.trial_id == body["trial_id"]]
            expected_revision = (max(prior) + 1) if prior else 0
            if body.get("revision") != expected_revision:
                raise G5Error("stale or duplicate registry revision")
            body["previous_record_hash"] = existing[-1].record_hash if existing else None
            body["record_hash"] = logical_hash(body)
            record = G5TrialRecord(**body)
            new_bytes = ((self.path.read_bytes() if self.path.exists() else b"")
                         + canonical_json_bytes(record))
            temp = self.path.with_suffix(self.path.suffix + ".part")
            if temp.exists():
                raise G5Error("stale registry partial exists")
            with temp.open("xb") as stream:
                stream.write(new_bytes)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, self.path)
            self.verify()
            return record
        finally:
            self.lock_path.unlink(missing_ok=True)

    def reserve(self, *, trial_id: str, category: str, parent_trial_id: str | None,
                authorization: str, protocol_hash: str, frozen_g2_hash: str,
                g3_run_id: str, g3_logical_hash: str, g4_config_hash: str,
                g5_config_hash: str, split_manifest_hash: str,
                allowed_partitions: tuple[str, ...],
                locked_partitions: tuple[str, ...], code_commit: str,
                source_tree_hash: str, environment_hash: str, seed: int,
                generator: str, created_at: str, purpose: str,
                readiness_verdict: str) -> G5TrialRecord:
        if category not in VALID_CATEGORIES:
            raise G5Error(f"invalid trial category: {category}")
        if readiness_verdict != "READY":
            raise G5Error(
                "reservation requires a READY preflight verdict; the trial is "
                f"blocked fail-closed (verdict={readiness_verdict})")
        records = self.verify()
        if any(r.trial_id == trial_id for r in records):
            raise G5Error("trial already reserved")
        if category == "selection_trial":
            state = self.selection_trial_state()
            if state["reserved"]:
                raise TrialBudgetExhausted(
                    "N=1: ya existe un selection_trial reservado; no se permite otro")
        if category == "technical_retry":
            self._validate_technical_retry(parent_trial_id, records)
        body = {
            "trial_id": trial_id, "category": category,
            "parent_trial_id": parent_trial_id, "authorization": authorization,
            "protocol_hash": protocol_hash, "frozen_g2_hash": frozen_g2_hash,
            "g3_run_id": g3_run_id, "g3_logical_hash": g3_logical_hash,
            "g4_config_hash": g4_config_hash, "g5_config_hash": g5_config_hash,
            "split_manifest_hash": split_manifest_hash,
            "allowed_partitions": tuple(allowed_partitions),
            "locked_partitions": tuple(locked_partitions),
            "code_commit": code_commit, "source_tree_hash": source_tree_hash,
            "environment_hash": environment_hash, "seed": seed,
            "generator": generator, "created_at": created_at,
            "started_at": None, "completed_at": None, "status": "RESERVED",
            "result_classification": protocol.G5_RESULT_CLASSIFICATION,
            "economic_output_valid": None, "classification_outcome": None,
            "purpose": purpose, "error": None, "artifacts": (), "revision": 0,
        }
        return self._append(body)

    def _validate_technical_retry(self, parent_trial_id: str | None,
                                  records: tuple[G5TrialRecord, ...]) -> None:
        if not parent_trial_id:
            raise G5Error("technical retry requires parent_trial_id")
        parent_revisions = [r for r in records if r.trial_id == parent_trial_id]
        if not parent_revisions:
            raise G5Error("technical retry parent missing")
        last = parent_revisions[-1]
        if last.category != "selection_trial":
            raise G5Error("technical retry parent must be the selection trial")
        if last.economic_output_valid:
            raise G5Error(
                "technical retry prohibited: the parent produced a valid economic "
                "output; N=1 is consumed regardless of sign or classification")
        if last.status in ECONOMIC_OUTPUT_STATUSES:
            raise G5Error(
                "technical retry prohibited: parent completed; a completed trial "
                "cannot be retried")
        if last.status not in {"FAILED_CLOSED"}:
            raise G5Error(
                "technical retry requires a demonstrated technical failure "
                "(FAILED_CLOSED) before metrics materialization")

    def transition(self, trial_id: str, *, status: str, timestamp: str,
                   error: str | None = None, artifacts: tuple[str, ...] = (),
                   economic_output_valid: bool | None = None,
                   classification_outcome: str | None = None) -> G5TrialRecord:
        records = self.verify()
        prior = next((r for r in reversed(records) if r.trial_id == trial_id), None)
        if prior is None:
            raise G5Error("trial must be reserved before any computation")
        allowed = {
            "RESERVED": {"RUNNING", "FAILED_CLOSED"},
            "RUNNING": {"COMPLETED", "PAUSED", "FAILED_CLOSED"},
            "PAUSED": {"FAILED_CLOSED"},
        }
        if status not in allowed.get(prior.status, set()):
            raise G5Error("invalid registry state transition")
        if classification_outcome is not None and classification_outcome not in (
                protocol.POSITIVE, protocol.NEGATIVE, protocol.INCONCLUSIVE):
            raise G5Error("invalid classification outcome")
        body = _body(prior)
        body.pop("previous_record_hash")
        body["revision"] = prior.revision + 1
        body["status"] = status
        body["started_at"] = timestamp if prior.started_at is None else prior.started_at
        if status in {"COMPLETED", "FAILED_CLOSED"}:
            body["completed_at"] = timestamp
        body["error"] = error
        body["artifacts"] = tuple(artifacts)
        if economic_output_valid is not None:
            body["economic_output_valid"] = economic_output_valid
        if classification_outcome is not None:
            body["classification_outcome"] = classification_outcome
        return self._append(body)
