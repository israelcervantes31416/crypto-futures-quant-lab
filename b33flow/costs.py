"""Taker execution and cost model.

Maker is not modelled.  The data gate established that no continuous best
bid/ask, depth delta or queue history covers this panel, so a passive fill
cannot be justified and is never assumed.  Every fill in B33 crosses the spread.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

BPS = 1e-4


@dataclass(frozen=True)
class CostScenario:
    name: str
    taker_fee_bps_per_side: float
    half_spread_bps: float
    slippage_bps_per_side: float
    latency_bars: int
    impact_coefficient: float = 1.0

    @classmethod
    def from_contract(cls, contract: dict, name: str) -> "CostScenario":
        spec = contract["execution"][name.lower()]
        return cls(
            name=name.upper(),
            taker_fee_bps_per_side=float(spec["taker_fee_bps_per_side"]),
            half_spread_bps=float(spec["half_spread_bps"]),
            slippage_bps_per_side=float(spec["slippage_bps_per_side"]),
            latency_bars=int(spec["latency_bars"]),
        )

    @property
    def round_trip_bps(self) -> float:
        """Fixed round-trip cost before impact, in basis points."""
        return 2.0 * (
            self.taker_fee_bps_per_side + self.half_spread_bps + self.slippage_bps_per_side
        )


def impact_bps(
    executed_quote: float, bar_quote_volume: float, scenario: CostScenario
) -> float:
    """Square-root impact from actual participation in the fill bar.

    Calibrated so that taking one percent of a bar's quote volume costs one
    basis point and four percent costs two.
    """
    if not np.isfinite(bar_quote_volume) or bar_quote_volume <= 0:
        return 0.0
    participation = min(1.0, max(0.0, executed_quote / bar_quote_volume))
    return scenario.impact_coefficient * 10.0 * float(np.sqrt(participation))


def fill_price(
    reference: float, side: int, executed_quote: float, bar_quote_volume: float,
    scenario: CostScenario,
) -> float:
    """Adverse fill price for a taker order of ``side`` (+1 buy, -1 sell)."""
    adverse_bps = (
        scenario.half_spread_bps
        + scenario.slippage_bps_per_side
        + impact_bps(executed_quote, bar_quote_volume, scenario)
    )
    return reference * (1.0 + side * adverse_bps * BPS)


def fee_quote(executed_quote: float, scenario: CostScenario) -> float:
    return abs(executed_quote) * scenario.taker_fee_bps_per_side * BPS


def max_fillable_quote(bar_quote_volume: float, participation_cap: float = 0.02) -> float:
    """Capacity limit: a single order never takes more than a small slice of a bar."""
    if not np.isfinite(bar_quote_volume) or bar_quote_volume <= 0:
        return 0.0
    return bar_quote_volume * participation_cap
