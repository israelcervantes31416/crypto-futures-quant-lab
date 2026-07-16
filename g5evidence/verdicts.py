"""Veredictos por blocker y estado de la subfase — deterministas y reproducibles.

El veredicto se computa SOLO desde: registro de afirmaciones (tracked),
manifests de snapshots (verificados por hash) y la determinación del frozen.
`reproduce()` recomputa el payload y su hash; cualquier divergencia es FAIL.
"""
from __future__ import annotations

import hashlib
from decimal import Decimal
from pathlib import Path

from .coverage import MIN_COMPLETE_BLOCKS, assess_blocks, summarize
from .errors import EvidenceError
from .registry import EvidenceRegistry
from .shortfallmeta import (DEVELOPMENT_END_MS, DEVELOPMENT_START_MS,
                            calibration_determinacy, development_l1_summary)
from .snapshots import EvidenceStore, canonical_json_bytes

EMPTY_SHA256 = ("e3b0c44298fc1c149afbf4c8996fb924"
                "27ae41e4649b934ca495991b7852b855")   # cuerpo de 0 bytes

RESOLVED = "RESOLVED_WITHIN_FROZEN_V1"
PARTIAL = "PARTIALLY_RESOLVED"
NOT_RESOLVABLE = "NOT_RESOLVABLE_WITH_OFFICIAL_EVIDENCE"
HUMAN = "REQUIRES_HUMAN_PROTOCOL_DECISION"

OVERALL_A = "G5_EVIDENCE_BLOCKERS_RESOLVED_READY_FOR_PRETRIAL_AUDIT"
OVERALL_B = "G5_EVIDENCE_PARTIALLY_RESOLVED_HUMAN_DECISION_REQUIRED"
OVERALL_C = "G5_V1_NOT_EXECUTABLE_WITH_AVAILABLE_OFFICIAL_EVIDENCE"

SYMBOLS = ("BTCUSDT", "ETHUSDT")


def evaluate(root: Path, store: EvidenceStore) -> dict:
    registry = EvidenceRegistry.load(root)
    known = {record["snapshot_id"] for record in store.iter_manifests()}
    fees, specs = registry.bind(known)

    # Hashes probatorios (excluyen respuestas vacías HTTP 202, que se listan
    # aparte como evidencia de ruta para no mezclar clases de evidencia).
    def _hashes(blocker_id: str) -> tuple[list[str], int]:
        probative = sorted({r["sha256"] for r in store.iter_manifests()
                            if r["blocker_id"] == blocker_id
                            and r["sha256"] != EMPTY_SHA256})
        route_only = sum(1 for r in store.iter_manifests()
                         if r["blocker_id"] == blocker_id
                         and r["sha256"] == EMPTY_SHA256)
        return probative, route_only

    # --- BLK-001: tarifa taker -------------------------------------------
    fee_hashes, fee_route_snapshots = _hashes("G5-BLK-001")
    try:
        backfill = fees.conservative_backfill_rate()
        fee_found = True
    except EvidenceError:
        backfill = None
        fee_found = False
    dev_span = (DEVELOPMENT_START_MS, DEVELOPMENT_END_MS)
    fee_verified_fraction = (fees.verified_interval_coverage(*dev_span)
                             if fee_found else Decimal(0))
    if fee_found:
        fee_verdict = RESOLVED
        fee_detail = ("regla congelada completamente determinada: taker "
                      "verificable por intervalo efectivo donde exista; en el "
                      "resto CONSERVATIVE_FEE_BACKFILL = max(taker documentadas) "
                      f"= {backfill}; consecuencia frozen: backfill >20 % del "
                      "turnover del tramo => INCONCLUSO (se evalúa en el trial)")
    else:
        fee_verdict = NOT_RESOLVABLE
        fee_detail = ("ausencia total de documentación oficial verificable: el "
                      "neto sería inválido por frozen §12")
    blk1 = {
        "blocker_id": "G5-BLK-001",
        "verdict": fee_verdict,
        "official_evidence_found": fee_found,
        "conservative_fee_backfill_rate": None if backfill is None else str(backfill),
        "development_verified_interval_fraction": str(fee_verified_fraction),
        "requires_human_decision": False,
        "requires_protocol_v2": False,
        "evidence_hashes": fee_hashes,
        "empty_route_evidence_snapshots": fee_route_snapshots,
        "detail": fee_detail,
    }

    # --- BLK-002: shortfall ------------------------------------------------
    determinacy = calibration_determinacy()
    inventory = development_l1_summary(registry.dataset_availability) \
        if registry.dataset_availability else {}
    blk2_hashes, blk2_route = _hashes("G5-BLK-002")
    blk2 = {
        "blocker_id": "G5-BLK-002",
        "verdict": HUMAN,
        "official_evidence_found": bool(inventory),
        "dataset_development_coverage": inventory,
        "calibration_determinacy": determinacy,
        "requires_human_decision": True,
        "requires_protocol_v2": True,
        "evidence_hashes": blk2_hashes,
        "empty_route_evidence_snapshots": blk2_route,
        "detail": ("la disponibilidad oficial de microestructura quedó "
                   "inventariada, pero el frozen no determina completamente la "
                   "metodología de calibración: calibrar exigiría decisiones "
                   "científicas no preinscritas (prohibido)"),
    }

    # --- BLK-003: specs ------------------------------------------------------
    blocks = assess_blocks(specs=specs, fees=fees, symbols=SYMBOLS)
    block_summary = summarize(blocks)
    joint = {}
    for symbol in SYMBOLS:
        joint[symbol] = str(specs.joint_coverage(symbol, *dev_span))
    gaps = {symbol: specs.gaps(symbol, *dev_span) for symbol in SYMBOLS}
    full = all(Decimal(value) == 1 for value in joint.values())
    any_official = any(
        specs.official_intervals(symbol, field)
        for symbol in SYMBOLS
        for field in ("tick_size", "step_size", "min_qty", "min_notional"))
    if full:
        blk3_verdict = RESOLVED
        human_needed = False
    elif block_summary["metadata_evaluable_blocks"] >= MIN_COMPLETE_BLOCKS:
        blk3_verdict = PARTIAL
        human_needed = True
    elif any_official:
        blk3_verdict = PARTIAL
        human_needed = True
    else:
        blk3_verdict = NOT_RESOLVABLE
        human_needed = True
    blk3_hashes, blk3_route = _hashes("G5-BLK-003")
    blk3 = {
        "blocker_id": "G5-BLK-003",
        "verdict": blk3_verdict,
        "official_evidence_found": any_official,
        "development_joint_coverage_fraction": joint,
        "unresolved_intervals": gaps,
        "block_evaluability": block_summary,
        "requires_human_decision": human_needed,
        "requires_protocol_v2": human_needed and not full,
        "evidence_hashes": blk3_hashes,
        "empty_route_evidence_snapshots": blk3_route,
        "detail": ("frozen §12: «ausencia/conflicto invalida fill» y §4 invalida "
                   "el intervalo: los bloques sin cobertura conjunta quedan "
                   "automáticamente no evaluables; la suficiencia se mide contra "
                   "el mínimo congelado de 12 bloques"),
    }

    verdicts = (blk1["verdict"], blk2["verdict"], blk3["verdict"])
    if all(v == RESOLVED for v in verdicts):
        overall = OVERALL_A
    elif any(v == RESOLVED for v in verdicts) or any(v == PARTIAL for v in verdicts):
        overall = OVERALL_B
    else:
        overall = OVERALL_C

    payload = {
        "schema_version": "g5.evidence_verdicts.v1",
        "development_window_ms": [DEVELOPMENT_START_MS, DEVELOPMENT_END_MS],
        "blockers": [blk1, blk2, blk3],
        "overall_verdict": overall,
        "trial_reserved": False,
        "trial_executed": False,
        "trial_budget_remaining": 1,
        "validation_open": False,
        "test_final_locked": True,
        "g6_authorized": False,
    }
    payload["verdict_hash"] = hashlib.sha256(
        canonical_json_bytes(payload)).hexdigest()
    return payload


def reproduce(root: Path, store: EvidenceStore, recorded: dict) -> dict:
    """Recomputa el veredicto y compara contra el registrado."""
    fresh = evaluate(root, store)
    recorded_core = dict(recorded)
    fresh_core = dict(fresh)
    match = (recorded_core.get("verdict_hash") == fresh_core.get("verdict_hash"))
    return {"match": match,
            "recorded_hash": recorded_core.get("verdict_hash"),
            "recomputed_hash": fresh_core.get("verdict_hash")}
