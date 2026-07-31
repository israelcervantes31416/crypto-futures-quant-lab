"""Realistic fills on one-minute data, plus the cost model the thesis must survive.

The sequence is the one the mission requires: the decision bar closes, the state is
complete, latency elapses, and only then is a price reachable.  Entry and exit are
one-minute opens, never the last price of the signal bar.  The hard stop is triggered by
observed one-minute lows and highs inside the hold, in time order, so a stop that would
have been hit before the horizon is honoured.

Costs scale with the contemporaneous volatility state.  A flat round trip is the optimistic
case for a policy that only trades extreme volatility, so slippage is proportional to
volatility and calibrated so its unconditional mean equals the variable cost prior
campaigns assumed.  A worst-case bound fills at the adverse extreme of the entry minute.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .data import MINUTE_MS, Minutes

_EPS = 1e-16


@dataclass(frozen=True)
class CostModel:
    fee_bps_per_side: float
    variable_bps_at_median: float
    multiplier_cap: float
    adverse_multiplier: float
    median_sigma_bar: float

    @property
    def fee_round_trip_bps(self) -> float:
        return 2.0 * self.fee_bps_per_side

    def multiplier(self, sigma_bar: np.ndarray) -> np.ndarray:
        return np.clip(
            np.asarray(sigma_bar) / max(self.median_sigma_bar, _EPS),
            0.25,
            self.multiplier_cap,
        )

    def variable_bps(self, sigma_bar: np.ndarray, *, adverse: bool = False) -> np.ndarray:
        base = self.variable_bps_at_median * self.multiplier(sigma_bar)
        return base * (self.adverse_multiplier if adverse else 1.0)

    def total_bps(self, sigma_bar: np.ndarray, *, adverse: bool = False) -> np.ndarray:
        return self.fee_round_trip_bps + self.variable_bps(sigma_bar, adverse=adverse)

    def as_dict(self) -> dict:
        return {
            "fee_bps_per_side": self.fee_bps_per_side,
            "fee_round_trip_bps": self.fee_round_trip_bps,
            "variable_bps_at_median_volatility": self.variable_bps_at_median,
            "multiplier_cap": self.multiplier_cap,
            "adverse_multiplier": self.adverse_multiplier,
            "median_sigma_bar_bps": self.median_sigma_bar * 1e4,
        }

    @classmethod
    def from_contract(cls, economics: dict, median_sigma_bar: float) -> "CostModel":
        return cls(
            fee_bps_per_side=float(economics["taker_fee_bps_per_side"]),
            variable_bps_at_median=float(economics["variable_cost_bps_at_median_volatility"]),
            multiplier_cap=float(economics["variable_cost_multiplier_cap"]),
            adverse_multiplier=float(economics["adverse_variable_cost_multiplier"]),
            median_sigma_bar=float(median_sigma_bar),
        )


@dataclass
class Fill:
    entry_ms: int
    exit_ms: int
    entry_price: float
    exit_price: float
    gross_bps: float
    exit_reason: str
    minutes_held: int
    worst_case_entry_price: float
    worst_case_gross_bps: float
    max_adverse_excursion_bps: float
    max_favourable_excursion_bps: float


def settle(
    minutes: Minutes,
    column: int,
    decision_close_ms: int,
    side: int,
    *,
    hold_minutes: int,
    hard_stop_bps: float,
    latency_minutes: int,
) -> Fill | None:
    """Resolve one trade against observed one-minute bars, in time order."""
    entry_ms = decision_close_ms + latency_minutes * MINUTE_MS
    entry_row = minutes.index_of(entry_ms)
    if entry_row < 0:
        return None
    # Mandatory daily flat is absolute: latency can push the horizon one minute past
    # 00:00 UTC, and a position must never survive the boundary, so the horizon is
    # clamped to the flat minute itself.
    flat_ms = (entry_ms // 86_400_000 + 1) * 86_400_000
    flat_row = minutes.index_of(flat_ms)
    horizon_row = entry_row + hold_minutes
    if flat_row >= 0:
        horizon_row = min(horizon_row, flat_row)
    if horizon_row >= minutes.opens.size or horizon_row <= entry_row:
        return None
    entry_price = float(minutes.open_[entry_row, column])
    if not np.isfinite(entry_price) or entry_price <= 0:
        return None

    highs = minutes.high[entry_row:horizon_row + 1, column]
    lows = minutes.low[entry_row:horizon_row + 1, column]
    if not (np.isfinite(highs).all() and np.isfinite(lows).all()):
        return None

    stop_price = entry_price * (
        1.0 - hard_stop_bps / 1e4 if side > 0 else 1.0 + hard_stop_bps / 1e4
    )
    breach = (lows <= stop_price) if side > 0 else (highs >= stop_price)
    breach[0] = False        # the entry minute's own extreme cannot stop us out at entry
    if breach.any():
        offset = int(np.argmax(breach))
        exit_row = entry_row + offset
        exit_price = stop_price
        reason = "hard_stop"
    else:
        exit_row = horizon_row
        exit_price = float(minutes.open_[horizon_row, column])
        reason = "horizon"
    if not np.isfinite(exit_price) or exit_price <= 0:
        return None

    span_high = float(np.nanmax(highs[: exit_row - entry_row + 1]))
    span_low = float(np.nanmin(lows[: exit_row - entry_row + 1]))
    if side > 0:
        mae = (span_low / entry_price - 1.0) * 1e4
        mfe = (span_high / entry_price - 1.0) * 1e4
        worst_entry = float(minutes.high[entry_row, column])
    else:
        mae = -(span_high / entry_price - 1.0) * 1e4
        mfe = -(span_low / entry_price - 1.0) * 1e4
        worst_entry = float(minutes.low[entry_row, column])

    gross = side * np.log(exit_price / entry_price) * 1e4
    worst_gross = side * np.log(exit_price / max(worst_entry, _EPS)) * 1e4
    return Fill(
        entry_ms=int(minutes.opens[entry_row]),
        exit_ms=int(minutes.opens[exit_row]),
        entry_price=entry_price,
        exit_price=exit_price,
        gross_bps=float(gross),
        exit_reason=reason,
        minutes_held=int(exit_row - entry_row),
        worst_case_entry_price=worst_entry,
        worst_case_gross_bps=float(worst_gross),
        max_adverse_excursion_bps=float(mae),
        max_favourable_excursion_bps=float(mfe),
    )


def funding_cost_bps(
    stamps: np.ndarray, rates: np.ndarray, side: int, entry_ms: int, exit_ms: int
) -> float:
    """Funding actually paid or received while the position was open, cost-positive."""
    if stamps.size == 0:
        return 0.0
    inside = (stamps > entry_ms) & (stamps <= exit_ms)
    if not inside.any():
        return 0.0
    return float(side * rates[inside].sum() * 1e4)


def run_portfolio(
    opportunities: list[dict],
    minutes: Minutes,
    funding: dict[str, tuple[np.ndarray, np.ndarray]],
    costs: CostModel,
    *,
    hold_minutes: int,
    hard_stop_bps: float,
    latency_minutes: int,
    notional: float,
    daily_loss_limit: float,
    one_position: bool = True,
) -> list[dict]:
    """Chronological one-position book with a daily loss limit and mandatory daily flat.

    Opportunities arrive sorted by decision time.  Only one position may be open, so a
    signal that arrives while the book is busy is skipped rather than queued: that is what
    the live runtime will do, and pretending otherwise would inflate the trade count.
    """
    trades: list[dict] = []
    busy_until_ms = -1
    day_pnl: dict[int, float] = {}
    for row in opportunities:
        decision_ms = row["decision_close_ms"]
        if one_position and decision_ms < busy_until_ms:
            continue
        day = decision_ms // 86_400_000
        if day_pnl.get(day, 0.0) <= -abs(daily_loss_limit):
            continue
        symbol = row["symbol"]
        fill = settle(
            minutes,
            minutes.column(symbol),
            decision_ms,
            row["side"],
            hold_minutes=hold_minutes,
            hard_stop_bps=hard_stop_bps,
            latency_minutes=latency_minutes,
        )
        if fill is None:
            continue
        sigma = row["sigma_bar"]
        variable = float(costs.variable_bps(sigma))
        variable_adverse = float(costs.variable_bps(sigma, adverse=True))
        stamps, rates = funding.get(symbol, (np.zeros(0, np.int64), np.zeros(0)))
        fund = funding_cost_bps(stamps, rates, row["side"], fill.entry_ms, fill.exit_ms)
        fee = costs.fee_round_trip_bps
        net_bps = fill.gross_bps - fee - variable - fund
        adverse_bps = fill.worst_case_gross_bps - fee - variable_adverse - abs(fund)
        pnl = net_bps * notional / 1e4
        day_pnl[day] = day_pnl.get(day, 0.0) + pnl
        busy_until_ms = fill.exit_ms
        trades.append(
            {
                "symbol": symbol,
                "side": int(row["side"]),
                "decision_close_ms": int(decision_ms),
                "entry_ms": fill.entry_ms,
                "exit_ms": fill.exit_ms,
                "entry_price": fill.entry_price,
                "exit_price": fill.exit_price,
                "minutes_held": fill.minutes_held,
                "exit_reason": fill.exit_reason,
                "gross_bps": fill.gross_bps,
                "worst_case_gross_bps": fill.worst_case_gross_bps,
                "fee_bps": fee,
                "variable_bps": variable,
                "variable_bps_adverse": variable_adverse,
                "funding_bps": fund,
                "net_bps": float(net_bps),
                "adverse_net_bps": float(adverse_bps),
                "notional": float(notional),
                "net_pnl": float(pnl),
                "adverse_net_pnl": float(adverse_bps * notional / 1e4),
                "gross_pnl": float(fill.gross_bps * notional / 1e4),
                "sigma_bar_bps": float(sigma * 1e4),
                "volatility_percentile": float(row["percentile"]),
                "trend_bps": float(row["trend"] * 1e4),
                "mae_bps": fill.max_adverse_excursion_bps,
                "mfe_bps": fill.max_favourable_excursion_bps,
                "day": int(day),
                "month": str(np.datetime64(int(fill.entry_ms), "ms"))[:7],
                "date": str(np.datetime64(int(fill.entry_ms), "ms"))[:10],
            }
        )
    return trades
