"""Evaluabilidad temporal por metadata: bloques de 30 días de development.

Calcula, SOLO con timestamps e intervalos de evidencia, qué bloques de 30
días de la partición development tienen cobertura point-in-time suficiente
(specs conjuntas + regla de tarifa). No lee precios, no calcula retornos ni
métricas económicas.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .errors import EvidenceError
from .feehistory import FeeEvidence
from .shortfallmeta import DEVELOPMENT_END_MS, DEVELOPMENT_START_MS
from .specshistory import REQUIRED_FIELDS, SpecsEvidence

BLOCK_MS = 30 * 24 * 3_600_000
MIN_COMPLETE_BLOCKS = 12   # frozen §9: BOOTSTRAP_MIN_COMPLETE_30D_BLOCKS


@dataclass(frozen=True)
class BlockCoverage:
    index: int
    start_ms: int
    end_ms: int
    specs_full: bool
    specs_missing: dict
    fee_verified_fraction: str
    fee_backfill_available: bool
    metadata_evaluable: bool


def development_blocks() -> tuple[tuple[int, int, int], ...]:
    blocks = []
    start = DEVELOPMENT_START_MS
    index = 0
    while start + BLOCK_MS <= DEVELOPMENT_END_MS:
        blocks.append((index, start, start + BLOCK_MS))
        index += 1
        start += BLOCK_MS
    return tuple(blocks)


def assess_blocks(*, specs: SpecsEvidence, fees: FeeEvidence,
                  symbols: tuple[str, ...]) -> tuple[BlockCoverage, ...]:
    try:
        backfill_available = fees.conservative_backfill_rate() >= 0
    except EvidenceError:
        backfill_available = False
    results: list[BlockCoverage] = []
    for index, start, end in development_blocks():
        missing: dict = {}
        for symbol in symbols:
            gaps = specs.gaps(symbol, start, end, REQUIRED_FIELDS)
            if gaps:
                missing[symbol] = gaps
        fee_fraction = fees.verified_interval_coverage(start, end)
        specs_full = not missing
        # La regla de tarifa congelada cubre cualquier instante mediante el
        # fallback (max taker documentada) cuando existe al menos un snapshot
        # verificable; la consecuencia INCONCLUSO por >20 % de turnover es del
        # frozen y se evalúa en el trial, no aquí.
        evaluable = specs_full and backfill_available
        results.append(BlockCoverage(
            index=index, start_ms=start, end_ms=end, specs_full=specs_full,
            specs_missing=missing, fee_verified_fraction=str(fee_fraction),
            fee_backfill_available=backfill_available,
            metadata_evaluable=evaluable))
    return tuple(results)


def summarize(blocks: tuple[BlockCoverage, ...]) -> dict:
    evaluable = [b for b in blocks if b.metadata_evaluable]
    return {
        "total_blocks": len(blocks),
        "metadata_evaluable_blocks": len(evaluable),
        "min_complete_blocks_required": MIN_COMPLETE_BLOCKS,
        "meets_minimum": len(evaluable) >= MIN_COMPLETE_BLOCKS,
        "evaluable_indices": [b.index for b in evaluable],
        "non_evaluable_indices": [b.index for b in blocks
                                  if not b.metadata_evaluable],
    }
