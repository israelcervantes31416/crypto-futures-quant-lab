"""Safe local-only artifact persistence with canonical manifests."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path, PurePosixPath
from typing import Any

from .types import InvariantBreach, canonical_json_bytes, logical_hash


def safe_relative(value: str) -> PurePosixPath:
    if not value or "\\" in value or "\x00" in value:
        raise InvariantBreach("unsafe artifact path")
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or path == PurePosixPath("."):
        raise InvariantBreach("unsafe artifact path")
    return path


class ArtifactStore:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def resolve(self, relative: str) -> Path:
        rel = safe_relative(relative)
        target = (self.root / Path(*rel.parts)).resolve()
        try:
            target.relative_to(self.root)
        except ValueError as exc:
            raise InvariantBreach("artifact path escapes root") from exc
        return target

    def write_json(self, relative: str, value: Any) -> dict[str, Any]:
        target = self.resolve(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = canonical_json_bytes(value)
        digest = hashlib.sha256(payload).hexdigest()
        if target.exists():
            if target.read_bytes() != payload:
                raise InvariantBreach("artifact overwrite conflict")
        else:
            temp = target.with_suffix(target.suffix + ".part")
            if temp.exists():
                raise InvariantBreach("stale artifact partial exists")
            with temp.open("xb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, target)
        return {"path": target.relative_to(self.root).as_posix(),
                "size": len(payload), "artifact_byte_hash": digest,
                "normalized_logical_hash": logical_hash(value)}

    def verify_manifest(self, records: list[dict[str, Any]]) -> None:
        expected = {str(record["path"]) for record in records}
        actual = {
            path.relative_to(self.root).as_posix()
            for path in self.root.rglob("*") if path.is_file() and not path.name.endswith(".lock")
            and path.name != "artifact_manifest.json"
        }
        orphan = actual - expected
        if orphan:
            raise InvariantBreach(f"orphan artifacts: {sorted(orphan)}")
        for record in records:
            path = self.resolve(str(record["path"]))
            if not path.is_file() or path.stat().st_size != record["size"]:
                raise InvariantBreach("artifact missing/size mismatch")
            if hashlib.sha256(path.read_bytes()).hexdigest() != record["artifact_byte_hash"]:
                raise InvariantBreach("artifact hash mismatch")
