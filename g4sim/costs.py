"""Disjoint taker fee and execution-shortfall mechanics for fixtures."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .types import ConfigInvalid, Fill, Side, decimal


@dataclass(frozen=True)
class FeeSnapshot:
    taker_rate: Decimal
    venue: str
    product: str
    valid_from: int
    available_time: int
    source_hash: str
    provenance: str
    fallback: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "taker_rate", decimal(self.taker_rate))
        if self.taker_rate < 0 or not self.source_hash or not self.provenance:
            raise ConfigInvalid("fee snapshot lacks valid provenance")
        if self.fallback not in {None, "CONSERVATIVE_FEE_BACKFILL"}:
            raise ConfigInvalid("unsupported fee fallback")


@dataclass(frozen=True)
class ShortfallScenario:
    name: str
    one_way_rate: Decimal
    source: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "one_way_rate", decimal(self.one_way_rate))
        if self.name not in {"base", "adverse", "stress"} or self.one_way_rate < 0:
            raise ConfigInvalid("invalid shortfall scenario")
        if not self.source.startswith("synthetic_fixture"):
            raise ConfigInvalid("G4 shortfall must be synthetic")


def embed_shortfall(reference_price: Decimal, side: Side,
                    scenario: ShortfallScenario) -> tuple[Decimal, Decimal]:
    reference_price = decimal(reference_price)
    signed = reference_price * scenario.one_way_rate
    fill_price = reference_price + signed if side is Side.BUY else reference_price - signed
    if fill_price <= 0:
        raise ConfigInvalid("shortfall produced non-positive price")
    return fill_price, abs(signed)


def trading_fee(fill: Fill, multiplier: Decimal = Decimal(1)) -> Decimal:
    multiplier = decimal(multiplier)
    return abs(fill.qty * fill.fill_price * multiplier * fill.fee_rate)


def liquidation_fee(notional: Decimal, rate: Decimal) -> Decimal:
    notional, rate = decimal(notional), decimal(rate)
    if notional < 0 or rate < 0:
        raise ConfigInvalid("invalid liquidation fee inputs")
    return notional * rate
