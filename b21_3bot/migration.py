"""B21.3.3 — migración no destructiva del journal de B21.3.2.

Regla dura: **no se borra ni se edita la historia para hacer cuadrar cifras.**

El journal de B21.3.2 es una cadena de hashes append-only y sigue siendo la
verdad de lo que ocurrió, defectos incluidos. Lo que esta migración produce es
una **lectura atribuida** de esa historia: un documento derivado que dice a qué
bucket pertenece cada hecho económico ya registrado, sin tocar el original.

Por eso la clasificación es retroactiva y se hace por evidencia interna del
propio registro -- engine, régimen e identificadores -- y no reescribiendo nada.
"""
from __future__ import annotations

import json
from pathlib import Path

from .accounting import (
    ATTRIBUTION_BUCKETS, STRATEGY_ATTRIBUTION, classify_attribution)

#: Tipos de registro que mueven dinero y por tanto deben quedar atribuidos.
ECONOMIC_KINDS = ("ACCOUNTING", "PARTIAL_REALIZATION")


def read_journal(path: Path) -> list[dict]:
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def classify_record(record: dict) -> str:
    """Atribuye un registro histórico mirando lo que él mismo dice ser."""
    payload = record.get("payload") or {}
    return classify_attribution(
        engine=payload.get("engine"),
        regime=payload.get("entry_regime") or payload.get("regime"),
        trade_id=payload.get("trade_id") or record.get("event_id"),
        decision_id=payload.get("decision_id"))


def migrate_journal(journal_path: Path, *, baseline_equity: float,
                    final_equity: float, tolerance: float | None = None,
                    from_sequence: int | None = None,
                    residual_bucket: str | None = None,
                    residual_reason: str | None = None) -> dict:
    """Produce la lectura atribuida de un journal existente.

    No escribe en el journal. Devuelve el reparto por buckets, el residuo y la
    lista de hechos económicos con su atribución, de modo que la contaminación
    histórica quede explicada sin falsificarla.

    ``from_sequence`` acota la ventana. Hace falta porque un baseline de equity
    corresponde a un instante concreto: sumar hechos anteriores a ese instante
    los cuenta dos veces, ya que el baseline ya los contiene. Sin la ventana
    esta misma migración atribuía la pérdida de un probe anterior contra un
    baseline que ya la incluía.

    ``residual_bucket`` permite atribuir el residuo, pero **exige** un motivo.
    Sólo es legítimo cuando se puede demostrar que la ventana no contiene
    actividad natural: entonces el residuo es necesariamente técnico. Queda
    marcado como derivado, no medido, porque el precio de fill que lo habría
    medido nunca se registró y ese dato está genuinamente perdido.
    """
    from .accounting import UNATTRIBUTED_TOLERANCE_USDT, AccountingError

    tolerance = (UNATTRIBUTED_TOLERANCE_USDT if tolerance is None
                 else float(tolerance))
    if residual_bucket and not residual_reason:
        raise AccountingError(
            "atribuir el residuo exige motivo: un importe sin motivo es un "
            "residuo con mejor nombre")
    rows = read_journal(journal_path)
    buckets = {bucket: 0.0 for bucket in ATTRIBUTION_BUCKETS}
    facts = []
    for record in rows:
        if record.get("kind") not in ECONOMIC_KINDS:
            continue
        if (from_sequence is not None
                and int(record.get("sequence", 0)) <= int(from_sequence)):
            continue
        payload = record.get("payload") or {}
        amount = payload.get("net_pnl")
        if amount is None:
            amount = payload.get("realized_pnl")
        if amount is None:
            continue
        bucket = classify_record(record)
        buckets[bucket] += float(amount)
        facts.append({
            "sequence": record.get("sequence"),
            "kind": record.get("kind"),
            "event_id": record.get("event_id"),
            "trade_id": payload.get("trade_id"),
            "engine": payload.get("engine"),
            "entry_regime": payload.get("entry_regime"),
            "quantity": payload.get("quantity")
            or payload.get("reduced_quantity"),
            "amount": float(amount),
            "attribution": bucket,
        })
    change = float(final_equity) - float(baseline_equity)
    measured = sum(buckets[b] for b in ATTRIBUTION_BUCKETS
                   if b != "UNATTRIBUTED")
    residual = change - measured
    residual_attributed_to = None
    derived_residual = 0.0
    if residual_bucket and abs(residual) > tolerance:
        derived_residual = residual
        buckets[residual_bucket] += residual
        residual_attributed_to = residual_bucket
        facts.append({
            "sequence": None, "kind": "DERIVED_RESIDUAL",
            "event_id": "residual-of-probe-only-window",
            "trade_id": None, "engine": None, "entry_regime": None,
            "quantity": None, "amount": residual,
            "attribution": residual_bucket,
            "derived_not_measured": True,
            "reason": residual_reason,
        })
        residual = 0.0
    else:
        buckets["UNATTRIBUTED"] += residual
    explained = sum(buckets[b] for b in ATTRIBUTION_BUCKETS
                    if b != "UNATTRIBUTED")
    return {
        "schema": "b21-3-3-journal-migration-v1",
        "journal": str(journal_path),
        "journal_records": len(rows),
        "destructive": False,
        "history_rewritten": False,
        "window_from_sequence": from_sequence,
        "measured": measured,
        "residual_attributed_to": residual_attributed_to,
        "residual_reason": residual_reason,
        # Visible AL NIVEL EN QUE SE LEE LA CIFRA, no sólo dentro del hecho: un
        # bucket que contiene una parte reconstruida y otra medida se lee igual
        # que uno enteramente medido, y esa confusión es la que hace que una
        # reconstrucción termine citada como si fuera una medición.
        "derived_not_measured": bool(residual_attributed_to),
        "derived_residual": derived_residual,
        "measured_residual_split": {
            "measured": measured,
            "derived": derived_residual,
        },
        "baseline_equity": float(baseline_equity),
        "final_equity": float(final_equity),
        "exchange_equity_change": change,
        "explained": explained,
        "unattributed": residual,
        "tolerance": tolerance,
        "within_tolerance": abs(residual) <= tolerance,
        "buckets": buckets,
        "economic_facts": facts,
        "strategy_net": buckets[STRATEGY_ATTRIBUTION],
        "strategy_facts": [f for f in facts
                           if f["attribution"] == STRATEGY_ATTRIBUTION],
        "note": (
            "Lectura derivada. El journal original no se modifica: sigue siendo "
            "la verdad de lo ocurrido, defectos incluidos."),
    }
