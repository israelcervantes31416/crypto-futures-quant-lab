"""Executable cost model and the *single* sizing pipeline for B25.

Two B24 defects are structural here and are fixed by construction:

1. ``participation`` is market participation -- executed quote notional divided
   by the quote volume actually traded in the bar.  It is produced only by
   :func:`participation_of`, which refuses anything that is not a quote volume.
   B24 passed ``maximum_notional_fraction`` (a fraction of *equity*) into the
   pre-trade impact term, which is a different physical quantity.

2. The cost that authorises a trade and the cost charged to that trade come
   from the same function applied to the same *kind* of inputs, in the order
   mandated by the mission: risk budget -> notional -> exposure cap -> liquidity
   cap -> quantize -> quantized notional -> causal quote volume -> participation
   -> spread/slippage/impact/fee -> net-edge test.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace

import numpy as np

MINIMUM_SPREAD_BPS = 0.5
MAXIMUM_SPREAD_BPS = 25.0
BPS = 10_000.0


class B25CostError(RuntimeError):
    pass


@dataclass(frozen=True)
class ExecutionScenario:
    """A fully specified, executable cost and fill regime."""

    name: str
    taker_fee_bps_per_side: float
    maker_fee_bps_per_side: float
    minimum_slippage_bps_per_side: float
    spread_multiplier: float
    impact_coefficient_bps: float
    cost_multiplier: float = 1.0
    liquidity_participation_cap: float = 0.001
    fill_capacity_multiplier: float = 1.0
    missed_fill_modulus: int | None = None
    #: Hybrid maker attempt: probability of a passive fill inside the timeout.
    maker_attempt: bool = False
    maker_fill_probability: float = 0.0
    maker_timeout_bars: int = 2
    #: Cost, in bps, of being filled passively only when the market runs you over.
    maker_adverse_selection_bps: float = 0.0
    promotional: bool = False

    def stressed(self, multiplier: float) -> "ExecutionScenario":
        return replace(
            self,
            name=f"{self.name}_X{multiplier:g}",
            cost_multiplier=float(multiplier),
            promotional=False,
        )

    def taker_per_side_bps(
        self, spread_bps: float, participation: float
    ) -> float:
        spread_cost = max(
            self.minimum_slippage_bps_per_side,
            float(spread_bps) * self.spread_multiplier / 2.0,
        )
        impact = self.impact_coefficient_bps * float(
            np.sqrt(max(participation, 0.0))
        )
        return self.cost_multiplier * (
            self.taker_fee_bps_per_side + spread_cost + impact
        )

    def maker_per_side_bps(
        self, spread_bps: float, participation: float
    ) -> float:
        """Passive side: earn half the spread, pay maker fee and adverse selection."""
        captured = float(spread_bps) * self.spread_multiplier / 2.0
        impact = self.impact_coefficient_bps * float(
            np.sqrt(max(participation, 0.0))
        )
        return self.cost_multiplier * (
            self.maker_fee_bps_per_side
            - captured
            + impact
            + self.maker_adverse_selection_bps
        )

    def per_side_bps(
        self, spread_bps: float, participation: float, *, maker: bool = False
    ) -> float:
        if maker:
            if not self.maker_attempt:
                raise B25CostError(
                    f"{self.name} does not authorise passive execution"
                )
            return self.maker_per_side_bps(spread_bps, participation)
        return self.taker_per_side_bps(spread_bps, participation)

    def fee_fraction(self, *, maker: bool = False) -> float:
        fee = (
            self.maker_fee_bps_per_side if maker else self.taker_fee_bps_per_side
        )
        return fee * self.cost_multiplier / BPS

    def execution_fraction(
        self, spread_bps: float, participation: float, *, maker: bool = False
    ) -> float:
        """Everything that is not the fee: spread, impact, adverse selection."""
        total = self.per_side_bps(spread_bps, participation, maker=maker)
        return total / BPS - self.fee_fraction(maker=maker)

    def round_trip_fraction(
        self, spread_bps: float, participation: float
    ) -> float:
        """Conservative promotional round trip: taker in, taker out."""
        return 2.0 * self.taker_per_side_bps(spread_bps, participation) / BPS


def participation_of(*, quote_notional: float, bar_quote_volume: float) -> float:
    """Market participation: our quote notional over the bar's quote volume.

    Both arguments are in quote currency (USDT).  A fraction of equity is not a
    market participation and cannot be passed here: the guard below rejects the
    dimensionless inputs that produced the B24 defect.
    """
    if not np.isfinite(quote_notional) or quote_notional < 0.0:
        raise B25CostError("quote_notional must be a finite non-negative USDT amount")
    if not np.isfinite(bar_quote_volume) or bar_quote_volume <= 0.0:
        raise B25CostError("bar_quote_volume must be a finite positive USDT amount")
    if bar_quote_volume < 1.0 and quote_notional >= 1.0:
        raise B25CostError(
            "bar_quote_volume looks like a fraction, not a USDT quote volume"
        )
    return float(quote_notional / bar_quote_volume)


def _unit_tolerance(units: float) -> float:
    """Float-noise budget for a step count, in steps.

    ``value / step`` carries relative error, so a fixed absolute budget is wrong at
    both ends: too loose for a quantity of 0.123 and far too tight for 133830.112,
    whose step count is 1.3e8 and whose representation error is ~3e-8 steps.

    The budget is ~45x the IEEE-754 relative error and capped at a hundredth of a
    step.  Both bounds matter: too tight and an exact quantity is flagged, too loose
    and ``quantize_down`` starts rounding *up* -- at a step count of 6.1e10 a 1e-12
    relative budget is 0.06 steps, enough to absorb a genuine remainder of 0.045 and
    return a quantity larger than the caller's budget.
    """
    return min(0.01, max(1e-9, abs(units) * 1e-14))


def quantize_down(value: float, step: float) -> float:
    """Exchange-style floor onto the quantity step, robust to binary float error.

    ``floor(0.123 / 0.001)`` is 122 in IEEE-754 because 0.123/0.001 evaluates to
    122.99999999999999.  Rounding to the nearest step first, then only flooring
    when the value is genuinely below that step, keeps the result on the grid.
    """
    if step <= 0.0:
        raise B25CostError("quantity step must be positive")
    units = value / step
    nearest = float(np.round(units))
    if abs(units - nearest) <= _unit_tolerance(units):
        units = nearest
    else:
        units = float(np.floor(units))
    return float(max(units, 0.0) * step)


def steps_off_grid(value: float, step: float) -> float:
    """Distance from the exchange step grid, in steps.  0 means exactly on grid."""
    if step <= 0.0:
        raise B25CostError("quantity step must be positive")
    units = value / step
    return float(abs(units - np.round(units)))


def on_step_grid(value: float, step: float) -> bool:
    """True when ``value`` is a legal exchange quantity, at any magnitude.

    Scale-free by construction: this is what B24's ``np.isclose(..., atol=1e-12)``
    was not, since its default ``rtol=1e-5`` tolerated one step at quantity 100 and
    a hundred steps at quantity 10,000.
    """
    if step <= 0.0:
        raise B25CostError("quantity step must be positive")
    units = value / step
    return steps_off_grid(value, step) <= _unit_tolerance(units)


@dataclass(frozen=True)
class SizePlan:
    """Result of the one and only sizing pipeline."""

    quantity: float
    quote_notional: float
    participation: float
    stop_fraction: float
    risk_usdt: float
    binding_constraint: str
    rejected: str | None = None

    @property
    def admissible(self) -> bool:
        return self.rejected is None


def plan_size(
    *,
    scenario: ExecutionScenario,
    equity: float,
    price: float,
    bar_quote_volume: float,
    stop_fraction: float,
    risk_fraction_per_position: float,
    maximum_notional_fraction: float,
    quantity_step: float,
    minimum_notional_usdt: float,
) -> SizePlan:
    """Risk first, notional second, participation last -- in that exact order."""
    if not np.isfinite(price) or price <= 0.0:
        return SizePlan(0.0, 0.0, 0.0, stop_fraction, 0.0, "PRICE", "MISSING_PRICE")
    if not np.isfinite(bar_quote_volume) or bar_quote_volume <= 0.0:
        return SizePlan(
            0.0, 0.0, 0.0, stop_fraction, 0.0, "LIQUIDITY", "MISSING_LIQUIDITY"
        )
    risk_budget = float(equity) * float(risk_fraction_per_position)
    risk_notional = risk_budget / max(stop_fraction, 1e-9)
    exposure_notional = float(equity) * float(maximum_notional_fraction)
    liquidity_notional = (
        float(bar_quote_volume)
        * scenario.liquidity_participation_cap
        * scenario.fill_capacity_multiplier
    )
    limits = {
        "RISK": risk_notional,
        "EXPOSURE": exposure_notional,
        "LIQUIDITY": liquidity_notional,
    }
    binding = min(limits, key=lambda key: limits[key])
    target_notional = limits[binding]
    quantity = quantize_down(target_notional / price, quantity_step)
    quote_notional = quantity * price
    if quantity <= 0.0 or quote_notional < minimum_notional_usdt:
        return SizePlan(
            0.0,
            0.0,
            0.0,
            stop_fraction,
            0.0,
            binding,
            "BELOW_MINIMUM_NOTIONAL",
        )
    participation = participation_of(
        quote_notional=quote_notional, bar_quote_volume=bar_quote_volume
    )
    return SizePlan(
        quantity=quantity,
        quote_notional=quote_notional,
        participation=participation,
        stop_fraction=float(stop_fraction),
        risk_usdt=quote_notional * float(stop_fraction),
        binding_constraint=binding,
    )


def maker_fills(
    scenario: ExecutionScenario, *, index: int, column: int, salt: str
) -> bool:
    """Deterministic, reproducible passive-fill draw.

    A hash keyed on (scenario, salt, bar, symbol) gives an identical answer on
    every replay of the same configuration while remaining uncorrelated with the
    signal -- the alternative, a global RNG, would break deterministic replay.
    """
    if not scenario.maker_attempt:
        return False
    key = f"{scenario.name}|{salt}|{index}|{column}".encode()
    draw = int.from_bytes(hashlib.blake2b(key, digest_size=8).digest(), "big")
    return (draw / float(1 << 64)) < scenario.maker_fill_probability


def spread_bps_proxy(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    trade_count: np.ndarray,
) -> np.ndarray:
    """Range/trade-count spread proxy inherited from B22-B24, clipped."""
    with np.errstate(invalid="ignore", divide="ignore"):
        range_fraction = (high - low) / np.maximum(close, 1e-12)
        trades = np.maximum(np.nan_to_num(trade_count, nan=1.0), 1.0)
        estimate = range_fraction / np.sqrt(trades) * BPS
    estimate = np.where(np.isfinite(estimate), estimate, MAXIMUM_SPREAD_BPS)
    return np.clip(estimate, MINIMUM_SPREAD_BPS, MAXIMUM_SPREAD_BPS)


def causal_quote_volume(quote_volume: np.ndarray, window: int = 96) -> np.ndarray:
    """Trailing geometric-mean quote volume, strictly using bars at or before t.

    Used as the pre-trade liquidity estimate at the decision bar, because the
    volume of the execution bar t+1 is not knowable at t.  The realised fill uses
    the observed volume of its own bar; both go through ``participation_of``.

    A geometric mean rather than an arithmetic one: a single liquidation-driven
    volume spike would otherwise inflate the estimate and understate participation,
    which is exactly the direction that flatters a backtest.  It is computed by
    cumulative sums on logs, so the whole panel is one vectorised pass.
    """
    bars, columns = quote_volume.shape
    finite = np.isfinite(quote_volume) & (quote_volume > 0.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        logs = np.where(finite, np.log(np.maximum(quote_volume, 1e-12)), 0.0)
    zeros = np.zeros((1, columns))
    cumulative = np.vstack([zeros, np.cumsum(logs, axis=0)])
    counts = np.vstack([zeros, np.cumsum(finite, axis=0)])
    sums = cumulative[window:] - cumulative[:-window]
    number = counts[window:] - counts[:-window]
    minimum = max(8, window // 8)
    out = np.full((bars, columns), np.nan, dtype=np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        mean_log = np.where(number >= minimum, sums / np.maximum(number, 1), np.nan)
    out[window - 1:] = np.exp(np.clip(mean_log, -30.0, 40.0))
    return out


# --------------------------------------------------------------------------
# Frozen scenarios.  Exactly one is promotional.
# --------------------------------------------------------------------------

BASE_TAKER_EXECUTABLE = ExecutionScenario(
    name="BASE_TAKER_EXECUTABLE",
    taker_fee_bps_per_side=5.0,
    maker_fee_bps_per_side=2.0,
    minimum_slippage_bps_per_side=1.5,
    spread_multiplier=1.0,
    impact_coefficient_bps=15.0,
    liquidity_participation_cap=0.001,
    promotional=True,
)

HYBRID_MAKER_TAKER_EXECUTABLE = ExecutionScenario(
    name="HYBRID_MAKER_TAKER_EXECUTABLE",
    taker_fee_bps_per_side=5.0,
    maker_fee_bps_per_side=2.0,
    minimum_slippage_bps_per_side=1.5,
    spread_multiplier=1.0,
    impact_coefficient_bps=15.0,
    liquidity_participation_cap=0.001,
    fill_capacity_multiplier=0.75,
    maker_attempt=True,
    maker_fill_probability=0.45,
    maker_timeout_bars=2,
    maker_adverse_selection_bps=2.5,
    promotional=False,
)

ADVERSE_EXECUTABLE = ExecutionScenario(
    name="ADVERSE_EXECUTABLE",
    taker_fee_bps_per_side=5.5,
    maker_fee_bps_per_side=2.0,
    minimum_slippage_bps_per_side=3.0,
    spread_multiplier=1.5,
    impact_coefficient_bps=25.0,
    liquidity_participation_cap=0.0005,
    fill_capacity_multiplier=0.75,
    missed_fill_modulus=13,
    promotional=False,
)

SCENARIOS = {
    scenario.name: scenario
    for scenario in (
        BASE_TAKER_EXECUTABLE,
        HYBRID_MAKER_TAKER_EXECUTABLE,
        ADVERSE_EXECUTABLE,
    )
}

PROMOTIONAL_SCENARIO = BASE_TAKER_EXECUTABLE


def cost_contract() -> dict:
    def row(scenario: ExecutionScenario) -> dict:
        return {
            "name": scenario.name,
            "taker_fee_bps_per_side": scenario.taker_fee_bps_per_side,
            "maker_fee_bps_per_side": scenario.maker_fee_bps_per_side,
            "minimum_slippage_bps_per_side":
                scenario.minimum_slippage_bps_per_side,
            "spread_multiplier": scenario.spread_multiplier,
            "impact_coefficient_bps": scenario.impact_coefficient_bps,
            "cost_multiplier": scenario.cost_multiplier,
            "liquidity_participation_cap": scenario.liquidity_participation_cap,
            "fill_capacity_multiplier": scenario.fill_capacity_multiplier,
            "missed_fill_modulus": scenario.missed_fill_modulus,
            "maker_attempt": scenario.maker_attempt,
            "maker_fill_probability": scenario.maker_fill_probability,
            "maker_timeout_bars": scenario.maker_timeout_bars,
            "maker_adverse_selection_bps": scenario.maker_adverse_selection_bps,
            "promotional": scenario.promotional,
        }

    return {
        "scenarios": {name: row(value) for name, value in SCENARIOS.items()},
        "promotional_scenario": PROMOTIONAL_SCENARIO.name,
        "participation_definition":
            "executed quote notional / bar quote volume (never equity fraction)",
        "pre_trade_and_fill_share_function": True,
        "pre_trade_liquidity": "trailing 24h median quote volume at or before t",
        "fill_liquidity": "observed quote volume of the execution bar",
        "impact": "impact_coefficient_bps * sqrt(participation) per side",
        "spread_proxy":
            "clip((high-low)/close/sqrt(max(trade_count,1))*10000, 0.5, 25) bps",
        "maker_can_justify_promotion": False,
        "quantization": "floor onto quantity step with binary-float repair",
    }
