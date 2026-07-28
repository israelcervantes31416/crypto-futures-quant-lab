"""Causal feature bundle for B25, shared verbatim by replay and any runtime.

Every array is (bars, symbols) and is knowable at the confirmed close of its own
bar.  Cross-sectional transforms use only the symbols active in the point-in-time
universe at that bar, so a symbol that had not yet listed cannot influence the
standardisation of one that had.
"""
from __future__ import annotations

import hashlib
import json

import numpy as np

from .clock import FUNDING_INTERVAL_MS, HOUR_MS, M15_MS
from .regime import PageHinkleyConfig, classify_regime, page_hinkley
from .statespace import SwitchingDLMConfig, run_switching_dlm
from .volatility import (
    DAY_BARS,
    WEEK_BARS,
    compression_ratio,
    downside_semivolatility,
    ewma_volatility,
    har_components,
    rolling_mean,
    volatility_of_volatility,
)

FACTOR_SYMBOLS = ("BTCUSDT", "ETHUSDT")


class B25FeatureError(RuntimeError):
    pass


def log_return(close: np.ndarray, bars: int) -> np.ndarray:
    out = np.full(close.shape, np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        out[bars:] = np.log(close[bars:] / close[:-bars])
    return out


def cross_sectional_z(
    values: np.ndarray, active: np.ndarray, *, minimum_active: int = 5
) -> np.ndarray:
    """Standardise across the active universe, row by row."""
    usable = active & np.isfinite(values)
    count = usable.sum(axis=1)
    safe = np.where(usable, values, 0.0)
    total = safe.sum(axis=1)
    mean = np.divide(
        total, count, out=np.full(values.shape[0], np.nan), where=count > 0
    )
    deviation = np.where(usable, values - mean[:, None], 0.0)
    variance = np.divide(
        (deviation * deviation).sum(axis=1),
        np.maximum(count - 1, 1),
        out=np.full(values.shape[0], np.nan),
        where=count > 1,
    )
    scale = np.sqrt(variance)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = (values - mean[:, None]) / np.where(
            scale[:, None] > 1e-12, scale[:, None], np.nan
        )
    out[~usable] = np.nan
    out[count < minimum_active] = np.nan
    return np.clip(out, -6.0, 6.0)


def build_feature_bundle(
    panel,
    *,
    dlm_config: SwitchingDLMConfig = SwitchingDLMConfig(),
    break_config: PageHinkleyConfig = PageHinkleyConfig(),
) -> tuple[dict[str, np.ndarray], dict]:
    close = panel.field("close").astype(np.float64)
    high = panel.field("high").astype(np.float64)
    low = panel.field("low").astype(np.float64)
    quote = panel.field("quote_volume").astype(np.float64)
    taker = panel.field("taker_buy_quote").astype(np.float64)
    mark = panel.field("mark_close").astype(np.float64)
    index_price = panel.field("index_close").astype(np.float64)
    premium = panel.field("premium_close").astype(np.float64)
    funding = panel.field("funding_applied").astype(np.float64)
    active = panel.universe_mask()

    for symbol in FACTOR_SYMBOLS:
        if symbol not in panel.symbols:
            raise B25FeatureError(f"missing factor control {symbol}")
    factor_columns = [panel.column_of(symbol) for symbol in FACTOR_SYMBOLS]

    ret_15m = log_return(close, 1)
    factor_returns = ret_15m[:, factor_columns].copy()

    state = run_switching_dlm(ret_15m, factor_returns, config=dlm_config)

    ewma_4h = ewma_volatility(ret_15m, half_life_bars=16)
    ewma_24h = ewma_volatility(ret_15m, half_life_bars=DAY_BARS)
    ewma_7d = ewma_volatility(ret_15m, half_life_bars=WEEK_BARS)
    harmonics = har_components(ret_15m)

    with np.errstate(invalid="ignore", divide="ignore"):
        standardised = ret_15m / np.where(ewma_24h > 1e-12, ewma_24h, np.nan)
    detection = page_hinkley(standardised, config=break_config)

    factor_market = np.nanmean(factor_returns, axis=1)
    factor_drift_series = rolling_mean(
        np.broadcast_to(factor_market[:, None], close.shape).copy(), 4 * DAY_BARS
    )
    factor_volatility = ewma_volatility(
        np.broadcast_to(factor_market[:, None], (close.shape[0], 1)).copy(),
        half_life_bars=DAY_BARS,
    )
    factor_volatility = np.broadcast_to(factor_volatility, close.shape).copy()

    regime_codes = classify_regime(
        break_intensity=detection.break_intensity,
        turbulent_posterior=state.turbulent_posterior,
        factor_drift=factor_drift_series,
        factor_volatility=factor_volatility,
    )

    with np.errstate(invalid="ignore", divide="ignore"):
        flow = 2.0 * taker / np.where(quote > 0, quote, np.nan) - 1.0
        range_fraction = (high - low) / np.maximum(close, 1e-12)
        basis = mark / np.where(index_price > 0, index_price, np.nan) - 1.0

    innovation = state.idiosyncratic_innovation
    features: dict[str, np.ndarray] = {}

    for name, bars in (
        ("return_1h", 4),
        ("return_4h", 16),
        ("return_8h", 32),
        ("return_12h", 48),
        ("return_24h", DAY_BARS),
        ("return_72h", 3 * DAY_BARS),
    ):
        features[name] = log_return(close, bars)

    for name, bars in (
        ("residual_momentum_4h", 16),
        ("residual_momentum_12h", 48),
        ("residual_momentum_24h", DAY_BARS),
    ):
        features[name] = rolling_mean(innovation, bars) * bars

    features["beta_btc_dynamic"] = state.beta_btc
    features["beta_eth_dynamic"] = state.beta_eth
    features["beta_state_uncertainty"] = np.sqrt(
        np.maximum(state.beta_state_uncertainty, 0.0)
    )
    features["idiosyncratic_drift_24h"] = state.idiosyncratic_drift * DAY_BARS
    features["idiosyncratic_drift_uncertainty"] = np.sqrt(
        np.maximum(state.idiosyncratic_drift_uncertainty, 0.0)
    ) * DAY_BARS
    features["innovation_z"] = np.clip(state.innovation_z, -8.0, 8.0)
    features["turbulent_posterior"] = state.turbulent_posterior
    features["break_intensity"] = detection.break_intensity

    features["ewma_vol_4h"] = ewma_4h
    features["ewma_vol_24h"] = ewma_24h
    features["ewma_vol_7d"] = ewma_7d
    features["vol_compression"] = compression_ratio(ewma_4h, ewma_7d)
    features["vol_of_vol"] = volatility_of_volatility(ewma_24h)
    features["downside_semivol_24h"] = downside_semivolatility(ret_15m, DAY_BARS)
    with np.errstate(invalid="ignore", divide="ignore"):
        features["log_rv_daily"] = np.log(
            np.maximum(harmonics["rv_daily"], 1e-16)
        )
        features["log_rv_weekly"] = np.log(
            np.maximum(harmonics["rv_weekly"], 1e-16)
        )
        features["log_rv_monthly"] = np.log(
            np.maximum(harmonics["rv_monthly"], 1e-16)
        )

    features["flow_imbalance_4h"] = rolling_mean(flow, 16)
    features["flow_imbalance_12h"] = rolling_mean(flow, 48)
    features["flow_persistence"] = (
        rolling_mean(flow, 16) - rolling_mean(flow, DAY_BARS)
    )
    features["range_mean_4h"] = rolling_mean(range_fraction, 16)
    features["basis_mark_index"] = basis
    features["premium_close"] = premium
    features["funding_mean_24h"] = rolling_mean(funding, DAY_BARS)
    features["funding_mean_7d"] = rolling_mean(funding, WEEK_BARS)
    with np.errstate(invalid="ignore", divide="ignore"):
        features["log_quote_mean_24h"] = np.log(
            np.maximum(rolling_mean(quote, DAY_BARS), 1.0)
        )
        features["quote_surprise"] = np.log(
            np.maximum(quote, 1.0)
        ) - features["log_quote_mean_24h"]

    # Cross-sectional views: the market factor is removed by construction.
    for name in (
        "residual_momentum_4h",
        "residual_momentum_12h",
        "residual_momentum_24h",
        "flow_imbalance_4h",
        "innovation_z",
        "vol_compression",
    ):
        features[f"xs_{name}"] = cross_sectional_z(features[name], active)

    # Deterministic calendar structure, known in advance and therefore causal.
    into_funding = (panel.opens + M15_MS) % FUNDING_INTERVAL_MS
    to_funding = (FUNDING_INTERVAL_MS - into_funding) % FUNDING_INTERVAL_MS
    phase = 2.0 * np.pi * to_funding / FUNDING_INTERVAL_MS
    features["bars_to_funding_sin"] = np.broadcast_to(
        np.sin(phase)[:, None], close.shape
    ).copy()
    features["bars_to_funding_cos"] = np.broadcast_to(
        np.cos(phase)[:, None], close.shape
    ).copy()
    day_phase = 2.0 * np.pi * ((panel.opens + M15_MS) % 86_400_000) / 86_400_000
    features["hour_sin"] = np.broadcast_to(
        np.sin(day_phase)[:, None], close.shape
    ).copy()
    features["hour_cos"] = np.broadcast_to(
        np.cos(day_phase)[:, None], close.shape
    ).copy()

    features = {
        name: np.asarray(value, dtype=np.float32)
        for name, value in features.items()
    }

    context = {
        "regime_codes": regime_codes,
        "state": state,
        "break_detection": detection,
        "har_components": harmonics,
        "returns_15m": ret_15m,
        "factor_returns": factor_returns,
        "active": active,
        "ewma_vol_24h": ewma_24h,
    }
    registry = {
        name: {
            "shape": list(value.shape),
            "dtype": str(value.dtype),
            "available_at": "confirmed close t",
        }
        for name, value in features.items()
    }
    return features, {"registry": registry, "context": context}


def feature_registry_sha256(registry: dict) -> str:
    return hashlib.sha256(
        json.dumps(registry, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
