"""Artefactos de corrida paper: escritura atómica, manifest y hash de determinismo.

Reutiliza las primitivas neutrales de ``b2data.artifacts`` (temp+fsync+replace,
SHA-256, rutas relativas seguras, JSON canónico). Cada corrida escribe bajo
``<runs_root>/<run_id>/`` los ocho archivos requeridos y publica el manifest al
final con SHA-256 y tamaños. El ``deterministic_content_sha256`` cubre el
contenido por ruta relativa (excluye rutas absolutas) para comparar dos corridas.
"""
from __future__ import annotations

from pathlib import Path

from b2data import artifacts as art

REQUIRED_RUN_FILES = (
    "config.snapshot.json", "input_reference.json", "events.jsonl",
    "orders.csv", "fills.csv", "positions.csv", "run_summary.json",
    "run_manifest.json",
)
MANIFEST_NAME = "run_manifest.json"
# Estado operativo de runtime (no artefactos publicados): se excluyen del manifest
# y del hash de determinismo canónico. El journal append-only es la fuente de verdad.
RUNTIME_FILES = frozenset({"checkpoint.json", "kill_switch.flag"})


class RunArtifactError(RuntimeError):
    pass


def csv_bytes(rows: list[dict], columns: list[str]) -> bytes:
    lines = [",".join(columns)]
    for row in rows:
        cells = []
        for column in columns:
            value = row[column]
            text = str(value)
            if "," in text or "\n" in text or '"' in text:
                raise RunArtifactError(f"unsafe CSV value in column {column}: {value!r}")
            cells.append(text)
        lines.append(",".join(cells))
    return ("\n".join(lines) + "\n").encode("ascii")


class RunWriter:
    def __init__(self, runs_root: Path, run_id: str, *, allow_overwrite: bool = False) -> None:
        art.safe_segment(run_id)
        self.runs_root = Path(runs_root).resolve()
        self.run_id = run_id
        self.run_dir = self.runs_root / run_id
        self.allow_overwrite = allow_overwrite

    def prepare(self) -> Path:
        if self.run_dir.exists():
            if not self.allow_overwrite:
                raise RunArtifactError(
                    f"run already exists (overwrite not allowed): {self.run_id}")
        else:
            self.run_dir.mkdir(parents=True, exist_ok=False)
        return self.run_dir

    def path(self, name: str) -> Path:
        art.safe_segment(name)
        return self.run_dir / name

    @property
    def journal_path(self) -> Path:
        return self.run_dir / "events.jsonl"

    @property
    def kill_switch_path(self) -> Path:
        return self.run_dir / "kill_switch.flag"

    @property
    def checkpoint_path(self) -> Path:
        return self.run_dir / "checkpoint.json"

    def write_json(self, name: str, obj) -> None:
        art.atomic_create_bytes(self.path(name), art.canonical_json_bytes(obj))

    def write_csv(self, name: str, rows: list[dict], columns: list[str]) -> None:
        art.atomic_create_bytes(self.path(name), csv_bytes(rows, columns))

    def publish_manifest(self, *, extra: dict | None = None) -> dict:
        manifest_path = self.run_dir / MANIFEST_NAME
        if manifest_path.exists():
            raise RunArtifactError("run_manifest.json already exists")
        entries = []
        content_by_path: dict[str, str] = {}
        for path in sorted(self.run_dir.rglob("*")):
            if not path.is_file() or path == manifest_path:
                continue
            relative = path.relative_to(self.run_dir).as_posix()
            if relative in RUNTIME_FILES:
                continue
            digest = art.sha256_file(path)
            entries.append({
                "relative_path": relative,
                "byte_size": path.stat().st_size,
                "sha256": digest,
            })
            content_by_path[relative] = digest
        deterministic = art.sha256_bytes(art.canonical_json_bytes(content_by_path))
        manifest = {
            "schema": "track-b-b6-paper-run-manifest-v1",
            "state": "COMPLETE",
            "run_id": self.run_id,
            "paper_system_id": "B6-PAPER-LOCAL-V1",
            "mode": "PAPER_LOCAL",
            "artifacts": entries,
            "deterministic_content_sha256": deterministic,
        }
        if extra:
            manifest.update(extra)
        art.atomic_create_bytes(manifest_path, art.canonical_json_bytes(manifest))
        return manifest
