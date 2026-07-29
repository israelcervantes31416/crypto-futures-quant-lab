"""Independent economic metrics and concentration analysis for B24."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone

import numpy as np

from .forecast import Fold
from .panel import Panel
from .replay import ReplayResult


def _period(panel: Panel, index: int, fmt: str) -> str:
    return datetime.fromtimestamp(
        int(panel.opens[index]) / 1000, timezone.utc
    ).strftime(fmt)


def _maximum_drawdown(equity: np.ndarray) -> float:
    if equity.size == 0:
        return 0.0
    peaks = np.maximum.accumulate(equity)
    return float(np.max((peaks - equity) / np.maximum(peaks, 1e-12)))


def _profit_factor(values: np.ndarray) -> float:
    wins = values[values > 0].sum()
    losses = values[values < 0].sum()
    if losses == 0:
        return float("inf") if wins > 0 else 0.0
    return float(wins / abs(losses))


def _concentration(table: dict[str, float]) -> dict:
    absolute = {key: abs(value) for key, value in table.items()}
    total = sum(absolute.values())
    if total <= 0:
        return {
            "largest_absolute_share": 0.0,
            "hhi_absolute": 0.0,
            "largest_key": None,
        }
    shares = {key: value / total for key, value in absolute.items()}
    largest = max(shares, key=shares.get)
    return {
        "largest_absolute_share": float(shares[largest]),
        "hhi_absolute": float(sum(value * value for value in shares.values())),
        "largest_key": largest,
    }


def _quarter(panel: Panel, index: int) -> str:
    timestamp = datetime.fromtimestamp(
        int(panel.opens[index]) / 1000, timezone.utc
    )
    return f"{timestamp.year}-Q{(timestamp.month - 1) // 3 + 1}"


def _causal_buckets(panel: Panel, symbol: str, index: int) -> tuple[str, ...]:
    column = panel.symbols.index(symbol)
    close = panel.field("close")[:, column]
    quote = panel.field("quote_volume")[:, column]
    funding = panel.field("funding_applied")[:, column]
    start_7d = max(0, index - 7 * 96)
    start_30d = max(0, index - 30 * 96)
    local_close = close[start_7d:index + 1]
    with np.errstate(divide="ignore", invalid="ignore"):
        returns = np.diff(np.log(local_close))
    volatility = float(np.nanstd(returns) * np.sqrt(96 * 365.25))
    if not np.isfinite(volatility):
        volatility_bucket = "UNKNOWN"
    elif volatility < 0.60:
        volatility_bucket = "LOW"
    elif volatility <= 1.20:
        volatility_bucket = "MEDIUM"
    else:
        volatility_bucket = "HIGH"
    local_quote = quote[start_30d:index]
    reference_quote = float(np.nanmedian(local_quote))
    current_quote = float(quote[index])
    ratio = (
        current_quote / reference_quote
        if np.isfinite(reference_quote) and reference_quote > 0
        else np.nan
    )
    if not np.isfinite(ratio):
        liquidity_bucket = "UNKNOWN"
    elif ratio < 0.50:
        liquidity_bucket = "LOW"
    elif ratio <= 2.0:
        liquidity_bucket = "NORMAL"
    else:
        liquidity_bucket = "HIGH"
    funding_mean = float(np.nanmean(funding[start_7d:index + 1]))
    if not np.isfinite(funding_mean):
        funding_bucket = "UNKNOWN"
    elif funding_mean > 1e-6:
        funding_bucket = "POSITIVE"
    elif funding_mean < -1e-6:
        funding_bucket = "NEGATIVE"
    else:
        funding_bucket = "NEUTRAL"
    controls = [
        panel.symbols.index(name)
        for name in ("BTCUSDT", "ETHUSDT")
        if name in panel.symbols
    ]
    if controls and index - start_30d >= 4:
        start_values = panel.field("close")[start_30d, controls]
        end_values = panel.field("close")[index, controls]
        with np.errstate(divide="ignore", invalid="ignore"):
            common_return = float(np.nanmean(end_values / start_values - 1.0))
    else:
        common_return = np.nan
    if not np.isfinite(common_return):
        regime = "UNKNOWN"
    elif common_return > 0.10:
        regime = "BULL"
    elif common_return < -0.10:
        regime = "BEAR"
    else:
        regime = "LATERAL"
    return regime, volatility_bucket, liquidity_bucket, funding_bucket


def compute_metrics(
    result: ReplayResult,
    panel: Panel,
    folds: tuple[Fold, ...],
    *,
    initial_equity: float = 5_000.0,
) -> dict:
    trades = result.trades
    net = np.asarray([trade.net_usdt for trade in trades], dtype=np.float64)
    gross = np.asarray(
        [trade.gross_usdt for trade in trades], dtype=np.float64
    )
    fees = np.asarray([trade.fees_usdt for trade in trades], dtype=np.float64)
    slippage = np.asarray(
        [trade.slippage_usdt for trade in trades], dtype=np.float64
    )
    funding = np.asarray(
        [trade.funding_usdt for trade in trades], dtype=np.float64
    )
    by_symbol = defaultdict(float)
    by_month = defaultdict(float)
    by_quarter = defaultdict(float)
    by_week = defaultdict(float)
    by_hour = defaultdict(float)
    by_year = defaultdict(float)
    by_side = defaultdict(float)
    by_regime = defaultdict(float)
    by_volatility = defaultdict(float)
    by_liquidity = defaultdict(float)
    by_funding = defaultdict(float)
    side_counts = defaultdict(int)
    by_fold = {fold.index: 0.0 for fold in folds}
    by_exit = defaultdict(int)
    active_days = set()
    for trade in trades:
        by_symbol[trade.symbol] += trade.net_usdt
        by_month[_period(panel, trade.exit_index, "%Y-%m")] += trade.net_usdt
        by_quarter[_quarter(panel, trade.exit_index)] += trade.net_usdt
        by_week[_period(panel, trade.exit_index, "%G-W%V")] += trade.net_usdt
        by_hour[_period(panel, trade.entry_index, "%H")] += trade.net_usdt
        by_year[_period(panel, trade.exit_index, "%Y")] += trade.net_usdt
        by_side["LONG" if trade.side > 0 else "SHORT"] += trade.net_usdt
        regime, volatility, liquidity, funding_bucket = _causal_buckets(
            panel, trade.symbol, trade.entry_index
        )
        by_regime[regime] += trade.net_usdt
        by_volatility[volatility] += trade.net_usdt
        by_liquidity[liquidity] += trade.net_usdt
        by_funding[funding_bucket] += trade.net_usdt
        side_counts["LONG" if trade.side > 0 else "SHORT"] += 1
        by_fold[trade.fold] += trade.net_usdt
        by_exit[trade.exit_reason] += 1
        active_days.add(_period(panel, trade.entry_index, "%Y-%m-%d"))
    daily = defaultdict(float)
    for trade in trades:
        daily[_period(panel, trade.exit_index, "%Y-%m-%d")] += trade.net_usdt
    daily_values = np.asarray(list(daily.values()), dtype=np.float64)
    negative_daily = np.sort(daily_values[daily_values < 0])
    tail_count = max(1, int(np.ceil(daily_values.size * 0.05)))
    expected_shortfall = (
        float(-np.mean(negative_daily[:tail_count]))
        if negative_daily.size else 0.0
    )
    max_drawdown = _maximum_drawdown(result.equity_curve)
    years = (
        (panel.opens[result.bar_index[-1]] - panel.opens[result.bar_index[0]])
        / (365.25 * 86_400_000)
        if result.bar_index.size > 1 else 0.0
    )
    annual_return = (
        float(net.sum() / initial_equity / years) if years > 0 else 0.0
    )
    notional = sum(trade.notional for trade in trades)
    fold_values = np.asarray(list(by_fold.values()), dtype=np.float64)
    metrics = {
        "candidate_id": result.candidate_id,
        "cost_scenario": result.cost_scenario,
        "gross_pnl_usdt": float(gross.sum()) if gross.size else 0.0,
        "net_pnl_usdt": float(net.sum()) if net.size else 0.0,
        "fees_usdt": float(fees.sum()) if fees.size else 0.0,
        "slippage_usdt": float(slippage.sum()) if slippage.size else 0.0,
        "funding_usdt": float(funding.sum()) if funding.size else 0.0,
        "expectancy_usdt": float(net.mean()) if net.size else 0.0,
        "profit_factor": _profit_factor(net),
        "calmar": (
            float(annual_return / max_drawdown) if max_drawdown > 0 else 0.0
        ),
        "maximum_drawdown_fraction": max_drawdown,
        "expected_shortfall_5pct_daily_usdt": expected_shortfall,
        "turnover_equity_units": float(2.0 * notional / initial_equity),
        "round_trips": len(trades),
        "active_days": len(active_days),
        "mean_duration_bars": (
            float(np.mean([trade.duration_bars for trade in trades]))
            if trades else 0.0
        ),
        "median_duration_bars": (
            float(np.median([trade.duration_bars for trade in trades]))
            if trades else 0.0
        ),
        "mean_mae_fraction": (
            float(np.mean([trade.mae_fraction for trade in trades]))
            if trades else 0.0
        ),
        "mean_mfe_fraction": (
            float(np.mean([trade.mfe_fraction for trade in trades]))
            if trades else 0.0
        ),
        "decisions": result.decisions,
        "abstentions": result.abstentions,
        "rejected": result.rejected,
        "net_by_symbol": dict(sorted(by_symbol.items())),
        "net_by_month": dict(sorted(by_month.items())),
        "net_by_quarter": dict(sorted(by_quarter.items())),
        "net_by_week": dict(sorted(by_week.items())),
        "net_by_entry_hour_utc": dict(sorted(by_hour.items())),
        "net_by_year": dict(sorted(by_year.items())),
        "net_by_side": dict(sorted(by_side.items())),
        "net_by_market_regime": dict(sorted(by_regime.items())),
        "net_by_volatility_bucket": dict(sorted(by_volatility.items())),
        "net_by_liquidity_bucket": dict(sorted(by_liquidity.items())),
        "net_by_funding_bucket": dict(sorted(by_funding.items())),
        "trade_count_by_side": dict(sorted(side_counts.items())),
        "net_by_fold": dict(sorted(by_fold.items())),
        "positive_fold_share": (
            float(np.mean(fold_values > 0)) if fold_values.size else 0.0
        ),
        "median_fold_net_usdt": (
            float(np.median(fold_values)) if fold_values.size else 0.0
        ),
        "symbol_concentration": _concentration(by_symbol),
        "month_concentration": _concentration(by_month),
        "year_concentration": _concentration(by_year),
        "exit_reasons": dict(sorted(by_exit.items())),
        "accounting_error_max": result.accounting_error_max,
        "ledger_reconciled": result.accounting_error_max <= 1e-9,
    }
    return metrics


def independent_pbo(candidate_metrics: dict[str, dict]) -> dict:
    names = sorted(candidate_metrics)
    if len(names) < 2:
        return {
            "method": "LEAVE_ONE_FOLD_OUT_SELECTION_RANK",
            "probability_of_backtest_overfitting_proxy": 1.0,
            "trials": [],
            "limitation": "fewer than two registered variants",
        }
    folds = sorted(next(iter(candidate_metrics.values()))["net_by_fold"])
    trials = []
    for held_out in folds:
        train_net = {
            name: sum(
                value
                for fold, value in candidate_metrics[name][
                    "net_by_fold"
                ].items()
                if int(fold) != int(held_out)
            )
            for name in names
        }
        selected = max(names, key=lambda name: train_net[name])
        held = {
            name: float(candidate_metrics[name]["net_by_fold"][held_out])
            for name in names
        }
        median = float(np.median(list(held.values())))
        below = held[selected] <= median
        trials.append({
            "held_out_fold": int(held_out),
            "selected": selected,
            "selected_train_net": float(train_net[selected]),
            "selected_held_out_net": held[selected],
            "held_out_median": median,
            "below_or_equal_median": bool(below),
        })
    return {
        "method": "LEAVE_ONE_FOLD_OUT_SELECTION_RANK",
        "probability_of_backtest_overfitting_proxy": float(np.mean([
            row["below_or_equal_median"] for row in trials
        ])),
        "trials": trials,
    }
