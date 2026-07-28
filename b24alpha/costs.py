"""Executable cost scenarios for B24.

Lineage: reviewed and adapted from B23 commit da5bc108,
``b23lab/costs.py`` and inherited ``b22lab/costs.py``.  B24 keeps the declared
range/trade-count spread proxy, adds impact, liquidity-capped partial fills,
missed-fill stress, and never lets a maker diagnostic justify promotion.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

MINIMUM_SPREAD_BPS = 0.5
MAXIMUM_SPREAD_BPS = 25.0


@dataclass(frozen=True)
class CostModel:
    name: str
    taker_fee_bps_per_side: float
    minimum_slippage_bps_per_side: float
    impact_coefficient_bps: float
    spread_multiplier: float
    cost_multiplier: float = 1.0
    liquidity_participation_cap: float = 0.001
    fill_capacity_multiplier: float = 1.0
    missed_fill_modulus: int | None = None
    maker_assumed: bool = False

    def stressed(self, multiplier: float) -> "CostModel":
        return replace(
            self,
            name=f"{self.name}_X{multiplier:g}",
            cost_multiplier=float(multiplier),
        )

    def per_side_bps(
        self, spread_bps: float, participation: float
    ) -> float:
        execution = max(
            self.minimum_slippage_bps_per_side,
            float(spread_bps) * self.spread_multiplier / 2.0,
        ) + self.impact_coefficient_bps * np.sqrt(max(participation, 0.0))
        return self.cost_multiplier * (
            self.taker_fee_bps_per_side + execution
        )

    def round_trip_fraction(
        self, spread_bps: float, participation: float
    ) -> float:
        return 2.0 * self.per_side_bps(
            spread_bps, participation
        ) / 10_000.0

    def fee_fraction(self) -> float:
        return (
            self.taker_fee_bps_per_side
            * self.cost_multiplier
            / 10_000.0
        )

    def slippage_fraction(
        self, spread_bps: float, participation: float
    ) -> float:
        total = self.per_side_bps(spread_bps, participation)
        fee = (
            self.taker_fee_bps_per_side * self.cost_multiplier
        )
        return (total - fee) / 10_000.0


OPTIMISTIC_EXECUTABLE = CostModel(
    name="OPTIMISTIC_EXECUTABLE",
    taker_fee_bps_per_side=4.0,
    minimum_slippage_bps_per_side=1.0,
    impact_coefficient_bps=10.0,
    spread_multiplier=0.8,
    liquidity_participation_cap=0.001,
)

BASE_EXECUTABLE = CostModel(
    name="BASE_EXECUTABLE",
    taker_fee_bps_per_side=5.0,
    minimum_slippage_bps_per_side=1.5,
    impact_coefficient_bps=15.0,
    spread_multiplier=1.0,
    liquidity_participation_cap=0.001,
)

ADVERSE_EXECUTABLE = CostModel(
    name="ADVERSE_EXECUTABLE",
    taker_fee_bps_per_side=5.5,
    minimum_slippage_bps_per_side=3.0,
    impact_coefficient_bps=25.0,
    spread_multiplier=1.5,
    liquidity_participation_cap=0.0005,
    fill_capacity_multiplier=0.75,
    missed_fill_modulus=13,
)

MAKER_DIAGNOSTIC = CostModel(
    name="MAKER_DIAGNOSTIC_NON_PROMOTIONAL",
    taker_fee_bps_per_side=2.0,
    minimum_slippage_bps_per_side=0.5,
    impact_coefficient_bps=8.0,
    spread_multiplier=0.35,
    liquidity_participation_cap=0.0005,
    fill_capacity_multiplier=0.50,
    missed_fill_modulus=3,
    maker_assumed=True,
)


def spread_bps_proxy(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    count: np.ndarray,
) -> np.ndarray:
    with np.errstate(invalid="ignore", divide="ignore"):
        range_fraction = (high - low) / np.maximum(close, 1e-12)
        trades = np.maximum(np.nan_to_num(count, nan=1.0), 1.0)
        estimate = range_fraction / np.sqrt(trades) * 10_000.0
    estimate = np.where(np.isfinite(estimate), estimate, MAXIMUM_SPREAD_BPS)
    return np.clip(estimate, MINIMUM_SPREAD_BPS, MAXIMUM_SPREAD_BPS)


def cost_contract() -> dict:
    def row(model: CostModel) -> dict:
        return {
            "name": model.name,
            "taker_fee_bps_per_side": model.taker_fee_bps_per_side,
            "minimum_slippage_bps_per_side":
                model.minimum_slippage_bps_per_side,
            "impact_coefficient_bps": model.impact_coefficient_bps,
            "spread_multiplier": model.spread_multiplier,
            "cost_multiplier": model.cost_multiplier,
            "liquidity_participation_cap":
                model.liquidity_participation_cap,
            "fill_capacity_multiplier": model.fill_capacity_multiplier,
            "missed_fill_modulus": model.missed_fill_modulus,
            "maker_assumed": model.maker_assumed,
        }
    return {
        "scenarios": {
            model.name: row(model)
            for model in (
                OPTIMISTIC_EXECUTABLE,
                BASE_EXECUTABLE,
                ADVERSE_EXECUTABLE,
                MAKER_DIAGNOSTIC,
            )
        },
        "spread_proxy": (
            "clip((high-low)/close/sqrt(max(trade_count,1))*10000,"
            "0.5,25) bps"
        ),
        "impact": "coefficient_bps * sqrt(participation) per side",
        "partial_fill": (
            "executed notional=min(desired notional,"
            "quote_volume_15m*participation_cap*capacity_multiplier)"
        ),
        "maker_fill_assumed": False,
        "maker_can_justify_pass": False,
        "maker_diagnostic": (
            "non-promotional; deterministic two-thirds missed fills plus "
            "50% fill-capacity haircut"
        ),
        "cancellation": (
            "unfilled diagnostic/adverse intents expire without a trade"
        ),
    }
