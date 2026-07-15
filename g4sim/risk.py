"""D-32 risk engine: reduction/veto only, simultaneous conservative buffers."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_FLOOR

from .liquidation import liquidation_distance, liquidation_price
from .margin import (MaintenanceTier, free_collateral, initial_margin,
                     maintenance_coverage, maintenance_requirement)
from .sizing import round_qty_toward_zero
from .types import InstrumentSpec, RiskDecision, RunState, decimal


@dataclass(frozen=True)
class RiskInputs:
    requested_qty: Decimal
    current_symbol_qty: Decimal
    other_gross_notional: Decimal
    mark: Decimal
    reconciled_equity: Decimal
    peak_equity: Decimal
    estimated_fees: Decimal
    adverse_known_funding: Decimal
    spec: InstrumentSpec | None
    tier: MaintenanceTier | None
    decision_time: int
    data_fresh: bool = True
    mark_fresh: bool = True
    costs_available: bool = True
    funding_provenance: bool = True
    rearm_authorized: bool = False


def drawdown_cap(drawdown: Decimal) -> tuple[Decimal, RunState, bool]:
    drawdown = decimal(drawdown)
    if drawdown < Decimal("0.10"):
        return Decimal("1.00"), RunState.RUNNING, False
    if drawdown < Decimal("0.15"):
        return Decimal("0.75"), RunState.RUNNING, False
    if drawdown < Decimal("0.20"):
        return Decimal("0.50"), RunState.RUNNING, False
    return Decimal(0), RunState.PAUSED, True


class RiskEngine:
    HARD_GROSS = Decimal("1.00")
    HARD_NET = Decimal("1.00")
    HARD_SYMBOL = Decimal("1.00")
    MARGIN_LEVERAGE_SETTING = Decimal("2.00")
    FREE_COLLATERAL_MIN = Decimal("0.25")
    MAINTENANCE_COVERAGE_MIN = Decimal("4.0")
    LIQUIDATION_DISTANCE_MIN = Decimal("0.25")

    def evaluate(self, inputs: RiskInputs) -> RiskDecision:
        requested = decimal(inputs.requested_qty)
        equity, peak, mark = (decimal(inputs.reconciled_equity),
                              decimal(inputs.peak_equity), decimal(inputs.mark))
        if equity <= 0 or peak <= 0 or mark <= 0:
            return RiskDecision(Decimal(0), RunState.FAILED_CLOSED, False,
                                ("invalid reconciled equity/mark",), Decimal(0))
        missing = []
        if not inputs.data_fresh: missing.append("required data stale")
        if not inputs.mark_fresh: missing.append("mark stale")
        if not inputs.costs_available: missing.append("cost missing")
        if not inputs.funding_provenance: missing.append("funding provenance missing")
        if inputs.spec is None: missing.append("spec missing")
        if inputs.tier is None: missing.append("tier missing")
        if missing:
            return RiskDecision(Decimal(0), RunState.PAUSED, False, tuple(missing), Decimal(0))
        spec, tier = inputs.spec, inputs.tier
        assert spec is not None and tier is not None
        if not spec.known_and_effective(inputs.decision_time):
            return RiskDecision(Decimal(0), RunState.PAUSED, False,
                                ("spec stale or unsupported",), Decimal(0))
        current = decimal(inputs.current_symbol_qty)
        if current != 0 and requested != 0 and current * requested > 0:
            return RiskDecision(Decimal(0), RunState.PAUSED, False,
                                ("pyramiding prohibited",), Decimal(0))
        drawdown = max(Decimal(0), (peak - equity) / peak)
        cap, state, exit_required = drawdown_cap(drawdown)
        if cap == 0:
            return RiskDecision(Decimal(0), state, False,
                                ("drawdown at or above 20 percent",), cap,
                                exit_intent_required=exit_required)
        max_notional = min(equity * cap, equity * self.HARD_GROSS)
        reasons: list[str] = []
        available_notional = max(
            Decimal(0), max_notional - abs(decimal(inputs.other_gross_notional)))
        final_notional_limit = min(
            available_notional, equity * self.HARD_SYMBOL, equity * self.HARD_NET)
        final_qty_limit = final_notional_limit / (mark * spec.contract_multiplier)
        if requested > 0:
            upper = final_qty_limit - current
            lower = max(Decimal(0), -final_qty_limit - current)
            magnitude = min(requested, max(Decimal(0), upper))
        else:
            upper = current + final_qty_limit
            lower = max(Decimal(0), current - final_qty_limit)
            magnitude = min(abs(requested), max(Decimal(0), upper))
        magnitude = round_qty_toward_zero(magnitude, spec.step_size)
        if magnitude < lower:
            return RiskDecision(Decimal(0), RunState.PAUSED, False,
                                ("no order satisfies hard exposure caps",), cap)
        candidate = magnitude if requested >= 0 else -magnitude
        if abs(candidate) < abs(requested):
            reasons.append("exposure capped")
        max_steps = int((abs(candidate) / spec.step_size).to_integral_value(rounding=ROUND_FLOOR)) + 1
        max_steps = min(max_steps, 100_000)
        for _ in range(max_steps):
            order_qty = abs(candidate)
            if order_qty == 0:
                break
            final_qty = current + candidate
            final_notional = abs(final_qty) * mark * spec.contract_multiplier
            order_notional = order_qty * mark * spec.contract_multiplier
            gross = abs(decimal(inputs.other_gross_notional)) + final_notional
            if order_qty < spec.min_qty or order_notional < spec.min_notional:
                candidate = Decimal(0)
                reasons.append("minimum quantity/notional not met")
                break
            if (gross > max_notional or final_notional > equity * self.HARD_SYMBOL
                    or final_notional > equity * self.HARD_NET):
                if "exposure capped" not in reasons:
                    reasons.append("exposure capped")
                candidate -= spec.step_size * (Decimal(1) if candidate > 0 else Decimal(-1))
                candidate = round_qty_toward_zero(candidate, spec.step_size)
                continue
            if final_notional and not tier.supports(final_notional, inputs.decision_time):
                return RiskDecision(Decimal(0), RunState.PAUSED, False,
                                    ("tier stale or unsupported",), cap)
            im = initial_margin(final_notional, self.MARGIN_LEVERAGE_SETTING)
            fc = free_collateral(equity, im, inputs.estimated_fees, inputs.adverse_known_funding)
            maint = maintenance_requirement(final_notional, tier)
            coverage = maintenance_coverage(equity, maint)
            liq = liquidation_price(signed_qty=final_qty, entry_price=mark,
                                    isolated_margin=im,
                                    multiplier=spec.contract_multiplier, tier=tier)
            distance = liquidation_distance(mark, liq)
            passes = (fc >= equity * self.FREE_COLLATERAL_MIN
                      and (coverage is None or coverage >= self.MAINTENANCE_COVERAGE_MIN)
                      and (distance is None or distance >= self.LIQUIDATION_DISTANCE_MIN))
            if passes:
                return RiskDecision(candidate, state, True, tuple(reasons), cap)
            candidate -= spec.step_size * (Decimal(1) if candidate > 0 else Decimal(-1))
            candidate = round_qty_toward_zero(candidate, spec.step_size)
        reasons.append("no quantity satisfies simultaneous buffers")
        return RiskDecision(Decimal(0), RunState.PAUSED, False, tuple(reasons), cap)
