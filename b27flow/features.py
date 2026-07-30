"""Causal features at each UTC quarter-hour boundary.

Everything here answers one question: what could a decision maker have known at
the boundary, using only exchange timestamps at or before it?

Every feature returns either a finite value or an explicit abstention reason.  A
missing input is never imputed with zero: "no liquidations were observed" and
"the liquidation stream is not being collected" are different facts, and
conflating them is how a study invents information it never had.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Iterable, Sequence

from .contracts import (
    Contracts,
    DecisionContract,
    STALENESS_LIMITS_MS,
    horizon_fits_in_day,
)
from .reader import Event

VOLATILITY_WINDOW_SECONDS = 1800
OPEN_INTEREST_LOOKBACK_SECONDS = 900


@dataclass(frozen=True)
class Observation:
    """The raw, causal slice of one symbol at one boundary."""

    symbol: str
    boundary: datetime
    trades: tuple[Event, ...]
    books: tuple[Event, ...]
    depths: tuple[Event, ...]
    liquidations: tuple[Event, ...]
    open_interest: tuple[Event, ...]
    premium_index: tuple[Event, ...]
    book_valid: bool = True


@dataclass(frozen=True)
class FeatureVector:
    symbol: str
    boundary: datetime
    values: dict[str, float]
    missing: tuple[str, ...] = ()
    abstention_reason: str | None = None
    diagnostics: dict[str, float] = field(default_factory=dict)

    @property
    def usable(self) -> bool:
        return self.abstention_reason is None


def _mid(book_payload: dict) -> float | None:
    try:
        bid = float(book_payload["b"])
        ask = float(book_payload["a"])
    except (KeyError, TypeError, ValueError):
        return None
    if bid <= 0.0 or ask <= 0.0 or ask < bid:
        return None
    return (bid + ask) / 2.0


def _relative_spread(book_payload: dict) -> float | None:
    try:
        bid = float(book_payload["b"])
        ask = float(book_payload["a"])
    except (KeyError, TypeError, ValueError):
        return None
    mid = (bid + ask) / 2.0
    if mid <= 0.0 or ask < bid:
        return None
    return (ask - bid) / mid


def _depth_notional(levels: Sequence[Sequence[str]], limit: int = 20) -> float:
    total = 0.0
    for level in list(levels)[:limit]:
        try:
            price = float(level[0])
            quantity = float(level[1])
        except (IndexError, TypeError, ValueError):
            continue
        total += price * quantity
    return total


def build_observation(
    symbol: str,
    boundary: datetime,
    events: Iterable[Event],
    contract: DecisionContract,
    *,
    book_valid: bool = True,
) -> Observation:
    """Bucket events into the observation window, exchange clock only."""
    window_start_ms = int(
        (boundary - timedelta(seconds=contract.observation_window_seconds)).timestamp()
        * 1000
    )
    boundary_ms = int(boundary.timestamp() * 1000)
    volatility_start_ms = int(
        (boundary - timedelta(seconds=VOLATILITY_WINDOW_SECONDS)).timestamp() * 1000
    )
    open_interest_start_ms = int(
        (boundary - timedelta(seconds=2 * OPEN_INTEREST_LOOKBACK_SECONDS)).timestamp()
        * 1000
    )
    trades, books, depths, liquidations, interest, premium = [], [], [], [], [], []
    for event in events:
        if event.symbol != symbol or event.exchange_time_ms > boundary_ms:
            continue
        if event.kind == "trade" and event.exchange_time_ms >= window_start_ms:
            trades.append(event)
        elif event.kind == "book" and event.exchange_time_ms >= volatility_start_ms:
            books.append(event)
        elif event.kind == "depth" and event.exchange_time_ms >= window_start_ms:
            depths.append(event)
        elif event.kind == "liquidation" and event.exchange_time_ms >= window_start_ms:
            liquidations.append(event)
        elif event.kind == "open_interest" and event.exchange_time_ms >= open_interest_start_ms:
            interest.append(event)
        elif event.kind == "premium_index" and event.exchange_time_ms >= open_interest_start_ms:
            premium.append(event)
    key = lambda item: item.exchange_time_ms  # noqa: E731 - deterministic sort key
    return Observation(
        symbol=symbol,
        boundary=boundary,
        trades=tuple(sorted(trades, key=key)),
        books=tuple(sorted(books, key=key)),
        depths=tuple(sorted(depths, key=key)),
        liquidations=tuple(sorted(liquidations, key=key)),
        open_interest=tuple(sorted(interest, key=key)),
        premium_index=tuple(sorted(premium, key=key)),
        book_valid=book_valid,
    )


def _trade_coverage(observation: Observation, contract: DecisionContract) -> float:
    """Fraction of observation-window seconds with at least one trade."""
    if not observation.trades:
        return 0.0
    boundary_ms = int(observation.boundary.timestamp() * 1000)
    start_ms = boundary_ms - contract.observation_window_seconds * 1000
    seconds = {
        (event.exchange_time_ms - start_ms) // 1000 for event in observation.trades
    }
    return len(seconds) / float(contract.observation_window_seconds)


def _signed_flow(observation: Observation) -> tuple[float, float, float]:
    """Signed notional, buy notional, sell notional from aggregate trades."""
    signed = buy = sell = 0.0
    for event in observation.trades:
        payload = event.payload
        try:
            price = float(payload["p"])
            quantity = float(payload["q"])
        except (KeyError, TypeError, ValueError):
            continue
        notional = price * quantity
        # ``m`` true means the buyer is the market maker: the aggressor sold.
        if bool(payload.get("m")):
            sell += notional
            signed -= notional
        else:
            buy += notional
            signed += notional
    return signed, buy, sell


def _volatility_state(observation: Observation) -> float | None:
    minute_mid: dict[int, float] = {}
    for event in observation.books:
        mid = _mid(event.payload)
        if mid is None:
            continue
        minute_mid[event.exchange_time_ms // 60_000] = mid
    if len(minute_mid) < 5:
        return None
    ordered = [minute_mid[key] for key in sorted(minute_mid)]
    returns = [
        math.log(ordered[index] / ordered[index - 1])
        for index in range(1, len(ordered))
        if ordered[index - 1] > 0.0
    ]
    if len(returns) < 4:
        return None
    mean = sum(returns) / len(returns)
    variance = sum((value - mean) ** 2 for value in returns) / (len(returns) - 1)
    return math.sqrt(variance)


def compute_features(
    observation: Observation, contracts: Contracts
) -> FeatureVector:
    """Deterministic causal features, or an explicit abstention."""
    contract = contracts.decision
    values: dict[str, float] = {}
    missing: list[str] = []
    diagnostics: dict[str, float] = {}
    boundary_ms = int(observation.boundary.timestamp() * 1000)

    if not horizon_fits_in_day(
        observation.boundary, contract.primary_horizon_seconds, contract
    ):
        return FeatureVector(
            symbol=observation.symbol,
            boundary=observation.boundary,
            values={},
            missing=("horizon",),
            abstention_reason="HORIZON_CROSSES_DAY_BOUNDARY",
        )
    if not observation.book_valid:
        return FeatureVector(
            symbol=observation.symbol,
            boundary=observation.boundary,
            values={},
            missing=("depth",),
            abstention_reason="DEPTH_SEQUENCE_GAP",
        )

    last_book = observation.books[-1] if observation.books else None
    if last_book is None:
        return FeatureVector(
            symbol=observation.symbol,
            boundary=observation.boundary,
            values={},
            missing=("bookTicker",),
            abstention_reason="MISSING_REQUIRED_FEATURE",
        )
    book_age_ms = boundary_ms - last_book.exchange_time_ms
    diagnostics["book_age_ms"] = float(book_age_ms)
    if book_age_ms > STALENESS_LIMITS_MS["bookTicker"]:
        return FeatureVector(
            symbol=observation.symbol,
            boundary=observation.boundary,
            values={},
            missing=("bookTicker",),
            abstention_reason="STALE_BOOK",
            diagnostics=diagnostics,
        )

    last_depth = observation.depths[-1] if observation.depths else None
    if last_depth is None:
        return FeatureVector(
            symbol=observation.symbol,
            boundary=observation.boundary,
            values={},
            missing=("depth",),
            abstention_reason="MISSING_REQUIRED_FEATURE",
            diagnostics=diagnostics,
        )
    depth_age_ms = boundary_ms - last_depth.exchange_time_ms
    diagnostics["depth_age_ms"] = float(depth_age_ms)
    if depth_age_ms > STALENESS_LIMITS_MS["depthUpdate"]:
        return FeatureVector(
            symbol=observation.symbol,
            boundary=observation.boundary,
            values={},
            missing=("depth",),
            abstention_reason="STALE_BOOK",
            diagnostics=diagnostics,
        )

    coverage = _trade_coverage(observation, contract)
    diagnostics["trade_coverage"] = coverage
    if coverage < contract.min_trade_coverage:
        return FeatureVector(
            symbol=observation.symbol,
            boundary=observation.boundary,
            values={},
            missing=("aggTrade",),
            abstention_reason="INSUFFICIENT_TRADE_COVERAGE",
            diagnostics=diagnostics,
        )

    spread = _relative_spread(last_book.payload)
    if spread is None:
        return FeatureVector(
            symbol=observation.symbol,
            boundary=observation.boundary,
            values={},
            missing=("relative_spread",),
            abstention_reason="MISSING_REQUIRED_FEATURE",
            diagnostics=diagnostics,
        )
    values["relative_spread"] = spread
    if spread > contract.max_relative_spread:
        return FeatureVector(
            symbol=observation.symbol,
            boundary=observation.boundary,
            values=values,
            missing=(),
            abstention_reason="SPREAD_TOO_WIDE",
            diagnostics=diagnostics,
        )

    signed, buy, sell = _signed_flow(observation)
    total = buy + sell
    if total <= 0.0:
        return FeatureVector(
            symbol=observation.symbol,
            boundary=observation.boundary,
            values=values,
            missing=("signed_aggressive_flow",),
            abstention_reason="MISSING_REQUIRED_FEATURE",
            diagnostics=diagnostics,
        )
    values["signed_aggressive_flow"] = signed
    values["order_flow_imbalance"] = (buy - sell) / total

    bids = _depth_notional(last_depth.payload.get("b", []))
    asks = _depth_notional(last_depth.payload.get("a", []))
    if bids <= 0.0 or asks <= 0.0:
        return FeatureVector(
            symbol=observation.symbol,
            boundary=observation.boundary,
            values=values,
            missing=("depth_imbalance",),
            abstention_reason="MISSING_REQUIRED_FEATURE",
            diagnostics=diagnostics,
        )
    values["depth_imbalance"] = (bids - asks) / (bids + asks)
    capacity = asks if signed >= 0.0 else bids
    values["pressure_to_capacity"] = signed / capacity if capacity > 0.0 else 0.0

    volatility = _volatility_state(observation)
    if volatility is None:
        return FeatureVector(
            symbol=observation.symbol,
            boundary=observation.boundary,
            values=values,
            missing=("volatility_state",),
            abstention_reason="MISSING_REQUIRED_FEATURE",
            diagnostics=diagnostics,
        )
    values["volatility_state"] = volatility

    if observation.liquidations:
        liquidation_notional = 0.0
        for event in observation.liquidations:
            order = event.payload.get("o", {})
            try:
                liquidation_notional += float(order["ap"]) * float(order["q"])
            except (KeyError, TypeError, ValueError):
                continue
        values["liquidation_intensity"] = liquidation_notional
    else:
        missing.append("liquidation_intensity")

    if len(observation.open_interest) >= 2:
        latest = observation.open_interest[-1]
        reference_ms = boundary_ms - OPEN_INTEREST_LOOKBACK_SECONDS * 1000
        earlier = [
            event
            for event in observation.open_interest
            if event.exchange_time_ms <= reference_ms
        ]
        try:
            latest_value = float(latest.payload["openInterest"])
            earlier_value = float(earlier[-1].payload["openInterest"]) if earlier else None
        except (KeyError, TypeError, ValueError):
            latest_value = earlier_value = None
        if latest_value and earlier_value:
            age_ms = boundary_ms - latest.exchange_time_ms
            if age_ms <= STALENESS_LIMITS_MS["openInterest"]:
                values["open_interest_change"] = latest_value / earlier_value - 1.0
            else:
                missing.append("open_interest_change")
        else:
            missing.append("open_interest_change")
    else:
        missing.append("open_interest_change")

    if observation.premium_index:
        latest = observation.premium_index[-1]
        age_ms = boundary_ms - latest.exchange_time_ms
        try:
            funding = float(latest.payload["lastFundingRate"])
            next_funding_ms = int(latest.payload["nextFundingTime"])
        except (KeyError, TypeError, ValueError):
            missing.append("funding_state")
        else:
            if age_ms <= STALENESS_LIMITS_MS["premiumIndexRest"]:
                values["funding_state"] = funding
                diagnostics["seconds_to_funding"] = (
                    next_funding_ms - boundary_ms
                ) / 1000.0
            else:
                missing.append("funding_state")
    else:
        missing.append("funding_state")

    for name in contracts.required_features:
        if name not in values:
            return FeatureVector(
                symbol=observation.symbol,
                boundary=observation.boundary,
                values=values,
                missing=tuple(sorted(set(missing) | {name})),
                abstention_reason="MISSING_REQUIRED_FEATURE",
                diagnostics=diagnostics,
            )

    return FeatureVector(
        symbol=observation.symbol,
        boundary=observation.boundary,
        values=values,
        missing=tuple(sorted(missing)),
        abstention_reason=None,
        diagnostics=diagnostics,
    )
