"""Metadata de microestructura para shortfall y determinación del frozen.

Este módulo inventaría la DISPONIBILIDAD oficial de datasets (bookTicker,
bookDepth, trades, aggTrades, …) para el periodo development. NO calibra:
la calibración real exige que el frozen determine completamente dataset,
selección temporal, muestreo, fórmula, agregación y escenario. La función
`calibration_determinacy()` registra, con citas literales del frozen, qué
decisiones NO están preinscritas; mientras existan, `CalibrationBlocked` es
la única salida posible de cualquier intento de calibrar.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .errors import CalibrationBlocked, EvidenceError, OrphanClaim

DEVELOPMENT_START_MS = 1_585_612_800_000   # 2020-03-31T00:00:00Z (split manifest G5)
DEVELOPMENT_END_MS = 1_704_758_400_000     # 2024-01-09T00:00:00Z (split manifest G5)


@dataclass(frozen=True)
class DatasetAvailability:
    dataset: str
    symbol: str
    cadence: str                # daily | monthly
    granularity: str
    fields: tuple[str, ...]
    first_available_date: str   # YYYY-MM-DD del primer archivo oficial
    first_available_ms: int
    typical_size_bytes: int | None
    snapshot_ids: tuple[str, ...]
    limitations: str

    def __post_init__(self) -> None:
        if not self.snapshot_ids:
            raise OrphanClaim(
                f"dataset availability without listing evidence: "
                f"{self.dataset}/{self.symbol}")

    def development_coverage(self) -> Decimal:
        span = DEVELOPMENT_END_MS - DEVELOPMENT_START_MS
        start = max(self.first_available_ms, DEVELOPMENT_START_MS)
        covered = max(0, DEVELOPMENT_END_MS - start)
        return Decimal(covered) / Decimal(span)


def calibration_determinacy() -> dict:
    """Decisiones que el frozen SÍ fija y las que NO fija para calibrar.

    Determinado por frozen §12: estadístico objetivo (implementation shortfall
    one-way contra el mid del primer instante ejecutable), dimensiones de la
    calibración (símbolo, bucket UTC 4h, participación), partición
    (development), percentiles por escenario (p50/p90/peor) y regla de
    congelación («valores se materializan sin observar resultados y se
    congelan por bloque de 30 días usando solo información previa ya liberada
    por el embargo»).

    NO determinado (sin regla preinscrita en frozen ni contratos):
    """
    return {
        "determined": {
            "statistic": "implementation shortfall one-way contra mid del primer instante ejecutable (frozen §12)",
            "dimensions": "por símbolo, bucket UTC 4h y participación (frozen §12)",
            "partition": "development únicamente (frozen §10/§12)",
            "scenario_percentiles": "base=p50, adverso=p90, stress=peor (frozen §12)",
            "freeze_rule": "congelada por bloque de 30 días con información previa liberada por embargo (frozen §12)",
        },
        "undetermined": [
            "dataset exacto de calibración: el frozen dice «muestra pública L1/trades» sin fijar bookTicker vs bookDepth vs trades ni su combinación",
            "regla de selección temporal de la muestra dentro de development (qué días/meses, cuántos, con qué criterio determinista)",
            "regla de muestreo intra-dia (todas las actualizaciones, submuestreo, alineación al grid 4h)",
            "estimador concreto del shortfall one-way desde L1/trades (half-spread al instante ejecutable, precio de trade vs mid, ventana de agregación)",
            "modelo de participación (cómo se computa la participación y su bucketing)",
            "número mínimo de observaciones por bucket para validez",
        ],
        "conclusion": "REQUIRES_HUMAN_PROTOCOL_DECISION",
        "frozen_quote": ("«implementation shortfall one-way agregado contra mid "
                         "del primer instante ejecutable, calibrado en development "
                         "con muestra pública L1/trades por símbolo, bucket UTC 4h "
                         "y participación» (frozen §12)"),
    }


def assert_calibration_allowed() -> None:
    """Fail-closed: mientras existan decisiones no preinscritas, no se calibra."""
    determinacy = calibration_determinacy()
    if determinacy["undetermined"]:
        missing = "; ".join(determinacy["undetermined"][:3]) + "…"
        raise CalibrationBlocked(
            "calibración de shortfall bloqueada: el frozen no determina "
            f"completamente la metodología ({missing}); clasificación "
            "REQUIRES_HUMAN_PROTOCOL_DECISION — no se inventa metodología")


def development_l1_summary(inventory: tuple[DatasetAvailability, ...]) -> dict:
    """Resumen de cobertura development por dataset (solo metadata)."""
    rows = {}
    for item in inventory:
        key = f"{item.dataset}.{item.symbol}"
        rows[key] = {
            "first_available": item.first_available_date,
            "development_coverage_fraction": str(item.development_coverage()),
            "granularity": item.granularity,
            "limitations": item.limitations,
        }
    if not rows:
        raise EvidenceError("empty microstructure inventory")
    return rows
