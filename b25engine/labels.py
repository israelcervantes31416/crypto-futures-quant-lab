"""Executable labels: what the policy can actually capture, not close-to-close.

The decision is taken after ``close[t]`` is confirmed.  The earliest conservative
execution is ``open[t+1]``.  A label built as ``close[t] -> close[t+h]`` therefore
measures a return the policy can never obtain, which is B24 defect 4.

Every label here is indexed by the **execution** bar ``e = t + 1`` and measures
``open[e] -> open[e+h]``, with the intrabar path (MAE/MFE, first stop touch,
time-to-invalidation) taken from bars ``e .. e+h`` inclusive, because the position
exists from the open of ``e``.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .clock import HARD_CAP_BARS, HOUR_MS, M15_MS

#: 4 h, 8 h, 12 h and the 23 h absolute cap, in 15-minute bars.
HORIZON_BARS = (16, 32, 48, HARD_CAP_BARS)


class B25LabelError(RuntimeError):
    pass


@dataclass(frozen=True)
class LabelSet:
    """Labels for one horizon, indexed by execution bar."""

    horizon_bars: int
    gross_return: np.ndarray
    mfe_fraction: np.ndarray
    mae_fraction: np.ndarray
    bars_to_adverse_threshold: np.ndarray
    long_stop_hit: np.ndarray
    short_stop_hit: np.ndarray

    @property
    def horizon_hours(self) -> float:
        return self.horizon_bars * M15_MS / HOUR_MS


def _gather(values: np.ndarray, rows: np.ndarray, offset: int) -> np.ndarray:
    """values[rows + offset] with out-of-range rows returned as NaN."""
    target = rows + offset
    inside = target < values.shape[0]
    out = np.full((rows.size, values.shape[1]), np.nan, dtype=np.float64)
    if inside.any():
        out[inside] = values[target[inside]]
    return out


def build_labels(
    panel,
    execution_rows: np.ndarray,
    *,
    stop_fraction: np.ndarray,
    horizons: tuple[int, ...] = HORIZON_BARS,
) -> dict[int, LabelSet]:
    """Path-aware executable labels for the given execution bars.

    ``stop_fraction`` is the per-(row, symbol) protective stop distance that the
    policy would have used, so ``long_stop_hit`` answers "would this trade have
    been stopped out before the horizon", not a generic threshold question.
    """
    open_ = panel.field("open").astype(np.float64)
    high = panel.field("high").astype(np.float64)
    low = panel.field("low").astype(np.float64)
    rows = np.asarray(execution_rows, dtype=np.int64)
    maximum_horizon = max(horizons)
    if maximum_horizon > HARD_CAP_BARS:
        raise B25LabelError("no label may exceed the 23 h absolute cap")

    entry = _gather(open_, rows, 0)
    with np.errstate(invalid="ignore", divide="ignore"):
        safe_entry = np.where(entry > 0, entry, np.nan)

    running_high = np.full(entry.shape, np.nan)
    running_low = np.full(entry.shape, np.nan)
    long_stopped = np.zeros(entry.shape, dtype=bool)
    short_stopped = np.zeros(entry.shape, dtype=bool)
    bars_to_adverse = np.full(entry.shape, np.nan)
    horizon_set = set(horizons)
    out: dict[int, LabelSet] = {}
    snapshots: dict[int, tuple[np.ndarray, ...]] = {}

    long_stop_price = safe_entry * (1.0 - stop_fraction)
    short_stop_price = safe_entry * (1.0 + stop_fraction)

    for step in range(0, maximum_horizon + 1):
        bar_high = _gather(high, rows, step)
        bar_low = _gather(low, rows, step)
        running_high = np.fmax(running_high, bar_high)
        running_low = np.fmin(running_low, bar_low)
        newly_long = (~long_stopped) & (bar_low <= long_stop_price)
        newly_short = (~short_stopped) & (bar_high >= short_stop_price)
        long_stopped |= np.where(np.isfinite(bar_low), newly_long, False)
        short_stopped |= np.where(np.isfinite(bar_high), newly_short, False)
        first_touch = np.isnan(bars_to_adverse) & (newly_long | newly_short)
        bars_to_adverse[first_touch] = step
        if step in horizon_set:
            snapshots[step] = (
                running_high.copy(),
                running_low.copy(),
                long_stopped.copy(),
                short_stopped.copy(),
                bars_to_adverse.copy(),
            )

    for horizon in sorted(horizon_set):
        exit_open = _gather(open_, rows, horizon)
        with np.errstate(invalid="ignore", divide="ignore"):
            gross = exit_open / safe_entry - 1.0
        top, bottom, long_hit, short_hit, touch = snapshots[horizon]
        with np.errstate(invalid="ignore", divide="ignore"):
            mfe = top / safe_entry - 1.0
            mae = bottom / safe_entry - 1.0
        out[horizon] = LabelSet(
            horizon_bars=horizon,
            gross_return=gross,
            mfe_fraction=mfe,
            mae_fraction=mae,
            bars_to_adverse_threshold=touch,
            long_stop_hit=long_hit,
            short_stop_hit=short_hit,
        )
    return out


def net_label(
    label: LabelSet,
    *,
    side: int,
    round_trip_cost_fraction: np.ndarray,
    expected_funding_fraction: np.ndarray,
) -> np.ndarray:
    """Economic label: signed gross minus the costs a real fill would pay.

    ``round_trip_cost_fraction`` and ``expected_funding_fraction`` must both be
    causal estimates formed at the decision bar.  Charging the *realised* future
    cost here would leak the future into the target.
    """
    if side not in (1, -1):
        raise B25LabelError("side must be +1 or -1")
    return (
        side * label.gross_return
        - round_trip_cost_fraction
        - side * expected_funding_fraction
    )


def expected_funding_fraction(
    panel, execution_rows: np.ndarray, horizon_bars: int
) -> np.ndarray:
    """Funding actually settled inside the holding window, as a fraction.

    Used only to score labels and to audit the ledger, never as a model feature:
    it is future information at the decision bar.
    """
    funding = panel.field("funding_applied").astype(np.float64)
    rows = np.asarray(execution_rows, dtype=np.int64)
    total = np.zeros((rows.size, funding.shape[1]), dtype=np.float64)
    for step in range(0, horizon_bars + 1):
        settled = _gather(funding, rows, step)
        total += np.nan_to_num(settled, nan=0.0)
    return total


def causal_funding_forecast(
    panel, decision_rows: np.ndarray, horizon_bars: int, *, window: int = 96
) -> np.ndarray:
    """Trailing mean funding per bar, extrapolated over the horizon.

    Strictly causal: it uses settlements observed at or before the decision bar.
    """
    funding = panel.field("funding_applied").astype(np.float64)
    rows = np.asarray(decision_rows, dtype=np.int64)
    cumulative = np.cumsum(np.nan_to_num(funding, nan=0.0), axis=0)
    upper = cumulative[rows]
    lower_rows = np.maximum(rows - window, 0)
    lower = cumulative[lower_rows]
    span = np.maximum((rows - lower_rows)[:, None], 1)
    per_bar = (upper - lower) / span
    return per_bar * float(horizon_bars)
