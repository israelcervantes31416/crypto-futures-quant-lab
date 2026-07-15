"""Append-only, double-entry mechanical ledger and equity reconciliation."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Mapping

from .positions import unrealized_pnl
from .types import (InvariantBreach, LedgerStateSnapshot, Position, decimal,
                    logical_hash)


@dataclass(frozen=True)
class LedgerEntry:
    entry_id: str
    trial_id: str
    event_id: str
    timestamp: int
    account: str
    counter_account: str
    currency: str
    debit: Decimal
    credit: Decimal
    amount: Decimal
    signed_wallet_delta: Decimal
    component: str
    symbol: str | None
    source: str
    previous_hash: str | None
    record_hash: str


ALLOWED_COMPONENTS = frozenset({
    "initialization_adjustment", "realized_pnl", "fee", "funding",
    "liquidation_fee", "other_signed_cashflow",
})


class Ledger:
    def __init__(self, trial_id: str, currency: str = "USDT") -> None:
        self.trial_id = trial_id
        self.currency = currency
        self._entries: list[LedgerEntry] = []
        self._keys: set[tuple[str, str, str | None]] = set()
        self.positions: dict[str, Position] = {
            "BTCUSDT": Position("BTCUSDT"), "ETHUSDT": Position("ETHUSDT")
        }

    @property
    def entries(self) -> tuple[LedgerEntry, ...]:
        return tuple(self._entries)

    def append_cashflow(self, *, event_id: str, timestamp: int, component: str,
                        signed_amount: Decimal, symbol: str | None, source: str) -> LedgerEntry:
        signed_amount = decimal(signed_amount)
        if component not in ALLOWED_COMPONENTS:
            raise InvariantBreach("unknown ledger component")
        key = (event_id, component, symbol)
        if key in self._keys:
            raise InvariantBreach("duplicate ledger cashflow")
        amount = abs(signed_amount)
        account = "wallet" if signed_amount >= 0 else f"expense:{component}"
        counter = f"income:{component}" if signed_amount >= 0 else "wallet"
        previous = self._entries[-1].record_hash if self._entries else None
        body = {
            "trial_id": self.trial_id, "event_id": event_id, "timestamp": timestamp,
            "account": account, "counter_account": counter, "currency": self.currency,
            "debit": amount, "credit": amount, "amount": amount,
            "signed_wallet_delta": signed_amount, "component": component,
            "symbol": symbol, "source": source, "previous_hash": previous,
        }
        entry_id = logical_hash({"ledger_identity": body})
        record_hash = logical_hash({"entry_id": entry_id, **body})
        entry = LedgerEntry(entry_id=entry_id, record_hash=record_hash, **body)
        self._entries.append(entry)
        self._keys.add(key)
        return entry

    def initialize(self, amount: Decimal, timestamp: int, event_id: str = "GENESIS") -> LedgerEntry:
        if self._entries:
            raise InvariantBreach("ledger already initialized")
        amount = decimal(amount)
        if amount <= 0:
            raise InvariantBreach("initial wallet must be positive")
        return self.append_cashflow(event_id=event_id, timestamp=timestamp,
                                    component="initialization_adjustment",
                                    signed_amount=amount, symbol=None,
                                    source="D-31")

    @property
    def wallet_balance(self) -> Decimal:
        return sum((entry.signed_wallet_delta for entry in self._entries), Decimal(0))

    def set_position(self, position: Position) -> None:
        if position.symbol not in self.positions:
            raise InvariantBreach("unsupported position symbol")
        self.positions[position.symbol] = position

    def verify(self) -> None:
        previous: str | None = None
        keys: set[tuple[str, str, str | None]] = set()
        for entry in self._entries:
            key = (entry.event_id, entry.component, entry.symbol)
            if key in keys or entry.previous_hash != previous:
                raise InvariantBreach("ledger duplicate or broken chain")
            if entry.debit != entry.credit or entry.amount != abs(entry.signed_wallet_delta):
                raise InvariantBreach("ledger is not balanced")
            body = {
                "trial_id": entry.trial_id, "event_id": entry.event_id,
                "timestamp": entry.timestamp, "account": entry.account,
                "counter_account": entry.counter_account, "currency": entry.currency,
                "debit": entry.debit, "credit": entry.credit, "amount": entry.amount,
                "signed_wallet_delta": entry.signed_wallet_delta,
                "component": entry.component, "symbol": entry.symbol,
                "source": entry.source, "previous_hash": entry.previous_hash,
            }
            if logical_hash({"entry_id": entry.entry_id, **body}) != entry.record_hash:
                raise InvariantBreach("ledger entry edited")
            keys.add(key)
            previous = entry.record_hash

    def snapshot(self, *, symbol: str, timestamp: int, mark: Decimal,
                 maintenance_requirement: Decimal, specs_version: str,
                 tier_id: str, pending_cashflows: Decimal = Decimal(0)) -> LedgerStateSnapshot:
        self.verify()
        position = self.positions[symbol]
        upnl = unrealized_pnl(position, mark)
        pending = decimal(pending_cashflows)
        wallet = self.wallet_balance
        equity = wallet + upnl + pending
        return LedgerStateSnapshot(
            trial_id=self.trial_id, timestamp=timestamp, wallet_balance=wallet,
            unrealized_pnl=upnl, pending_cashflows=pending, equity=equity,
            eligible_collateral=wallet + pending, position=position, mark=mark,
            maintenance_requirement=maintenance_requirement,
            specs_version=specs_version, tier_id=tier_id,
        )

    def logical_hash(self) -> str:
        self.verify()
        return logical_hash(self._entries)

    def verify_event_links(self, valid_event_ids: set[str]) -> None:
        """Reject cashflows not backed by an event, except explicit genesis."""
        self.verify()
        orphan = [entry.entry_id for entry in self._entries
                  if entry.event_id != "GENESIS" and entry.event_id not in valid_event_ids]
        if orphan:
            raise InvariantBreach("orphan ledger entry")
