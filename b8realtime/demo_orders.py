"""Canary Demo idempotente: una apertura mínima y cierre reduceOnly obligatorio."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import hashlib

import json
from pathlib import Path

from .demo_auth import canary_confirmation_present
from .demo_rest import DemoRestError, UnknownExecutionState
from .demo_user_stream import DemoUserStreamError
from .risk import RiskEngine, minimum_demo_quantity
from .state import OrderState


class DemoExecutionError(RuntimeError):
    pass


STATUS_MAP = {
    "NEW": OrderState.ACKNOWLEDGED,
    "PARTIALLY_FILLED": OrderState.PARTIALLY_FILLED,
    "FILLED": OrderState.FILLED,
    "CANCELED": OrderState.CANCELED,
    "REJECTED": OrderState.REJECTED,
    "EXPIRED": OrderState.CANCELED,
}


def _decimal(value, label: str, *, positive=False) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise DemoExecutionError(f"invalid {label}") from None
    if not result.is_finite() or (positive and result <= 0):
        raise DemoExecutionError(f"invalid {label}")
    return result


def decimal_text(value: Decimal) -> str:
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def deterministic_client_order_id(run_id: str, symbol: str, phase: str) -> str:
    if symbol not in {"BTCUSDT", "ETHUSDT"} or phase not in {"open", "close", "forced"}:
        raise DemoExecutionError("invalid client order identity inputs")
    digest = hashlib.sha256(f"{run_id}|{symbol}|{phase}".encode("utf-8")).hexdigest()[:20]
    value = f"b8-{phase[:2]}-{digest}"
    if len(value) > 36:
        raise DemoExecutionError("client order identity exceeds exchange bound")
    return value


@dataclass
class DemoOrderRecord:
    client_order_id: str
    symbol: str
    side: str
    quantity: str
    reduce_only: bool
    state: OrderState = OrderState.PLANNED
    executed_quantity: str = "0"
    exchange_order_id: str | None = None


class BinanceDemoExecution:
    """No conoce host mainnet y nunca reenvía una orden de estado desconocido."""
    def __init__(self, rest_client, user_stream, reconciler, risk: RiskEngine,
                 kill_switch, *, writer=None, consumed_marker=None) -> None:
        self.rest = rest_client
        self.user_stream = user_stream
        self.reconciler = reconciler
        self.risk = risk
        self.kill_switch = kill_switch
        self.writer = writer
        self.consumed_marker = None if consumed_marker is None else Path(consumed_marker)
        self.orders: dict[str, DemoOrderRecord] = {}
        self.fills_seen: set[str] = set()
        self.opening_submitted = False
        self.user_stream_lost = False

    def _persist_consumed(self, order: DemoOrderRecord, run_id: str) -> None:
        """Marca persistente exact-once: el intento se consume al primer submit."""
        if self.consumed_marker is None or self.consumed_marker.exists():
            return
        self.consumed_marker.parent.mkdir(parents=True, exist_ok=True)
        self.consumed_marker.write_text(json.dumps({
            "schema": "track-b-b8-demo-canary-consumed-v1",
            "run_id": run_id, "symbol": order.symbol,
            "opening_client_order_id": order.client_order_id,
            "attempts_started": 1, "rerun_allowed": False,
        }, indent=2, sort_keys=True), encoding="utf-8")

    def _record_order(self, order: DemoOrderRecord, reason: str) -> None:
        if self.writer is not None:
            self.writer.append_csv("orders.csv", {
                "client_order_id": order.client_order_id, "symbol": order.symbol,
                "side": order.side, "state": order.state.value,
                "decision_bar_open_ms": "", "fill_bar_open_ms": "",
                "reason_code": reason,
            })

    def _record_fill(self, order: DemoOrderRecord, payload: dict) -> None:
        quantity = _decimal(payload.get("executedQty", payload.get("z", "0")), "executed quantity")
        if quantity <= 0:
            return
        fill_identity = str(payload.get("orderId", payload.get("i", order.client_order_id))) + ":" + decimal_text(quantity)
        if fill_identity in self.fills_seen:
            return
        self.fills_seen.add(fill_identity)
        if self.writer is not None:
            self.writer.append_csv("fills.csv", {
                "fill_id": fill_identity, "client_order_id": order.client_order_id,
                "symbol": order.symbol, "fill_bar_open_ms": "",
                "fill_price": payload.get("avgPrice", payload.get("ap", "0")),
                "from_exposure": "", "to_exposure": "",
                "reason_code": "DEMO_FILL",
            })

    def _apply_response(self, order: DemoOrderRecord, response: dict, *, closing: bool) -> DemoOrderRecord:
        status = response.get("status", response.get("X"))
        if status not in STATUS_MAP:
            raise DemoExecutionError("unknown Demo order status")
        mapped = STATUS_MAP[status]
        order.state = OrderState.CLOSED if closing and mapped is OrderState.FILLED else mapped
        order.executed_quantity = str(response.get("executedQty", response.get("z", "0")))
        exchange_id = response.get("orderId", response.get("i"))
        order.exchange_order_id = None if exchange_id is None else str(exchange_id)
        self._record_order(order, "EXCHANGE_STATE")
        if mapped in {OrderState.PARTIALLY_FILLED, OrderState.FILLED}:
            self._record_fill(order, response)
        return order

    def _resolve_unknown(self, order: DemoOrderRecord, *, closing: bool) -> DemoOrderRecord:
        order.state = OrderState.UNKNOWN
        self._record_order(order, "UNKNOWN_QUERY_REQUIRED")
        stream_state = self.user_stream.order_update(order.client_order_id)
        if stream_state is not None:
            return self._apply_response(order, stream_state, closing=closing)
        try:
            response = self.rest.query_order(order.symbol, order.client_order_id)
        except DemoRestError:
            self.kill_switch.activate("AMBIGUOUS_DEMO_ORDER")
            raise DemoExecutionError("Demo order remains ambiguous; runtime halted") from None
        return self._apply_response(order, response, closing=closing)

    def _await_terminal(self, order: DemoOrderRecord, *, closing: bool) -> DemoOrderRecord:
        """Espera terminal por user stream con fallback REST fail-closed.

        Ante pérdida del stream tras un envío confirmado: NUNCA se reenvía la
        orden; se consulta por clientOrderId vía REST, se reconcilia position
        risk y, si queda exposición residual, se activa el kill switch para que
        el único paso posterior permitido sea el cierre reduceOnly.
        """
        try:
            update = self.user_stream.wait_for_order(order.client_order_id)
        except DemoUserStreamError:
            self.user_stream_lost = True
            self._record_order(order, "USER_STREAM_LOST_REST_FALLBACK")
            resolved = self._resolve_unknown(order, closing=closing)
            reconciled = self.reconciler.reconcile(require_flat=False)
            residual = any(
                _decimal(amount, "reconciled position") != 0
                for amount in reconciled.positions.values())
            if residual and not closing:
                self.kill_switch.activate("USER_STREAM_LOST_WITH_EXPOSURE")
            return resolved
        if update is None:
            return self._resolve_unknown(order, closing=closing)
        return self._apply_response(order, update, closing=closing)

    def submit(self, order: DemoOrderRecord, *, closing: bool = False) -> DemoOrderRecord:
        existing = self.orders.get(order.client_order_id)
        if existing is not None:
            return existing
        if not closing:
            if self.opening_submitted:
                raise DemoExecutionError("only one Demo opening is permitted")
            self.opening_submitted = True
        self.orders[order.client_order_id] = order
        order.state = OrderState.SUBMITTING if not closing else OrderState.CLOSE_PENDING
        self._record_order(order, "SUBMITTING_ONCE")
        try:
            response = self.rest.place_market_order(
                symbol=order.symbol, side=order.side, quantity=order.quantity,
                client_order_id=order.client_order_id, reduce_only=order.reduce_only)
        except UnknownExecutionState:
            return self._resolve_unknown(order, closing=closing)
        return self._apply_response(order, response, closing=closing)

    def cancel_partial(self, order: DemoOrderRecord) -> None:
        if order.state is not OrderState.PARTIALLY_FILLED:
            return
        order.state = OrderState.CANCEL_PENDING
        self._record_order(order, "PARTIAL_CANCEL_PENDING")
        response = self.rest.cancel_order(order.symbol, order.client_order_id)
        status = response.get("status")
        if status != "CANCELED":
            raise DemoExecutionError("partial Demo order cancellation not confirmed")
        order.state = OrderState.CANCELED
        self._record_order(order, "PARTIAL_REMAINDER_CANCELED")

    def forced_flat(self, *, run_id: str, symbol: str = "BTCUSDT"):
        self.rest.cancel_all(symbol)
        positions = self.rest.positions(symbol)
        amount = sum((_decimal(item.get("positionAmt", "0"), "position amount")
                      for item in positions if item.get("symbol") == symbol), Decimal("0"))
        if amount != 0:
            forced = DemoOrderRecord(
                deterministic_client_order_id(run_id, symbol, "forced"), symbol,
                "SELL" if amount > 0 else "BUY", decimal_text(abs(amount)), True)
            resolved = self.submit(forced, closing=True)
            if resolved.state not in {OrderState.CLOSED, OrderState.FILLED}:
                self._await_terminal(resolved, closing=True)
        return self.reconciler.reconcile(require_flat=True)

    @staticmethod
    def minimum_quantity(exchange_info: dict, mark_price: dict, *, symbol="BTCUSDT") -> Decimal:
        symbols = [item for item in exchange_info.get("symbols", []) if item.get("symbol") == symbol]
        if len(symbols) != 1:
            raise DemoExecutionError(f"{symbol} exchange filters unavailable")
        filters = {item.get("filterType"): item for item in symbols[0].get("filters", [])}
        lot = filters.get("LOT_SIZE") or {}
        minimum = filters.get("MIN_NOTIONAL") or filters.get("NOTIONAL") or {}
        min_notional = minimum.get("notional", minimum.get("minNotional"))
        if min_notional is None:
            raise DemoExecutionError("Demo minNotional filter unavailable")
        price = _decimal(mark_price.get("markPrice"), "mark price", positive=True)
        return minimum_demo_quantity(
            price=price, min_qty=_decimal(lot.get("minQty"), "minQty", positive=True),
            step_size=_decimal(lot.get("stepSize"), "stepSize", positive=True),
            min_notional=_decimal(min_notional, "minNotional", positive=True),
            hard_cap=Decimal("25"),
        )

    def run_canary(self, *, run_id: str, armed: bool, symbol: str = "BTCUSDT") -> dict:
        if symbol not in {"BTCUSDT", "ETHUSDT"}:
            raise DemoExecutionError("unapproved Demo canary symbol")
        if self.consumed_marker is not None and self.consumed_marker.exists():
            raise DemoExecutionError(
                "Demo canary exact-once slot already consumed; rerun prohibited")
        if not armed or not canary_confirmation_present():
            raise DemoExecutionError("Demo canary lacks both explicit local confirmations")
        if self.kill_switch.active:
            raise DemoExecutionError("kill switch is active")
        position_mode = self.rest.position_mode().get("dualSidePosition")
        if position_mode not in {False, "false"}:
            raise DemoExecutionError("Demo account must already use one-way position mode")
        initial = self.reconciler.reconcile(require_flat=True)
        if initial.status != "PASS" or not self.user_stream.healthy:
            raise DemoExecutionError("Demo canary initial reconciliation/stream precondition failed")
        self.rest.set_leverage_one(symbol)
        self.rest.set_isolated(symbol)
        quantity = self.minimum_quantity(
            self.rest.exchange_info(), self.rest.mark_price(symbol), symbol=symbol)
        notional = quantity * _decimal(self.rest.mark_price(symbol).get("markPrice"), "mark price", positive=True)
        self.risk.authorize(symbol=symbol, notional=notional, risk_increasing=True,
                            stale=False, gap_open=False)
        opening = DemoOrderRecord(
            deterministic_client_order_id(run_id, symbol, "open"),
            symbol, "BUY", decimal_text(quantity), False)
        self._persist_consumed(opening, run_id)
        opening = self.submit(opening)
        if opening.state is OrderState.ACKNOWLEDGED:
            opening = self._await_terminal(opening, closing=False)
        if opening.state is OrderState.PARTIALLY_FILLED:
            self.cancel_partial(opening)
        executed = _decimal(opening.executed_quantity, "opening executed quantity")
        if executed <= 0:
            raise DemoExecutionError("Demo opening produced no confirmed fill")
        self.risk.record(symbol=symbol, risk_increasing=True, filled=True)
        closing = DemoOrderRecord(
            deterministic_client_order_id(run_id, symbol, "close"),
            symbol, "SELL", decimal_text(executed), True)
        closing = self.submit(closing, closing=True)
        if closing.state not in {OrderState.CLOSED, OrderState.FILLED}:
            closing = self._await_terminal(closing, closing=True)
        final = self.reconciler.reconcile(require_flat=True)
        if final.status != "PASS":
            self.kill_switch.activate("DEMO_FORCED_FLAT_REQUIRED")
            self.forced_flat(run_id=run_id, symbol=symbol)
            raise DemoExecutionError("Demo canary did not finish flat")
        self.risk.record(symbol=symbol, risk_increasing=False, filled=True)
        return {
            "state": "COMPLETE", "symbol": symbol,
            "quantity": decimal_text(quantity), "notional": decimal_text(notional),
            "opening_state": opening.state.value, "closing_state": closing.state.value,
            "final_reconciliation": final.to_record(), "real_money_used": False,
            "user_stream_lost": self.user_stream_lost,
        }
