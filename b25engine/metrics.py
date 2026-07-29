"""Economic metric battery and concentration analysis."""
from __future__ import annotations

from collections import defaultdict

import numpy as np

from .clock import DAY_MS, HOUR_MS
from .regime import REGIME_NAMES
from .replay import ReplayResult

TRADING_DAYS_PER_YEAR = 365.25


def _stamp(opens: np.ndarray, index: int) -> np.datetime64:
    return np.datetime64(int(opens[index]), "ms")


def _period(opens: np.ndarray, index: int, kind: str) -> str:
    value = _stamp(opens, index)
    text = str(value)
    if kind == "year":
        return text[:4]
    if kind == "month":
        return text[:7]
    if kind == "day":
        return text[:10]
    if kind == "hour":
        return text[11:13]
    if kind == "quarter":
        year = int(text[:4])
        month = int(text[5:7])
        return f"{year}-Q{(month - 1) // 3 + 1}"
    if kind == "week":
        year, week, _ = value.astype("datetime64[D]").item().isocalendar()
        return f"{year}-W{week:02d}"
    raise ValueError(kind)


def maximum_drawdown(equity: np.ndarray) -> tuple[float, int]:
    if equity.size == 0:
        return 0.0, 0
    peaks = np.maximum.accumulate(equity)
    drawdown = (peaks - equity) / np.maximum(peaks, 1e-12)
    worst = float(np.max(drawdown))
    under = drawdown > 1e-12
    longest = current = 0
    for flag in under:
        current = current + 1 if flag else 0
        longest = max(longest, current)
    return worst, longest


def profit_factor(values: np.ndarray) -> float:
    wins = float(values[values > 0].sum())
    losses = float(abs(values[values < 0].sum()))
    if losses <= 0.0:
        return float("inf") if wins > 0 else 0.0
    return wins / losses


def concentration(table: dict[str, float]) -> dict:
    absolute = {key: abs(value) for key, value in table.items()}
    total = sum(absolute.values())
    if total <= 0:
        return {"largest_absolute_share": 0.0, "hhi": 0.0, "largest_key": None}
    shares = {key: value / total for key, value in absolute.items()}
    largest = max(shares, key=shares.get)
    return {
        "largest_absolute_share": float(shares[largest]),
        "hhi": float(sum(value * value for value in shares.values())),
        "largest_key": largest,
    }


def net_excluding(table: dict[str, float], total: float, key: str | None) -> float:
    if key is None:
        return total
    return float(total - table.get(key, 0.0))


def compute_metrics(
    result: ReplayResult,
    panel,
    context,
    *,
    initial_equity: float,
    folds,
) -> dict:
    opens = panel.opens
    trades = result.trades
    net = np.array([trade.net_usdt for trade in trades], dtype=np.float64)
    gross = np.array([trade.gross_usdt for trade in trades], dtype=np.float64)
    fees = np.array([trade.fees_usdt for trade in trades], dtype=np.float64)
    execution = np.array([trade.execution_usdt for trade in trades], dtype=np.float64)
    funding = np.array([trade.funding_usdt for trade in trades], dtype=np.float64)

    by_symbol: dict[str, float] = defaultdict(float)
    by_year: dict[str, float] = defaultdict(float)
    by_quarter: dict[str, float] = defaultdict(float)
    by_month: dict[str, float] = defaultdict(float)
    by_week: dict[str, float] = defaultdict(float)
    by_day: dict[str, float] = defaultdict(float)
    by_hour: dict[str, float] = defaultdict(float)
    by_side: dict[str, float] = defaultdict(float)
    by_regime: dict[str, float] = defaultdict(float)
    by_exit: dict[str, int] = defaultdict(int)
    by_fold: dict[int, float] = {fold.index: 0.0 for fold in folds}
    trades_by_fold: dict[int, int] = {fold.index: 0 for fold in folds}
    by_direction_count: dict[str, int] = defaultdict(int)
    by_price_source: dict[str, int] = defaultdict(int)
    active_days: set[str] = set()

    regime_codes = context_regime_codes(context)

    for trade in trades:
        direction = "LONG" if trade.side > 0 else "SHORT"
        by_symbol[trade.symbol] += trade.net_usdt
        by_year[_period(opens, trade.exit_index, "year")] += trade.net_usdt
        by_quarter[_period(opens, trade.exit_index, "quarter")] += trade.net_usdt
        by_month[_period(opens, trade.exit_index, "month")] += trade.net_usdt
        by_week[_period(opens, trade.exit_index, "week")] += trade.net_usdt
        by_day[_period(opens, trade.exit_index, "day")] += trade.net_usdt
        by_hour[_period(opens, trade.entry_index, "hour")] += trade.net_usdt
        by_side[direction] += trade.net_usdt
        by_direction_count[direction] += 1
        code = (
            int(regime_codes[trade.signal_index, trade.column])
            if regime_codes is not None
            else 0
        )
        by_regime[REGIME_NAMES.get(code, "UNKNOWN")] += trade.net_usdt
        by_exit[trade.exit_reason] += 1
        by_price_source[trade.exit_price_source] += 1
        by_fold[trade.fold] += trade.net_usdt
        trades_by_fold[trade.fold] += 1
        active_days.add(_period(opens, trade.entry_index, "day"))

    daily = np.array(list(by_day.values()), dtype=np.float64)
    negative = np.sort(daily[daily < 0]) if daily.size else np.array([])
    tail = max(1, int(np.ceil(daily.size * 0.05))) if daily.size else 1
    expected_shortfall = float(-negative[:tail].mean()) if negative.size else 0.0
    conditional_var = (
        float(-np.mean(daily[daily <= np.quantile(daily, 0.05)]))
        if daily.size > 20
        else 0.0
    )

    worst_drawdown, drawdown_bars = maximum_drawdown(result.equity_curve)
    span_ms = (
        int(opens[result.bar_index[-1]]) - int(opens[result.bar_index[0]])
        if result.bar_index.size > 1
        else 0
    )
    years = span_ms / (TRADING_DAYS_PER_YEAR * DAY_MS) if span_ms else 0.0
    total_net = float(net.sum()) if net.size else 0.0
    annual_return = total_net / initial_equity / years if years > 0 else 0.0
    notional = float(sum(trade.entry_notional for trade in trades))

    daily_returns = daily / initial_equity if daily.size else np.array([])
    sharpe = (
        float(
            daily_returns.mean()
            / max(daily_returns.std(ddof=1), 1e-18)
            * np.sqrt(TRADING_DAYS_PER_YEAR)
        )
        if daily_returns.size > 2
        else 0.0
    )

    fold_values = np.array(list(by_fold.values()), dtype=np.float64)
    wins = net[net > 0]
    losses = net[net < 0]

    metrics = {
        "candidate_id": result.candidate_id,
        "scenario": result.scenario,
        "mode": result.mode,
        "gross_pnl_usdt": float(gross.sum()) if gross.size else 0.0,
        "net_pnl_usdt": total_net,
        "fees_usdt": float(fees.sum()) if fees.size else 0.0,
        "execution_cost_usdt": float(execution.sum()) if execution.size else 0.0,
        "funding_usdt": float(funding.sum()) if funding.size else 0.0,
        "total_cost_usdt": float(
            (fees.sum() + execution.sum() + funding.sum()) if fees.size else 0.0
        ),
        "expectancy_usdt": float(net.mean()) if net.size else 0.0,
        "expectancy_bps_of_notional": (
            float(net.sum() / notional * 10_000.0) if notional > 0 else 0.0
        ),
        "gross_bps_of_notional": (
            float(gross.sum() / notional * 10_000.0) if notional > 0 else 0.0
        ),
        "cost_bps_of_notional": (
            float((fees.sum() + execution.sum() + funding.sum()) / notional * 10_000.0)
            if notional > 0
            else 0.0
        ),
        "profit_factor": profit_factor(net),
        "hit_rate": float(np.mean(net > 0)) if net.size else 0.0,
        "payoff_ratio": (
            float(wins.mean() / abs(losses.mean()))
            if wins.size and losses.size
            else 0.0
        ),
        "sharpe_daily_annualised": sharpe,
        "calmar": float(annual_return / worst_drawdown) if worst_drawdown > 0 else 0.0,
        "annualised_return_on_initial_equity": float(annual_return),
        "maximum_drawdown_fraction": worst_drawdown,
        "maximum_drawdown_duration_bars": drawdown_bars,
        "expected_shortfall_5pct_daily_usdt": expected_shortfall,
        "conditional_value_at_risk_5pct_daily_usdt": conditional_var,
        "turnover_equity_units": float(2.0 * notional / initial_equity),
        "round_trips": len(trades),
        "active_days": len(active_days),
        "mean_duration_hours": (
            float(np.mean([trade.age_ms for trade in trades]) / HOUR_MS)
            if trades
            else 0.0
        ),
        "median_duration_hours": (
            float(np.median([trade.age_ms for trade in trades]) / HOUR_MS)
            if trades
            else 0.0
        ),
        "maximum_duration_hours": (
            float(max(trade.age_ms for trade in trades) / HOUR_MS) if trades else 0.0
        ),
        "mean_mae_fraction": (
            float(np.mean([trade.mae_fraction for trade in trades])) if trades else 0.0
        ),
        "mean_mfe_fraction": (
            float(np.mean([trade.mfe_fraction for trade in trades])) if trades else 0.0
        ),
        "mean_entry_participation": (
            float(np.mean([trade.entry_participation for trade in trades]))
            if trades
            else 0.0
        ),
        "maximum_entry_participation": (
            float(max(trade.entry_participation for trade in trades)) if trades else 0.0
        ),
        "decisions": result.decisions,
        "abstentions": result.abstentions,
        "abstention_share": (
            float(result.abstentions / result.decisions) if result.decisions else 0.0
        ),
        "rejected": dict(sorted(result.rejected.items())),
        "diagnostics": result.diagnostics,
        "net_by_symbol": dict(sorted(by_symbol.items())),
        "net_by_year": dict(sorted(by_year.items())),
        "net_by_quarter": dict(sorted(by_quarter.items())),
        "net_by_month": dict(sorted(by_month.items())),
        "net_by_iso_week": dict(sorted(by_week.items())),
        "week_concentration": concentration(by_week),
        "net_by_entry_hour_utc": dict(sorted(by_hour.items())),
        "net_by_side": dict(sorted(by_side.items())),
        "trade_count_by_side": dict(sorted(by_direction_count.items())),
        "net_by_regime": dict(sorted(by_regime.items())),
        "exit_reasons": dict(sorted(by_exit.items())),
        "exit_price_sources": dict(sorted(by_price_source.items())),
        "net_by_fold": {str(key): float(value) for key, value in sorted(by_fold.items())},
        "trades_by_fold": {
            str(key): int(value) for key, value in sorted(trades_by_fold.items())
        },
        "positive_fold_share": (
            float(np.mean(fold_values > 0)) if fold_values.size else 0.0
        ),
        "median_fold_net_usdt": (
            float(np.median(fold_values)) if fold_values.size else 0.0
        ),
        "symbol_concentration": concentration(by_symbol),
        "month_concentration": concentration(by_month),
        "year_concentration": concentration(by_year),
        "net_without_best_symbol": net_excluding(
            by_symbol, total_net, concentration(by_symbol)["largest_key"]
        ),
        "net_without_best_month": net_excluding(
            by_month, total_net, concentration(by_month)["largest_key"]
        ),
        "net_without_best_year": net_excluding(
            by_year, total_net, concentration(by_year)["largest_key"]
        ),
        "hard_cap_exit_share": (
            float(
                sum(
                    count
                    for reason, count in by_exit.items()
                    if reason.startswith("HARD_CAP")
                )
                / len(trades)
            )
            if trades
            else 0.0
        ),
        "minimum_direction_share": (
            float(min(by_direction_count.values()) / len(trades))
            if trades and by_direction_count
            else 0.0
        ),
        "daily_net_usdt": {key: float(value) for key, value in sorted(by_day.items())},
    }
    return metrics


def context_regime_codes(context) -> np.ndarray | None:
    return getattr(context, "regime_codes", None)


def monthly_matrix(metric_rows: dict[str, dict]) -> tuple[np.ndarray, list[str]]:
    """Align per-trial monthly net PnL into the (time, trials) matrix CSCV needs."""
    names = sorted(metric_rows)
    months = sorted(
        {
            month
            for name in names
            for month in metric_rows[name]["net_by_month"]
        }
    )
    matrix = np.zeros((len(months), len(names)), dtype=np.float64)
    for column, name in enumerate(names):
        table = metric_rows[name]["net_by_month"]
        for row, month in enumerate(months):
            matrix[row, column] = float(table.get(month, 0.0))
    return matrix, names


def daily_matrix(metric_rows: dict[str, dict]) -> tuple[np.ndarray, list[str]]:
    names = sorted(metric_rows)
    days = sorted(
        {day for name in names for day in metric_rows[name]["daily_net_usdt"]}
    )
    matrix = np.zeros((len(days), len(names)), dtype=np.float64)
    for column, name in enumerate(names):
        table = metric_rows[name]["daily_net_usdt"]
        for row, day in enumerate(days):
            matrix[row, column] = float(table.get(day, 0.0))
    return matrix, names
