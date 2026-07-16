"""Banda b(i,t) y calibración de costos point-in-time (frozen §4/§12, D-30).

b(i,t) = fee_taker_round_trip(i,t) + shortfall_adverse_round_trip(i,t), sin
funding, con calibración/provenance disponible y CONGELADA antes de
decision_time. La ausencia de una fuente point-in-time exigida no se rellena:
produce MissingPointInTimeSource y bloquea el trial (mandato G5, condición de
parada «falta de una fuente point-in-time requerida»).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from . import protocol
from .errors import MissingPointInTimeSource, ProtocolViolation


@dataclass(frozen=True)
class Provenance:
    source_url: str
    as_of_utc: str
    observed_at_utc: str
    sha256: str
    venue: str
    detail: str = ""

    def __post_init__(self) -> None:
        if not (self.source_url and self.as_of_utc and self.sha256 and self.venue):
            raise ProtocolViolation("cost provenance is incomplete")


@dataclass(frozen=True)
class FeeCalibration:
    """Tarifa taker aplicable con provenance verificable (frozen §12).

    `point_in_time=True` exige que la tarifa fuera la oficial vigente al fill.
    `point_in_time=False` marca CONSERVATIVE_FEE_BACKFILL: mayor taker no-VIP
    oficialmente documentada entre snapshots verificables del mismo
    venue/producto; cada fill queda etiquetado y su turnover se reporta aparte.
    """
    taker_rate: Decimal
    provenance: Provenance
    point_in_time: bool
    label: str | None = None

    def __post_init__(self) -> None:
        if self.taker_rate < 0:
            raise ProtocolViolation("taker fee cannot be negative")
        if not self.point_in_time and self.label != protocol.FEE_FALLBACK_LABEL:
            raise ProtocolViolation(
                "non point-in-time fee must be labeled CONSERVATIVE_FEE_BACKFILL")


@dataclass(frozen=True)
class ShortfallCalibration:
    """Shortfall one-way calibrado en development (frozen §12).

    Percentiles p50/p90/worst de implementation shortfall one-way contra el mid
    del primer instante ejecutable, con muestra pública L1/trades por símbolo y
    bucket UTC 4h, cuya ventana de calibración DEBE estar contenida en la
    partición development y ser previa a todo decision_time que la use.
    """
    symbol: str
    p50: Decimal
    p90: Decimal
    worst: Decimal
    sample_window_start_ms: int
    sample_window_end_ms: int
    buckets_covered: tuple[int, ...]
    provenance: Provenance

    def __post_init__(self) -> None:
        if not (Decimal(0) <= self.p50 <= self.p90 <= self.worst):
            raise ProtocolViolation("shortfall percentiles must be ordered and >=0")
        if self.sample_window_end_ms <= self.sample_window_start_ms:
            raise ProtocolViolation("shortfall calibration window is empty")

    def percentile(self, key: str) -> Decimal:
        return {"p50": self.p50, "p90": self.p90, "worst": self.worst}[key]


@dataclass(frozen=True)
class CostCalibrationSet:
    """Calibraciones por símbolo; la validación es fail-closed por diseño."""
    fees: dict[str, FeeCalibration] = field(default_factory=dict)
    shortfalls: dict[str, ShortfallCalibration] = field(default_factory=dict)

    def require_fee(self, symbol: str, decision_time_ms: int) -> FeeCalibration:
        fee = self.fees.get(symbol)
        if fee is None:
            raise MissingPointInTimeSource(
                "G5-BLK-001",
                "frozen §12: «prioridad absoluta a taker oficial vigente al fill…"
                "Ausencia total de documentación oficial verificable invalida el "
                "resultado neto»",
                f"no existe tarifa taker verificable para {symbol}")
        return fee

    def require_shortfall(self, symbol: str, decision_time_ms: int,
                          development_start_ms: int, development_end_ms: int
                          ) -> ShortfallCalibration:
        cal = self.shortfalls.get(symbol)
        if cal is None:
            raise MissingPointInTimeSource(
                "G5-BLK-002",
                "frozen §12: «implementation shortfall one-way… calibrado en "
                "development con muestra pública L1/trades»; §4: el bloque no es "
                "evaluable si falta provenance válida para algún b(i,t_k)",
                f"no existe calibración de shortfall para {symbol}")
        inside_development = (development_start_ms <= cal.sample_window_start_ms
                              and cal.sample_window_end_ms <= development_end_ms)
        if not inside_development:
            raise MissingPointInTimeSource(
                "G5-BLK-002",
                "frozen §12: calibración en development; §12: los valores se "
                "congelan por bloque «usando solo información previa ya liberada "
                "por el embargo»",
                f"la muestra de shortfall de {symbol} no pertenece a development")
        if cal.sample_window_end_ms > decision_time_ms:
            raise MissingPointInTimeSource(
                "G5-BLK-002",
                "frozen §4: calibración «disponible y congelada antes de "
                "decision_time»",
                f"la calibración de shortfall de {symbol} es posterior a la decisión")
        return cal


def band_value(fee: FeeCalibration, shortfall: ShortfallCalibration) -> Decimal:
    """b(i,t) como retorno round-trip: 2×fee_taker + 2×shortfall_adverse(p90)."""
    one_way_adverse = shortfall.percentile(
        protocol.SHORTFALL_PERCENTILE_BY_SCENARIO["adverse"])
    return (protocol.ROUND_TRIP_MULTIPLIER * fee.taker_rate
            + protocol.ROUND_TRIP_MULTIPLIER * one_way_adverse)
