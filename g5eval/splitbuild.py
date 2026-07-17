"""Materialización real del split 60/20/20 usando SOLO timestamps e índices.

Lee únicamente (event_time, record_id) de los artefactos normalizados 4h/1d
(sin exponer precios, retornos ni volúmenes), materializa las particiones del
frozen §10 y escribe el split manifest canónico versionable en
docs/gates/g5/pretrial/G5_SPLIT_MANIFEST.json. Idempotente: si ya existe con
los mismos bytes, no lo reescribe; si difiere, falla cerrado.
"""
from __future__ import annotations

import json
from pathlib import Path

from g4sim.types import canonical_json_bytes

from . import protocol
from .dataio import G3DataReader
from .errors import DataIntegrityError
from .partitions import build_split_manifest, materialize_partitions, timestamp_sequence_hash

MANIFEST_REL = "docs/gates/g5/pretrial/G5_SPLIT_MANIFEST.json"


def build_and_write_split_manifest(root: Path, *, data_root: Path | None = None,
                                   config_path: Path | None = None) -> dict:
    config = json.loads((config_path or root / "configs/g5/g5_evaluation_config.json")
                        .read_text(encoding="utf-8"))
    identity = config["g3_identity"]
    reader = G3DataReader((data_root or root / "data"),
                          cutoff_ms=int(identity["data_cutoff_ms"]),
                          expected_artifacts=config.get("expected_artifacts"))
    coverage_start = int(config["coverage_start_ms"])
    cutoff = int(identity["data_cutoff_ms"])
    partitions = materialize_partitions(coverage_start, cutoff)
    per_partition: dict[str, dict[str, dict]] = {name: {} for name in partitions}
    for symbol in config["universe"]:
        for interval in (protocol.PRIMARY_INTERVAL, protocol.CONTROL_INTERVAL):
            index = reader.timestamp_index(symbol, interval)
            for name, part in partitions.items():
                rows = [(ts, rid) for ts, rid in index if part.contains(ts)]
                per_partition[name][f"bars.{symbol}.{interval}"] = {
                    "row_count": len(rows),
                    "first_event_time": rows[0][0] if rows else None,
                    "last_event_time": rows[-1][0] if rows else None,
                    "timestamp_sequence_sha256": timestamp_sequence_hash(
                        tuple(ts for ts, _ in rows),
                        tuple(rid for _, rid in rows)) if rows else None,
                }
    manifest = build_split_manifest(
        partitions=partitions, per_partition_index=per_partition,
        g3_run_id=identity["run_id"],
        g3_logical_hash=identity["logical_summary_hash"],
        cutoff_ms=cutoff, coverage_start_ms=coverage_start)
    target = root / MANIFEST_REL
    payload = canonical_json_bytes(manifest)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        if target.read_bytes() != payload:
            raise DataIntegrityError(
                "split manifest exists with different bytes; refusing to overwrite")
    else:
        target.write_bytes(payload)
    return manifest
