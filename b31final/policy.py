"""The frozen candidate: causal state construction and the decision rule.

Deliberately parameter-free in its core.  The direction is the negative sign of the
one-hour trailing return -- no coefficient is fitted to it -- and the volatility estimator
is an equal-weight blend of log realised variance over four windows.  The only quantities
selection is allowed to choose are the reference for the volatility percentile, the gate
quantile, the hold, and the hard stop, and those come from a bounded predeclared set.

Everything here uses bars through the decision close and nothing after it.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .data import BARS_PER_DAY, DAY_MS, Screening

WINDOWS = (4, 16, 96, 288)          # 1h, 4h, 1d, 3d of fifteen-minute bars
TREND_BARS = 4                       # one hour
_EPS = 1e-16


def _cumulative(x: np.ndarray) -> np.ndarray:
    out = np.zeros((x.shape[0] + 1, x.shape[1]))
    np.cumsum(x, axis=0, out=out[1:])
    return out


@dataclass(frozen=True)
class State:
    """Causal state on the decision grid, one row per decision bar."""

    at: np.ndarray                   # bar index of the decision close
    symbols: tuple[str, ...]
    columns: np.ndarray              # panel columns of those symbols
    log_variance: np.ndarray         # (decisions, symbols) log variance per bar
    sigma_bar: np.ndarray            # (decisions, symbols) sd per bar, decimal
    trend: np.ndarray                # (decisions, symbols) one-hour trailing log return
    direction: np.ndarray            # (decisions, symbols) -1 / 0 / +1
    tradable: np.ndarray             # (decisions, symbols)
    bar_of_day: np.ndarray           # (decisions,)
    day: np.ndarray                  # (decisions,)
    decision_close_ms: np.ndarray    # (decisions,) exchange time of the decision close

    @property
    def decisions(self) -> int:
        return int(self.at.size)


def build_state(panel: Screening, contract: dict) -> State:
    symbols = tuple(contract["universe"]["symbols"])
    columns = np.array([panel.column(s) for s in symbols], dtype=np.int64)
    warm = int(contract["decision_clock"]["warmup_bars"])
    step = int(contract["decision_clock"]["cadence_minutes"] * 60_000 // 900_000) or 1

    close = panel.close[:, columns]
    log_close = np.log(np.where(close > 0, close, np.nan))
    returns = np.zeros_like(log_close)
    returns[1:] = np.diff(log_close, axis=0)
    squared = _cumulative(np.nan_to_num(returns) ** 2)

    at = np.arange(warm, panel.bars, step, dtype=np.int64)

    def window_variance(width: int) -> np.ndarray:
        upper = squared[at + 1]
        lower = squared[np.maximum(at + 1 - width, 0)]
        return (upper - lower) / width

    log_variance = np.mean(
        [np.log(np.maximum(window_variance(w), _EPS)) for w in WINDOWS], axis=0
    )
    sigma_bar = np.sqrt(np.exp(log_variance))
    trend = log_close[at] - log_close[np.maximum(at - TREND_BARS, 0)]
    direction = -np.sign(trend)
    tradable = panel.tradable[:, columns][at] & np.isfinite(close[at]) & np.isfinite(trend)

    opens = panel.opens
    return State(
        at=at,
        symbols=symbols,
        columns=columns,
        log_variance=log_variance,
        sigma_bar=sigma_bar,
        trend=trend,
        direction=direction,
        tradable=tradable,
        bar_of_day=((opens[at] % DAY_MS) // 900_000).astype(np.int64),
        day=(opens[at] // DAY_MS).astype(np.int64),
        # a decision taken on bar `at` is only complete when that bar closes
        decision_close_ms=(opens[at] + 900_000).astype(np.int64),
    )


def volatility_percentile(
    state: State, months: np.ndarray, reference: str, *, minimum_reference: int = 2000
) -> np.ndarray:
    """Causal percentile of the volatility state against a strictly past reference.

    ``expanding`` uses all prior history, which makes the gate progressively stricter as
    the record lengthens.  ``rolling_6m`` uses only the trailing six months, which keeps
    the opportunity rate roughly stationary.  Both are recomputed monthly and neither can
    see the month it scores.
    """
    out = np.full(state.log_variance.shape, np.nan)
    unique = np.unique(months)
    span = None if reference == "expanding" else int(reference.split("_")[1].rstrip("m"))
    for month in unique:
        current = months == month
        if span is None:
            past = months < month
        else:
            past = (months < month) & (months >= month - np.timedelta64(span, "M"))
        values = state.log_variance[past]
        values = values[np.isfinite(values)]
        if values.size < minimum_reference:
            continue
        ordered = np.sort(values)
        out[current] = (
            np.searchsorted(ordered, state.log_variance[current], side="right")
            / ordered.size
        )
    return np.clip(out, 0.0, 1.0)


@dataclass(frozen=True)
class Candidate:
    """One member of the bounded predeclared candidate set."""

    identifier: str
    gate_reference: str
    gate_quantile: float
    hold_hours: int
    hard_stop_bps: float

    @property
    def hold_bars(self) -> int:
        return self.hold_hours * 4

    @property
    def hold_minutes(self) -> int:
        return self.hold_hours * 60

    def as_dict(self) -> dict:
        return {
            "id": self.identifier,
            "gate_reference": self.gate_reference,
            "gate_quantile": self.gate_quantile,
            "hold_hours": self.hold_hours,
            "hard_stop_bps": self.hard_stop_bps,
        }

    @classmethod
    def from_contract(cls, row: dict) -> "Candidate":
        return cls(
            identifier=row["id"],
            gate_reference=row["gate_reference"],
            gate_quantile=float(row["gate_quantile"]),
            hold_hours=int(row["hold_hours"]),
            hard_stop_bps=float(row["hard_stop_bps"]),
        )


def eligible(
    state: State, percentile: np.ndarray, candidate: Candidate, contract: dict
) -> np.ndarray:
    """Where the policy is allowed to act at all.

    The whole declared hold must fit before mandatory daily flat, so a four-hour trade is
    always a four-hour trade rather than a silently truncated one.
    """
    clock = contract["decision_clock"]
    hold_bars = candidate.hold_bars
    room = BARS_PER_DAY - state.bar_of_day - 1        # bars left in the UTC day after this
    fits = room >= hold_bars if clock["require_full_horizon_before_daily_flat"] else room > 0
    return (
        state.tradable
        & (state.direction != 0)
        & np.isfinite(percentile)
        & (percentile >= candidate.gate_quantile)
        & np.isfinite(state.sigma_bar)
        & (state.sigma_bar > 0)
        & fits[:, None]
    )
