"""B22 — métricas, definidas de una sola manera para todos los candidatos.

Si "profit factor" se calcula distinto en dos candidatos, la comparación no
significa nada. Este módulo es la única definición.
"""
from __future__ import annotations

from datetime import datetime, timezone

import numpy as np

BARS_PER_DAY = 96


def _drawdown(curve: np.ndarray) -> float:
    if curve.size == 0:
        return 0.0
    peak = np.maximum.accumulate(curve)
    return float(np.max((peak - curve) / np.maximum(peak, 1e-9)))


def compute_metrics(result, panel, *, initial_equity: float,
                    excluded_month: str | None = None) -> dict:
    """Métricas completas de una corrida, sin promover por ninguna sola."""
    trades = list(result.trades)
    if excluded_month:
        trades = [
            t for t in trades
            if _month_of(panel, t.exit_index) != excluded_month]
    nets = np.asarray([t.net_usdt for t in trades], dtype=np.float64)
    wins = nets[nets > 0]
    losses = nets[nets < 0]
    curve = result.equity_curve
    net_total = float(nets.sum()) if nets.size else 0.0
    drawdown = _drawdown(curve) if curve.size else 0.0
    # Calmar sobre el periodo evaluado, anualizado por dias reales.
    days = max(curve.size / BARS_PER_DAY, 1e-9)
    annual_return = (net_total / max(initial_equity, 1e-9)) * (365.0 / days)
    calmar = annual_return / max(drawdown, 1e-6) if drawdown > 0 else (
        annual_return / 1e-6 if annual_return > 0 else 0.0)

    if curve.size > 1:
        bar_returns = np.diff(curve) / np.maximum(curve[:-1], 1e-9)
        sigma = float(np.std(bar_returns))
        sharpe = (
            float(np.mean(bar_returns)) / sigma * np.sqrt(365 * BARS_PER_DAY)
            if sigma > 0 else 0.0)
        downside = bar_returns[bar_returns < 0]
        downside_deviation = float(np.std(downside)) if downside.size else 0.0
        tail = np.sort(bar_returns)[:max(1, int(0.025 * bar_returns.size))]
        expected_shortfall = float(-np.mean(tail)) if tail.size else 0.0
    else:
        sharpe = downside_deviation = expected_shortfall = 0.0

    durations = np.asarray(
        [t.duration_bars for t in trades], dtype=np.float64) / 4.0
    by_symbol: dict[str, float] = {}
    for trade in trades:
        by_symbol[trade.symbol] = by_symbol.get(trade.symbol, 0.0) + trade.net_usdt
    positive = np.asarray([v for v in by_symbol.values() if v > 0])
    hhi = (
        float((positive / positive.sum()) ** 2 @ np.ones(positive.size))
        if positive.size and positive.sum() > 0 else 0.0)
    long_net = float(sum(t.net_usdt for t in trades if t.side > 0))
    short_net = float(sum(t.net_usdt for t in trades if t.side < 0))
    active_days = len({t.entry_index // BARS_PER_DAY for t in trades})

    return {
        "net_pnl_usdt": net_total,
        "calmar": float(calmar),
        "expectancy_usdt": float(nets.mean()) if nets.size else 0.0,
        "profit_factor": (
            float(wins.sum() / abs(losses.sum())) if losses.size and
            losses.sum() != 0 else (float("inf") if wins.size else 0.0)),
        "maximum_drawdown_fraction": drawdown,
        "sharpe_informative": sharpe,
        "downside_deviation": downside_deviation,
        "expected_shortfall_fraction": expected_shortfall,
        "turnover_notional": float(
            sum(abs(t.quantity * t.entry_price) for t in trades)),
        "fees_usdt": float(sum(t.fees_usdt for t in trades)),
        "funding_usdt": float(sum(t.funding_usdt for t in trades)),
        "slippage_usdt": float(sum(t.slippage_usdt for t in trades)),
        "round_trips": len(trades),
        "active_days": active_days,
        "median_duration_hours": (
            float(np.median(durations)) if durations.size else 0.0),
        "mean_duration_hours": (
            float(durations.mean()) if durations.size else 0.0),
        "win_rate": float(wins.size / nets.size) if nets.size else 0.0,
        "average_win_usdt": float(wins.mean()) if wins.size else 0.0,
        "average_loss_usdt": float(losses.mean()) if losses.size else 0.0,
        "payoff_ratio": (
            float(wins.mean() / abs(losses.mean()))
            if wins.size and losses.size and losses.mean() != 0 else 0.0),
        "mean_mae_fraction": float(
            np.mean([t.mae_fraction for t in trades])) if trades else 0.0,
        "mean_mfe_fraction": float(
            np.mean([t.mfe_fraction for t in trades])) if trades else 0.0,
        "long_net_pnl_usdt": long_net,
        "short_net_pnl_usdt": short_net,
        "long_round_trips": sum(1 for t in trades if t.side > 0),
        "short_round_trips": sum(1 for t in trades if t.side < 0),
        "symbol_concentration_hhi": hhi,
        "net_by_symbol": by_symbol,
        "exit_reason_counts": _counts(t.exit_reason for t in trades),
        "entry_reason_counts": _counts(t.entry_reason for t in trades),
        "decisions": result.decisions,
        "abstentions": result.abstentions,
        "abstention_share": (
            float(result.abstentions / result.decisions)
            if result.decisions else 0.0),
        "rejected": dict(result.rejected),
        "evaluated_bars": int(curve.size),
        "evaluated_days": float(curve.size / BARS_PER_DAY),
    }


def _counts(values) -> dict:
    out: dict[str, int] = {}
    for value in values:
        out[str(value)] = out.get(str(value), 0) + 1
    return out


def _month_of(panel, bar_index: int) -> str:
    stamp = int(panel.opens[min(bar_index, panel.bars - 1)])
    return datetime.fromtimestamp(
        stamp / 1000, timezone.utc).strftime("%Y-%m")


def fold_metrics(result, panel, folds, *, initial_equity: float) -> dict:
    """P&L por fold, para medir consistencia y no un total afortunado."""
    per_fold = {}
    for fold in folds:
        nets = [
            t.net_usdt for t in result.trades
            if fold.evaluation_start <= t.entry_index < fold.evaluation_end]
        per_fold[fold.index] = {
            "net_pnl_usdt": float(sum(nets)),
            "round_trips": len(nets),
        }
    positive = sum(1 for v in per_fold.values() if v["net_pnl_usdt"] > 0)
    return {
        "per_fold": per_fold,
        "fold_positive_share": (
            float(positive / len(folds)) if folds else 0.0),
        "folds": len(folds),
    }


def monthly_net(result, panel) -> dict:
    out: dict[str, float] = {}
    for trade in result.trades:
        month = _month_of(panel, trade.exit_index)
        out[month] = out.get(month, 0.0) + trade.net_usdt
    return out
