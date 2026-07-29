"""Repaired event-driven replay: the shared economic core of B25.

Four B24 defects are fixed structurally rather than patched:

1. **Fold contamination.**  ``EvaluationMode.FOLD_ISOLATED`` gives every fold its
   own equity, peak, drawdown, day state, loss streak, kill switches, positions,
   pending intents and ledger.  ``CONTINUOUS_CAPITAL`` keeps them chronologically.
   B24 carried one global ``killed`` flag across all seven folds and then reported
   ``positive_fold_share`` from those contaminated folds.

2. **Cost dimensionality.**  Every cost, pre-trade or realised, comes from
   :func:`b25engine.costs.plan_size` and :meth:`ExecutionScenario.per_side_bps`
   with a participation produced by ``participation_of``.  A fraction of equity can
   no longer reach the impact term.

3. **The clock.**  Position age, the 23-hour cap and funding advance on exchange
   time.  A missing bar cannot extend a position's life, and an unfillable
   mandatory exit falls back to the last observed price instead of silently
   surviving.

4. **Funding in gaps.**  Funding accrues for every settlement inside the holding
   window whether or not that bar had OHLC.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

import numpy as np

from .clock import ABSOLUTE_HARD_CAP_MS, M15_MS, age_ms, utc_day_index
from .costs import (
    ExecutionScenario,
    maker_fills,
    participation_of,
    plan_size,
    steps_off_grid,
)
from .folds import Fold
from .policy import PolicyConfig, evaluate_entry, evaluate_hold


class EvaluationMode(str, Enum):
    FOLD_ISOLATED = "FOLD_ISOLATED"
    CONTINUOUS_CAPITAL = "CONTINUOUS_CAPITAL"


@dataclass(frozen=True)
class ReplayConfig:
    initial_equity_usdt: float = 5_000.0
    risk_fraction_per_position: float = 0.0035
    maximum_notional_fraction: float = 0.125
    maximum_positions: int = 3
    maximum_same_direction: int = 2
    maximum_aggregate_absolute_beta: float = 2.5
    maximum_drawdown_fraction: float = 0.20
    daily_loss_limit_fraction: float = 0.04
    maximum_consecutive_losses: int = 8
    stop_volatility_multiple: float = 8.0
    minimum_stop_fraction: float = 0.012
    maximum_stop_fraction: float = 0.070
    minimum_notional_usdt: float = 100.0
    quantity_step: float = 0.001
    entry_delay_bars: int = 1
    leverage_economic: float = 1.0
    #: In a 24/7 perpetual market the operative no-overnight guarantee is the
    #: 23-hour cap; an additional UTC-midnight flat is available but off by
    #: default because it would truncate the 4-12h core band by clock accident.
    flat_at_utc_day_end: bool = False
    excluded_symbols: tuple[str, ...] = ()
    excluded_months: tuple[str, ...] = ()
    excluded_years: tuple[str, ...] = ()
    maximum_universe_rank: int | None = None
    #: Mutation switches.  All default to the correct behaviour; the mutation
    #: suite flips them one at a time and every flip must be detected.
    mutation_propagate_kill_across_folds: bool = False
    mutation_participation_as_equity_fraction: bool = False
    mutation_skip_funding_in_gaps: bool = False
    mutation_freeze_clock_in_gaps: bool = False
    mutation_close_to_close_execution: bool = False
    mutation_relax_quantization: bool = False


@dataclass(frozen=True)
class MarketContext:
    """Causal per-bar inputs, all (bars, symbols) and all knowable at their bar."""

    spread_bps: np.ndarray
    causal_quote_volume: np.ndarray
    stop_fraction: np.ndarray
    stop_probability: np.ndarray
    funding_forecast: np.ndarray
    turbulent_posterior: np.ndarray
    break_intensity: np.ndarray
    tradable_regime: np.ndarray
    universe: np.ndarray
    beta_exposure: np.ndarray
    regime_codes: np.ndarray


@dataclass(frozen=True)
class SignalBundle:
    """Forecasts written only on decision bars; NaN everywhere else."""

    mu: np.ndarray
    se_mu: np.ndarray
    sigma: np.ndarray
    horizon_bars: np.ndarray
    laws: dict[int, object]
    folds: tuple[Fold, ...]
    diagnostics: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Intent:
    kind: str
    signal_index: int
    execute_index: int
    column: int
    side: int
    reason: str
    mandatory: bool = False
    expected_net: float = 0.0
    lower_confidence_net: float = 0.0
    probability_net_positive: float = 0.0
    horizon_bars: int = 0


@dataclass
class Position:
    symbol: str
    column: int
    side: int
    fold: int
    signal_index: int
    entry_index: int
    entry_price: float
    quantity: float
    entry_notional: float
    entry_participation: float
    entry_spread_bps: float
    entry_fee_usdt: float
    entry_execution_usdt: float
    entry_maker: bool
    stop_price: float
    stop_fraction: float
    initial_risk_usdt: float
    horizon_bars: int
    expected_net_at_entry: float
    probability_at_entry: float
    planned_cost_fraction: float
    beta_at_entry: float
    funding_usdt: float = 0.0
    funding_events: int = 0
    mfe_fraction: float = 0.0
    mae_fraction: float = 0.0


@dataclass(frozen=True)
class Trade:
    fold: int
    symbol: str
    column: int
    side: int
    signal_index: int
    entry_index: int
    exit_signal_index: int
    exit_index: int
    entry_price: float
    exit_price: float
    quantity: float
    entry_notional: float
    exit_notional: float
    entry_participation: float
    exit_participation: float
    entry_spread_bps: float
    exit_spread_bps: float
    gross_usdt: float
    fees_usdt: float
    execution_usdt: float
    funding_usdt: float
    net_usdt: float
    funding_events: int
    entry_maker: bool
    exit_maker: bool
    entry_reason: str
    exit_reason: str
    exit_price_source: str
    age_ms: int
    horizon_bars: int
    stop_fraction: float
    initial_risk_usdt: float
    mfe_fraction: float
    mae_fraction: float
    expected_net_at_entry: float
    probability_at_entry: float
    planned_cost_fraction: float
    realised_cost_fraction: float
    beta_at_entry: float

    @property
    def duration_bars(self) -> int:
        return self.exit_index - self.entry_index


@dataclass
class AccountState:
    equity: float
    peak: float
    day_index: int | None = None
    day_start_equity: float = 0.0
    consecutive_losses: int = 0
    drawdown_kill: bool = False
    daily_kill: bool = False
    loss_streak_kill: bool = False
    positions: dict[int, Position] = field(default_factory=dict)
    pending: dict[int, list[Intent]] = field(default_factory=dict)
    ledger: list[float] = field(default_factory=list)

    @property
    def killed(self) -> bool:
        return self.drawdown_kill or self.daily_kill or self.loss_streak_kill

    @classmethod
    def fresh(cls, initial_equity: float) -> "AccountState":
        return cls(equity=float(initial_equity), peak=float(initial_equity))


@dataclass
class ReplayResult:
    candidate_id: str
    scenario: str
    mode: str
    trades: list[Trade]
    equity_curve: np.ndarray
    bar_index: np.ndarray
    fold_index: np.ndarray
    fold_equity: dict[int, float]
    fold_initial_equity: dict[int, float]
    decisions: int
    abstentions: int
    rejected: dict[str, int]
    diagnostics: dict


def _reject(table: dict[str, int], reason: str) -> None:
    table[reason] = table.get(reason, 0) + 1


def _month(timestamp_ms: int) -> str:
    return str(np.datetime64(int(timestamp_ms), "ms"))[:7]


def _year(timestamp_ms: int) -> str:
    return str(np.datetime64(int(timestamp_ms), "ms"))[:4]


def run_replay(
    panel,
    signals: SignalBundle,
    context: MarketContext,
    *,
    candidate_id: str,
    scenario: ExecutionScenario,
    mode: EvaluationMode,
    config: ReplayConfig = ReplayConfig(),
    policy: PolicyConfig = PolicyConfig(),
) -> ReplayResult:
    open_ = panel.field("open")
    high = panel.field("high")
    low = panel.field("low")
    close = panel.field("close")
    quote = panel.field("quote_volume")
    funding_rate = panel.field("funding_applied")
    opens = panel.opens
    folds = signals.folds

    fold_lookup = np.full(panel.bars, -1, dtype=np.int64)
    for fold in folds:
        fold_lookup[fold.evaluation_start: fold.evaluation_end] = fold.index
    fold_by_index = {fold.index: fold for fold in folds}

    state = AccountState.fresh(config.initial_equity_usdt)
    trades: list[Trade] = []
    rejected: dict[str, int] = {}
    curves: list[float] = []
    bar_indices: list[int] = []
    fold_track: list[int] = []
    fold_equity: dict[int, float] = {}
    fold_initial: dict[int, float] = {}
    decisions = 0
    abstentions = 0
    current_fold = -1
    diagnostics = {
        "stale_price_exits": 0,
        "mandatory_exit_retries": 0,
        "funding_events_in_gaps": 0,
        "quantization_repairs": 0,
        "maker_attempts": 0,
        "maker_fills": 0,
        "maker_fallback_taker": 0,
        "missed_fills": 0,
        "fold_resets": 0,
        "cost_estimate_error_bps": [],
        "not_executable_end_of_panel": 0,
        "next_open_not_executable": 0,
        "end_of_panel_cancellations": [],
        "end_of_fold_cancellations": [],
    }

    # Last observed close, maintained so a mandatory exit always has a price.
    last_price = np.full(len(panel.symbols), np.nan)

    def accrue_funding(position: Position, exit_index: int) -> tuple[float, int, int]:
        """Funding actually settled while the position existed.

        A settlement carried by bar ``i`` lands on that bar's *close*, so the window
        is ``[entry_index, exit_index)``: a position entered at the open of its entry
        bar reaches that bar's close and pays it, and a position closed at the open
        of its exit bar -- or stopped out intrabar -- never reaches the exit bar's
        close and does not.

        Computing it as one slice at close time rather than incrementally makes the
        result independent of where the close happens inside the bar loop, which is
        what the per-bar accrual got wrong: stop exits paid the exit bar's settlement
        and discretionary exits did not.  The slice also spans unobserved bars by
        construction, which is the repair for the funding-in-gaps defect.
        """
        column = position.column
        window = funding_rate[position.entry_index: exit_index, column]
        if window.size == 0:
            return 0.0, 0, 0
        rates = np.nan_to_num(window, nan=0.0)
        observed = np.isfinite(
            high[position.entry_index: exit_index, column]
        ) & np.isfinite(low[position.entry_index: exit_index, column])
        settled = rates != 0.0
        in_gap = int(np.count_nonzero(settled & ~observed))
        if config.mutation_skip_funding_in_gaps:
            rates = np.where(observed, rates, 0.0)
        total = float(rates.sum())
        events = int(np.count_nonzero(rates))
        return position.entry_notional * total * position.side, events, in_gap

    def cost_components(
        *,
        notional: float,
        bar_quote_volume: float,
        spread_bps: float,
        maker: bool,
    ) -> tuple[float, float, float]:
        if config.mutation_participation_as_equity_fraction:
            participation = config.maximum_notional_fraction
        else:
            participation = participation_of(
                quote_notional=notional, bar_quote_volume=bar_quote_volume
            )
        fee = notional * scenario.fee_fraction(maker=maker)
        execution = notional * scenario.execution_fraction(
            spread_bps, participation, maker=maker
        )
        return fee, execution, participation

    def close_position(
        position: Position,
        *,
        index: int,
        signal_index: int,
        price: float,
        reason: str,
        price_source: str,
        maker: bool,
    ) -> None:
        nonlocal trades
        funding_usdt, funding_events, funding_in_gaps = accrue_funding(
            position, index
        )
        position.funding_usdt = funding_usdt
        position.funding_events = funding_events
        diagnostics["funding_events_in_gaps"] += funding_in_gaps
        exit_notional = position.quantity * price
        volume = float(quote[index, position.column])
        if not np.isfinite(volume) or volume <= 0.0:
            volume = float(context.causal_quote_volume[index, position.column])
        if not np.isfinite(volume) or volume <= 0.0:
            volume = max(exit_notional, 1.0)
        spread = float(context.spread_bps[index, position.column])
        fee, execution, exit_participation = cost_components(
            notional=exit_notional,
            bar_quote_volume=volume,
            spread_bps=spread,
            maker=maker,
        )
        gross = position.side * (price - position.entry_price) * position.quantity
        fees = position.entry_fee_usdt + fee
        executions = position.entry_execution_usdt + execution
        net = gross - fees - executions - position.funding_usdt
        realised_cost_fraction = (
            (fees + executions) / position.entry_notional
            if position.entry_notional > 0
            else float("nan")
        )
        diagnostics["cost_estimate_error_bps"].append(
            float((realised_cost_fraction - position.planned_cost_fraction) * 10_000.0)
        )
        trades.append(
            Trade(
                fold=position.fold,
                symbol=position.symbol,
                column=position.column,
                side=position.side,
                signal_index=position.signal_index,
                entry_index=position.entry_index,
                exit_signal_index=signal_index,
                exit_index=index,
                entry_price=position.entry_price,
                exit_price=float(price),
                quantity=position.quantity,
                entry_notional=position.entry_notional,
                exit_notional=float(exit_notional),
                entry_participation=position.entry_participation,
                exit_participation=float(exit_participation),
                entry_spread_bps=position.entry_spread_bps,
                exit_spread_bps=spread,
                gross_usdt=float(gross),
                fees_usdt=float(fees),
                execution_usdt=float(executions),
                funding_usdt=float(position.funding_usdt),
                net_usdt=float(net),
                funding_events=position.funding_events,
                entry_maker=position.entry_maker,
                exit_maker=maker,
                entry_reason="ACTION_VALUE_OPEN",
                exit_reason=reason,
                exit_price_source=price_source,
                age_ms=age_ms(opens, position.entry_index, index),
                horizon_bars=position.horizon_bars,
                stop_fraction=position.stop_fraction,
                initial_risk_usdt=position.initial_risk_usdt,
                mfe_fraction=position.mfe_fraction,
                mae_fraction=position.mae_fraction,
                expected_net_at_entry=position.expected_net_at_entry,
                probability_at_entry=position.probability_at_entry,
                planned_cost_fraction=position.planned_cost_fraction,
                realised_cost_fraction=float(realised_cost_fraction),
                beta_at_entry=position.beta_at_entry,
            )
        )
        state.equity += net
        state.ledger.append(float(net))
        state.consecutive_losses = (
            state.consecutive_losses + 1 if net < 0.0 else 0
        )
        state.positions.pop(position.column, None)

    def force_close_all(index: int, reason: str) -> None:
        for column, position in list(state.positions.items()):
            price = float(open_[index, column])
            source = "OPEN"
            if not np.isfinite(price) or price <= 0.0:
                price = float(last_price[column])
                source = "LAST_OBSERVED_CLOSE"
                diagnostics["stale_price_exits"] += 1
            if not np.isfinite(price) or price <= 0.0:
                price = position.entry_price
                source = "ENTRY_PRICE_NO_OBSERVATION"
                diagnostics["stale_price_exits"] += 1
            close_position(
                position,
                index=index,
                signal_index=index,
                price=price,
                reason=reason,
                price_source=source,
                maker=False,
            )

    start = min(fold.evaluation_start for fold in folds)
    end = max(fold.evaluation_end for fold in folds)

    for index in range(start, end):
        for column in range(len(panel.symbols)):
            value = close[index, column]
            if np.isfinite(value):
                last_price[column] = value

        fold_id = int(fold_lookup[index])
        if fold_id < 0:
            continue
        timestamp = int(opens[index])

        if fold_id != current_fold:
            if current_fold >= 0:
                fold_equity[current_fold] = state.equity
                if state.positions:
                    raise RuntimeError(
                        f"fold {current_fold} ended with open positions"
                    )
            if (
                mode is EvaluationMode.FOLD_ISOLATED
                and not config.mutation_propagate_kill_across_folds
            ):
                state = AccountState.fresh(config.initial_equity_usdt)
                diagnostics["fold_resets"] += 1
            elif mode is EvaluationMode.FOLD_ISOLATED:
                # Mutation: keep the kill switches and streak across folds.
                state.positions.clear()
                state.pending.clear()
            current_fold = fold_id
            fold_initial[fold_id] = state.equity

        day = utc_day_index(timestamp)
        if state.day_index != day:
            state.day_index = day
            state.day_start_equity = state.equity
            # A *daily* loss limit that never releases is a drawdown limit under a
            # different name.  The daily kill and the loss-streak cooldown expire at
            # the UTC rollover; only the drawdown kill is terminal.
            state.daily_kill = False
            state.loss_streak_kill = False
            state.consecutive_losses = 0

        # ---------------- pending intents: exits before entries -------------
        scheduled = state.pending.pop(index, [])
        for intent in sorted(scheduled, key=lambda item: item.kind != "EXIT"):
            if intent.kind == "EXIT":
                position = state.positions.get(intent.column)
                if position is None:
                    continue
                price = float(open_[index, intent.column])
                if np.isfinite(price) and price > 0.0:
                    close_position(
                        position,
                        index=index,
                        signal_index=intent.signal_index,
                        price=price,
                        reason=intent.reason,
                        price_source="OPEN",
                        maker=False,
                    )
                elif intent.mandatory:
                    diagnostics["mandatory_exit_retries"] += 1
                    state.pending.setdefault(index + 1, []).append(intent)
                else:
                    _reject(rejected, "EXIT_UNFILLABLE_RETRIED")
                    state.pending.setdefault(index + 1, []).append(
                        Intent(**{**intent.__dict__, "execute_index": index + 1})
                    )
                continue

            # ------------------------- entries ------------------------------
            if state.killed:
                _reject(rejected, "ENTRY_BLOCKED_BY_KILL")
                continue
            if intent.column in state.positions:
                _reject(rejected, "ALREADY_EXPOSED")
                continue
            if len(state.positions) >= config.maximum_positions:
                _reject(rejected, "MAX_POSITIONS")
                continue
            same_direction = sum(
                position.side == intent.side
                for position in state.positions.values()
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
            if config.mutation_close_to_close_execution:
                price = float(close[intent.signal_index, intent.column])
            else:
                price = float(open_[index, intent.column])
            if not np.isfinite(price) or price <= 0.0:
                _reject(rejected, "MISSING_EXECUTION_PRICE")
                continue
            volume = float(quote[index, intent.column])
            if not np.isfinite(volume) or volume <= 0.0:
                _reject(rejected, "MISSING_EXECUTION_LIQUIDITY")
                continue
            if (
                scenario.missed_fill_modulus is not None
                and (index + intent.column) % scenario.missed_fill_modulus == 0
            ):
                diagnostics["missed_fills"] += 1
                _reject(rejected, "MISSED_FILL")
                continue

            maker = False
            if scenario.maker_attempt:
                diagnostics["maker_attempts"] += 1
                maker = maker_fills(
                    scenario, index=index, column=intent.column, salt=candidate_id
                )
                if maker:
                    diagnostics["maker_fills"] += 1
                else:
                    diagnostics["maker_fallback_taker"] += 1

            stop_fraction = float(context.stop_fraction[intent.signal_index, intent.column])
            step = (
                config.quantity_step / 1000.0
                if config.mutation_relax_quantization
                else config.quantity_step
            )
            plan = plan_size(
                scenario=scenario,
                equity=state.equity,
                price=price,
                bar_quote_volume=volume,
                stop_fraction=stop_fraction,
                risk_fraction_per_position=config.risk_fraction_per_position,
                maximum_notional_fraction=config.maximum_notional_fraction,
                quantity_step=step,
                minimum_notional_usdt=config.minimum_notional_usdt,
            )
            if not plan.admissible:
                _reject(rejected, plan.rejected or "SIZE_REJECTED")
                continue
            beta = float(context.beta_exposure[intent.signal_index, intent.column])
            if not np.isfinite(beta):
                beta = 1.0
            aggregate = sum(
                abs(position.beta_at_entry) * position.entry_notional
                for position in state.positions.values()
            ) + abs(beta) * plan.quote_notional
            if aggregate > config.maximum_aggregate_absolute_beta * state.equity:
                _reject(rejected, "AGGREGATE_BETA_LIMIT")
                continue

            spread = float(context.spread_bps[index, intent.column])
            fee, execution, participation = cost_components(
                notional=plan.quote_notional,
                bar_quote_volume=volume,
                spread_bps=spread,
                maker=maker,
            )
            stop_price = price * (
                1.0 - plan.stop_fraction if intent.side > 0 else 1.0 + plan.stop_fraction
            )
            state.positions[intent.column] = Position(
                symbol=symbol,
                column=intent.column,
                side=intent.side,
                fold=fold_id,
                signal_index=intent.signal_index,
                entry_index=index,
                entry_price=price,
                quantity=plan.quantity,
                entry_notional=plan.quote_notional,
                entry_participation=participation,
                entry_spread_bps=spread,
                entry_fee_usdt=fee,
                entry_execution_usdt=execution,
                entry_maker=maker,
                stop_price=stop_price,
                stop_fraction=plan.stop_fraction,
                initial_risk_usdt=plan.risk_usdt,
                horizon_bars=intent.horizon_bars,
                expected_net_at_entry=intent.expected_net,
                probability_at_entry=intent.probability_net_positive,
                planned_cost_fraction=2.0
                * scenario.taker_per_side_bps(spread, participation)
                / 10_000.0,
                beta_at_entry=beta,
            )

        # --------------- intrabar path and protective stop ------------------
        # Funding is not accrued here: it is settled in one slice at close time so
        # the amount cannot depend on where in this loop the position happens to be
        # closed.  See accrue_funding.
        for column, position in list(state.positions.items()):
            if not (
                np.isfinite(high[index, column]) and np.isfinite(low[index, column])
            ):
                continue
            bar_high = float(high[index, column])
            bar_low = float(low[index, column])
            favourable = (
                bar_high / position.entry_price - 1.0
                if position.side > 0
                else 1.0 - bar_low / position.entry_price
            )
            adverse = (
                bar_low / position.entry_price - 1.0
                if position.side > 0
                else 1.0 - bar_high / position.entry_price
            )
            position.mfe_fraction = max(position.mfe_fraction, favourable)
            position.mae_fraction = min(position.mae_fraction, adverse)
            stopped = (
                position.side > 0 and bar_low <= position.stop_price
            ) or (position.side < 0 and bar_high >= position.stop_price)
            if stopped:
                bar_open = float(open_[index, column])
                price = (
                    min(position.stop_price, bar_open)
                    if position.side > 0
                    else max(position.stop_price, bar_open)
                )
                close_position(
                    position,
                    index=index,
                    signal_index=index,
                    price=price,
                    reason="STOP",
                    price_source="INTRABAR_STOP_WITH_GAP_RISK",
                    maker=False,
                )

        # ----------------------------- risk kills --------------------------
        state.peak = max(state.peak, state.equity)
        drawdown = (state.peak - state.equity) / max(state.peak, 1e-12)
        daily_loss = (state.day_start_equity - state.equity) / max(
            state.day_start_equity, 1e-12
        )
        if drawdown >= config.maximum_drawdown_fraction:
            state.drawdown_kill = True
        if daily_loss >= config.daily_loss_limit_fraction:
            state.daily_kill = True
        if state.consecutive_losses >= config.maximum_consecutive_losses:
            state.loss_streak_kill = True

        active = fold_by_index[fold_id]
        # -------------- mandatory exits: cap, kill, fold boundary ----------
        for column, position in list(state.positions.items()):
            if config.mutation_freeze_clock_in_gaps:
                elapsed = (index - position.entry_index) * M15_MS
            else:
                elapsed = age_ms(opens, position.entry_index, index)
            reason = None
            if state.killed:
                reason = "RISK_KILL"
            elif elapsed + M15_MS >= ABSOLUTE_HARD_CAP_MS:
                reason = "HARD_CAP_23H"
            elif index >= active.evaluation_end - 2:
                reason = (
                    "TERMINAL_FORCED_FLAT"
                    if active.evaluation_end >= end
                    else "FOLD_FORCED_FLAT"
                )
            elif (
                config.flat_at_utc_day_end
                and utc_day_index(int(opens[index + 1]) if index + 1 < panel.bars else timestamp)
                != day
            ):
                reason = "UTC_DAY_FLAT"
            if reason is not None:
                already = any(
                    item.kind == "EXIT" and item.column == column
                    for item in state.pending.get(index + 1, [])
                )
                if not already:
                    state.pending.setdefault(index + 1, []).append(
                        Intent(
                            kind="EXIT",
                            signal_index=index,
                            execute_index=index + 1,
                            column=column,
                            side=position.side,
                            reason=reason,
                            mandatory=True,
                        )
                    )

        # Backstop: nothing may survive the absolute cap, data or no data.
        for column, position in list(state.positions.items()):
            if age_ms(opens, position.entry_index, index) >= ABSOLUTE_HARD_CAP_MS:
                price = float(open_[index, column])
                source = "OPEN"
                if not np.isfinite(price) or price <= 0.0:
                    price = float(last_price[column])
                    source = "LAST_OBSERVED_CLOSE"
                    diagnostics["stale_price_exits"] += 1
                if not np.isfinite(price) or price <= 0.0:
                    price = position.entry_price
                    source = "ENTRY_PRICE_NO_OBSERVATION"
                close_position(
                    position,
                    index=index,
                    signal_index=index,
                    price=price,
                    reason="HARD_CAP_23H_BACKSTOP",
                    price_source=source,
                    maker=False,
                )

        # ------------------------- decision bar ----------------------------
        row_mu = signals.mu[index]
        if np.isfinite(row_mu).any():
            decisions += 1
            law = signals.laws[fold_id]
            candidates: list[tuple[float, int, int, object]] = []
            ranking = None
            if config.maximum_universe_rank is not None:
                columns = np.flatnonzero(context.universe[index])
                if columns.size:
                    ranking = set(
                        columns[np.argsort(-quote[index, columns])][
                            : config.maximum_universe_rank
                        ].tolist()
                    )
            for column in np.flatnonzero(np.isfinite(row_mu)):
                column = int(column)
                mu = float(row_mu[column])
                se_mu = float(signals.se_mu[index, column])
                sigma = float(signals.sigma[index, column])
                horizon = int(signals.horizon_bars[fold_id])
                if not (np.isfinite(se_mu) and np.isfinite(sigma)):
                    continue
                spread = float(context.spread_bps[index, column])
                liquidity = float(context.causal_quote_volume[index, column])
                stop_fraction = float(context.stop_fraction[index, column])
                position = state.positions.get(column)

                if position is not None:
                    held = index - position.entry_index
                    exit_participation = (
                        position.entry_notional / max(liquidity, 1.0)
                        if np.isfinite(liquidity) and liquidity > 0.0
                        else 0.0
                    )
                    exit_cost = (
                        scenario.taker_per_side_bps(spread, exit_participation)
                        / 10_000.0
                    )
                    decision = evaluate_hold(
                        side=position.side,
                        mu=mu,
                        se_mu=se_mu,
                        sigma=sigma,
                        law=law,
                        exit_cost_fraction=exit_cost,
                        funding_forecast_fraction=float(
                            context.funding_forecast[index, column]
                        ),
                        stop_probability=float(
                            context.stop_probability[index, column]
                        ),
                        break_intensity=float(context.break_intensity[index, column]),
                        held_bars=held,
                        config=policy,
                    )
                    if decision.action == "EXIT":
                        execute = index + 1
                        if execute >= end or execute >= panel.bars:
                            diagnostics["end_of_panel_cancellations"].append(
                                {
                                    "classification": "END_OF_PANEL_CANCEL",
                                    "kind": "EXIT",
                                    "signal_index": index,
                                    "execute_index": execute,
                                    "column": column,
                                }
                            )
                        elif execute >= active.evaluation_end:
                            diagnostics["end_of_fold_cancellations"].append(
                                {
                                    "classification": "END_OF_FOLD_CANCEL",
                                    "kind": "EXIT",
                                    "signal_index": index,
                                    "execute_index": execute,
                                    "column": column,
                                }
                            )
                        else:
                            state.pending.setdefault(execute, []).append(
                                Intent(
                                    kind="EXIT",
                                    signal_index=index,
                                    execute_index=execute,
                                    column=column,
                                    side=position.side,
                                    reason="ACTION_VALUE_EXIT",
                                )
                            )
                    continue

                if state.killed or not context.universe[index, column]:
                    continue
                execute = index + config.entry_delay_bars
                if execute >= end or execute >= panel.bars:
                    diagnostics["not_executable_end_of_panel"] += 1
                    _reject(rejected, "NOT_EXECUTABLE_END_OF_PANEL")
                    continue
                if execute >= active.evaluation_end:
                    _reject(rejected, "END_OF_FOLD_CANCEL")
                    continue
                next_open = float(open_[execute, column])
                if not np.isfinite(next_open) or next_open <= 0.0:
                    diagnostics["next_open_not_executable"] += 1
                    _reject(rejected, "NEXT_OPEN_NOT_EXECUTABLE")
                    continue
                if not context.tradable_regime[index, column]:
                    _reject(rejected, "REGIME_NOT_TRADABLE")
                    continue
                if ranking is not None and column not in ranking:
                    continue
                if not np.isfinite(liquidity) or liquidity <= 0.0:
                    _reject(rejected, "NO_CAUSAL_LIQUIDITY")
                    continue

                plan = plan_size(
                    scenario=scenario,
                    equity=state.equity,
                    price=float(close[index, column]),
                    bar_quote_volume=liquidity,
                    stop_fraction=stop_fraction,
                    risk_fraction_per_position=config.risk_fraction_per_position,
                    maximum_notional_fraction=config.maximum_notional_fraction,
                    quantity_step=config.quantity_step,
                    minimum_notional_usdt=config.minimum_notional_usdt,
                )
                if not plan.admissible:
                    _reject(rejected, f"PRETRADE_{plan.rejected}")
                    continue
                participation = (
                    config.maximum_notional_fraction
                    if config.mutation_participation_as_equity_fraction
                    else plan.participation
                )
                round_trip = 2.0 * scenario.taker_per_side_bps(spread, participation) / 10_000.0

                best = None
                for side in (1, -1):
                    assessment = evaluate_entry(
                        side=side,
                        mu=mu,
                        se_mu=se_mu,
                        sigma=sigma,
                        law=law,
                        round_trip_cost_fraction=round_trip,
                        funding_forecast_fraction=float(
                            context.funding_forecast[index, column]
                        ),
                        stop_probability=float(
                            context.stop_probability[index, column]
                        ),
                        turbulent_posterior=float(
                            context.turbulent_posterior[index, column]
                        ),
                        break_intensity=float(context.break_intensity[index, column]),
                        config=policy,
                    )
                    if assessment.rejection is None and (
                        best is None or assessment.value > best[0].value
                    ):
                        best = (assessment, side)
                if best is None:
                    _reject(rejected, "NO_ADMISSIBLE_SIDE")
                    continue
                assessment, side = best
                candidates.append((assessment.value, column, side, assessment))

            candidates.sort(key=lambda row: -row[0])
            capacity = max(0, config.maximum_positions - len(state.positions))
            if not candidates:
                abstentions += 1
            for _, column, side, assessment in candidates[:capacity]:
                execute = index + config.entry_delay_bars
                state.pending.setdefault(execute, []).append(
                    Intent(
                        kind="OPEN",
                        signal_index=index,
                        execute_index=execute,
                        column=column,
                        side=side,
                        reason="ACTION_VALUE_OPEN",
                        expected_net=assessment.expected_net,
                        lower_confidence_net=assessment.lower_confidence_net,
                        probability_net_positive=assessment.probability_net_positive,
                        horizon_bars=int(signals.horizon_bars[fold_id]),
                    )
                )

        curves.append(state.equity)
        bar_indices.append(index)
        fold_track.append(fold_id)

    # Order matters: the terminal forced flat books P&L, so the fold's closing
    # equity has to be read after it.  Recording it first left the last fold's
    # ledger identity short by exactly the terminal trades.
    if state.positions:
        force_close_all(end - 1, "TERMINAL_FORCED_FLAT")
        # The terminal close books at the last bar, whose curve sample was already
        # taken, so the sample is corrected rather than appended: appending would
        # desynchronise the curve from bar_index.
        if curves:
            curves[-1] = state.equity
    if current_fold >= 0:
        fold_equity[current_fold] = state.equity
    # Intents scheduled beyond the last evaluation bar can never execute.  They are
    # counted, not discarded quietly: an unexplained drop is how a backtest starts
    # disagreeing with its own ledger.
    terminal_pending = [
        {
            "classification": "END_OF_PANEL_CANCEL",
            "kind": item.kind,
            "signal_index": item.signal_index,
            "execute_index": item.execute_index,
            "column": item.column,
        }
        for items in state.pending.values()
        for item in items
    ]
    diagnostics["end_of_panel_cancellations"].extend(terminal_pending)
    diagnostics["unexecuted_pending_intents"] = len(terminal_pending)
    diagnostics["end_of_panel_cancel_count"] = len(
        diagnostics["end_of_panel_cancellations"]
    )
    state.pending.clear()

    errors = diagnostics.pop("cost_estimate_error_bps")
    diagnostics["cost_estimate_error_bps_mean"] = (
        float(np.mean(errors)) if errors else 0.0
    )
    diagnostics["cost_estimate_error_bps_p95"] = (
        float(np.quantile(np.abs(errors), 0.95)) if errors else 0.0
    )
    diagnostics["quantity_steps_off_grid_max"] = (
        max(
            steps_off_grid(trade.quantity, config.quantity_step)
            for trade in trades
        )
        if trades
        else 0.0
    )
    return ReplayResult(
        candidate_id=candidate_id,
        scenario=scenario.name,
        mode=mode.value,
        trades=trades,
        equity_curve=np.asarray(curves, dtype=np.float64),
        bar_index=np.asarray(bar_indices, dtype=np.int64),
        fold_index=np.asarray(fold_track, dtype=np.int64),
        fold_equity=fold_equity,
        fold_initial_equity=fold_initial,
        decisions=decisions,
        abstentions=abstentions,
        rejected=rejected,
        diagnostics=diagnostics,
    )
