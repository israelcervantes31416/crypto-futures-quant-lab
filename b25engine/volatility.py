"""Conditional volatility: EWMA baseline against a HAR-RV challenger.

The mission requires each added component to beat a simpler baseline.  EWMA is
that baseline; HAR-RV is the challenger, fitted causally inside a fold on log
realised variance so the comparison is on forecast quality, not on story.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .clock import DAY_MS, M15_MS

DAY_BARS = DAY_MS // M15_MS  # 96
WEEK_BARS = 7 * DAY_BARS
MONTH_BARS = 30 * DAY_BARS
ANNUALISATION = np.sqrt(DAY_BARS * 365.25)


def rolling_sum(
    values: np.ndarray, window: int, *, minimum_fraction: float = 0.6
) -> np.ndarray:
    """Causal trailing sum over ``window`` bars, NaN until coverage is met."""
    finite = np.isfinite(values)
    safe = np.where(finite, values, 0.0)
    zeros = np.zeros((1, values.shape[1]))
    cumulative = np.vstack([zeros, np.cumsum(safe, axis=0)])
    counts = np.vstack([zeros, np.cumsum(finite, axis=0)])
    sums = cumulative[window:] - cumulative[:-window]
    number = counts[window:] - counts[:-window]
    minimum = max(1, int(np.ceil(window * minimum_fraction)))
    out = np.full(values.shape, np.nan)
    out[window - 1:] = np.where(number >= minimum, sums, np.nan)
    return out


def rolling_mean(
    values: np.ndarray, window: int, *, minimum_fraction: float = 0.6
) -> np.ndarray:
    finite = np.isfinite(values)
    safe = np.where(finite, values, 0.0)
    zeros = np.zeros((1, values.shape[1]))
    cumulative = np.vstack([zeros, np.cumsum(safe, axis=0)])
    counts = np.vstack([zeros, np.cumsum(finite, axis=0)])
    sums = cumulative[window:] - cumulative[:-window]
    number = counts[window:] - counts[:-window]
    minimum = max(1, int(np.ceil(window * minimum_fraction)))
    out = np.full(values.shape, np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        local = np.where(number >= minimum, sums / np.maximum(number, 1), np.nan)
    out[window - 1:] = local
    return out


def ewma_volatility(returns: np.ndarray, *, half_life_bars: int) -> np.ndarray:
    """Adaptive EWMA volatility; gaps hold the last state rather than resetting."""
    alpha = 1.0 - np.exp(np.log(0.5) / float(half_life_bars))
    variance = np.full(returns.shape[1], np.nan)
    out = np.full(returns.shape, np.nan)
    for index in range(returns.shape[0]):
        row = returns[index]
        finite = np.isfinite(row)
        out[index] = np.sqrt(variance)
        if not finite.any():
            continue
        warm = finite & np.isfinite(variance)
        cold = finite & ~np.isfinite(variance)
        variance[warm] = (1.0 - alpha) * variance[warm] + alpha * row[warm] ** 2
        variance[cold] = row[cold] ** 2
    return out


def realised_variance(returns: np.ndarray, window: int) -> np.ndarray:
    return rolling_sum(returns * returns, window)


def har_components(returns: np.ndarray) -> dict[str, np.ndarray]:
    """Daily, weekly and monthly realised variance, all causal at bar t."""
    return {
        "rv_daily": realised_variance(returns, DAY_BARS),
        "rv_weekly": realised_variance(returns, WEEK_BARS) / 7.0,
        "rv_monthly": realised_variance(returns, MONTH_BARS) / 30.0,
    }


def downside_semivolatility(returns: np.ndarray, window: int) -> np.ndarray:
    adverse = np.where(np.isfinite(returns) & (returns < 0.0), returns, 0.0)
    adverse = np.where(np.isfinite(returns), adverse, np.nan)
    return np.sqrt(rolling_sum(adverse * adverse, window))


def volatility_of_volatility(
    volatility: np.ndarray, window: int = WEEK_BARS
) -> np.ndarray:
    with np.errstate(invalid="ignore", divide="ignore"):
        log_vol = np.log(np.maximum(volatility, 1e-12))
    mean = rolling_mean(log_vol, window)
    square = rolling_mean(log_vol * log_vol, window)
    return np.sqrt(np.maximum(square - mean * mean, 0.0))


def compression_ratio(
    fast: np.ndarray, slow: np.ndarray, floor: float = 1e-12
) -> np.ndarray:
    """<1 means volatility is compressing relative to its own longer memory."""
    with np.errstate(invalid="ignore", divide="ignore"):
        return fast / np.maximum(slow, floor)


@dataclass(frozen=True)
class HARModel:
    intercept: float
    coefficients: np.ndarray
    residual_variance: float
    samples: int

    def predict(self, matrix: np.ndarray) -> np.ndarray:
        """Returns a variance forecast, not a log-variance."""
        log_variance = matrix @ self.coefficients + self.intercept
        return np.exp(
            np.clip(log_variance + 0.5 * self.residual_variance, -40.0, 5.0)
        )


def fit_har(
    components: dict[str, np.ndarray],
    forward_variance: np.ndarray,
    rows: np.ndarray,
    *,
    ridge: float = 1.0,
) -> HARModel:
    """Ridge on log RV: log RV_forward ~ log RV_d + log RV_w + log RV_m."""
    with np.errstate(invalid="ignore", divide="ignore"):
        matrix = np.column_stack(
            [
                np.log(np.maximum(components[name][rows].reshape(-1), 1e-16))
                for name in ("rv_daily", "rv_weekly", "rv_monthly")
            ]
        )
        target = np.log(np.maximum(forward_variance[rows].reshape(-1), 1e-16))
    valid = np.isfinite(matrix).all(axis=1) & np.isfinite(target)
    x = matrix[valid]
    y = target[valid]
    if x.shape[0] < 2_000:
        raise ValueError(f"insufficient HAR samples: {x.shape[0]}")
    intercept = float(np.mean(y))
    centred_y = y - intercept
    means = x.mean(axis=0)
    centred_x = x - means
    gram = centred_x.T @ centred_x + np.eye(x.shape[1]) * float(ridge)
    coefficients = np.linalg.solve(gram, centred_x.T @ centred_y)
    residual = centred_y - centred_x @ coefficients
    return HARModel(
        intercept=float(intercept - means @ coefficients),
        coefficients=coefficients,
        residual_variance=float(np.var(residual)),
        samples=int(x.shape[0]),
    )


def har_design(components: dict[str, np.ndarray], rows: np.ndarray) -> np.ndarray:
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.column_stack(
            [
                np.log(np.maximum(components[name][rows].reshape(-1), 1e-16))
                for name in ("rv_daily", "rv_weekly", "rv_monthly")
            ]
        )


def stop_probability(
    *,
    stop_fraction: np.ndarray,
    horizon_volatility: np.ndarray,
    drift: np.ndarray | None = None,
) -> np.ndarray:
    """First-passage probability of a driftless-to-mildly-drifting barrier.

    A Brownian first-passage approximation to a single absorbing barrier at
    ``-stop_fraction``: P(min < -s) ~ 2 * Phi(-s / sigma_h) for zero drift, adjusted
    by the drift term.  It is an approximation and is labelled as one; it is used to
    price the hold decision, never to claim an exact stop-out rate.
    """
    sigma = np.maximum(horizon_volatility, 1e-9)
    barrier = np.maximum(stop_fraction, 1e-9)
    z = barrier / sigma
    if drift is not None:
        z = (barrier + np.where(np.isfinite(drift), drift, 0.0)) / sigma
    return np.clip(2.0 * normal_cdf_array(-z), 0.0, 1.0)


def normal_cdf_array(value: np.ndarray) -> np.ndarray:
    """Vectorised standard normal CDF via Abramowitz-Stegun 7.1.26 (|err| < 1.5e-7).

    numpy has no ``erf``, and ``np.vectorize`` over a 7.5-million-element panel is
    minutes of pure Python; this is one pass of arithmetic.
    """
    x = np.asarray(value, dtype=np.float64) / np.sqrt(2.0)
    sign = np.sign(x)
    ax = np.abs(x)
    t = 1.0 / (1.0 + 0.3275911 * ax)
    polynomial = t * (
        0.254829592
        + t
        * (
            -0.284496736
            + t * (1.421413741 + t * (-1.453152027 + t * 1.061405429))
        )
    )
    erf = sign * (1.0 - polynomial * np.exp(-ax * ax))
    return 0.5 * (1.0 + erf)
