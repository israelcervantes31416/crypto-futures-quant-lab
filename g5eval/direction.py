"""Dirección r90 (frozen §4/§7): retorno logarítmico estrictamente rezagado.

r90(i,t) = ln(close(i,t)/close(i,t-90d)); en 4h usa exactamente los cierres de
t y t-540 barras; en daily t y t-90 barras. Endpoints exactos: si falta el
cierre rezagado no se sustituye ni interpola (el símbolo queda FLAT por
inelegibilidad, nunca con dato inventado).
"""
from __future__ import annotations

from decimal import Decimal, localcontext

from . import protocol
from .errors import ProtocolViolation

LONG = 1
SHORT = -1
FLAT = 0

_PRECISION = 34


def r90_log_return(closes: tuple[Decimal, ...], index: int, interval: str) -> Decimal | None:
    """r90 al cierre `index`; None si el endpoint rezagado exacto no existe."""
    lookback = protocol.DIRECTION_LOOKBACK_BARS[interval]
    lag_index = index - lookback
    if lag_index < 0 or index >= len(closes):
        return None
    current, lagged = closes[index], closes[lag_index]
    if current <= 0 or lagged <= 0:
        raise ProtocolViolation("non-positive close inside r90 endpoints")
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        return (current / lagged).ln()


def state_from_r90(r90: Decimal | None, band: Decimal, sigma_valid: bool) -> int:
    """LONG si r90 > b; SHORT si r90 < -b; FLAT en otro caso o sigma inválida."""
    if r90 is None or not sigma_valid:
        return FLAT
    if band < 0:
        raise ProtocolViolation("band must be non-negative")
    if r90 > band:
        return LONG
    if r90 < -band:
        return SHORT
    return FLAT


def benchmark_state_from_r90(r90: Decimal | None, sigma_valid: bool) -> int:
    """Benchmark sin banda (frozen §8): sign(r90); FLAT solo si r90=0,
    ineligible o sigma inválida. Ninguna otra diferencia con la primaria."""
    if r90 is None or not sigma_valid:
        return FLAT
    if r90 > 0:
        return LONG
    if r90 < 0:
        return SHORT
    return FLAT
