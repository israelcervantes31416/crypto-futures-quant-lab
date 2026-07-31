"""The B33 24/7 futures policy.

The engine re-evaluates every closed five-minute bar and emits exactly one of
``OPEN_LONG``, ``OPEN_SHORT``, ``HOLD``, ``ADD``, ``REDUCE``, ``CLOSE``,
``REVERSE`` or ``FLAT``.  No horizon is imposed: a position lives while the
economic state that justified it stays active, and dies on invalidation, flip,
the holding cap, take profit, the catastrophic stop or a risk veto.

Every family reduces to the same three boolean surfaces so that one policy, one
replay and one risk manager serve all of them:

``entry``   the state fires now and an entry is economically justified;
``active``  the state that justified the position still holds;
``flip``    the opposing state fires, which invalidates the position outright.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .features import FeatureSet, positioning_state

ACTIONS = (
    "OPEN_LONG",
    "OPEN_SHORT",
    "HOLD",
    "ADD",
    "REDUCE",
    "CLOSE",
    "REVERSE",
    "FLAT",
)

FAMILY_B = "B_POSITIONING"
FAMILY_C = "C_FUNDING_CROWDING"
FAMILY_A = "A_FLOW_LIQUIDITY"
FAMILY_OHLCV = "OHLCV_CONTROL"

STATE_TO_INDEX = {
    "NEW_LONGS": 0,
    "SHORT_COVERING": 1,
    "NEW_SHORTS": 2,
    "LONG_LIQUIDATION": 3,
}
_FLIP = {0: 2, 2: 0, 1: 3, 3: 1}


@dataclass(frozen=True)
class PolicyParams:
    """One point of the B33 configuration space."""

    family: str
    lookback: str
    side: int
    max_hold_bars: int
    exit_on_state_flip: bool
    catastrophic_stop_fraction: float
    take_profit_sigma: float = 0.0
    unit_fraction: float = 0.10
    allow_add: bool = False
    max_units: int = 1
    # Family B
    entry_state: str = ""
    move_threshold_sigma: float = 0.0
    d_oi_threshold: float = 0.0
    # Family C
    trigger_feature: str = ""
    trigger_threshold: float = 0.0
    trigger_direction: int = 1
    # Family A
    flow_feature: str = ""
    flow_threshold: float = 0.0
    # shared optional filters
    crowding_filter: str = "none"
    crowding_threshold: float = 0.0
    funding_filter: str = "none"
    funding_threshold: float = 0.0

    def identity(self) -> str:
        return "|".join(
            (
                self.family,
                self.lookback,
                f"s{self.side:+d}",
                f"h{self.max_hold_bars}",
                f"f{int(self.exit_on_state_flip)}",
                f"tp{self.take_profit_sigma}",
                f"st{self.entry_state}",
                f"m{self.move_threshold_sigma}",
                f"o{self.d_oi_threshold}",
                f"tr{self.trigger_feature}:{self.trigger_threshold}:{self.trigger_direction}",
                f"fl{self.flow_feature}:{self.flow_threshold}",
                f"c{self.crowding_filter}:{self.crowding_threshold}",
                f"fu{self.funding_filter}:{self.funding_threshold}",
                f"u{self.unit_fraction}",
            )
        )


@dataclass
class Position:
    side: int = 0
    units: int = 0
    quote: float = 0.0
    entry_price: float = 0.0
    entry_index: int = -1


@dataclass
class Signals:
    """Boolean surfaces for the declared side and for its mirror.

    ``mirror_active`` and ``mirror_flip`` describe the position a ``REVERSE``
    creates: after a flip the engine holds the opposing state, so it must be
    judged by the opposing state's own persistence, not by the original one's.
    """

    entry: np.ndarray
    active: np.ndarray
    flip: np.ndarray
    intensity: np.ndarray
    usable: np.ndarray
    mirror_active: np.ndarray | None = None
    mirror_flip: np.ndarray | None = None
    extras: dict[str, np.ndarray] = field(default_factory=dict)

    def for_side(self, position_side: int, declared_side: int) -> tuple[np.ndarray, np.ndarray]:
        if position_side == declared_side or self.mirror_active is None:
            return self.active, self.flip
        return self.mirror_active, self.mirror_flip  # type: ignore[return-value]


def filter_mask(fs: FeatureSet, name: str, threshold: float) -> np.ndarray:
    if name == "none":
        return np.ones(fs.close.size, dtype=bool)
    values = fs.get(name)
    finite = np.isfinite(values)
    filled = np.nan_to_num(values, nan=0.0)
    if threshold >= 0:
        return finite & (filled >= threshold)
    return finite & (filled <= threshold)


def _positioning_signals(fs: FeatureSet, params: PolicyParams) -> Signals:
    ret_w = fs.get(f"ret_{params.lookback}")
    norm = fs.get(f"ret_{params.lookback}_norm")
    d_oi = fs.get(f"d_oi_{params.lookback}")
    state = positioning_state(ret_w, d_oi)
    target = STATE_TO_INDEX[params.entry_state]
    magnitude = np.abs(np.nan_to_num(norm, nan=0.0))
    oi_magnitude = np.abs(np.nan_to_num(d_oi, nan=0.0))
    usable = fs.tradable & np.isfinite(norm) & np.isfinite(d_oi)
    entry = (
        usable
        & (state == target)
        & (magnitude >= params.move_threshold_sigma)
        & (oi_magnitude >= params.d_oi_threshold)
    )
    # A position is not abandoned because the rolling quadrant flickered for one
    # bar; it dies when the *opposing* quadrant takes over.  This is what makes
    # holding time emergent instead of a disguised fixed horizon.
    active = usable & (state != _FLIP[target])
    flip = usable & (state == _FLIP[target]) & (magnitude >= params.move_threshold_sigma)
    return Signals(
        entry=entry,
        active=active,
        flip=flip,
        intensity=magnitude,
        usable=usable,
        mirror_active=usable & (state != target),
        mirror_flip=usable & (state == target) & (magnitude >= params.move_threshold_sigma),
    )


def _funding_signals(fs: FeatureSet, params: PolicyParams) -> Signals:
    values = fs.get(params.trigger_feature)
    usable = fs.tradable & np.isfinite(values)
    filled = np.nan_to_num(values, nan=0.0)
    direction = params.trigger_direction
    threshold = params.trigger_threshold
    if direction > 0:
        entry = usable & (filled >= threshold)
        active = usable & (filled >= threshold * 0.5)
        flip = usable & (filled <= -threshold)
        mirror_active = usable & (filled <= -threshold * 0.5)
        mirror_flip = usable & (filled >= threshold)
    else:
        entry = usable & (filled <= -threshold)
        active = usable & (filled <= -threshold * 0.5)
        flip = usable & (filled >= threshold)
        mirror_active = usable & (filled >= threshold * 0.5)
        mirror_flip = usable & (filled <= -threshold)
    return Signals(
        entry=entry,
        active=active,
        flip=flip,
        intensity=np.abs(filled),
        usable=usable,
        mirror_active=mirror_active,
        mirror_flip=mirror_flip,
    )


def _flow_signals(fs: FeatureSet, params: PolicyParams) -> Signals:
    flow = fs.get(params.flow_feature)
    norm = fs.get(f"ret_{params.lookback}_norm")
    usable = fs.tradable & np.isfinite(flow) & np.isfinite(norm)
    filled = np.nan_to_num(flow, nan=0.0)
    magnitude = np.abs(np.nan_to_num(norm, nan=0.0))
    direction = 1 if params.flow_threshold >= 0 else -1
    threshold = abs(params.flow_threshold)
    if direction > 0:
        base = filled >= threshold
        opposite = filled <= -threshold
    else:
        base = filled <= -threshold
        opposite = filled >= threshold
    entry = usable & base & (magnitude >= params.move_threshold_sigma)
    active = usable & ~opposite
    flip = usable & opposite & (magnitude >= params.move_threshold_sigma)
    return Signals(
        entry=entry,
        active=active,
        flip=flip,
        intensity=magnitude,
        usable=usable,
        mirror_active=usable & ~base,
        mirror_flip=usable & base & (magnitude >= params.move_threshold_sigma),
    )


def _price_only_signals(fs: FeatureSet, params: PolicyParams) -> Signals:
    """The OHLCV-only control: the same price gate with open interest removed.

    ``entry_state`` still supplies the price direction of the state under test,
    so the control differs from the positioning policy in exactly one respect —
    it never looks at whether risk was created or destroyed.
    """
    ret_w = fs.get(f"ret_{params.lookback}")
    norm = fs.get(f"ret_{params.lookback}_norm")
    usable = fs.tradable & np.isfinite(norm) & np.isfinite(ret_w)
    magnitude = np.abs(np.nan_to_num(norm, nan=0.0))
    price_up = STATE_TO_INDEX[params.entry_state] in (0, 1)
    direction = np.nan_to_num(ret_w, nan=0.0) > 0 if price_up else np.nan_to_num(ret_w, nan=0.0) < 0
    entry = usable & direction & (magnitude >= params.move_threshold_sigma)
    strong = magnitude >= params.move_threshold_sigma
    active = usable & ~(~direction & strong)
    flip = usable & ~direction & strong
    return Signals(
        entry=entry,
        active=active,
        flip=flip,
        intensity=magnitude,
        usable=usable,
        mirror_active=usable & ~(direction & strong),
        mirror_flip=usable & direction & strong,
    )


def build_signals(fs: FeatureSet, params: PolicyParams) -> Signals:
    if params.family == FAMILY_B:
        signals = _positioning_signals(fs, params)
    elif params.family == FAMILY_OHLCV:
        signals = _price_only_signals(fs, params)
    elif params.family == FAMILY_C:
        signals = _funding_signals(fs, params)
    elif params.family == FAMILY_A:
        signals = _flow_signals(fs, params)
    else:
        raise ValueError(f"unknown family {params.family}")
    entry = (
        signals.entry
        & filter_mask(fs, params.crowding_filter, params.crowding_threshold)
        & filter_mask(fs, params.funding_filter, params.funding_threshold)
    )
    return Signals(
        entry=entry,
        active=signals.active,
        flip=signals.flip,
        intensity=signals.intensity,
        usable=signals.usable,
        mirror_active=signals.mirror_active,
        mirror_flip=signals.mirror_flip,
    )


def decide(
    index: int,
    position: Position,
    signals: Signals,
    params: PolicyParams,
    *,
    stop_hit: bool,
    take_profit_hit: bool,
    risk_veto: bool,
) -> str:
    """Return the action for the boundary that closed at ``index``."""
    if position.side == 0:
        if risk_veto or not signals.entry[index]:
            return "FLAT"
        return "OPEN_LONG" if params.side > 0 else "OPEN_SHORT"

    if stop_hit:
        return "CLOSE"
    if index - position.entry_index >= params.max_hold_bars:
        return "CLOSE"
    if take_profit_hit:
        return "CLOSE"
    active, flip = signals.for_side(position.side, params.side)
    if params.exit_on_state_flip and flip[index]:
        return "CLOSE" if risk_veto else "REVERSE"
    if not signals.usable[index]:
        return "HOLD"
    if not active[index]:
        return "REDUCE" if position.units > 1 else "CLOSE"
    if (
        params.allow_add
        and not risk_veto
        and position.units < params.max_units
        and position.side == params.side
        and signals.entry[index]
    ):
        return "ADD"
    return "HOLD"
