"""Deterministic taker-only execution simulator for explicit synthetic intents."""
from __future__ import annotations

from decimal import Decimal

from .costs import FeeSnapshot, ShortfallScenario, embed_shortfall
from .sizing import adverse_price, round_qty_toward_zero
from .types import (Fill, InstrumentSpec, InvariantBreach, RiskDecision, Side,
                    SimulatedOrder, SyntheticIntent, decimal, logical_hash)


class ExecutionSimulator:
    def create_order(self, intent: SyntheticIntent, decision: RiskDecision,
                     reference_price: Decimal, spec: InstrumentSpec,
                     latency_ms: int) -> SimulatedOrder:
        reference_price = decimal(reference_price)
        if not decision.approved or decision.allowed_qty == 0:
            raise InvariantBreach("risk-rejected intent cannot become an order")
        if latency_ms <= 0:
            raise InvariantBreach("positive lag is required; same-close fill prohibited")
        qty = round_qty_toward_zero(abs(decision.allowed_qty), spec.step_size)
        if qty <= 0:
            raise InvariantBreach("rounded order qty is zero")
        order_id = logical_hash({
            "intent_id": intent.intent_id, "qty": qty, "price": reference_price,
            "latency_ms": latency_ms, "spec": spec.source_hash,
        })
        return SimulatedOrder(
            order_id=order_id, intent_id=intent.intent_id, trial_id=intent.trial_id,
            symbol=intent.symbol, side=intent.side, qty=qty,
            reference_price=reference_price, created_time=intent.decision_time,
            earliest_fill_time=intent.decision_time + latency_ms,
            reduce_only=intent.reduce_only,
        )

    def fill(self, order: SimulatedOrder, *, fill_time: int,
             scenario: ShortfallScenario, fee: FeeSnapshot,
             spec: InstrumentSpec, partial_fraction: Decimal = Decimal(1)) -> Fill:
        if fill_time < order.earliest_fill_time:
            raise InvariantBreach("fill precedes causal lag")
        if fee.available_time > order.created_time or fee.valid_from > order.created_time:
            raise InvariantBreach("fee snapshot was not known at decision time")
        partial_fraction = decimal(partial_fraction)
        if partial_fraction <= 0 or partial_fraction > 1:
            raise InvariantBreach("partial fraction must be in (0,1]")
        qty = round_qty_toward_zero(order.qty * partial_fraction, spec.step_size)
        if qty <= 0:
            raise InvariantBreach("partial fill rounds to zero")
        raw_price, shortfall = embed_shortfall(order.reference_price, order.side, scenario)
        price = adverse_price(raw_price, spec.tick_size, order.side)
        if order.side is Side.BUY and price < order.reference_price:
            raise InvariantBreach("buy fill became favorable")
        if order.side is Side.SELL and price > order.reference_price:
            raise InvariantBreach("sell fill became favorable")
        fill_id = logical_hash({
            "order_id": order.order_id, "qty": qty, "fill_price": price,
            "fill_time": fill_time, "fee_hash": fee.source_hash,
            "shortfall": scenario.name,
        })
        return Fill(
            fill_id=fill_id, order_id=order.order_id, trial_id=order.trial_id,
            symbol=order.symbol, side=order.side, qty=qty,
            reference_price=order.reference_price, fill_price=price,
            fill_time=fill_time, fee_rate=fee.taker_rate, liquidity="TAKER",
            shortfall=shortfall, is_partial=partial_fraction < 1,
        )
