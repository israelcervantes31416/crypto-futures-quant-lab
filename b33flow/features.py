"""Causal positioning, flow and funding features on the five-minute panel.

Every feature at boundary ``i`` is a function of information whose event time is
at or before the close of bar ``i``.  Open-interest and positioning snapshots are
additionally lagged one full bar, because the metrics archive stamps them at the
bar open and their publication is not instantaneous.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

BAR_MINUTES = 5
BARS_PER_HOUR = 12
BARS_PER_DAY = 288


def _shift(values: np.ndarray, lag: int) -> np.ndarray:
    out = np.full_like(values, np.nan, dtype=float)
    if lag <= 0:
        return values.astype(float, copy=True)
    if lag < values.size:
        out[lag:] = values[:-lag]
    return out


def finite_or(values: np.ndarray, fill: float = 0.0) -> np.ndarray:
    """Replace NaN *and* infinities with ``fill``.

    ``np.nan_to_num`` maps infinities to the largest representable double, which
    then overflows any cumulative sum.  Division by a vanishing open interest
    denominator produces exactly that, so every consumer uses this instead.
    """
    return np.where(np.isfinite(values), values, fill)


#: A trailing statistic may be computed once this share of its window is present.
MIN_WINDOW_COVERAGE = 0.9


def _trailing_totals(values: np.ndarray, window: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    finite = finite_or(values, 0.0)
    valid = np.isfinite(values).astype(float)
    csum = np.concatenate(([0.0], np.cumsum(finite)))
    csq = np.concatenate(([0.0], np.cumsum(finite * finite)))
    cvalid = np.concatenate(([0.0], np.cumsum(valid)))
    idx = np.arange(values.size)
    lo = np.maximum(idx - window + 1, 0)
    return (
        csum[idx + 1] - csum[lo],
        csq[idx + 1] - csq[lo],
        cvalid[idx + 1] - cvalid[lo],
    )


def rolling_sum(values: np.ndarray, window: int) -> np.ndarray:
    """Trailing sum over ``window`` bars, requiring a complete window.

    Sums stay strict: a partial window would silently understate a quantity like
    traded volume, which is not the same thing as a smaller quantity.
    """
    total, _, count = _trailing_totals(values, window)
    out = np.where(count >= window, total, np.nan)
    out[: window - 1] = np.nan
    return out


def rolling_mean(values: np.ndarray, window: int) -> np.ndarray:
    """Trailing mean over the observations actually present in the window.

    Statistics are tolerant where sums are strict.  Requiring a perfect window
    would be catastrophic here: the archive is missing roughly one bar in a
    thousand, and under a strict rule a single gap invalidates every window that
    contains it, which silently deleted about half of the z-scored history and
    made tradability depend on where the gaps happened to fall.
    """
    total, _, count = _trailing_totals(values, window)
    floor = max(2.0, MIN_WINDOW_COVERAGE * window)
    out = np.where(count >= floor, total / np.maximum(count, 1.0), np.nan)
    out[: int(floor) - 1] = np.nan
    return out


def rolling_std(values: np.ndarray, window: int) -> np.ndarray:
    total, total_sq, count = _trailing_totals(values, window)
    floor = max(2.0, MIN_WINDOW_COVERAGE * window)
    safe = np.maximum(count, 1.0)
    mean = total / safe
    var = np.maximum(total_sq / safe - mean * mean, 0.0)
    out = np.where(count >= floor, np.sqrt(var), np.nan)
    out[: int(floor) - 1] = np.nan
    return out


def zscore(values: np.ndarray, window: int) -> np.ndarray:
    """Trailing z-score using statistics that exclude the current observation."""
    prior = _shift(values, 1)
    mean = rolling_mean(prior, window)
    std = rolling_std(prior, window)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = (values - mean) / std
    return np.where(np.isfinite(out) & (std > 0), out, np.nan)


@dataclass(frozen=True)
class FeatureSet:
    symbol: str
    grid: np.ndarray
    close: np.ndarray
    open_: np.ndarray
    high: np.ndarray
    low: np.ndarray
    mark: np.ndarray
    quote_volume: np.ndarray
    columns: dict[str, np.ndarray]
    funding_time: np.ndarray
    funding_rate: np.ndarray
    tradable: np.ndarray

    def get(self, name: str) -> np.ndarray:
        return self.columns[name]


def settled_funding_series(
    grid: np.ndarray, funding_time: np.ndarray, funding_rate: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Per-bar settled funding and the last known rate at each boundary.

    ``charged[i]`` is the funding settled inside bar ``i``; a position held over
    that bar pays it.  ``last_rate[i]`` is the most recent settled rate whose
    event time is at or before the close of bar ``i``.
    """
    charged = np.zeros(grid.size)
    last_rate = np.full(grid.size, np.nan)
    if funding_time.size == 0:
        return charged, last_rate
    bar_ms = int(grid[1] - grid[0]) if grid.size > 1 else 300_000
    idx = np.searchsorted(grid, funding_time, side="right") - 1
    keep = (idx >= 0) & (idx < grid.size)
    np.add.at(charged, idx[keep], funding_rate[keep])
    # last settled rate available at the close of each bar
    positions = np.searchsorted(funding_time, grid + bar_ms, side="right") - 1
    valid = positions >= 0
    last_rate[valid] = funding_rate[positions[valid]]
    return charged, last_rate


def build_features(panel, contract: dict) -> FeatureSet:
    close = panel.values["close"]
    open_ = panel.values["open"]
    high = panel.values["high"]
    low = panel.values["low"]
    mark = panel.values["mark"]
    volume = panel.values["volume"]
    quote_volume = panel.values["quote_volume"]
    trades = panel.values["trades"]
    taker_buy_base = panel.values["taker_buy_base"]
    premium = panel.values["premium"]

    oi = _shift(panel.values["open_interest"], 1)
    oi_value = _shift(panel.values["open_interest_value"], 1)
    global_ratio = _shift(panel.values["global_account_ratio"], 1)
    top_account = _shift(panel.values["toptrader_account_ratio"], 1)
    top_position = _shift(panel.values["toptrader_position_ratio"], 1)
    taker_ratio = _shift(panel.values["taker_volume_ratio"], 1)

    with np.errstate(invalid="ignore", divide="ignore"):
        log_close = np.log(close)
        ret = np.diff(log_close, prepend=np.nan)
        taker_imbalance = np.where(
            volume > 0, (2.0 * taker_buy_base - volume) / volume, np.nan
        )
        avg_trade_quote = np.where(trades > 0, quote_volume / trades, np.nan)

    charged_funding, last_funding = settled_funding_series(
        panel.grid, panel.funding_time, panel.funding_rate
    )

    columns: dict[str, np.ndarray] = {
        "ret_1": ret,
        "premium": premium,
        "funding_charged": charged_funding,
        "funding_last": last_funding,
        "taker_imbalance_1": taker_imbalance,
        "open_interest": oi,
        "open_interest_value": oi_value,
        "global_account_ratio": global_ratio,
        "toptrader_account_ratio": top_account,
        "toptrader_position_ratio": top_position,
        "taker_volume_ratio_5m": taker_ratio,
    }

    windows = {
        "15m": 3,
        "1h": 12,
        "4h": 48,
        "12h": 144,
        "1d": 288,
    }
    vol_window = 12 * BARS_PER_DAY  # twelve days of five-minute returns
    rv = rolling_std(ret, vol_window)
    columns["rv_12d"] = rv

    with np.errstate(invalid="ignore", divide="ignore"):
        for label, window in windows.items():
            past_close = _shift(close, window)
            ret_w = np.log(close / past_close)
            columns[f"ret_{label}"] = ret_w
            columns[f"ret_{label}_norm"] = np.where(
                rv > 0, ret_w / (rv * np.sqrt(window)), np.nan
            )

            past_oi = _shift(oi, window)
            d_oi = np.where(past_oi > 0, (oi - past_oi) / past_oi, np.nan)
            columns[f"d_oi_{label}"] = d_oi
            columns[f"d_oi_{label}_z"] = zscore(d_oi, 30 * BARS_PER_DAY)

            columns[f"taker_imbalance_{label}"] = np.where(
                rolling_sum(volume, window) > 0,
                (2.0 * rolling_sum(taker_buy_base, window) - rolling_sum(volume, window))
                / rolling_sum(volume, window),
                np.nan,
            )
            columns[f"quote_volume_{label}"] = rolling_sum(quote_volume, window)
            columns[f"funding_sum_{label}"] = rolling_sum(charged_funding, window)

        columns["premium_1h"] = rolling_mean(premium, 12)
        columns["premium_1d"] = rolling_mean(premium, BARS_PER_DAY)
        columns["premium_z"] = zscore(premium, 30 * BARS_PER_DAY)
        # ``funding_last`` only changes three times a day, so its z-score window
        # is expressed in bars of history, not in settlements: thirty days is
        # about ninety funding events.
        columns["funding_last_z"] = zscore(last_funding, 30 * BARS_PER_DAY)
        columns["funding_sum_3d"] = rolling_sum(charged_funding, 3 * BARS_PER_DAY)
        columns["global_account_ratio_z"] = zscore(global_ratio, 30 * BARS_PER_DAY)
        columns["toptrader_position_ratio_z"] = zscore(top_position, 30 * BARS_PER_DAY)
        columns["toptrader_account_ratio_z"] = zscore(top_account, 30 * BARS_PER_DAY)
        columns["taker_volume_ratio_z"] = zscore(taker_ratio, 30 * BARS_PER_DAY)
        columns["avg_trade_quote_z"] = zscore(avg_trade_quote, 30 * BARS_PER_DAY)
        columns["oi_value_share"] = np.where(
            rolling_sum(quote_volume, BARS_PER_DAY) > 0,
            oi_value / rolling_sum(quote_volume, BARS_PER_DAY),
            np.nan,
        )

    tradable = (
        np.isfinite(close)
        & np.isfinite(open_)
        & np.isfinite(quote_volume)
        & (quote_volume > 0)
    )
    return FeatureSet(
        symbol=panel.symbol,
        grid=panel.grid,
        close=close,
        open_=open_,
        high=high,
        low=low,
        mark=mark,
        quote_volume=quote_volume,
        columns=columns,
        funding_time=panel.funding_time,
        funding_rate=panel.funding_rate,
        tradable=tradable,
    )


POSITIONING_STATES = (
    "NEW_LONGS",
    "SHORT_COVERING",
    "NEW_SHORTS",
    "LONG_LIQUIDATION",
)


def positioning_state(ret_w: np.ndarray, d_oi_w: np.ndarray) -> np.ndarray:
    """Encode the four price/open-interest quadrants.

    ``0`` new longs, ``1`` short covering, ``2`` new shorts, ``3`` long
    liquidation and ``-1`` where either input is missing or exactly flat.
    """
    state = np.full(ret_w.shape, -1, dtype=np.int8)
    ok = np.isfinite(ret_w) & np.isfinite(d_oi_w) & (ret_w != 0) & (d_oi_w != 0)
    up = ret_w > 0
    build = d_oi_w > 0
    state[ok & up & build] = 0
    state[ok & up & ~build] = 1
    state[ok & ~up & build] = 2
    state[ok & ~up & ~build] = 3
    return state
