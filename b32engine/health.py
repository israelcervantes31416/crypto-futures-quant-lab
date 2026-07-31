"""Frozen edge-health state machine; it cannot retune or self-reactivate."""
from __future__ import annotations

from enum import Enum


class EdgeHealth(str, Enum):
    HEALTHY = "HEALTHY"
    WATCH = "WATCH"
    DEGRADING = "DEGRADING"
    STRUCTURAL_BREAK_SUSPECTED = "STRUCTURAL_BREAK_SUSPECTED"
    DISABLED = "DISABLED"


def transition(
    current: EdgeHealth,
    *,
    integrity_pass: bool,
    rolling_expectancy_positive: bool,
    structural_alarm: bool,
    human_reenabled: bool = False,
) -> EdgeHealth:
    if current is EdgeHealth.DISABLED and not human_reenabled:
        return EdgeHealth.DISABLED
    if not integrity_pass:
        return EdgeHealth.DISABLED
    if structural_alarm:
        return EdgeHealth.STRUCTURAL_BREAK_SUSPECTED
    if not rolling_expectancy_positive:
        return (
            EdgeHealth.DEGRADING
            if current in (EdgeHealth.WATCH, EdgeHealth.DEGRADING)
            else EdgeHealth.WATCH
        )
    return EdgeHealth.HEALTHY


def allowed_actions(state: EdgeHealth) -> tuple[str, ...]:
    if state is EdgeHealth.HEALTHY:
        return (
            "OPEN_LONG",
            "OPEN_SHORT",
            "HOLD",
            "ADD",
            "REDUCE",
            "CLOSE",
            "REVERSE",
            "FLAT",
        )
    if state is EdgeHealth.WATCH:
        return ("HOLD", "REDUCE", "CLOSE", "FLAT")
    return ("REDUCE", "CLOSE", "FLAT")
