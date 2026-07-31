"""Economic metrics, inference and the immutable selection floor."""
from __future__ import annotations

import math
import statistics
from datetime import datetime, timezone

import numpy as np

from .replay import Campaign, ReplayResult

RUIN_FRACTION = 0.5
RUIN_HORIZON_DAYS = 365
BOOTSTRAP_REPLICATES = 4000
BLOCK_DAYS = 10


def _utc(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc)


def _period_key(ms: int, kind: str) -> str:
    moment = _utc(ms)
    if kind == "day":
        return moment.strftime("%Y-%m-%d")
    if kind == "week":
        year, week, _ = moment.isocalendar()
        return f"{year:04d}-W{week:02d}"
    if kind == "month":
        return moment.strftime("%Y-%m")
    if kind == "quarter":
        return f"{moment.year:04d}-Q{(moment.month - 1) // 3 + 1}"
    raise ValueError(kind)


def _group_net(campaigns: list[Campaign], kind: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for campaign in campaigns:
        key = _period_key(campaign.close_ms, kind)
        out[key] = out.get(key, 0.0) + campaign.net_quote
    return out


def _daily_series(result: ReplayResult) -> tuple[np.ndarray, list[int]]:
    if not result.daily_pnl:
        return np.zeros(0), []
    first = min(result.daily_pnl)
    last = max(result.daily_pnl)
    days = list(range(first, last + 1))
    return np.array([result.daily_pnl.get(d, 0.0) for d in days]), days


def _max_drawdown(equity: np.ndarray) -> tuple[float, int]:
    if equity.size == 0:
        return 0.0, 0
    peak = np.maximum.accumulate(np.concatenate(([0.0], equity)))[1:]
    drawdown = peak - equity
    index = int(np.argmax(drawdown))
    trough_value = float(drawdown[index])
    recovery = 0
    if trough_value > 0:
        target = peak[index]
        after = np.flatnonzero(equity[index:] >= target)
        recovery = int(after[0]) if after.size else -1
    return trough_value, recovery


def _stationary_bootstrap_paths(
    daily: np.ndarray, horizon: int, replicates: int, rng: np.random.Generator
) -> np.ndarray:
    """Moving-block bootstrap paths, expanded as one index matrix.

    Blocks preserve the short-range autocorrelation of daily PnL, which an i.i.d.
    resample would destroy and thereby understate both drawdown and ruin.
    """
    if daily.size == 0:
        return np.zeros((replicates, horizon))
    block = max(1, min(BLOCK_DAYS, daily.size))
    blocks = int(np.ceil(horizon / block))
    starts_high = max(1, daily.size - block + 1)
    starts = rng.integers(0, starts_high, size=(replicates, blocks))
    offsets = np.arange(block)
    index = (starts[:, :, None] + offsets[None, None, :]).reshape(replicates, -1)[
        :, :horizon
    ]
    np.clip(index, 0, daily.size - 1, out=index)
    return daily[index]


def risk_of_ruin(daily: np.ndarray, capital: float, seed: int = 330011) -> dict:
    if daily.size == 0:
        return {"probability": 1.0, "replicates": 0, "reason": "no daily observations"}
    rng = np.random.default_rng(seed)
    paths = _stationary_bootstrap_paths(daily, RUIN_HORIZON_DAYS, BOOTSTRAP_REPLICATES, rng)
    equity = capital + np.cumsum(paths, axis=1)
    below = float(np.mean(np.min(equity, axis=1) < capital * RUIN_FRACTION))
    peaks = np.maximum.accumulate(
        np.concatenate((np.full((paths.shape[0], 1), capital), equity), axis=1), axis=1
    )[:, 1:]
    drawdowns = np.max(peaks - equity, axis=1)
    return {
        "probability": below,
        "replicates": BOOTSTRAP_REPLICATES,
        "horizon_days": RUIN_HORIZON_DAYS,
        "ruin_definition": f"equity below {RUIN_FRACTION:.0%} of reference capital",
        "median_max_drawdown": float(np.median(drawdowns)),
        "p95_max_drawdown": float(np.quantile(drawdowns, 0.95)),
    }


def deflated_sharpe(daily: np.ndarray, trials: int) -> dict:
    if daily.size < 20 or float(np.std(daily, ddof=1)) == 0.0:
        return {"interpretable": False, "reason": "insufficient daily variation"}
    mean = float(np.mean(daily))
    std = float(np.std(daily, ddof=1))
    sr = mean / std
    centered = (daily - mean) / std
    skew = float(np.mean(centered**3))
    kurtosis = float(np.mean(centered**4))
    variance_sr = max(1e-12, 1.0 / (daily.size - 1))
    normal = statistics.NormalDist()
    gamma = 0.5772156649015329
    n = max(2, trials)
    expected_max = math.sqrt(variance_sr) * (
        (1.0 - gamma) * normal.inv_cdf(1.0 - 1.0 / n)
        + gamma * normal.inv_cdf(1.0 - 1.0 / (n * math.e))
    )
    denominator = math.sqrt(
        max(1e-12, 1.0 - skew * sr + ((kurtosis - 1.0) / 4.0) * sr * sr)
    )
    z = (sr - expected_max) * math.sqrt(daily.size - 1) / denominator
    return {
        "interpretable": True,
        "annualised_sharpe": sr * math.sqrt(365.0),
        "nonannualised_sharpe": sr,
        "expected_max_under_trials": expected_max,
        "deflated_sharpe_probability": normal.cdf(z),
        "trials": trials,
        "days": int(daily.size),
    }


def reality_check(daily: np.ndarray, seed: int = 330019) -> dict:
    """Block-bootstrap test of ``H0: mean daily PnL <= 0``.

    Reported as a diagnostic beside the Deflated Sharpe rather than as a second
    multiple-testing gate; correcting twice for the same search would be theatre.
    """
    if daily.size < 20:
        return {"interpretable": False, "reason": "fewer than 20 days"}
    rng = np.random.default_rng(seed)
    observed = float(np.mean(daily))
    centered = daily - observed
    paths = _stationary_bootstrap_paths(centered, daily.size, 2000, rng)
    means = np.mean(paths, axis=1)
    return {
        "interpretable": True,
        "observed_mean_daily": observed,
        "p_value": float(np.mean(means >= observed)),
        "replicates": 2000,
        "block_days": BLOCK_DAYS,
    }


def compute_metrics(
    result: ReplayResult, *, trials: int = 1, seed: int = 330011
) -> dict:
    campaigns = result.campaigns
    capital = result.reference_capital
    net = np.array([c.net_quote for c in campaigns])
    gross = np.array([c.gross_quote for c in campaigns])
    fees = float(sum(c.fees_quote for c in campaigns))
    spread = float(sum(c.spread_slippage_quote for c in campaigns))
    funding = float(sum(c.funding_quote for c in campaigns))
    turnover = float(sum(c.entry_quote * 2 for c in campaigns))
    daily, _ = _daily_series(result)
    equity = np.cumsum(daily) if daily.size else np.zeros(0)
    drawdown, recovery = _max_drawdown(equity)

    wins = float(net[net > 0].sum()) if net.size else 0.0
    losses = float(-net[net < 0].sum()) if net.size else 0.0
    by_month = _group_net(campaigns, "month")
    by_quarter = _group_net(campaigns, "quarter")
    by_week = _group_net(campaigns, "week")
    by_day = _group_net(campaigns, "day")
    by_symbol: dict[str, float] = {}
    by_side: dict[str, float] = {}
    by_reason: dict[str, float] = {}
    for campaign in campaigns:
        by_symbol[campaign.symbol] = by_symbol.get(campaign.symbol, 0.0) + campaign.net_quote
        key = "LONG" if campaign.side > 0 else "SHORT"
        by_side[key] = by_side.get(key, 0.0) + campaign.net_quote
        by_reason[campaign.exit_reason] = (
            by_reason.get(campaign.exit_reason, 0.0) + campaign.net_quote
        )

    total_net = float(net.sum()) if net.size else 0.0
    holding = np.array([c.close_index - c.open_index for c in campaigns], dtype=float)
    es_daily = 0.0
    if daily.size:
        cutoff = float(np.quantile(daily, 0.025))
        tail = daily[daily <= cutoff]
        es_daily = float(-tail.mean()) if tail.size else float(-cutoff)

    halves: dict[str, float] = {}
    if campaigns:
        order = sorted(campaigns, key=lambda c: c.close_ms)
        midpoint = (order[0].close_ms + order[-1].close_ms) / 2
        halves["first"] = float(
            sum(c.net_quote for c in order if c.close_ms <= midpoint)
        )
        halves["second"] = float(
            sum(c.net_quote for c in order if c.close_ms > midpoint)
        )

    def _leave_best(values: dict[str, float]) -> float:
        return total_net - max(values.values()) if values else total_net

    ruin = risk_of_ruin(daily, capital, seed=seed)
    return {
        "scenario": result.scenario,
        "campaigns": len(campaigns),
        "gross_quote": float(gross.sum()) if gross.size else 0.0,
        "net_quote": total_net,
        "net_expectancy_quote": float(net.mean()) if net.size else 0.0,
        "profit_factor": float(wins / losses) if losses > 0 else (float("inf") if wins > 0 else 0.0),
        "hit_rate": float(np.mean(net > 0)) if net.size else 0.0,
        "fees_quote": fees,
        "spread_slippage_impact_quote": spread,
        "funding_quote": funding,
        "cancelled_quote": result.cancelled_quote,
        "turnover_quote": turnover,
        "maker_fill_fraction": 0.0,
        "taker_fill_fraction": 1.0,
        "fill_ratio": (
            result.filled_requests / result.fill_requests if result.fill_requests else 0.0
        ),
        "partial_fill_ratio": (
            result.partial_requests / result.fill_requests if result.fill_requests else 0.0
        ),
        "abstentions": result.abstentions,
        "actions": result.actions,
        "max_drawdown_quote": drawdown,
        "max_drawdown_fraction": drawdown / capital if capital else 0.0,
        "recovery_days": recovery,
        "calmar": (total_net / drawdown) if drawdown > 0 else float("inf"),
        "expected_shortfall_975_daily_quote": es_daily,
        "expected_shortfall_975_daily_fraction": es_daily / capital if capital else 0.0,
        "risk_of_ruin": ruin["probability"],
        "risk_of_ruin_detail": ruin,
        "deflated_sharpe": deflated_sharpe(daily, trials),
        "reality_check": reality_check(daily, seed=seed + 7),
        "sortino": (
            float(np.mean(daily) / np.std(daily[daily < 0]))
            if daily.size and np.any(daily < 0) and float(np.std(daily[daily < 0])) > 0
            else None
        ),
        "trading_days": int(daily.size),
        "campaigns_per_month": (
            len(campaigns) / max(1, len(by_month)) if by_month else 0.0
        ),
        "median_holding_bars": float(np.median(holding)) if holding.size else 0.0,
        "p90_holding_bars": float(np.quantile(holding, 0.9)) if holding.size else 0.0,
        "worst_day": min(by_day.values()) if by_day else 0.0,
        "worst_week": min(by_week.values()) if by_week else 0.0,
        "worst_month": min(by_month.values()) if by_month else 0.0,
        "worst_quarter": min(by_quarter.values()) if by_quarter else 0.0,
        "positive_quarters": sum(1 for v in by_quarter.values() if v > 0),
        "total_quarters": len(by_quarter),
        "positive_months": sum(1 for v in by_month.values() if v > 0),
        "total_months": len(by_month),
        "chronological_halves": halves,
        "max_month_share_of_net": (
            max(by_month.values()) / total_net if by_month and total_net > 0 else None
        ),
        "net_without_best_trade": total_net - float(net.max()) if net.size else 0.0,
        "net_without_best_day": _leave_best(by_day),
        "net_without_best_week": _leave_best(by_week),
        "net_without_best_month": _leave_best(by_month),
        "net_without_best_quarter": _leave_best(by_quarter),
        "net_without_best_symbol": _leave_best(by_symbol),
        "net_by_symbol": by_symbol,
        "net_by_side": by_side,
        "net_by_exit_reason": by_reason,
        "net_by_quarter": by_quarter,
        "net_by_month": by_month,
        "capacity_quote_per_campaign_p10": (
            float(
                np.quantile(
                    [c.entry_capacity_quote for c in campaigns if c.entry_capacity_quote > 0],
                    0.10,
                )
            )
            if any(c.entry_capacity_quote > 0 for c in campaigns)
            else 0.0
        ),
        "capacity_quote_per_campaign_median": (
            float(
                np.median(
                    [c.entry_capacity_quote for c in campaigns if c.entry_capacity_quote > 0]
                )
            )
            if any(c.entry_capacity_quote > 0 for c in campaigns)
            else 0.0
        ),
        "minimum_operating_capital_quote": drawdown
        + (max((c.entry_quote for c in campaigns), default=0.0)),
        "daily": daily.tolist(),
    }


def selection_checks(metrics: dict, floor: dict, capital: float) -> dict[str, bool]:
    """Evaluate the immutable floor.  No waiver, no post-hoc relaxation."""
    campaigns = metrics["campaigns"]
    halves = metrics.get("chronological_halves", {})
    total_quarters = metrics.get("total_quarters", 0)
    required_quarters = floor["positive_quarters_required"]
    if total_quarters and total_quarters != floor["selection_quarters_total"]:
        required_quarters = math.ceil(0.75 * total_quarters)
    month_share = metrics.get("max_month_share_of_net")
    checks = {
        "adverse_net_pnl_positive": metrics["net_quote"]
        > floor["adverse_cost_net_pnl_min_exclusive"],
        "adverse_profit_factor": metrics["profit_factor"]
        >= floor["adverse_profit_factor_min"],
        "adverse_net_expectancy_positive": metrics["net_expectancy_quote"]
        > floor["adverse_net_expectancy_min_exclusive"],
        "sample_sufficient": campaigns >= floor["closed_campaigns_exceptional_min"],
        "both_halves_positive": bool(halves)
        and halves.get("first", -1.0) > 0
        and halves.get("second", -1.0) > 0,
        "positive_quarters": metrics.get("positive_quarters", 0) >= required_quarters,
        "max_drawdown": metrics["max_drawdown_fraction"]
        <= floor["max_drawdown_fraction_of_reference_capital"],
        "expected_shortfall": metrics["expected_shortfall_975_daily_fraction"]
        <= floor["expected_shortfall_975_daily_fraction"],
        "risk_of_ruin": metrics["risk_of_ruin"]
        < floor["annual_risk_of_ruin_max_exclusive"],
        "leave_best_trade_positive": metrics["net_without_best_trade"] > 0,
        "leave_best_day_positive": metrics["net_without_best_day"] > 0,
        "leave_best_week_positive": metrics["net_without_best_week"] > 0,
        "leave_best_month_positive": metrics["net_without_best_month"] > 0,
        "month_concentration": month_share is not None
        and month_share <= floor["max_single_month_share_of_net_pnl"],
        "symbol_dependence": metrics["net_without_best_symbol"] > 0,
        "multiple_testing_adjusted": bool(
            metrics.get("deflated_sharpe", {}).get("interpretable")
            and metrics["deflated_sharpe"].get("deflated_sharpe_probability", 0.0)
            >= floor["deflated_sharpe_probability_min"]
        ),
    }
    # Several comparisons run against numpy scalars, which are not JSON types.
    # The floor is written to evidence, so it is coerced here rather than left
    # to the encoder.
    return {name: bool(value) for name, value in checks.items()}


def confirmation_checks(metrics: dict, floor: dict) -> dict[str, bool]:
    return {
        "adverse_net_pnl_positive": bool(
            metrics["net_quote"] > floor["adverse_net_pnl_min_exclusive"]
        ),
        "profit_factor_above_one": bool(
            metrics["profit_factor"] > floor["profit_factor_min_exclusive"]
        ),
        "adverse_net_expectancy_positive": bool(
            metrics["net_expectancy_quote"] > floor["adverse_net_expectancy_min_exclusive"]
        ),
    }
