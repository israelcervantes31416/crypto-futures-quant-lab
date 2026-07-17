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
            # Once the durable rename made the final directory visible, the
            # run has output and is never eligible for a zero-output retry.
            # Reconcile a complete bundle as success; fail non-retryably if
            # the visible bundle is not self-consistent.
            target = self.parent / trial_id
            if target.is_dir():
                try:
                    manifest = self.verify(target)
                    return target, manifest, sha256_file(target / "manifest.json")
                except (OSError, ValueError, KeyError, TypeError, AttributeError,
                        ProtocolViolation) as verify_exc:
                    raise ProtocolViolation(
                        "visible result bundle failed verification; retry prohibited") \
                        from verify_exc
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
        stage: Path | None = None
        try:
            fsync_directory(self.parent)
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
        manifest_path = path / "manifest.json"
        manifest_data = manifest_path.read_bytes()
        manifest = json.loads(manifest_data)
        if canonical_bytes(manifest) != manifest_data:
            raise ProtocolViolation("result manifest is not canonical JSON")
        if set(manifest) != {
                "schema_version", "trial_id", "artifacts", "overwrite",
                "manifest_logical_sha256"}:
            raise ProtocolViolation("result manifest fields mismatch")
        if (manifest["schema_version"] != "g5.v2_1.result_manifest.v1" or
                manifest["trial_id"] != path.name or
                manifest["overwrite"] is not False or
                not isinstance(manifest["artifacts"], list) or
                not manifest["artifacts"]):
            raise ProtocolViolation("result manifest identity mismatch")
        core = {key: value for key, value in manifest.items()
                if key != "manifest_logical_sha256"}
        if logical_hash(core) != manifest["manifest_logical_sha256"]:
            raise ProtocolViolation("result root manifest hash mismatch")
        expected_files = {"manifest.json"}
        names: set[str] = set()
        for artifact in manifest["artifacts"]:
            if (not isinstance(artifact, dict) or
                    set(artifact) != {"name", "path", "sha256", "size"} or
                    not isinstance(artifact.get("name"), str) or
                    not isinstance(artifact.get("path"), str) or
                    not isinstance(artifact.get("sha256"), str) or
                    not isinstance(artifact.get("size"), int) or
                    artifact["size"] < 1):
                raise ProtocolViolation("result artifact descriptor mismatch")
            safe = _safe_name(artifact["name"])
            expected_path = f"{safe}.{artifact['sha256']}.json"
            if (artifact["name"] in names or artifact["path"] != expected_path or
                    PurePosixPath(artifact["path"]).name != artifact["path"]):
                raise ProtocolViolation("unsafe or duplicate result artifact")
            names.add(artifact["name"])
            expected_files.add(artifact["path"])
            candidate = path / artifact["path"]
            if (not candidate.is_file() or
                    candidate.stat().st_size != artifact["size"] or
                    sha256_file(candidate) != artifact["sha256"]):
                raise ProtocolViolation("result artifact hash mismatch")
        observed_entries = {item.name for item in path.iterdir()}
        if observed_entries != expected_files:
            raise ProtocolViolation("result bundle contains missing or extra files")
        return manifest
