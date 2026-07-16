"""Physical warmup/development barrier and content-addressed input builder.

The selection loader never accepts a caller-supplied partition set.  Its exact
file allowlist is derived from a verified input manifest, and authorization is
checked lexically before any filesystem operation (open/list/stat/map/read).
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Iterable, Iterator

from g5eval.errors import ProtocolViolation

from . import protocol
from .canonical import (atomic_write_json, canonical_bytes, logical_hash,
                        sha256_bytes, sha256_file)


class PartitionAccessDenied(ProtocolViolation):
    pass


@dataclass(frozen=True)
class AccessRecord:
    sequence: int
    operation: str
    relative_path: str
    decision: str
    reason: str


class AccessRecorder:
    def __init__(self) -> None:
        self._records: list[AccessRecord] = []

    def record(self, operation: str, relative_path: str,
               decision: str, reason: str) -> None:
        self._records.append(AccessRecord(len(self._records), operation,
                                          relative_path, decision, reason))

    @property
    def records(self) -> tuple[AccessRecord, ...]:
        return tuple(self._records)

    def as_json(self) -> list[dict]:
        return [record.__dict__ for record in self._records]


def _safe_relative(value: str) -> str:
    if "\\" in value:
        raise PartitionAccessDenied("only POSIX relative paths are accepted")
    path = PurePosixPath(value)
    if path.is_absolute() or not path.parts or any(part in ("", ".", "..")
                                                   for part in path.parts):
        raise PartitionAccessDenied("unsafe relative path")
    return path.as_posix()


class PartitionAccessPolicy:
    """Immutable exact-file policy generated from an input manifest."""

    def __init__(self, manifest: dict) -> None:
        if manifest.get("schema_version") != "g5.v2_1.input_manifest.v1":
            raise ProtocolViolation("unexpected input manifest schema")
        if manifest.get("g3_logical_summary_sha256") != protocol.G3_LOGICAL_SHA256:
            raise ProtocolViolation("input manifest does not bind closed G3")
        if manifest.get("split_manifest_logical_sha256") != protocol.SPLIT_LOGICAL_SHA256:
            raise ProtocolViolation("input manifest does not bind frozen split")
        if manifest.get("partitions") != ["warmup", "development"]:
            raise ProtocolViolation("input manifest partitions are not frozen")
        allowed: set[str] = set()
        hashes: dict[str, str] = {}
        for artifact in manifest.get("artifacts", []):
            rel = _safe_relative(artifact["relative_path"])
            first = PurePosixPath(rel).parts[0]
            if first not in {"warmup", "development"}:
                raise ProtocolViolation("artifact outside warmup/development")
            if any(part in {"validation", "test"} for part in PurePosixPath(rel).parts):
                raise ProtocolViolation("locked partition appears in allowlist")
            if rel in allowed:
                raise ProtocolViolation("duplicate artifact path")
            allowed.add(rel)
            hashes[rel] = artifact["sha256"]
        if not allowed:
            raise ProtocolViolation("empty physical partition allowlist")
        self._allowed = frozenset(allowed)
        self._hashes = hashes
        self.input_id = manifest["input_id"]
        self.policy_hash = logical_hash({
            "input_id": self.input_id,
            "allowed_paths": sorted(self._allowed),
            "locked_prefixes": ["validation", "test"],
            "deny_operations": ["open", "list", "stat", "map", "read"],
        })

    @property
    def allowed_paths(self) -> frozenset[str]:
        return self._allowed

    def authorize(self, operation: str, relative_path: str,
                  recorder: AccessRecorder) -> tuple[str, str]:
        try:
            rel = _safe_relative(relative_path)
        except PartitionAccessDenied as exc:
            recorder.record(operation, relative_path, "DENY", str(exc))
            raise
        if operation not in {"open", "read"}:
            recorder.record(operation, rel, "DENY", "operation is never authorized")
            raise PartitionAccessDenied(f"filesystem operation prohibited: {operation}")
        if rel not in self._allowed:
            recorder.record(operation, rel, "DENY", "path absent from exact allowlist")
            raise PartitionAccessDenied(f"path outside physical allowlist: {rel}")
        recorder.record(operation, rel, "ALLOW", "exact manifest allowlist match")
        return rel, self._hashes[rel]


class PhysicalPartitionLoader:
    def __init__(self, input_root: Path, manifest: dict,
                 recorder: AccessRecorder | None = None) -> None:
        self.input_root = input_root
        self.policy = PartitionAccessPolicy(manifest)
        self.recorder = recorder or AccessRecorder()

    def records(self, relative_path: str) -> Iterator[dict]:
        rel, expected_hash = self.policy.authorize("open", relative_path,
                                                   self.recorder)
        path = self.input_root.joinpath(*PurePosixPath(rel).parts)
        with path.open("rb") as handle:
            data = handle.read()
        if sha256_bytes(data) != expected_hash:
            raise ProtocolViolation(f"input artifact hash mismatch: {rel}")
        try:
            for raw in data.splitlines():
                yield json.loads(raw)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ProtocolViolation(f"invalid canonical input JSON: {rel}") from exc

    def read_all(self, relative_path: str) -> tuple[dict, ...]:
        return tuple(self.records(relative_path))

    def forbidden_probe(self, operation: str, relative_path: str) -> None:
        """Testable deny path; authorization occurs before any filesystem call."""
        self.policy.authorize(operation, relative_path, self.recorder)


def _source_path(data_root: Path, dataset: str, symbol: str,
                 interval: str | None) -> Path:
    if dataset == "bars":
        name = f"{symbol}.{interval}.bars.jsonl"
        return data_root / "normalized/binance_usdm/bars" / symbol / name
    if dataset == "funding_settlement":
        name = f"{symbol}.na.funding_settlement.jsonl"
        return data_root / "normalized/binance_usdm/funding_settlement" / symbol / name
    raise ProtocolViolation(f"unsupported input dataset: {dataset}")


def _partition_for(event_time: int, split: dict) -> str | None:
    warmup = split["partitions"]["warmup"]
    development = split["partitions"]["development"]
    if warmup["start_ms_inclusive"] <= event_time < warmup["end_ms_exclusive"]:
        return "warmup"
    if development["start_ms_inclusive"] <= event_time < development["end_ms_exclusive"]:
        return "development"
    return None


def _stream_prefix(source: Path, split: dict) -> Iterable[tuple[str, bytes, dict]]:
    """Read only the chronological prefix through development, never later rows."""
    development_end = split["partitions"]["development"]["end_ms_exclusive"]
    previous = -1
    with source.open("rb") as handle:
        for raw in handle:
            record = json.loads(raw)
            event_time = int(record["event_time"])
            if event_time < previous:
                raise ProtocolViolation(f"out-of-order G3 source: {source}")
            previous = event_time
            if event_time >= development_end:
                break
            partition = _partition_for(event_time, split)
            if partition is not None:
                yield partition, canonical_bytes(record), record


def build_partition_inputs(root: Path, output_parent: Path) -> tuple[Path, dict, dict]:
    """Materialize a segregated local-only prefix for the later trial.

    This is a non-economic data preparation step.  It does not calculate
    signals, returns, metrics, or P&L, and stops before the first validation row.
    """
    protocol.verify_protected_lineage(root)
    split = protocol.load_json(protocol.SPLIT_REL, root)
    data_root = root / "data"
    output_parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".v2_1-input-", dir=output_parent))
    descriptors: list[dict] = []
    handles: dict[str, object] = {}
    counters: dict[str, int] = {}
    min_times: dict[str, int] = {}
    max_times: dict[str, int] = {}
    try:
        sources: list[tuple[str, str, str | None]] = []
        for symbol in protocol.SYMBOLS:
            for interval in protocol.INTERVALS:
                sources.append(("bars", symbol, interval))
            sources.append(("funding_settlement", symbol, None))
        for dataset, symbol, interval in sources:
            source = _source_path(data_root, dataset, symbol, interval)
            source_manifest = source.with_suffix(".manifest.json")
            source_meta = json.loads(source_manifest.read_text(encoding="ascii"))
            if sha256_file(source) != source_meta["artifact_byte_hash"]:
                raise ProtocolViolation(f"G3 source byte hash mismatch: {source}")
            for partition, raw, record in _stream_prefix(source, split):
                suffix = f"{dataset}.{symbol}.{interval or 'na'}.jsonl"
                rel = f"{partition}/{suffix}"
                target = stage.joinpath(*PurePosixPath(rel).parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                if rel not in handles:
                    handles[rel] = target.open("wb")
                    counters[rel] = 0
                handle = handles[rel]
                handle.write(raw)  # type: ignore[attr-defined]
                counters[rel] += 1
                event_time = int(record["event_time"])
                min_times[rel] = min(min_times.get(rel, event_time), event_time)
                max_times[rel] = max(max_times.get(rel, event_time), event_time)
        for handle in handles.values():
            handle.flush()  # type: ignore[attr-defined]
            os.fsync(handle.fileno())  # type: ignore[attr-defined]
            handle.close()  # type: ignore[attr-defined]
        handles.clear()
        for rel in sorted(counters):
            path = stage.joinpath(*PurePosixPath(rel).parts)
            descriptors.append({
                "relative_path": rel,
                "sha256": sha256_file(path),
                "record_count": counters[rel],
                "min_event_time": min_times[rel],
                "max_event_time": max_times[rel],
            })
        core = {
            "schema_version": "g5.v2_1.input_manifest.v1",
            "g3_logical_summary_sha256": protocol.G3_LOGICAL_SHA256,
            "split_manifest_logical_sha256": protocol.SPLIT_LOGICAL_SHA256,
            "partitions": ["warmup", "development"],
            "artifacts": descriptors,
            "construction": "chronological_prefix_stops_before_validation",
        }
        input_id = logical_hash(core)
        manifest = {**core, "input_id": input_id}
        policy = {
            "schema_version": "g5.v2_1.partition_access_policy.v1",
            "input_id": input_id,
            "allowed_paths": [item["relative_path"] for item in descriptors],
            "locked_prefixes": ["validation", "test"],
            "deny_operations": ["open", "list", "stat", "map", "read"],
        }
        policy["policy_sha256"] = logical_hash(policy)
        atomic_write_json(stage / "input_manifest.json", manifest, overwrite=False)
        atomic_write_json(stage / "partition_access_policy.json", policy,
                          overwrite=False)
        final = output_parent / input_id
        if final.exists():
            existing = json.loads((final / "input_manifest.json").read_text("ascii"))
            if existing != manifest:
                raise FileExistsError("content-addressed input id collision")
            shutil.rmtree(stage)
            return final, manifest, policy
        os.replace(stage, final)
        return final, manifest, policy
    finally:
        for handle in handles.values():
            handle.close()  # type: ignore[attr-defined]
        if stage.exists():
            shutil.rmtree(stage)


def verify_input_bundle(input_root: Path, manifest: dict) -> str:
    policy = PartitionAccessPolicy(manifest)
    for artifact in manifest["artifacts"]:
        rel = artifact["relative_path"]
        if sha256_file(input_root.joinpath(*PurePosixPath(rel).parts)) != artifact["sha256"]:
            raise ProtocolViolation(f"partition input hash mismatch: {rel}")
    if logical_hash({key: value for key, value in manifest.items()
                     if key != "input_id"}) != manifest["input_id"]:
        raise ProtocolViolation("input manifest content address mismatch")
    return policy.policy_hash
