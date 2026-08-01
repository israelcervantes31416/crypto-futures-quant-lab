"""Cost accounting, concentration stress, risk of ruin, and the predeclared acceptance."""
from __future__ import annotations

from collections import defaultdict

import numpy as np


def _drawdown(series: np.ndarray) -> float:
    equity = np.cumsum(series)
    peak = np.maximum.accumulate(np.concatenate([[0.0], equity]))[1:]
    return float(np.max(peak - equity)) if equity.size else 0.0


def block_bootstrap_mean(
    values: np.ndarray, blocks: np.ndarray, *, replicates: int = 3000, seed: int = 0
) -> dict:
    """Day-clustered bootstrap.  Whole UTC days resample together, never single trades."""
    usable = np.isfinite(values)
    values, blocks = np.asarray(values)[usable], np.asarray(blocks)[usable]
    if values.size == 0:
        return {"mean": 0.0, "t": 0.0, "standard_error": 0.0, "n": 0, "blocks": 0,
                "p05": 0.0, "p95": 0.0}
    unique, inverse = np.unique(blocks, return_inverse=True)
    order = np.argsort(inverse, kind="stable")
    sorted_values, sorted_inverse = values[order], inverse[order]
    bounds = np.searchsorted(sorted_inverse, np.arange(unique.size + 1))
    sizes = np.diff(bounds).astype(float)
    sums = np.add.reduceat(sorted_values, bounds[:-1]) * (sizes > 0)
    rng = np.random.default_rng(seed)
    draws = np.empty(replicates)
    for index in range(replicates):
        pick = rng.integers(0, unique.size, unique.size)
        draws[index] = sums[pick].sum() / max(sizes[pick].sum(), 1.0)
    error = float(draws.std(ddof=1))
    mean = float(values.mean())
    return {
        "mean": mean,
        "t": mean / error if error > 0 else 0.0,
        "standard_error": error,
        "n": int(values.size),
        "blocks": int(unique.size),
        "p05": float(np.quantile(draws, 0.05)),
        "p95": float(np.quantile(draws, 0.95)),
    }


def risk_of_ruin(
    net_pnl: np.ndarray, days: np.ndarray, *, capital: float, floor: float,
    replicates: int = 4000, seed: int = 0
) -> dict:
    """Day-block bootstrap of the realised trade sequence.  Never IID resampling."""
    if net_pnl.size == 0:
        return {"replicates": 0, "probability_below_floor": 0.0,
                "median_maximum_drawdown": 0.0, "p95_maximum_drawdown": 0.0,
                "median_final_equity": capital, "p05_final_equity": capital,
                "expected_longest_losing_streak": 0.0}
    unique = np.unique(days)
    grouped = [net_pnl[days == block] for block in unique]
    rng = np.random.default_rng(seed)
    breaches = 0
    drawdowns = np.empty(replicates)
    finals = np.empty(replicates)
    streaks = np.empty(replicates)
    for index in range(replicates):
        pick = rng.integers(0, len(grouped), len(grouped))
        sequence = np.concatenate([grouped[i] for i in pick])
        equity = capital + np.cumsum(sequence)
        peak = np.maximum.accumulate(np.concatenate([[capital], equity]))[1:]
        drawdowns[index] = float((peak - equity).max())
        finals[index] = float(equity[-1])
        breaches += int(equity.min() < floor)
        best = current = 0
        for value in sequence < 0:
            current = current + 1 if value else 0
            best = max(best, current)
        streaks[index] = best
    return {
        "replicates": replicates,
        "probability_below_floor": breaches / replicates,
        "median_maximum_drawdown": float(np.median(drawdowns)),
        "p95_maximum_drawdown": float(np.quantile(drawdowns, 0.95)),
        "median_final_equity": float(np.median(finals)),
        "p05_final_equity": float(np.quantile(finals, 0.05)),
        "expected_longest_losing_streak": float(streaks.mean()),
    }


def expected_shortfall(values: np.ndarray, alpha: float = 0.95) -> float:
    if values.size == 0:
        return 0.0
    ordered = np.sort(values)
    tail = max(1, int(round((1.0 - alpha) * ordered.size)))
    return float(-ordered[:tail].mean())


def evaluate(trades: list[dict], contract: dict, *, label: str, seed: int = 0) -> dict:
    """Full economic report plus, where floors apply, the acceptance verdict."""
    economics = contract["economics"]
    acceptance = contract["acceptance_on_confirmation"]
    if not trades:
        return {
            "label": label, "closed_trades": 0, "gross_pnl": 0.0, "net_pnl": 0.0,
            "adverse_net_pnl": 0.0, "profit_factor": None, "eligible": False,
            "acceptance_checks": {"minimum_closed_trades": False}, "trades": [],
        }
    net = np.array([t["net_pnl"] for t in trades])
    gross = np.array([t["gross_pnl"] for t in trades])
    adverse = np.array([t["adverse_net_pnl"] for t in trades])
    net_bps = np.array([t["net_bps"] for t in trades])
    gross_bps = np.array([t["gross_bps"] for t in trades])
    days = np.array([t["day"] for t in trades])
    dates = np.array([t["date"] for t in trades])
    months = np.array([t["month"] for t in trades])
    symbols = np.array([t["symbol"] for t in trades])
    sides = np.array([t["side"] for t in trades])

    by_month: dict[str, float] = defaultdict(float)
    by_symbol: dict[str, float] = defaultdict(float)
    by_day: dict[str, float] = defaultdict(float)
    by_reason: dict[str, int] = defaultdict(int)
    by_side: dict[str, float] = defaultdict(float)
    for trade in trades:
        by_month[trade["month"]] += trade["net_pnl"]
        by_symbol[trade["symbol"]] += trade["net_pnl"]
        by_day[trade["date"]] += trade["net_pnl"]
        by_reason[trade["exit_reason"]] += 1
        by_side["long" if trade["side"] > 0 else "short"] += trade["net_pnl"]
    total = float(net.sum())
    best_month = max(by_month, key=by_month.get)
    best_symbol = max(by_symbol, key=by_symbol.get)
    best_day = max(by_day, key=by_day.get)
    without_month = total - by_month[best_month]
    without_symbol = total - by_symbol[best_symbol]
    without_day = total - by_day[best_day]

    wins = float(net[net > 0].sum())
    losses = float(-net[net < 0].sum())
    profit_factor = wins / losses if losses > 0 else None
    ruin = risk_of_ruin(
        net, days, capital=float(economics["starting_capital_usdt"]),
        floor=float(economics["capital_floor_usdt"]), seed=seed,
    )
    net_inference = block_bootstrap_mean(net_bps, days, seed=seed + 1)
    gross_inference = block_bootstrap_mean(gross_bps, days, seed=seed + 2)

    checks = {
        "positive_gross": bool(gross.sum() > 0),
        "gross_exceeds_costs": bool(gross.sum() > 0 and net.sum() > 0),
        "positive_net": bool(total > 0),
        "positive_adverse_net": bool(adverse.sum() > 0),
        "profit_factor_above_one": bool(profit_factor is not None and profit_factor > 1.0),
        "positive_expected_net_per_trade": bool(net_bps.mean() > 0),
        "minimum_closed_trades": bool(len(trades) >= acceptance["minimum_closed_trades"]),
        "minimum_trading_days": bool(
            len(set(dates.tolist())) >= acceptance["minimum_trading_days"]
        ),
        "minimum_positive_months": bool(
            sum(v > 0 for v in by_month.values()) >= acceptance["minimum_positive_months"]
        ),
        "drawdown_acceptable": bool(
            _drawdown(net) <= acceptance["maximum_drawdown_usdt"]
        ),
        "positive_without_best_symbol": bool(without_symbol > 0),
        "positive_without_best_month": bool(without_month > 0),
        "positive_without_best_day": bool(without_day > 0),
        "both_symbols_traded": bool(len(by_symbol) == 2),
        "long_and_short_present": bool((sides > 0).any() and (sides < 0).any()),
        "risk_of_ruin_acceptable": bool(
            ruin["probability_below_floor"] <= acceptance["maximum_risk_of_ruin"]
        ),
    }
    return {
        "label": label,
        "closed_trades": len(trades),
        "long_count": int((sides > 0).sum()),
        "short_count": int((sides < 0).sum()),
        "trading_days": len(set(dates.tolist())),
        "calendar_months": len(by_month),
        "gross_pnl": float(gross.sum()),
        "net_pnl": total,
        "adverse_net_pnl": float(adverse.sum()),
        "fees_paid": float(sum(t["fee_bps"] for t in trades) * trades[0]["notional"] / 1e4),
        "variable_cost_paid": float(
            sum(t["variable_bps"] for t in trades) * trades[0]["notional"] / 1e4
        ),
        "funding_paid": float(
            sum(t["funding_bps"] for t in trades) * trades[0]["notional"] / 1e4
        ),
        "gross_expectancy_bps": float(gross_bps.mean()),
        "net_expectancy_bps": float(net_bps.mean()),
        "mean_cost_bps": float(
            np.mean([t["fee_bps"] + t["variable_bps"] for t in trades])
        ),
        "p95_cost_bps": float(
            np.percentile([t["fee_bps"] + t["variable_bps"] for t in trades], 95)
        ),
        "gross_expectancy_inference": gross_inference,
        "net_expectancy_inference": net_inference,
        "profit_factor": profit_factor,
        "hit_rate": float(np.mean(net > 0)),
        "maximum_drawdown": _drawdown(net),
        "expected_shortfall_usdt": expected_shortfall(net),
        "mean_minutes_held": float(np.mean([t["minutes_held"] for t in trades])),
        "mean_sigma_bar_bps": float(np.mean([t["sigma_bar_bps"] for t in trades])),
        "mean_mae_bps": float(np.mean([t["mae_bps"] for t in trades])),
        "positive_months": int(sum(v > 0 for v in by_month.values())),
        "net_by_month": dict(sorted(by_month.items())),
        "net_by_symbol": dict(sorted(by_symbol.items())),
        "net_by_side": dict(sorted(by_side.items())),
        "net_without_best_month": float(without_month),
        "net_without_best_symbol": float(without_symbol),
        "net_without_best_day": float(without_day),
        "worst_month": min(by_month, key=by_month.get),
        "worst_month_net": float(min(by_month.values())),
        "exit_reasons": dict(sorted(by_reason.items())),
        "risk_of_ruin": ruin,
        "acceptance_checks": checks,
        "eligible": all(checks.values()),
        "trades": trades,
    }


def stress(trades: list[dict], contract: dict) -> dict:
    """Leave-one-out concentration, direction split, and the worst-case-fill bound."""
    if not trades:
        return {"n": 0}
    net = np.array([t["net_pnl"] for t in trades])
    adverse = np.array([t["adverse_net_pnl"] for t in trades])
    dates = np.array([t["date"] for t in trades])
    months = np.array([t["month"] for t in trades])
    symbols = np.array([t["symbol"] for t in trades])
    sides = np.array([t["side"] for t in trades])
    days = np.array([t["day"] for t in trades])
    gross_bps = np.array([t["gross_bps"] for t in trades])
    total = float(net.sum())

    leave_day = {d: float(total - net[dates == d].sum()) for d in sorted(set(dates.tolist()))}
    leave_month = {
        m: float(total - net[months == m].sum()) for m in sorted(set(months.tolist()))
    }
    directions = {}
    for name, mask in (("long_only", sides > 0), ("short_only", sides < 0)):
        if mask.sum() == 0:
            continue
        directions[name] = {
            "n": int(mask.sum()),
            "net_pnl": float(net[mask].sum()),
            "adverse_net_pnl": float(adverse[mask].sum()),
            "gross_expectancy_bps": float(gross_bps[mask].mean()),
            "inference": block_bootstrap_mean(
                gross_bps[mask], days[mask], replicates=1500, seed=7
            ),
        }
    per_symbol = {
        s: {
            "n": int((symbols == s).sum()),
            "net_pnl": float(net[symbols == s].sum()),
            "adverse_net_pnl": float(adverse[symbols == s].sum()),
            "inference": block_bootstrap_mean(
                gross_bps[symbols == s], days[symbols == s], replicates=1500, seed=8
            ),
        }
        for s in sorted(set(symbols.tolist()))
    }
    return {
        "n": len(trades),
        "net_pnl": total,
        "minimum_leave_one_day_out": float(min(leave_day.values())),
        "worst_day_removed": min(leave_day, key=leave_day.get),
        "minimum_leave_one_month_out": float(min(leave_month.values())),
        "worst_month_removed": min(leave_month, key=leave_month.get),
        "leave_one_month_out": leave_month,
        "minimum_single_symbol_net": float(
            min(row["net_pnl"] for row in per_symbol.values())
        ),
        "per_symbol": per_symbol,
        "directions": directions,
        "both_directions_positive": bool(
            all(row["net_pnl"] > 0 for row in directions.values())
        ),
        "survives_every_leave_one_out": bool(
            min(leave_day.values()) > 0 and min(leave_month.values()) > 0
        ),
        "worst_case_fill_net_pnl": float(
            sum(
                (t["worst_case_gross_bps"] - t["fee_bps"] - t["variable_bps_adverse"]
                 - abs(t["funding_bps"])) * t["notional"] / 1e4
                for t in trades
            )
        ),
    }
