"""Retrospective order-flow pilot on public data.

The prospective series is minutes old, so the fastest honest way to learn whether
the mechanism has any economic content is to rebuild it from data that already
exists: the collector's own durable book record, plus the venue's published
five-minute taker volumes as the signed-flow estimator.

Two properties make that estimator usable rather than convenient:

* the five-minute buckets end exactly on the quarter-hour boundaries the
  preregistration defines, so the observation window is the same window;
* the bucket is closed before the boundary, so nothing in a feature comes from
  after the decision instant.

Both are verified against the collector's own per-trade record before use, and the
pilot refuses to run when the check has not been recorded.

This module is a measurement tool.  It opens no socket: callers pass in the rows
they fetched.  It never claims profitability and its output is a table, not a
promotion.
"""

from __future__ import annotations

import json
import math
import statistics
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .contracts import Contracts, QUARTER_HOUR_SECONDS, horizon_fits_in_day

BPS = 1e-4
#: The three permitted candidate variants, frozen before evaluation.
VARIANTS = (
    ("V1", "signed aggressive-flow imbalance"),
    ("V2", "aggressive flow divided by available depth"),
    ("V3", "pressure conditioned by spread and volatility"),
)


@dataclass(frozen=True)
class FlowBucket:
    """One closed five-minute taker-volume bucket, exchange clock."""

    start_ms: int
    buy: float
    sell: float

    @property
    def end_ms(self) -> int:
        return self.start_ms + 300_000

    @property
    def imbalance(self) -> float:
        total = self.buy + self.sell
        return (self.buy - self.sell) / total if total > 0 else 0.0

    @property
    def signed(self) -> float:
        return self.buy - self.sell


@dataclass(frozen=True)
class BookState:
    """Causal book state at a boundary, from the collector's own record."""

    exchange_time_ms: int
    mid: float
    relative_spread: float
    bid_notional: float
    ask_notional: float
    volatility: float


@dataclass(frozen=True)
class PilotEvent:
    symbol: str
    boundary_ms: int
    flow: FlowBucket
    book: BookState
    entry_mid: float
    entry_spread: float
    exit_mid: float
    forward_return: float

    @property
    def utc_day(self) -> str:
        return datetime.fromtimestamp(
            self.boundary_ms / 1000.0, tz=timezone.utc
        ).strftime("%Y-%m-%d")


def score(event: PilotEvent, variant: str) -> float | None:
    """Frozen variant formulas; no fitted parameter enters any of them."""
    if variant == "V1":
        return event.flow.imbalance
    if variant == "V2":
        capacity = event.book.ask_notional if event.flow.signed >= 0 else event.book.bid_notional
        if capacity <= 0.0:
            return None
        notional = event.flow.signed * event.book.mid
        return notional / capacity
    if variant == "V3":
        if event.book.volatility <= 0.0 or event.book.relative_spread <= 0.0:
            return None
        # Pressure per unit of volatility, penalised by the spread it must cross.
        return event.flow.imbalance * (
            event.book.volatility / (event.book.volatility + event.book.relative_spread)
        )
    raise ValueError(f"unknown variant: {variant}")


@dataclass
class Ledger:
    """Round trips with conservative taker costs, both legs."""

    contracts: Contracts
    rows: list[dict] = field(default_factory=list)

    def add(self, event: PilotEvent, action: str, signal: float) -> None:
        if action == "FLAT":
            return
        contract = self.contracts.decision
        notional = contract.notional_usdt
        direction = 1.0 if action == "LONG" else -1.0
        gross = direction * event.forward_return * notional
        fees = 2.0 * notional * contract.taker_fee_per_side
        half_spread = notional * (event.entry_spread + event.book.relative_spread) / 2.0
        slippage = 2.0 * notional * contract.slippage_bps_per_side * BPS
        impact = 2.0 * notional * contract.impact_bps_per_side * BPS
        costs = fees + half_spread + slippage + impact
        self.rows.append(
            {
                "symbol": event.symbol,
                "utc_day": event.utc_day,
                "boundary_ms": event.boundary_ms,
                "action": action,
                "signal": signal,
                "forward_return": event.forward_return,
                "gross_usdt": gross,
                "fees_usdt": fees,
                "spread_usdt": half_spread,
                "slippage_usdt": slippage,
                "impact_usdt": impact,
                "cost_usdt": costs,
                "net_usdt": gross - costs,
            }
        )

    def metrics(self) -> dict:
        rows = self.rows
        if not rows:
            return {"trades": 0}
        nets = [row["net_usdt"] for row in rows]
        gains = [value for value in nets if value > 0]
        losses = [-value for value in nets if value < 0]
        equity, peak, drawdown = 0.0, 0.0, 0.0
        for value in nets:
            equity += value
            peak = max(peak, equity)
            drawdown = max(drawdown, peak - equity)
        by_symbol: dict[str, float] = {}
        by_day: dict[str, float] = {}
        for row in rows:
            by_symbol[row["symbol"]] = by_symbol.get(row["symbol"], 0.0) + row["net_usdt"]
            by_day[row["utc_day"]] = by_day.get(row["utc_day"], 0.0) + row["net_usdt"]
        net_total = sum(nets)
        best_symbol = max(by_symbol, key=lambda key: by_symbol[key])
        best_day = max(by_day, key=lambda key: by_day[key])
        notional = self.contracts.decision.notional_usdt
        return {
            "trades": len(rows),
            "long": len([row for row in rows if row["action"] == "LONG"]),
            "short": len([row for row in rows if row["action"] == "SHORT"]),
            "gross_usdt": sum(row["gross_usdt"] for row in rows),
            "fees_usdt": sum(row["fees_usdt"] for row in rows),
            "spread_usdt": sum(row["spread_usdt"] for row in rows),
            "slippage_usdt": sum(row["slippage_usdt"] for row in rows),
            "impact_usdt": sum(row["impact_usdt"] for row in rows),
            "cost_usdt": sum(row["cost_usdt"] for row in rows),
            "net_usdt": net_total,
            "profit_factor": (sum(gains) / sum(losses)) if losses else math.inf,
            "expectancy_usdt": net_total / len(rows),
            "hit_rate": len(gains) / len(rows),
            "turnover_usdt": 2.0 * notional * len(rows),
            "max_drawdown_usdt": drawdown,
            "net_by_symbol": by_symbol,
            "net_by_day": by_day,
            "net_without_best_symbol": net_total - by_symbol[best_symbol],
            "net_without_best_day": net_total - by_day[best_day],
        }


def information_coefficient(events: list[PilotEvent], variant: str) -> dict:
    """Rank-free directional check: sign agreement and mean forward return."""
    pairs = [
        (value, event.forward_return)
        for event in events
        if (value := score(event, variant)) is not None
    ]
    if len(pairs) < 8:
        return {"events": len(pairs)}
    signals = [pair[0] for pair in pairs]
    returns = [pair[1] for pair in pairs]
    mean_signal = statistics.fmean(signals)
    mean_return = statistics.fmean(returns)
    covariance = sum(
        (signal - mean_signal) * (value - mean_return)
        for signal, value in pairs
    ) / (len(pairs) - 1)
    signal_sd = statistics.stdev(signals)
    return_sd = statistics.stdev(returns)
    correlation = (
        covariance / (signal_sd * return_sd) if signal_sd > 0 and return_sd > 0 else 0.0
    )
    agreement = statistics.fmean(
        [1.0 if signal * value > 0 else 0.0 for signal, value in pairs]
    )
    t_stat = (
        correlation * math.sqrt((len(pairs) - 2) / max(1e-12, 1 - correlation**2))
        if abs(correlation) < 1
        else math.inf
    )
    return {
        "events": len(pairs),
        "correlation": correlation,
        "t_stat": t_stat,
        "sign_agreement": agreement,
        "mean_forward_return": mean_return,
    }


def evaluate(
    events: list[PilotEvent], contracts: Contracts, threshold_quantile: float = 0.7
) -> dict:
    """Economic table for the three variants, conservative taker execution.

    The entry threshold is a fixed quantile of the in-sample signal distribution
    rather than a tuned number: it fixes trade frequency instead of chasing a
    performance floor.
    """
    result: dict[str, dict] = {}
    for variant, description in VARIANTS:
        values = [
            value for event in events if (value := score(event, variant)) is not None
        ]
        if len(values) < 8:
            result[variant] = {"description": description, "events": len(values)}
            continue
        magnitudes = sorted(abs(value) for value in values)
        index = min(len(magnitudes) - 1, int(threshold_quantile * len(magnitudes)))
        threshold = magnitudes[index]
        ledger = Ledger(contracts)
        abstentions = 0
        for event in events:
            value = score(event, variant)
            if value is None:
                abstentions += 1
                continue
            if abs(value) < threshold:
                abstentions += 1
                continue
            ledger.add(event, "LONG" if value > 0 else "SHORT", value)
        metrics = ledger.metrics()
        metrics.update(
            {
                "description": description,
                "threshold": threshold,
                "threshold_quantile": threshold_quantile,
                "events": len(values),
                "abstentions": abstentions,
                "directional": information_coefficient(events, variant),
            }
        )
        result[variant] = metrics
    return result


def promotion_check(metrics: dict) -> dict:
    """The mission's promotion floors, evaluated without tuning against them."""
    trades = metrics.get("trades", 0)
    if not trades:
        return {"eligible": False, "reason": "no trades"}
    checks = {
        "net_positive": metrics["net_usdt"] > 0.0,
        "profit_factor_above_1_05": metrics["profit_factor"] > 1.05,
        "nontrivial_trades": trades >= 30,
        "not_one_symbol": metrics["net_without_best_symbol"] > 0.0,
        "not_one_day": metrics["net_without_best_day"] > 0.0,
    }
    return {"eligible": all(checks.values()), "checks": checks}


def build_events(
    symbol: str,
    boundaries: list[int],
    flow_buckets: dict[int, FlowBucket],
    book_states: dict[int, BookState],
    exit_mids: dict[int, tuple[int, float]],
    contracts: Contracts,
) -> list[PilotEvent]:
    """Assemble events, dropping any boundary whose causal inputs are incomplete."""
    events: list[PilotEvent] = []
    horizon_ms = contracts.decision.primary_horizon_seconds * 1000
    for boundary_ms in boundaries:
        boundary = datetime.fromtimestamp(boundary_ms / 1000.0, tz=timezone.utc)
        if not horizon_fits_in_day(boundary, contracts.decision.primary_horizon_seconds, contracts.decision):
            continue
        flow = flow_buckets.get(boundary_ms - 300_000)
        book = book_states.get(boundary_ms)
        exit_row = exit_mids.get(boundary_ms + horizon_ms)
        if flow is None or book is None or exit_row is None:
            continue
        if flow.buy + flow.sell <= 0.0 or book.mid <= 0.0:
            continue
        if book.relative_spread > contracts.decision.max_relative_spread:
            continue
        _exit_ms, exit_mid = exit_row
        events.append(
            PilotEvent(
                symbol=symbol,
                boundary_ms=boundary_ms,
                flow=flow,
                book=book,
                entry_mid=book.mid,
                entry_spread=book.relative_spread,
                exit_mid=exit_mid,
                forward_return=exit_mid / book.mid - 1.0,
            )
        )
    return events


def quarter_hour_range(first_ms: int, last_ms: int) -> list[int]:
    step = QUARTER_HOUR_SECONDS * 1000
    start = first_ms + (-first_ms) % step
    return list(range(start, last_ms + 1, step))


def write_report(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(payload, indent=2, sort_keys=True, default=float) + "\n").encode("utf-8"))
