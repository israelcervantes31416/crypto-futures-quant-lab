"""Small robust mean-CVaR portfolio enumerator and frozen baselines."""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

import numpy as np


@dataclass(frozen=True)
class PortfolioChoice:
    indices: tuple[int, ...]
    weights: tuple[float, ...]
    objective: float
    expected_net: float
    cvar_penalty: float
    concentration_penalty: float


def robust_mean_cvar_select(
    expected_net: np.ndarray,
    downside_scenarios: np.ndarray,
    *,
    maximum_positions: int = 3,
    cvar_aversion: float = 0.25,
    concentration_aversion: float = 0.05,
    alpha: float = 0.05,
) -> PortfolioChoice:
    """Enumerate the tiny feasible book instead of trusting unstable means.

    Equal-risk weights are used within each subset.  Enumeration is exact for
    the project's maximum of three positions and avoids introducing a
    continuous optimizer with fragile point estimates.
    """
    mean = np.asarray(expected_net, dtype=float)
    scenarios = np.asarray(downside_scenarios, dtype=float)
    if mean.ndim != 1 or scenarios.ndim != 2 or scenarios.shape[1] != mean.size:
        raise ValueError("portfolio inputs have incompatible shapes")
    best = PortfolioChoice((), (), 0.0, 0.0, 0.0, 0.0)
    candidates = np.flatnonzero(np.isfinite(mean))
    for size in range(1, min(maximum_positions, candidates.size) + 1):
        for subset in combinations(candidates.tolist(), size):
            weights = np.full(size, 1.0 / size)
            expected = float(mean[list(subset)] @ weights)
            pnl = scenarios[:, list(subset)] @ weights
            tail_count = max(1, int(np.ceil(len(pnl) * alpha)))
            cvar = float(-np.mean(np.sort(pnl)[:tail_count]))
            concentration = float(np.square(weights).sum())
            objective = (
                expected
                - cvar_aversion * max(cvar, 0.0)
                - concentration_aversion * concentration
            )
            if objective > best.objective:
                best = PortfolioChoice(
                    indices=tuple(subset),
                    weights=tuple(float(value) for value in weights),
                    objective=objective,
                    expected_net=expected,
                    cvar_penalty=cvar_aversion * max(cvar, 0.0),
                    concentration_penalty=concentration_aversion * concentration,
                )
    return best


def greedy_select(expected_net: np.ndarray, maximum_positions: int = 3) -> tuple[int, ...]:
    values = np.asarray(expected_net, dtype=float)
    eligible = np.flatnonzero(np.isfinite(values) & (values > 0.0))
    order = eligible[np.argsort(-values[eligible])]
    return tuple(int(value) for value in order[:maximum_positions])

