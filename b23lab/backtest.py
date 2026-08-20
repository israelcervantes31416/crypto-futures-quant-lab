"""Chronological B23 engine with mandatory next-open decisions."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from b21_3bot.risk_analytics import PortfolioRiskAnalytics, RiskAnalyticsError
from b22lab.costs import (
    admissible, funding_cost_fraction, quantize_quantity, spread_bps_proxy)


@dataclass(frozen=True)
class EntryIntent:
    signal_index: int
    execute_index: int
    column: int
    side: int
    strength: float
    horizon_bars: int
    reason: str
    volatility_15m: float
    quote_volume_15m: float
    spread_bps: float


@dataclass
class Position:
    symbol: str
    column: int
    side: int
    signal_index: int
    entry_index: int
    entry_price: float
    quantity: float
    stop_price: float
    initial_risk_usdt: float
    entry_fee_usdt: float
    entry_slippage_usdt: float
    horizon_bars: int
    reason: str
    mfe_fraction: float = 0.0
    mae_fraction: float = 0.0


@dataclass
class Trade:
    symbol: str
    side: int
    signal_index: int
    entry_index: int
    exit_signal_index: int
    exit_index: int
    entry_price: float
    exit_price: float
    quantity: float
    gross_usdt: float
    fees_usdt: float
    slippage_usdt: float
    funding_usdt: float
    net_usdt: float
    exit_reason: str
    entry_reason: str
    mfe_fraction: float
    mae_fraction: float
    initial_risk_usdt: float

    @property
    def duration_bars(self) -> int:
        return self.exit_index - self.entry_index


@dataclass
class RunResult:
    trades: list[Trade]
    equity_curve: np.ndarray
    bar_index: np.ndarray
    decisions: int
    abstentions: int
    rejected: dict = field(default_factory=dict)


class MarketView:
    def __init__(self, panel, features):
        self.panel = panel
        self.features = features
        self.open = panel.field("open")
        self.high = panel.field("high")
        self.low = panel.field("low")
        self.close = panel.field("close")
        self.quote = panel.field("quote")
        self.funding = panel.field("funding_applied")
        self.volatility = features["realised_vol_24h"]
        self.spread_bps = spread_bps_proxy(
            self.high, self.low, self.close, panel.field("count"))
        self.universe = panel.universe_mask()

    def eligible(self, bar: int) -> list[int]:
        valid = (
            self.universe[bar]
            & np.isfinite(self.close[bar]) & (self.close[bar] > 0)
            & np.isfinite(self.volatility[bar])
            & (self.volatility[bar] > 0)
            & np.isfinite(self.quote[bar]) & (self.quote[bar] > 0)
        )
        return np.flatnonzero(valid).tolist()


def execution_slippage_bps(
        spread_bps: float, participation: float, stress: float) -> float:
    return float(stress) * (
        max(1.5, float(spread_bps) / 2.0)
        + 15.0 * np.sqrt(max(0.0, float(participation))))


def estimated_roundtrip_bps(
        spread_bps: float, *, participation: float = 0.001,
        stress: float = 1.0) -> float:
    return float(stress) * 10.0 + 2.0 * execution_slippage_bps(
        spread_bps, participation, stress)


def _execution_costs(
        notional: float, quote_volume: float, spread_bps: float,
        stress: float) -> tuple[float, float]:
    participation = (
        notional / quote_volume if quote_volume > 0 else 1.0)
    fee = notional * 0.0005 * float(stress)
    slippage = notional * execution_slippage_bps(
        spread_bps, participation, stress) / 10_000.0
    return float(fee), float(slippage)


def run_backtest(
        panel, features, policy, *, first_bar: int, last_bar: int,
        initial_equity: float = 5_000.0, cost_stress: float = 1.0,
        maximum_entries_per_day: int = 3) -> RunResult:
    """Run one contiguous fold; every discretionary fill is one open later."""
    view = MarketView(panel, features)
    policy.prepare(view, first_bar, last_bar)
    positions: dict[int, Position] = {}
    pending_entries: list[EntryIntent] = []
    pending_exits: dict[int, tuple[int, str, float]] = {}
    trades: list[Trade] = []
    rejected: dict[str, int] = {}
    curve = []
    bars = []
    decisions = abstentions = 0
    equity = float(initial_equity)
    entries_by_day: dict[int, int] = {}

    def reject(reason: str) -> None:
        rejected[reason] = rejected.get(reason, 0) + 1

    def close_position(
            position: Position, bar: int, price: float, reason: str,
            exit_signal: int, spread: float) -> None:
        nonlocal equity
        notional = position.quantity * price
        quote_volume = float(view.quote[max(0, exit_signal), position.column])
        fee, slippage = _execution_costs(
            notional, quote_volume, spread, cost_stress)
        funding = position.quantity * position.entry_price * (
            funding_cost_fraction(
                view.funding, entry_index=position.entry_index,
                exit_index=bar, column=position.column, side=position.side))
        gross = (
            (price - position.entry_price)
            * position.quantity * position.side)
        fees = position.entry_fee_usdt + fee
        total_slippage = position.entry_slippage_usdt + slippage
        net = gross - fees - total_slippage - funding
        trades.append(Trade(
            symbol=position.symbol,
            side=position.side,
            signal_index=position.signal_index,
            entry_index=position.entry_index,
            exit_signal_index=exit_signal,
            exit_index=bar,
            entry_price=position.entry_price,
            exit_price=price,
            quantity=position.quantity,
            gross_usdt=float(gross),
            fees_usdt=float(fees),
            slippage_usdt=float(total_slippage),
            funding_usdt=float(funding),
            net_usdt=float(net),
            exit_reason=reason,
            entry_reason=position.reason,
            mfe_fraction=position.mfe_fraction,
            mae_fraction=position.mae_fraction,
            initial_risk_usdt=position.initial_risk_usdt,
        ))
        equity += float(net)
        positions.pop(position.column, None)
        pending_exits.pop(position.column, None)

    for bar in range(int(first_bar), int(last_bar)):
        # 1. Decisions made at t-1 execute at the open of t.
        for column, (signal_bar, reason, spread) in list(
                pending_exits.items()):
            position = positions.get(column)
            price = float(view.open[bar, column])
            if position is not None and np.isfinite(price) and price > 0:
                close_position(
                    position, bar, price, reason, signal_bar, spread)

        due = [row for row in pending_entries if row.execute_index == bar]
        pending_entries = [
            row for row in pending_entries if row.execute_index > bar]
        for intent in due:
            if intent.column in positions:
                reject("ALREADY_OPEN_AT_EXECUTION")
                continue
            if len(positions) >= 3:
                reject("MAX_POSITIONS_AT_EXECUTION")
                continue
            price = float(view.open[bar, intent.column])
            if not np.isfinite(price) or price <= 0:
                reject("INVALID_NEXT_OPEN")
                continue
            try:
                sized = PortfolioRiskAnalytics.size(
                    equity=equity,
                    price=price,
                    risk_fraction=0.0035,
                    volatility_15m=intent.volatility_15m,
                    maximum_notional_fraction=0.125,
                    quote_volume_15m=intent.quote_volume_15m,
                    liquidity_participation_cap=0.001)
            except RiskAnalyticsError:
                reject("SIZING_REJECTED")
                continue
            quantity = quantize_quantity(float(sized["quantity"]))
            ok, reason = admissible(quantity, price)
            if not ok:
                reject(reason)
                continue
            notional = quantity * price
            fee, slippage = _execution_costs(
                notional, intent.quote_volume_15m,
                intent.spread_bps, cost_stress)
            stop_fraction = float(sized["stop_fraction"])
            positions[intent.column] = Position(
                symbol=panel.symbols[intent.column],
                column=intent.column,
                side=intent.side,
                signal_index=intent.signal_index,
                entry_index=bar,
                entry_price=price,
                quantity=quantity,
                stop_price=price * (
                    1.0 - stop_fraction if intent.side > 0
                    else 1.0 + stop_fraction),
                initial_risk_usdt=notional * stop_fraction,
                entry_fee_usdt=fee,
                entry_slippage_usdt=slippage,
                horizon_bars=intent.horizon_bars,
                reason=intent.reason,
            )

        # 2. Exchange protective stop acts during the bar.
        for position in list(positions.values()):
            high = float(view.high[bar, position.column])
            low = float(view.low[bar, position.column])
            opened = float(view.open[bar, position.column])
            if not all(np.isfinite(value) for value in (high, low, opened)):
                continue
            if position.side > 0:
                position.mfe_fraction = max(
                    position.mfe_fraction,
                    high / position.entry_price - 1.0)
                position.mae_fraction = min(
                    position.mae_fraction,
                    low / position.entry_price - 1.0)
                stopped = low <= position.stop_price
                stop_fill = min(opened, position.stop_price)
            else:
                position.mfe_fraction = max(
                    position.mfe_fraction,
                    1.0 - low / position.entry_price)
                position.mae_fraction = min(
                    position.mae_fraction,
                    1.0 - high / position.entry_price)
                stopped = high >= position.stop_price
                stop_fill = max(opened, position.stop_price)
            if stopped:
                spread = float(view.spread_bps[max(first_bar, bar - 1),
                                               position.column])
                close_position(
                    position, bar, stop_fill, "STOP", bar - 1, spread)

        # 3. Manage at the confirmed close; exits are still t+1.
        for position in list(positions.values()):
            held = bar - position.entry_index
            reason = (
                "HARD_CAP_23H" if held >= 92
                else policy.exit_reason(bar, position))
            if reason and bar + 1 < last_bar:
                pending_exits[position.column] = (
                    bar, reason,
                    float(view.spread_bps[bar, position.column]))

        # 4. New hourly decisions; reserve pending capacity and daily budget.
        eligible = view.eligible(bar)
        candidates = policy.entries(bar, eligible)
        decisions += 1
        if not candidates:
            abstentions += 1
        reserved = {row.column for row in pending_entries}
        day = int(panel.opens[bar] // 86_400_000)
        remaining_daily = (
            int(maximum_entries_per_day) - entries_by_day.get(day, 0))
        capacity = 3 - len(positions) - len(reserved)
        for column, side, strength, horizon, reason in candidates:
            if capacity <= 0 or remaining_daily <= 0:
                reject("ENTRY_BUDGET")
                break
            if column in positions or column in reserved:
                reject("ALREADY_OPEN_OR_PENDING")
                continue
            if bar + 1 >= last_bar:
                reject("NO_NEXT_BAR_IN_FOLD")
                continue
            pending_entries.append(EntryIntent(
                signal_index=bar,
                execute_index=bar + 1,
                column=column,
                side=side,
                strength=float(strength),
                horizon_bars=int(horizon),
                reason=reason,
                volatility_15m=float(view.volatility[bar, column]),
                quote_volume_15m=float(view.quote[bar, column]),
                spread_bps=float(view.spread_bps[bar, column]),
            ))
            reserved.add(column)
            entries_by_day[day] = entries_by_day.get(day, 0) + 1
            capacity -= 1
            remaining_daily -= 1

        unrealised = 0.0
        for position in positions.values():
            price = float(view.close[bar, position.column])
            if np.isfinite(price):
                unrealised += (
                    (price - position.entry_price)
                    * position.quantity * position.side
                    - position.entry_fee_usdt
                    - position.entry_slippage_usdt)
        curve.append(equity + unrealised)
        bars.append(bar)

    # Fold boundary is flat; no trade crosses an unevaluated gap.
    final_bar = int(last_bar) - 1
    for position in list(positions.values()):
        price = float(view.close[final_bar, position.column])
        if not np.isfinite(price) or price <= 0:
            price = position.entry_price
        close_position(
            position, final_bar, price, "FOLD_END_FLATTEN",
            final_bar, float(view.spread_bps[final_bar, position.column]))
    if curve:
        curve[-1] = equity
    return RunResult(
        trades=trades,
        equity_curve=np.asarray(curve, dtype=np.float64),
        bar_index=np.asarray(bars, dtype=np.int64),
        decisions=decisions,
        abstentions=abstentions,
        rejected=rejected,
    )

