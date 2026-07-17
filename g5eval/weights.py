"""Ponderación inversa a la volatilidad (frozen §7).

Entre estados no FLAT: w(i,t) = [state(i,t)/sigma30(i,t)] / sum_j[1/sigma30(j,t)]
con j recorriendo los activos activos. Exposición bruta normalizada a 1; si
solo un activo está activo, abs(w)=1; si ninguno, 0. Los activos inelegibles
tienen peso cero y no entran en la normalización.
"""
from __future__ import annotations

from decimal import Decimal, localcontext

from .direction import FLAT
from .errors import ProtocolViolation

_PRECISION = 34


def inverse_vol_weights(states: dict[str, int],
                        sigmas: dict[str, Decimal | None]) -> dict[str, Decimal]:
    weights: dict[str, Decimal] = {symbol: Decimal(0) for symbol in states}
    active = [symbol for symbol, state in states.items()
              if state != FLAT and sigmas.get(symbol) is not None]
    for symbol in active:
        sigma = sigmas[symbol]
        if sigma is None or sigma <= 0:
            raise ProtocolViolation(f"active symbol with invalid sigma: {symbol}")
    if not active:
        return weights
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        denominator = sum((Decimal(1) / sigmas[symbol] for symbol in active), Decimal(0))
        for symbol in active:
            weights[symbol] = (Decimal(states[symbol]) / sigmas[symbol]) / denominator
    return weights
