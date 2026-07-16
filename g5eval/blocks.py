"""Bloques de evaluación de 30 días y umbral delta_k (frozen §4/§9/§12).

Los bloques son consecutivos, no solapados, de 30 días calendario dentro de la
partición evaluada; el residuo menor a 30 días queda como gap no puntuado.
t_k es el primer decision_time del bloque; E(t_k) contiene los símbolos
elegibles; delta_k = max_{i in E(t_k)} b(i,t_k). Un bloque NO es evaluable si
E(t_k) está vacío o falta provenance válida para algún b(i,t_k) requerido.
delta_k es umbral de relevancia, nunca se resta al P&L.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from . import protocol
from .errors import ProtocolViolation


@dataclass(frozen=True)
class EvaluationBlock:
    index: int
    start_ms: int          # inclusivo
    end_ms: int            # exclusivo
    first_decision_ms: int


@dataclass(frozen=True)
class BlockEvaluation:
    block: EvaluationBlock
    evaluable: bool
    eligible_symbols: tuple[str, ...]
    delta_k: Decimal | None
    not_evaluable_reason: str | None


def materialize_blocks(partition_start_ms: int, partition_end_ms: int) -> tuple[EvaluationBlock, ...]:
    block_ms = protocol.BLOCK_DAYS * protocol.DAY_MS
    blocks: list[EvaluationBlock] = []
    start = partition_start_ms
    index = 0
    while start + block_ms <= partition_end_ms:
        blocks.append(EvaluationBlock(
            index=index, start_ms=start, end_ms=start + block_ms,
            first_decision_ms=start,
        ))
        start += block_ms
        index += 1
    return tuple(blocks)


def evaluate_block(block: EvaluationBlock, *, eligible: dict[str, bool],
                   bands: dict[str, Decimal | None]) -> BlockEvaluation:
    symbols = tuple(sorted(symbol for symbol, ok in eligible.items() if ok))
    if not symbols:
        return BlockEvaluation(block, False, (), None,
                               "E(t_k) vacio: ningun simbolo elegible")
    values: list[Decimal] = []
    for symbol in symbols:
        band = bands.get(symbol)
        if band is None:
            return BlockEvaluation(block, False, symbols, None,
                                   f"provenance de b(i,t_k) ausente para {symbol}")
        if band < 0:
            raise ProtocolViolation("negative band is impossible")
        values.append(band)
    return BlockEvaluation(block, True, symbols, max(values), None)


def mean_delta_k(evaluations: tuple[BlockEvaluation, ...]) -> Decimal | None:
    usable = [ev.delta_k for ev in evaluations if ev.evaluable and ev.delta_k is not None]
    if not usable:
        return None
    return sum(usable, Decimal(0)) / Decimal(len(usable))
