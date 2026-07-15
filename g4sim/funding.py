"""Exact-once contractual funding cashflows for synthetic schedules."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .types import DataInvalid, Position, decimal


@dataclass(frozen=True)
class FundingSettlement:
    settlement_id: str
    symbol: str
    funding_time: int
    available_time: int
    rate: Decimal
    mark: Decimal
    source_hash: str
    source: str = "synthetic_fixture"

    def __post_init__(self) -> None:
        object.__setattr__(self, "rate", decimal(self.rate))
        object.__setattr__(self, "mark", decimal(self.mark))
        if self.mark <= 0 or self.available_time > self.funding_time:
            raise DataInvalid("invalid funding settlement timing/mark")
        if self.source != "synthetic_fixture" or not self.source_hash:
            raise DataInvalid("funding provenance must be synthetic and hashed")


def funding_cashflow(position: Position, settlement: FundingSettlement) -> Decimal:
    if position.symbol != settlement.symbol:
        raise DataInvalid("funding symbol mismatch")
    if position.signed_qty == 0:
        return Decimal(0)
    return -(position.signed_qty * settlement.mark * position.multiplier * settlement.rate)


class FundingBook:
    def __init__(self, applied_ids: tuple[str, ...] = ()) -> None:
        if len(applied_ids) != len(set(applied_ids)):
            raise DataInvalid("duplicate funding settlement in restored state")
        self._applied: set[str] = set(applied_ids)

    def apply(self, position: Position, settlement: FundingSettlement) -> Decimal:
        if settlement.settlement_id in self._applied:
            raise DataInvalid("duplicate funding settlement")
        value = funding_cashflow(position, settlement)
        self._applied.add(settlement.settlement_id)
        return value

    def has_applied(self, settlement_id: str) -> bool:
        return settlement_id in self._applied

    def checkpoint(self) -> tuple[str, ...]:
        """Return the deterministic exact-once state persisted at a boundary."""
        return tuple(sorted(self._applied))
