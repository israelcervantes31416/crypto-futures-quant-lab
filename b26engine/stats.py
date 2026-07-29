"""B26 additions to the inherited multiplicity controls."""
from __future__ import annotations

import numpy as np

from b25engine.stats import B25StatsError


def _circular_indices(
    periods: int, block: int, generator: np.random.Generator
) -> np.ndarray:
    starts = generator.integers(0, periods, size=int(np.ceil(periods / block)))
    offsets = np.arange(block)
    return ((starts[:, None] + offsets).reshape(-1) % periods)[:periods]


def spa_test(
    performance: np.ndarray,
    *,
    block: int = 20,
    resamples: int = 2_000,
    seed: int = 20260728,
) -> dict:
    """Hansen-style Superior Predictive Ability test against a zero benchmark.

    Each column is a registered strategy's daily differential versus FLAT.
    The maximum studentised positive mean is compared with a stationary-dependence
    preserving circular-block bootstrap.  Poor alternatives are consistently
    recentered to reduce the data-snooping penalty relative to White's RC.
    """
    matrix = np.asarray(performance, dtype=np.float64)
    if matrix.ndim != 2 or matrix.shape[1] < 2:
        raise B25StatsError("SPA needs a (time, trials>=2) matrix")
    matrix = matrix[np.isfinite(matrix).all(axis=1)]
    periods, trials = matrix.shape
    if periods < block * 3:
        raise B25StatsError("series too short for SPA block length")
    mean = matrix.mean(axis=0)
    scale = matrix.std(axis=0, ddof=1) / np.sqrt(periods)
    valid = scale > 1e-15
    if valid.sum() < 2:
        raise B25StatsError("SPA alternatives are degenerate")
    statistic = np.where(valid, mean / scale, -np.inf)
    observed = float(np.max(statistic))

    # Consistent recentering: alternatives whose estimated advantage is too
    # negative to be sampling noise do not inflate the composite null.
    cutoff = -np.sqrt(2.0 * np.log(np.log(max(periods, 3))))
    include = valid & (statistic >= cutoff)
    centred = matrix - mean
    generator = np.random.default_rng(seed)
    null = np.empty(resamples)
    for index in range(resamples):
        draw = _circular_indices(periods, block, generator)
        boot_mean = centred[draw].mean(axis=0)
        boot_stat = np.where(include, boot_mean / scale, -np.inf)
        null[index] = float(np.max(boot_stat))
    return {
        "method": "HANSEN_SPA_CIRCULAR_BLOCK_CONSISTENT_RECENTERING",
        "block_length": block,
        "resamples": resamples,
        "seed": seed,
        "observed_max_studentised_mean": observed,
        "p_value": float(np.mean(null >= observed)),
        "trials": int(trials),
        "periods": int(periods),
        "alternatives_retained_under_null": int(include.sum()),
    }

