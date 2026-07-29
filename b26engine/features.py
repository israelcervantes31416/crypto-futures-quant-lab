"""Orthogonal and representation features with explicit causal registry."""
from __future__ import annotations

import gzip
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from b25engine.features import (
    build_feature_bundle as build_b25_features,
    cross_sectional_z,
    log_return,
)
from b25engine.volatility import DAY_BARS, rolling_mean

from .paths import B26_RESEARCH_ROOT
from .regime import RegimePosterior, infer_regime


@dataclass(frozen=True)
class FeatureMeta:
    family: str
    formula: str
    units: str
    horizon: str
    availability: str
    expected_mechanism: str
    redundancy_group: str

    def as_dict(self) -> dict:
        return {
            "family": self.family,
            "formula": self.formula,
            "units": self.units,
            "horizon": self.horizon,
            "causal": True,
            "availability": self.availability,
            "transformation": "winsorised/standardised only on trailing data",
            "expected_mechanism": self.expected_mechanism,
            "redundancy_group": self.redundancy_group,
        }


def _rolling_sum(values: np.ndarray, window: int) -> np.ndarray:
    finite = np.isfinite(values)
    safe = np.where(finite, values, 0.0)
    prefix = np.vstack([np.zeros((1, values.shape[1])), np.cumsum(safe, axis=0)])
    count = np.vstack(
        [np.zeros((1, values.shape[1]), dtype=np.int64), np.cumsum(finite, axis=0)]
    )
    out = np.full(values.shape, np.nan)
    out[window - 1 :] = prefix[window:] - prefix[:-window]
    observed = np.zeros(values.shape, dtype=np.int64)
    observed[window - 1 :] = count[window:] - count[:-window]
    out[observed < max(2, int(window * 0.8))] = np.nan
    return out


def _rolling_std(values: np.ndarray, window: int) -> np.ndarray:
    total = _rolling_sum(values, window)
    square = _rolling_sum(values * values, window)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = total / window
        variance = np.maximum(square / window - mean * mean, 0.0)
    return np.sqrt(variance)


def _trailing_z(values: np.ndarray, window: int) -> np.ndarray:
    mean = rolling_mean(values, window)
    scale = _rolling_std(values, window)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = (values - mean) / np.where(scale > 1e-12, scale, np.nan)
    return np.clip(out, -8.0, 8.0)


def _directional_efficiency(returns: np.ndarray, window: int) -> np.ndarray:
    displacement = np.abs(_rolling_sum(returns, window))
    path = _rolling_sum(np.abs(returns), window)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.clip(displacement / np.maximum(path, 1e-12), 0.0, 1.0)


def _sign_entropy(returns: np.ndarray, window: int) -> np.ndarray:
    positive = _rolling_sum(np.where(np.isfinite(returns), returns > 0.0, np.nan), window)
    with np.errstate(invalid="ignore", divide="ignore"):
        probability = np.clip(positive / window, 1e-6, 1.0 - 1e-6)
        entropy = -(
            probability * np.log(probability)
            + (1.0 - probability) * np.log(1.0 - probability)
        ) / np.log(2.0)
    return entropy


def _load_stream(product: str, symbol: str) -> list[dict]:
    path = (
        B26_RESEARCH_ROOT
        / "normalized"
        / product.lower()
        / f"{symbol}_15m.jsonl.gz"
    )
    if not path.is_file():
        return []
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _align_records(
    panel, records: list[dict], field: str, *, broadcast: bool = False
) -> np.ndarray:
    shape = (panel.bars, len(panel.symbols))
    out = np.full(shape, np.nan, dtype=np.float64)
    if not records:
        return out
    lookup = {int(timestamp): index for index, timestamp in enumerate(panel.opens)}
    values = np.full(panel.bars, np.nan)
    for record in records:
        index = lookup.get(int(record["timestamp_ms"]))
        if index is not None and record.get(field) is not None:
            values[index] = float(record[field])
    if broadcast:
        out[:] = values[:, None]
    return out


def _orthogonal_arrays(panel) -> dict[str, np.ndarray]:
    shape = (panel.bars, len(panel.symbols))
    arrays = {
        "open_interest": np.full(shape, np.nan),
        "open_interest_value": np.full(shape, np.nan),
        "top_account_ratio": np.full(shape, np.nan),
        "top_position_ratio": np.full(shape, np.nan),
        "global_account_ratio": np.full(shape, np.nan),
        "taker_long_short_ratio": np.full(shape, np.nan),
    }
    lookup = {int(timestamp): index for index, timestamp in enumerate(panel.opens)}
    for column, symbol in enumerate(panel.symbols):
        records = _load_stream("FUTURES_UM_METRICS", symbol)
        for record in records:
            index = lookup.get(int(record["timestamp_ms"]))
            if index is None:
                continue
            for name in arrays:
                value = record.get(
                    "sum_open_interest" if name == "open_interest"
                    else "sum_open_interest_value"
                    if name == "open_interest_value"
                    else name
                )
                if value is not None:
                    arrays[name][index, column] = float(value)
    for option_symbol, name in (
        ("BTCBVOLUSDT", "btc_bvol"),
        ("ETHBVOLUSDT", "eth_bvol"),
    ):
        records = _load_stream("OPTION_BVOL", option_symbol)
        values = _align_records(panel, records, "close", broadcast=True)
        arrays[name] = values
    return arrays


def build_feature_bundle(panel) -> tuple[dict[str, np.ndarray], dict]:
    base, bundle = build_b25_features(panel)
    context = bundle["context"]
    active = panel.universe_mask()
    close = panel.field("close").astype(np.float64)
    high = panel.field("high").astype(np.float64)
    low = panel.field("low").astype(np.float64)
    quote = panel.field("quote_volume").astype(np.float64)
    returns = np.asarray(context["returns_15m"], dtype=np.float64)
    orthogonal = _orthogonal_arrays(panel)
    features = {name: np.asarray(value, dtype=np.float64) for name, value in base.items()}
    metadata: dict[str, FeatureMeta] = {}

    def add(name: str, value: np.ndarray, meta: FeatureMeta) -> None:
        if value.shape != close.shape:
            raise ValueError(f"feature {name} has shape {value.shape}")
        features[name] = np.asarray(value, dtype=np.float64)
        metadata[name] = meta

    for horizon_name, window in (("4h", 16), ("12h", 48), ("24h", 96)):
        add(
            f"directional_efficiency_{horizon_name}",
            _directional_efficiency(returns, window),
            FeatureMeta(
                "TREND",
                f"|sum(r, {window})| / sum(|r|, {window})",
                "dimensionless",
                horizon_name,
                "CORE_MULTIYEAR",
                "persistent paths carry directional information",
                "path_efficiency",
            ),
        )
    add(
        "return_acceleration_4h_12h",
        log_return(close, 16) - log_return(close, 48) / 3.0,
        FeatureMeta(
            "MOMENTUM",
            "r_4h - r_12h/3",
            "log return",
            "4h/12h",
            "CORE_MULTIYEAR",
            "recent directional acceleration precedes continuation or exhaustion",
            "return_momentum",
        ),
    )
    with np.errstate(invalid="ignore", divide="ignore"):
        range_fraction = (high - low) / np.maximum(close, 1e-12)
    range_z = _trailing_z(range_fraction, DAY_BARS)
    add(
        "range_expansion_z",
        range_z,
        FeatureMeta(
            "VOLATILITY",
            "zscore((high-low)/close, trailing 24h)",
            "standard deviations",
            "24h",
            "CORE_MULTIYEAR",
            "range expansion distinguishes breakout from quiet trend",
            "volatility_expansion",
        ),
    )
    downside = np.where(returns < 0.0, returns * returns, 0.0)
    upside = np.where(returns > 0.0, returns * returns, 0.0)
    with np.errstate(invalid="ignore", divide="ignore"):
        semivariance_ratio = _rolling_sum(downside, DAY_BARS) / np.maximum(
            _rolling_sum(upside, DAY_BARS), 1e-12
        )
    add(
        "down_up_semivariance_ratio_24h",
        np.clip(semivariance_ratio, 0.0, 12.0),
        FeatureMeta(
            "VOLATILITY",
            "sum(r^-²)/sum(r^+²)",
            "ratio",
            "24h",
            "CORE_MULTIYEAR",
            "downside-dominant variance identifies stress and asymmetric risk",
            "semivariance",
        ),
    )
    add(
        "sign_entropy_24h",
        _sign_entropy(returns, DAY_BARS),
        FeatureMeta(
            "COMPLEXITY",
            "binary Shannon entropy of return signs",
            "bits normalized to [0,1]",
            "24h",
            "CORE_MULTIYEAR",
            "low sign entropy indicates directional persistence",
            "entropy",
        ),
    )
    quote_log = np.log(np.maximum(quote, 1.0))
    add(
        "liquidity_deterioration",
        np.maximum(-_trailing_z(quote_log, DAY_BARS), 0.0),
        FeatureMeta(
            "LIQUIDITY",
            "max(-zscore(log quote volume), 0)",
            "standard deviations",
            "24h",
            "CORE_MULTIYEAR",
            "falling liquidity raises adverse selection and regime stress",
            "liquidity",
        ),
    )

    oi = orthogonal["open_interest"]
    oi_value = orthogonal["open_interest_value"]
    with np.errstate(invalid="ignore", divide="ignore"):
        log_oi = np.log(np.maximum(oi, 1e-12))
        log_oi_value = np.log(np.maximum(oi_value, 1e-12))
    oi_change_4h = log_oi - np.roll(log_oi, 16, axis=0)
    oi_change_4h[:16] = np.nan
    oi_change_24h = log_oi - np.roll(log_oi, 96, axis=0)
    oi_change_24h[:96] = np.nan
    add(
        "oi_change_4h",
        oi_change_4h,
        FeatureMeta(
            "DERIVATIVES",
            "log(OI_t/OI_t-4h)",
            "log change",
            "4h",
            "CORE_MULTIYEAR_ORTHOGONAL",
            "new positioning confirms or contradicts price movement",
            "open_interest",
        ),
    )
    add(
        "oi_change_24h",
        oi_change_24h,
        FeatureMeta(
            "DERIVATIVES",
            "log(OI_t/OI_t-24h)",
            "log change",
            "24h",
            "CORE_MULTIYEAR_ORTHOGONAL",
            "persistent position creation or unwind changes follow-through",
            "open_interest",
        ),
    )
    add(
        "oi_price_divergence_4h",
        oi_change_4h - log_return(close, 16),
        FeatureMeta(
            "DERIVATIVES",
            "delta log OI_4h - price log return_4h",
            "log difference",
            "4h",
            "CORE_MULTIYEAR_ORTHOGONAL",
            "price/OI divergence separates covering from new directional risk",
            "open_interest_divergence",
        ),
    )
    add(
        "oi_value_surprise",
        _trailing_z(log_oi_value, DAY_BARS),
        FeatureMeta(
            "DERIVATIVES",
            "zscore(log OI value, trailing 24h)",
            "standard deviations",
            "24h",
            "CORE_MULTIYEAR_ORTHOGONAL",
            "unusual notional positioning creates crowding and squeeze risk",
            "open_interest",
        ),
    )
    for source, name, mechanism in (
        ("top_account_ratio", "top_account_positioning_z", "top-account crowding"),
        ("top_position_ratio", "top_position_positioning_z", "top-position crowding"),
        ("global_account_ratio", "global_positioning_z", "broad account crowding"),
        ("taker_long_short_ratio", "taker_ratio_z", "aggressor imbalance"),
    ):
        values = np.log(np.maximum(orthogonal[source], 1e-12))
        add(
            name,
            _trailing_z(values, DAY_BARS),
            FeatureMeta(
                "DERIVATIVES",
                f"zscore(log({source}), trailing 24h)",
                "standard deviations",
                "24h",
                "CORE_MULTIYEAR_ORTHOGONAL",
                mechanism,
                "positioning_ratio",
            ),
        )
    for source, name in (("btc_bvol", "btc_bvol_z"), ("eth_bvol", "eth_bvol_z")):
        add(
            name,
            _trailing_z(orthogonal[source], 7 * DAY_BARS),
            FeatureMeta(
                "OPTIONS",
                f"zscore({source}, trailing 7d)",
                "standard deviations",
                "7d",
                "ENHANCED_HISTORICAL_FROM_2023_06_20",
                "implied-vol repricing identifies option-market stress",
                "implied_volatility",
            ),
        )

    # Nonlinear basis functions are fixed before any fit; the nonlinear expert
    # remains a transparent tabular challenger rather than a hidden search.
    for source in (
        "innovation_z",
        "xs_residual_momentum_12h",
        "oi_price_divergence_4h",
        "taker_ratio_z",
        "range_expansion_z",
    ):
        value = np.asarray(features[source], dtype=np.float64)
        add(
            f"tanh_{source}",
            np.tanh(np.nan_to_num(value, nan=0.0)),
            FeatureMeta(
                "NONLINEAR_TABULAR",
                f"tanh({source})",
                "dimensionless",
                "source horizon",
                metadata.get(source, FeatureMeta("", "", "", "", "CORE_MULTIYEAR", "", "")).availability,
                "bounded saturation represents asymmetric nonlinear response",
                f"nonlinear_{source}",
            ),
        )

    funding_stress = np.abs(
        _trailing_z(np.asarray(features["funding_mean_24h"]), 7 * DAY_BARS)
    )
    basis_stress = np.abs(
        _trailing_z(np.asarray(features["basis_mark_index"]), DAY_BARS)
    )
    regime = infer_regime(
        returns,
        active=active,
        break_intensity=np.asarray(context["break_detection"].break_intensity),
        turbulent_posterior=np.asarray(context["state"].turbulent_posterior),
        funding_stress=funding_stress,
        basis_stress=basis_stress,
        open_interest_shock=np.asarray(features["oi_value_surprise"]),
        liquidity_deterioration=np.asarray(features["liquidity_deterioration"]),
    )

    registry = dict(bundle["registry"])
    for name, meta in metadata.items():
        registry[name] = {
            **meta.as_dict(),
            "shape": list(features[name].shape),
            "dtype": "float32",
            "available_at": "confirmed close t",
        }
    features = {
        name: np.asarray(value, dtype=np.float32)
        for name, value in features.items()
    }
    extras = {
        **context,
        "regime_probabilities": regime.probabilities,
        "regime_labels_b26": regime.labels,
        "regime_tradable_b26": regime.tradable,
        "regime_diagnostics_b26": regime.diagnostics,
    }
    return features, {"registry": registry, "context": extras, "regime": regime}

