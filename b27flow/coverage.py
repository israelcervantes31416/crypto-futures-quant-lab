"""Durable coverage audit of the public collector.

The existing B26 test asserts that the subscription URL mentions every stream.
That is not the same claim as "the stream is in the durable record", and the
difference is exactly what this module measures: it reads the segments the
collector actually wrote and reports which streams are present, whether both
clocks are recorded, whether sequence numbers arrive, and how gaps and resyncs
were handled.

Read-only. It opens no socket and never writes into the collector root.
"""

from __future__ import annotations

import gzip
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from .contracts import OPTIONAL_STREAMS, REQUIRED_STREAMS
from .reader import KIND_BY_EVENT_TYPE

#: Frequency class per stream, for the capability matrix.
FREQUENCY_CLASS = {
    "aggTrade": "per trade (websocket)",
    "bookTicker": "per best-quote change (websocket)",
    "depthUpdate": "100 ms partial book, 20 levels (websocket)",
    "forceOrder": "per liquidation (websocket)",
    "markPriceUpdate": "1 s (websocket)",
    "openInterest": "REST poll",
    "premiumIndexRest": "REST poll",
}
CAUSAL_USE = {
    "aggTrade": "signed aggressive flow, order-flow imbalance, pressure-to-capacity",
    "bookTicker": "mid, relative spread, volatility state, execution references",
    "depthUpdate": "depth imbalance, capacity denominator, sequence integrity",
    "forceOrder": "liquidation intensity",
    "markPriceUpdate": "streaming funding/mark state",
    "openInterest": "open-interest change",
    "premiumIndexRest": "funding state",
}


@dataclass
class StreamCoverage:
    event_type: str
    rows: int = 0
    with_exchange_time: int = 0
    with_receive_time: int = 0
    with_sequence: int = 0
    symbols: set[str] = field(default_factory=set)
    sources: set[str] = field(default_factory=set)
    first_exchange_time_ms: int | None = None
    last_exchange_time_ms: int | None = None

    def observe(self, row: dict) -> None:
        self.rows += 1
        exchange_time = row.get("exchange_time_ms")
        if exchange_time is not None:
            self.with_exchange_time += 1
            value = int(exchange_time)
            if self.first_exchange_time_ms is None or value < self.first_exchange_time_ms:
                self.first_exchange_time_ms = value
            if self.last_exchange_time_ms is None or value > self.last_exchange_time_ms:
                self.last_exchange_time_ms = value
        if row.get("receive_time_ns") is not None:
            self.with_receive_time += 1
        sequence = row.get("sequence") or {}
        if sequence.get("final") is not None:
            self.with_sequence += 1
        if row.get("symbol"):
            self.symbols.add(str(row["symbol"]).upper())
        if row.get("source"):
            self.sources.add(str(row["source"]))

    def as_dict(self) -> dict:
        return {
            "event_type": self.event_type,
            "rows": self.rows,
            "with_exchange_time": self.with_exchange_time,
            "with_receive_time": self.with_receive_time,
            "with_sequence": self.with_sequence,
            "symbols": sorted(self.symbols),
            "sources": sorted(self.sources),
            "first_exchange_time_ms": self.first_exchange_time_ms,
            "last_exchange_time_ms": self.last_exchange_time_ms,
            "frequency_class": FREQUENCY_CLASS.get(self.event_type, "unknown"),
            "causal_use": CAUSAL_USE.get(self.event_type, "unassigned"),
        }


def _iter_segment_rows(path: Path, limit: int | None) -> Iterable[dict]:
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        for index, line in enumerate(handle):
            if limit is not None and index >= limit:
                return
            line = line.strip()
            if line:
                yield json.loads(line)


def audit_segments(
    segment_paths: Iterable[Path], *, rows_per_segment: int | None = None
) -> dict:
    """Coverage of a set of segments, without loading them entirely into memory."""
    coverage: dict[str, StreamCoverage] = {}
    segments_read = []
    for path in segment_paths:
        path = Path(path)
        segments_read.append(path.name)
        for row in _iter_segment_rows(path, rows_per_segment):
            event_type = str((row.get("payload") or {}).get("e") or "")
            if not event_type:
                stream = str(row.get("stream", ""))
                event_type = stream.split("@", 1)[-1]
            coverage.setdefault(event_type, StreamCoverage(event_type=event_type)).observe(row)
    return {
        "segments_read": segments_read,
        "streams": {key: value.as_dict() for key, value in sorted(coverage.items())},
    }


def read_operational_logs(root: Path) -> dict:
    """Counts from the collector's own durable operational records."""
    root = Path(root)
    summary: dict[str, object] = {}
    for name in ("gaps.jsonl", "resync.jsonl", "disconnects.jsonl", "recovery.jsonl"):
        path = root / name
        if not path.is_file():
            summary[name] = {"present": False}
            continue
        types: dict[str, int] = {}
        lines = 0
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                lines += 1
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                key = str(row.get("type") or row.get("classification") or "unknown")
                types[key] = types.get(key, 0) + 1
        summary[name] = {"present": True, "records": lines, "types": types}
    quality = root / "quality-current.json"
    if quality.is_file():
        summary["quality_current"] = json.loads(quality.read_text(encoding="utf-8"))
    manifest = root / "manifest.jsonl"
    if manifest.is_file():
        rows = [
            json.loads(line)
            for line in manifest.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        summary["manifest"] = {
            "segments": len(rows),
            "hashed_segments": len([row for row in rows if row.get("sha256")]),
            "schemas": sorted({str(row.get("schema")) for row in rows}),
        }
    return summary


def capability_matrix(segment_audit: dict, operational: dict) -> dict:
    """The binding matrix: one row per stream B27 declares an interest in."""
    observed = segment_audit["streams"]
    rows = []
    for label, event_type in sorted({**REQUIRED_STREAMS, **OPTIONAL_STREAMS}.items()):
        entry = observed.get(event_type)
        present = bool(entry and entry["rows"] > 0)
        rows.append(
            {
                "stream": label,
                "event_type": event_type,
                "required_by_b27": label in REQUIRED_STREAMS,
                "present": present,
                "rows_observed": entry["rows"] if entry else 0,
                "source": entry["sources"] if entry else [],
                "frequency": FREQUENCY_CLASS.get(event_type, "unknown"),
                "exchange_timestamp": bool(entry and entry["with_exchange_time"] == entry["rows"]),
                "receive_timestamp": bool(entry and entry["with_receive_time"] == entry["rows"]),
                "sequence_numbers": bool(entry and entry["with_sequence"] > 0),
                "causal_use": CAUSAL_USE.get(event_type, "unassigned"),
                "quality_verdict": (
                    "USABLE"
                    if present
                    else ("BLOCKING_ABSENT" if label in REQUIRED_STREAMS else "OPTIONAL_ABSENT")
                ),
            }
        )
    missing_required = [row["stream"] for row in rows if row["required_by_b27"] and not row["present"]]
    return {
        "schema": "b27-collector-capability-matrix-v1",
        "rows": rows,
        "missing_required_streams": missing_required,
        "coverage_gate": "PASS" if not missing_required else "FAIL",
        "gap_handling": {
            "depth_sequence_tracking": True,
            "gap_log": operational.get("gaps.jsonl"),
            "resync_log": operational.get("resync.jsonl"),
            "disconnect_log": operational.get("disconnects.jsonl"),
            "recovery_log": operational.get("recovery.jsonl"),
        },
        "clock_drift_measurement": {
            "rest_path_allowlisted": "/fapi/v1/time",
            "observed_in_durable_record": False,
            "verdict": "ABSENT",
        },
        "manifest": operational.get("manifest"),
        "quality_current": operational.get("quality_current"),
        "segments_read": segment_audit["segments_read"],
    }


def coverage_gate(matrix: dict) -> tuple[bool, list[str]]:
    """True when every stream B27 requires is present in the durable record."""
    missing = list(matrix.get("missing_required_streams", []))
    return (not missing, missing)


def known_kinds() -> dict[str, str]:
    return dict(KIND_BY_EVENT_TYPE)
