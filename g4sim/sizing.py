"""Position sizing and contract-boundary rounding."""
from __future__ import annotations

from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, ROUND_DOWN

from .types import InstrumentSpec, Side, decimal


def round_qty_toward_zero(qty: Decimal, step: Decimal) -> Decimal:
    qty, step = decimal(qty), decimal(step)
    if step <= 0:
        raise ValueError("step must be positive")
    units = (abs(qty) / step).to_integral_value(rounding=ROUND_FLOOR)
    return units * step * (Decimal(-1) if qty < 0 else Decimal(1))


def adverse_price(price: Decimal, tick: Decimal, side: Side) -> Decimal:
    price, tick = decimal(price), decimal(tick)
    rounding = ROUND_CEILING if side is Side.BUY else ROUND_FLOOR
    return (price / tick).to_integral_value(rounding=rounding) * tick


def target_quantity(target_notional: Decimal, executable_price: Decimal,
                    spec: InstrumentSpec) -> Decimal:
    target_notional, executable_price = decimal(target_notional), decimal(executable_price)
    if target_notional < 0 or executable_price <= 0:
        raise ValueError("invalid sizing inputs")
    raw = target_notional / (executable_price * spec.contract_multiplier)
    qty = round_qty_toward_zero(raw, spec.step_size)
    if qty < spec.min_qty or qty > spec.max_qty:
        return Decimal(0)
    if qty * executable_price * spec.contract_multiplier < spec.min_notional:
        return Decimal(0)
    return qty


def signed_for_side(qty: Decimal, side: Side) -> Decimal:
    qty = abs(decimal(qty))
    return qty if side is Side.BUY else -qty
