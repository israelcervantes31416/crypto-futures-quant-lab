"""Fail-closed end-of-panel semantics for B26.

A decision is made at ``close[t]`` and can execute only at a real, positive
``open[t+1]``.  Calibration outcomes are indexed by that execution bar and are
scoreable only when the corresponding horizon open is also real and present.
No helper in this module clips, pads, extrapolates, or invents a price.
"""
from __future__ import annotations

import numpy as np

B26_HORIZONS = (16, 32, 48, 92)

HORIZON_MASK_NAMES = {
    16: "executable_4h",
    32: "executable_8h",
    48: "executable_12h",
    92: "executable_23h",
}


class B26TerminalError(RuntimeError):
    pass


def _open_matrix(open_: np.ndarray) -> np.ndarray:
    value = np.asarray(open_, dtype=np.float64)
    if value.ndim != 2:
        raise B26TerminalError("open matrix must be two-dimensional")
    return value


def executable_next_open(open_: np.ndarray) -> np.ndarray:
    """Per-decision/per-asset mask for a causal next-open fill."""
    value = _open_matrix(open_)
    mask = np.zeros(value.shape, dtype=bool)
    if value.shape[0] > 1:
        mask[:-1] = np.isfinite(value[1:]) & (value[1:] > 0.0)
    return mask


def executable_horizon(open_: np.ndarray, horizon: int) -> np.ndarray:
    """Mask decisions whose entry open and horizon exit open both exist."""
    value = _open_matrix(open_)
    if horizon <= 0:
        raise B26TerminalError("horizon must be positive")
    mask = np.zeros(value.shape, dtype=bool)
    stop = value.shape[0] - 1 - int(horizon)
    if stop <= 0:
        return mask
    entry = value[1 : 1 + stop]
    exit_ = value[1 + horizon : 1 + horizon + stop]
    mask[:stop] = (
        np.isfinite(entry)
        & (entry > 0.0)
        & np.isfinite(exit_)
        & (exit_ > 0.0)
    )
    return mask


def horizon_masks(
    open_: np.ndarray,
    horizons: tuple[int, ...] = B26_HORIZONS,
) -> dict[str, np.ndarray]:
    """Return the four separately named frozen B26 horizon masks."""
    masks = {}
    for horizon in horizons:
        try:
            name = HORIZON_MASK_NAMES[int(horizon)]
        except KeyError as error:
            raise B26TerminalError(
                f"unregistered B26 horizon: {horizon}"
            ) from error
        masks[name] = executable_horizon(open_, int(horizon))
    return masks


def safe_horizon_outcomes(
    open_: np.ndarray,
    rows: np.ndarray,
    horizons: tuple[int, ...] = B26_HORIZONS,
) -> tuple[np.ndarray, np.ndarray]:
    """Return flattened outcomes and masks without ever indexing past the panel.

    The returned arrays have shape ``(horizons, rows * assets)``.  Invalid
    observations remain NaN/False and are removed before any evaluator receives
    them.
    """
    value = _open_matrix(open_)
    selected = np.asarray(rows, dtype=np.int64)
    if selected.ndim != 1:
        raise B26TerminalError("decision rows must be one-dimensional")
    if selected.size and (
        int(selected.min()) < 0 or int(selected.max()) >= value.shape[0]
    ):
        raise B26TerminalError("decision row outside panel")
    assets = value.shape[1]
    outcomes = np.full(
        (len(horizons), selected.size * assets), np.nan, dtype=np.float64
    )
    executable = np.zeros(outcomes.shape, dtype=bool)
    for position, horizon in enumerate(horizons):
        horizon = int(horizon)
        valid_positions = np.flatnonzero(
            selected + 1 + horizon < value.shape[0]
        )
        if not valid_positions.size:
            continue
        decision = selected[valid_positions]
        entry = value[decision + 1]
        exit_ = value[decision + 1 + horizon]
        valid = (
            np.isfinite(entry)
            & (entry > 0.0)
            & np.isfinite(exit_)
            & (exit_ > 0.0)
        )
        with np.errstate(invalid="ignore", divide="ignore"):
            observed = np.where(valid, exit_ / entry - 1.0, np.nan)
        matrix = outcomes[position].reshape(selected.size, assets)
        mask_matrix = executable[position].reshape(selected.size, assets)
        matrix[valid_positions] = observed
        mask_matrix[valid_positions] = valid
    return outcomes, executable


def routed_outcome(
    outcomes: np.ndarray,
    executable: np.ndarray,
    weights: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Build a routed label only when every positive-weight component exists.

    Re-normalising a partially observed label would silently change the frozen
    routed target.  Instead, each horizon keeps its own mask and the joint target
    is admitted only when all horizons that carry positive frozen weight are
    executable.
    """
    outcomes = np.asarray(outcomes, dtype=np.float64)
    executable = np.asarray(executable, dtype=bool)
    weights = np.asarray(weights, dtype=np.float64)
    if not (outcomes.shape == executable.shape == weights.shape):
        raise B26TerminalError("outcomes, masks and weights must have equal shape")
    required = np.isfinite(weights) & (weights > 0.0)
    complete = np.all(~required | executable, axis=0)
    positive_weight = np.nansum(weights, axis=0) > 0.0
    with np.errstate(invalid="ignore"):
        value = np.nansum(weights * outcomes, axis=0)
    valid = complete & positive_weight & np.isfinite(value)
    value[~valid] = np.nan
    return value, valid
