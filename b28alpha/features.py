"""Causal B28 features and executable forward targets."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from b25engine.costs import spread_bps_proxy

from .contracts import (
    ECONOMIC_CONTRACT,
    FAMILY_SPECS,
    M15_MS,
    PRIMARY_HORIZON_BARS,
)
from .data import DevelopmentData
from .mathutils import (
    ewma,
    lag,
    log_return,
    rolling_sum,
    trailing_z,
)


@dataclass(frozen=True)
class FeatureBundle:
    data: DevelopmentData
    decision_rows: np.ndarray
    targets: dict[int, np.ndarray]
    spread_bps: np.ndarray
    estimated_round_trip_cost: np.ndarray
    returns_15m: np.ndarray
    returns_1h: np.ndarray
    returns_4h: np.ndarray
    volatility_4h: np.ndarray
    flow_imbalance: np.ndarray
    flow_state: np.ndarray
    mark_imbalance: np.ndarray
    premium_change_4h: np.ndarray
    funding_24h: np.ndarray
    oi_change_4h: np.ndarray
    liquidity_z: np.ndarray
    buy_count: np.ndarray
    sell_count: np.ndarray
    hawkes_buy_state: np.ndarray
    hawkes_sell_state: np.ndarray


def _decision_rows(opens: np.ndarray) -> np.ndarray:
    close_ms = opens + M15_MS
    hour_ms = 3_600_000
    exact_hour = (close_ms % hour_ms) == 0
    hour = (close_ms // hour_ms) % 24
    # The 20:00 decision would exit at the next UTC boundary.  It is excluded
    # so the portfolio is already flat before that boundary.
    allowed_hour = np.isin(hour, np.asarray([0, 4, 8, 12, 16]))
    return np.flatnonzero(exact_hour & allowed_hour).astype(np.int64)


def _forward_return(
    opens: np.ndarray,
    active: np.ndarray,
    horizon: int,
) -> np.ndarray:
    out = np.full(opens.shape, np.nan, dtype=np.float64)
    entry_index = 1
    exit_index = 1 + int(horizon)
    if exit_index >= opens.shape[0]:
        return out
    entry = opens[entry_index : opens.shape[0] - horizon]
    exit_ = opens[exit_index:]
    source_active = active[: opens.shape[0] - exit_index]
    target_active = active[exit_index:]
    with np.errstate(invalid="ignore", divide="ignore"):
        value = exit_ / entry - 1.0
    value[~source_active | ~target_active] = np.nan
    out[: value.shape[0]] = value
    return out


def _hawkes_state(events: np.ndarray, decay: float) -> np.ndarray:
    out = np.full(events.shape, np.nan, dtype=np.float64)
    state = np.zeros(events.shape[1], dtype=np.float64)
    for index in range(events.shape[0]):
        row = events[index]
        observed = np.isfinite(row) & (row >= 0.0)
        state *= decay
        state[observed] += row[observed]
        out[index, observed] = state[observed]
    return out


def build_features(data: DevelopmentData) -> FeatureBundle:
    close = data.fields["close"]
    high = data.fields["high"]
    low = data.fields["low"]
    quote = data.fields["quote_volume"]
    trade_count = data.fields["trade_count"]
    taker_buy_quote = data.fields["taker_buy_quote"]

    with np.errstate(invalid="ignore", divide="ignore"):
        buy_share = taker_buy_quote / quote
    buy_share = np.where(
        np.isfinite(buy_share), np.clip(buy_share, 0.0, 1.0), np.nan
    )
    flow_imbalance = 2.0 * buy_share - 1.0
    buy_count = trade_count * buy_share
    sell_count = trade_count * (1.0 - buy_share)
    with np.errstate(invalid="ignore", divide="ignore"):
        buy_mark = taker_buy_quote / np.maximum(buy_count, 1.0)
        sell_mark = (quote - taker_buy_quote) / np.maximum(sell_count, 1.0)
        mark_imbalance = np.log(
            np.maximum(buy_mark, 1e-12) / np.maximum(sell_mark, 1e-12)
        )
    mark_imbalance = np.clip(mark_imbalance, -8.0, 8.0)

    returns_15m = log_return(close, 1)
    returns_1h = log_return(close, 4)
    returns_4h = log_return(close, 16)
    volatility_4h = np.sqrt(
        rolling_sum(
            returns_15m * returns_15m, 16, minimum=12
        )
    )
    flow_state = ewma(flow_imbalance, alpha=0.10)
    premium_change_4h = (
        data.fields["premium_close"]
        - lag(data.fields["premium_close"], 16)
    )
    funding_24h = rolling_sum(
        data.fields["funding_applied"], 96, minimum=64
    )
    oi = data.orthogonal["sum_open_interest"]
    with np.errstate(invalid="ignore", divide="ignore"):
        log_oi = np.log(np.maximum(oi, 1e-12))
    oi_change_4h = log_oi - lag(log_oi, 16)
    liquidity_z = trailing_z(np.log(np.maximum(quote, 1.0)), 96)

    spread = spread_bps_proxy(high, low, close, trade_count)
    notional = ECONOMIC_CONTRACT.notional_per_trade_usdt
    with np.errstate(invalid="ignore", divide="ignore"):
        participation = notional / quote
    impact = (
        ECONOMIC_CONTRACT.impact_coefficient_bps
        * np.sqrt(np.maximum(participation, 0.0))
    )
    slippage = np.maximum(
        ECONOMIC_CONTRACT.minimum_slippage_bps_per_side,
        spread / 2.0,
    )
    round_trip_bps = 2.0 * (
        ECONOMIC_CONTRACT.taker_fee_bps_per_side + slippage + impact
    )
    estimated_cost = round_trip_bps / 10_000.0
    estimated_cost[~np.isfinite(estimated_cost)] = np.nan

    decay = float(FAMILY_SPECS["H"]["decay_per_15m"])
    return FeatureBundle(
        data=data,
        decision_rows=_decision_rows(data.opens),
        targets={
            horizon: _forward_return(
                data.fields["open"], data.active, horizon
            )
            for horizon in (8, PRIMARY_HORIZON_BARS, 32)
        },
        spread_bps=spread,
        estimated_round_trip_cost=estimated_cost,
        returns_15m=returns_15m,
        returns_1h=returns_1h,
        returns_4h=returns_4h,
        volatility_4h=volatility_4h,
        flow_imbalance=flow_imbalance,
        flow_state=flow_state,
        mark_imbalance=mark_imbalance,
        premium_change_4h=premium_change_4h,
        funding_24h=funding_24h,
        oi_change_4h=oi_change_4h,
        liquidity_z=liquidity_z,
        buy_count=buy_count,
        sell_count=sell_count,
        hawkes_buy_state=_hawkes_state(buy_count, decay),
        hawkes_sell_state=_hawkes_state(sell_count, decay),
    )
