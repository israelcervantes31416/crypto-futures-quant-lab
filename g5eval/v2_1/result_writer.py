"""Content-addressed, atomic, no-overwrite v2.1 result bundles."""
from __future__ import annotations

import json
import os
import shutil
import tempfile
from pathlib import Path, PurePosixPath

from g5eval.errors import ProtocolViolation

from .canonical import (canonical_bytes, durable_rename, fsync_directory,
                        logical_hash, sha256_bytes, sha256_file)


class TechnicalFailure(OSError):
    """Proven result-store I/O failure eligible for same-trial retry."""


def _safe_name(name: str) -> str:
    path = PurePosixPath(name)
    if path.is_absolute() or len(path.parts) != 1 or path.name != name:
        raise ProtocolViolation("result artifact name must be one safe component")
    if not name.replace("_", "").replace("-", "").isalnum():
        raise ProtocolViolation("unsafe result artifact name")
    return name


class ResultWriter:
    def __init__(self, parent: Path) -> None:
        self.parent = parent

    def write(self, trial_id: str, artifacts: dict[str, object]) -> tuple[Path, dict, str]:
        try:
            return self._write(trial_id, artifacts)
        except FileExistsError as exc:
            raise ProtocolViolation("result output already exists or is claimed") from exc
        except OSError as exc:
            raise TechnicalFailure(f"result-store I/O failed: {exc}") from exc

    def _write(self, trial_id: str, artifacts: dict[str, object]) -> tuple[Path, dict, str]:
        if not trial_id.startswith("g5-v2.1-"):
            raise ProtocolViolation("unexpected trial id")
        target = self.parent / trial_id
        self.parent.mkdir(parents=True, exist_ok=True)
        claim = self.parent / f".{trial_id}.claim"
        try:
            claim_fd = os.open(claim, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError as exc:
            raise FileExistsError("result bundle write already claimed") from exc
        os.close(claim_fd)
        fsync_directory(self.parent)
        stage: Path | None = None
        try:
            if target.exists():
                raise FileExistsError("result bundle already exists")
            stage = Path(tempfile.mkdtemp(prefix=f".{trial_id}.", dir=self.parent))
            descriptors: list[dict] = []
            for name in sorted(artifacts):
                safe = _safe_name(name)
                data = canonical_bytes(artifacts[name])
                digest = sha256_bytes(data)
                filename = f"{safe}.{digest}.json"
                path = stage / filename
                with path.open("xb") as handle:
                    handle.write(data)
                    handle.flush()
                    os.fsync(handle.fileno())
                descriptors.append({"name": safe, "path": filename,
                                    "sha256": digest, "size": len(data)})
            core = {
                "schema_version": "g5.v2_1.result_manifest.v1",
                "trial_id": trial_id,
                "artifacts": descriptors,
                "overwrite": False,
            }
            manifest_hash = logical_hash(core)
            manifest = {**core, "manifest_logical_sha256": manifest_hash}
            manifest_data = canonical_bytes(manifest)
            manifest_path = stage / "manifest.json"
            with manifest_path.open("xb") as handle:
                handle.write(manifest_data)
                handle.flush()
                os.fsync(handle.fileno())
            fsync_directory(stage)
            # The exclusive claim serializes writers; rename never has
            # overwrite semantics in this protocol.
            durable_rename(stage, target, replace=False)
            fsync_directory(self.parent)
            stage = None
            return target, manifest, sha256_bytes(manifest_data)
        finally:
            if stage is not None and stage.exists():
                shutil.rmtree(stage)
            try:
                claim.unlink()
            finally:
                fsync_directory(self.parent)

    @staticmethod
    def verify(path: Path) -> dict:
        manifest = json.loads((path / "manifest.json").read_text("ascii"))
        core = {key: value for key, value in manifest.items()
                if key != "manifest_logical_sha256"}
        if logical_hash(core) != manifest["manifest_logical_sha256"]:
            raise ProtocolViolation("result root manifest hash mismatch")
        for artifact in manifest["artifacts"]:
            candidate = path / artifact["path"]
            if sha256_file(candidate) != artifact["sha256"]:
                raise ProtocolViolation("result artifact hash mismatch")
        return manifest
