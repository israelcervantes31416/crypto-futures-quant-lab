"""Broker simulado paper (solo MARKET; sin IDs de exchange reales).

- Órdenes MARKET simuladas; sin limit; sin partial fills.
- ``client_order_id`` determinista; una orden no puede llenarse dos veces.
- Decisión al cierre de t; fill al open de t+1 (mismo lag que el backtester).
- Sin overwrite: un id de orden/fill ya conocido es conflicto fail-closed.
- fee y slippage configurables SOLO para simulación (no representan ejecución real).
"""
from __future__ import annotations

from decimal import Decimal

from .events import (EVENT_SCHEMA_VERSION, OrderIntent, PaperFill, PaperOrder,
                     decimal_text)


class BrokerError(RuntimeError):
    pass


def client_order_id(run_id: str, symbol: str, decision_bar_open_ms: int,
                    from_exposure: int, to_exposure: int) -> str:
    return f"b6ord-{symbol}-{decision_bar_open_ms}-{from_exposure}to{to_exposure}"


def fill_id_for(order_id: str) -> str:
    return f"b6fill-{order_id}"


class PaperBroker:
    def __init__(self, run_id: str, *, interval_ms: int) -> None:
        self.run_id = run_id
        self.interval_ms = int(interval_ms)
        self.known_order_ids: set[str] = set()
        self.known_fill_ids: set[str] = set()
        self.open_orders: dict[str, PaperOrder] = {}

    def create_order(self, intent: OrderIntent) -> PaperOrder:
        order_id = client_order_id(self.run_id, intent.symbol, intent.decision_bar_open_ms,
                                   intent.from_exposure, intent.to_exposure)
        if order_id in self.known_order_ids:
            raise BrokerError(f"order already exists (overwrite not allowed): {order_id}")
        side = "BUY" if intent.to_exposure > intent.from_exposure else "SELL"
        order = PaperOrder(
            schema_version=EVENT_SCHEMA_VERSION, run_id=self.run_id,
            client_order_id=order_id, symbol=intent.symbol,
            decision_bar_open_ms=intent.decision_bar_open_ms,
            fill_bar_open_ms=intent.decision_bar_open_ms + self.interval_ms,
            from_exposure=intent.from_exposure, to_exposure=intent.to_exposure,
            side=side, reason_code=intent.reason_code,
        )
        self.known_order_ids.add(order_id)
        self.open_orders[order_id] = order
        return order

    def fill_order(self, order: PaperOrder, *, fill_price: str, fill_bar_open_ms: int,
                   turnover: Decimal, fee_cost: Decimal, slippage_cost: Decimal) -> PaperFill:
        if order.client_order_id not in self.open_orders:
            raise BrokerError(f"order is not open or already filled: {order.client_order_id}")
        if fill_bar_open_ms != order.fill_bar_open_ms:
            raise BrokerError("fill bar differs from the scheduled t+1 open")
        fill_id = fill_id_for(order.client_order_id)
        if fill_id in self.known_fill_ids:
            raise BrokerError(f"order cannot be filled twice: {order.client_order_id}")
        fill = PaperFill(
            schema_version=EVENT_SCHEMA_VERSION, run_id=self.run_id,
            client_order_id=order.client_order_id, fill_id=fill_id, symbol=order.symbol,
            fill_bar_open_ms=fill_bar_open_ms, fill_price=fill_price,
            from_exposure=order.from_exposure, to_exposure=order.to_exposure,
            turnover=decimal_text(turnover), fee_cost=decimal_text(fee_cost),
            slippage_cost=decimal_text(slippage_cost), reason_code="FILLED",
        )
        self.known_fill_ids.add(fill_id)
        del self.open_orders[order.client_order_id]
        return fill

    def cancel_order(self, order: PaperOrder) -> None:
        """Cancela una orden paper abierta sin crear fill ni mutar posición."""
        if order.client_order_id not in self.open_orders:
            raise BrokerError(
                f"order is not open or already resolved: {order.client_order_id}")
        del self.open_orders[order.client_order_id]
