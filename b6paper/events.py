"""Modelos de eventos tipados e inmutables para B6 paper local v1.

Todos los modelos son ``frozen`` (inmutables) y serializan a diccionarios
canónicos (claves ordenadas, ASCII). Los importes usan ``Decimal`` y se
almacenan como texto decimal determinista; nunca se usa ``float`` para dinero.

Ninguna entidad representa órdenes reales, credenciales ni endpoints; son
objetos de simulación paper local.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Optional

EVENT_SCHEMA_VERSION = "1.0"

ENTITIES = (
    "MarketBar", "StrategyDecision", "OrderIntent", "PaperOrder", "PaperFill",
    "PositionState", "RiskDecision", "EngineEvent", "CheckpointState",
    "ReconciliationResult",
)

EVENT_TYPES = (
    "BAR_RECEIVED", "BAR_ACCEPTED", "BAR_DUPLICATE", "BAR_REJECTED",
    "SIGNAL_CREATED", "ORDER_INTENT_CREATED", "ORDER_ACCEPTED", "ORDER_REJECTED",
    "FILL_CREATED", "POSITION_CHANGED", "RISK_BLOCK", "FORCED_FLAT",
    "KILL_SWITCH_ACTIVATED", "CHECKPOINT_WRITTEN", "RECOVERY_COMPLETED",
    "RECONCILIATION_PASS", "RECONCILIATION_FAIL", "RUN_COMPLETED", "RUN_HALTED",
)

ALLOWED_EXPOSURES = (-1, 0, 1)


class EventError(ValueError):
    """Modelo de evento inválido (fail-closed)."""


def to_decimal(value, label: str, *, positive: bool = False,
               nonnegative: bool = False) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise EventError(f"{label} is not a valid decimal: {value!r}") from None
    if not result.is_finite():
        raise EventError(f"{label} is not finite: {value!r}")
    if positive and result <= 0:
        raise EventError(f"{label} must be strictly positive: {value!r}")
    if nonnegative and result < 0:
        raise EventError(f"{label} must be non-negative: {value!r}")
    return result


def decimal_text(value: Decimal) -> str:
    """Texto decimal determinista sin notación científica ni ceros ambiguos."""
    if not isinstance(value, Decimal):
        raise EventError(f"decimal_text requires Decimal, got {type(value).__name__}")
    if not value.is_finite():
        raise EventError("decimal_text requires a finite Decimal")
    if value == 0:
        return "0"
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def validate_exposure(value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value not in ALLOWED_EXPOSURES:
        raise EventError(f"invalid exposure: {value!r}")
    return value


@dataclass(frozen=True)
class MarketBar:
    """Barra de mercado 15m inmutable (OHLC finito y positivo, timestamps UTC ms)."""
    schema_version: str
    symbol: str
    bar_open_ms: int
    interval_ms: int
    open: str
    high: str
    low: str
    close: str

    @property
    def decision_time_ms(self) -> int:
        return self.bar_open_ms + self.interval_ms

    def to_payload(self) -> dict:
        return {
            "schema_version": self.schema_version,
            "symbol": self.symbol,
            "bar_open_ms": self.bar_open_ms,
            "interval_ms": self.interval_ms,
            "decision_time_ms": self.decision_time_ms,
            "open": self.open, "high": self.high, "low": self.low, "close": self.close,
        }


@dataclass(frozen=True)
class StrategyDecision:
    schema_version: str
    run_id: str
    symbol: str
    decision_bar_open_ms: int
    target_exposure: int
    strategy_name: str
    economic_strategy: bool
    reason_code: str

    def to_payload(self) -> dict:
        return {
            "schema_version": self.schema_version, "run_id": self.run_id,
            "symbol": self.symbol, "decision_bar_open_ms": self.decision_bar_open_ms,
            "target_exposure": self.target_exposure, "strategy_name": self.strategy_name,
            "economic_strategy": self.economic_strategy, "reason_code": self.reason_code,
        }


@dataclass(frozen=True)
class OrderIntent:
    schema_version: str
    run_id: str
    symbol: str
    decision_bar_open_ms: int
    from_exposure: int
    to_exposure: int
    reason_code: str

    def to_payload(self) -> dict:
        return {
            "schema_version": self.schema_version, "run_id": self.run_id,
            "symbol": self.symbol, "decision_bar_open_ms": self.decision_bar_open_ms,
            "from_exposure": self.from_exposure, "to_exposure": self.to_exposure,
            "reason_code": self.reason_code,
        }


@dataclass(frozen=True)
class PaperOrder:
    schema_version: str
    run_id: str
    client_order_id: str
    symbol: str
    decision_bar_open_ms: int
    fill_bar_open_ms: int
    from_exposure: int
    to_exposure: int
    side: str
    reason_code: str

    def to_payload(self) -> dict:
        return {
            "schema_version": self.schema_version, "run_id": self.run_id,
            "client_order_id": self.client_order_id, "symbol": self.symbol,
            "decision_bar_open_ms": self.decision_bar_open_ms,
            "fill_bar_open_ms": self.fill_bar_open_ms,
            "from_exposure": self.from_exposure, "to_exposure": self.to_exposure,
            "side": self.side, "reason_code": self.reason_code,
        }


@dataclass(frozen=True)
class PaperFill:
    schema_version: str
    run_id: str
    client_order_id: str
    fill_id: str
    symbol: str
    fill_bar_open_ms: int
    fill_price: str
    from_exposure: int
    to_exposure: int
    turnover: str
    fee_cost: str
    slippage_cost: str
    reason_code: str

    def to_payload(self) -> dict:
        return {
            "schema_version": self.schema_version, "run_id": self.run_id,
            "client_order_id": self.client_order_id, "fill_id": self.fill_id,
            "symbol": self.symbol, "fill_bar_open_ms": self.fill_bar_open_ms,
            "fill_price": self.fill_price, "from_exposure": self.from_exposure,
            "to_exposure": self.to_exposure, "turnover": self.turnover,
            "fee_cost": self.fee_cost, "slippage_cost": self.slippage_cost,
            "reason_code": self.reason_code,
        }


@dataclass(frozen=True)
class PositionState:
    schema_version: str
    symbol: str
    exposure: int
    last_fill_bar_open_ms: Optional[int]

    def to_payload(self) -> dict:
        return {
            "schema_version": self.schema_version, "symbol": self.symbol,
            "exposure": self.exposure, "last_fill_bar_open_ms": self.last_fill_bar_open_ms,
        }


@dataclass(frozen=True)
class RiskDecision:
    schema_version: str
    run_id: str
    symbol: Optional[str]
    allowed: bool
    reason_code: str
    check_name: str

    def to_payload(self) -> dict:
        return {
            "schema_version": self.schema_version, "run_id": self.run_id,
            "symbol": self.symbol, "allowed": self.allowed,
            "reason_code": self.reason_code, "check_name": self.check_name,
        }


@dataclass(frozen=True)
class EngineEvent:
    """Evento canónico del motor; unidad de escritura del journal."""
    run_id: str
    event_id: str
    event_type: str
    timestamp_ms: int
    symbol: Optional[str]
    reason_code: Optional[str]
    payload: dict
    schema_version: str = EVENT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.event_type not in EVENT_TYPES:
            raise EventError(f"unknown event_type: {self.event_type!r}")
        if not isinstance(self.timestamp_ms, int) or isinstance(self.timestamp_ms, bool):
            raise EventError("timestamp_ms must be an int (UTC ms)")
        if not isinstance(self.payload, dict):
            raise EventError("payload must be a dict")

    def to_record(self) -> dict:
        return {
            "schema_version": self.schema_version,
            "run_id": self.run_id,
            "event_id": self.event_id,
            "event_type": self.event_type,
            "timestamp_ms": self.timestamp_ms,
            "symbol": self.symbol,
            "reason_code": self.reason_code,
            "payload": self.payload,
        }


@dataclass(frozen=True)
class CheckpointState:
    schema_version: str
    run_id: str
    last_sequence_number: int
    last_event_hash: str
    last_bar_open_ms_by_symbol: dict
    open_orders: dict
    known_fill_ids: list
    positions: dict
    daily_realized_pnl: str
    equity: str
    high_water_mark: str
    kill_switch_state: dict
    daily_counters: dict
    current_utc_day: Optional[int]

    def to_payload(self) -> dict:
        return {
            "schema_version": self.schema_version, "run_id": self.run_id,
            "last_sequence_number": self.last_sequence_number,
            "last_event_hash": self.last_event_hash,
            "last_bar_open_ms_by_symbol": self.last_bar_open_ms_by_symbol,
            "open_orders": self.open_orders, "known_fill_ids": self.known_fill_ids,
            "positions": self.positions, "daily_realized_pnl": self.daily_realized_pnl,
            "equity": self.equity, "high_water_mark": self.high_water_mark,
            "kill_switch_state": self.kill_switch_state,
            "daily_counters": self.daily_counters, "current_utc_day": self.current_utc_day,
        }


@dataclass(frozen=True)
class ReconciliationResult:
    schema_version: str
    run_id: str
    state: str
    mismatches: list = field(default_factory=list)

    def to_payload(self) -> dict:
        return {
            "schema_version": self.schema_version, "run_id": self.run_id,
            "state": self.state, "mismatches": list(self.mismatches),
        }
