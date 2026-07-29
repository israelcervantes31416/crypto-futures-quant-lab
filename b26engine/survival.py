"""Causal competing-risk hazards used to decay HOLD action value."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class CompetingHazards:
    stop_first: np.ndarray
    edge_decay_first: np.ndarray
    regime_break_first: np.ndarray
    liquidity_break_first: np.ndarray
    time_cap_first: np.ndarray
    survival: np.ndarray


def competing_hazards(
    *,
    stop_probability: np.ndarray,
    signal_to_noise: np.ndarray,
    transition_probability: np.ndarray,
    stress_probability: np.ndarray,
    liquidity_deterioration: np.ndarray,
    age_fraction_of_cap: np.ndarray | float = 0.0,
) -> CompetingHazards:
    """Return normalized one-step cause probabilities and survival.

    This is a discrete cause-specific hazard model.  Coefficients are monotone
    structural priors, not P&L-fitted thresholds: worse stop risk, weaker signal,
    transition/stress, liquidity deterioration and age can only increase exit
    hazard.
    """
    stop = np.clip(np.asarray(stop_probability, dtype=float), 0.0, 1.0)
    snr = np.abs(np.asarray(signal_to_noise, dtype=float))
    transition = np.clip(np.asarray(transition_probability, dtype=float), 0.0, 1.0)
    stress = np.clip(np.asarray(stress_probability, dtype=float), 0.0, 1.0)
    liquidity = np.maximum(
        np.asarray(liquidity_deterioration, dtype=float), 0.0
    )
    age = np.clip(np.asarray(age_fraction_of_cap, dtype=float), 0.0, 1.0)
    age = np.broadcast_to(age, stop.shape)
    raw = np.stack(
        [
            0.40 * stop,
            0.30 * np.exp(-np.clip(snr, 0.0, 8.0)),
            0.40 * transition + 0.20 * stress,
            0.20 * np.tanh(liquidity),
            0.45 * age**4,
        ],
        axis=-1,
    )
    total = raw.sum(axis=-1)
    scale = np.where(total > 0.95, 0.95 / np.maximum(total, 1e-12), 1.0)
    hazards = raw * scale[..., None]
    survival = 1.0 - hazards.sum(axis=-1)
    return CompetingHazards(
        stop_first=hazards[..., 0],
        edge_decay_first=hazards[..., 1],
        regime_break_first=hazards[..., 2],
        liquidity_break_first=hazards[..., 3],
        time_cap_first=hazards[..., 4],
        survival=np.clip(survival, 0.0, 1.0),
    )
