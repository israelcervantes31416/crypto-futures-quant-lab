"""Run manifest: corrida reproducible con cutoff, config, snapshots y artefactos."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .canonical import atomic_write_text, sha256_bytes
from .pathsafe import safe_join
from .timeutil import iso_utc


def make_run_id(run_started_at_ms: int, active_venue: str, config_hash: str) -> str:
    seed = f"{run_started_at_ms}|{active_venue}|{config_hash}"
    return f"g3run-{iso_utc(run_started_at_ms)[:10]}-{hashlib.sha256(seed.encode()).hexdigest()[:10]}"


class RunManifest:
    def __init__(self, data_root: Path, run_id: str):
        self.run_dir = safe_join(data_root, "runs", run_id)
        self.path = self.run_dir / "run_manifest.json"
        self.run_id = run_id
        self._data = None

    def create(self, *, run_started_at_ms: int, data_cutoff_ms: int, active_venue: str,
               symbols: list[str], intervals: list[str], config_path: str,
               config_hash: str, adapter_versions: dict, git_head: str | None) -> dict:
        if self.path.exists():
            # resume seguro: la misma corrida lógica (cutoff+config+venue) se reanuda;
            # cualquier discrepancia es un conflicto y no se sobrescribe nada.
            existing = self.load()
            if (existing["data_cutoff_utc"] == data_cutoff_ms
                    and existing["config_hash"] == config_hash
                    and existing["active_venue"] == active_venue
                    and existing["symbols"] == symbols
                    and existing["intervals"] == intervals):
                return existing
            raise FileExistsError(f"run manifest exists with different parameters: {self.path}")
        data = {
            "schema": "g3.run_manifest.v1",
            "run_id": self.run_id,
            "run_started_at": run_started_at_ms,
            "run_started_at_iso": iso_utc(run_started_at_ms),
            "data_cutoff_utc": data_cutoff_ms,
            "data_cutoff_utc_iso": iso_utc(data_cutoff_ms),
            "active_venue": active_venue,
            "symbols": symbols,
            "intervals": intervals,
            "config_path": config_path,
            "config_hash": config_hash,
            "adapter_versions": adapter_versions,
            "git_head": git_head,
            "snapshots": [],
            "normalized_artifacts": [],
            "status": "RUNNING",
            "warnings": [],
        }
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self._write(data)
        return data

    def load(self) -> dict:
        if self._data is None:
            self._data = json.loads(self.path.read_text(encoding="utf-8"))
        return self._data

    def _write(self, data: dict) -> None:
        self._data = data
        atomic_write_text(
            self.path,
            json.dumps(data, sort_keys=True, indent=1, ensure_ascii=True) + "\n",
            encoding="ascii",
        )

    def add_snapshot(self, ref_dict: dict) -> None:
        data = self.load()
        existing = next((s for s in data["snapshots"]
                         if s["snapshot_id"] == ref_dict["snapshot_id"]), None)
        if existing is not None:
            if existing != ref_dict:
                raise ValueError(f"snapshot reference drift: {ref_dict['snapshot_id']}")
            return
        data["snapshots"].append(ref_dict)
        self._write(data)

    def add_normalized(self, artifact: dict) -> None:
        data = self.load()
        key = (artifact["path"], artifact["normalized_logical_hash"])
        existing = next((a for a in data["normalized_artifacts"]
                         if (a["path"], a["normalized_logical_hash"]) == key), None)
        if existing is not None:
            if existing != artifact:
                raise ValueError(f"normalized reference drift: {artifact['path']}")
            return
        if any(a["path"] == artifact["path"] for a in data["normalized_artifacts"]):
            raise ValueError(f"normalized path reused with different logical hash: {artifact['path']}")
        data["normalized_artifacts"].append(artifact)
        self._write(data)

    def add_warning(self, message: str) -> None:
        data = self.load()
        data["warnings"].append(message)
        self._write(data)

    def finish(self, status: str) -> None:
        data = self.load()
        data["status"] = status
        self._write(data)

    def logical_summary_hash(self) -> str:
        """Hash del conjunto lógico de la corrida (snapshots+normalized), sin tiempos operativos."""
        data = self.load()
        core = {
            "data_cutoff_utc": data["data_cutoff_utc"],
            "active_venue": data["active_venue"],
            "symbols": data["symbols"],
            "intervals": data["intervals"],
            "snapshots": sorted(s["source_byte_hash"] for s in data["snapshots"]),
            "normalized": sorted(a["normalized_logical_hash"] for a in data["normalized_artifacts"]),
        }
        return sha256_bytes(json.dumps(core, sort_keys=True, separators=(",", ":")).encode("ascii"))
