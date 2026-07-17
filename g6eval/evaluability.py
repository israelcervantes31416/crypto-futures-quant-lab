"""Fase A — evaluabilidad no económica por cobertura causal de mark (D-38).

No lee precios, retornos ni señales: solo metadatos causales de mark. Todo
registro sin procedencia verificable, con origen prohibido o con timestamps
incoherentes se rechaza fail-closed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from g5eval.errors import ProtocolViolation

from . import protocol

_SHA256 = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class MarkCoverageRecord:
    """Observación causal de mark: metadatos, nunca el precio."""
    symbol: str
    event_time: int
    available_time: int
    origin: str
    provenance_source: str
    provenance_sha256: str


def validate_record(record: MarkCoverageRecord) -> None:
    if record.origin != protocol.ALLOWED_MARK_ORIGIN:
        raise ProtocolViolation(
            f"mark origin prohibited or unknown: {record.origin}")
    if record.origin in protocol.PROHIBITED_MARK_ORIGINS:
        raise ProtocolViolation(f"mark origin prohibited: {record.origin}")
    if not record.provenance_source:
        raise ProtocolViolation("mark record without provenance source")
    if _SHA256.fullmatch(record.provenance_sha256 or "") is None:
        raise ProtocolViolation("mark record without frozen provenance hash")
    if record.available_time < record.event_time:
        raise ProtocolViolation("mark available before its event: acausal record")


def usable_at(record: MarkCoverageRecord, valuation_time: int) -> bool:
    """Un mark solo cubre valuation_time si ya estaba disponible entonces.

    Un mark tardío jamás cubre retroactivamente intervalos anteriores a su
    available_time. La cobertura es half-open [available_time, fin_settlement):
    elección restrictiva que impide solapamientos que puenteen gaps.
    """
    validate_record(record)
    return record.available_time <= valuation_time < _coverage_end(record)


def _coverage_end(record: MarkCoverageRecord) -> int:
    # Una observación cubre su intervalo de settlement (8h) hacia adelante,
    # exclusivo en el extremo; nunca alcanza el siguiente settlement.
    return record.event_time + 8 * 3_600_000


@dataclass(frozen=True)
class EvaluabilityReport:
    evaluable_blocks: int
    required_blocks: int
    verdict: str
    covered_intervals: int
    uncovered_intervals: int
    reasons: tuple[str, ...]

    @property
    def satisfied(self) -> bool:
        return self.verdict == "EVALUABILITY_SATISFIED"


def project_evaluable_blocks(records: list[MarkCoverageRecord], *,
                             start_ms: int, end_ms: int,
                             interval_ms: int) -> EvaluabilityReport:
    """Proyecta bloques 30d completos cubiertos causalmente, sin economía.

    Un gap de cobertura rompe el segmento: los bloques jamás se puentean.
    """
    if end_ms <= start_ms or interval_ms <= 0:
        raise ProtocolViolation("invalid evaluability bounds")
    for record in records:
        validate_record(record)
    times = range(start_ms, end_ms, interval_ms)
    covered = []
    for valuation_time in times:
        covered.append(any(usable_at(record, valuation_time)
                           for record in records))
    per_block = protocol.BLOCK_MS // interval_ms
    if per_block <= 0:
        raise ProtocolViolation("interval larger than a 30d block")
    blocks = 0
    run = 0
    for is_covered in covered:
        run = run + 1 if is_covered else 0
        if run == per_block:
            blocks += 1
            run = 0
    total = len(covered)
    uncovered = total - sum(covered)
    reasons: list[str] = []
    if blocks < protocol.MIN_COMPLETE_BLOCKS:
        reasons.append(
            f"menos de {protocol.MIN_COMPLETE_BLOCKS} bloques completos "
            f"evaluables proyectados ({blocks})")
    verdict = ("EVALUABILITY_SATISFIED" if not reasons else "NON_EVALUABLE")
    return EvaluabilityReport(
        evaluable_blocks=blocks,
        required_blocks=protocol.MIN_COMPLETE_BLOCKS,
        verdict=verdict,
        covered_intervals=int(sum(covered)),
        uncovered_intervals=uncovered,
        reasons=tuple(reasons))
