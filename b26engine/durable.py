"""Durable staged persistence and fail-closed resume for B26 Confirmation 2."""
from __future__ import annotations

import hashlib
import json
import os
import pickle
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

STAGES = (
    "STAGE_0_FREEZE_VERIFIED",
    "STAGE_1_MODELS_FIT",
    "STAGE_2_OOF_PREDICTIONS_PERSISTED",
    "STAGE_3_REPLAYS_PERSISTED",
    "STAGE_4_CALIBRATION_PERSISTED",
    "STAGE_5_STRESS_PERSISTED",
    "STAGE_6_MULTIPLICITY_PERSISTED",
    "STAGE_7_GATE_PERSISTED",
    "STAGE_8_CONFIRMATION_COMPLETE",
)


class B26DurabilityError(RuntimeError):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_json(value) -> bytes:
    return (
        json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            default=float,
        )
        + "\n"
    ).encode("utf-8")


def _fsync_directory(path: Path) -> None:
    try:
        descriptor = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(descriptor)
    except OSError:
        pass
    finally:
        os.close(descriptor)


def atomic_write(path: Path, value: bytes, *, overwrite: bool = False) -> str:
    """Flush, fsync and atomically publish bytes; never replace by default."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    digest = sha256_bytes(value)
    if path.exists():
        if sha256_file(path) == digest:
            return digest
        if not overwrite:
            raise B26DurabilityError(f"refusing to overwrite artifact: {path}")
    temporary = path.with_name(
        f".{path.name}.{os.getpid()}.{time.time_ns()}.tmp"
    )
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    descriptor = os.open(temporary, flags, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(value)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        _fsync_directory(path.parent)
    finally:
        if temporary.exists():
            temporary.unlink()
    if sha256_file(path) != digest:
        raise B26DurabilityError(f"published artifact hash mismatch: {path}")
    return digest


def append_durable(path: Path, value: dict) -> str:
    encoded = canonical_json(value)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("ab") as handle:
        handle.write(encoded)
        handle.flush()
        os.fsync(handle.fileno())
    return sha256_bytes(encoded)


@dataclass(frozen=True)
class Artifact:
    path: str
    sha256: str
    bytes: int
    kind: str

    def as_dict(self) -> dict:
        return {
            "path": self.path,
            "sha256": self.sha256,
            "bytes": self.bytes,
            "kind": self.kind,
        }


class StageStore:
    """Hash-bound state machine whose completed stages cannot be rewritten."""

    def __init__(
        self,
        root: Path,
        *,
        protocol_sha256: str,
        code_sha256: str,
        data_sha256: str,
        candidate_ids: Iterable[str],
        fold_ids: Iterable[int],
    ) -> None:
        root = Path(root)
        root.mkdir(parents=True, exist_ok=True)
        # Short names, links and relative roots can all spell this directory.
        # Resolve it once so descriptors and containment use one identity.
        self.root = root.resolve()
        self.stage_root = self.root / "stages"
        self.artifact_root = self.root / "artifacts"
        self.journal_path = self.root / "journal.jsonl"
        self.binding = {
            "schema": "b26-confirmation-2-runtime-binding-v1",
            "protocol_sha256": protocol_sha256,
            "code_sha256": code_sha256,
            "data_sha256": data_sha256,
            "candidate_ids": list(candidate_ids),
            "fold_ids": [int(value) for value in fold_ids],
        }
        binding_path = self.root / "binding.json"
        encoded = canonical_json(self.binding)
        if binding_path.exists():
            existing = binding_path.read_bytes()
            if existing != encoded:
                raise B26DurabilityError(
                    "runtime binding differs; resume would change frozen inputs"
                )
        else:
            atomic_write(binding_path, encoded)

    def _stage_index(self, stage: str) -> int:
        try:
            return STAGES.index(stage)
        except ValueError as error:
            raise B26DurabilityError(f"unknown stage: {stage}") from error

    def stage_path(self, stage: str) -> Path:
        self._stage_index(stage)
        return self.stage_root / f"{stage}.json"

    def completed(self, stage: str) -> bool:
        path = self.stage_path(stage)
        if not path.is_file():
            return False
        self.verify_stage(stage)
        return True

    def completed_stages(self) -> list[str]:
        return [stage for stage in STAGES if self.completed(stage)]

    def begin(self, stage: str, *, input_hashes: dict) -> None:
        index = self._stage_index(stage)
        if self.completed(stage):
            return
        if index and not self.completed(STAGES[index - 1]):
            raise B26DurabilityError(
                f"{stage} cannot start before {STAGES[index - 1]}"
            )
        append_durable(
            self.journal_path,
            {
                "event": "STAGE_STARTED",
                "stage": stage,
                "started_at": utc_now(),
                "input_hashes": input_hashes,
                **self.binding,
            },
        )

    def _artifact_path(self, relative: str) -> Path:
        """Resolve a name to a path strictly below this store's artifacts."""
        path = (self.artifact_root / relative).resolve()
        if self.artifact_root not in path.parents:
            raise B26DurabilityError("artifact path escapes runtime root")
        return path

    def persist_bytes(
        self,
        relative: str,
        value: bytes,
        *,
        kind: str,
    ) -> Artifact:
        path = self._artifact_path(relative)
        digest = atomic_write(path, value)
        artifact = Artifact(
            path=path.relative_to(self.root).as_posix(),
            sha256=digest,
            bytes=path.stat().st_size,
            kind=kind,
        )
        sidecar = path.with_name(path.name + ".artifact.json")
        atomic_write(sidecar, canonical_json(artifact.as_dict()))
        return artifact

    def persist_json(self, relative: str, value) -> Artifact:
        return self.persist_bytes(
            relative, canonical_json(value), kind="json"
        )

    def persist_pickle(self, relative: str, value) -> Artifact:
        return self.persist_bytes(
            relative,
            pickle.dumps(value, protocol=5),
            kind="python-pickle-v5",
        )

    def artifact(self, relative: str) -> Artifact | None:
        path = self._artifact_path(relative)
        sidecar = path.with_name(path.name + ".artifact.json")
        if not path.is_file() or not sidecar.is_file():
            return None
        descriptor = json.loads(sidecar.read_text(encoding="utf-8"))
        if descriptor["path"] != path.relative_to(self.root).as_posix():
            raise B26DurabilityError(f"artifact descriptor names another path: {path}")
        if sha256_file(path) != descriptor["sha256"]:
            raise B26DurabilityError(f"artifact was altered: {path}")
        if path.stat().st_size != descriptor["bytes"]:
            raise B26DurabilityError(f"artifact size changed: {path}")
        return Artifact(**descriptor)

    def load_json(self, relative: str):
        artifact = self.artifact(relative)
        if artifact is None:
            raise B26DurabilityError(f"missing JSON artifact: {relative}")
        return json.loads((self.root / artifact.path).read_text(encoding="utf-8"))

    def load_pickle(self, relative: str):
        artifact = self.artifact(relative)
        if artifact is None:
            raise B26DurabilityError(f"missing pickle artifact: {relative}")
        with (self.root / artifact.path).open("rb") as handle:
            return pickle.load(handle)

    def complete(
        self,
        stage: str,
        *,
        started_at: str,
        input_hashes: dict,
        artifacts: Iterable[Artifact],
        row_counts: dict,
        candidate_ids: Iterable[str],
        fold_ids: Iterable[int],
    ) -> dict:
        path = self.stage_path(stage)
        descriptors = [artifact.as_dict() for artifact in artifacts]
        for descriptor in descriptors:
            artifact_path = self.root / descriptor["path"]
            if not artifact_path.is_file():
                raise B26DurabilityError(
                    f"cannot complete {stage}; artifact absent: {artifact_path}"
                )
            if sha256_file(artifact_path) != descriptor["sha256"]:
                raise B26DurabilityError(
                    f"cannot complete {stage}; artifact hash mismatch"
                )
        checksum_input = {
            "stage": stage,
            "binding": self.binding,
            "input_hashes": input_hashes,
            "output_hashes": {
                item["path"]: item["sha256"] for item in descriptors
            },
            "row_counts": row_counts,
            "candidate_ids": list(candidate_ids),
            "fold_ids": [int(value) for value in fold_ids],
        }
        record = {
            "schema": "b26-confirmation-2-stage-v1",
            "stage": stage,
            "status": "COMPLETED",
            "started_at": started_at,
            "completed_at": utc_now(),
            "input_hashes": input_hashes,
            "output_hashes": checksum_input["output_hashes"],
            "artifacts": descriptors,
            "row_counts": row_counts,
            "candidate_ids": checksum_input["candidate_ids"],
            "fold_ids": checksum_input["fold_ids"],
            "deterministic_checksum": sha256_bytes(
                canonical_json(checksum_input)
            ),
            "failure_reason": None,
        }
        atomic_write(path, canonical_json(record))
        self.verify_stage(stage)
        append_durable(
            self.journal_path,
            {
                "event": "STAGE_COMPLETED",
                "stage": stage,
                "completed_at": record["completed_at"],
                "stage_record_sha256": sha256_file(path),
                "deterministic_checksum": record["deterministic_checksum"],
            },
        )
        return record

    def fail(self, stage: str, error: BaseException) -> None:
        append_durable(
            self.journal_path,
            {
                "event": "STAGE_FAILED",
                "stage": stage,
                "failed_at": utc_now(),
                "failure_reason": f"{type(error).__name__}: {error}",
            },
        )

    def verify_stage(self, stage: str) -> dict:
        path = self.stage_path(stage)
        if not path.is_file():
            raise B26DurabilityError(f"stage is not complete: {stage}")
        record = json.loads(path.read_text(encoding="utf-8"))
        if record.get("stage") != stage or record.get("status") != "COMPLETED":
            raise B26DurabilityError(f"invalid stage record: {stage}")
        for artifact in record["artifacts"]:
            target = self.root / artifact["path"]
            if not target.is_file() or sha256_file(target) != artifact["sha256"]:
                raise B26DurabilityError(
                    f"completed stage artifact mismatch: {target}"
                )
        checksum_input = {
            "stage": stage,
            "binding": self.binding,
            "input_hashes": record["input_hashes"],
            "output_hashes": record["output_hashes"],
            "row_counts": record["row_counts"],
            "candidate_ids": record["candidate_ids"],
            "fold_ids": record["fold_ids"],
        }
        expected = sha256_bytes(canonical_json(checksum_input))
        if expected != record["deterministic_checksum"]:
            raise B26DurabilityError(
                f"stage deterministic checksum mismatch: {stage}"
            )
        return record

    def resume(self) -> list[str]:
        completed = self.completed_stages()
        append_durable(
            self.journal_path,
            {
                "event": "RESUME_VERIFIED",
                "resumed_at": utc_now(),
                "completed_stages": completed,
                **self.binding,
            },
        )
        return completed
