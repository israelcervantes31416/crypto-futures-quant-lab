"""Lineage y conciliación raw↔manifest↔normalized (DATA-009)."""
from __future__ import annotations

import json
from pathlib import Path

from .canonical import sha256_file, normalized_logical_hash, read_jsonl
from .rawstore import RawStore, MANIFEST_NAME


def reconcile(data_root: Path, venue: str | None = None) -> dict:
    store = RawStore(data_root)
    raw_manifests = store.iter_manifests(venue)
    raw_by_id = {m["snapshot_id"]: m for m in raw_manifests}
    errors: list[str] = []

    # raw: cada manifest concilia con su payload
    count, verrs = store.verify_all(venue)
    errors.extend(verrs)

    # archivos raw sin manifest
    raw_root = data_root / "raw"
    if raw_root.exists():
        for payload in raw_root.rglob("*"):
            if payload.is_file() and payload.name not in (MANIFEST_NAME,) and not payload.name.endswith(".part"):
                if not (payload.parent / MANIFEST_NAME).exists():
                    errors.append(f"raw payload without manifest: {payload}")

    # normalized: cada artefacto referencia snapshots existentes y sus hashes verifican
    normalized_manifests = []
    norm_root = data_root / "normalized"
    if norm_root.exists():
        for mpath in sorted(norm_root.rglob("*.manifest.json")):
            manifest = json.loads(mpath.read_text(encoding="utf-8"))
            if venue is not None and manifest["venue"] != venue:
                continue
            normalized_manifests.append(manifest)
            apath = Path(manifest["path"])
            if not apath.exists():
                errors.append(f"normalized artifact missing: {apath}")
                continue
            if sha256_file(apath) != manifest["artifact_byte_hash"]:
                errors.append(f"artifact_byte_hash mismatch: {apath}")
            records = read_jsonl(apath)
            if normalized_logical_hash(records) != manifest["normalized_logical_hash"]:
                errors.append(f"normalized_logical_hash mismatch: {apath}")
            if len(records) != manifest["record_count"]:
                errors.append(f"record_count mismatch: {apath}")
            for sid in manifest["source_snapshot_ids"]:
                if sid not in raw_by_id:
                    errors.append(f"normalized references unknown snapshot {sid}: {apath}")
            venues_in_records = {r["venue"] for r in records}
            if venues_in_records - {manifest["venue"]}:
                errors.append(f"venue mix inside artifact: {apath}")

    return {
        "raw_snapshots": count,
        "normalized_artifacts": len(normalized_manifests),
        "errors": errors,
        "ok": not errors,
    }
