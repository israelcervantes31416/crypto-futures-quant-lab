"""Particiones 60/20/20 (D-28) materializadas solo con timestamps e índices.

La materialización no lee precios, retornos ni volúmenes: usa exclusivamente
la retícula temporal de cobertura (frozen §10: «se materializa desde cobertura
completa sin mirar retornos/eventos»). El acceso a validation/test falla
cerrado (PartitionLocked) y todo acceso queda en un log append-only con hash
encadenado.
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path

from g4sim.types import canonical_json_bytes, logical_hash

from . import protocol
from .errors import DataIntegrityError, PartitionLocked, ProtocolViolation

DAY_MS = protocol.DAY_MS


def first_midnight_at_or_after(ts_ms: int) -> int:
    """Primer 00:00 UTC no anterior a ts_ms (frozen §10)."""
    if ts_ms % DAY_MS == 0:
        return ts_ms
    return (ts_ms // DAY_MS + 1) * DAY_MS


@dataclass(frozen=True)
class Partition:
    name: str
    start_ms: int   # inclusivo, sobre event_time
    end_ms: int     # exclusivo, sobre event_time

    def contains(self, event_time: int) -> bool:
        return self.start_ms <= event_time < self.end_ms


def materialize_partitions(coverage_start_ms: int, cutoff_ms: int) -> dict[str, Partition]:
    """Warm-up de 90 días + 60/20/20 cronológico con fronteras a 00:00 UTC.

    coverage_start_ms: interval_start de la primera barra 4h común.
    cutoff_ms: data_cutoff_utc (último interval_end 4h completamente cerrado).
    """
    if coverage_start_ms % protocol.BAR_4H_MS != 0:
        raise DataIntegrityError("coverage start is not aligned to the 4h grid")
    if cutoff_ms <= coverage_start_ms:
        raise DataIntegrityError("cutoff precedes coverage start")
    warmup_start = coverage_start_ms
    warmup_end = coverage_start_ms + protocol.WARMUP_DAYS * DAY_MS
    if warmup_end >= cutoff_ms:
        raise DataIntegrityError("coverage shorter than the common warm-up")
    span = cutoff_ms - warmup_end
    dev_fraction, val_fraction, _ = protocol.SPLIT_FRACTIONS
    dev_target = warmup_end + int(span * dev_fraction)
    val_target = warmup_end + int(span * (dev_fraction + val_fraction))
    dev_end = first_midnight_at_or_after(dev_target)
    val_end = first_midnight_at_or_after(val_target)
    test_end = cutoff_ms + 1   # incluye la barra cuyo event_time == cutoff
    if not warmup_end < dev_end < val_end < test_end:
        raise DataIntegrityError("partition boundaries are not strictly ordered")
    return {
        "warmup": Partition("warmup", warmup_start, warmup_end),
        "development": Partition("development", warmup_end, dev_end),
        "validation": Partition("validation", dev_end, val_end),
        "test": Partition("test", val_end, test_end),
    }


def timestamp_sequence_hash(event_times: tuple[int, ...], record_ids: tuple[str, ...]) -> str:
    """Hash de identidad de una partición usando SOLO timestamps y record_ids."""
    if len(event_times) != len(record_ids):
        raise DataIntegrityError("timestamps/record_ids length mismatch")
    hasher = hashlib.sha256()
    for ts, rid in zip(event_times, record_ids):
        hasher.update(f"{ts}:{rid}\n".encode("ascii"))
    return hasher.hexdigest()


def build_split_manifest(*, partitions: dict[str, Partition],
                         per_partition_index: dict[str, dict[str, dict]],
                         g3_run_id: str, g3_logical_hash: str,
                         cutoff_ms: int, coverage_start_ms: int) -> dict:
    """Split manifest determinista (sin precios): límites, filas y hashes."""
    body: dict = {
        "schema_version": "g5.split_manifest.v1",
        "protocol_id": protocol.PROTOCOL_ID,
        "protocol_version": protocol.PROTOCOL_VERSION,
        "generated_from": "timestamps_and_indices_only",
        "g3_run_id": g3_run_id,
        "g3_logical_summary_hash": g3_logical_hash,
        "coverage_start_ms": coverage_start_ms,
        "data_cutoff_ms": cutoff_ms,
        "warmup_days": protocol.WARMUP_DAYS,
        "split_fractions": [str(f) for f in protocol.SPLIT_FRACTIONS],
        "boundary_rule": "first 00:00 UTC not before percentile (frozen §10)",
        "allowed_partitions_g5": list(protocol.G5_ALLOWED_PARTITIONS),
        "locked_partitions_g5": list(protocol.G5_LOCKED_PARTITIONS),
        "accessible_fields": ["event_time", "interval_start", "interval_end",
                              "available_time", "record_id"],
        "partitions": {},
    }
    for name, part in sorted(partitions.items()):
        body["partitions"][name] = {
            "start_ms_inclusive": part.start_ms,
            "end_ms_exclusive": part.end_ms,
            "datasets": per_partition_index.get(name, {}),
        }
    body["split_manifest_hash"] = logical_hash(body)
    return body


class AccessLog:
    """Log append-only de accesos a particiones, con hash encadenado."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _last_hash(self) -> str | None:
        if not self.path.exists():
            return None
        last = None
        with self.path.open("rb") as stream:
            for line in stream:
                if line.strip():
                    last = json.loads(line)
        return None if last is None else last["record_hash"]

    def append(self, *, ts_utc: str, process: str, trial_id: str, dataset: str,
               partition: str, symbol: str, fields: tuple[str, ...],
               time_range: tuple[int, int], purpose: str, result: str) -> dict:
        body = {
            "ts_utc": ts_utc, "process": process, "trial_id": trial_id,
            "dataset": dataset, "partition": partition, "symbol": symbol,
            "fields": list(fields), "time_range": list(time_range),
            "purpose": purpose, "result": result,
            "previous_hash": self._last_hash(),
        }
        body["record_hash"] = logical_hash(body)
        with self.path.open("ab") as stream:
            stream.write(canonical_json_bytes(body))
            stream.flush()
            os.fsync(stream.fileno())
        return body

    def verify(self) -> int:
        previous = None
        count = 0
        if not self.path.exists():
            return 0
        for line in self.path.read_bytes().splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            expected = dict(record)
            expected.pop("record_hash")
            if record["previous_hash"] != previous:
                raise DataIntegrityError("access log chain broken")
            if logical_hash(expected) != record["record_hash"]:
                raise DataIntegrityError("access log edited")
            previous = record["record_hash"]
            count += 1
        return count


class PartitionGuard:
    """Barrera técnica fail-closed sobre las particiones preinscritas."""

    def __init__(self, partitions: dict[str, Partition], access_log: AccessLog,
                 *, allowed: tuple[str, ...] = protocol.G5_ALLOWED_PARTITIONS,
                 trial_id: str = "unreserved", clock_utc=None) -> None:
        unknown = set(allowed) - set(partitions)
        if unknown:
            raise ProtocolViolation(f"unknown allowed partitions: {sorted(unknown)}")
        self.partitions = partitions
        self.allowed = tuple(allowed)
        self.log = access_log
        self.trial_id = trial_id
        self._clock = clock_utc or (lambda: "1970-01-01T00:00:00Z")

    def authorize(self, *, partition: str, dataset: str, symbol: str,
                  fields: tuple[str, ...], purpose: str) -> Partition:
        if partition not in self.partitions:
            raise PartitionLocked(f"unknown partition: {partition}")
        part = self.partitions[partition]
        result = "GRANTED" if partition in self.allowed else "DENIED_FAILED_CLOSED"
        self.log.append(ts_utc=self._clock(), process="g5eval", trial_id=self.trial_id,
                        dataset=dataset, partition=partition, symbol=symbol,
                        fields=fields, time_range=(part.start_ms, part.end_ms),
                        purpose=purpose, result=result)
        if result != "GRANTED":
            raise PartitionLocked(
                f"partition '{partition}' is locked for G5 (test_final_locked); "
                "access denied FAILED_CLOSED and recorded")
        return part

    def assert_within_allowed(self, event_time: int) -> None:
        for name in self.allowed:
            if self.partitions[name].contains(event_time):
                return
        raise PartitionLocked(
            f"event_time {event_time} falls outside the partitions allowed for G5")
