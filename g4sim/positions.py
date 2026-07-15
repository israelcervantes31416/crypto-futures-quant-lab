"""Mechanical position accounting for linear perpetual fixtures."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .types import Fill, InvariantBreach, Position, Side, decimal


@dataclass(frozen=True)
class PositionUpdate:
    before: Position
    after: Position
    realized_pnl: Decimal
    closed_qty: Decimal
    opened_qty: Decimal


def unrealized_pnl(position: Position, mark: Decimal) -> Decimal:
    mark = decimal(mark)
    if mark <= 0:
        raise InvariantBreach("mark must be positive")
    if position.signed_qty == 0:
        return Decimal(0)
    return position.signed_qty * (mark - position.average_entry) * position.multiplier


def apply_fill(position: Position, fill: Fill) -> PositionUpdate:
    if position.symbol != fill.symbol:
        raise InvariantBreach("fill/position symbol mismatch")
    delta = fill.qty if fill.side is Side.BUY else -fill.qty
    old = position.signed_qty
    multiplier = position.multiplier
    if old == 0 or old * delta > 0:
        new_qty = old + delta
        total_abs = abs(old) + abs(delta)
        average = ((abs(old) * position.average_entry + abs(delta) * fill.fill_price)
                   / total_abs)
        after = Position(position.symbol, new_qty, average, multiplier)
        return PositionUpdate(position, after, Decimal(0), Decimal(0), abs(delta))

    closed = min(abs(old), abs(delta))
    old_sign = Decimal(1) if old > 0 else Decimal(-1)
    realized = closed * (fill.fill_price - position.average_entry) * old_sign * multiplier
    new_qty = old + delta
    if new_qty == 0:
        average = Decimal(0)
        opened = Decimal(0)
    elif old * new_qty > 0:
        average = position.average_entry
        opened = Decimal(0)
    else:
        average = fill.fill_price
        opened = abs(new_qty)
    after = Position(position.symbol, new_qty, average, multiplier)
    return PositionUpdate(position, after, realized, closed, opened)
