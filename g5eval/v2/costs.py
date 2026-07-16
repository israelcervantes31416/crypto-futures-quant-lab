"""V2 candidate cost adapter reusing the G4 shortfall and fee mechanics."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from g4sim.costs import embed_shortfall, trading_fee
from g4sim.types import Fill, Side, decimal
from g5eval.errors import ProtocolViolation

from .protocol import FEE_RATE, SHORTFALLS


@dataclass(frozen=True)
class CandidateScenario:
    name: str
    one_way_rate: Decimal

    def __post_init__(self) -> None:
        object.__setattr__(self, "one_way_rate", decimal(self.one_way_rate))
        if self.name not in SHORTFALLS or self.one_way_rate != SHORTFALLS[self.name]:
            raise ProtocolViolation("only the ratification-pending scenario set exists")


def scenario(name: str, *, liquidation: bool = False) -> CandidateScenario:
    selected = "stress" if liquidation else name
    try:
        rate = SHORTFALLS[selected]
    except KeyError as exc:
        raise ProtocolViolation(f"unknown shortfall scenario: {selected}") from exc
    return CandidateScenario(selected, rate)


def fill_price(reference_price: Decimal, side: Side, scenario_name: str,
               *, liquidation: bool = False) -> tuple[Decimal, Decimal, str]:
    selected = scenario(scenario_name, liquidation=liquidation)
    # G4's exact semantic: reference × (1±rate), without tick rounding here.
    price, amount = embed_shortfall(reference_price, side, selected)  # type: ignore[arg-type]
    return price, amount, selected.name


def fee_for_fill(fill: Fill) -> Decimal:
    if fill.fee_rate != FEE_RATE:
        raise ProtocolViolation("v2 fee must be exactly 0.0005")
    return trading_fee(fill)
