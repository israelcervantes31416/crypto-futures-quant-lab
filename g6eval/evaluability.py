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


# Cadencia de settlement del funding G3 (8h). No es un parámetro científico:
# es la periodicidad del propio dato heredada de G3/D-34.
SETTLEMENT_PERIOD_MS = 8 * 3_600_000
# Guarda de staleness para la PROYECCIÓN no económica de la Fase A. La
# causalidad congelada D-35 usa el último mark no nulo con event_time (vía
# available_time) <= valuation_time (carry-forward). Un mark arrastrado más de
# 1.5 periodos de settlement señala un hueco real de datos (un settlement
# omitido de forma sostenida), no el jitter de milisegundos del venue. Es una
# guarda de integridad de datos, NO un umbral científico: nunca se activa sobre
# la serie densa real y no altera el conteo de bloques. Corrige G6R-M01, que
# nacía de una ventana half-open exact-grid frágil a offsets de milisegundos.
MARK_STALENESS_GUARD_MS = SETTLEMENT_PERIOD_MS * 3 // 2


def usable_at(record: MarkCoverageRecord, valuation_time: int) -> bool:
    """¿Este mark, por sí solo, cubre causalmente valuation_time?

    Semántica congelada D-35: disponibilidad gobernada por `available_time`
    (nunca look-ahead) y el mark arrastra su valor hacia adelante hasta la
    guarda de staleness. Un `event_time` con offset de milisegundos NO impide
    que el mark cubra el siguiente slot de rejilla; un mark futuro
    (`available_time > valuation_time`) nunca cubre un slot anterior.
    """
    validate_record(record)
    return (record.available_time <= valuation_time <=
            record.event_time + MARK_STALENESS_GUARD_MS)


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


def _symbol_coverage(records: list[MarkCoverageRecord], symbol: str,
                     times: range) -> list[bool]:
    own = [record for record in records if record.symbol == symbol]
    return [any(usable_at(record, valuation_time) for record in own)
            for valuation_time in times]


def project_evaluable_blocks(records: list[MarkCoverageRecord], *,
                             start_ms: int, end_ms: int, interval_ms: int,
                             universe: tuple[str, ...] = protocol.UNIVERSE
                             ) -> EvaluabilityReport:
    """Proyecta bloques 30d completos cubiertos causalmente, sin economía.

    Corrección G6E-M01: la cobertura se calcula POR SÍMBOLO y los bloques
    evaluables son la INTERSECCIÓN sobre todo el universo congelado. Un
    intervalo solo cuenta si CADA símbolo del universo tiene mark causal;
    la unión, el préstamo o la compensación entre símbolos están prohibidos,
    y los registros de símbolos no declarados en el universo se ignoran (no
    sustituyen a un símbolo congelado). Un gap en cualquier símbolo rompe el
    segmento común: los bloques jamás se puentean.
    """
    if end_ms <= start_ms or interval_ms <= 0:
        raise ProtocolViolation("invalid evaluability bounds")
    if not universe:
        raise ProtocolViolation("empty universe")
    for record in records:
        validate_record(record)
    times = range(start_ms, end_ms, interval_ms)
    per_symbol = {symbol: _symbol_coverage(records, symbol, times)
                  for symbol in universe}
    covered = [all(per_symbol[symbol][index] for symbol in universe)
               for index in range(len(times))]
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
    missing = [symbol for symbol in universe
               if not any(per_symbol[symbol])]
    if missing:
        reasons.append("símbolos del universo sin cobertura causal alguna: "
                       + ", ".join(sorted(missing)))
    if blocks < protocol.MIN_COMPLETE_BLOCKS:
        reasons.append(
            f"menos de {protocol.MIN_COMPLETE_BLOCKS} bloques completos "
            f"comunes a todo el universo ({blocks})")
    verdict = ("EVALUABILITY_SATISFIED" if not reasons else "NON_EVALUABLE")
    return EvaluabilityReport(
        evaluable_blocks=blocks,
        required_blocks=protocol.MIN_COMPLETE_BLOCKS,
        verdict=verdict,
        covered_intervals=int(sum(covered)),
        uncovered_intervals=uncovered,
        reasons=tuple(reasons))
