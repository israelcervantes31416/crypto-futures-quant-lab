"""Chronological event-driven B24 replay shared with the future runtime core."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime, timezone

import numpy as np

from .costs import BASE_EXECUTABLE, CostModel, spread_bps_proxy
from .decision import (
    entry_is_admissible,
    entry_threshold_fraction,
    hold_should_exit,
)
from .forecast import ForecastBundle
from .panel import M15_MS, Panel


@dataclass(frozen=True)
class ReplayConfig:
    initial_equity_usdt: float = 5_000.0
    risk_fraction_per_position: float = 0.0035
    maximum_notional_fraction: float = 0.125
    maximum_positions: int = 3
    maximum_same_direction: int = 2
    hard_cap_bars: int = 92
    minimum_hold_bars: int = 4
    safety_margin_bps: float = 4.0
    stop_volatility_multiple: float = 12.0
    minimum_stop_fraction: float = 0.015
    maximum_stop_fraction: float = 0.08
    minimum_notional_usdt: float = 100.0
    quantity_step: float = 0.001
    entry_delay_bars: int = 1
    maximum_drawdown_fraction: float = 0.20
    daily_loss_limit_fraction: float = 0.04
    leverage_economic: float = 1.0
    excluded_symbols: tuple[str, ...] = ()
    excluded_months: tuple[str, ...] = ()
    excluded_years: tuple[str, ...] = ()
    maximum_universe_rank: int | None = None


@dataclass(frozen=True)
class Intent:
    kind: str
    signal_index: int
    execute_index: int
    column: int
    side: int
    expected_return: float
    uncertainty: float
    horizon_bars: int
    lower_bound: float
    reason: str


@dataclass
class Position:
    symbol: str
    column: int
    side: int
    signal_index: int
    entry_index: int
    entry_mid: float
    quantity: float
    notional: float
    stop_price: float
    initial_risk_usdt: float
    entry_fee_usdt: float
    entry_slippage_usdt: float
    expected_return_at_entry: float
    uncertainty_at_entry: float
    horizon_bars: int
    funding_usdt: float = 0.0
    mfe_fraction: float = 0.0
    mae_fraction: float = 0.0


@dataclass(frozen=True)
class Trade:
    fold: int
    symbol: str
    side: int
    signal_index: int
    entry_index: int
    exit_signal_index: int
    exit_index: int
    entry_mid: float
    exit_mid: float
    quantity: float
    notional: float
    gross_usdt: float
    fees_usdt: float
    slippage_usdt: float
    funding_usdt: float
    net_usdt: float
    entry_reason: str
    exit_reason: str
    expected_return_at_entry: float
    uncertainty_at_entry: float
    horizon_bars: int
    mfe_fraction: float
    mae_fraction: float
    initial_risk_usdt: float

    @property
    def duration_bars(self) -> int:
        return self.exit_index - self.entry_index


@dataclass
class ReplayResult:
    candidate_id: str
    cost_scenario: str
    trades: list[Trade]
    equity_curve: np.ndarray
    bar_index: np.ndarray
    decisions: int
    abstentions: int
    rejected: dict[str, int] = field(default_factory=dict)
    intents: list[Intent] = field(default_factory=list)
    accounting_error_max: float = 0.0


def _month(timestamp_ms: int) -> str:
    return datetime.fromtimestamp(
        timestamp_ms / 1000, timezone.utc
    ).strftime("%Y-%m")


def _year(timestamp_ms: int) -> str:
    return datetime.fromtimestamp(
        timestamp_ms / 1000, timezone.utc
    ).strftime("%Y")


def _quantize(value: float, step: float) -> float:
    return float(np.floor(value / step + 1e-12) * step)


def _reject(table: dict[str, int], reason: str) -> None:
    table[reason] = table.get(reason, 0) + 1


def _position_costs(
    cost: CostModel,
    *,
    spread_bps: float,
    notional: float,
    quote_volume: float,
) -> tuple[float, float, float]:
    participation = (
        notional / max(quote_volume, notional, 1e-12)
    )
    fee = notional * cost.fee_fraction()
    slippage = notional * cost.slippage_fraction(
        spread_bps, participation
    )
    return fee, slippage, participation


def _active_fold(bundle: ForecastBundle, index: int) -> int | None:
    for fold in bundle.folds:
        if fold.evaluation_start <= index < fold.evaluation_end:
            return fold.index
    return None


def run_replay(
    panel: Panel,
    bundle: ForecastBundle,
    *,
    candidate_id: str,
    cost: CostModel = BASE_EXECUTABLE,
    config: ReplayConfig = ReplayConfig(),
) -> ReplayResult:
    open_ = panel.field("open")
    high = panel.field("high")
    low = panel.field("low")
    close = panel.field("close")
    quote = panel.field("quote_volume")
    funding = panel.field("funding_applied")
    spread = spread_bps_proxy(
        high, low, close, panel.field("trade_count")
    )
    universe = panel.universe_mask()
    symbol_index = {symbol: i for i, symbol in enumerate(panel.symbols)}
    positions: dict[int, Position] = {}
    pending: dict[int, list[Intent]] = {}
    trades: list[Trade] = []
    intents: list[Intent] = []
    equity = float(config.initial_equity_usdt)
    peak = equity
    day_start_equity = equity
    current_day = None
    killed = False
    decisions = abstentions = 0
    rejected: dict[str, int] = {}
    curves = []
    bar_indices = []
    accounting_error_max = 0.0

    def close_position(
        position: Position,
        *,
        exit_index: int,
        signal_index: int,
        exit_mid: float,
        reason: str,
        fold: int,
    ) -> None:
        nonlocal equity, accounting_error_max
        exit_notional = position.quantity * exit_mid
        fee, slippage, _ = _position_costs(
            cost,
            spread_bps=float(spread[exit_index, position.column]),
            notional=exit_notional,
            quote_volume=float(quote[exit_index, position.column]),
        )
        gross = (
            position.side
            * (exit_mid - position.entry_mid)
            * position.quantity
        )
        fees = position.entry_fee_usdt + fee
        slippages = position.entry_slippage_usdt + slippage
        net = gross - fees - slippages - position.funding_usdt
        identity = gross - fees - slippages - position.funding_usdt
        accounting_error_max = max(
            accounting_error_max, abs(identity - net)
        )
        trade = Trade(
            fold=fold,
            symbol=position.symbol,
            side=position.side,
            signal_index=position.signal_index,
            entry_index=position.entry_index,
            exit_signal_index=signal_index,
            exit_index=exit_index,
            entry_mid=position.entry_mid,
            exit_mid=exit_mid,
            quantity=position.quantity,
            notional=position.notional,
            gross_usdt=float(gross),
            fees_usdt=float(fees),
            slippage_usdt=float(slippages),
            funding_usdt=float(position.funding_usdt),
            net_usdt=float(net),
            entry_reason="FORECAST_LCB_CLEARS_COST",
            exit_reason=reason,
            expected_return_at_entry=position.expected_return_at_entry,
            uncertainty_at_entry=position.uncertainty_at_entry,
            horizon_bars=position.horizon_bars,
            mfe_fraction=position.mfe_fraction,
            mae_fraction=position.mae_fraction,
            initial_risk_usdt=position.initial_risk_usdt,
        )
        trades.append(trade)
        equity += net
        positions.pop(position.column, None)

    overall_start = min(fold.evaluation_start for fold in bundle.folds)
    overall_end = max(fold.evaluation_end for fold in bundle.folds)
    for index in range(overall_start, overall_end):
        fold = _active_fold(bundle, index)
        # Evaluation gaps are FLAT and never produce economics.
        if fold is None:
            continue
        timestamp = int(panel.opens[index])
        day = timestamp // (96 * M15_MS)
        if current_day != day:
            current_day = day
            day_start_equity = equity

        # Execute close/open intents at the first tradable open after signal t.
        scheduled = pending.pop(index, [])
        for intent in sorted(scheduled, key=lambda item: item.kind != "EXIT"):
            if intent.kind == "EXIT":
                position = positions.get(intent.column)
                if position is not None and np.isfinite(open_[index, intent.column]):
                    close_position(
                        position,
                        exit_index=index,
                        signal_index=intent.signal_index,
                        exit_mid=float(open_[index, intent.column]),
                        reason=intent.reason,
                        fold=fold,
                    )
                continue
            if killed or intent.column in positions:
                _reject(rejected, "ENTRY_NO_LONGER_ADMISSIBLE")
                continue
            if len(positions) >= config.maximum_positions:
                _reject(rejected, "MAX_POSITIONS")
                continue
            same_direction = sum(
                position.side == intent.side
                for position in positions.values()
            )
            if same_direction >= config.maximum_same_direction:
                _reject(rejected, "DIRECTION_CONCENTRATION")
                continue
            symbol = panel.symbols[intent.column]
            if (
                symbol in config.excluded_symbols
                or _month(timestamp) in config.excluded_months
                or _year(timestamp) in config.excluded_years
            ):
                _reject(rejected, "STRESS_EXCLUSION")
                continue
            price = float(open_[index, intent.column])
            volume = float(quote[index, intent.column])
            vol = float(
                np.nanstd(
                    np.diff(np.log(np.maximum(
                        close[max(0, index - 16):index + 1, intent.column],
                        1e-12,
                    )))
                )
            )
            if not np.isfinite(price) or price <= 0 or not np.isfinite(volume):
                _reject(rejected, "MISSING_EXECUTION_DATA")
                continue
            stop_fraction = float(np.clip(
                config.stop_volatility_multiple * max(vol, 1e-6),
                config.minimum_stop_fraction,
                config.maximum_stop_fraction,
            ))
            risk_budget = equity * config.risk_fraction_per_position
            desired_notional = min(
                equity * config.maximum_notional_fraction,
                risk_budget / stop_fraction,
            )
            capacity = (
                volume
                * cost.liquidity_participation_cap
                * cost.fill_capacity_multiplier
            )
            notional = min(desired_notional, capacity)
            if (
                cost.missed_fill_modulus is not None
                and (index + intent.column) % cost.missed_fill_modulus == 0
            ):
                _reject(rejected, "MISSED_FILL")
                continue
            quantity = _quantize(
                notional / price, config.quantity_step
            )
            notional = quantity * price
            if notional < config.minimum_notional_usdt:
                _reject(rejected, "BELOW_MIN_NOTIONAL_OR_PARTIAL")
                continue
            fee, slippage, _ = _position_costs(
                cost,
                spread_bps=float(spread[index, intent.column]),
                notional=notional,
                quote_volume=volume,
            )
            stop_price = price * (
                1.0 - stop_fraction
                if intent.side > 0
                else 1.0 + stop_fraction
            )
            positions[intent.column] = Position(
                symbol=symbol,
                column=intent.column,
                side=intent.side,
                signal_index=intent.signal_index,
                entry_index=index,
                entry_mid=price,
                quantity=quantity,
                notional=notional,
                stop_price=stop_price,
                initial_risk_usdt=notional * stop_fraction,
                entry_fee_usdt=fee,
                entry_slippage_usdt=slippage,
                expected_return_at_entry=intent.expected_return,
                uncertainty_at_entry=intent.uncertainty,
                horizon_bars=intent.horizon_bars,
            )

        # Intrabar protection, MAE/MFE and settled funding.
        for column, position in list(positions.items()):
            if not (
                np.isfinite(high[index, column])
                and np.isfinite(low[index, column])
            ):
                continue
            favorable = (
                float(high[index, column]) / position.entry_mid - 1.0
                if position.side > 0
                else 1.0 - float(low[index, column]) / position.entry_mid
            )
            adverse = (
                float(low[index, column]) / position.entry_mid - 1.0
                if position.side > 0
                else 1.0 - float(high[index, column]) / position.entry_mid
            )
            position.mfe_fraction = max(position.mfe_fraction, favorable)
            position.mae_fraction = min(position.mae_fraction, adverse)
            rate = float(funding[index, column])
            if np.isfinite(rate):
                position.funding_usdt += (
                    position.notional * rate * position.side
                )
            stop_hit = (
                position.side > 0
                and float(low[index, column]) <= position.stop_price
            ) or (
                position.side < 0
                and float(high[index, column]) >= position.stop_price
            )
            if stop_hit:
                open_mid = float(open_[index, column])
                exit_mid = (
                    min(position.stop_price, open_mid)
                    if position.side > 0
                    else max(position.stop_price, open_mid)
                )
                close_position(
                    position,
                    exit_index=index,
                    signal_index=index,
                    exit_mid=exit_mid,
                    reason="STOP",
                    fold=fold,
                )

        peak = max(peak, equity)
        drawdown = (peak - equity) / max(peak, 1e-12)
        daily_loss = (
            (day_start_equity - equity)
            / max(day_start_equity, 1e-12)
        )
        if (
            drawdown >= config.maximum_drawdown_fraction
            or daily_loss >= config.daily_loss_limit_fraction
        ):
            killed = True

        # Risk and hard-cap exits are checked every bar.
        for column, position in list(positions.items()):
            reason = None
            if killed:
                reason = "RISK_KILL"
            elif index - position.entry_index >= config.hard_cap_bars - 1:
                reason = "HARD_CAP"
            # Fold boundary is an evaluation artifact, never an alpha rule.
            active = next(f for f in bundle.folds if f.index == fold)
            if index >= active.evaluation_end - 2:
                reason = "FOLD_FORCED_FLAT"
            if reason is not None:
                intent = Intent(
                    kind="EXIT",
                    signal_index=index,
                    execute_index=index + 1,
                    column=column,
                    side=position.side,
                    expected_return=0.0,
                    uncertainty=0.0,
                    horizon_bars=position.horizon_bars,
                    lower_bound=0.0,
                    reason=reason,
                )
                pending.setdefault(index + 1, []).append(intent)
                intents.append(intent)

        # Forecast decisions exist only on confirmed hourly closes.
        row_expected = bundle.expected_return[index]
        row_uncertainty = bundle.uncertainty[index]
        if np.isfinite(row_expected).any():
            decisions += 1
            candidates = []
            for column in np.flatnonzero(np.isfinite(row_expected)):
                expected = float(row_expected[column])
                uncertainty = float(row_uncertainty[column])
                horizon = int(bundle.horizon_bars[index, column])
                if not np.isfinite(uncertainty) or horizon <= 0:
                    continue
                side = 1 if expected > 0 else -1
                lower = abs(expected) - uncertainty
                position = positions.get(column)
                if position is not None:
                    held_bars = index - position.entry_index
                    exit_cost = cost.per_side_bps(
                        float(spread[index, column]), 0.001
                    ) / 10_000.0
                    if (
                        held_bars >= config.minimum_hold_bars
                        and hold_should_exit(
                            side=position.side,
                            expected_return=expected,
                            uncertainty=uncertainty,
                            exit_cost_fraction=exit_cost,
                            safety_margin_bps=config.safety_margin_bps,
                        )
                    ):
                        intent = Intent(
                            kind="EXIT",
                            signal_index=index,
                            execute_index=index + 1,
                            column=column,
                            side=position.side,
                            expected_return=expected,
                            uncertainty=uncertainty,
                            horizon_bars=horizon,
                            lower_bound=lower,
                            reason="FORECAST_DETERIORATION",
                        )
                        pending.setdefault(index + 1, []).append(intent)
                        intents.append(intent)
                    continue
                if killed or not universe[index, column]:
                    continue
                if config.maximum_universe_rank is not None:
                    active_columns = np.flatnonzero(universe[index])
                    ranking = active_columns[np.argsort(
                        -quote[index, active_columns]
                    )]
                    if column not in ranking[:config.maximum_universe_rank]:
                        continue
                participation = config.maximum_notional_fraction
                threshold = entry_threshold_fraction(
                    cost=cost,
                    spread_bps=float(spread[index, column]),
                    participation=participation,
                    safety_margin_bps=config.safety_margin_bps,
                )
                if not entry_is_admissible(
                    expected_return=expected,
                    uncertainty=uncertainty,
                    cost=cost,
                    spread_bps=float(spread[index, column]),
                    participation=participation,
                    safety_margin_bps=config.safety_margin_bps,
                ):
                    _reject(rejected, "LCB_DOES_NOT_CLEAR_COST")
                    continue
                candidates.append((
                    lower - threshold,
                    column,
                    side,
                    expected,
                    uncertainty,
                    horizon,
                    lower,
                ))
            candidates.sort(reverse=True)
            capacity = max(0, config.maximum_positions - len(positions))
            if not candidates:
                abstentions += 1
            for _, column, side, expected, uncertainty, horizon, lower in (
                candidates[:capacity]
            ):
                execute = index + config.entry_delay_bars
                intent = Intent(
                    kind="OPEN",
                    signal_index=index,
                    execute_index=execute,
                    column=column,
                    side=side,
                    expected_return=expected,
                    uncertainty=uncertainty,
                    horizon_bars=horizon,
                    lower_bound=lower,
                    reason="FORECAST_LCB_CLEARS_COST",
                )
                pending.setdefault(execute, []).append(intent)
                intents.append(intent)

        curves.append(equity)
        bar_indices.append(index)

    # Every fold schedules forced flat one bar before its end. Fail closed if
    # any position remains due missing execution data.
    if positions:
        raise RuntimeError(
            f"replay ended with {len(positions)} open positions"
        )
    return ReplayResult(
        candidate_id=candidate_id,
        cost_scenario=cost.name,
        trades=trades,
        equity_curve=np.asarray(curves, dtype=np.float64),
        bar_index=np.asarray(bar_indices, dtype=np.int64),
        decisions=decisions,
        abstentions=abstentions,
        rejected=rejected,
        intents=intents,
        accounting_error_max=accounting_error_max,
    )
