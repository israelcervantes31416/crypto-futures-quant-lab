"""Immutable domain types and canonical serialization for synthetic G4 runs."""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass, fields, is_dataclass
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Any, Mapping


RESULT_CLASSIFICATION = "MECHANICAL_FIXTURE_ONLY"
SCHEMA_VERSION = "g4.domain.v1"


class G4Error(RuntimeError):
    """Base typed failure."""


class GateBlocked(G4Error):
    pass


class ConfigInvalid(G4Error):
    pass


class DataInvalid(G4Error):
    pass


class InvariantBreach(G4Error):
    pass


class ModelUnsupported(G4Error):
    pass


class RunState(str, Enum):
    READY = "READY"
    RUNNING = "RUNNING"
    DEGRADED = "DEGRADED"
    PAUSED = "PAUSED"
    FAILED_CLOSED = "FAILED_CLOSED"
    COMPLETED = "COMPLETED"


class TrialCategory(str, Enum):
    MECHANICAL_FIXTURE = "mechanical_fixture"
    GOLDEN = "golden"
    FAULT_INJECTION = "fault_injection"
    SYNTHETIC_PARITY = "synthetic_parity"
    TECHNICAL_RETRY = "technical_retry"


PROHIBITED_TRIAL_CATEGORIES = frozenset({
    "selection_trial", "market_evaluation", "validation", "final_test",
    "optimization", "live", "testnet",
})


class Side(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class EventType(str, Enum):
    DATA_AVAILABLE = "DATA_AVAILABLE"
    SPEC_EFFECTIVE = "SPEC_EFFECTIVE"
    FUNDING_SETTLEMENT = "FUNDING_SETTLEMENT"
    MARK_UPDATE = "MARK_UPDATE"
    MARGIN_CHECK = "MARGIN_CHECK"
    LIQUIDATION_BREACH = "LIQUIDATION_BREACH"
    RISK_CHECK = "RISK_CHECK"
    DIRECTION_INTENT_SYNTHETIC = "DIRECTION_INTENT_SYNTHETIC"
    SIMULATED_ORDER = "SIMULATED_ORDER"
    ORDER_REJECTED = "ORDER_REJECTED"
    PARTIAL_FILL = "PARTIAL_FILL"
    FILL = "FILL"
    FEE_CASHFLOW = "FEE_CASHFLOW"
    FUNDING_CASHFLOW = "FUNDING_CASHFLOW"
    POSITION_UPDATED = "POSITION_UPDATED"
    LIQUIDATION_INTENT = "LIQUIDATION_INTENT"
    LIQUIDATION_FILL = "LIQUIDATION_FILL"
    KILL_SWITCH = "KILL_SWITCH"
    PAUSE = "PAUSE"
    FAILED_CLOSED = "FAILED_CLOSED"
    RECONCILIATION = "RECONCILIATION"
    RUN_COMPLETED = "RUN_COMPLETED"


EVENT_PRIORITY: Mapping[EventType, int] = {
    EventType.DATA_AVAILABLE: 10,
    EventType.SPEC_EFFECTIVE: 20,
    EventType.FUNDING_SETTLEMENT: 30,
    EventType.MARK_UPDATE: 40,
    EventType.MARGIN_CHECK: 50,
    EventType.LIQUIDATION_BREACH: 51,
    EventType.RISK_CHECK: 60,
    EventType.DIRECTION_INTENT_SYNTHETIC: 70,
    EventType.SIMULATED_ORDER: 80,
    EventType.ORDER_REJECTED: 81,
    EventType.PARTIAL_FILL: 90,
    EventType.FILL: 90,
    EventType.LIQUIDATION_INTENT: 91,
    EventType.LIQUIDATION_FILL: 92,
    EventType.FUNDING_CASHFLOW: 31,
    EventType.FEE_CASHFLOW: 100,
    EventType.POSITION_UPDATED: 110,
    EventType.KILL_SWITCH: 111,
    EventType.PAUSE: 112,
    EventType.FAILED_CLOSED: 113,
    EventType.RECONCILIATION: 120,
    EventType.RUN_COMPLETED: 130,
}


def decimal(value: Decimal | int | str) -> Decimal:
    if isinstance(value, bool) or isinstance(value, float):
        raise ConfigInvalid("float/bool is prohibited for economic values")
    try:
        result = value if isinstance(value, Decimal) else Decimal(value)
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ConfigInvalid(f"invalid Decimal: {value!r}") from exc
    if not result.is_finite():
        raise ConfigInvalid("non-finite Decimal is prohibited")
    return Decimal(0) if result == 0 else result


def decimal_string(value: Decimal | int | str) -> str:
    item = decimal(value)
    text = format(item, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in {"", "-0"} else text


def _canonical(value: Any) -> Any:
    if is_dataclass(value):
        return {field.name: _canonical(getattr(value, field.name)) for field in fields(value)}
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Decimal):
        return decimal_string(value)
    if isinstance(value, Mapping):
        return {str(key): _canonical(item) for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))}
    if isinstance(value, (tuple, list)):
        return [_canonical(item) for item in value]
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ConfigInvalid("NaN/Infinity is prohibited")
        raise ConfigInvalid("float is prohibited in canonical economic artifacts")
    if value is None or isinstance(value, (str, int, bool)):
        return value
    raise TypeError(f"unsupported canonical type: {type(value).__name__}")


def canonical_json_bytes(value: Any) -> bytes:
    return (json.dumps(_canonical(value), ensure_ascii=False, sort_keys=True,
                       separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")


def logical_hash(value: Any) -> str:
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


@dataclass(frozen=True)
class InstrumentSpec:
    symbol: str
    venue: str
    tick_size: Decimal
    step_size: Decimal
    min_qty: Decimal
    max_qty: Decimal
    min_notional: Decimal
    contract_multiplier: Decimal
    valid_from: int
    valid_to: int | None
    available_time: int
    source_hash: str

    def __post_init__(self) -> None:
        if self.symbol not in {"BTCUSDT", "ETHUSDT"}:
            raise ConfigInvalid("unsupported symbol")
        if self.venue not in {"binance_usdm", "okx_swap", "synthetic"}:
            raise ConfigInvalid("unsupported venue")
        for name in ("tick_size", "step_size", "min_qty", "max_qty", "min_notional", "contract_multiplier"):
            value = decimal(getattr(self, name))
            object.__setattr__(self, name, value)
            if value <= 0:
                raise ConfigInvalid(f"{name} must be positive")
        if self.max_qty < self.min_qty or self.valid_from < 0:
            raise ConfigInvalid("invalid spec bounds")
        if self.valid_to is not None and self.valid_to <= self.valid_from:
            raise ConfigInvalid("valid_to must be after valid_from")
        if self.available_time < self.valid_from:
            raise ConfigInvalid("spec cannot be available before valid_from")

    def known_and_effective(self, decision_time: int) -> bool:
        return (self.available_time <= decision_time and self.valid_from <= decision_time
                and (self.valid_to is None or decision_time < self.valid_to))


@dataclass(frozen=True)
class SyntheticIntent:
    intent_id: str
    trial_id: str
    symbol: str
    side: Side
    target_notional: Decimal
    decision_time: int
    available_time: int
    reduce_only: bool = False
    fixture_id: str = ""
    source: str = "synthetic_fixture"
    classification: str = RESULT_CLASSIFICATION

    def __post_init__(self) -> None:
        object.__setattr__(self, "target_notional", decimal(self.target_notional))
        if self.target_notional < 0 or self.classification != RESULT_CLASSIFICATION:
            raise ConfigInvalid("intent must be non-negative and mechanical-only")
        if self.available_time > self.decision_time:
            raise DataInvalid("intent cannot be decided before available_time")
        if not self.fixture_id or self.source != "synthetic_fixture":
            raise GateBlocked("only identified synthetic fixtures are accepted")


@dataclass(frozen=True)
class SimulatedOrder:
    order_id: str
    intent_id: str
    trial_id: str
    symbol: str
    side: Side
    qty: Decimal
    reference_price: Decimal
    created_time: int
    earliest_fill_time: int
    reduce_only: bool
    classification: str = RESULT_CLASSIFICATION


@dataclass(frozen=True)
class Fill:
    fill_id: str
    order_id: str
    trial_id: str
    symbol: str
    side: Side
    qty: Decimal
    reference_price: Decimal
    fill_price: Decimal
    fill_time: int
    fee_rate: Decimal
    liquidity: str
    shortfall: Decimal
    is_partial: bool = False
    classification: str = RESULT_CLASSIFICATION

    def __post_init__(self) -> None:
        for name in ("qty", "reference_price", "fill_price", "fee_rate", "shortfall"):
            object.__setattr__(self, name, decimal(getattr(self, name)))
        if self.qty <= 0 or self.fill_price <= 0 or self.reference_price <= 0:
            raise InvariantBreach("fill qty/prices must be positive")
        if self.fill_time < 0 or self.liquidity != "TAKER":
            raise InvariantBreach("invalid mechanical fill")


@dataclass(frozen=True)
class Position:
    symbol: str
    signed_qty: Decimal = Decimal(0)
    average_entry: Decimal = Decimal(0)
    multiplier: Decimal = Decimal(1)

    def __post_init__(self) -> None:
        for name in ("signed_qty", "average_entry", "multiplier"):
            object.__setattr__(self, name, decimal(getattr(self, name)))
        if self.multiplier <= 0 or (self.signed_qty != 0 and self.average_entry <= 0):
            raise InvariantBreach("invalid position")
        if self.signed_qty == 0 and self.average_entry != 0:
            raise InvariantBreach("flat position must have zero average entry")


@dataclass(frozen=True)
class LedgerStateSnapshot:
    trial_id: str
    timestamp: int
    wallet_balance: Decimal
    unrealized_pnl: Decimal
    pending_cashflows: Decimal
    equity: Decimal
    eligible_collateral: Decimal
    position: Position
    mark: Decimal
    maintenance_requirement: Decimal
    specs_version: str
    tier_id: str

    def __post_init__(self) -> None:
        for name in ("wallet_balance", "unrealized_pnl", "pending_cashflows", "equity",
                     "eligible_collateral", "mark", "maintenance_requirement"):
            object.__setattr__(self, name, decimal(getattr(self, name)))
        expected = self.wallet_balance + self.unrealized_pnl + self.pending_cashflows
        if self.equity != expected:
            raise InvariantBreach("equity does not reconcile")
        if self.mark <= 0 or self.maintenance_requirement < 0:
            raise InvariantBreach("invalid mark/maintenance")


@dataclass(frozen=True)
class RiskDecision:
    allowed_qty: Decimal
    state: RunState
    approved: bool
    reasons: tuple[str, ...]
    gross_cap: Decimal
    exit_intent_required: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "allowed_qty", decimal(self.allowed_qty))
        object.__setattr__(self, "gross_cap", decimal(self.gross_cap))
