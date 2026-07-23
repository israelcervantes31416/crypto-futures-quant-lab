"""Carga fail-closed de configs B11/B10 y verificación de identidad del dataset.

El runtime de B11-A es el config B10 (costos, cartera, ventana, splits) con las
únicas sobreescrituras congeladas en el freeze B11: no-trade band 0.05 y el
walk-forward del config B11 (idéntico en valores al de B10). Nada más cambia.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from b2data import artifacts as art
from b10alpha import download as dl

REPO = Path(__file__).resolve().parents[1]


class B11ConfigError(RuntimeError):
    pass


def load_b11_config() -> dict:
    config = json.loads((REPO / "configs/track_b/b11_cost_aware_intraday_reversal_v1.0.json")
                        .read_text(encoding="utf-8"))
    schema = json.loads((REPO / "schemas/track_b_b11_cost_aware_intraday_reversal.schema.json")
                        .read_text(encoding="utf-8"))
    errors = art.validate_json_schema(config, schema)
    if errors:
        raise B11ConfigError(f"B11 config/schema mismatch: {errors[:3]}")
    return config


def build_runtime_config(b11: dict, b10: dict) -> dict:
    """Config runtime para el motor B10 con las sobreescrituras B11 congeladas."""
    runtime = json.loads(json.dumps(b10))  # copia profunda sin aliasing
    runtime["portfolio"]["no_trade_band_weight"] = b11["filters"]["no_trade_band_weight"]
    runtime["walkforward"] = {
        "scheme": b11["walkforward"]["scheme"],
        "n_folds": b11["walkforward"]["n_folds"],
        "embargo_bars_15m": b11["walkforward"]["embargo_bars_15m"],
        "purge_bars_15m": b11["walkforward"]["purge_bars_15m"],
    }
    runtime["seeds"] = b11["seeds"]
    return runtime


def verify_dataset_identity(b11: dict, b10_root: Path) -> dict:
    """Manifest físico presente, SHA-256 exacto y dataset_id congelado."""
    manifest_path = b10_root / "dataset" / "manifest.json"
    if not manifest_path.is_file():
        raise B11ConfigError(f"manifest B10 ausente: {manifest_path}")
    digest = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    if digest != b11["data"]["manifest_sha256"]:
        raise B11ConfigError(
            f"manifest hash mismatch: esperado {b11['data']['manifest_sha256']}, "
            f"obtenido {digest}, ruta {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest["dataset_id"] != b11["data"]["dataset_id"]:
        raise B11ConfigError(f"dataset_id mismatch: {manifest['dataset_id']}")
    if manifest["state"] != "COMPLETE":
        raise B11ConfigError(f"dataset no COMPLETE: {manifest['state']}")
    return {"manifest_sha256": digest, "dataset_id": manifest["dataset_id"],
            "state": manifest["state"]}


def load_all() -> dict:
    b11 = load_b11_config()
    b10 = dl.load_config()
    runtime = build_runtime_config(b11, b10)
    b10_root = dl.data_root(b10)
    identity = verify_dataset_identity(b11, b10_root)
    return {"b11": b11, "b10": b10, "runtime": runtime,
            "b10_root": b10_root, "identity": identity}


def b11_output_root(b10_root: Path) -> Path:
    """Raíz externa de outputs B11-A, hermana de b10; jamás dentro de b10."""
    return b10_root.parent / "b11_a"
