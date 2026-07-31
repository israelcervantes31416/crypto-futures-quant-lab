"""Small causal feature library for the bounded B32 search."""
from __future__ import annotations

import numpy as np

STEPS_PER_DAY = 6


def lagged_return(price: np.ndarray, lookback: int) -> np.ndarray:
    out = np.full_like(price, np.nan, dtype=np.float64)
    if lookback <= 0 or lookback >= price.shape[0]:
        return out
    with np.errstate(divide="ignore", invalid="ignore"):
        out[lookback:] = np.log(price[lookback:] / price[:-lookback])
    return out


def one_step_returns(price: np.ndarray) -> np.ndarray:
    out = np.full_like(price, np.nan, dtype=np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        out[1:] = np.log(price[1:] / price[:-1])
    return out


def rolling_std(values: np.ndarray, window: int) -> np.ndarray:
    """Past-and-current rolling standard deviation with explicit missingness."""
    finite = np.isfinite(values)
    clean = np.where(finite, values, 0.0)
    zeros = np.zeros((1, values.shape[1]), dtype=np.float64)
    count = np.vstack([zeros, np.cumsum(finite, axis=0)])
    total = np.vstack([zeros, np.cumsum(clean, axis=0)])
    square = np.vstack([zeros, np.cumsum(clean * clean, axis=0)])
    out = np.full_like(values, np.nan, dtype=np.float64)
    if window > values.shape[0]:
        return out
    n = count[window:] - count[:-window]
    s = total[window:] - total[:-window]
    ss = square[window:] - square[:-window]
    variance = (ss - s * s / np.maximum(n, 1.0)) / np.maximum(n - 1.0, 1.0)
    valid = n >= max(4, window // 2)
    out[window - 1 :] = np.where(valid, np.sqrt(np.maximum(variance, 0.0)), np.nan)
    return out


def rolling_sum(values: np.ndarray, window: int) -> np.ndarray:
    finite = np.isfinite(values)
    clean = np.where(finite, values, 0.0)
    zeros = np.zeros((1, values.shape[1]), dtype=np.float64)
    cumulative = np.vstack([zeros, np.cumsum(clean, axis=0)])
    counts = np.vstack([zeros, np.cumsum(finite, axis=0)])
    out = np.full_like(values, np.nan, dtype=np.float64)
    if window > values.shape[0]:
        return out
    sums = cumulative[window:] - cumulative[:-window]
    n = counts[window:] - counts[:-window]
    out[window - 1 :] = np.where(n >= max(2, window // 4), sums, np.nan)
    return out


class FeatureCache:
    """Memoize the finite set of causal features shared by thousands of trials."""

    def __init__(self, close: np.ndarray, quote_volume: np.ndarray):
        self.close = np.asarray(close, dtype=np.float64)
        self.quote_volume = np.asarray(quote_volume, dtype=np.float64)
        self._returns: dict[int, np.ndarray] = {}
        self._volatility: dict[int, np.ndarray] = {}
        self._trend: dict[tuple[int, int], np.ndarray] = {}
        self._liquidity: np.ndarray | None = None
        self._one = one_step_returns(self.close)

    def returns(self, days: int) -> np.ndarray:
        if days not in self._returns:
            self._returns[days] = lagged_return(self.close, days * STEPS_PER_DAY)
        return self._returns[days]

    def volatility(self, days: int) -> np.ndarray:
        if days not in self._volatility:
            self._volatility[days] = rolling_std(
                self._one, days * STEPS_PER_DAY
            )
        return self._volatility[days]

    def trend_strength(self, lookback_days: int, volatility_days: int) -> np.ndarray:
        key = (lookback_days, volatility_days)
        if key not in self._trend:
            scale = self.volatility(volatility_days) * np.sqrt(
                lookback_days * STEPS_PER_DAY
            )
            with np.errstate(divide="ignore", invalid="ignore"):
                self._trend[key] = self.returns(lookback_days) / scale
        return self._trend[key]

    def liquidity(self) -> np.ndarray:
        if self._liquidity is None:
            self._liquidity = rolling_sum(
                self.quote_volume, 30 * STEPS_PER_DAY
            )
        return self._liquidity
