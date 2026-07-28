"""Assembly of the causal inputs the replay and the policy consume.

Everything expensive (the switching filter, the break detector, the rolling
statistics) is computed once and cached in the B25 research root under a hash of
the code that produced it, so a cache can never silently serve stale features.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from .costs import (
    ExecutionScenario,
    causal_quote_volume,
    spread_bps_proxy,
)
from .features import build_feature_bundle, feature_registry_sha256
from .labels import causal_funding_forecast
from .paths import B25_RESEARCH_ROOT
from .regime import tradable_mask
from .replay import MarketContext, ReplayConfig
from .volatility import DAY_BARS, stop_probability

#: Screening horizon for the stop-probability and funding forecasts.  The exact
#: per-fold horizon is chosen later; a 12-hour reference is the middle of the
#: 4-12h core band and is used only for screening, never for accounting.
REFERENCE_HORIZON_BARS = 48

CACHE_ROOT = B25_RESEARCH_ROOT / "cache"
FEATURE_SOURCES = (
    "features.py",
    "statespace.py",
    "regime.py",
    "volatility.py",
)


def _source_hash() -> str:
    here = Path(__file__).resolve().parent
    digest = hashlib.sha256()
    for name in FEATURE_SOURCES:
        digest.update((here / name).read_bytes())
    return digest.hexdigest()[:16]


def load_or_build_features(panel, *, use_cache: bool = True) -> tuple[dict, dict]:
    key = f"{panel.dataset_id}_{panel.split}_{_source_hash()}"
    path = CACHE_ROOT / f"features_{key}.npz"
    meta_path = CACHE_ROOT / f"features_{key}.json"
    if use_cache and path.is_file() and meta_path.is_file():
        with np.load(path) as data:
            features = {
                name[2:]: data[name] for name in data.files if name.startswith("f_")
            }
            extras = {
                name[2:]: data[name] for name in data.files if name.startswith("x_")
            }
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        print(f"features: cache hit {path.name}", flush=True)
        return features, {"registry": meta["registry"], "context": extras}

    print("features: building (this takes a few minutes)", flush=True)
    features, bundle = build_feature_bundle(panel)
    context = bundle["context"]
    extras = {
        "regime_codes": context["regime_codes"],
        "returns_15m": context["returns_15m"].astype(np.float32),
        "ewma_vol_24h": context["ewma_vol_24h"].astype(np.float32),
        "active": context["active"],
        "turbulent_posterior": context["state"].turbulent_posterior.astype(np.float32),
        "break_intensity": context["break_detection"].break_intensity.astype(np.float32),
        "beta_btc": context["state"].beta_btc.astype(np.float32),
        "beta_eth": context["state"].beta_eth.astype(np.float32),
    }
    CACHE_ROOT.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        path,
        **{f"f_{name}": value for name, value in features.items()},
        **{f"x_{name}": value for name, value in extras.items()},
    )
    meta_path.write_text(
        json.dumps(
            {
                "dataset_id": panel.dataset_id,
                "split": panel.split,
                "source_hash": _source_hash(),
                "registry": bundle["registry"],
                "feature_registry_sha256": feature_registry_sha256(bundle["registry"]),
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    return features, {"registry": bundle["registry"], "context": extras}


def build_context(
    panel,
    features: dict[str, np.ndarray],
    extras: dict[str, np.ndarray],
    *,
    scenario: ExecutionScenario,
    config: ReplayConfig,
    reference_horizon_bars: int = REFERENCE_HORIZON_BARS,
) -> tuple[MarketContext, np.ndarray]:
    spread = spread_bps_proxy(
        panel.field("high"),
        panel.field("low"),
        panel.field("close"),
        panel.field("trade_count"),
    )
    liquidity = causal_quote_volume(panel.field("quote_volume"), window=DAY_BARS)
    volatility = np.asarray(extras["ewma_vol_24h"], dtype=np.float64)
    daily_volatility = volatility * np.sqrt(DAY_BARS)
    stop_fraction = np.clip(
        config.stop_volatility_multiple * daily_volatility,
        config.minimum_stop_fraction,
        config.maximum_stop_fraction,
    )
    horizon_volatility = volatility * np.sqrt(reference_horizon_bars)
    stop_risk = stop_probability(
        stop_fraction=stop_fraction, horizon_volatility=horizon_volatility
    )
    rows = np.arange(panel.bars, dtype=np.int64)
    funding_forecast = causal_funding_forecast(
        panel, rows, reference_horizon_bars, window=DAY_BARS
    )
    regime_codes = np.asarray(extras["regime_codes"])
    beta = np.abs(np.asarray(extras["beta_btc"], dtype=np.float64)) + np.abs(
        np.asarray(extras["beta_eth"], dtype=np.float64)
    )
    universe = np.asarray(extras["active"], dtype=bool)

    context = MarketContext(
        spread_bps=spread,
        causal_quote_volume=liquidity,
        stop_fraction=stop_fraction,
        stop_probability=stop_risk,
        funding_forecast=funding_forecast,
        turbulent_posterior=np.asarray(
            extras["turbulent_posterior"], dtype=np.float64
        ),
        break_intensity=np.asarray(extras["break_intensity"], dtype=np.float64),
        tradable_regime=tradable_mask(regime_codes),
        universe=universe,
        beta_exposure=beta,
        regime_codes=regime_codes,
    )
    round_trip = nominal_round_trip_cost(
        scenario=scenario,
        spread_bps=spread,
        liquidity=liquidity,
        stop_fraction=stop_fraction,
        config=config,
    )
    return context, round_trip


def nominal_round_trip_cost(
    *,
    scenario: ExecutionScenario,
    spread_bps: np.ndarray,
    liquidity: np.ndarray,
    stop_fraction: np.ndarray,
    config: ReplayConfig,
) -> np.ndarray:
    """Round-trip cost at the size the policy would actually take.

    Uses the initial equity as the nominal account so the array is a fixed frozen
    input for model selection; the replay recomputes the same quantity from live
    equity through the identical ``plan_size`` pipeline.
    """
    equity = config.initial_equity_usdt
    risk_notional = equity * config.risk_fraction_per_position / np.maximum(
        stop_fraction, 1e-9
    )
    exposure_notional = equity * config.maximum_notional_fraction
    liquidity_notional = (
        np.where(np.isfinite(liquidity), liquidity, 0.0)
        * scenario.liquidity_participation_cap
        * scenario.fill_capacity_multiplier
    )
    notional = np.minimum(np.minimum(risk_notional, exposure_notional), liquidity_notional)
    with np.errstate(invalid="ignore", divide="ignore"):
        participation = np.where(
            liquidity_notional > 0.0, notional / np.maximum(liquidity, 1e-9), np.nan
        )
    spread_cost = np.maximum(
        scenario.minimum_slippage_bps_per_side,
        spread_bps * scenario.spread_multiplier / 2.0,
    )
    impact = scenario.impact_coefficient_bps * np.sqrt(
        np.maximum(participation, 0.0)
    )
    per_side = scenario.cost_multiplier * (
        scenario.taker_fee_bps_per_side + spread_cost + impact
    )
    return 2.0 * per_side / 10_000.0
