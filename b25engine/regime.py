"""Structural-break detection and regime posterior.

A two-sided Page-Hinkley detector runs online on standardised returns and yields a
break intensity; combined with the switching-DLM turbulence posterior and the
causal factor drift it produces a regime label that is allowed to say
``TRANSITION`` or ``UNKNOWN``.  Neither of those is tradable: the mission is
explicit that not every period has to be classified as operable.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

TREND_UP = "TREND_UP"
TREND_DOWN = "TREND_DOWN"
RANGE = "RANGE"
TRANSITION = "TRANSITION"
UNKNOWN = "UNKNOWN"

TRADABLE_REGIMES = (TREND_UP, TREND_DOWN, RANGE)
REGIME_CODES = {
    UNKNOWN: 0,
    TRANSITION: 1,
    RANGE: 2,
    TREND_UP: 3,
    TREND_DOWN: 4,
}
REGIME_NAMES = {code: name for name, code in REGIME_CODES.items()}


@dataclass(frozen=True)
class PageHinkleyConfig:
    #: Tolerated drift per bar, in standard deviations.
    tolerance: float = 0.25
    #: Forgetting factor applied to the cumulative statistic each bar.
    decay: float = 0.9995
    #: Statistic value treated as a full-strength break.
    saturation: float = 12.0


@dataclass(frozen=True)
class BreakDetection:
    upward_statistic: np.ndarray
    downward_statistic: np.ndarray
    break_intensity: np.ndarray


def page_hinkley(
    standardised: np.ndarray, *, config: PageHinkleyConfig = PageHinkleyConfig()
) -> BreakDetection:
    """Two-sided cumulative-sum detector, causal and gap-tolerant."""
    bars, symbols = standardised.shape
    upward = np.zeros(symbols)
    downward = np.zeros(symbols)
    out_up = np.full((bars, symbols), np.nan)
    out_down = np.full((bars, symbols), np.nan)
    for index in range(bars):
        out_up[index] = upward
        out_down[index] = downward
        row = standardised[index]
        finite = np.isfinite(row)
        if not finite.any():
            continue
        value = np.where(finite, row, 0.0)
        upward = np.where(
            finite,
            np.maximum(0.0, config.decay * upward + value - config.tolerance),
            upward,
        )
        downward = np.where(
            finite,
            np.maximum(0.0, config.decay * downward - value - config.tolerance),
            downward,
        )
    intensity = np.clip(
        np.fmax(out_up, out_down) / config.saturation, 0.0, 1.0
    )
    return BreakDetection(out_up, out_down, intensity)


def classify_regime(
    *,
    break_intensity: np.ndarray,
    turbulent_posterior: np.ndarray,
    factor_drift: np.ndarray,
    factor_volatility: np.ndarray,
    trend_threshold: float = 0.35,
    transition_threshold: float = 0.55,
) -> np.ndarray:
    """Integer regime codes.  UNKNOWN whenever the inputs are not yet formed."""
    codes = np.full(break_intensity.shape, REGIME_CODES[UNKNOWN], dtype=np.int8)
    usable = (
        np.isfinite(break_intensity)
        & np.isfinite(turbulent_posterior)
        & np.isfinite(factor_drift)
        & np.isfinite(factor_volatility)
        & (factor_volatility > 0.0)
    )
    with np.errstate(invalid="ignore", divide="ignore"):
        signal = np.where(usable, factor_drift / np.maximum(factor_volatility, 1e-12), np.nan)
    breaking = usable & (
        (break_intensity >= transition_threshold) | (turbulent_posterior >= 0.80)
    )
    codes[usable] = REGIME_CODES[RANGE]
    codes[usable & (signal >= trend_threshold)] = REGIME_CODES[TREND_UP]
    codes[usable & (signal <= -trend_threshold)] = REGIME_CODES[TREND_DOWN]
    codes[breaking] = REGIME_CODES[TRANSITION]
    return codes


def tradable_mask(regime_codes: np.ndarray) -> np.ndarray:
    allowed = {REGIME_CODES[name] for name in TRADABLE_REGIMES}
    return np.isin(regime_codes, list(allowed))


def regime_contract(config: PageHinkleyConfig) -> dict:
    return {
        "break_detector": "two-sided Page-Hinkley on standardised returns",
        "tolerance_sigma": config.tolerance,
        "decay": config.decay,
        "saturation": config.saturation,
        "regime_labels": sorted(REGIME_CODES),
        "tradable_regimes": list(TRADABLE_REGIMES),
        "non_tradable_regimes": [TRANSITION, UNKNOWN],
        "turbulence_source": "switching DLM posterior",
    }
