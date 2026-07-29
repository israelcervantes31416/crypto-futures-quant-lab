"""Multiplicity control: CSCV PBO, Deflated Sharpe, Reality Check, block bootstrap.

B24 reported a field named ``probability_of_backtest_overfitting_proxy`` computed
by leave-one-fold-out selection ranking.  That statistic is not PBO and was not
labelled as an approximation of a different estimator.  Here the combinatorially
symmetric cross-validation estimator of Bailey, Borwein, Lopez de Prado and Zhu
is implemented as specified; when its structural requirements are not met the
function refuses to return a number rather than renaming a proxy.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from math import erf, exp, lgamma, log, sqrt

import numpy as np

EULER_MASCHERONI = 0.5772156649015329


def normal_cdf(value: float) -> float:
    return 0.5 * (1.0 + erf(value / sqrt(2.0)))


def normal_ppf(probability: float) -> float:
    """Acklam's rational approximation; accurate to ~1e-9 over (0,1)."""
    if not 0.0 < probability < 1.0:
        raise ValueError("probability must be in (0,1)")
    a = (
        -3.969683028665376e01,
        2.209460984245205e02,
        -2.759285104469687e02,
        1.383577518672690e02,
        -3.066479806614716e01,
        2.506628277459239e00,
    )
    b = (
        -5.447609879822406e01,
        1.615858368580409e02,
        -1.556989798598866e02,
        6.680131188771972e01,
        -1.328068155288572e01,
    )
    c = (
        -7.784894002430293e-03,
        -3.223964580411365e-01,
        -2.400758277161838e00,
        -2.549732539343734e00,
        4.374664141464968e00,
        2.938163982698783e00,
    )
    d = (
        7.784695709041462e-03,
        3.224671290700398e-01,
        2.445134137142996e00,
        3.754408661907416e00,
    )
    low, high = 0.02425, 1.0 - 0.02425
    if probability < low:
        q = sqrt(-2.0 * log(probability))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / (
            (((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0
        )
    if probability > high:
        q = sqrt(-2.0 * log(1.0 - probability))
        return -(
            ((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]
        ) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    q = probability - 0.5
    r = q * q
    return (
        (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q
    ) / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0)


class B25StatsError(RuntimeError):
    pass


# --------------------------------------------------------------------------
# CSCV probability of backtest overfitting
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class CSCVResult:
    method: str
    probability_of_backtest_overfitting: float
    combinations: int
    slices: int
    trials: int
    median_logit: float
    performance_degradation_slope: float
    detail: list[dict]


def _sharpe(values: np.ndarray) -> float:
    if values.size < 2:
        return float("nan")
    scale = float(np.std(values, ddof=1))
    if not np.isfinite(scale) or scale <= 0.0:
        return 0.0 if float(np.mean(values)) == 0.0 else float("inf") * np.sign(
            float(np.mean(values))
        )
    return float(np.mean(values) / scale)


def cscv_pbo(performance: np.ndarray, *, slices: int = 8) -> CSCVResult:
    """Combinatorially symmetric cross-validation PBO.

    ``performance`` is (T, N): T contiguous time slices by N registered trials.
    The estimator needs an even number of slices, at least two trials, and slices
    long enough for a Sharpe ratio to mean anything.
    """
    matrix = np.asarray(performance, dtype=np.float64)
    if matrix.ndim != 2:
        raise B25StatsError("performance must be a (time, trials) matrix")
    periods, trials = matrix.shape
    if trials < 2:
        raise B25StatsError("CSCV PBO requires at least two registered trials")
    if slices % 2:
        raise B25StatsError("CSCV requires an even number of slices")
    if periods < slices * 4:
        raise B25StatsError(
            f"CSCV needs >= {slices * 4} periods for {slices} slices, got {periods}"
        )
    bounds = np.linspace(0, periods, slices + 1).astype(int)
    blocks = [matrix[bounds[i]: bounds[i + 1]] for i in range(slices)]
    half = slices // 2
    detail: list[dict] = []
    logits: list[float] = []
    pairs: list[tuple[float, float]] = []
    for chosen in combinations(range(slices), half):
        inside = set(chosen)
        in_sample = np.vstack([blocks[i] for i in sorted(inside)])
        out_sample = np.vstack(
            [blocks[i] for i in range(slices) if i not in inside]
        )
        in_sharpe = np.array([_sharpe(in_sample[:, n]) for n in range(trials)])
        out_sharpe = np.array([_sharpe(out_sample[:, n]) for n in range(trials)])
        if not np.isfinite(in_sharpe).any():
            continue
        best = int(np.nanargmax(np.where(np.isfinite(in_sharpe), in_sharpe, -np.inf)))
        finite = np.isfinite(out_sharpe)
        if not finite.any():
            continue
        ranks = np.full(trials, np.nan)
        order = np.argsort(np.where(finite, out_sharpe, -np.inf))
        ranks[order] = np.arange(1, trials + 1)
        relative = float(ranks[best] / (trials + 1.0))
        relative = min(max(relative, 1e-6), 1.0 - 1e-6)
        logit = log(relative / (1.0 - relative))
        logits.append(logit)
        pairs.append((float(in_sharpe[best]), float(out_sharpe[best])))
        detail.append(
            {
                "in_sample_blocks": sorted(inside),
                "selected_trial": best,
                "in_sample_sharpe": float(in_sharpe[best]),
                "out_of_sample_sharpe": float(out_sharpe[best]),
                "relative_rank": relative,
                "logit": logit,
            }
        )
    if not logits:
        raise B25StatsError("no usable CSCV combination")
    array = np.asarray(logits)
    slope = float("nan")
    if len(pairs) > 2:
        inside_values = np.array([row[0] for row in pairs])
        outside_values = np.array([row[1] for row in pairs])
        usable = np.isfinite(inside_values) & np.isfinite(outside_values)
        if usable.sum() > 2 and np.std(inside_values[usable]) > 1e-12:
            slope = float(
                np.polyfit(inside_values[usable], outside_values[usable], 1)[0]
            )
    return CSCVResult(
        method="CSCV_PBO_BAILEY_BORWEIN_LOPEZDEPRADO_ZHU",
        probability_of_backtest_overfitting=float(np.mean(array <= 0.0)),
        combinations=len(logits),
        slices=slices,
        trials=trials,
        median_logit=float(np.median(array)),
        performance_degradation_slope=slope,
        detail=detail[:40],
    )


# --------------------------------------------------------------------------
# Deflated Sharpe ratio
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class DeflatedSharpe:
    observed_sharpe: float
    expected_maximum_sharpe: float
    deflated_sharpe_ratio: float
    trials: int
    observations: int
    skewness: float
    kurtosis: float
    variance_of_trial_sharpes: float


def deflated_sharpe_ratio(
    returns: np.ndarray, *, trial_sharpes: np.ndarray, observations: int | None = None
) -> DeflatedSharpe:
    """Bailey and Lopez de Prado (2014) deflated Sharpe ratio.

    ``returns`` are the selected strategy's per-period returns (not annualised).
    ``trial_sharpes`` are the per-period Sharpe ratios of *every* registered trial,
    which is what makes the deflation honest: hiding attempts inflates the DSR.
    """
    series = np.asarray(returns, dtype=np.float64)
    series = series[np.isfinite(series)]
    count = int(observations if observations is not None else series.size)
    if count < 20:
        raise B25StatsError("deflated Sharpe needs at least 20 observations")
    scale = float(np.std(series, ddof=1))
    if scale <= 0.0:
        raise B25StatsError("degenerate return series")
    sharpe = float(np.mean(series) / scale)
    centred = (series - np.mean(series)) / scale
    skewness = float(np.mean(centred**3))
    kurtosis = float(np.mean(centred**4))

    sharpes = np.asarray(trial_sharpes, dtype=np.float64)
    sharpes = sharpes[np.isfinite(sharpes)]
    trials = int(sharpes.size)
    if trials < 2:
        raise B25StatsError("deflation requires at least two registered trials")
    variance = float(np.var(sharpes, ddof=1))
    if variance <= 0.0:
        variance = float(max(np.var(sharpes), 1e-12))
    root = sqrt(variance)
    expected_maximum = root * (
        (1.0 - EULER_MASCHERONI) * normal_ppf(1.0 - 1.0 / trials)
        + EULER_MASCHERONI * normal_ppf(1.0 - 1.0 / (trials * exp(1.0)))
    )
    denominator = sqrt(
        max(1.0 - skewness * sharpe + (kurtosis - 1.0) / 4.0 * sharpe * sharpe, 1e-12)
    )
    statistic = (sharpe - expected_maximum) * sqrt(count - 1) / denominator
    return DeflatedSharpe(
        observed_sharpe=sharpe,
        expected_maximum_sharpe=float(expected_maximum),
        deflated_sharpe_ratio=float(normal_cdf(statistic)),
        trials=trials,
        observations=count,
        skewness=skewness,
        kurtosis=kurtosis,
        variance_of_trial_sharpes=variance,
    )


# --------------------------------------------------------------------------
# Block bootstrap and White's Reality Check
# --------------------------------------------------------------------------


def _circular_block_indices(
    periods: int, block: int, generator: np.random.Generator
) -> np.ndarray:
    starts = generator.integers(0, periods, size=int(np.ceil(periods / block)))
    offsets = np.arange(block)
    draw = (starts[:, None] + offsets[None, :]).reshape(-1) % periods
    return draw[:periods]


def block_bootstrap_interval(
    values: np.ndarray,
    *,
    block: int = 20,
    resamples: int = 2_000,
    seed: int = 20260728,
    probability: float = 0.90,
) -> dict:
    """Circular block bootstrap confidence interval for the mean."""
    series = np.asarray(values, dtype=np.float64)
    series = series[np.isfinite(series)]
    if series.size < block * 3:
        raise B25StatsError("series too short for the requested block length")
    generator = np.random.default_rng(seed)
    means = np.empty(resamples)
    for index in range(resamples):
        draw = _circular_block_indices(series.size, block, generator)
        means[index] = series[draw].mean()
    tail = (1.0 - probability) / 2.0
    return {
        "method": "CIRCULAR_BLOCK_BOOTSTRAP",
        "block_length": block,
        "resamples": resamples,
        "seed": seed,
        "mean": float(series.mean()),
        "lower": float(np.quantile(means, tail)),
        "upper": float(np.quantile(means, 1.0 - tail)),
        "probability_mean_positive": float(np.mean(means > 0.0)),
    }


def reality_check(
    performance: np.ndarray,
    *,
    block: int = 20,
    resamples: int = 2_000,
    seed: int = 20260728,
) -> dict:
    """White's Reality Check against the null that no trial beats zero.

    Statistic: max over trials of the mean per-period performance.  The null
    distribution is built by recentring each trial and resampling contiguous
    blocks, which preserves serial dependence.
    """
    matrix = np.asarray(performance, dtype=np.float64)
    if matrix.ndim != 2 or matrix.shape[1] < 2:
        raise B25StatsError("reality check needs a (time, trials>=2) matrix")
    periods = matrix.shape[0]
    if periods < block * 3:
        raise B25StatsError("series too short for the requested block length")
    usable = np.isfinite(matrix).all(axis=1)
    matrix = matrix[usable]
    periods = matrix.shape[0]
    means = matrix.mean(axis=0)
    observed = float(np.max(means))
    centred = matrix - means
    generator = np.random.default_rng(seed)
    null = np.empty(resamples)
    for index in range(resamples):
        draw = _circular_block_indices(periods, block, generator)
        null[index] = float(np.max(centred[draw].mean(axis=0)))
    return {
        "method": "WHITE_REALITY_CHECK_CIRCULAR_BLOCK",
        "block_length": block,
        "resamples": resamples,
        "seed": seed,
        "observed_max_mean": observed,
        "p_value": float(np.mean(null >= observed)),
        "trials": int(matrix.shape[1]),
        "periods": periods,
    }


def benjamini_hochberg(p_values: dict[str, float], *, alpha: float = 0.10) -> dict:
    """Step-up FDR control, reported alongside the family of tests actually run."""
    items = [(name, value) for name, value in p_values.items() if np.isfinite(value)]
    if not items:
        return {"alpha": alpha, "rejected": [], "threshold": None}
    items.sort(key=lambda row: row[1])
    total = len(items)
    threshold = None
    rejected: list[str] = []
    for rank, (name, value) in enumerate(items, start=1):
        if value <= alpha * rank / total:
            threshold = value
            rejected = [row[0] for row in items[:rank]]
    return {
        "alpha": alpha,
        "tests": total,
        "threshold": threshold,
        "rejected": rejected,
    }


def log_binomial_tail(successes: int, trials: int, probability: float) -> float:
    """log P(X >= successes) for X ~ Binomial(trials, probability)."""
    total = 0.0
    for k in range(successes, trials + 1):
        term = (
            lgamma(trials + 1)
            - lgamma(k + 1)
            - lgamma(trials - k + 1)
            + k * log(probability)
            + (trials - k) * log(1.0 - probability)
        )
        total += exp(term)
    return log(max(total, 1e-300))
