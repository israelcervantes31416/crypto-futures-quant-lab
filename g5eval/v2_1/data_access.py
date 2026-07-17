"""Read-only physical barrier for the single sealed v2.1 input bundle.

No executable in this module can read or reconstruct the monolithic G3 run.
The only accepted economic files are the exact warmup/development files in the
content-addressed bundle pinned by :mod:`g5eval.v2_1.protocol`.
"""
from __future__ import annotations

import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Iterator

from g5eval.errors import ProtocolViolation

from . import protocol
from .canonical import (atomic_write, canonical_bytes, logical_hash,
                        sha256_bytes)


class PartitionAccessDenied(ProtocolViolation):
    pass


@dataclass(frozen=True)
class AccessRecord:
    sequence: int
    operation: str
    relative_path: str
    decision: str
    reason: str
    previous_hash: str | None
    record_hash: str


class AccessRecorder:
    """Hash-chained access evidence persisted after every decision.

    Production gives each attempt a distinct local-only path.  Tests may omit
    the path and still exercise the identical chain logic in memory.
    """

    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self._records: list[AccessRecord] = []
        if path is not None and path.exists():
            raise ProtocolViolation("access log already exists for this attempt")

    def record(self, operation: str, relative_path: str,
               decision: str, reason: str) -> None:
        previous = self._records[-1].record_hash if self._records else None
        body = {
            "sequence": len(self._records), "operation": operation,
            "relative_path": relative_path, "decision": decision,
            "reason": reason, "previous_hash": previous,
        }
        record = AccessRecord(**body, record_hash=logical_hash(body))
        self._records.append(record)
        if self.path is not None:
            data = b"".join(canonical_bytes(item.__dict__)
                            for item in self._records)
            atomic_write(self.path, data)

    @property
    def records(self) -> tuple[AccessRecord, ...]:
        return tuple(self._records)

    @property
    def chain_hash(self) -> str | None:
        return self._records[-1].record_hash if self._records else None

    def as_json(self) -> list[dict]:
        return [record.__dict__ for record in self._records]


def _safe_relative(value: str) -> str:
    if "\\" in value:
        raise PartitionAccessDenied("only POSIX relative paths are accepted")
    path = PurePosixPath(value)
    if (path.is_absolute() or not path.parts or
            any(part in ("", ".", "..") for part in path.parts)):
        raise PartitionAccessDenied("unsafe relative path")
    return path.as_posix()


def _is_reparse(info: os.stat_result) -> bool:
    attributes = getattr(info, "st_file_attributes", 0)
    return (stat.S_ISLNK(info.st_mode) or
            bool(attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)))


def _identity(info: os.stat_result) -> tuple[int, int, int, int, int]:
    return (int(info.st_dev), int(info.st_ino), stat.S_IFMT(info.st_mode),
            int(info.st_size), int(info.st_mtime_ns))


def _assert_chain_regular(root: Path, rel: str,
                          recorder: AccessRecorder) -> tuple[Path, os.stat_result]:
    """Lexically walk every ancestor and reject reparse points before open."""
    absolute_root = Path(os.path.abspath(root))
    anchor = Path(absolute_root.anchor)
    current = anchor
    try:
        for component in absolute_root.parts[1:]:
            current /= component
            info = os.lstat(current)
            if _is_reparse(info):
                raise PartitionAccessDenied("sealed input root has a reparse ancestor")
        if not stat.S_ISDIR(os.lstat(absolute_root).st_mode):
            raise PartitionAccessDenied("sealed input root is not a directory")
        current = absolute_root
        for component in PurePosixPath(rel).parts:
            current /= component
            info = os.lstat(current)
            if _is_reparse(info):
                raise PartitionAccessDenied("symlink/junction input prohibited")
        final = os.lstat(current)
        if not stat.S_ISREG(final.st_mode):
            raise PartitionAccessDenied("input must be a regular file")
        return current, final
    except (OSError, PartitionAccessDenied) as exc:
        recorder.record("open", rel, "DENY", f"secure path check failed: {exc}")
        if isinstance(exc, PartitionAccessDenied):
            raise
        raise PartitionAccessDenied(f"input path unavailable: {rel}") from exc


def _read_regular_bytes(root: Path, rel: str, recorder: AccessRecorder) -> bytes:
    """Open by exact path and prove the same regular inode before/during/after.

    Exact content hashes remain the final authority.  The identity comparison
    closes the lstat/open replacement window without following a caller path.
    """
    path, before = _assert_chain_regular(root, rel, recorder)
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
        try:
            during = os.fstat(descriptor)
            if _identity(before) != _identity(during) or not stat.S_ISREG(during.st_mode):
                raise PartitionAccessDenied("input identity changed during open")
            chunks: list[bytes] = []
            while True:
                chunk = os.read(descriptor, 1024 * 1024)
                if not chunk:
                    break
                chunks.append(chunk)
        finally:
            os.close(descriptor)
        after = os.lstat(path)
        if _is_reparse(after) or _identity(before) != _identity(after):
            raise PartitionAccessDenied("input identity changed during read")
        return b"".join(chunks)
    except (OSError, PartitionAccessDenied) as exc:
        recorder.record("read", rel, "DENY", f"no-follow read failed: {exc}")
        if isinstance(exc, PartitionAccessDenied):
            raise
        raise PartitionAccessDenied(f"input read failed: {rel}") from exc


class PartitionAccessPolicy:
    """Immutable exact-file and point-in-time eligibility policy."""

    def __init__(self, manifest: dict) -> None:
        if manifest.get("schema_version") != "g5.v2_1.input_manifest.v1":
            raise ProtocolViolation("unexpected input manifest schema")
        if manifest.get("input_id") != protocol.SEALED_INPUT_ID:
            raise ProtocolViolation("unrecognized v2.1 input id")
        core = {key: value for key, value in manifest.items() if key != "input_id"}
        if logical_hash(core) != manifest["input_id"]:
            raise ProtocolViolation("input manifest content address mismatch")
        if manifest.get("g3_logical_summary_sha256") != protocol.G3_LOGICAL_SHA256:
            raise ProtocolViolation("input manifest does not bind closed G3")
        if manifest.get("split_manifest_logical_sha256") != protocol.SPLIT_LOGICAL_SHA256:
            raise ProtocolViolation("input manifest does not bind frozen split")
        if manifest.get("g3_run_manifest_sha256") != protocol.G3_RUN_MANIFEST_SHA256:
            raise ProtocolViolation("input manifest does not bind the closed G3 run")
        if manifest.get("partitions") != ["warmup", "development"]:
            raise ProtocolViolation("input manifest partitions are not frozen")
        if manifest.get("construction") != "unbuffered_exact_stop_at_frozen_last_development_event":
            raise ProtocolViolation("input construction provenance changed")
        if manifest.get("eligibility") != protocol.SEALED_ELIGIBILITY:
            raise ProtocolViolation("D-25 listing/delisting eligibility changed")
        expected_bounds = {
            name: {"start_ms_inclusive": bounds[0], "end_ms_exclusive": bounds[1]}
            for name, bounds in protocol.PARTITION_BOUNDS.items()
        }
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
            if rel in allowed or artifact.get("partition") != first:
                raise ProtocolViolation("duplicate artifact or partition/path mismatch")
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
        observed_pins = {
            rel: (item["sha256"], item["logical_sha256"], item["record_count"],
                  item["min_event_time"], item["max_event_time"])
            for rel, item in descriptors.items()
        }
        if observed_pins != protocol.PREFIX_PARTITION_PINS:
            raise ProtocolViolation("input prefixes do not match frozen pins")
        self._allowed = frozenset(allowed)
        self._hashes = hashes
        self._descriptors = descriptors
        self.input_id = manifest["input_id"]
        policy_core = {
            "schema_version": "g5.v2_1.partition_access_policy.v1",
            "input_id": self.input_id,
            "eligibility": manifest["eligibility"],
            "allowed_artifacts": [descriptors[rel] for rel in sorted(allowed)],
            "locked_prefixes": ["validation", "test"],
            "deny_operations": ["open", "list", "stat", "map", "read"],
        }
        self.policy_hash = logical_hash(policy_core)
        if self.policy_hash != protocol.SEALED_POLICY_LOGICAL_SHA256:
            raise ProtocolViolation("effective partition/eligibility policy changed")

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
        if operation != "open":
            recorder.record(operation, rel, "DENY", "operation is never caller-authorized")
            raise PartitionAccessDenied(f"filesystem operation prohibited: {operation}")
        if rel not in self._allowed:
            recorder.record(operation, rel, "DENY", "path absent from exact allowlist")
            raise PartitionAccessDenied(f"path outside physical allowlist: {rel}")
        recorder.record(operation, rel, "ALLOW", "exact sealed allowlist match")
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
        ids: set[str] = set()
        duration = 14_400_000 if interval == "4h" else 86_400_000
        for record in records:
            event_time = int(record.get("event_time", -1))
            available_time = int(record.get("available_time", -1))
            record_id = record.get("record_id")
            if (record.get("symbol") != symbol or available_time < event_time or
                    not isinstance(record_id, str) or
                    re.fullmatch(r"[0-9a-f]{32}", record_id) is None or
                    record_id in ids):
                raise ProtocolViolation("input causal identity mismatch")
            ids.add(record_id)
            if dataset == "bars":
                if (record.get("schema_version") != "g3.bars.v1" or
                        record.get("interval") != interval or
                        int(record.get("interval_end", -1)) != event_time or
                        int(record.get("interval_start", -1)) != event_time - duration or
                        int(record.get("source_close_time", -1)) != event_time - 1):
                    raise ProtocolViolation("bar interval identity mismatch")
            elif dataset == "funding_settlement":
                if (record.get("schema_version") != "g3.funding_settlement.v1" or
                        "funding_rate" not in record or
                        int(record.get("funding_time", -1)) != event_time):
                    raise ProtocolViolation("funding interval identity mismatch")
            else:
                raise ProtocolViolation("unsupported sealed dataset")
        if logical_hash(records) != descriptor["logical_sha256"]:
            raise ProtocolViolation("input logical prefix hash mismatch")


class PhysicalPartitionLoader:
    def __init__(self, input_root: Path, manifest: dict,
                 recorder: AccessRecorder | None = None) -> None:
        expected_root = Path(os.path.abspath(protocol.ROOT / protocol.SEALED_INPUT_ROOT_REL))
        if Path(os.path.abspath(input_root)) != expected_root:
            raise PartitionAccessDenied("loader root is not the single sealed input root")
        self.input_root = input_root
        self.policy = PartitionAccessPolicy(manifest)
        self.recorder = recorder or AccessRecorder()

    def records(self, relative_path: str) -> Iterator[dict]:
        rel, expected_hash = self.policy.authorize("open", relative_path, self.recorder)
        data = _read_regular_bytes(self.input_root, rel, self.recorder)
        if sha256_bytes(data) != expected_hash:
            self.recorder.record("read", rel, "DENY", "sealed byte hash mismatch")
            raise ProtocolViolation(f"input artifact hash mismatch: {rel}")
        try:
            records = [json.loads(raw) for raw in data.splitlines()]
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            self.recorder.record("read", rel, "DENY", "invalid canonical JSON")
            raise ProtocolViolation(f"invalid canonical input JSON: {rel}") from exc
        try:
            self.policy.validate_records(rel, records)
        except ProtocolViolation as exc:
            self.recorder.record("read", rel, "DENY", f"record validation failed: {exc}")
            raise
        self.recorder.record("read", rel, "ALLOW", "byte/logical/schema identity verified")
        yield from records

    def read_all(self, relative_path: str) -> tuple[dict, ...]:
        return tuple(self.records(relative_path))

    def forbidden_probe(self, operation: str, relative_path: str) -> None:
        self.policy.authorize(operation, relative_path, self.recorder)


def load_sealed_input_bundle(root: Path, recorder: AccessRecorder) -> tuple[Path, dict, str]:
    """Load the one fixed manifest/policy pair; no caller path is accepted."""
    manifest_data = _read_regular_bytes(root, protocol.SEALED_INPUT_MANIFEST_REL, recorder)
    if sha256_bytes(manifest_data) != protocol.SEALED_INPUT_MANIFEST_SHA256:
        recorder.record("read", protocol.SEALED_INPUT_MANIFEST_REL, "DENY",
                        "sealed manifest byte hash mismatch")
        raise ProtocolViolation("sealed input manifest byte hash mismatch")
    recorder.record("read", protocol.SEALED_INPUT_MANIFEST_REL, "ALLOW",
                    "fixed manifest byte hash verified")
    policy_data = _read_regular_bytes(root, protocol.SEALED_POLICY_REL, recorder)
    if sha256_bytes(policy_data) != protocol.SEALED_POLICY_BYTE_SHA256:
        recorder.record("read", protocol.SEALED_POLICY_REL, "DENY",
                        "sealed source policy byte hash mismatch")
        raise ProtocolViolation("sealed source policy byte hash mismatch")
    recorder.record("read", protocol.SEALED_POLICY_REL, "ALLOW",
                    "fixed source policy byte hash verified")
    try:
        manifest = json.loads(manifest_data)
        source_policy = json.loads(policy_data)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ProtocolViolation("sealed metadata is not canonical JSON") from exc
    policy = PartitionAccessPolicy(manifest)
    expected_source = {
        "schema_version": "g5.v2_1.partition_access_policy.v1",
        "input_id": manifest["input_id"],
        "allowed_artifacts": [item for item in sorted(
            manifest["artifacts"], key=lambda value: value["relative_path"])],
        "locked_prefixes": ["validation", "test"],
        "deny_operations": ["open", "list", "stat", "map", "read"],
    }
    source_core = {key: value for key, value in source_policy.items()
                   if key != "policy_sha256"}
    if (source_core != expected_source or
            logical_hash(source_core) != source_policy.get("policy_sha256")):
        raise ProtocolViolation("sealed source policy/manifest mismatch")
    return root / protocol.SEALED_INPUT_ROOT_REL, manifest, policy.policy_hash


def verify_input_bundle(root: Path = protocol.ROOT) -> str:
    recorder = AccessRecorder()
    input_root, manifest, policy_hash = load_sealed_input_bundle(root, recorder)
    loader = PhysicalPartitionLoader(input_root, manifest, recorder)
    for artifact in manifest["artifacts"]:
        loader.read_all(artifact["relative_path"])
    return policy_hash
