"""B29 cost-aware portfolio construction and economic acceptance."""
from __future__ import annotations

import math
from collections import defaultdict

import numpy as np


def normal_probability_above(threshold: float, mean: float, sigma: float) -> float:
    z = (threshold - mean) / max(sigma, 1e-9)
    return 0.5 * math.erfc(z / math.sqrt(2.0))


def select_non_overlapping(records: list[dict]) -> list[dict]:
    """One unlevered position; highest-conviction symbol wins each timestamp."""
    by_timestamp: dict[int, list[dict]] = defaultdict(list)
    for record in records:
        by_timestamp[record["entry_ms"]].append(record)
    selected: list[dict] = []
    open_until = -1
    current_day = None
    for timestamp in sorted(by_timestamp):
        day = by_timestamp[timestamp][0]["day"]
        if day != current_day:
            current_day = day
            open_until = -1
        if timestamp < open_until:
            continue
        choice = max(
            by_timestamp[timestamp],
            key=lambda row: (
                row["selection_score"],
                -row["symbol_code"],
            ),
        )
        selected.append(choice)
        open_until = choice["exit_ms"]
    return selected


def _drawdown(pnl: list[float]) -> float:
    equity = 0.0
    peak = 0.0
    maximum = 0.0
    for value in pnl:
        equity += value
        peak = max(peak, equity)
        maximum = max(maximum, peak - equity)
    return maximum


def evaluate(
    records: list[dict], contract: dict, *, stage: str
) -> dict:
    economics = contract["economics"]
    acceptance = contract["acceptance"]
    notional = economics["notional_per_trade_usdt"]
    fee_bps = 2.0 * economics["taker_fee_bps_per_side"]
    spread_bps = economics["baseline_spread_slippage_bps_roundtrip"]
    impact_bps = economics["baseline_impact_bps_roundtrip"]
    adverse_multiplier = economics["adverse_variable_cost_multiplier"]
    enriched = []
    for record in records:
        funding_cost_bps = record["side"] * record["funding_rate_sum"] * 10_000.0
        gross_bps = record["gross_bps"]
        net_bps = (
            gross_bps - fee_bps - spread_bps - impact_bps - funding_cost_bps
        )
        adverse_bps = (
            gross_bps
            - fee_bps
            - adverse_multiplier * (spread_bps + impact_bps)
            - abs(funding_cost_bps)
        )
        row = dict(record)
        row.update(
            funding_cost_bps=funding_cost_bps,
            gross_pnl=gross_bps * notional / 10_000.0,
            fee_pnl=fee_bps * notional / 10_000.0,
            spread_slippage_pnl=spread_bps * notional / 10_000.0,
            impact_pnl=impact_bps * notional / 10_000.0,
            funding_pnl=funding_cost_bps * notional / 10_000.0,
            net_pnl=net_bps * notional / 10_000.0,
            adverse_net_pnl=adverse_bps * notional / 10_000.0,
        )
        enriched.append(row)
    gross = float(sum(row["gross_pnl"] for row in enriched))
    fees = float(sum(row["fee_pnl"] for row in enriched))
    spread = float(sum(row["spread_slippage_pnl"] for row in enriched))
    impact = float(sum(row["impact_pnl"] for row in enriched))
    funding = float(sum(row["funding_pnl"] for row in enriched))
    net = float(sum(row["net_pnl"] for row in enriched))
    adverse = float(sum(row["adverse_net_pnl"] for row in enriched))
    wins = sum(max(row["net_pnl"], 0.0) for row in enriched)
    losses = -sum(min(row["net_pnl"], 0.0) for row in enriched)
    profit_factor = float(wins / losses) if losses > 0 else None
    by_month: dict[str, float] = defaultdict(float)
    by_symbol: dict[str, float] = defaultdict(float)
    for row in enriched:
        by_month[row["month"]] += row["net_pnl"]
        by_symbol[row["symbol"]] += row["net_pnl"]
    best_month = max(by_month, key=by_month.get) if by_month else None
    best_symbol = max(by_symbol, key=by_symbol.get) if by_symbol else None
    without_best_month = (
        net - by_month[best_month] if best_month is not None else 0.0
    )
    without_best_symbol = (
        net - by_symbol[best_symbol] if best_symbol is not None else 0.0
    )
    positive_months = sum(value > 0 for value in by_month.values())
    trading_days = len({row["day"] for row in enriched})
    maximum_drawdown = _drawdown([row["net_pnl"] for row in enriched])
    checks = {
        "positive_gross": gross > 0,
        "positive_net": net > 0,
        "positive_adverse_net": adverse > 0,
        "profit_factor_above_one": (
            profit_factor is None and wins > 0
        ) or (profit_factor is not None and profit_factor > 1.0),
        "minimum_closed_trades": len(enriched)
        >= acceptance["minimum_closed_trades"],
        "minimum_trading_days": trading_days
        >= acceptance["minimum_trading_days"],
        "minimum_positive_test_months": positive_months
        >= acceptance["minimum_positive_test_months"],
        "positive_without_best_symbol": without_best_symbol > 0,
        "positive_without_best_month": without_best_month > 0,
        "drawdown_compatible": maximum_drawdown
        <= acceptance["maximum_drawdown_usdt"],
        "both_symbols_traded": len(by_symbol) == 2,
    }
    eligible = all(checks.values())
    return {
        "stage": stage,
        "closed_trades": len(enriched),
        "long_count": sum(row["side"] > 0 for row in enriched),
        "short_count": sum(row["side"] < 0 for row in enriched),
        "trading_days": trading_days,
        "gross_pnl": gross,
        "gross_expectancy_bps": (
            float(np.mean([row["gross_bps"] for row in enriched]))
            if enriched
            else 0.0
        ),
        "fees": fees,
        "spread_slippage": spread,
        "impact": impact,
        "funding_cost": funding,
        "net_pnl": net,
        "adverse_cost_net_pnl": adverse,
        "profit_factor": profit_factor,
        "expectancy": net / len(enriched) if enriched else 0.0,
        "maximum_drawdown": maximum_drawdown,
        "positive_test_months": positive_months,
        "net_by_month": dict(sorted(by_month.items())),
        "net_by_symbol": dict(sorted(by_symbol.items())),
        "net_without_best_month": without_best_month,
        "net_without_best_symbol": without_best_symbol,
        "acceptance_checks": checks,
        "eligible_for_shadow": eligible,
        "trades": enriched,
    }
