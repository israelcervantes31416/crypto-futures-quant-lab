"""Historial point-in-time de especificaciones contractuales por evidencia.

Regla dura: un intervalo de spec solo es OFICIAL_EFECTIVO si existe evidencia
oficial (announcement/changelog con fecha efectiva, o snapshot fechado) que
lo respalde. Está prohibido aplicar exchangeInfo actual retroactivamente,
inventar intervalos o presuponer que un filtro nunca cambió.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .errors import CoverageGap, EvidenceError, OrphanClaim

CERTAINTY_OFFICIAL = "OFFICIAL_EFFECTIVE"
CERTAINTY_OBSERVED_POINT = "OBSERVED_AT_POINT"   # válido solo EN el instante observado
REQUIRED_FIELDS = ("tick_size", "step_size", "min_qty", "min_notional")


@dataclass(frozen=True)
class SpecClaim:
    claim_id: str
    symbol: str
    field: str
    value: str
    certainty: str
    valid_from_ms: int | None
    valid_to_ms: int | None
    observed_at_utc: str
    snapshot_ids: tuple[str, ...]
    detail: str

    def __post_init__(self) -> None:
        if self.certainty not in (CERTAINTY_OFFICIAL, CERTAINTY_OBSERVED_POINT):
            raise EvidenceError(f"unknown certainty: {self.certainty}")
        if not self.snapshot_ids:
            raise OrphanClaim(f"spec claim without evidence: {self.claim_id}")
        Decimal(self.value)   # el valor debe ser numérico canónico


class SpecsEvidence:
    def __init__(self, claims: tuple[SpecClaim, ...],
                 known_snapshot_ids: set[str]) -> None:
        for claim in claims:
            missing = [s for s in claim.snapshot_ids if s not in known_snapshot_ids]
            if missing:
                raise OrphanClaim(
                    f"spec claim {claim.claim_id} cites unknown snapshots: {missing}")
        self.claims = tuple(claims)

    def official_intervals(self, symbol: str, field: str) -> tuple[SpecClaim, ...]:
        rows = [c for c in self.claims
                if c.symbol == symbol and c.field == field
                and c.certainty == CERTAINTY_OFFICIAL and c.valid_from_ms is not None]
        rows.sort(key=lambda c: c.valid_from_ms)
        for earlier, later in zip(rows, rows[1:]):
            if earlier.valid_to_ms is None or earlier.valid_to_ms > later.valid_from_ms:
                raise EvidenceError(
                    f"overlapping official spec intervals: {earlier.claim_id} / "
                    f"{later.claim_id}")
        return tuple(rows)

    def value_at(self, symbol: str, field: str, ts_ms: int) -> SpecClaim:
        for claim in self.official_intervals(symbol, field):
            if claim.valid_from_ms <= ts_ms and (
                    claim.valid_to_ms is None or ts_ms < claim.valid_to_ms):
                return claim
        raise CoverageGap(
            f"no official point-in-time spec for {symbol}.{field} at {ts_ms}")

    def field_coverage(self, symbol: str, field: str, start_ms: int,
                       end_ms: int) -> Decimal:
        if end_ms <= start_ms:
            raise EvidenceError("empty interval")
        covered = 0
        for claim in self.official_intervals(symbol, field):
            lo = max(start_ms, claim.valid_from_ms)
            hi = min(end_ms, claim.valid_to_ms if claim.valid_to_ms is not None
                     else end_ms)
            if hi > lo:
                covered += hi - lo
        return Decimal(covered) / Decimal(end_ms - start_ms)

    def joint_coverage(self, symbol: str, start_ms: int, end_ms: int,
                       fields: tuple[str, ...] = REQUIRED_FIELDS) -> Decimal:
        """Fracción de [start,end) donde TODOS los campos requeridos tienen
        intervalo oficial simultáneo (intersección de coberturas)."""
        boundaries = {start_ms, end_ms}
        per_field: dict[str, tuple[SpecClaim, ...]] = {}
        for field in fields:
            intervals = self.official_intervals(symbol, field)
            per_field[field] = intervals
            for claim in intervals:
                if claim.valid_from_ms is not None:
                    boundaries.add(max(start_ms, min(end_ms, claim.valid_from_ms)))
                if claim.valid_to_ms is not None:
                    boundaries.add(max(start_ms, min(end_ms, claim.valid_to_ms)))
        ordered = sorted(boundaries)
        covered = 0
        for lo, hi in zip(ordered, ordered[1:]):
            if hi <= lo:
                continue
            mid = (lo + hi) // 2
            def _has(field: str) -> bool:
                for claim in per_field[field]:
                    if claim.valid_from_ms <= mid and (
                            claim.valid_to_ms is None or mid < claim.valid_to_ms):
                        return True
                return False
            if all(_has(field) for field in fields):
                covered += hi - lo
        return Decimal(covered) / Decimal(end_ms - start_ms)

    def gaps(self, symbol: str, start_ms: int, end_ms: int,
             fields: tuple[str, ...] = REQUIRED_FIELDS) -> list[dict]:
        """Sub-intervalos de [start,end) sin cobertura conjunta oficial."""
        boundaries = {start_ms, end_ms}
        for field in fields:
            for claim in self.official_intervals(symbol, field):
                for edge in (claim.valid_from_ms, claim.valid_to_ms):
                    if edge is not None and start_ms < edge < end_ms:
                        boundaries.add(edge)
        ordered = sorted(boundaries)
        result: list[dict] = []
        for lo, hi in zip(ordered, ordered[1:]):
            mid = (lo + hi) // 2
            missing = []
            for field in fields:
                try:
                    self.value_at(symbol, field, mid)
                except CoverageGap:
                    missing.append(field)
            if missing:
                result.append({"start_ms": lo, "end_ms": hi,
                               "missing_fields": missing})
        return result
