"""Immutable pre-breach liquidation evaluation; fees are downstream only."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .margin import MaintenanceTier
from .types import LedgerStateSnapshot, ModelUnsupported, decimal


@dataclass(frozen=True)
class LiquidationAssessment:
    breached: bool
    liquidation_price: Decimal | None
    distance: Decimal | None
    action: str
    snapshot_hash: str


def liquidation_price(*, signed_qty: Decimal, entry_price: Decimal,
                      isolated_margin: Decimal, multiplier: Decimal,
                      tier: MaintenanceTier) -> Decimal | None:
    qty, entry = decimal(signed_qty), decimal(entry_price)
    margin, multiplier = decimal(isolated_margin), decimal(multiplier)
    if qty == 0:
        return None
    q = abs(qty) * multiplier
    if qty > 0:
        denominator = q * (Decimal(1) - tier.maintenance_rate)
        if denominator <= 0:
            raise ModelUnsupported("unsupported long maintenance rate")
        price = (q * entry - margin - tier.maintenance_amount) / denominator
    else:
        denominator = q * (Decimal(1) + tier.maintenance_rate)
        price = (margin + q * entry + tier.maintenance_amount) / denominator
    return max(Decimal(0), price)


def liquidation_distance(mark: Decimal, liquidation: Decimal | None) -> Decimal | None:
    mark = decimal(mark)
    if liquidation is None:
        return None
    if mark <= 0:
        raise ModelUnsupported("mark must be positive")
    return abs(mark - liquidation) / mark


def assess(snapshot: LedgerStateSnapshot, tier: MaintenanceTier,
           isolated_margin_value: Decimal) -> LiquidationAssessment:
    from .types import logical_hash
    if snapshot.tier_id != tier.tier_id:
        raise ModelUnsupported("snapshot/tier mismatch")
    position = snapshot.position
    liq = liquidation_price(signed_qty=position.signed_qty,
                            entry_price=position.average_entry,
                            isolated_margin=isolated_margin_value,
                            multiplier=position.multiplier, tier=tier)
    distance = liquidation_distance(snapshot.mark, liq)
    breached = position.signed_qty != 0 and snapshot.equity <= snapshot.maintenance_requirement
    if breached and tier.partial_liquidation_supported:
        action = "PARTIAL_LIQUIDATION_INTENT"
    elif breached:
        action = "TOTAL_LIQUIDATION_INTENT"
    else:
        action = "NONE"
    return LiquidationAssessment(breached, liq, distance, action, logical_hash(snapshot))
