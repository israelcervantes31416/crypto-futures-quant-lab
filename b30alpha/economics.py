"""Cost accounting, concentration stress and the predeclared acceptance decision."""
from __future__ import annotations

from collections import defaultdict

import numpy as np

from .calibration import block_bootstrap_mean
from .control import CostModel, certainty_equivalent, risk_of_ruin


def _drawdown(series: list[float]) -> float:
    equity = peak = worst = 0.0
    for value in series:
        equity += value
        peak = max(peak, equity)
        worst = max(worst, peak - equity)
    return worst


def enrich(records: list[dict], contract: dict) -> list[dict]:
    """Attach every cost component the mission requires to each closed trade."""
    costs = CostModel.from_contract(contract["economics"])
    out = []
    for record in records:
        notional = record["notional"]
        funding_bps = costs.funding_bps(record["side"], record["funding_rate_sum"])
        gross_bps = record["gross_bps"]
        net_bps = gross_bps - costs.baseline_bps - funding_bps
        adverse_bps = gross_bps - costs.adverse_bps - abs(funding_bps)
        row = dict(record)
        row.update(
            funding_cost_bps=float(funding_bps),
            gross_pnl=gross_bps * notional / 1e4,
            fee_pnl=costs.fixed_bps * notional / 1e4,
            spread_slippage_pnl=costs.spread_bps_roundtrip * notional / 1e4,
            impact_pnl=costs.impact_bps_roundtrip * notional / 1e4,
            funding_pnl=funding_bps * notional / 1e4,
            net_bps=float(net_bps),
            net_pnl=net_bps * notional / 1e4,
            adverse_cost_net_pnl=adverse_bps * notional / 1e4,
        )
        out.append(row)
    return out


def calibration_gates(report: dict, acceptance: dict) -> dict:
    """Turn the predeclared probabilistic floors into pass/fail facts.

    Only claims the path law actually makes are scored.  It claims a terminal predictive
    distribution (interval coverage, PIT) and a direction probability, and it claims a
    first-passage race whenever a barrier action is admissible.  It does *not* claim the
    probability of a favourable outcome under the continuation rule, because the
    continuation rule is not simulated inside the ensemble; that gap is reported as a
    limitation rather than silently scored as if it were a model output.
    """
    if not report or not report.get("n"):
        return {
            "interval_calibration_acceptable": False,
            "direction_calibration_acceptable": False,
            "detail": {"reason": "no predictive sample"},
        }
    interval_error = max(
        report["coverage_50"]["absolute_error"], report["coverage_90"]["absolute_error"]
    )
    direction = report.get("direction_reliability") or {}
    direction_error = direction.get("weighted_absolute_error")
    limit_interval = float(acceptance["maximum_interval_coverage_abs_error"])
    limit_barrier = float(acceptance["maximum_barrier_calibration_abs_error"])
    policy = report.get("barrier_reliability") or {}
    return {
        "interval_calibration_acceptable": bool(interval_error <= limit_interval),
        "direction_calibration_acceptable": bool(
            direction_error is not None and direction_error <= limit_barrier
        ),
        "detail": {
            "interval_absolute_error": interval_error,
            "interval_limit": limit_interval,
            "direction_weighted_absolute_error": direction_error,
            "direction_brier": direction.get("brier"),
            "barrier_limit": limit_barrier,
            "policy_favourable_probability_gap": policy.get("weighted_absolute_error"),
            "policy_favourable_probability_note": (
                "not a path-law output: the continuation rule is not simulated inside "
                "the ensemble, so this gap is a declared limitation, not a scored claim"
            ),
        },
    }


def evaluate(
    records: list[dict],
    contract: dict,
    *,
    stage: str,
    seed: int = 0,
    calibration: dict | None = None,
) -> dict:
    """Full economic report plus the predeclared acceptance verdict for one stage."""
    economics = contract["economics"]
    acceptance = contract["acceptance"]
    control = contract["control"]
    trades = enrich(records, contract)
    if not trades:
        return {
            "stage": stage,
            "closed_trades": 0,
            "gross_pnl": 0.0,
            "net_pnl": 0.0,
            "adverse_cost_net_pnl": 0.0,
            "profit_factor": None,
            "eligible_for_shadow": False,
            "acceptance_checks": {"minimum_closed_trades": False},
            "trades": [],
        }
    net = np.array([row["net_pnl"] for row in trades])
    gross = np.array([row["gross_pnl"] for row in trades])
    adverse = np.array([row["adverse_cost_net_pnl"] for row in trades])
    gross_bps = np.array([row["gross_bps"] for row in trades])
    net_bps = np.array([row["net_bps"] for row in trades])
    days = np.array([row["day"] for row in trades])
    months = np.array([row["month"] for row in trades])
    symbols = np.array([row["symbol"] for row in trades])
    sides = np.array([row["side"] for row in trades])

    by_month: dict[str, float] = defaultdict(float)
    by_symbol: dict[str, float] = defaultdict(float)
    by_day: dict[str, float] = defaultdict(float)
    by_reason: dict[str, int] = defaultdict(int)
    by_barrier: dict[str, float] = defaultdict(float)
    for row in trades:
        by_month[row["month"]] += row["net_pnl"]
        by_symbol[row["symbol"]] += row["net_pnl"]
        by_day[row["day"]] += row["net_pnl"]
        by_reason[row["exit_reason"]] += 1
        by_barrier[row["barrier"]] += row["net_pnl"]
    best_month = max(by_month, key=by_month.get)
    best_symbol = max(by_symbol, key=by_symbol.get)
    best_day = max(by_day, key=by_day.get)
    without_month = float(net.sum() - by_month[best_month])
    without_symbol = float(net.sum() - by_symbol[best_symbol])
    without_day = float(net.sum() - by_day[best_day])

    wins = float(net[net > 0].sum())
    losses = float(-net[net < 0].sum())
    profit_factor = wins / losses if losses > 0 else None
    equivalent = float(
        certainty_equivalent(net[None, :], float(control["risk_aversion_per_usdt"]))[0]
    ) * len(net)
    ruin = risk_of_ruin(
        net,
        days,
        capital=float(economics["starting_capital_usdt"]),
        floor=float(economics["capital_floor_usdt"]),
        seed=seed,
    )
    gross_inference = block_bootstrap_mean(gross_bps, days, seed=seed + 1)
    net_inference = block_bootstrap_mean(net_bps, days, seed=seed + 2)

    checks = {
        "positive_gross": bool(gross.sum() > 0),
        "gross_exceeds_costs": bool(
            gross.sum() > (gross.sum() - net.sum()) and net.sum() > 0
        ),
        "positive_net": bool(net.sum() > 0),
        "positive_adverse_net": bool(adverse.sum() > 0),
        "profit_factor_above_one": bool(profit_factor is not None and profit_factor > 1.0),
        "positive_expected_utility": bool(equivalent > 0),
        "minimum_closed_trades": bool(len(trades) >= acceptance["minimum_closed_trades"]),
        "minimum_trading_days": bool(
            len(set(days.tolist())) >= acceptance["minimum_trading_days"]
        ),
        "minimum_positive_test_months": bool(
            sum(v > 0 for v in by_month.values()) >= acceptance["minimum_positive_test_months"]
        ),
        "drawdown_compatible": bool(
            _drawdown(net.tolist()) <= acceptance["maximum_drawdown_usdt"]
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
    gates = calibration_gates(calibration or {}, acceptance)
    if acceptance.get("require_barrier_calibration"):
        checks["interval_calibration_acceptable"] = gates["interval_calibration_acceptable"]
        checks["direction_calibration_acceptable"] = gates[
            "direction_calibration_acceptable"
        ]
    return {
        "stage": stage,
        "closed_trades": len(trades),
        "long_count": int((sides > 0).sum()),
        "short_count": int((sides < 0).sum()),
        "trading_days": len(set(days.tolist())),
        "gross_pnl": float(gross.sum()),
        "gross_expectancy_bps": float(gross_bps.mean()),
        "gross_expectancy_inference": gross_inference,
        "net_expectancy_bps": float(net_bps.mean()),
        "net_expectancy_inference": net_inference,
        "fees": float(sum(row["fee_pnl"] for row in trades)),
        "spread_slippage": float(sum(row["spread_slippage_pnl"] for row in trades)),
        "impact": float(sum(row["impact_pnl"] for row in trades)),
        "funding_cost": float(sum(row["funding_pnl"] for row in trades)),
        "net_pnl": float(net.sum()),
        "adverse_cost_net_pnl": float(adverse.sum()),
        "profit_factor": profit_factor,
        "expectancy_usdt": float(net.mean()),
        "certainty_equivalent_usdt": equivalent,
        "maximum_drawdown": _drawdown(net.tolist()),
        "mean_notional": float(np.mean([row["notional"] for row in trades])),
        "mean_holding_minutes": float(np.mean([row["holding_minutes"] for row in trades])),
        "positive_test_months": int(sum(v > 0 for v in by_month.values())),
        "net_by_month": dict(sorted(by_month.items())),
        "net_by_symbol": dict(sorted(by_symbol.items())),
        "net_without_best_month": without_month,
        "net_without_best_symbol": without_symbol,
        "net_without_best_day": without_day,
        "exit_reasons": dict(sorted(by_reason.items())),
        "net_by_barrier": dict(sorted(by_barrier.items())),
        "risk_of_ruin": ruin,
        "calibration_gates": gates,
        "acceptance_checks": checks,
        "eligible_for_shadow": all(checks.values()),
        "trades": trades,
    }


def stress(records: list[dict], contract: dict) -> dict:
    """Leave-one-out concentration and direction stress on the accepted candidate.

    A result that survives only with its best day, best month, best symbol or one trade
    direction is not an edge, it is an artefact, so every one of those is removed in turn.
    """
    trades = enrich(records, contract)
    if not trades:
        return {"n": 0}
    net = np.array([row["net_pnl"] for row in trades])
    adverse = np.array([row["adverse_cost_net_pnl"] for row in trades])
    days = np.array([row["day"] for row in trades])
    months = np.array([row["month"] for row in trades])
    symbols = np.array([row["symbol"] for row in trades])
    sides = np.array([row["side"] for row in trades])
    gross_bps = np.array([row["gross_bps"] for row in trades])
    total = float(net.sum())

    def drop(mask: np.ndarray) -> dict:
        return {
            "n": int(mask.sum()),
            "net_pnl": float(net[mask].sum()),
            "adverse_cost_net_pnl": float(adverse[mask].sum()),
            "gross_expectancy_bps": (
                float(gross_bps[mask].mean()) if mask.any() else 0.0
            ),
        }

    worst_day = min(
        (day for day in set(days.tolist())),
        key=lambda day: total - net[days == day].sum(),
    )
    leave_one_day = {
        day: float(total - net[days == day].sum()) for day in sorted(set(days.tolist()))
    }
    leave_one_month = {
        month: float(total - net[months == month].sum())
        for month in sorted(set(months.tolist()))
    }
    directions = {
        "long_only": drop(sides > 0),
        "short_only": drop(sides < 0),
    }
    per_symbol = {
        symbol: drop(symbols == symbol) for symbol in sorted(set(symbols.tolist()))
    }
    day_inference_long = block_bootstrap_mean(
        gross_bps[sides > 0], days[sides > 0], replicates=1500, seed=11
    )
    day_inference_short = block_bootstrap_mean(
        gross_bps[sides < 0], days[sides < 0], replicates=1500, seed=12
    )
    return {
        "n": len(trades),
        "net_pnl": total,
        "leave_one_day_out": leave_one_day,
        "worst_single_day_removed": {
            "day": worst_day,
            "net_pnl_without_it": leave_one_day[worst_day],
        },
        "minimum_leave_one_day_out": float(min(leave_one_day.values())),
        "leave_one_month_out": leave_one_month,
        "minimum_leave_one_month_out": float(min(leave_one_month.values())),
        "per_symbol": per_symbol,
        "minimum_single_symbol_net": float(
            min(row["net_pnl"] for row in per_symbol.values())
        ),
        "directions": directions,
        "long_gross_expectancy_inference": day_inference_long,
        "short_gross_expectancy_inference": day_inference_short,
        "both_directions_positive_gross": bool(
            day_inference_long["mean"] > 0 and day_inference_short["mean"] > 0
        ),
        "survives_every_leave_one_out": bool(
            min(leave_one_day.values()) > 0 and min(leave_one_month.values()) > 0
        ),
    }


def benchmark(records_universe: dict, contract: dict) -> dict:
    """Naive comparators the candidate must beat, including the sample's drift tilt."""
    out = {}
    for name, records in records_universe.items():
        report = evaluate(records, contract, stage=f"benchmark_{name}")
        out[name] = {
            "closed_trades": report["closed_trades"],
            "gross_expectancy_bps": report["gross_expectancy_bps"],
            "net_pnl": report["net_pnl"],
            "adverse_cost_net_pnl": report["adverse_cost_net_pnl"],
            "profit_factor": report["profit_factor"],
            "net_by_symbol": report["net_by_symbol"],
            "net_by_month": report["net_by_month"],
        }
    return out
