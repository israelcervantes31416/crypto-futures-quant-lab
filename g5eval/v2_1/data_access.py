"""Physical warmup/development barrier and content-addressed input builder.

The selection loader never accepts a caller-supplied partition set.  Its exact
file allowlist is derived from a verified input manifest, and authorization is
checked lexically before any filesystem operation (open/list/stat/map/read).
"""
from __future__ import annotations

import json
import os
import shutil
import stat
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
        if manifest.get("g3_run_manifest_sha256") != protocol.G3_RUN_MANIFEST_SHA256:
            raise ProtocolViolation("input manifest does not bind the closed G3 run")
        if manifest.get("partitions") != ["warmup", "development"]:
            raise ProtocolViolation("input manifest partitions are not frozen")
        expected_bounds = {name: {"start_ms_inclusive": bounds[0],
                                  "end_ms_exclusive": bounds[1]}
                           for name, bounds in protocol.PARTITION_BOUNDS.items()}
        if manifest.get("partition_bounds") != expected_bounds:
            raise ProtocolViolation("input manifest partition bounds changed")
        allowed: set[str] = set()
        hashes: dict[str, str] = {}
        descriptors: dict[str, dict] = {}
        for artifact in manifest.get("artifacts", []):
            rel = _safe_relative(artifact["relative_path"])
            first = PurePosixPath(rel).parts[0]
            if first not in {"warmup", "development"}:
                raise ProtocolViolation("artifact outside warmup/development")
            if any(part in {"validation", "test"} for part in PurePosixPath(rel).parts):
                raise ProtocolViolation("locked partition appears in allowlist")
            if rel in allowed:
                raise ProtocolViolation("duplicate artifact path")
            if artifact.get("partition") != first:
                raise ProtocolViolation("artifact partition/path mismatch")
            start, end = protocol.PARTITION_BOUNDS[first]
            minimum = int(artifact.get("min_event_time", -1))
            maximum = int(artifact.get("max_event_time", -1))
            if not (start <= minimum <= maximum < end):
                raise ProtocolViolation("artifact descriptor crosses a locked boundary")
            if int(artifact.get("record_count", 0)) <= 0:
                raise ProtocolViolation("empty artifact descriptor")
            allowed.add(rel)
            hashes[rel] = artifact["sha256"]
            descriptors[rel] = dict(artifact)
        if not allowed:
            raise ProtocolViolation("empty physical partition allowlist")
        observed_pins = {
            rel: (item["sha256"], item["logical_sha256"],
                  item["record_count"], item["min_event_time"],
                  item["max_event_time"])
            for rel, item in descriptors.items()
        }
        if observed_pins != protocol.PREFIX_PARTITION_PINS:
            raise ProtocolViolation("input prefixes do not match frozen G3-derived pins")
        self._allowed = frozenset(allowed)
        self._hashes = hashes
        self._descriptors = descriptors
        self.input_id = manifest["input_id"]
        self.policy_hash = logical_hash({
            "schema_version": "g5.v2_1.partition_access_policy.v1",
            "input_id": self.input_id,
            "allowed_artifacts": [self._descriptors[rel]
                                  for rel in sorted(self._allowed)],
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

    def validate_records(self, relative_path: str, records: list[dict]) -> None:
        descriptor = self._descriptors[relative_path]
        if len(records) != descriptor["record_count"]:
            raise ProtocolViolation("input record count mismatch")
        times = [int(record["event_time"]) for record in records]
        if times != sorted(times) or len(set(times)) != len(times):
            raise ProtocolViolation("input timestamps are not strictly ordered")
        if (min(times) != descriptor["min_event_time"] or
                max(times) != descriptor["max_event_time"]):
            raise ProtocolViolation("input timestamp bounds mismatch")
        start, end = protocol.PARTITION_BOUNDS[descriptor["partition"]]
        if any(not start <= value < end for value in times):
            raise ProtocolViolation("locked timestamp smuggled into allowed path")
        dataset = descriptor["dataset"]
        symbol = descriptor["symbol"]
        interval = descriptor.get("interval")
        for record in records:
            if record.get("symbol") != symbol:
                raise ProtocolViolation("input symbol mismatch")
            if dataset == "bars" and record.get("interval") != interval:
                raise ProtocolViolation("input interval mismatch")
            if dataset == "funding_settlement" and "funding_rate" not in record:
                raise ProtocolViolation("input funding schema mismatch")
        if logical_hash(records) != descriptor["logical_sha256"]:
            raise ProtocolViolation("input logical prefix hash mismatch")


def _secure_regular_path(root: Path, rel: str,
                         recorder: AccessRecorder) -> Path:
    """Reject every reparse point before opening any target bytes."""
    current = Path(os.path.abspath(root))
    for component in PurePosixPath(rel).parts:
        current = current / component
        try:
            info = os.lstat(current)
        except OSError as exc:
            recorder.record("open", rel, "DENY", f"lstat failed: {exc}")
            raise PartitionAccessDenied(f"input path unavailable: {rel}") from exc
        attributes = getattr(info, "st_file_attributes", 0)
        if (stat.S_ISLNK(info.st_mode) or
                attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)):
            recorder.record("open", rel, "DENY", "symlink/reparse point prohibited")
            raise PartitionAccessDenied("symlink/junction input prohibited")
    if not stat.S_ISREG(os.lstat(current).st_mode):
        recorder.record("open", rel, "DENY", "input is not a regular file")
        raise PartitionAccessDenied("input must be a regular file")
    return current


class PhysicalPartitionLoader:
    def __init__(self, input_root: Path, manifest: dict,
                 recorder: AccessRecorder | None = None) -> None:
        self.input_root = input_root
        self.policy = PartitionAccessPolicy(manifest)
        self.recorder = recorder or AccessRecorder()

    def records(self, relative_path: str) -> Iterator[dict]:
        rel, expected_hash = self.policy.authorize("open", relative_path,
                                                   self.recorder)
        path = _secure_regular_path(self.input_root, rel, self.recorder)
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(path, flags)
        with os.fdopen(descriptor, "rb") as handle:
            data = handle.read()
        if sha256_bytes(data) != expected_hash:
            raise ProtocolViolation(f"input artifact hash mismatch: {rel}")
        try:
            records = [json.loads(raw) for raw in data.splitlines()]
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ProtocolViolation(f"invalid canonical input JSON: {rel}") from exc
        self.policy.validate_records(rel, records)
        yield from records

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


def _stream_prefix(source: Path, split: dict,
                   source_key: str) -> Iterable[tuple[str, bytes, dict]]:
    """Stop on the frozen final-development timestamp without reading past it."""
    stop_event = protocol.PREFIX_LAST_EVENT[source_key]
    previous = -1
    reached_stop = False
    # buffering=0 is deliberate: the raw stream cannot prefetch a validation
    # row while returning the last development line.
    with source.open("rb", buffering=0) as handle:
        while True:
            raw = handle.readline()
            if not raw:
                break
            record = json.loads(raw)
            event_time = int(record["event_time"])
            if event_time < previous:
                raise ProtocolViolation(f"out-of-order G3 source: {source}")
            previous = event_time
            if event_time > stop_event:
                raise ProtocolViolation("G3 prefix stop timestamp was absent")
            partition = _partition_for(event_time, split)
            if partition is not None:
                yield partition, canonical_bytes(record), record
            if event_time == stop_event:
                reached_stop = True
                break
    if not reached_stop:
        raise ProtocolViolation("G3 source ended before frozen development stop")


def _verify_source_manifest(root: Path, source: Path, source_key: str) -> None:
    if sha256_file(root / protocol.G3_RUN_MANIFEST_REL) != protocol.G3_RUN_MANIFEST_SHA256:
        raise ProtocolViolation("closed G3 run manifest hash mismatch")
    source_manifest = source.with_suffix(".manifest.json")
    metadata = json.loads(source_manifest.read_text(encoding="ascii"))
    logical, count, byte_hash = protocol.G3_EXPECTED_ARTIFACTS[source_key]
    observed = (metadata.get("normalized_logical_hash"),
                metadata.get("record_count"), metadata.get("artifact_byte_hash"))
    if observed != (logical, count, byte_hash):
        raise ProtocolViolation(f"G3 source identity mismatch: {source_key}")


def _verify_listing_metadata(root: Path) -> None:
    for symbol in protocol.SYMBOLS:
        source = (root / "data/normalized/binance_usdm/listing_evidence" /
                  symbol / f"{symbol}.na.listing_evidence.jsonl")
        key = f"listing_evidence.{symbol}"
        _verify_source_manifest(root, source, key)
        if sha256_file(source) != protocol.G3_EXPECTED_ARTIFACTS[key][2]:
            raise ProtocolViolation(f"listing byte hash mismatch: {symbol}")
        rows = source.read_bytes().splitlines()
        if len(rows) != 1 or int(json.loads(rows[0])["event_time"]) != protocol.LISTING_TIME[symbol]:
            raise ProtocolViolation(f"listing timestamp mismatch: {symbol}")


def build_partition_inputs(root: Path, output_parent: Path) -> tuple[Path, dict, dict]:
    """Materialize a segregated local-only prefix for the later trial.

    This is a non-economic data preparation step.  It does not calculate
    signals, returns, metrics, or P&L, and stops before the first validation row.
    """
    protocol.verify_protected_lineage(root)
    split = protocol.load_json(protocol.SPLIT_REL, root)
    _verify_listing_metadata(root)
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
            source_key = f"{dataset}.{symbol}" + (f".{interval}" if interval else "")
            _verify_source_manifest(root, source, source_key)
            for partition, raw, record in _stream_prefix(source, split, source_key):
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
                "logical_sha256": logical_hash([
                    json.loads(raw) for raw in path.read_bytes().splitlines()]),
                "record_count": counters[rel],
                "min_event_time": min_times[rel],
                "max_event_time": max_times[rel],
                "partition": PurePosixPath(rel).parts[0],
                "dataset": PurePosixPath(rel).name.split(".", 1)[0],
                "symbol": PurePosixPath(rel).name.split(".")[1],
                "interval": (None if ".na.jsonl" in rel
                             else PurePosixPath(rel).name.split(".")[2]),
            })
        core = {
            "schema_version": "g5.v2_1.input_manifest.v1",
            "g3_logical_summary_sha256": protocol.G3_LOGICAL_SHA256,
            "g3_run_manifest_sha256": protocol.G3_RUN_MANIFEST_SHA256,
            "split_manifest_logical_sha256": protocol.SPLIT_LOGICAL_SHA256,
            "partitions": ["warmup", "development"],
            "partition_bounds": {
                name: {"start_ms_inclusive": bounds[0],
                       "end_ms_exclusive": bounds[1]}
                for name, bounds in protocol.PARTITION_BOUNDS.items()},
            "eligibility": {
                "listing_time": protocol.LISTING_TIME,
                "delisting_time": {symbol: None for symbol in protocol.SYMBOLS},
                "continuous_research_profile": True,
                "exact_exchange_specs_deferred_to": "G7",
            },
            "artifacts": descriptors,
            "construction": "unbuffered_exact_stop_at_frozen_last_development_event",
        }
        input_id = logical_hash(core)
        manifest = {**core, "input_id": input_id}
        policy = {
            "schema_version": "g5.v2_1.partition_access_policy.v1",
            "input_id": input_id,
            "allowed_artifacts": sorted(descriptors,
                                        key=lambda item: item["relative_path"]),
            "locked_prefixes": ["validation", "test"],
            "deny_operations": ["open", "list", "stat", "map", "read"],
        }
        policy["policy_sha256"] = logical_hash(policy)
        if PartitionAccessPolicy(manifest).policy_hash != policy["policy_sha256"]:
            raise ProtocolViolation("partition policy derivation mismatch")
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
    recorder = AccessRecorder()
    loader = PhysicalPartitionLoader(input_root, manifest, recorder)
    for artifact in manifest["artifacts"]:
        rel = artifact["relative_path"]
        loader.read_all(rel)
    if logical_hash({key: value for key, value in manifest.items()
                     if key != "input_id"}) != manifest["input_id"]:
        raise ProtocolViolation("input manifest content address mismatch")
    return policy.policy_hash
