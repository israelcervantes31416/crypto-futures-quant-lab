"""Causal 15-minute features for the B24 shared replay/runtime core."""
from __future__ import annotations

import hashlib
import json

import numpy as np

from .panel import M15_MS, Panel

DAY_BARS = 96


class B24FeatureError(RuntimeError):
    pass


def lag_return(close: np.ndarray, bars: int) -> np.ndarray:
    out = np.full(close.shape, np.nan, dtype=np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        out[bars:] = np.log(close[bars:] / close[:-bars])
    return out


def rolling_mean(
    values: np.ndarray, window: int, *, minimum_fraction: float = 0.8
) -> np.ndarray:
    values = np.asarray(values, dtype=np.float64)
    finite = np.isfinite(values)
    safe = np.where(finite, values, 0.0)
    cumulative = np.vstack([
        np.zeros((1, values.shape[1])),
        np.cumsum(safe, axis=0),
    ])
    counts = np.vstack([
        np.zeros((1, values.shape[1])),
        np.cumsum(finite, axis=0),
    ])
    sums = cumulative[window:] - cumulative[:-window]
    number = counts[window:] - counts[:-window]
    out = np.full(values.shape, np.nan)
    minimum = max(1, int(np.ceil(window * minimum_fraction)))
    local = np.divide(
        sums,
        number,
        out=np.full_like(sums, np.nan),
        where=number >= minimum,
    )
    out[window - 1:] = local
    return out


def rolling_std(
    values: np.ndarray, window: int, *, minimum_fraction: float = 0.8
) -> np.ndarray:
    mean = rolling_mean(
        values, window, minimum_fraction=minimum_fraction
    )
    square = rolling_mean(
        values * values, window, minimum_fraction=minimum_fraction
    )
    return np.sqrt(np.maximum(square - mean * mean, 0.0))


def rolling_beta(
    asset_return: np.ndarray,
    factor_return: np.ndarray,
    window: int,
) -> np.ndarray:
    factor = np.broadcast_to(
        factor_return[:, None], asset_return.shape
    ).astype(np.float64)
    mean_x = rolling_mean(asset_return, window)
    mean_f = rolling_mean(factor, window)
    mean_xf = rolling_mean(asset_return * factor, window)
    mean_ff = rolling_mean(factor * factor, window)
    covariance = mean_xf - mean_x * mean_f
    variance = mean_ff - mean_f * mean_f
    with np.errstate(invalid="ignore", divide="ignore"):
        beta = covariance / np.maximum(variance, 1e-12)
    return np.clip(beta, -3.0, 3.0)


def ewma_volatility(
    returns: np.ndarray, *, half_life_bars: int
) -> np.ndarray:
    alpha = 1.0 - np.exp(np.log(0.5) / float(half_life_bars))
    variance = np.full(returns.shape[1], np.nan, dtype=np.float64)
    out = np.full(returns.shape, np.nan, dtype=np.float64)
    for index in range(returns.shape[0]):
        row = returns[index]
        finite = np.isfinite(row)
        if index == 0:
            variance[finite] = row[finite] ** 2
        else:
            initialized = finite & np.isfinite(variance)
            variance[initialized] = (
                (1.0 - alpha) * variance[initialized]
                + alpha * row[initialized] ** 2
            )
            new = finite & ~np.isfinite(variance)
            variance[new] = row[new] ** 2
        out[index, finite & np.isfinite(variance)] = np.sqrt(
            variance[finite & np.isfinite(variance)]
        )
    return out


def _registry(features: dict[str, np.ndarray]) -> dict:
    return {
        name: {
            "shape": list(value.shape),
            "dtype": str(value.dtype),
            "causal": True,
            "available_at": "confirmed close t",
        }
        for name, value in features.items()
    }


def feature_registry_sha256(registry: dict) -> str:
    return hashlib.sha256(json.dumps(
        registry, sort_keys=True, separators=(",", ":")
    ).encode()).hexdigest()


def build_features(panel: Panel) -> tuple[dict[str, np.ndarray], dict]:
    close = panel.field("close").astype(np.float64)
    quote = panel.field("quote_volume").astype(np.float64)
    high = panel.field("high").astype(np.float64)
    low = panel.field("low").astype(np.float64)
    mark = panel.field("mark_close").astype(np.float64)
    index = panel.field("index_close").astype(np.float64)
    premium = panel.field("premium_close").astype(np.float64)
    funding = panel.field("funding_applied").astype(np.float64)
    taker = panel.field("taker_buy_quote").astype(np.float64)
    ret_15m = lag_return(close, 1)
    symbol_index = {symbol: i for i, symbol in enumerate(panel.symbols)}
    controls = []
    for symbol in ("BTCUSDT", "ETHUSDT"):
        if symbol not in symbol_index:
            raise B24FeatureError(f"missing common-factor control {symbol}")
        controls.append(ret_15m[:, symbol_index[symbol]])
    control_matrix = np.column_stack(controls)
    control_count = np.isfinite(control_matrix).sum(axis=1)
    common_15m = np.divide(
        np.nansum(control_matrix, axis=1),
        control_count,
        out=np.full(panel.bars, np.nan),
        where=control_count > 0,
    )
    beta_30d = rolling_beta(ret_15m, common_15m, 30 * DAY_BARS)
    with np.errstate(invalid="ignore", divide="ignore"):
        flow = 2.0 * taker / quote - 1.0
        range_fraction = (high - low) / np.maximum(close, 1e-12)
        basis = mark / index - 1.0
    common_close = np.full(panel.bars, np.nan)
    valid_common = np.all(
        np.isfinite(close[:, [symbol_index["BTCUSDT"],
                              symbol_index["ETHUSDT"]]]),
        axis=1,
    )
    common_close[valid_common] = np.exp(np.mean(np.log(
        close[valid_common][
            :, [symbol_index["BTCUSDT"], symbol_index["ETHUSDT"]]
        ]
    ), axis=1))
    features: dict[str, np.ndarray] = {}
    for name, bars in (
        ("return_1h", 4),
        ("return_4h", 16),
        ("return_8h", 32),
        ("return_12h", 48),
        ("return_24h", 96),
        ("return_72h", 288),
    ):
        features[name] = lag_return(close, bars)
    for name, bars in (
        ("common_return_4h", 16),
        ("common_return_12h", 48),
        ("common_return_24h", 96),
    ):
        common_return = lag_return(common_close[:, None], bars)[:, 0]
        features[name] = np.broadcast_to(
            common_return[:, None], close.shape
        ).copy()
    features["beta_common_30d"] = beta_30d
    features["residual_return_4h"] = (
        features["return_4h"]
        - beta_30d * features["common_return_4h"]
    )
    features["residual_return_12h"] = (
        features["return_12h"]
        - beta_30d * features["common_return_12h"]
    )
    features["residual_return_24h"] = (
        features["return_24h"]
        - beta_30d * features["common_return_24h"]
    )
    features["ewma_vol_4h"] = ewma_volatility(
        ret_15m, half_life_bars=16
    )
    features["ewma_vol_24h"] = ewma_volatility(
        ret_15m, half_life_bars=96
    )
    features["realised_vol_7d"] = rolling_std(
        ret_15m, 7 * DAY_BARS
    )
    features["flow_imbalance_4h"] = rolling_mean(flow, 16)
    features["flow_imbalance_12h"] = rolling_mean(flow, 48)
    features["range_mean_4h"] = rolling_mean(range_fraction, 16)
    features["basis_mark_index"] = basis
    features["premium_close"] = premium
    features["funding_mean_24h"] = rolling_mean(funding, DAY_BARS)
    features["funding_mean_7d"] = rolling_mean(funding, 7 * DAY_BARS)
    features["log_quote_mean_24h"] = np.log(np.maximum(
        rolling_mean(quote, DAY_BARS), 1.0
    ))
    features["relative_return_4h"] = (
        features["return_4h"] - features["common_return_4h"]
    )
    features["relative_return_24h"] = (
        features["return_24h"] - features["common_return_24h"]
    )
    features = {
        name: np.asarray(value, dtype=np.float32)
        for name, value in features.items()
    }
    registry = _registry(features)
    return features, registry
