"""Artefactos append-only y manifest reproducible para corridas B8."""
from __future__ import annotations

import csv
import io
from pathlib import Path

from b2data import artifacts as art

from .journal import JsonlJournal, redact

REQUIRED_FILES = (
    "config.snapshot.json", "endpoint_allowlist.json", "input_reference.json",
    "health.jsonl", "market_events.jsonl", "bars_1m.csv", "bars_15m.csv",
    "decisions.csv", "orders.csv", "fills.csv", "positions.csv",
    "account_snapshots.jsonl", "reconciliation.jsonl", "run_summary.json",
    "run_manifest.json",
)
RUNTIME_FILES = frozenset({"checkpoint.json", "kill_switch.flag", "heartbeat.json"})
CSV_COLUMNS = {
    "bars_1m.csv": ["symbol", "bar_open_time_ms", "bar_close_time_ms", "open", "high", "low", "close", "volume", "source", "connection_generation", "payload_hash"],
    "bars_15m.csv": ["symbol", "bar_open_time_ms", "bar_close_time_ms", "open", "high", "low", "close", "volume", "source", "connection_generation", "payload_hash"],
    "decisions.csv": ["symbol", "decision_bar_open_ms", "target_exposure", "strategy_name", "economic_strategy", "reason_code"],
    "orders.csv": ["client_order_id", "symbol", "side", "state", "decision_bar_open_ms", "fill_bar_open_ms", "reason_code"],
    "fills.csv": ["fill_id", "client_order_id", "symbol", "fill_bar_open_ms", "fill_price", "from_exposure", "to_exposure", "reason_code"],
    "positions.csv": ["symbol", "exposure", "last_fill_bar_open_ms", "source"],
}


class B8ArtifactError(RuntimeError):
    pass


def _csv_bytes(rows: list[dict], columns: list[str]) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="raise", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        safe = redact(row)
        writer.writerow({column: safe.get(column, "") for column in columns})
    return stream.getvalue().encode("utf-8")


class B8RunWriter:
    def __init__(self, runs_root: Path, run_id: str) -> None:
        art.safe_segment(run_id)
        self.runs_root = Path(runs_root).resolve()
        self.run_id = run_id
        self.run_dir = self.runs_root / run_id
        self._csv_rows = {name: [] for name in CSV_COLUMNS}

    def prepare(self, *, config: dict, endpoint_allowlist: dict,
                input_reference: dict) -> Path:
        if self.run_dir.exists():
            raise B8ArtifactError(f"run already exists; overwrite prohibited: {self.run_id}")
        self.run_dir.mkdir(parents=True, exist_ok=False)
        # El config es un documento versionado y validado que contiene los
        # *nombres* de variables Demo, nunca sus valores. Debe preservarse exacto.
        art.atomic_create_bytes(
            self.path("config.snapshot.json"), art.canonical_json_bytes(config))
        self.write_json("endpoint_allowlist.json", endpoint_allowlist)
        self.write_json("input_reference.json", input_reference)
        for name in ("health.jsonl", "market_events.jsonl", "account_snapshots.jsonl", "reconciliation.jsonl"):
            art.atomic_create_bytes(self.run_dir / name, b"")
        return self.run_dir

    def path(self, name: str) -> Path:
        art.safe_segment(name)
        return self.run_dir / name

    def write_json(self, name: str, value) -> None:
        safe = redact(value)
        encoded = art.canonical_json_bytes(safe)
        if b"[REDACTED]" in encoded:
            raise B8ArtifactError(f"sensitive material rejected from {name}")
        art.atomic_create_bytes(self.path(name), encoded)

    def append_jsonl(self, name: str, record: dict) -> None:
        if name not in {"health.jsonl", "market_events.jsonl", "account_snapshots.jsonl", "reconciliation.jsonl"}:
            raise B8ArtifactError(f"unapproved JSONL artifact: {name}")
        JsonlJournal(self.path(name)).append(record)

    def append_csv(self, name: str, row: dict) -> None:
        if name not in CSV_COLUMNS:
            raise B8ArtifactError(f"unapproved CSV artifact: {name}")
        self._csv_rows[name].append(dict(row))

    def flush_csv(self) -> None:
        for name, columns in CSV_COLUMNS.items():
            path = self.path(name)
            data = _csv_bytes(self._csv_rows[name], columns)
            if path.exists():
                raise B8ArtifactError(f"CSV overwrite prohibited: {name}")
            art.atomic_create_bytes(path, data)

    def publish(self, summary: dict, *, manifest_extra: dict | None = None) -> dict:
        self.flush_csv()
        self.write_json("run_summary.json", summary)
        missing = [name for name in REQUIRED_FILES[:-1] if not self.path(name).is_file()]
        if missing:
            raise B8ArtifactError(f"required run artifacts missing: {missing}")
        entries = []
        content = {}
        for path in sorted(self.run_dir.iterdir()):
            if not path.is_file() or path.name in RUNTIME_FILES or path.name == "run_manifest.json":
                continue
            digest = art.sha256_file(path)
            entries.append({"relative_path": path.name, "byte_size": path.stat().st_size, "sha256": digest})
            content[path.name] = digest
        manifest = {
            "schema": "track-b-b8-realtime-run-manifest-v1",
            "state": summary.get("state", "UNKNOWN"),
            "run_id": self.run_id,
            "system_id": "B8-REALTIME-SHADOW-DEMO-V1",
            "artifacts": entries,
            "content_sha256": art.sha256_bytes(art.canonical_json_bytes(content)),
        }
        if manifest_extra:
            manifest.update(redact(manifest_extra))
        self.write_json("run_manifest.json", manifest)
        return manifest
