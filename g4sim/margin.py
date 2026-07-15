"""Venue-agnostic isolated-margin mechanics for linear perpetual fixtures."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .types import ConfigInvalid, ModelUnsupported, decimal


@dataclass(frozen=True)
class MaintenanceTier:
    tier_id: str
    notional_floor: Decimal
    notional_cap: Decimal | None
    maintenance_rate: Decimal
    maintenance_amount: Decimal
    valid_from: int
    available_time: int
    source_hash: str
    partial_liquidation_supported: bool = False

    def __post_init__(self) -> None:
        for name in ("notional_floor", "maintenance_rate", "maintenance_amount"):
            object.__setattr__(self, name, decimal(getattr(self, name)))
        if self.notional_cap is not None:
            object.__setattr__(self, "notional_cap", decimal(self.notional_cap))
        if self.notional_floor < 0 or self.maintenance_rate < 0 or self.maintenance_amount < 0:
            raise ConfigInvalid("invalid maintenance tier")
        if self.notional_cap is not None and self.notional_cap <= self.notional_floor:
            raise ConfigInvalid("invalid tier bounds")
        if not self.source_hash:
            raise ConfigInvalid("tier provenance required")

    def supports(self, notional: Decimal, timestamp: int) -> bool:
        notional = decimal(notional)
        return (self.available_time <= timestamp and self.valid_from <= timestamp
                and self.notional_floor <= notional
                and (self.notional_cap is None or notional < self.notional_cap))


def select_tier(tiers: tuple[MaintenanceTier, ...], notional: Decimal,
                timestamp: int) -> MaintenanceTier:
    matches = [tier for tier in tiers if tier.supports(notional, timestamp)]
    if len(matches) != 1:
        raise ModelUnsupported("exactly one current maintenance tier is required")
    return matches[0]


def initial_margin(notional: Decimal, leverage_setting: Decimal) -> Decimal:
    notional, leverage_setting = decimal(notional), decimal(leverage_setting)
    if leverage_setting <= 0:
        raise ConfigInvalid("leverage setting must be positive")
    return notional / leverage_setting


def maintenance_requirement(notional: Decimal, tier: MaintenanceTier) -> Decimal:
    return max(Decimal(0), decimal(notional) * tier.maintenance_rate - tier.maintenance_amount)


def maintenance_coverage(equity: Decimal, requirement: Decimal) -> Decimal | None:
    equity, requirement = decimal(equity), decimal(requirement)
    if requirement == 0:
        return None
    return equity / requirement


def free_collateral(equity: Decimal, initial_margin_value: Decimal,
                    estimated_fees: Decimal = Decimal(0),
                    adverse_funding: Decimal = Decimal(0)) -> Decimal:
    return (decimal(equity) - decimal(initial_margin_value)
            - abs(decimal(estimated_fees)) - abs(decimal(adverse_funding)))
