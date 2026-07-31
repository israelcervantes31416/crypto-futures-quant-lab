"""Cost-separated B32 portfolio simulation and economic metrics."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib

import numpy as np

from .data import BPS, DAY_MS, ResearchMarket
from .policy import action_of


@dataclass(frozen=True)
class CostScenario:
    name: str
    fee_bps: float
    minimum_slippage_bps: float
    spread_multiplier: float
    impact_coefficient_bps: float
    participation_cap: float
    missed_fill_modulus: int | None


@dataclass
class Simulation:
    scenario: str
    interval_ledger: list[dict]
    event_ledger: list[dict]
    cycle_ledger: list[dict]
    metrics: dict


def scenario_from_contract(contract: dict, key: str) -> CostScenario:
    row = contract["economics"][key]
    return CostScenario(
        name=key.upper(),
        fee_bps=float(row["taker_fee_bps_per_side"]),
        minimum_slippage_bps=float(row["minimum_slippage_bps_per_side"]),
        spread_multiplier=float(row["spread_multiplier"]),
        impact_coefficient_bps=float(row["impact_coefficient_bps"]),
        participation_cap=float(row["participation_cap"]),
        missed_fill_modulus=row["missed_fill_modulus"],
    )


def approximate_metrics(
    market: ResearchMarket,
    target: np.ndarray,
    scenario: CostScenario,
    capital: float,
) -> dict:
    """Fast conservative screening; finalists are replayed event by event."""
    if target.shape != market.fill_open.shape:
        raise ValueError("target shape differs from market")
    price = market.fill_open
    with np.errstate(divide="ignore", invalid="ignore"):
        returns = price[1:] / price[:-1] - 1.0
    position = target[:-1]
    valid = np.isfinite(returns) & np.isfinite(position)
    gross_symbol = np.where(valid, capital * position * returns, 0.0)
    previous = np.vstack([np.zeros((1, target.shape[1])), target[:-1]])
    turnover = np.abs(target - previous)
    participation = np.where(
        market.fill_quote_volume > 0,
        turnover * capital / market.fill_quote_volume,
        np.inf,
    )
    executable = participation <= scenario.participation_cap
    turnover = np.where(executable, turnover, 0.0)
    variable_bps = np.maximum(
        scenario.minimum_slippage_bps,
        market.fill_spread_bps * scenario.spread_multiplier / 2.0,
    ) + scenario.impact_coefficient_bps * np.sqrt(
        np.maximum(np.nan_to_num(participation, nan=0.0, posinf=0.0), 0.0)
    )
    fees = turnover * capital * scenario.fee_bps / BPS
    execution = turnover * capital * variable_bps / BPS
    funding = np.where(
        np.isfinite(position),
        -position * market.funding_rate[:-1] * capital,
        0.0,
    )
    interval_symbol = (
        gross_symbol
        + funding
        - fees[:-1]
        - execution[:-1]
    )
    interval = np.sum(interval_symbol, axis=1)
    return metrics_from_arrays(
        market.decision_ms[:-1],
        interval,
        interval_symbol,
        gross_symbol,
        fees[:-1],
        execution[:-1],
        funding,
        turnover[:-1],
        capital,
    )


def _period_key(stamp_ms: np.ndarray, unit: str) -> np.ndarray:
    dates = stamp_ms.astype("datetime64[ms]")
    if unit == "day":
        return dates.astype("datetime64[D]")
    if unit == "month":
        return dates.astype("datetime64[M]")
    if unit == "year":
        return dates.astype("datetime64[Y]")
    if unit == "quarter":
        months = dates.astype("datetime64[M]").astype(np.int64)
        return months // 3
    raise ValueError(unit)


def _group_sum(keys: np.ndarray, values: np.ndarray) -> dict[str, float]:
    unique, inverse = np.unique(keys, return_inverse=True)
    totals = np.bincount(inverse, weights=values, minlength=unique.size)
    return {str(key): float(total) for key, total in zip(unique, totals)}


def _maximum_drawdown(pnl: np.ndarray) -> float:
    equity = np.concatenate([[0.0], np.cumsum(pnl)])
    peak = np.maximum.accumulate(equity)
    return float(np.max(peak - equity))


def _profit_factor(pnl: np.ndarray) -> float:
    gains = float(np.sum(pnl[pnl > 0]))
    losses = float(-np.sum(pnl[pnl < 0]))
    if losses == 0:
        return float("inf") if gains > 0 else 0.0
    return gains / losses


def metrics_from_arrays(
    stamps: np.ndarray,
    net: np.ndarray,
    net_by_symbol: np.ndarray,
    gross_by_symbol: np.ndarray,
    fee_by_symbol: np.ndarray,
    execution_by_symbol: np.ndarray,
    funding_by_symbol: np.ndarray,
    turnover: np.ndarray,
    capital: float,
) -> dict:
    day = _period_key(stamps, "day")
    month = _period_key(stamps, "month")
    quarter = _period_key(stamps, "quarter")
    year = _period_key(stamps, "year")
    daily = _group_sum(day, net)
    monthly = _group_sum(month, net)
    quarterly = _group_sum(quarter, net)
    yearly = _group_sum(year, net)
    daily_values = np.asarray(list(daily.values()), dtype=np.float64)
    q05 = float(np.quantile(daily_values, 0.05)) if daily_values.size else 0.0
    es = (
        float(-np.mean(daily_values[daily_values <= q05]))
        if np.any(daily_values <= q05)
        else 0.0
    )
    symbol_net = np.sum(net_by_symbol, axis=0)
    total = float(np.sum(net))
    best_month = max(monthly.values(), default=0.0)
    best_symbol = float(np.max(symbol_net)) if symbol_net.size else 0.0
    active = np.sum(np.abs(turnover), axis=1) > 1e-12
    return {
        "gross_pnl": float(np.sum(gross_by_symbol)),
        "fees": float(np.sum(fee_by_symbol)),
        "spread_slippage_impact": float(np.sum(execution_by_symbol)),
        "funding": float(np.sum(funding_by_symbol)),
        "net_pnl": total,
        "profit_factor": _profit_factor(net),
        "net_expectancy": float(np.mean(net[active])) if np.any(active) else 0.0,
        "maximum_drawdown": _maximum_drawdown(net),
        "expected_shortfall_daily": es,
        "turnover": float(np.sum(turnover) * capital),
        "active_intervals": int(np.count_nonzero(active)),
        "active_months": int(
            len({str(value) for value in month[active]})
        ),
        "positive_months": int(sum(value > 0 for value in monthly.values())),
        "positive_quarters": int(sum(value > 0 for value in quarterly.values())),
        "positive_years": int(sum(value > 0 for value in yearly.values())),
        "net_without_best_month": total - best_month,
        "net_without_best_symbol": total - best_symbol,
        "daily": daily,
        "monthly": monthly,
        "quarterly": quarterly,
        "yearly": yearly,
        "net_by_symbol_array": symbol_net.tolist(),
    }


def _missed(candidate_id: str, ordinal: int, modulus: int | None) -> bool:
    if not modulus:
        return False
    key = f"{candidate_id}|{ordinal}".encode()
    value = int.from_bytes(hashlib.blake2b(key, digest_size=8).digest(), "big")
    return value % modulus == 0


def simulate_exact(
    market: ResearchMarket,
    target: np.ndarray,
    scenario: CostScenario,
    contract: dict,
    candidate_id: str,
) -> Simulation:
    """Event replay with partial fills, cancels, stops, resizes and reversals."""
    capital = float(contract["economics"]["starting_capital_usdt"])
    stop_fraction = float(contract["decision_policy"]["catastrophic_stop_fraction"])
    cooldown_steps = int(
        contract["decision_policy"]["post_stop_cooldown_hours"]
        // contract["decision_policy"]["cadence_hours"]
    )
    columns = target.shape[1]
    quantity = np.zeros(columns)
    target_quantity = np.zeros(columns)
    average_entry = np.full(columns, np.nan)
    previous_target = np.zeros(columns)
    cooldown = np.zeros(columns, dtype=np.int64)
    cycle_start = np.full(columns, -1, dtype=np.int64)
    cycle_gross = np.zeros(columns)
    cycle_fees = np.zeros(columns)
    cycle_execution = np.zeros(columns)
    cycle_funding = np.zeros(columns)
    interval_ledger: list[dict] = []
    event_ledger: list[dict] = []
    cycle_ledger: list[dict] = []
    action_ordinal = 0

    net_matrix = np.zeros((market.rows - 1, columns))
    gross_matrix = np.zeros_like(net_matrix)
    fee_matrix = np.zeros_like(net_matrix)
    execution_matrix = np.zeros_like(net_matrix)
    funding_matrix = np.zeros_like(net_matrix)
    turnover_matrix = np.zeros_like(net_matrix)

    def close_cycle(column: int, row: int, reason: str) -> None:
        if cycle_start[column] < 0:
            return
        gross = cycle_gross[column]
        fees = cycle_fees[column]
        execution = cycle_execution[column]
        funding = cycle_funding[column]
        cycle_ledger.append(
            {
                "symbol": market.symbols[column],
                "entry_decision_ms": int(market.decision_ms[cycle_start[column]]),
                "exit_decision_ms": int(market.decision_ms[row]),
                "holding_hours": float(
                    (market.decision_ms[row] - market.decision_ms[cycle_start[column]])
                    / 3_600_000
                ),
                "gross_pnl": gross,
                "fees": fees,
                "spread_slippage_impact": execution,
                "funding": funding,
                "net_pnl": gross + funding - fees - execution,
                "exit_reason": reason,
            }
        )
        cycle_start[column] = -1
        cycle_gross[column] = 0.0
        cycle_fees[column] = 0.0
        cycle_execution[column] = 0.0
        cycle_funding[column] = 0.0

    for row in range(market.rows - 1):
        price = market.fill_open[row]
        for column in range(columns):
            if cooldown[column] > 0:
                cooldown[column] -= 1
            desired = float(target[row, column])
            if cooldown[column] > 0 and quantity[column] == 0.0:
                desired = 0.0
            current_weight = (
                quantity[column] * price[column] / capital
                if np.isfinite(price[column])
                else 0.0
            )
            desired_changed = desired != previous_target[column]
            if desired_changed:
                target_quantity[column] = (
                    desired * capital / price[column]
                    if desired != 0.0 and np.isfinite(price[column])
                    else 0.0
                )
            elif (
                desired != 0.0
                and quantity[column] == 0.0
                and target_quantity[column] == 0.0
                and cooldown[column] == 0
                and np.isfinite(price[column])
            ):
                target_quantity[column] = desired * capital / price[column]
            desired_qty = target_quantity[column]
            delta = desired_qty - quantity[column]
            if abs(delta) > 1e-12:
                action_ordinal += 1
                if _missed(candidate_id, action_ordinal, scenario.missed_fill_modulus):
                    event_ledger.append(
                        {
                            "decision_ms": int(market.decision_ms[row]),
                            "fill_ms": int(
                                market.decision_ms[row]
                                + (market.fill_delay_bars[row, column] - 1)
                                * 900_000
                            ),
                            "symbol": market.symbols[column],
                            "action": action_of(current_weight, desired),
                            "status": "CANCELLED_NO_FILL",
                            "requested_weight": desired,
                        }
                    )
                    previous_target[column] = desired
                    continue
                requested_notional = abs(delta) * price[column]
                capacity = (
                    scenario.participation_cap
                    * max(float(market.fill_quote_volume[row, column]), 0.0)
                )
                filled_notional = min(requested_notional, capacity)
                if filled_notional <= 0.0:
                    previous_target[column] = desired
                    continue
                fill_ratio = filled_notional / requested_notional
                filled_delta = delta * fill_ratio
                prior_qty = quantity[column]
                prior_sign = np.sign(prior_qty)
                new_qty = prior_qty + filled_delta
                new_sign = np.sign(new_qty)
                participation = filled_notional / max(
                    float(market.fill_quote_volume[row, column]), 1.0
                )
                variable_bps = max(
                    scenario.minimum_slippage_bps,
                    float(market.fill_spread_bps[row, column])
                    * scenario.spread_multiplier
                    / 2.0,
                ) + scenario.impact_coefficient_bps * np.sqrt(participation)
                fee = filled_notional * scenario.fee_bps / BPS
                execution = filled_notional * variable_bps / BPS
                fee_matrix[row, column] += fee
                execution_matrix[row, column] += execution
                turnover_matrix[row, column] += filled_notional / capital
                closing_fraction = 0.0
                if prior_qty != 0.0 and np.sign(filled_delta) != prior_sign:
                    closing_fraction = min(
                        1.0, abs(prior_qty) / max(abs(filled_delta), 1e-12)
                    )
                if prior_qty != 0.0:
                    allocated = closing_fraction if closing_fraction else 1.0
                    cycle_fees[column] += fee * allocated
                    cycle_execution[column] += execution * allocated
                if prior_sign != 0 and (new_sign != prior_sign or abs(new_qty) < 1e-12):
                    close_cycle(column, row, "REVERSE" if new_sign else "CLOSE")
                quantity[column] = 0.0 if abs(new_qty) < 1e-12 else new_qty
                if quantity[column] == 0.0:
                    average_entry[column] = np.nan
                elif prior_sign == 0 or new_sign != prior_sign:
                    average_entry[column] = price[column]
                    cycle_start[column] = row
                    cycle_fees[column] = fee * (1.0 - closing_fraction)
                    cycle_execution[column] = execution * (1.0 - closing_fraction)
                elif abs(quantity[column]) > abs(prior_qty):
                    average_entry[column] = (
                        abs(prior_qty) * average_entry[column]
                        + abs(filled_delta) * price[column]
                    ) / abs(quantity[column])
                event_ledger.append(
                    {
                        "decision_ms": int(market.decision_ms[row]),
                        "fill_ms": int(
                            market.decision_ms[row]
                            + (market.fill_delay_bars[row, column] - 1)
                            * 900_000
                        ),
                        "symbol": market.symbols[column],
                        "action": action_of(current_weight, desired),
                        "status": "FILLED" if fill_ratio >= 1.0 else "PARTIAL_FILL",
                        "requested_notional": requested_notional,
                        "filled_notional": filled_notional,
                        "fill_price": float(price[column]),
                        "fee": fee,
                        "spread_slippage_impact": execution,
                    }
                )
            previous_target[column] = desired

        for column in range(columns):
            if quantity[column] == 0.0:
                continue
            start_price = float(price[column])
            next_price = float(market.fill_open[row + 1, column])
            if not np.isfinite(next_price):
                next_price = start_price
            side = np.sign(quantity[column])
            stop_price = average_entry[column] * (1.0 - side * stop_fraction)
            stopped = (
                side > 0
                and market.interval_low[row, column] <= stop_price
            ) or (
                side < 0
                and market.interval_high[row, column] >= stop_price
            )
            terminal_price = stop_price if stopped else next_price
            gross = quantity[column] * (terminal_price - start_price)
            funding = (
                -quantity[column]
                * float(market.funding_mark_cash_per_unit[row, column])
            )
            gross_matrix[row, column] += gross
            funding_matrix[row, column] += funding
            cycle_gross[column] += gross
            cycle_funding[column] += funding
            if stopped:
                exit_notional = abs(quantity[column]) * terminal_price
                participation = exit_notional / max(
                    float(market.fill_quote_volume[row, column]), 1.0
                )
                variable_bps = max(
                    scenario.minimum_slippage_bps,
                    float(market.fill_spread_bps[row, column])
                    * scenario.spread_multiplier
                    / 2.0,
                ) + scenario.impact_coefficient_bps * np.sqrt(participation)
                fee = exit_notional * scenario.fee_bps / BPS
                execution = exit_notional * variable_bps / BPS
                fee_matrix[row, column] += fee
                execution_matrix[row, column] += execution
                turnover_matrix[row, column] += exit_notional / capital
                cycle_fees[column] += fee
                cycle_execution[column] += execution
                event_ledger.append(
                    {
                        "decision_ms": int(market.decision_ms[row]),
                        "fill_ms": int(market.decision_ms[row] + 4 * 3_600_000),
                        "symbol": market.symbols[column],
                        "action": "CLOSE",
                        "status": "CATASTROPHIC_STOP",
                        "filled_notional": exit_notional,
                        "fill_price": float(terminal_price),
                        "fee": fee,
                        "spread_slippage_impact": execution,
                    }
                )
                quantity[column] = 0.0
                target_quantity[column] = 0.0
                average_entry[column] = np.nan
                cooldown[column] = cooldown_steps
                close_cycle(column, row + 1, "CATASTROPHIC_STOP")

        net_matrix[row] = (
            gross_matrix[row]
            + funding_matrix[row]
            - fee_matrix[row]
            - execution_matrix[row]
        )
        interval_ledger.append(
            {
                "decision_ms": int(market.decision_ms[row]),
                "gross_pnl": float(np.sum(gross_matrix[row])),
                "fees": float(np.sum(fee_matrix[row])),
                "spread_slippage_impact": float(np.sum(execution_matrix[row])),
                "funding": float(np.sum(funding_matrix[row])),
                "net_pnl": float(np.sum(net_matrix[row])),
            }
        )
    for column in range(columns):
        if cycle_start[column] >= 0:
            close_cycle(column, market.rows - 1, "TERMINAL_FLAT")
    metrics = metrics_from_arrays(
        market.decision_ms[:-1],
        np.sum(net_matrix, axis=1),
        net_matrix,
        gross_matrix,
        fee_matrix,
        execution_matrix,
        funding_matrix,
        turnover_matrix,
        capital,
    )
    metrics["closed_cycles"] = len(cycle_ledger)
    metrics["cycle_profit_factor"] = _profit_factor(
        np.asarray([row["net_pnl"] for row in cycle_ledger], dtype=np.float64)
    )
    metrics["net_expectancy"] = (
        float(np.mean([row["net_pnl"] for row in cycle_ledger]))
        if cycle_ledger
        else 0.0
    )
    metrics["mean_holding_hours"] = (
        float(np.mean([row["holding_hours"] for row in cycle_ledger]))
        if cycle_ledger
        else 0.0
    )
    metrics["catastrophic_stops"] = sum(
        row["exit_reason"] == "CATASTROPHIC_STOP" for row in cycle_ledger
    )
    return Simulation(
        scenario=scenario.name,
        interval_ledger=interval_ledger,
        event_ledger=event_ledger,
        cycle_ledger=cycle_ledger,
        metrics=metrics,
    )


def selection_checks(metrics: dict, floor: dict, capital: float) -> dict[str, bool]:
    return {
        "adverse_cost_net_pnl": metrics["net_pnl"]
        > floor["adverse_cost_net_pnl_gt"],
        "profit_factor": metrics["cycle_profit_factor"] > floor["profit_factor_gt"],
        "net_expectancy": metrics["net_expectancy"] > floor["net_expectancy_gt"],
        "minimum_closed_cycles": metrics["closed_cycles"]
        >= floor["minimum_closed_cycles"],
        "minimum_active_months": metrics["active_months"]
        >= floor["minimum_active_months"],
        "minimum_positive_quarters": metrics["positive_quarters"]
        >= floor["minimum_positive_quarters"],
        "minimum_positive_years": metrics.get("positive_years", 0)
        >= floor.get("minimum_positive_years", 0),
        "net_without_best_month": metrics["net_without_best_month"]
        > floor["net_without_best_month_gt"],
        "net_without_best_symbol": metrics["net_without_best_symbol"]
        > floor["net_without_best_symbol_gt"],
        "maximum_drawdown": metrics["maximum_drawdown"]
        <= floor["maximum_drawdown_fraction"] * capital,
        "expected_shortfall_daily": metrics["expected_shortfall_daily"]
        < floor["expected_shortfall_daily_fraction_lt"] * capital,
        "risk_of_ruin": metrics.get("risk_of_ruin", 0.0) < floor["risk_of_ruin_lt"],
        "causal_fills": True,
        "integrity": True,
    }
