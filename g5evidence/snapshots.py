"""Almacén de snapshots de evidencia: inmutable, hasheado, con provenance.

Layout local-only (ignorado por Git):
evidence_local/g5_point_in_time/raw/<blocker>/<slug>.<hash16>/payload.bin
                                             /snapshot_manifest.json
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from .errors import EvidenceError, SnapshotConflict
from .httpsafe import FetchResult

EVIDENCE_ROOT_REL = "evidence_local/g5_point_in_time"
_SLUG = re.compile(r"[^a-z0-9_-]+")

USEFUL_HEADERS = ("content-type", "content-length", "last-modified", "etag",
                  "date", "server")


def slugify(text: str, limit: int = 60) -> str:
    slug = _SLUG.sub("-", text.lower()).strip("-")
    return slug[:limit] or "snapshot"


def canonical_json_bytes(value) -> bytes:
    return (json.dumps(value, sort_keys=True, ensure_ascii=True,
                       separators=(",", ":"), allow_nan=False) + "\n").encode("ascii")


def _atomic_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".part")
    with temp.open("xb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, path)


@dataclass(frozen=True)
class SnapshotRecord:
    snapshot_id: str
    blocker_id: str
    source_authority: str
    url: str
    query_params: str
    retrieved_at_utc: str
    published_at: str | None
    effective_from: str | None
    effective_to: str | None
    http_status: int
    headers: dict[str, str]
    byte_size: int
    sha256: str
    media_type: str
    local_path: str
    redistribution: str
    notes: str
    confidence: str
    extra: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        body = dict(self.__dict__)
        return body


class EvidenceStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.raw_dir = root / "raw"

    def store_fetch(self, result: FetchResult, *, blocker_id: str, slug: str,
                    retrieved_at_utc: str, published_at: str | None = None,
                    effective_from: str | None = None,
                    effective_to: str | None = None, notes: str = "",
                    confidence: str = "OFFICIAL_DIRECT",
                    redistribution: str = "LOCAL_ONLY_EVIDENCE") -> SnapshotRecord:
        digest = hashlib.sha256(result.body).hexdigest()
        snapshot_id = f"{blocker_id}.{slugify(slug)}.{digest[:16]}"
        directory = self.raw_dir / blocker_id / snapshot_id
        payload_path = directory / "payload.bin"
        manifest_path = directory / "snapshot_manifest.json"
        from urllib.parse import urlsplit
        parsed = urlsplit(result.final_url)
        record = SnapshotRecord(
            snapshot_id=snapshot_id, blocker_id=blocker_id,
            source_authority=result.source_grade, url=result.final_url,
            query_params=parsed.query, retrieved_at_utc=retrieved_at_utc,
            published_at=published_at, effective_from=effective_from,
            effective_to=effective_to, http_status=result.status,
            headers={k: v for k, v in result.headers.items()
                     if k in USEFUL_HEADERS},
            byte_size=len(result.body), sha256=digest,
            media_type=result.headers.get("content-type", "application/octet-stream"),
            local_path=str(payload_path.as_posix()),
            redistribution=redistribution, notes=notes, confidence=confidence,
        )
        if payload_path.exists():
            existing = payload_path.read_bytes()
            if hashlib.sha256(existing).hexdigest() != digest:
                raise SnapshotConflict(f"snapshot exists with different bytes: {snapshot_id}")
            return self._load_record(manifest_path)
        _atomic_write(payload_path, result.body)
        _atomic_write(manifest_path, canonical_json_bytes(record.as_dict()))
        return record

    def _load_record(self, manifest_path: Path) -> SnapshotRecord:
        data = json.loads(manifest_path.read_text(encoding="ascii"))
        return SnapshotRecord(**data)

    def iter_manifests(self) -> list[dict]:
        records = []
        if not self.raw_dir.exists():
            return records
        for manifest in sorted(self.raw_dir.rglob("snapshot_manifest.json")):
            records.append(json.loads(manifest.read_text(encoding="ascii")))
        return records

    def verify_all(self) -> dict:
        """Verifica byte-hash de cada snapshot; cualquier discrepancia es FAIL."""
        checked = 0
        errors: list[str] = []
        for record in self.iter_manifests():
            payload = Path(record["local_path"])
            if not payload.is_absolute():
                payload = Path(record["local_path"])
            if not payload.exists():
                candidate = self.raw_dir / record["blocker_id"] / record["snapshot_id"] / "payload.bin"
                payload = candidate
            if not payload.exists():
                errors.append(f"payload missing: {record['snapshot_id']}")
                continue
            data = payload.read_bytes()
            if hashlib.sha256(data).hexdigest() != record["sha256"]:
                errors.append(f"hash mismatch: {record['snapshot_id']}")
            elif len(data) != record["byte_size"]:
                errors.append(f"size mismatch: {record['snapshot_id']}")
            checked += 1
        if errors:
            raise EvidenceError("; ".join(errors))
        return {"ok": True, "snapshots_verified": checked}

    def find(self, snapshot_id: str) -> dict | None:
        for record in self.iter_manifests():
            if record["snapshot_id"] == snapshot_id:
                return record
        return None
