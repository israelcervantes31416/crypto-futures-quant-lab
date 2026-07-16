"""Errores tipados de la subfase de evidencia; todo fallo es fail-closed."""
from __future__ import annotations


class EvidenceError(RuntimeError):
    """Fallo de evidencia; nunca se degrada a warning."""


class SourceNotAllowed(EvidenceError):
    """URL/host fuera de la allowlist oficial o token privado detectado."""


class SnapshotConflict(EvidenceError):
    """Intento de sobrescribir un snapshot inmutable con bytes distintos."""


class OrphanClaim(EvidenceError):
    """Afirmación sin snapshot de evidencia que la respalde."""


class CalibrationBlocked(EvidenceError):
    """La calibración exige decisiones no preinscritas: bloqueada fail-closed."""


class CoverageGap(EvidenceError):
    """Intervalo temporal sin evidencia point-in-time verificable."""
