"""Pure B24 decision rules shared verbatim by replay and any future runtime."""
from __future__ import annotations

from .costs import CostModel


def entry_threshold_fraction(
    *,
    cost: CostModel,
    spread_bps: float,
    participation: float,
    safety_margin_bps: float,
) -> float:
    return (
        cost.round_trip_fraction(spread_bps, participation)
        + safety_margin_bps / 10_000.0
    )


def entry_is_admissible(
    *,
    expected_return: float,
    uncertainty: float,
    cost: CostModel,
    spread_bps: float,
    participation: float,
    safety_margin_bps: float,
) -> bool:
    lower_bound = abs(expected_return) - uncertainty
    return lower_bound > entry_threshold_fraction(
        cost=cost,
        spread_bps=spread_bps,
        participation=participation,
        safety_margin_bps=safety_margin_bps,
    )


def hold_should_exit(
    *,
    side: int,
    expected_return: float,
    uncertainty: float,
    exit_cost_fraction: float,
    safety_margin_bps: float,
) -> bool:
    expected_net_hold = (
        side * expected_return
        - uncertainty
        - exit_cost_fraction
    )
    expected_net_exit = safety_margin_bps / 10_000.0
    return expected_net_hold <= expected_net_exit
