"""Almacenamiento raw inmutable content-addressed con manifests por snapshot.

Propiedades (DATA-004): escritura atómica temp+rename; un snapshot jamás se
sobrescribe; reingesta idéntica es idempotente (mismo snapshot_id); una
revisión del proveedor crea snapshot nuevo con `parent_snapshot_id`; hash
verificado antes y después de mover.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from pathlib import Path

from .canonical import atomic_write_text, sha256_bytes, sha256_file
from .httpclient import ForbiddenRequestError, validate_public_url
from .pathsafe import relative_posix, safe_join, safe_segment
from .timeutil import iso_utc

MANIFEST_NAME = "snapshot_manifest.json"


class SnapshotConflictError(RuntimeError):
    """Mismo snapshot_id con bytes distintos: corrupción o colisión — nunca sobrescribir."""


@dataclass(frozen=True)
class SnapshotRef:
    snapshot_id: str
    venue: str
    dataset_type: str
    symbol: str
    payload_path: str
    manifest_path: str
    source_byte_hash: str
    byte_size: int
    record_count: int | None


def _snapshot_id(venue: str, dataset_type: str, symbol: str, discriminator: str, byte_hash: str) -> str:
    return f"{venue}.{dataset_type}.{symbol}.{discriminator}.{byte_hash[:16]}"


class RawStore:
    def __init__(self, data_root: Path):
        self.data_root = data_root.resolve()
        self.raw_root = self.data_root / "raw"

    def snapshot_dir(self, venue: str, dataset_type: str, symbol: str, snapshot_id: str) -> Path:
        return safe_join(self.raw_root, venue, dataset_type, symbol, snapshot_id)

    def write_snapshot(self, *, venue: str, dataset_type: str, symbol: str,
                       discriminator: str, payload: bytes, payload_name: str,
                       source_url: str, request_params: dict, http_status: int,
                       retrieved_at_ms: int, run_id: str,
                       requested_start: int | None, requested_end: int | None,
                       actual_min_time: int | None, actual_max_time: int | None,
                       record_count: int | None, schema_version: str,
                       adapter_version: str, available_at_ms: int | None = None,
                       parent_snapshot_id: str | None = None,
                       warnings: list[str] | None = None,
                       license_class: str = "official-free-local-only",
                       extra: dict | None = None) -> SnapshotRef:
        byte_hash = sha256_bytes(payload)
        for value in (venue, dataset_type, symbol, discriminator, payload_name):
            safe_segment(value)
        validate_public_url(source_url)
        snapshot_id = _snapshot_id(venue, dataset_type, symbol, discriminator, byte_hash)
        sdir = self.snapshot_dir(venue, dataset_type, symbol, snapshot_id)
        payload_path = sdir / payload_name
        manifest_path = sdir / MANIFEST_NAME

        if manifest_path.exists():
            existing = json.loads(manifest_path.read_text(encoding="utf-8"))
            if existing["source_byte_hash"] != byte_hash:
                raise SnapshotConflictError(snapshot_id)
            errors = self.verify_snapshot(existing)
            if errors:
                raise SnapshotConflictError(
                    f"existing snapshot failed integrity verification: {'; '.join(errors)}")
            # idempotente: mismo contenido íntegro ya almacenado
            return self.ref_from_manifest(existing)

        sdir.mkdir(parents=True, exist_ok=True)
        if payload_path.exists():
            if sha256_file(payload_path) != byte_hash:
                raise SnapshotConflictError(f"orphan payload differs: {snapshot_id}")
        else:
            tmp = payload_path.with_name(payload_path.name + ".part")
            with open(tmp, "xb") as fh:
                fh.write(payload)
                fh.flush()
                import os
                os.fsync(fh.fileno())
            if sha256_file(tmp) != byte_hash:
                tmp.unlink(missing_ok=True)
                raise SnapshotConflictError(f"hash mismatch before publish: {snapshot_id}")
            tmp.replace(payload_path)
        if sha256_file(payload_path) != byte_hash:
            raise SnapshotConflictError(f"hash mismatch after publish: {snapshot_id}")

        manifest = {
            "schema": "g3.raw_snapshot_manifest.v1",
            "snapshot_id": snapshot_id,
            "run_id": run_id,
            "venue": venue,
            "dataset_type": dataset_type,
            "symbol": symbol,
            "discriminator": discriminator,
            "payload_name": payload_name,
            "source_url": source_url,
            "request_params": request_params,
            "http_status": http_status,
            "retrieved_at": retrieved_at_ms,
            "retrieved_at_iso": iso_utc(retrieved_at_ms),
            "available_at": available_at_ms,
            "requested_start": requested_start,
            "requested_end": requested_end,
            "actual_min_time": actual_min_time,
            "actual_max_time": actual_max_time,
            "byte_size": len(payload),
            "record_count": record_count,
            "source_byte_hash": byte_hash,
            "schema_version": schema_version,
            "adapter_version": adapter_version,
            "parent_snapshot_id": parent_snapshot_id,
            "warnings": warnings or [],
            "license_class": license_class,
            "extra": extra or {},
        }
        atomic_write_text(
            manifest_path,
            json.dumps(manifest, sort_keys=True, indent=1, ensure_ascii=True) + "\n",
            encoding="ascii",
        )
        return self.ref_from_manifest(manifest)

    def ref_from_manifest(self, manifest: dict) -> SnapshotRef:
        sdir = self.snapshot_dir(manifest["venue"], manifest["dataset_type"],
                                 manifest["symbol"], manifest["snapshot_id"])
        return SnapshotRef(
            snapshot_id=manifest["snapshot_id"], venue=manifest["venue"],
            dataset_type=manifest["dataset_type"], symbol=manifest["symbol"],
            payload_path=relative_posix(self.data_root, sdir / manifest["payload_name"]),
            manifest_path=relative_posix(self.data_root, sdir / MANIFEST_NAME),
            source_byte_hash=manifest["source_byte_hash"],
            byte_size=manifest["byte_size"], record_count=manifest.get("record_count"),
        )

    def iter_manifests(self, venue: str | None = None) -> list[dict]:
        if not self.raw_root.exists():
            return []
        out = []
        for mf in sorted(self.raw_root.rglob(MANIFEST_NAME)):
            data = json.loads(mf.read_text(encoding="utf-8"))
            if venue is None or data["venue"] == venue:
                out.append(data)
        return out

    def verify_snapshot(self, manifest: dict) -> list[str]:
        errors = []
        required = {
            "schema", "snapshot_id", "venue", "dataset_type", "symbol",
            "discriminator", "payload_name", "source_url", "request_params",
            "http_status", "retrieved_at", "byte_size", "source_byte_hash",
            "schema_version", "adapter_version", "warnings", "license_class",
        }
        missing = sorted(required - manifest.keys())
        if missing:
            return [f"snapshot manifest missing fields {missing}"]
        if manifest.get("schema") != "g3.raw_snapshot_manifest.v1":
            errors.append(f"snapshot schema mismatch: {manifest.get('snapshot_id')}")
        try:
            for field in ("venue", "dataset_type", "symbol", "discriminator", "payload_name"):
                safe_segment(str(manifest[field]))
            validate_public_url(str(manifest["source_url"]))
        except (ValueError, ForbiddenRequestError) as exc:
            errors.append(f"unsafe snapshot manifest {manifest.get('snapshot_id')}: {exc}")
            return errors
        byte_hash = manifest.get("source_byte_hash")
        if not isinstance(byte_hash, str) or len(byte_hash) != 64:
            errors.append(f"invalid source_byte_hash: {manifest.get('snapshot_id')}")
            return errors
        expected_id = _snapshot_id(
            manifest["venue"], manifest["dataset_type"], manifest["symbol"],
            manifest["discriminator"], byte_hash)
        if manifest["snapshot_id"] != expected_id:
            errors.append(f"snapshot_id mismatch: {manifest['snapshot_id']}")
        sdir = self.snapshot_dir(manifest["venue"], manifest["dataset_type"],
                                 manifest["symbol"], manifest["snapshot_id"])
        payload = sdir / manifest["payload_name"]
        if not payload.exists():
            return [f"missing payload: {payload}"]
        if payload.stat().st_size != manifest["byte_size"]:
            errors.append(f"byte_size mismatch: {manifest['snapshot_id']}")
        if sha256_file(payload) != manifest["source_byte_hash"]:
            errors.append(f"source_byte_hash mismatch: {manifest['snapshot_id']}")
        official = manifest.get("extra", {}).get("official_checksum_sha256")
        if official is not None and official != manifest["source_byte_hash"]:
            errors.append(f"official checksum mismatch: {manifest['snapshot_id']}")
        expected_files = {MANIFEST_NAME, manifest["payload_name"]}
        extras = sorted(p.name for p in sdir.iterdir() if p.is_file() and p.name not in expected_files)
        if extras:
            errors.append(f"unexpected files in snapshot {manifest['snapshot_id']}: {extras}")
        return errors

    def verify_all(self, venue: str | None = None) -> tuple[int, list[str]]:
        manifests = self.iter_manifests(venue)
        errors: list[str] = []
        for m in manifests:
            errors.extend(self.verify_snapshot(m))
        return len(manifests), errors


def snapshot_ref_dict(ref: SnapshotRef) -> dict:
    return asdict(ref)
