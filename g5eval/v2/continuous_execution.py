"""Continuous-quantity adapter over G4 fill/cost semantics.

This module is mechanical-only. It has no market-data loader, strategy runner,
venue specs, order transport or trial registry.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from g4sim.types import Fill, Side, decimal, logical_hash
from g5eval.errors import ProtocolViolation

from .costs import fee_for_fill, fill_price
from .protocol import FEE_RATE


@dataclass(frozen=True)
class TransitionLeg:
    kind: str
    side: Side
    qty: Decimal

    def __post_init__(self) -> None:
        object.__setattr__(self, "qty", decimal(self.qty))
        if self.kind not in {"ENTRY", "INCREASE", "PARTIAL_CLOSE", "FULL_CLOSE"}:
            raise ProtocolViolation("invalid transition leg")
        if self.qty <= 0:
            raise ProtocolViolation("transition quantity must be positive")


@dataclass(frozen=True)
class ContinuousOrder:
    order_id: str
    symbol: str
    side: Side
    qty: Decimal
    reference_price: Decimal
    decision_time: int
    earliest_fill_time: int
    kind: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "qty", decimal(self.qty))
        object.__setattr__(self, "reference_price", decimal(self.reference_price))
        if self.symbol not in {"BTCUSDT", "ETHUSDT"}:
            raise ProtocolViolation("unsupported symbol")
        if self.qty <= 0 or self.reference_price <= 0:
            raise ProtocolViolation("continuous order qty/price must be positive")
        if self.earliest_fill_time <= self.decision_time:
            raise ProtocolViolation("positive causal execution lag required")


@dataclass(frozen=True)
class ContinuousFill:
    fill: Fill
    fee: Decimal
    scenario: str
    kind: str
    liquidation: bool


def plan_transition(current_qty: Decimal, target_qty: Decimal) -> tuple[TransitionLeg, ...]:
    current, target = decimal(current_qty), decimal(target_qty)
    if current == target:
        return ()
    if current == 0:
        return (TransitionLeg("ENTRY", Side.BUY if target > 0 else Side.SELL,
                              abs(target)),)
    if target == 0:
        return (TransitionLeg("FULL_CLOSE", Side.SELL if current > 0 else Side.BUY,
                              abs(current)),)
    if current * target > 0:
        delta = target - current
        kind = "INCREASE" if abs(target) > abs(current) else "PARTIAL_CLOSE"
        return (TransitionLeg(kind, Side.BUY if delta > 0 else Side.SELL,
                              abs(delta)),)
    close = TransitionLeg("FULL_CLOSE", Side.SELL if current > 0 else Side.BUY,
                          abs(current))
    entry = TransitionLeg("ENTRY", Side.BUY if target > 0 else Side.SELL,
                          abs(target))
    return close, entry


class ContinuousExecutionAdapter:
    def create_order(self, *, symbol: str, leg: TransitionLeg,
                     reference_price: Decimal, decision_time: int,
                     latency_ms: int) -> ContinuousOrder:
        if latency_ms <= 0:
            raise ProtocolViolation("same-close fill prohibited")
        order_id = logical_hash({
            "profile": "research_continuous_v2",
            "symbol": symbol,
            "kind": leg.kind,
            "side": leg.side,
            "qty": leg.qty,
            "reference_price": reference_price,
            "decision_time": decision_time,
            "latency_ms": latency_ms,
        })
        return ContinuousOrder(
            order_id=order_id, symbol=symbol, side=leg.side, qty=leg.qty,
            reference_price=reference_price, decision_time=decision_time,
            earliest_fill_time=decision_time + latency_ms, kind=leg.kind)

    def fill(self, order: ContinuousOrder, *, fill_time: int,
             scenario_name: str, partial_fraction: Decimal = Decimal(1),
             liquidation: bool = False) -> ContinuousFill:
        if fill_time < order.earliest_fill_time:
            raise ProtocolViolation("fill precedes causal execution time")
        fraction = decimal(partial_fraction)
        if fraction <= 0 or fraction > 1:
            raise ProtocolViolation("partial fraction must be in (0,1]")
        # Intentionally no tick/step/minimum or exchange rounding.
        qty = order.qty * fraction
        price, shortfall, selected = fill_price(
            order.reference_price, order.side, scenario_name,
            liquidation=liquidation)
        fill_id = logical_hash({
            "order_id": order.order_id,
            "qty": qty,
            "fill_price": price,
            "fill_time": fill_time,
            "scenario": selected,
            "liquidation": liquidation,
        })
        mechanical = Fill(
            fill_id=fill_id, order_id=order.order_id,
            trial_id="v2-candidate-mechanical-only", symbol=order.symbol,
            side=order.side, qty=qty, reference_price=order.reference_price,
            fill_price=price, fill_time=fill_time, fee_rate=FEE_RATE,
            liquidity="TAKER", shortfall=shortfall,
            is_partial=fraction < 1)
        return ContinuousFill(
            fill=mechanical, fee=fee_for_fill(mechanical), scenario=selected,
            kind=order.kind, liquidation=liquidation)
