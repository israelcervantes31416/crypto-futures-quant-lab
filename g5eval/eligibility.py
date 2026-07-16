"""Elegibilidad point-in-time del universo (frozen §5, D-25).

Reglas de inclusión evaluadas en cada decision_time con available_time <=
decision_time: spec activo conocido, cierres exactos de 90 días, >=99 % de 180
barras válidas en los 30 días previos con endpoints exactos, precio y
quote-volume positivos no stale, mediana de quote-volume diario de 30 días
estrictamente rezagada positiva y provenance de fee/funding suficiente.
La causa de inelegibilidad se conserva: warm-up/status produce FLAT; un
faltante crítico posterior invalida el intervalo (no se convierte en FLAT).
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from . import protocol
from .dataio import Bar


@dataclass(frozen=True)
class EligibilityResult:
    symbol: str
    eligible: bool
    reasons: tuple[str, ...]
    produces_flat: bool   # True: warm-up/status => FLAT; False: invalida intervalo


def median_lagged_daily_quote_volume(daily_bars: tuple[Bar, ...],
                                     decision_time_ms: int) -> Decimal | None:
    """Mediana de quote_volume diario de la ventana de 30 días estrictamente
    rezagada (solo barras con available_time <= decision_time)."""
    usable = [bar for bar in daily_bars if bar.available_time <= decision_time_ms]
    window = usable[-protocol.LIQUIDITY_MEDIAN_WINDOW_DAYS:]
    if len(window) < protocol.LIQUIDITY_MEDIAN_WINDOW_DAYS:
        return None
    values = sorted(bar.quote_volume for bar in window)
    middle = len(values) // 2
    if len(values) % 2 == 1:
        return values[middle]
    return (values[middle - 1] + values[middle]) / Decimal(2)


def evaluate_eligibility(*, symbol: str, bars_4h: tuple[Bar, ...],
                         daily_bars: tuple[Bar, ...], decision_index: int,
                         decision_time_ms: int, spec_known_pit: bool,
                         fee_provenance_ok: bool, funding_provenance_ok: bool
                         ) -> EligibilityResult:
    reasons: list[str] = []
    flat_causes: list[str] = []

    lookback = protocol.DIRECTION_LOOKBACK_BARS["4h"]
    if decision_index - lookback < 0:
        flat_causes.append("warm-up insuficiente: falta el cierre exacto de 90 dias")
    else:
        bar_now = bars_4h[decision_index]
        bar_lag = bars_4h[decision_index - lookback]
        if bar_now.available_time > decision_time_ms:
            flat_causes.append("cierre de decision aun no disponible")
        if bar_lag.event_time != bar_now.event_time - lookback * protocol.BAR_4H_MS:
            reasons.append("endpoint rezagado inexacto: intervalo invalido")

    # Ventana de 180 barras terminando en el cierre de decisión (los «30 días
    # previos» del frozen §5 medidos hasta el cierre que genera la señal; el
    # cierre de decisión ya está disponible y no introduce futuro).
    window = protocol.ELIGIBILITY_WINDOW_BARS_4H
    start = decision_index - window + 1
    if start < 0:
        flat_causes.append("ventana de 30 dias incompleta")
    else:
        segment = bars_4h[start:decision_index + 1]
        valid = sum(1 for bar in segment
                    if bar.close > 0 and bar.quote_volume >= 0
                    and bar.available_time <= decision_time_ms)
        fraction = Decimal(valid) / Decimal(window)
        if fraction < protocol.ELIGIBILITY_MIN_VALID:
            flat_causes.append(
                f"ventana bajo 99%: {valid}/{window} barras validas")
        endpoint = segment[-1]
        if endpoint.close <= 0 or endpoint.quote_volume <= 0:
            flat_causes.append("precio o quote-volume no positivo/stale en el endpoint")

    median_qv = median_lagged_daily_quote_volume(daily_bars, decision_time_ms)
    if median_qv is None or median_qv <= 0:
        flat_causes.append("mediana 30d de quote-volume rezagada no positiva")

    if not spec_known_pit:
        flat_causes.append("spec activo no conocido point-in-time")
    if not fee_provenance_ok:
        flat_causes.append("provenance de fee insuficiente")
    if not funding_provenance_ok:
        flat_causes.append("provenance de funding insuficiente")

    eligible = not reasons and not flat_causes
    return EligibilityResult(
        symbol=symbol, eligible=eligible,
        reasons=tuple(reasons + flat_causes),
        produces_flat=not reasons,
    )
