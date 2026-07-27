"""Durable exact-once order and position lifecycle for B21.3."""
from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from decimal import Decimal

from .config import canonical_json_bytes
from .state import Journal

NORMAL_STATES = (
    "SIGNAL",
    "DECISION",
    "ORDER_INTENT",
    "ORDER_SUBMITTED",
    "ACKNOWLEDGED",
    "PARTIALLY_FILLED",
    "FILLED",
    "PROTECTION_PENDING",
    "PROTECTED",
    "MANAGED",
    "EXIT_PENDING",
    "CLOSED",
    "RECONCILED",
)
EXCEPTION_STATES = frozenset({
    "SUBMISSION_UNKNOWN",
    "PARTIAL_UNKNOWN",
    "PROTECTION_FAILED",
    "EXIT_UNKNOWN",
    "EXCHANGE_ONLY_POSITION",
    "LOCAL_ONLY_POSITION",
    "ORPHAN_NORMAL_ORDER",
    "ORPHAN_ALGO_ORDER",
    "SIBLING_CANCEL_PENDING",
})
ALL_STATES = frozenset(NORMAL_STATES) | EXCEPTION_STATES

_ALLOWED = {
    "SIGNAL": {"DECISION"},
    "DECISION": {"ORDER_INTENT"},
    "ORDER_INTENT": {"ORDER_SUBMITTED", "SUBMISSION_UNKNOWN"},
    "ORDER_SUBMITTED": {
        "ACKNOWLEDGED", "PARTIALLY_FILLED", "FILLED",
        "SUBMISSION_UNKNOWN",
    },
    "ACKNOWLEDGED": {
        "PARTIALLY_FILLED", "FILLED", "SUBMISSION_UNKNOWN",
    },
    "PARTIALLY_FILLED": {
        "PARTIALLY_FILLED", "FILLED", "PARTIAL_UNKNOWN",
    },
    "FILLED": {"PROTECTION_PENDING", "EXIT_PENDING"},
    "PROTECTION_PENDING": {"PROTECTED", "PROTECTION_FAILED"},
    "PROTECTED": {
        "MANAGED", "EXIT_PENDING", "SIBLING_CANCEL_PENDING",
        "PROTECTION_FAILED",
    },
    "MANAGED": {
        "MANAGED", "EXIT_PENDING", "SIBLING_CANCEL_PENDING",
        "PROTECTION_FAILED",
    },
    "EXIT_PENDING": {
        "EXIT_PENDING", "CLOSED", "EXIT_UNKNOWN",
        "SIBLING_CANCEL_PENDING",
    },
    "SIBLING_CANCEL_PENDING": {
        "CLOSED", "RECONCILED", "SIBLING_CANCEL_PENDING",
    },
    "CLOSED": {"RECONCILED", "SIBLING_CANCEL_PENDING"},
    "RECONCILED": set(),
    "SUBMISSION_UNKNOWN": {
        "ORDER_SUBMITTED", "ACKNOWLEDGED", "PARTIALLY_FILLED",
        "FILLED", "RECONCILED",
    },
    "PARTIAL_UNKNOWN": {
        "PARTIALLY_FILLED", "FILLED", "EXIT_PENDING", "RECONCILED",
    },
    "PROTECTION_FAILED": {
        "PROTECTION_PENDING", "PROTECTED", "EXIT_PENDING",
        "EXIT_UNKNOWN", "RECONCILED",
    },
    "EXIT_UNKNOWN": {
        "EXIT_PENDING", "CLOSED", "PROTECTED", "RECONCILED",
    },
    "EXCHANGE_ONLY_POSITION": {
        "PROTECTION_PENDING", "PROTECTED", "EXIT_PENDING", "RECONCILED",
    },
    "LOCAL_ONLY_POSITION": {"RECONCILED"},
    "ORPHAN_NORMAL_ORDER": {"RECONCILED"},
    "ORPHAN_ALGO_ORDER": {"RECONCILED"},
}


#: Read-only view of the legal transitions, so callers can ask what is legal
#: instead of assuming.  Assuming produced a LifecycleError on the first real
#: protection repair.
LIFECYCLE_TRANSITIONS = {
    state: frozenset(targets) for state, targets in _ALLOWED.items()}


class LifecycleError(RuntimeError):
    pass


def _decimal_text(value) -> str:
    return format(Decimal(str(value)), "f")


def _event_id(trade_id: str, current: str, target: str,
              exchange_event_id: str, payload: dict) -> str:
    digest = hashlib.sha256(canonical_json_bytes({
        "trade_id": trade_id,
        "from": current,
        "to": target,
        "exchange_event_id": exchange_event_id,
        "payload": payload,
    })).hexdigest()
    return f"lifecycle-{digest[:28]}"


@dataclass
class LifecycleRecord:
    trade_id: str
    symbol: str
    side: str
    state: str = "SIGNAL"
    normal_client_ids: list[str] = field(default_factory=list)
    normal_order_ids: list[str] = field(default_factory=list)
    algo_client_ids: list[str] = field(default_factory=list)
    algo_order_ids: list[str] = field(default_factory=list)
    stop_client_algo_id: str | None = None
    take_profit_client_algo_id: str | None = None
    decision_id: str | None = None
    active_intent_id: str | None = None
    first_fill_ms: int = 0
    entry_price: str = "0"
    initial_risk_usdt: str = "0"
    entry_regime: str = "UNCLASSIFIED"
    engine: str = "B21_3_OPERATIONAL_CHAMPION"
    leverage_level: int = 1
    leverage: int = 2
    risk_fraction: str = "0.0035"
    maximum_notional_fraction: str = "0.125"
    initial_margin_usdt: str = "0"
    cumulative_filled_quantity: str = "0"
    cumulative_quote: str = "0"
    commission: str = "0"
    realized_pnl: str = "0"
    funding: str = "0"
    last_exchange_event_id: str | None = None
    updated_ms: int = 0

    def snapshot(self) -> dict:
        return asdict(self)

    @classmethod
    def restore(cls, value: dict) -> "LifecycleRecord":
        record = cls(**value)
        if record.state not in ALL_STATES:
            raise LifecycleError("checkpoint lifecycle state is invalid")
        for name in (
            "cumulative_filled_quantity", "cumulative_quote",
            "commission", "realized_pnl", "funding",
            "entry_price", "initial_risk_usdt",
            "risk_fraction", "maximum_notional_fraction",
            "initial_margin_usdt",
        ):
            Decimal(str(getattr(record, name)))
        if (
            not 0 <= int(record.leverage_level) <= 5
            or not 1 <= int(record.leverage) <= 6
        ):
            raise LifecycleError("adaptive leverage state is invalid")
        return record


class LifecycleBook:
    def __init__(self, journal: Journal, *, now_ms) -> None:
        self.journal = journal
        self.now_ms = now_ms
        self.records: dict[str, LifecycleRecord] = {}

    def create(self, *, trade_id: str, symbol: str, side: str,
               exchange_event_id: str) -> LifecycleRecord:
        if trade_id in self.records:
            return self.records[trade_id]
        if side not in {"LONG", "SHORT"} or not symbol:
            raise LifecycleError("invalid lifecycle identity")
        record = LifecycleRecord(
            trade_id=trade_id, symbol=symbol, side=side,
            updated_ms=int(self.now_ms()))
        event_id = _event_id(
            trade_id, "", "SIGNAL", exchange_event_id,
            {"symbol": symbol, "side": side})
        if event_id not in self.journal.event_ids:
            self.journal.append(
                "LIFECYCLE", event_id, record.updated_ms, {
                    "trade_id": trade_id,
                    "from": None,
                    "to": "SIGNAL",
                    "exchange_event_id": exchange_event_id,
                    "symbol": symbol,
                    "side": side,
                })
        self.records[trade_id] = record
        return record

    def transition(self, trade_id: str, target: str, *,
                   exchange_event_id: str, payload: dict | None = None
                   ) -> LifecycleRecord:
        record = self.records[trade_id]
        if target not in ALL_STATES:
            raise LifecycleError(f"unknown lifecycle target {target}")
        values = dict(payload or {})
        event_id = _event_id(
            trade_id, record.state, target, exchange_event_id, values)
        if event_id in self.journal.event_ids:
            return record
        if target not in _ALLOWED.get(record.state, set()):
            raise LifecycleError(
                f"invalid lifecycle transition {record.state}->{target}")
        timestamp = int(self.now_ms())
        self.journal.append(
            "LIFECYCLE", event_id, timestamp, {
                "trade_id": trade_id,
                "from": record.state,
                "to": target,
                "exchange_event_id": exchange_event_id,
                **values,
            })
        record.state = target
        record.last_exchange_event_id = exchange_event_id
        record.updated_ms = timestamp
        self._merge(record, values)
        return record

    @staticmethod
    def _merge(record: LifecycleRecord, values: dict) -> None:
        list_fields = {
            "normal_client_id": "normal_client_ids",
            "normal_order_id": "normal_order_ids",
            "client_algo_id": "algo_client_ids",
            "algo_id": "algo_order_ids",
        }
        for source, target in list_fields.items():
            raw = values.get(source)
            destination = getattr(record, target)
            if raw not in (None, "") and str(raw) not in destination:
                destination.append(str(raw))
        for name in ("stop_client_algo_id", "take_profit_client_algo_id"):
            if values.get(name):
                setattr(record, name, str(values[name]))
        for name in (
            "decision_id", "active_intent_id",
            "entry_regime", "engine",
        ):
            if values.get(name) is not None:
                setattr(record, name, str(values[name]))
        if values.get("first_fill_ms") is not None:
            record.first_fill_ms = int(values["first_fill_ms"])
        for name in ("leverage_level", "leverage"):
            if values.get(name) is not None:
                setattr(record, name, int(values[name]))
        for name in (
            "cumulative_filled_quantity", "cumulative_quote",
            "commission", "realized_pnl", "funding",
            "entry_price", "initial_risk_usdt",
            "risk_fraction", "maximum_notional_fraction",
            "initial_margin_usdt",
        ):
            if name in values:
                setattr(record, name, _decimal_text(values[name]))

    def apply_cumulative_fill(self, trade_id: str, *,
                              cumulative_quantity,
                              cumulative_quote,
                              commission,
                              realized_pnl,
                              filled: bool = False,
                              exchange_event_id: str) -> dict:
        record = self.records[trade_id]
        old_qty = Decimal(record.cumulative_filled_quantity)
        old_quote = Decimal(record.cumulative_quote)
        old_commission = Decimal(record.commission)
        old_realized = Decimal(record.realized_pnl)
        new_qty = Decimal(str(cumulative_quantity))
        new_quote = Decimal(str(cumulative_quote))
        new_commission = Decimal(str(commission))
        new_realized = Decimal(str(realized_pnl))
        if (
            new_qty < old_qty
            or new_quote < old_quote
            or new_commission < old_commission
        ):
            raise LifecycleError("cumulative execution values regressed")
        if exchange_event_id == record.last_exchange_event_id:
            return {
                "duplicate": True,
                "delta_quantity": "0",
                "delta_quote": "0",
                "delta_commission": "0",
                "delta_realized_pnl": "0",
            }
        target = "FILLED" if filled and new_qty > 0 and record.state in {
            "ORDER_SUBMITTED", "ACKNOWLEDGED", "PARTIALLY_FILLED",
            "SUBMISSION_UNKNOWN", "PARTIAL_UNKNOWN",
        } else "PARTIALLY_FILLED"
        values = {
            "cumulative_filled_quantity": _decimal_text(new_qty),
            "cumulative_quote": _decimal_text(new_quote),
            "commission": _decimal_text(new_commission),
            "realized_pnl": _decimal_text(new_realized),
        }
        if old_qty == 0 and new_qty > 0:
            values["first_fill_ms"] = int(self.now_ms())
        if new_qty > 0:
            values["entry_price"] = _decimal_text(new_quote / new_qty)
        self.transition(
            trade_id, target, exchange_event_id=exchange_event_id,
            payload=values)
        return {
            "duplicate": False,
            "delta_quantity": _decimal_text(new_qty - old_qty),
            "delta_quote": _decimal_text(new_quote - old_quote),
            "delta_commission": _decimal_text(new_commission - old_commission),
            "delta_realized_pnl": _decimal_text(new_realized - old_realized),
        }

    def snapshot(self) -> dict:
        return {
            key: record.snapshot()
            for key, record in sorted(self.records.items())
        }

    def restore(self, value: dict) -> None:
        restored = {}
        for trade_id, payload in (value or {}).items():
            record = LifecycleRecord.restore(dict(payload))
            if record.trade_id != trade_id:
                raise LifecycleError("checkpoint lifecycle identity mismatch")
            restored[trade_id] = record
        self.records = restored

    def replay(self, records: list[dict]) -> None:
        """Rebuild lifecycle mutations durably written after checkpoint."""
        for journal_record in records:
            kind = str(journal_record.get("kind", ""))
            payload = dict(journal_record.get("payload") or {})
            timestamp = int(journal_record.get("timestamp_ms", 0))
            if kind == "LIFECYCLE":
                trade_id = str(payload.get("trade_id", ""))
                target = str(payload.get("to", ""))
                source = payload.get("from")
                if not target:
                    # Not an order-state transition (B21.3.2 position actions
                    # use their own POSITION_ACTION kind, but stay tolerant of
                    # any LIFECYCLE record that carries no target state).
                    continue
                if target == "SIGNAL" and trade_id not in self.records:
                    self.records[trade_id] = LifecycleRecord(
                        trade_id=trade_id,
                        symbol=str(payload.get("symbol", "")),
                        side=str(payload.get("side", "")),
                        updated_ms=timestamp,
                        last_exchange_event_id=str(
                            payload.get("exchange_event_id", "")),
                    )
                    continue
                record = self.records.get(trade_id)
                if record is None:
                    raise LifecycleError(
                        "journal lifecycle continuation lacks origin")
                if record.state == target:
                    continue
                if record.state != source or target not in _ALLOWED.get(
                        record.state, set()
                ):
                    raise LifecycleError(
                        "journal lifecycle transition is inconsistent")
                record.state = target
                record.last_exchange_event_id = str(
                    payload.get("exchange_event_id", ""))
                record.updated_ms = timestamp
                self._merge(record, payload)
                continue
            if kind not in {"ORDER_INTENT", "ORDER_ACK"}:
                continue
            intent_id = payload.get("intent_id")
            domain = str(payload.get("domain", "NORMAL"))
            for record in self.records.values():
                if intent_id not in {
                    record.active_intent_id, record.decision_id
                }:
                    continue
                if domain == "ALGO":
                    client_id = (
                        payload.get("client_algo_id")
                        or journal_record.get("event_id"))
                    order_id = payload.get("algo_id")
                    if (
                        client_id
                        and str(client_id).startswith("b21-3-")
                        and str(client_id) not in record.algo_client_ids
                    ):
                        record.algo_client_ids.append(str(client_id))
                    if (
                        order_id not in (None, "")
                        and str(order_id) not in record.algo_order_ids
                    ):
                        record.algo_order_ids.append(str(order_id))
                else:
                    client_id = (
                        payload.get("client_order_id")
                        or journal_record.get("event_id"))
                    order_id = payload.get("order_id")
                    if (
                        client_id
                        and str(client_id).startswith("b21-3-")
                        and str(client_id) not in record.normal_client_ids
                    ):
                        record.normal_client_ids.append(str(client_id))
                    if (
                        order_id not in (None, "")
                        and str(order_id) not in record.normal_order_ids
                    ):
                        record.normal_order_ids.append(str(order_id))
