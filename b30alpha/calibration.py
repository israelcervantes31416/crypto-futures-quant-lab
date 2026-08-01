"""Proper scoring and calibration: does the predictive distribution deserve to be used?

These are gate-keepers, not objectives.  A miscalibrated path law manufactures fictitious
barrier probabilities and therefore fictitious utility, so calibration is checked before
any economic selection.  Resampling is always by day blocks, never IID.
"""
from __future__ import annotations

import numpy as np

_EPS = 1e-12


def continuous_ranked_probability_score(
    samples: np.ndarray, outcome: np.ndarray
) -> np.ndarray:
    """CRPS from an ensemble, via the exact order-statistic identity.

    ``CRPS = E|X - y| - 0.5 E|X - X'|``, with the second term computed in O(n log n)
    from the sorted ensemble rather than by pairwise differences.
    """
    ordered = np.sort(samples, axis=1)
    n = ordered.shape[1]
    absolute = np.mean(np.abs(ordered - outcome[:, None]), axis=1)
    weights = 2.0 * np.arange(1, n + 1) - n - 1.0
    spread = 2.0 * np.sum(ordered * weights[None, :], axis=1) / (n * n)
    return absolute - 0.5 * spread


def probability_integral_transform(
    samples: np.ndarray, outcome: np.ndarray
) -> np.ndarray:
    """Randomised PIT so that a correct ensemble yields exact uniformity."""
    below = (samples < outcome[:, None]).sum(axis=1)
    equal = (samples == outcome[:, None]).sum(axis=1)
    jitter = np.random.default_rng(20260730).random(outcome.shape[0])
    return (below + jitter * (equal + 1.0)) / (samples.shape[1] + 1.0)


def pit_uniformity(values: np.ndarray, bins: int = 10) -> dict:
    usable = values[np.isfinite(values)]
    counts, _ = np.histogram(usable, bins=bins, range=(0.0, 1.0))
    expected = usable.size / bins
    statistic = float(np.sum((counts - expected) ** 2) / max(expected, _EPS))
    return {
        "bins": bins,
        "n": int(usable.size),
        "chi_square": statistic,
        "chi_square_per_bin": statistic / bins,
        "max_absolute_bin_deviation": float(
            np.max(np.abs(counts / max(usable.size, 1) - 1.0 / bins))
        ),
        "mean": float(usable.mean()) if usable.size else float("nan"),
    }


def interval_coverage(
    lower: np.ndarray, upper: np.ndarray, outcome: np.ndarray, nominal: float
) -> dict:
    inside = (outcome >= lower) & (outcome <= upper)
    empirical = float(inside.mean())
    return {
        "nominal": nominal,
        "empirical": empirical,
        "absolute_error": abs(empirical - nominal),
        "n": int(outcome.size),
        "mean_width_bps": float(np.mean(upper - lower) * 1e4),
    }


def quantile_loss(
    predicted: np.ndarray, outcome: np.ndarray, level: float
) -> float:
    difference = outcome - predicted
    return float(np.mean(np.maximum(level * difference, (level - 1.0) * difference)))


def reliability(
    probability: np.ndarray, realised: np.ndarray, bins: int = 5
) -> dict:
    """Reliability table plus Brier score for a binary event such as a barrier hit."""
    usable = np.isfinite(probability) & np.isfinite(realised)
    p, y = probability[usable], realised[usable].astype(np.float64)
    if p.size == 0:
        return {"n": 0, "brier": float("nan"), "max_absolute_error": float("nan"),
                "weighted_absolute_error": float("nan"), "table": []}
    edges = np.quantile(p, np.linspace(0.0, 1.0, bins + 1))
    edges[0], edges[-1] = -np.inf, np.inf
    table = []
    weighted = 0.0
    largest = 0.0
    for index in range(bins):
        mask = (p >= edges[index]) & (p < edges[index + 1])
        if mask.sum() < 5:
            continue
        forecast, observed = float(p[mask].mean()), float(y[mask].mean())
        table.append(
            {
                "bin": index + 1,
                "n": int(mask.sum()),
                "mean_forecast": forecast,
                "observed_frequency": observed,
                "absolute_error": abs(forecast - observed),
            }
        )
        weighted += mask.sum() * abs(forecast - observed)
        largest = max(largest, abs(forecast - observed))
    return {
        "n": int(p.size),
        "brier": float(np.mean((p - y) ** 2)),
        "brier_skill_vs_base_rate": float(
            1.0 - np.mean((p - y) ** 2) / max(np.mean((y.mean() - y) ** 2), _EPS)
        ),
        "max_absolute_error": largest,
        "weighted_absolute_error": weighted / max(p.size, 1),
        "table": table,
    }


def tail_exceedance(
    quantile: np.ndarray, outcome: np.ndarray, level: float
) -> dict:
    """Does the predicted tail quantile get breached at the advertised rate?"""
    breach = float(np.mean(outcome < quantile)) if level < 0.5 else float(
        np.mean(outcome > quantile)
    )
    expected = level if level < 0.5 else 1.0 - level
    n = outcome.size
    standard_error = float(np.sqrt(max(expected * (1.0 - expected) / max(n, 1), _EPS)))
    return {
        "level": level,
        "expected_rate": expected,
        "empirical_rate": breach,
        "absolute_error": abs(breach - expected),
        "z": (breach - expected) / standard_error if standard_error > 0 else 0.0,
        "n": int(n),
    }


def scale_calibration_by_regime(
    forecast_sigma: np.ndarray,
    outcome: np.ndarray,
    vol_state: np.ndarray,
    bins: int = 5,
) -> list[dict]:
    """Conditional calibration of the scale by volatility regime: the key diagnostic."""
    edges = np.quantile(vol_state, np.linspace(0.0, 1.0, bins + 1))
    edges[0], edges[-1] = -np.inf, np.inf
    rows = []
    for index in range(bins):
        mask = (vol_state >= edges[index]) & (vol_state < edges[index + 1])
        if mask.sum() < 20:
            continue
        standardised = outcome[mask] / np.maximum(forecast_sigma[mask], _EPS)
        rows.append(
            {
                "regime": index + 1,
                "n": int(mask.sum()),
                "mean_forecast_sigma_bps": float(forecast_sigma[mask].mean() * 1e4),
                "realised_sd_bps": float(outcome[mask].std() * 1e4),
                "standardised_sd": float(standardised.std()),
                "standardised_kurtosis": float(
                    np.mean((standardised - standardised.mean()) ** 4)
                    / max(standardised.var() ** 2, _EPS)
                ),
            }
        )
    return rows


def block_bootstrap_mean(
    values: np.ndarray, blocks: np.ndarray, *, replicates: int = 3000, seed: int = 0
) -> dict:
    """Day-block bootstrap of a mean, reported in the caller's units."""
    usable = np.isfinite(values)
    values, blocks = values[usable], blocks[usable]
    if values.size == 0:
        return {"mean": 0.0, "t": 0.0, "standard_error": 0.0, "n": 0, "blocks": 0}
    unique = np.unique(blocks)
    grouped = [values[blocks == block] for block in unique]
    rng = np.random.default_rng(seed)
    draws = np.empty(replicates)
    for replicate in range(replicates):
        picked = rng.integers(0, len(grouped), len(grouped))
        draws[replicate] = np.concatenate([grouped[i] for i in picked]).mean()
    error = float(draws.std(ddof=1))
    mean = float(values.mean())
    return {
        "mean": mean,
        "t": mean / error if error > 0 else 0.0,
        "standard_error": error,
        "n": int(values.size),
        "blocks": int(unique.size),
        "p05": float(np.quantile(draws, 0.05)),
        "p95": float(np.quantile(draws, 0.95)),
    }


def log_predictive_score(samples: np.ndarray, outcome: np.ndarray) -> np.ndarray:
    """Kernel-smoothed ensemble log score with a Silverman bandwidth."""
    sd = samples.std(axis=1, ddof=1)
    n = samples.shape[1]
    bandwidth = np.maximum(0.9 * sd * n ** (-0.2), _EPS)
    z = (outcome[:, None] - samples) / bandwidth[:, None]
    kernel = np.exp(-0.5 * z * z) / np.sqrt(2.0 * np.pi)
    density = kernel.mean(axis=1) / bandwidth
    return np.log(np.maximum(density, 1e-300))
