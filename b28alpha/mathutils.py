"""Small NumPy-only causal numerical helpers."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


def lag(values: np.ndarray, bars: int) -> np.ndarray:
    out = np.full(values.shape, np.nan, dtype=np.float64)
    if bars == 0:
        return np.asarray(values, dtype=np.float64).copy()
    out[bars:] = values[:-bars]
    return out


def log_return(prices: np.ndarray, bars: int) -> np.ndarray:
    previous = lag(prices, bars)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.log(prices / previous)


def rolling_sum(values: np.ndarray, window: int, *, minimum: int | None = None) -> np.ndarray:
    minimum = window if minimum is None else int(minimum)
    finite = np.isfinite(values)
    safe = np.where(finite, values, 0.0)
    prefix = np.vstack(
        [np.zeros((1, values.shape[1])), np.cumsum(safe, axis=0)]
    )
    counts = np.vstack(
        [
            np.zeros((1, values.shape[1]), dtype=np.int64),
            np.cumsum(finite, axis=0),
        ]
    )
    out = np.full(values.shape, np.nan, dtype=np.float64)
    out[window - 1 :] = prefix[window:] - prefix[:-window]
    observed = np.zeros(values.shape, dtype=np.int64)
    observed[window - 1 :] = counts[window:] - counts[:-window]
    out[observed < minimum] = np.nan
    return out


def rolling_mean(
    values: np.ndarray, window: int, *, minimum: int | None = None
) -> np.ndarray:
    minimum = window if minimum is None else int(minimum)
    finite = np.isfinite(values)
    total = rolling_sum(values, window, minimum=minimum)
    counts = rolling_sum(
        finite.astype(np.float64), window, minimum=minimum
    )
    with np.errstate(invalid="ignore", divide="ignore"):
        return total / counts


def rolling_std(
    values: np.ndarray, window: int, *, minimum: int | None = None
) -> np.ndarray:
    mean = rolling_mean(values, window, minimum=minimum)
    square = rolling_mean(values * values, window, minimum=minimum)
    with np.errstate(invalid="ignore"):
        return np.sqrt(np.maximum(square - mean * mean, 0.0))


def ewma(values: np.ndarray, alpha: float) -> np.ndarray:
    out = np.full(values.shape, np.nan, dtype=np.float64)
    state = np.full(values.shape[1], np.nan, dtype=np.float64)
    for index in range(values.shape[0]):
        row = values[index]
        observed = np.isfinite(row)
        initial = observed & ~np.isfinite(state)
        state[initial] = row[initial]
        update = observed & np.isfinite(state)
        state[update] = (
            (1.0 - alpha) * state[update] + alpha * row[update]
        )
        out[index] = state
    return out


def trailing_z(values: np.ndarray, window: int) -> np.ndarray:
    mean = rolling_mean(values, window, minimum=max(16, window // 2))
    scale = rolling_std(values, window, minimum=max(16, window // 2))
    with np.errstate(invalid="ignore", divide="ignore"):
        out = (values - mean) / np.where(scale > 1e-12, scale, np.nan)
    return np.clip(out, -8.0, 8.0)


def normal_cdf_approx(z: np.ndarray) -> np.ndarray:
    clipped = np.clip(1.702 * z, -40.0, 40.0)
    return 1.0 / (1.0 + np.exp(-clipped))


@dataclass(frozen=True)
class RidgeFit:
    coefficient: np.ndarray
    center: np.ndarray
    scale: np.ndarray
    residual_std: float
    observations: int

    def predict(self, values: np.ndarray) -> np.ndarray:
        standardized = np.clip(
            (values - self.center) / self.scale, -12.0, 12.0
        )
        return np.column_stack(
            [np.ones(standardized.shape[0]), standardized]
        ) @ self.coefficient


def fit_ridge(
    values: np.ndarray,
    target: np.ndarray,
    *,
    penalty: float,
    minimum_observations: int = 500,
) -> RidgeFit:
    valid = np.isfinite(target) & np.all(np.isfinite(values), axis=1)
    x = np.asarray(values[valid], dtype=np.float64)
    y = np.asarray(target[valid], dtype=np.float64)
    if y.size < minimum_observations:
        raise RuntimeError(
            f"ridge fit has {y.size} observations, needs {minimum_observations}"
        )
    center = np.median(x, axis=0)
    mad = np.median(np.abs(x - center), axis=0) * 1.4826
    standard = np.std(x, axis=0)
    scale = np.where(mad > 1e-10, mad, np.where(standard > 1e-10, standard, 1.0))
    z = np.clip((x - center) / scale, -12.0, 12.0)
    design = np.column_stack([np.ones(z.shape[0]), z])
    gram = design.T @ design
    ridge = np.eye(gram.shape[0]) * float(penalty)
    ridge[0, 0] = 0.0
    coefficient = np.linalg.solve(gram + ridge, design.T @ y)
    residual = y - design @ coefficient
    residual_std = float(
        max(np.sqrt(np.mean(residual * residual)), 1e-8)
    )
    return RidgeFit(
        coefficient=coefficient,
        center=center,
        scale=scale,
        residual_std=residual_std,
        observations=int(y.size),
    )


def flatten_rows(
    features: tuple[np.ndarray, ...],
    rows: np.ndarray,
) -> np.ndarray:
    return np.column_stack(
        [np.asarray(feature[rows], dtype=np.float64).reshape(-1) for feature in features]
    )
