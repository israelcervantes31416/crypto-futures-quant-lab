"""Carga fail-closed del config B12 y runtime del motor B10 heredado."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from b2data import artifacts as art
from b10alpha import download as dl

REPO = Path(__file__).resolve().parents[1]


class B12ConfigError(RuntimeError):
    pass


def load_b12_config() -> dict:
    config = json.loads((REPO / "configs/track_b/b12_autonomous_alpha_v1.0.json")
                        .read_text(encoding="utf-8"))
    schema = json.loads((REPO / "schemas/track_b_b12_autonomous_alpha.schema.json")
                        .read_text(encoding="utf-8"))
    errors = art.validate_json_schema(config, schema)
    if errors:
        raise B12ConfigError(f"B12 config/schema mismatch: {errors[:3]}")
    return config


def build_runtime_config(b12: dict, b10: dict) -> dict:
    """Runtime del motor B10 (costos/ventana/splits) con el walk-forward B12."""
    runtime = json.loads(json.dumps(b10))
    runtime["walkforward"] = dict(b12["walkforward"])
    runtime["seeds"] = b12["seeds"]
    return runtime


def verify_dataset_identity(b12: dict, b10_root: Path) -> dict:
    manifest_path = b10_root / "dataset" / "manifest.json"
    if not manifest_path.is_file():
        raise B12ConfigError(f"manifest B10 ausente: {manifest_path}")
    digest = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    if digest != b12["data"]["manifest_sha256"]:
        raise B12ConfigError(f"manifest hash mismatch: obtenido {digest}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest["dataset_id"] != b12["data"]["dataset_id"]:
        raise B12ConfigError(f"dataset_id mismatch: {manifest['dataset_id']}")
    if manifest["state"] != "COMPLETE":
        raise B12ConfigError(f"dataset no COMPLETE: {manifest['state']}")
    return {"manifest_sha256": digest, "dataset_id": manifest["dataset_id"],
            "state": manifest["state"]}


def load_all() -> dict:
    b12 = load_b12_config()
    b10 = dl.load_config()
    runtime = build_runtime_config(b12, b10)
    b10_root = dl.data_root(b10)
    identity = verify_dataset_identity(b12, b10_root)
    return {"b12": b12, "b10": b10, "runtime": runtime,
            "b10_root": b10_root, "identity": identity}


def b12_output_root(b10_root: Path) -> Path:
    return b10_root.parent / "b12"
