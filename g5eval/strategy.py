"""Decisión por símbolo y plan de rebalanceo compuesto con D-32.

La estrategia calcula exactamente los targets congelados (frozen §7). El perfil
de riesgo ratificado D-31/D-32 (motor G4) solo reduce o veta: los incrementos
de exposición en la misma dirección (pyramiding según el motor cerrado) no se
emiten como órdenes; quedan registrados como supresiones deterministas. Un flip
se descompone en cierre y apertura explícitos (frozen §7). Nada aquí observa
resultados: las reglas son fijas ex ante.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, localcontext

from g4sim.sizing import round_qty_toward_zero
from g4sim.types import InstrumentSpec, Side

from .direction import FLAT, LONG, SHORT, benchmark_state_from_r90, r90_log_return, state_from_r90
from .errors import ProtocolViolation
from .volatility import sigma30
from .weights import inverse_vol_weights

_PRECISION = 34


@dataclass(frozen=True)
class SymbolDecision:
    symbol: str
    decision_time: int
    r90: Decimal | None
    sigma: Decimal | None
    band: Decimal | None
    state: int
    eligible: bool
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class OrderPlanItem:
    """Orden ejecutable o supresión registrada, en orden determinista."""
    kind: str                 # OPEN | REDUCE | CLOSE | SUPPRESSED_D32 | RESIDUAL_BELOW_MINIMUM
    symbol: str
    side: Side | None
    order_notional: Decimal   # nocional del delta a ejecutar (>= 0)
    target_weight: Decimal
    reduce_only: bool
    detail: str


def compute_symbol_decision(*, symbol: str, closes: tuple[Decimal, ...],
                            decision_index: int, decision_time: int,
                            interval: str, band: Decimal | None,
                            eligible: bool, reasons: tuple[str, ...],
                            variant: str = "primary") -> SymbolDecision:
    """Estado LONG/SHORT/FLAT del símbolo en el cierre `decision_index`.

    `variant`: "primary" aplica la banda congelada; "no_band" es el benchmark
    sin banda (sign(r90)) con todo lo demás idéntico.
    """
    r90 = r90_log_return(closes, decision_index, interval)
    sigma = sigma30(closes, decision_index, interval)
    sigma_valid = sigma is not None
    if not eligible:
        state = FLAT
    elif variant == "primary":
        if band is None:
            raise ProtocolViolation(
                "primary variant requires a band with valid provenance")
        state = state_from_r90(r90, band, sigma_valid)
    elif variant == "no_band":
        state = benchmark_state_from_r90(r90, sigma_valid)
    else:
        raise ProtocolViolation(f"unknown strategy variant: {variant}")
    return SymbolDecision(symbol=symbol, decision_time=decision_time, r90=r90,
                          sigma=sigma, band=band, state=state,
                          eligible=eligible, reasons=reasons)


def portfolio_weights(decisions: dict[str, SymbolDecision]) -> dict[str, Decimal]:
    states = {symbol: decision.state for symbol, decision in decisions.items()}
    sigmas = {symbol: decision.sigma for symbol, decision in decisions.items()}
    return inverse_vol_weights(states, sigmas)


def plan_rebalance(*, weights: dict[str, Decimal], equity: Decimal,
                   current_qty: dict[str, Decimal],
                   executable_prices: dict[str, Decimal],
                   specs: dict[str, InstrumentSpec]) -> tuple[OrderPlanItem, ...]:
    """Plan determinista de órdenes delta hacia los pesos objetivo.

    Reglas de composición (todas registradas):
    - incremento en la misma dirección => SUPPRESSED_D32 (el motor lo vetaría
      como pyramiding y el RiskEngine solo reduce/veta);
    - flip => CLOSE explícito seguido de OPEN (frozen §7);
    - delta bajo min_qty/min_notional => RESIDUAL_BELOW_MINIMUM (los mínimos
      nunca aumentan exposición, D-31).
    """
    if equity <= 0:
        raise ProtocolViolation("equity must be positive to plan a rebalance")
    plan: list[OrderPlanItem] = []
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        for symbol in sorted(weights):
            weight = weights[symbol]
            spec = specs[symbol]
            price = executable_prices[symbol]
            if price <= 0:
                raise ProtocolViolation(f"non-positive executable price: {symbol}")
            current = current_qty.get(symbol, Decimal(0))
            target_notional = abs(weight) * equity
            raw_target_qty = target_notional / (price * spec.contract_multiplier)
            target_qty = round_qty_toward_zero(raw_target_qty, spec.step_size)
            signed_target = target_qty if weight > 0 else -target_qty
            if weight == 0:
                signed_target = Decimal(0)

            def _minimum_ok(qty: Decimal) -> bool:
                notional = abs(qty) * price * spec.contract_multiplier
                return abs(qty) >= spec.min_qty and notional >= spec.min_notional

            if signed_target == current:
                continue
            flip = current != 0 and signed_target != 0 and (current > 0) != (signed_target > 0)
            if flip:
                plan.append(OrderPlanItem(
                    kind="CLOSE", symbol=symbol,
                    side=Side.SELL if current > 0 else Side.BUY,
                    order_notional=abs(current) * price * spec.contract_multiplier,
                    target_weight=weight, reduce_only=True,
                    detail="flip: cierre explicito antes de abrir el lado opuesto"))
                if _minimum_ok(signed_target):
                    plan.append(OrderPlanItem(
                        kind="OPEN", symbol=symbol,
                        side=Side.BUY if signed_target > 0 else Side.SELL,
                        order_notional=abs(signed_target) * price * spec.contract_multiplier,
                        target_weight=weight, reduce_only=False,
                        detail="flip: apertura del lado opuesto como evento separado"))
                else:
                    plan.append(OrderPlanItem(
                        kind="RESIDUAL_BELOW_MINIMUM", symbol=symbol, side=None,
                        order_notional=Decimal(0), target_weight=weight,
                        reduce_only=False,
                        detail="apertura del flip bajo min_qty/min_notional"))
                continue
            if current == 0:
                if _minimum_ok(signed_target):
                    plan.append(OrderPlanItem(
                        kind="OPEN", symbol=symbol,
                        side=Side.BUY if signed_target > 0 else Side.SELL,
                        order_notional=abs(signed_target) * price * spec.contract_multiplier,
                        target_weight=weight, reduce_only=False,
                        detail="apertura desde FLAT hacia el target congelado"))
                elif signed_target != 0:
                    plan.append(OrderPlanItem(
                        kind="RESIDUAL_BELOW_MINIMUM", symbol=symbol, side=None,
                        order_notional=Decimal(0), target_weight=weight,
                        reduce_only=False,
                        detail="apertura bajo min_qty/min_notional"))
                continue
            delta = signed_target - current
            same_direction_increase = abs(signed_target) > abs(current)
            if same_direction_increase:
                plan.append(OrderPlanItem(
                    kind="SUPPRESSED_D32", symbol=symbol, side=None,
                    order_notional=Decimal(0), target_weight=weight,
                    reduce_only=False,
                    detail="incremento en la misma direccion suprimido: el perfil "
                           "D-32 (motor G4) veta pyramiding; RiskEngine solo "
                           "reduce/veta"))
                continue
            reduce_qty = round_qty_toward_zero(abs(delta), spec.step_size)
            if reduce_qty == 0:
                continue
            close_all = signed_target == 0
            if not close_all and not _minimum_ok(reduce_qty):
                plan.append(OrderPlanItem(
                    kind="RESIDUAL_BELOW_MINIMUM", symbol=symbol, side=None,
                    order_notional=Decimal(0), target_weight=weight,
                    reduce_only=True,
                    detail="reduccion parcial bajo min_qty/min_notional"))
                continue
            if close_all and not _minimum_ok(abs(current)):
                plan.append(OrderPlanItem(
                    kind="RESIDUAL_BELOW_MINIMUM", symbol=symbol, side=None,
                    order_notional=Decimal(0), target_weight=weight,
                    reduce_only=True,
                    detail="cierre bajo minimos contractuales: restriccion del "
                           "motor cerrado registrada; la posicion permanece"))
                continue
            qty = abs(current) if close_all else reduce_qty
            plan.append(OrderPlanItem(
                kind="CLOSE" if close_all else "REDUCE", symbol=symbol,
                side=Side.SELL if current > 0 else Side.BUY,
                order_notional=qty * price * spec.contract_multiplier,
                target_weight=weight, reduce_only=True,
                detail="cierre total hacia FLAT" if close_all
                       else "reduccion hacia el target congelado"))
    return tuple(plan)
