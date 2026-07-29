"""Dimensionally coherent causal probabilistic regime model.

B25 compared a four-day drift with one-bar volatility.  B26 instead expresses
trend as a same-horizon signal-to-noise ratio and every remaining input is
dimensionless.  The observation likelihood is combined with a persistent
Markov prior; no future return is used to form a posterior.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

REGIMES = (
    "TREND_UP",
    "TREND_DOWN",
    "RANGE",
    "BREAKOUT",
    "VOLATILITY_EXPANSION",
    "STRESS",
    "TRANSITION",
    "UNKNOWN",
)
REGIME_INDEX = {name: index for index, name in enumerate(REGIMES)}


@dataclass(frozen=True)
class RegimeConfig:
    trend_horizon_bars: int = 4 * 96
    short_volatility_bars: int = 16
    long_volatility_bars: int = 4 * 96
    persistence: float = 0.975
    minimum_observations_fraction: float = 0.90
    stress_nontradable_probability: float = 0.55
    transition_nontradable_probability: float = 0.50
    unknown_nontradable_probability: float = 0.40


@dataclass(frozen=True)
class RegimePosterior:
    probabilities: np.ndarray
    labels: np.ndarray
    tradable: np.ndarray
    diagnostics: dict


def _rolling_sum(values: np.ndarray, window: int) -> tuple[np.ndarray, np.ndarray]:
    finite = np.isfinite(values)
    safe = np.where(finite, values, 0.0)
    prefix = np.vstack(
        [np.zeros((1, values.shape[1])), np.cumsum(safe, axis=0)]
    )
    counts = np.vstack(
        [np.zeros((1, values.shape[1]), dtype=np.int64), np.cumsum(finite, axis=0)]
    )
    out = np.full(values.shape, np.nan)
    n = np.zeros(values.shape, dtype=np.int64)
    out[window - 1 :] = prefix[window:] - prefix[:-window]
    n[window - 1 :] = counts[window:] - counts[:-window]
    return out, n


def _rolling_rms(values: np.ndarray, window: int) -> tuple[np.ndarray, np.ndarray]:
    total, count = _rolling_sum(values * values, window)
    with np.errstate(invalid="ignore", divide="ignore"):
        rms = np.sqrt(total / np.maximum(count, 1))
    return rms, count


def _rolling_efficiency(values: np.ndarray, window: int) -> np.ndarray:
    displacement, count = _rolling_sum(values, window)
    path, _ = _rolling_sum(np.abs(values), window)
    with np.errstate(invalid="ignore", divide="ignore"):
        efficiency = np.abs(displacement) / np.maximum(path, 1e-12)
    efficiency[count < window] = np.nan
    return np.clip(efficiency, 0.0, 1.0)


def _robust_z(values: np.ndarray, window: int) -> np.ndarray:
    total, count = _rolling_sum(values, window)
    square, _ = _rolling_sum(values * values, window)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = total / np.maximum(count, 1)
        variance = np.maximum(square / np.maximum(count, 1) - mean * mean, 0.0)
        z = (values - mean) / np.sqrt(np.maximum(variance, 1e-12))
    z[count < window] = np.nan
    return np.clip(z, -8.0, 8.0)


def _safe_feature(value: np.ndarray | None, shape: tuple[int, int]) -> np.ndarray:
    if value is None:
        return np.zeros(shape, dtype=np.float64)
    out = np.asarray(value, dtype=np.float64)
    if out.shape != shape:
        raise ValueError(f"regime feature shape mismatch: {out.shape} != {shape}")
    return np.nan_to_num(out, nan=0.0, posinf=8.0, neginf=-8.0)


def infer_regime(
    returns_15m: np.ndarray,
    *,
    active: np.ndarray,
    break_intensity: np.ndarray | None = None,
    turbulent_posterior: np.ndarray | None = None,
    funding_stress: np.ndarray | None = None,
    basis_stress: np.ndarray | None = None,
    open_interest_shock: np.ndarray | None = None,
    liquidity_deterioration: np.ndarray | None = None,
    config: RegimeConfig = RegimeConfig(),
) -> RegimePosterior:
    returns = np.asarray(returns_15m, dtype=np.float64)
    active = np.asarray(active, dtype=bool)
    if returns.ndim != 2 or active.shape != returns.shape:
        raise ValueError("regime inputs must be matching (bars, symbols) arrays")
    shape = returns.shape
    trend_sum, trend_count = _rolling_sum(
        returns, config.trend_horizon_bars
    )
    trend_rms, _ = _rolling_rms(returns, config.trend_horizon_bars)
    with np.errstate(invalid="ignore", divide="ignore"):
        trend_snr = trend_sum / np.maximum(
            trend_rms * np.sqrt(config.trend_horizon_bars), 1e-12
        )
    trend_snr = np.clip(trend_snr, -6.0, 6.0)
    efficiency = _rolling_efficiency(returns, config.trend_horizon_bars)
    short_vol, short_count = _rolling_rms(
        returns, config.short_volatility_bars
    )
    long_vol, _ = _rolling_rms(returns, config.long_volatility_bars)
    with np.errstate(invalid="ignore", divide="ignore"):
        vol_ratio = short_vol / np.maximum(long_vol, 1e-12)
    vol_ratio = np.clip(vol_ratio, 0.0, 8.0)
    jump = np.abs(_robust_z(returns, config.long_volatility_bars))
    break_value = np.clip(
        _safe_feature(break_intensity, shape), 0.0, 1.0
    )
    turbulence = np.clip(
        _safe_feature(turbulent_posterior, shape), 0.0, 1.0
    )
    funding = np.abs(_safe_feature(funding_stress, shape))
    basis = np.abs(_safe_feature(basis_stress, shape))
    oi = np.abs(_safe_feature(open_interest_shock, shape))
    liquidity = np.maximum(
        _safe_feature(liquidity_deterioration, shape), 0.0
    )
    enough = (
        trend_count
        >= int(
            np.ceil(
                config.trend_horizon_bars
                * config.minimum_observations_fraction
            )
        )
    ) & (
        short_count
        >= int(
            np.ceil(
                config.short_volatility_bars
                * config.minimum_observations_fraction
            )
        )
    )

    scores = np.zeros((*shape, len(REGIMES)), dtype=np.float64)
    positive = np.maximum(trend_snr, 0.0)
    negative = np.maximum(-trend_snr, 0.0)
    directional = np.nan_to_num(efficiency, nan=0.0)
    expansion = np.maximum(vol_ratio - 1.0, 0.0)
    compression = np.maximum(1.0 - vol_ratio, 0.0)
    stress_signal = (
        1.6 * turbulence
        + 0.45 * np.clip(funding, 0.0, 6.0)
        + 0.35 * np.clip(basis, 0.0, 6.0)
        + 0.55 * np.clip(oi, 0.0, 6.0)
        + 0.55 * np.clip(liquidity, 0.0, 6.0)
    )
    scores[..., REGIME_INDEX["TREND_UP"]] = (
        1.35 * positive + 1.50 * directional - 0.35 * stress_signal
    )
    scores[..., REGIME_INDEX["TREND_DOWN"]] = (
        1.35 * negative + 1.50 * directional - 0.35 * stress_signal
    )
    scores[..., REGIME_INDEX["RANGE"]] = (
        1.80 * (1.0 - directional)
        + 0.65 * compression
        - 0.30 * np.abs(trend_snr)
    )
    scores[..., REGIME_INDEX["BREAKOUT"]] = (
        0.75 * np.abs(trend_snr)
        + 1.10 * expansion
        + 0.45 * jump
        + 0.80 * break_value
    )
    scores[..., REGIME_INDEX["VOLATILITY_EXPANSION"]] = (
        1.70 * expansion + 0.65 * jump + 0.35 * break_value
    )
    scores[..., REGIME_INDEX["STRESS"]] = stress_signal
    scores[..., REGIME_INDEX["TRANSITION"]] = (
        2.10 * break_value
        + 0.50 * np.abs(vol_ratio - 1.0)
        + 0.30 * turbulence
    )
    scores[..., REGIME_INDEX["UNKNOWN"]] = np.where(enough & active, -2.0, 8.0)
    scores[~active, :] = -8.0
    scores[~active, REGIME_INDEX["UNKNOWN"]] = 8.0

    maximum = np.nanmax(scores, axis=-1, keepdims=True)
    likelihood = np.exp(np.nan_to_num(scores - maximum, nan=-20.0))
    likelihood /= np.maximum(likelihood.sum(axis=-1, keepdims=True), 1e-15)
    posterior = np.zeros_like(likelihood)
    uniform = np.full(len(REGIMES), 1.0 / len(REGIMES))
    for column in range(shape[1]):
        previous = uniform.copy()
        for row in range(shape[0]):
            prior = config.persistence * previous + (
                1.0 - config.persistence
            ) * uniform
            current = likelihood[row, column] * prior
            total = current.sum()
            if not np.isfinite(total) or total <= 0.0:
                current = uniform.copy()
            else:
                current /= total
            posterior[row, column] = current
            previous = current

    labels = np.argmax(posterior, axis=-1).astype(np.int8)
    tradable = (
        active
        & (
            posterior[..., REGIME_INDEX["STRESS"]]
            < config.stress_nontradable_probability
        )
        & (
            posterior[..., REGIME_INDEX["TRANSITION"]]
            < config.transition_nontradable_probability
        )
        & (
            posterior[..., REGIME_INDEX["UNKNOWN"]]
            < config.unknown_nontradable_probability
        )
    )
    counts = {
        name: int(np.count_nonzero(labels[active] == index))
        for name, index in REGIME_INDEX.items()
    }
    diagnostics = {
        "regimes": list(REGIMES),
        "counts_active": counts,
        "nonzero_states": int(sum(value > 0 for value in counts.values())),
        "trend_horizon_bars": config.trend_horizon_bars,
        "trend_and_volatility_same_horizon": True,
        "dimensionless_inputs": [
            "same-horizon trend signal-to-noise",
            "directional efficiency",
            "short/long volatility ratio",
            "standardised jump",
            "posterior break intensity",
            "standardised funding/basis/OI/liquidity stress",
        ],
        "maximum_probability_error": float(
            np.max(np.abs(posterior.sum(axis=-1) - 1.0))
        ),
        "tradable_share": float(tradable[active].mean()) if active.any() else 0.0,
    }
    return RegimePosterior(
        probabilities=posterior.astype(np.float32),
        labels=labels,
        tradable=tradable,
        diagnostics=diagnostics,
    )

