"""B26 assembly over the immutable B25 data, cost and replay contracts."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from b25engine.costs import ExecutionScenario
from b25engine.features import feature_registry_sha256
from b25engine.pipeline import build_context as build_b25_context
from b25engine.replay import MarketContext, ReplayConfig

from .features import build_feature_bundle
from .paths import B26_RESEARCH_ROOT

CACHE_ROOT = B26_RESEARCH_ROOT / "cache"
FEATURE_SOURCES = (
    "features.py",
    "regime.py",
    "acquisition.py",
)


def _source_hash() -> str:
    here = Path(__file__).resolve().parent
    digest = hashlib.sha256()
    for name in FEATURE_SOURCES:
        digest.update((here / name).read_bytes())
    return digest.hexdigest()[:16]


def load_or_build_features(panel, *, use_cache: bool = True) -> tuple[dict, dict]:
    """Load a source-bound cache or build the B26 feature and regime bundle."""
    key = f"{panel.dataset_id}_{panel.split}_{_source_hash()}"
    path = CACHE_ROOT / f"features_{key}.npz"
    meta_path = CACHE_ROOT / f"features_{key}.json"
    if use_cache and path.is_file() and meta_path.is_file():
        with np.load(path) as data:
            features = {
                name[2:]: data[name] for name in data.files if name.startswith("f_")
            }
            context = {
                name[2:]: data[name] for name in data.files if name.startswith("x_")
            }
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        return features, {
            "registry": meta["registry"],
            "feature_registry_sha256": meta["feature_registry_sha256"],
            "context": context,
            "cache": str(path),
        }

    features, bundle = build_feature_bundle(panel)
    source = bundle["context"]
    state = source["state"]
    detection = source["break_detection"]
    context = {
        "regime_codes": np.asarray(source["regime_codes"]),
        "returns_15m": np.asarray(source["returns_15m"], dtype=np.float32),
        "ewma_vol_24h": np.asarray(source["ewma_vol_24h"], dtype=np.float32),
        "active": np.asarray(source["active"], dtype=bool),
        "turbulent_posterior": np.asarray(
            state.turbulent_posterior, dtype=np.float32
        ),
        "break_intensity": np.asarray(
            detection.break_intensity, dtype=np.float32
        ),
        "beta_btc": np.asarray(state.beta_btc, dtype=np.float32),
        "beta_eth": np.asarray(state.beta_eth, dtype=np.float32),
        "regime_probabilities": np.asarray(
            source["regime_probabilities"], dtype=np.float32
        ),
        "regime_labels_b26": np.asarray(
            source["regime_labels_b26"], dtype=np.int8
        ),
        "regime_tradable_b26": np.asarray(
            source["regime_tradable_b26"], dtype=bool
        ),
    }
    registry = bundle["registry"]
    registry_hash = feature_registry_sha256(registry)
    CACHE_ROOT.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        path,
        **{f"f_{name}": value for name, value in features.items()},
        **{f"x_{name}": value for name, value in context.items()},
    )
    meta_path.write_text(
        json.dumps(
            {
                "dataset_id": panel.dataset_id,
                "split": panel.split,
                "source_hash": _source_hash(),
                "registry": registry,
                "feature_registry_sha256": registry_hash,
                "regime_diagnostics": source["regime_diagnostics_b26"],
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    return features, {
        "registry": registry,
        "feature_registry_sha256": registry_hash,
        "context": context,
        "cache": str(path),
        "regime_diagnostics": source["regime_diagnostics_b26"],
    }


def build_context(
    panel,
    features: dict[str, np.ndarray],
    extras: dict[str, np.ndarray],
    *,
    scenario: ExecutionScenario,
    config: ReplayConfig,
) -> tuple[MarketContext, np.ndarray]:
    """Reuse B25 economics while replacing only its invalid regime contract."""
    inherited, round_trip = build_b25_context(
        panel, features, extras, scenario=scenario, config=config
    )
    probabilities = np.asarray(extras["regime_probabilities"], dtype=np.float64)
    transition = probabilities[..., 6]
    stress = probabilities[..., 5]
    return MarketContext(
        spread_bps=inherited.spread_bps,
        causal_quote_volume=inherited.causal_quote_volume,
        stop_fraction=inherited.stop_fraction,
        stop_probability=inherited.stop_probability,
        funding_forecast=inherited.funding_forecast,
        turbulent_posterior=np.maximum(
            inherited.turbulent_posterior, stress
        ),
        break_intensity=np.maximum(inherited.break_intensity, transition),
        tradable_regime=np.asarray(extras["regime_tradable_b26"], dtype=bool),
        universe=inherited.universe,
        beta_exposure=inherited.beta_exposure,
        regime_codes=np.asarray(extras["regime_labels_b26"], dtype=np.int8),
    ), round_trip

