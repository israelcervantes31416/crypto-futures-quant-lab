"""Edge health monitor.

The monitor may only take risk *off*.  It can watch, de-risk, block new entries,
close safely or disable the strategy.  It can never retune the champion, raise
leverage to recover losses, edit the policy, silently re-enable itself after a
suspected structural break, or move the system towards Demo or mainnet.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

HEALTHY = "HEALTHY"
WATCH = "WATCH"
DEGRADING = "DEGRADING"
STRUCTURAL_BREAK_SUSPECTED = "STRUCTURAL_BREAK_SUSPECTED"
DISABLED = "DISABLED"

STATES = (HEALTHY, WATCH, DEGRADING, STRUCTURAL_BREAK_SUSPECTED, DISABLED)

PERMITTED_ACTIONS = {
    HEALTHY: ("NONE",),
    WATCH: ("NONE", "REDUCE_RISK"),
    DEGRADING: ("REDUCE_RISK", "BLOCK_NEW_ENTRIES"),
    STRUCTURAL_BREAK_SUSPECTED: ("BLOCK_NEW_ENTRIES", "CLOSE_SAFELY", "GO_FLAT"),
    DISABLED: ("GO_FLAT",),
}


@dataclass(frozen=True)
class HealthThresholds:
    """Bounds derived from the confirmed run, frozen with the champion."""

    reference_expectancy: float
    reference_daily_std: float
    watch_drawdown_fraction: float = 0.5
    degrading_drawdown_fraction: float = 0.75
    break_drawdown_fraction: float = 1.0
    min_campaigns_for_judgement: int = 20


@dataclass(frozen=True)
class HealthAssessment:
    state: str
    risk_scale: float
    allow_new_entries: bool
    reason: str

    def permitted(self, action: str) -> bool:
        return action in PERMITTED_ACTIONS[self.state]


def assess(
    recent_net: np.ndarray,
    live_drawdown_quote: float,
    confirmed_max_drawdown_quote: float,
    thresholds: HealthThresholds,
    *,
    manually_disabled: bool = False,
    break_already_suspected: bool = False,
) -> HealthAssessment:
    """Classify edge health from live campaign outcomes.

    ``break_already_suspected`` latches: once a structural break is suspected the
    monitor cannot return to a healthier state on its own.  Re-enabling requires
    a human act, which this module deliberately cannot perform.
    """
    if manually_disabled:
        return HealthAssessment(DISABLED, 0.0, False, "disabled by human authority")

    if confirmed_max_drawdown_quote <= 0:
        ratio = 0.0
    else:
        ratio = live_drawdown_quote / confirmed_max_drawdown_quote

    if break_already_suspected or ratio >= thresholds.break_drawdown_fraction:
        return HealthAssessment(
            STRUCTURAL_BREAK_SUSPECTED,
            0.0,
            False,
            "live drawdown reached the confirmed maximum; automatic recovery is forbidden",
        )
    if ratio >= thresholds.degrading_drawdown_fraction:
        return HealthAssessment(
            DEGRADING, 0.25, False, "live drawdown above three quarters of the confirmed maximum"
        )

    if recent_net.size < thresholds.min_campaigns_for_judgement:
        return HealthAssessment(
            HEALTHY if ratio < thresholds.watch_drawdown_fraction else WATCH,
            1.0 if ratio < thresholds.watch_drawdown_fraction else 0.5,
            True,
            "insufficient live sample for an expectancy judgement",
        )

    observed = float(np.mean(recent_net))
    if observed <= 0.0:
        return HealthAssessment(
            DEGRADING, 0.25, False, "live expectancy is not positive"
        )
    if observed < 0.5 * thresholds.reference_expectancy:
        return HealthAssessment(
            WATCH, 0.5, True, "live expectancy below half the confirmed expectancy"
        )
    if ratio >= thresholds.watch_drawdown_fraction:
        return HealthAssessment(
            WATCH, 0.5, True, "live drawdown above half the confirmed maximum"
        )
    return HealthAssessment(HEALTHY, 1.0, True, "within confirmed bounds")
