"""Typed contracts shared across B20 components."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class Direction(str, Enum):
    LONG = "LONG"
    SHORT = "SHORT"
    FLAT = "FLAT"


class DataQuality(str, Enum):
    GOOD = "GOOD"
    DEGRADED = "DEGRADED"
    STALE = "STALE"
    GAP = "GAP"
    INSUFFICIENT_HISTORY = "INSUFFICIENT_HISTORY"


class Regime(str, Enum):
    STRONG_UPTREND = "STRONG_UPTREND"
    STRONG_DOWNTREND = "STRONG_DOWNTREND"
    WEAK_TREND = "WEAK_TREND"
    RANGE = "RANGE"
    SQUEEZE = "SQUEEZE"
    EXPANSION = "EXPANSION"
    LIQUIDATION_CASCADE = "LIQUIDATION_CASCADE"
    EXTREME_VOLATILITY = "EXTREME_VOLATILITY"
    LOW_LIQUIDITY = "LOW_LIQUIDITY"
    TRANSITION = "TRANSITION"
    UNCERTAIN = "UNCERTAIN"


@dataclass(frozen=True)
class MarketEvent:
    event_id: str
    symbol: str
    kind: str
    event_time_ms: int
    received_time_ms: int
    sequence: int
    source: str
    payload: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class FeatureSnapshot:
    symbol: str
    decision_time_ms: int
    values: dict[str, float]
    quality: DataQuality
    freshness_ms: int
    sources: tuple[str, ...]
    missing: tuple[str, ...] = ()
    evidence_label: str = "REALTIME_FORWARD"

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["quality"] = self.quality.value
        return value


@dataclass(frozen=True)
class MarketRegime:
    regime: Regime
    confidence: float
    transition_probability: float
    drivers: tuple[str, ...]
    decision_time_ms: int

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["regime"] = self.regime.value
        return value


@dataclass(frozen=True)
class AlphaSignal:
    engine_id: str
    symbol: str
    direction: Direction
    score: float
    horizon_minutes: int
    expected_return: float
    expected_risk: float
    confidence: float
    uncertainty: float
    technical_stop: float | None
    invalidation: str
    max_holding_minutes: int
    expected_cost: float
    abstention_reason: str | None
    data_used: tuple[str, ...]
    data_quality: DataQuality
    role: str = "CHAMPION_ELIGIBLE"

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["direction"] = self.direction.value
        value["data_quality"] = self.data_quality.value
        return value


@dataclass(frozen=True)
class ProbabilisticForecast:
    symbol: str
    horizon_minutes: int
    p_long_net: float
    p_short_net: float
    p_abstain: float
    expected_gross_return: float
    expected_fee: float
    expected_spread: float
    expected_slippage: float
    expected_funding: float
    expected_net_return: float
    adverse_percentile: float
    expected_shortfall: float
    calibrated_confidence: float
    uncertainty: float
    valid_until_ms: int
    model_id: str
    evidence_label: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class RankingRow:
    symbol: str
    decision_time_ms: int
    data_state: str
    regime: str
    engine_scores: dict[str, float]
    p_long: float
    p_short: float
    expected_return: float
    expected_cost: float
    net_edge: float
    rank: int
    risk: float
    correlation: float
    decision: Direction
    operate_reason: str | None
    reject_reason: str | None
    penalties: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["decision"] = self.decision.value
        return value


@dataclass(frozen=True)
class AllocationDecision:
    symbol: str
    direction: Direction
    risk_fraction: float
    notional: float
    margin: float
    leverage: int
    stop_distance_fraction: float
    expected_shortfall: float
    reason: str

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["direction"] = self.direction.value
        return value

@dataclass(frozen=True)
class ExecutionPlan:
    intent_id: str
    symbol: str
    direction: Direction
    style: str
    quantity: float
    limit_price: float | None
    reduce_only: bool
    urgency: float
    fill_probability: float
    queue_timeout_seconds: int
    maximum_slippage_bps: float
    expected_cost: float
    expected_net_edge: float
    allowed: bool
    block_reason: str | None

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["direction"] = self.direction.value
        return value
