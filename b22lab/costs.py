"""B22 — costos y realidad de ejecución.

Tres decisiones que cambian el resultado y por eso se explican.

**Nunca se asume maker.** El incumbent modela taker y B22 mantiene ese piso. Una
orden maker puede no ejecutarse, y un backtest que la da por ejecutada convierte
una hipótesis frágil en una aparentemente sólida. Si algún día se modela maker,
tendrá que modelarse también su probabilidad de no ejecución.

**El funding es el real, no una constante.** El modelo del incumbent usa 1 bps
cada 8 horas para todos los símbolos y todas las fechas. El panel TRAIN trae
``funding_applied`` por símbolo y por barra, disponible causalmente. Usar el dato
real importa: en cripto el funding de una altcoin en tensión es de otro orden que
el de BTC, y una estrategia de carry evaluada con una constante mide otra cosa.

**El spread se aproxima y se declara.** El panel no tiene libro de órdenes, así
que no hay spread observado. Se aproxima con el rango intrabarra y el número de
trades, y se acota por abajo con un piso conservador. Es una aproximación, no una
medición, y por eso el escenario adverso multiplica el slippage: si la ventaja
sólo existe con el spread optimista, no existe.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

#: Calibración base heredada del incumbent, para que la comparación sea justa.
TAKER_FEE_RATE = 0.0005
SLIPPAGE_BPS_PER_SIDE = 1.5

#: Piso de spread en bps. Por debajo de esto no se cree ningún spread estimado:
#: los símbolos menos líquidos del universo no cotizan a un tick.
MINIMUM_SPREAD_BPS = 0.5
MAXIMUM_SPREAD_BPS = 25.0

#: Filtros de ejecución. Son los del replay del incumbent.
STEP_SIZE = 0.001
MINIMUM_QUANTITY = 0.001
MINIMUM_NOTIONAL = 5.0


@dataclass(frozen=True)
class CostModel:
    """Costos por lado y por tenencia, con escenarios adversos explícitos."""

    taker_fee_rate: float = TAKER_FEE_RATE
    slippage_bps_per_side: float = SLIPPAGE_BPS_PER_SIDE
    spread_multiplier: float = 1.0
    adverse_slippage_multiplier: float = 1.0
    #: Escala global de estrés. 1.0 base, 2.0 el doble de todo.
    stress: float = 1.0

    def stressed(self, multiplier: float) -> "CostModel":
        return replace(self, stress=float(multiplier))

    def adverse(self) -> "CostModel":
        """Slippage adverso: el peor lado del spread en cada ejecución."""
        return replace(self, adverse_slippage_multiplier=3.0)

    def fee_fraction(self) -> float:
        return self.taker_fee_rate * self.stress

    def slippage_fraction(self, spread_bps) -> np.ndarray:
        """Slippage por lado como fracción del notional.

        Se toma el máximo entre el slippage calibrado y la mitad del spread
        estimado: cruzar el spread cuesta al menos media horquilla, y suponer
        menos es regalarse ejecución.
        """
        calibrated = self.slippage_bps_per_side / 10_000.0
        half_spread = np.asarray(spread_bps, dtype=np.float64) / 2.0 / 10_000.0
        return (
            np.maximum(calibrated, half_spread * self.spread_multiplier)
            * self.adverse_slippage_multiplier * self.stress)

    def round_trip_fraction(self, spread_bps) -> np.ndarray:
        """Costo completo de entrar y salir, como fracción del notional."""
        per_side = self.fee_fraction() + self.slippage_fraction(spread_bps)
        return 2.0 * per_side


def spread_bps_proxy(high: np.ndarray, low: np.ndarray, close: np.ndarray,
                     count: np.ndarray) -> np.ndarray:
    """Spread aproximado en bps a partir del rango y la actividad.

    Intuición: el rango de una barra con muy pocos trades está dominado por el
    propio spread, mientras que en una barra con miles de trades el rango es
    movimiento y el spread es una fracción pequeña. Se usa
    ``rango / sqrt(trades)`` como escala y se acota entre un piso y un techo
    para que ni un símbolo ilíquido produzca un spread absurdo ni uno líquido
    parezca gratis.
    """
    with np.errstate(invalid="ignore", divide="ignore"):
        range_fraction = (high - low) / np.maximum(close, 1e-12)
        trades = np.maximum(np.nan_to_num(count, nan=1.0), 1.0)
        estimate = range_fraction / np.sqrt(trades) * 10_000.0
    estimate = np.where(np.isfinite(estimate), estimate, MAXIMUM_SPREAD_BPS)
    return np.clip(estimate, MINIMUM_SPREAD_BPS, MAXIMUM_SPREAD_BPS)


def funding_cost_fraction(funding_applied: np.ndarray, *, entry_index: int,
                          exit_index: int, column: int, side: int) -> float:
    """Funding realmente pagado o cobrado entre entrada y salida.

    ``funding_applied`` es la tasa aplicada en esa barra. Un LONG paga cuando la
    tasa es positiva y cobra cuando es negativa; el SHORT al contrario. Devolver
    siempre un costo positivo sería tratar el carry favorable como si no
    existiera, que es justo lo que impide evaluar una hipótesis de carry.
    """
    window = funding_applied[entry_index + 1:exit_index + 1, column]
    if window.size == 0:
        return 0.0
    total = float(np.nansum(window))
    return total * (1.0 if side > 0 else -1.0)


def quantize_quantity(quantity: float, *, step: float = STEP_SIZE) -> float:
    from decimal import ROUND_DOWN, Decimal

    value = (Decimal(str(quantity)) / Decimal(str(step))).to_integral_value(
        rounding=ROUND_DOWN) * Decimal(str(step))
    return float(value)


def admissible(quantity: float, price: float) -> tuple[bool, str]:
    if quantity < MINIMUM_QUANTITY:
        return False, "BELOW_MIN_QTY"
    if quantity * price < MINIMUM_NOTIONAL:
        return False, "BELOW_MIN_NOTIONAL"
    return True, ""
