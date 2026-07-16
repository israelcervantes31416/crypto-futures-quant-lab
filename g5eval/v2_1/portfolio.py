"""Continuous-Decimal multi-symbol portfolio ledger for v2.1."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from functools import wraps
from copy import deepcopy

from g5eval.errors import ProtocolViolation

from . import protocol
from .canonical import logical_hash


class MissingCausalPrice(ProtocolViolation):
    pass


def frozen_decimal(method):
    @wraps(method)
    def wrapped(*args, **kwargs):
        with protocol.decimal_scope():
            return method(*args, **kwargs)
    return wrapped


@dataclass(frozen=True)
class Position:
    symbol: str
    quantity: Decimal = Decimal(0)
    average_entry: Decimal = Decimal(0)


@dataclass(frozen=True)
class FillRecord:
    fill_id: str
    symbol: str
    side: str
    quantity: Decimal
    reference_price: Decimal
    fill_price: Decimal
    reference_event_time: int
    decision_time: int
    fill_time: int
    scenario: str
    kind: str
    fee: Decimal
    shortfall_cost: Decimal
    realized_pnl: Decimal
    position_before: Decimal
    position_after: Decimal


@dataclass(frozen=True)
class FundingRecord:
    record_id: str
    symbol: str
    event_time: int
    rate: Decimal
    mark_price: Decimal | None
    position_before: Decimal
    signed_cashflow: Decimal


@dataclass(frozen=True)
class EquitySnapshot:
    timestamp: int
    wallet_balance: Decimal
    realized_pnl: Decimal
    unrealized_pnl: Decimal
    fees: Decimal
    funding: Decimal
    equity: Decimal
    gross_notional: Decimal
    gross_multiple: Decimal
    marks: dict[str, Decimal]


def _sign(value: Decimal) -> Decimal:
    return Decimal(1) if value > 0 else Decimal(-1) if value < 0 else Decimal(0)


class PortfolioLedger:
    def __init__(self, trial_id: str, initial_wallet: Decimal = protocol.INITIAL_WALLET) -> None:
        self.trial_id = trial_id
        self.initial_wallet = Decimal(initial_wallet)
        self.positions = {symbol: Position(symbol) for symbol in protocol.SYMBOLS}
        self.realized_pnl = Decimal(0)
        self.fees = Decimal(0)
        self.funding = Decimal(0)
        self.fills: list[FillRecord] = []
        self.funding_records: list[FundingRecord] = []
        self._funding_ids: set[str] = set()

    @property
    @frozen_decimal
    def wallet_balance(self) -> Decimal:
        return self.initial_wallet + self.realized_pnl - self.fees + self.funding

    def clone(self) -> "PortfolioLedger":
        return deepcopy(self)

    @frozen_decimal
    def _apply_position_delta(self, symbol: str, signed_delta: Decimal,
                              fill_price: Decimal) -> tuple[Decimal, Decimal, Decimal]:
        before = self.positions[symbol]
        old, delta = before.quantity, Decimal(signed_delta)
        if delta == 0:
            raise ProtocolViolation("zero fill quantity")
        if old == 0 or old * delta > 0:
            total = abs(old) + abs(delta)
            average = ((abs(old) * before.average_entry + abs(delta) * fill_price)
                       / total)
            after_qty = old + delta
            realized = Decimal(0)
        else:
            closed = min(abs(old), abs(delta))
            realized = closed * (fill_price - before.average_entry) * _sign(old)
            after_qty = old + delta
            if after_qty == 0:
                average = Decimal(0)
            elif old * after_qty > 0:
                average = before.average_entry
            else:
                average = fill_price
        self.positions[symbol] = Position(symbol, after_qty, average)
        return old, after_qty, realized

    @frozen_decimal
    def execute(self, *, symbol: str, signed_delta: Decimal,
                reference_price: Decimal, reference_event_time: int,
                decision_time: int, fill_time: int, scenario: str, kind: str,
                liquidation: bool = False) -> FillRecord:
        if symbol not in protocol.SYMBOLS:
            raise ProtocolViolation("unsupported symbol")
        if (reference_event_time <= decision_time or
                fill_time < reference_event_time):
            raise ProtocolViolation("invalid causal fill timestamps")
        if scenario not in protocol.SCENARIOS:
            raise ProtocolViolation("unknown scenario")
        delta = Decimal(signed_delta)
        reference = Decimal(reference_price)
        if delta == 0 or reference <= 0:
            raise ProtocolViolation("fill requires non-zero quantity and positive price")
        selected = "stress" if liquidation else scenario
        rate = protocol.SHORTFALL[selected]
        side = "BUY" if delta > 0 else "SELL"
        fill_price = reference * (Decimal(1) + rate if delta > 0 else Decimal(1) - rate)
        quantity = abs(delta)
        fee = quantity * fill_price * protocol.FEE
        shortfall_cost = quantity * abs(fill_price - reference)
        before, after, realized = self._apply_position_delta(symbol, delta, fill_price)
        self.realized_pnl += realized
        self.fees += fee
        body = {
            "trial_id": self.trial_id, "symbol": symbol, "side": side,
            "quantity": quantity, "reference_price": reference,
            "fill_price": fill_price, "reference_event_time": reference_event_time,
            "decision_time": decision_time, "fill_time": fill_time,
            "scenario": selected, "kind": kind,
            "sequence": len(self.fills),
        }
        record = FillRecord(
            fill_id=logical_hash(body), symbol=symbol, side=side,
            quantity=quantity, reference_price=reference, fill_price=fill_price,
            reference_event_time=reference_event_time, decision_time=decision_time,
            fill_time=fill_time,
            scenario=selected, kind=kind, fee=fee,
            shortfall_cost=shortfall_cost, realized_pnl=realized,
            position_before=before, position_after=after)
        self.fills.append(record)
        return record

    @frozen_decimal
    def settle_funding(self, *, record_id: str, symbol: str, event_time: int,
                       rate: Decimal, mark_price: Decimal | None) -> FundingRecord:
        if record_id in self._funding_ids:
            raise ProtocolViolation("duplicate funding settlement")
        position = self.positions[symbol].quantity
        mark = None if mark_price is None else Decimal(mark_price)
        if position != 0 and (mark is None or mark <= 0):
            raise MissingCausalPrice("open position has no settlement mark")
        cashflow = (Decimal(0) if position == 0 else
                    -_sign(position) * abs(position) * mark * Decimal(rate))
        self.funding += cashflow
        result = FundingRecord(record_id, symbol, event_time, Decimal(rate), mark,
                               position, cashflow)
        self.funding_records.append(result)
        self._funding_ids.add(record_id)
        return result

    @frozen_decimal
    def unrealized(self, marks: dict[str, Decimal]) -> Decimal:
        total = Decimal(0)
        for symbol, position in self.positions.items():
            if position.quantity == 0:
                continue
            mark = marks.get(symbol)
            if mark is None or mark <= 0:
                raise MissingCausalPrice(f"missing causal mark for {symbol}")
            total += position.quantity * (mark - position.average_entry)
        return total

    @frozen_decimal
    def snapshot(self, timestamp: int, marks: dict[str, Decimal],
                 *, require_all_marks: bool = True) -> EquitySnapshot:
        if require_all_marks and any(symbol not in marks for symbol in protocol.SYMBOLS):
            raise MissingCausalPrice("both portfolio marks are required")
        unrealized = self.unrealized(marks)
        wallet = self.wallet_balance
        equity = wallet + unrealized
        gross = sum((abs(position.quantity) * marks[position.symbol]
                     for position in self.positions.values()
                     if position.quantity != 0), Decimal(0))
        if equity <= 0:
            raise ProtocolViolation("portfolio equity is non-positive")
        multiple = Decimal(0) if gross == 0 else gross / equity
        # Two independent forms of the accounting identity.
        decomposition = ((self.initial_wallet + self.realized_pnl
                          - self.fees + self.funding) + unrealized)
        if equity != decomposition or wallet != (
                self.initial_wallet + self.realized_pnl - self.fees + self.funding):
            raise ProtocolViolation("Decimal portfolio identity drift")
        return EquitySnapshot(timestamp, wallet, self.realized_pnl, unrealized,
                              self.fees, self.funding, equity, gross, multiple,
                              dict(marks))

    @frozen_decimal
    def isolated_equity(self, symbol: str, mark: Decimal) -> Decimal:
        position = self.positions[symbol]
        if position.quantity == 0:
            return Decimal(0)
        initial_margin = abs(position.quantity) * position.average_entry / protocol.MARGIN_LEVERAGE
        return initial_margin + position.quantity * (Decimal(mark) - position.average_entry)

    def liquidation_breached(self, symbol: str, mark: Decimal) -> bool:
        position = self.positions[symbol]
        return position.quantity != 0 and self.isolated_equity(symbol, mark) <= 0

    @frozen_decimal
    def initial_margin_total(self) -> Decimal:
        return sum((abs(position.quantity) * position.average_entry /
                    protocol.MARGIN_LEVERAGE
                    for position in self.positions.values()), Decimal(0))

    @frozen_decimal
    def liquidation_distance(self, symbol: str, mark: Decimal) -> Decimal | None:
        position = self.positions[symbol]
        mark = Decimal(mark)
        if position.quantity == 0:
            return None
        liquidation = (position.average_entry / Decimal(2)
                       if position.quantity > 0
                       else position.average_entry * Decimal("1.5"))
        return abs(mark - liquidation) / mark

    def logical_hash(self) -> str:
        return logical_hash({
            "trial_id": self.trial_id,
            "initial_wallet": self.initial_wallet,
            "positions": self.positions,
            "realized_pnl": self.realized_pnl,
            "fees": self.fees,
            "funding": self.funding,
            "fills": self.fills,
            "funding_records": self.funding_records,
        })
