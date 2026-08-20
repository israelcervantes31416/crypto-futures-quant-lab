"""The preregistered B33 configuration space.

The grid is fixed before DEVELOPMENT runs and is never widened afterwards.  Both
directions of every state are enumerated: the sign is an empirical question and
is resolved only inside DEVELOPMENT.
"""
from __future__ import annotations

from itertools import product

from .engine import FAMILY_A, FAMILY_B, FAMILY_C, PolicyParams
from .features import POSITIONING_STATES

STOP_FRACTION = 0.12

B_LOOKBACKS = ("1h", "4h", "12h")
B_SIGMAS = (1.5, 2.0, 3.0)
B_DOI = (0.0, 0.005, 0.015)
B_HOLDS = (12, 48, 144, 288, 864)

C_TRIGGERS = ("funding_last_z", "funding_sum_3d", "premium_z")
C_THRESHOLDS = (1.5, 2.0, 3.0)
C_HOLDS = (144, 288, 864, 2016)

A_FLOWS = ("taker_imbalance_15m", "taker_imbalance_1h", "taker_imbalance_4h")
A_THRESHOLDS = (0.10, 0.20, 0.30)
A_SIGMAS = (1.0, 2.0)
A_HOLDS = (12, 48, 144)


def _funding_threshold_for(trigger: str, level: float) -> float:
    """Funding triggers are z-scored except the raw three-day sum."""
    if trigger == "funding_sum_3d":
        return level * 0.0005
    return level


def family_b() -> list[PolicyParams]:
    out: list[PolicyParams] = []
    for lookback, state, side, sigma, doi, hold, flip in product(
        B_LOOKBACKS, POSITIONING_STATES, (1, -1), B_SIGMAS, B_DOI, B_HOLDS, (True, False)
    ):
        out.append(
            PolicyParams(
                family=FAMILY_B,
                lookback=lookback,
                entry_state=state,
                side=side,
                move_threshold_sigma=sigma,
                d_oi_threshold=doi,
                max_hold_bars=hold,
                exit_on_state_flip=flip,
                catastrophic_stop_fraction=STOP_FRACTION,
            )
        )
    return out


def family_c() -> list[PolicyParams]:
    out: list[PolicyParams] = []
    for trigger, level, direction, side, hold, flip in product(
        C_TRIGGERS, C_THRESHOLDS, (1, -1), (1, -1), C_HOLDS, (True, False)
    ):
        out.append(
            PolicyParams(
                family=FAMILY_C,
                lookback="4h",
                side=side,
                trigger_feature=trigger,
                trigger_threshold=_funding_threshold_for(trigger, level),
                trigger_direction=direction,
                max_hold_bars=hold,
                exit_on_state_flip=flip,
                catastrophic_stop_fraction=STOP_FRACTION,
            )
        )
    return out


def family_a() -> list[PolicyParams]:
    out: list[PolicyParams] = []
    for flow, threshold, sigma, side, hold in product(
        A_FLOWS, A_THRESHOLDS, A_SIGMAS, (1, -1), A_HOLDS
    ):
        for sign in (1, -1):
            out.append(
                PolicyParams(
                    family=FAMILY_A,
                    lookback="1h",
                    side=side,
                    flow_feature=flow,
                    flow_threshold=sign * threshold,
                    move_threshold_sigma=sigma,
                    max_hold_bars=hold,
                    exit_on_state_flip=False,
                    catastrophic_stop_fraction=STOP_FRACTION,
                )
            )
    return out


def full_grid() -> list[PolicyParams]:
    grid = family_b() + family_c() + family_a()
    seen: set[str] = set()
    unique: list[PolicyParams] = []
    for params in grid:
        key = params.identity()
        if key in seen:
            continue
        seen.add(key)
        unique.append(params)
    return unique
