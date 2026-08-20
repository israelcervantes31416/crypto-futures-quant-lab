"""Cheap DEVELOPMENT screening over the B33 configuration space.

Screening ranks configurations; it never produces the economic claim.  It fills
at a posterior bar open, charges the full adverse round trip and the exact
settled funding of the holding window, and closes on state invalidation, state
flip or the holding cap.

Deliberate approximations, all resolved by the exact replay before any candidate
can reach SELECTION:

* the catastrophic stop is not applied intrabar, so screening is optimistic for
  configurations that would have been stopped out;
* market impact and capacity are ignored because screening uses a nominal unit;
* campaigns are independent rather than competing for one shared book;
* a flip ends the campaign instead of opening the mirrored side, so screening
  under-counts both the turnover and the opportunity of a ``REVERSE``.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .costs import CostScenario
from .engine import PolicyParams, build_signals
from .features import FeatureSet

BPS = 1e-4


def next_true_index(flags: np.ndarray) -> np.ndarray:
    """``out[i]`` is the smallest ``j >= i`` with ``flags[j]`` true, else ``n``."""
    n = flags.size
    idx = np.where(flags, np.arange(n), n)
    return np.minimum.accumulate(idx[::-1])[::-1]


@dataclass(frozen=True)
class ScreenInput:
    symbol: str
    open_: np.ndarray
    grid: np.ndarray
    tradable: np.ndarray
    funding_cumsum: np.ndarray
    mask: np.ndarray
    #: Exclusive upper bound of the split window.  Screening runs on the full
    #: panel so that warmup history is available, which makes it possible for a
    #: campaign opened near the boundary to exit inside the next split.  Every
    #: index a campaign touches is clamped below this bound instead.
    limit: int

    @classmethod
    def build(cls, fs: FeatureSet, mask: np.ndarray) -> "ScreenInput":
        funding = np.nan_to_num(fs.get("funding_charged"), nan=0.0)
        inside = np.flatnonzero(mask)
        limit = int(inside[-1]) + 1 if inside.size else 0
        return cls(
            symbol=fs.symbol,
            open_=fs.open_,
            grid=fs.grid,
            tradable=fs.tradable,
            funding_cumsum=np.concatenate(([0.0], np.cumsum(funding))),
            mask=mask,
            limit=limit,
        )


def screen_symbol(
    data: ScreenInput,
    fs: FeatureSet,
    params: PolicyParams,
    scenario: CostScenario,
) -> dict:
    signals = build_signals(fs, params)
    n = min(data.open_.size, data.limit)
    if n <= 1:
        return {"count": 0}
    entry = signals.entry & data.mask
    candidates = np.flatnonzero(entry)
    if candidates.size == 0:
        return {"count": 0}

    next_inactive = next_true_index(~signals.active)
    next_flip = next_true_index(signals.flip)
    latency = scenario.latency_bars

    fills: list[int] = []
    exits: list[int] = []
    cursor = -1
    for index in candidates:
        index = int(index)
        if index <= cursor or index >= n:
            continue
        fill = index + latency
        if fill >= n or not data.tradable[fill]:
            continue
        horizon_cap = min(index + params.max_hold_bars, n - 1)
        exit_signal = int(next_inactive[min(fill, n - 1)])
        if params.exit_on_state_flip:
            exit_signal = min(exit_signal, int(next_flip[min(fill, n - 1)]))
        exit_index = int(min(max(exit_signal, fill + 1), horizon_cap))
        exit_fill = min(exit_index + latency, n - 1)
        if exit_fill <= fill or not data.tradable[exit_fill]:
            continue
        fills.append(fill)
        exits.append(exit_fill)
        cursor = exit_fill

    if not fills:
        return {"count": 0}

    fill_idx = np.asarray(fills, dtype=np.int64)
    exit_idx = np.asarray(exits, dtype=np.int64)
    entry_price = data.open_[fill_idx]
    exit_price = data.open_[exit_idx]
    gross = params.side * (exit_price / entry_price - 1.0)
    funding_paid = (
        data.funding_cumsum[exit_idx] - data.funding_cumsum[fill_idx]
    ) * params.side
    net = gross - scenario.round_trip_bps * BPS - funding_paid
    return {
        "count": int(fill_idx.size),
        "gross": gross,
        "net": net,
        "funding": funding_paid,
        "entry_ms": data.grid[fill_idx],
        "hold_bars": (exit_idx - fill_idx).astype(float),
        "symbol": data.symbol,
    }


class TrialAccumulator:
    """Streaming screening statistics.

    Screening must fold one symbol at a time because the machine cannot hold the
    whole universe of feature matrices at once.  Everything the ranking needs is
    an additive statistic plus two small dictionaries, so nothing is lost by
    never materialising the pooled campaign array.
    """

    __slots__ = (
        "unit_quote",
        "midpoint_ms",
        "count",
        "gross_sum",
        "net_sum",
        "funding_sum",
        "hold_sum",
        "wins",
        "losses",
        "positive",
        "first_half",
        "second_half",
        "per_symbol",
        "per_day",
        "per_quarter",
        "best_campaign",
    )

    def __init__(self, unit_quote: float, midpoint_ms: int) -> None:
        self.unit_quote = unit_quote
        self.midpoint_ms = midpoint_ms
        self.count = 0
        self.gross_sum = 0.0
        self.net_sum = 0.0
        self.funding_sum = 0.0
        self.hold_sum = 0.0
        self.wins = 0.0
        self.losses = 0.0
        self.positive = 0
        self.first_half = 0.0
        self.second_half = 0.0
        self.per_symbol: dict[str, float] = {}
        self.per_day: dict[int, float] = {}
        self.per_quarter: dict[str, float] = {}
        self.best_campaign = 0.0

    def add(self, result: dict) -> None:
        if not result.get("count"):
            return
        net = result["net"]
        net_quote = net * self.unit_quote
        entry_ms = result["entry_ms"]
        self.count += int(result["count"])
        self.gross_sum += float(result["gross"].sum())
        self.net_sum += float(net_quote.sum())
        self.funding_sum += float(result["funding"].sum())
        self.hold_sum += float(result["hold_bars"].sum())
        self.wins += float(net_quote[net_quote > 0].sum())
        self.losses += float(-net_quote[net_quote < 0].sum())
        self.positive += int((net_quote > 0).sum())
        self.best_campaign = max(self.best_campaign, float(net_quote.max()))
        early = entry_ms <= self.midpoint_ms
        self.first_half += float(net_quote[early].sum())
        self.second_half += float(net_quote[~early].sum())
        symbol = result["symbol"]
        self.per_symbol[symbol] = self.per_symbol.get(symbol, 0.0) + float(
            net_quote.sum()
        )
        days = (entry_ms // 86_400_000).astype(np.int64)
        for day, value in zip(days, net_quote):
            self.per_day[int(day)] = self.per_day.get(int(day), 0.0) + float(value)
        months = (
            entry_ms.astype("datetime64[ms]").astype("datetime64[M]").astype(np.int64)
        )
        for month, value in zip(months, net_quote):
            year = 1970 + int(month) // 12
            quarter = (int(month) % 12) // 3 + 1
            key = f"{year:04d}-Q{quarter}"
            self.per_quarter[key] = self.per_quarter.get(key, 0.0) + float(value)

    def summary(self) -> dict:
        if self.count == 0:
            return {"campaigns": 0}
        days = sorted(self.per_day)
        equity = np.cumsum([self.per_day[d] for d in days])
        peak = np.maximum.accumulate(np.concatenate(([0.0], equity)))[1:]
        drawdown = float(np.max(peak - equity)) if equity.size else 0.0
        best_symbol = max(self.per_symbol.values()) if self.per_symbol else 0.0
        quarters = list(self.per_quarter.values())
        return {
            "campaigns": self.count,
            "gross_bps_mean": self.gross_sum / self.count * 1e4,
            "net_quote": self.net_sum,
            "net_expectancy_quote": self.net_sum / self.count,
            "net_bps_mean": self.net_sum / self.count / self.unit_quote * 1e4,
            "profit_factor": (self.wins / self.losses) if self.losses > 0 else float("inf"),
            "hit_rate": self.positive / self.count,
            "funding_bps_mean": self.funding_sum / self.count * 1e4,
            "mean_hold_bars": self.hold_sum / self.count,
            "max_drawdown_quote": drawdown,
            "max_drawdown_fraction_of_net": (
                drawdown / self.net_sum if self.net_sum > 0 else float("inf")
            ),
            "symbols_traded": len(self.per_symbol),
            "net_without_best_symbol": self.net_sum - best_symbol,
            "net_without_best_campaign": self.net_sum - self.best_campaign,
            "first_half_net": self.first_half,
            "second_half_net": self.second_half,
            "positive_quarters": sum(1 for v in quarters if v > 0),
            "total_quarters": len(quarters),
            "per_symbol_net": dict(self.per_symbol),
        }
