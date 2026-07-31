"""Continuous target-position policies for B32."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .features import FeatureCache, STEPS_PER_DAY, rolling_std


@dataclass(frozen=True)
class Candidate:
    candidate_id: str
    family: str
    parameters: dict


def _top_liquid(valid: np.ndarray, liquidity: np.ndarray, size: int) -> np.ndarray:
    eligible = np.flatnonzero(valid & np.isfinite(liquidity))
    if eligible.size <= size:
        return eligible
    order = np.argpartition(liquidity[eligible], -size)[-size:]
    return eligible[order]


def trend_positions(
    cache: FeatureCache,
    tradable: np.ndarray,
    *,
    lookback_days: int,
    volatility_days: int,
    entry_strength: float,
    rebalance_hours: int,
    universe_size: int,
    positions: int,
) -> np.ndarray:
    score = cache.trend_strength(lookback_days, volatility_days)
    liquidity = cache.liquidity()
    out = np.zeros_like(score, dtype=np.float64)
    step = max(1, rebalance_hours // 4)
    target = np.zeros(score.shape[1], dtype=np.float64)
    weight = min(0.5, 1.0 / positions)
    for row in range(0, score.shape[0], step):
        target[:] = 0.0
        liquid = _top_liquid(
            tradable[row] & np.isfinite(score[row]),
            liquidity[row],
            universe_size,
        )
        if liquid.size:
            eligible = liquid[np.abs(score[row, liquid]) >= entry_strength]
            if eligible.size:
                take = min(positions, eligible.size)
                chosen = eligible[
                    np.argpartition(np.abs(score[row, eligible]), -take)[-take:]
                ]
                target[chosen] = np.sign(score[row, chosen]) * weight
        end = min(score.shape[0], row + step)
        block = np.broadcast_to(target, (end - row, target.size)).copy()
        block[~(tradable[row:end] & np.isfinite(cache.close[row:end]))] = 0.0
        out[row:end] = block
    return out


def cross_sectional_positions(
    cache: FeatureCache,
    tradable: np.ndarray,
    *,
    momentum_days: int,
    rebalance_hours: int,
    universe_size: int,
    pairs: int,
) -> np.ndarray:
    score = cache.returns(momentum_days)
    liquidity = cache.liquidity()
    out = np.zeros_like(score, dtype=np.float64)
    step = max(1, rebalance_hours // 4)
    target = np.zeros(score.shape[1], dtype=np.float64)
    weight = 0.5 / pairs
    for row in range(0, score.shape[0], step):
        target[:] = 0.0
        liquid = _top_liquid(
            tradable[row] & np.isfinite(score[row]),
            liquidity[row],
            universe_size,
        )
        if liquid.size >= 2 * pairs:
            ordered = liquid[np.argsort(score[row, liquid], kind="stable")]
            short = ordered[:pairs]
            long = ordered[-pairs:]
            target[long] = weight
            target[short] = -weight
        end = min(score.shape[0], row + step)
        block = np.broadcast_to(target, (end - row, target.size)).copy()
        block[~(tradable[row:end] & np.isfinite(cache.close[row:end]))] = 0.0
        out[row:end] = block
    return out


def relative_value_positions(
    cache: FeatureCache,
    symbols: tuple[str, ...],
    tradable: np.ndarray,
    *,
    pair: tuple[str, str],
    lookback_days: int,
    entry_z: float,
    mode: str,
    rebalance_hours: int,
) -> np.ndarray:
    left, right = (symbols.index(name) for name in pair)
    with np.errstate(divide="ignore", invalid="ignore"):
        spread = np.log(cache.close[:, left] / cache.close[:, right])
    changes = np.full_like(spread, np.nan)
    changes[1:] = np.diff(spread)
    matrix = changes[:, None]
    scale = rolling_std(matrix, lookback_days * STEPS_PER_DAY)[:, 0]
    lag = lookback_days * STEPS_PER_DAY
    displacement = np.full_like(spread, np.nan)
    displacement[lag:] = spread[lag:] - spread[:-lag]
    with np.errstate(divide="ignore", invalid="ignore"):
        z = displacement / (scale * np.sqrt(lag))
    direction = 1.0 if mode == "trend" else -1.0
    out = np.zeros_like(cache.close)
    step = max(1, rebalance_hours // 4)
    target = np.zeros(cache.close.shape[1])
    for row in range(0, cache.close.shape[0], step):
        target[:] = 0.0
        if (
            tradable[row, left]
            and tradable[row, right]
            and np.isfinite(z[row])
            and abs(z[row]) >= entry_z
        ):
            side = direction * np.sign(z[row])
            target[left] = 0.5 * side
            target[right] = -0.5 * side
        end = min(cache.close.shape[0], row + step)
        block = np.broadcast_to(target, (end - row, target.size)).copy()
        block[~(tradable[row:end] & np.isfinite(cache.close[row:end]))] = 0.0
        out[row:end] = block
    return out


def positions_for(
    candidate: Candidate,
    cache: FeatureCache,
    symbols: tuple[str, ...],
    tradable: np.ndarray,
) -> np.ndarray:
    p = candidate.parameters
    if candidate.family == "A_TREND":
        return trend_positions(cache, tradable, **p)
    if candidate.family == "B_CROSS_SECTIONAL":
        return cross_sectional_positions(cache, tradable, **p)
    if candidate.family == "C_RELATIVE_VALUE":
        local = dict(p)
        local["pair"] = tuple(local["pair"])
        return relative_value_positions(cache, symbols, tradable, **local)
    raise ValueError(f"unknown family {candidate.family}")


def action_of(previous: float, target: float) -> str:
    if previous == 0.0 and target == 0.0:
        return "FLAT"
    if previous == target:
        return "HOLD"
    if previous == 0.0:
        return "OPEN_LONG" if target > 0 else "OPEN_SHORT"
    if target == 0.0:
        return "CLOSE"
    if np.sign(previous) != np.sign(target):
        return "REVERSE"
    return "ADD" if abs(target) > abs(previous) else "REDUCE"
