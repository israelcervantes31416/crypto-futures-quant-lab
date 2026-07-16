"""Línea temporal de tarifa taker USD-M y fallback conservador del frozen.

Frozen §12 (D-30), literal: «prioridad absoluta a taker oficial vigente al
fill. Si no puede verificarse una tarifa histórica, usar solo la mayor taker
no-VIP oficialmente documentada entre todos los snapshots verificables del
mismo venue y producto; nunca mezclar Binance/OKX, usar maker/rebates ni
inferir una tasa inferior». El fallback queda por tanto COMPLETAMENTE
determinado: max(taker documentadas verificables), etiquetado
CONSERVATIVE_FEE_BACKFILL, sin discreción.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .errors import EvidenceError, OrphanClaim

BASIS_EFFECTIVE = "ANNOUNCEMENT_EFFECTIVE"     # intervalo con fecha efectiva oficial
BASIS_OBSERVED = "OBSERVED_SNAPSHOT"           # valor observado en snapshot fechado


@dataclass(frozen=True)
class FeeClaim:
    """Tarifa taker no-VIP documentada por evidencia oficial verificable."""
    claim_id: str
    taker_rate: Decimal
    basis: str
    valid_from_ms: int | None      # None si solo es observación puntual
    valid_to_ms: int | None
    observed_at_utc: str
    snapshot_ids: tuple[str, ...]
    detail: str

    def __post_init__(self) -> None:
        if self.taker_rate < 0:
            raise EvidenceError("taker rate cannot be negative")
        if self.basis not in (BASIS_EFFECTIVE, BASIS_OBSERVED):
            raise EvidenceError(f"unknown fee claim basis: {self.basis}")
        if not self.snapshot_ids:
            raise OrphanClaim(f"fee claim without evidence snapshots: {self.claim_id}")


class FeeEvidence:
    def __init__(self, claims: tuple[FeeClaim, ...],
                 known_snapshot_ids: set[str]) -> None:
        for claim in claims:
            missing = [s for s in claim.snapshot_ids if s not in known_snapshot_ids]
            if missing:
                raise OrphanClaim(
                    f"fee claim {claim.claim_id} cites unknown snapshots: {missing}")
        self.claims = tuple(sorted(claims, key=lambda c: (c.valid_from_ms or 0,
                                                          c.claim_id)))

    def conservative_backfill_rate(self) -> Decimal:
        """Regla congelada: la MAYOR taker no-VIP entre snapshots verificables."""
        if not self.claims:
            raise EvidenceError(
                "no verifiable official taker documentation: net result would be "
                "invalid per frozen §12")
        return max(claim.taker_rate for claim in self.claims)

    def point_in_time_rate(self, ts_ms: int) -> tuple[Decimal, str] | None:
        """Tarifa verificable VIGENTE en ts, solo desde intervalos efectivos."""
        current: tuple[Decimal, str] | None = None
        for claim in self.claims:
            if claim.basis != BASIS_EFFECTIVE or claim.valid_from_ms is None:
                continue
            if claim.valid_from_ms <= ts_ms and (
                    claim.valid_to_ms is None or ts_ms < claim.valid_to_ms):
                current = (claim.taker_rate, claim.claim_id)
        return current

    def verified_interval_coverage(self, start_ms: int, end_ms: int) -> Decimal:
        """Fracción de [start,end) cubierta por intervalos efectivos oficiales."""
        if end_ms <= start_ms:
            raise EvidenceError("empty interval")
        covered = 0
        for claim in self.claims:
            if claim.basis != BASIS_EFFECTIVE or claim.valid_from_ms is None:
                continue
            lo = max(start_ms, claim.valid_from_ms)
            hi = min(end_ms, claim.valid_to_ms if claim.valid_to_ms is not None
                     else end_ms)
            if hi > lo:
                covered += hi - lo
        return Decimal(covered) / Decimal(end_ms - start_ms)
