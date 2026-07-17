"""sigma30 (frozen §6): desviación estándar de 30 días de log-retornos.

Ventana exacta: 180 retornos 4h (181 cierres) o 30 retornos daily (31 cierres),
terminando en el cierre de decisión. Sin winsorización, sin floors, sin
annualización (los pesos inverse-vol son invariantes a reescalado). ddof=1
(TECH_DECISION TD-01). Datos faltantes o inválidos producen None, que el
contrato convierte en inelegibilidad/FLAT, nunca en dato sustituido.
"""
from __future__ import annotations

from decimal import Decimal, localcontext

from . import protocol

_PRECISION = 34


def sigma30(closes: tuple[Decimal, ...], index: int, interval: str) -> Decimal | None:
    """Desviación estándar muestral de los log-retornos de la ventana; None si
    la ventana no está completa, hay cierres no positivos o sigma no es > 0."""
    window = protocol.SIGMA_WINDOW_RETURNS[interval]
    start = index - window
    if start < 0 or index >= len(closes):
        return None
    segment = closes[start:index + 1]
    if any(price <= 0 for price in segment):
        return None
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        returns = [(segment[j + 1] / segment[j]).ln() for j in range(window)]
        n = Decimal(window)
        mean = sum(returns, Decimal(0)) / n
        ddof = Decimal(protocol.SIGMA_DDOF)
        variance = sum(((r - mean) ** 2 for r in returns), Decimal(0)) / (n - ddof)
        if variance <= 0:
            return None
        sigma = variance.sqrt()
    return sigma if sigma > 0 else None
