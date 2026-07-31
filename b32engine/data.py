"""Causal market panels for B32.

Development and selection use only B24 WARMUP+TRAIN through its guarded
loader.  B24 VALIDATION/TEST are structurally unreachable.  Every decision is
made on a closed fifteen-minute bar and the earliest fill is the following
bar's open.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from b25engine.costs import spread_bps_proxy
from b25engine.data import load_research_panel

BAR_MS = 900_000
HOUR_MS = 3_600_000
DAY_MS = 86_400_000
DECISION_BARS = 16
BPS = 10_000.0


class DataError(RuntimeError):
    """Fail-closed data or chronology error."""


@dataclass(frozen=True)
class ResearchMarket:
    dataset_id: str
    manifest_sha256: str
    symbols: tuple[str, ...]
    decision_ms: np.ndarray
    close: np.ndarray
    quote_volume: np.ndarray
    tradable: np.ndarray
    fill_open: np.ndarray
    fill_delay_bars: np.ndarray
    interval_high: np.ndarray
    interval_low: np.ndarray
    fill_quote_volume: np.ndarray
    fill_spread_bps: np.ndarray
    funding_rate: np.ndarray
    funding_mark_cash_per_unit: np.ndarray
    latency_bars: int
    sealed_splits_opened: tuple[str, ...] = ()

    @property
    def rows(self) -> int:
        return int(self.decision_ms.size)

    def stage_mask(self, first: str, last_exclusive: str) -> np.ndarray:
        start = int(np.datetime64(first, "ms").astype(np.int64))
        end = int(np.datetime64(last_exclusive, "ms").astype(np.int64))
        return (self.decision_ms >= start) & (self.decision_ms < end)


def _interval_reduce(
    values: np.ndarray,
    starts: np.ndarray,
    width: int,
    operation: str,
) -> np.ndarray:
    rows = []
    for start in starts:
        block = values[int(start) : int(start) + width]
        if block.shape[0] != width:
            raise DataError("incomplete execution interval")
        with np.errstate(all="ignore"):
            if operation == "max":
                row = np.nanmax(block, axis=0)
            elif operation == "min":
                row = np.nanmin(block, axis=0)
            elif operation == "sum":
                row = np.nansum(block, axis=0)
            else:
                raise ValueError(operation)
        rows.append(row)
    return np.asarray(rows, dtype=np.float64)


def load_research_market(
    *, latency_bars: int = 1, verify_hashes: bool = True
) -> ResearchMarket:
    """Load a regular four-hour decision clock from B24 research-only data."""
    if latency_bars < 1 or latency_bars > 4:
        raise DataError("latency must be between one and four 15m bars")
    panel = load_research_panel(verify_hashes=verify_hashes)
    if panel.split != "WARMUP+TRAIN":
        raise DataError(f"unauthorised split: {panel.split}")
    panel.assert_regular_grid()
    opens = np.asarray(panel.opens, dtype=np.int64)
    decision_all = np.flatnonzero((opens + BAR_MS) % (4 * HOUR_MS) == 0)
    decision_all = decision_all[
        decision_all + latency_bars + DECISION_BARS <= opens.size
    ]
    if decision_all.size < 2 or not np.all(np.diff(decision_all) == DECISION_BARS):
        raise DataError("decision clock is incomplete")
    fill_rows = decision_all + latency_bars
    arrays = panel.arrays
    close = np.asarray(arrays["close"], dtype=np.float64)[decision_all]
    quote_volume = _interval_reduce(
        np.asarray(arrays["quote_volume"], dtype=np.float64),
        decision_all - (DECISION_BARS - 1),
        DECISION_BARS,
        "sum",
    )
    tradable = panel.universe_mask()[decision_all]
    raw_open = np.asarray(arrays["open"], dtype=np.float64)
    columns = raw_open.shape[1]
    actual_fill_rows = np.broadcast_to(
        fill_rows[:, None], (fill_rows.size, columns)
    ).copy()
    fill_open = np.take_along_axis(raw_open, actual_fill_rows, axis=0)
    for offset in range(1, DECISION_BARS):
        missing = ~np.isfinite(fill_open)
        if not np.any(missing):
            break
        candidate_rows = np.broadcast_to(
            (fill_rows + offset)[:, None], actual_fill_rows.shape
        )
        candidate = np.take_along_axis(raw_open, candidate_rows, axis=0)
        take = missing & np.isfinite(candidate)
        actual_fill_rows[take] = candidate_rows[take]
        fill_open[take] = candidate[take]
    fill_delay_bars = actual_fill_rows - decision_all[:, None]
    high = _interval_reduce(
        np.asarray(arrays["high"], dtype=np.float64),
        fill_rows,
        DECISION_BARS,
        "max",
    )
    low = _interval_reduce(
        np.asarray(arrays["low"], dtype=np.float64),
        fill_rows,
        DECISION_BARS,
        "min",
    )
    raw_quote = np.asarray(arrays["quote_volume"], dtype=np.float64)
    fill_quote = np.take_along_axis(raw_quote, actual_fill_rows, axis=0)
    raw_spread = spread_bps_proxy(
        np.asarray(arrays["high"], dtype=np.float64),
        np.asarray(arrays["low"], dtype=np.float64),
        raw_open,
        np.asarray(arrays["trade_count"], dtype=np.float64),
    )
    spread = np.take_along_axis(raw_spread, actual_fill_rows, axis=0)
    funding = np.asarray(arrays["funding_applied"], dtype=np.float64)
    mark = np.asarray(arrays["mark_close"], dtype=np.float64)
    funding_rate = _interval_reduce(funding, fill_rows, DECISION_BARS, "sum")
    funding_mark = _interval_reduce(
        np.nan_to_num(funding * mark, nan=0.0),
        fill_rows,
        DECISION_BARS,
        "sum",
    )
    decision_ms = opens[decision_all] + BAR_MS
    if not np.all(decision_ms < opens[fill_rows] + BAR_MS):
        raise DataError("fill does not occur after the signal close")
    return ResearchMarket(
        dataset_id=panel.dataset_id,
        manifest_sha256=panel.manifest_sha256,
        symbols=tuple(panel.symbols),
        decision_ms=decision_ms,
        close=close,
        quote_volume=quote_volume,
        tradable=tradable,
        fill_open=fill_open,
        fill_delay_bars=fill_delay_bars,
        interval_high=high,
        interval_low=low,
        fill_quote_volume=fill_quote,
        fill_spread_bps=spread,
        funding_rate=funding_rate,
        funding_mark_cash_per_unit=funding_mark,
        latency_bars=latency_bars,
    )


def slice_market(market: ResearchMarket, mask: np.ndarray) -> ResearchMarket:
    """Return consecutive rows while preserving enough terminal fill state."""
    rows = np.flatnonzero(mask)
    if rows.size < 2 or not np.all(np.diff(rows) == 1):
        raise DataError("stage must be one consecutive block")
    select = slice(int(rows[0]), int(rows[-1]) + 1)
    return ResearchMarket(
        dataset_id=market.dataset_id,
        manifest_sha256=market.manifest_sha256,
        symbols=market.symbols,
        decision_ms=market.decision_ms[select],
        close=market.close[select],
        quote_volume=market.quote_volume[select],
        tradable=market.tradable[select],
        fill_open=market.fill_open[select],
        fill_delay_bars=market.fill_delay_bars[select],
        interval_high=market.interval_high[select],
        interval_low=market.interval_low[select],
        fill_quote_volume=market.fill_quote_volume[select],
        fill_spread_bps=market.fill_spread_bps[select],
        funding_rate=market.funding_rate[select],
        funding_mark_cash_per_unit=market.funding_mark_cash_per_unit[select],
        latency_bars=market.latency_bars,
        sealed_splits_opened=market.sealed_splits_opened,
    )
