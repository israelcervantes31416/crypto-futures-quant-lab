"""Clasificación G6: mapeo cerrado de la regla D-27 congelada (idéntica a
v2.1) más la fase de evaluabilidad. Ninguna otra salida existe."""
from __future__ import annotations

from dataclasses import dataclass

from g5eval.errors import ProtocolViolation

from . import protocol
from .evaluability import EvaluabilityReport

# Mapa cerrado D-27→G6 (v2.1 emite POSITIVE/NEGATIVE/INCONCLUSIVE).
D27_TO_G6 = {
    "POSITIVE": "PASS",
    "NEGATIVE": "FAIL",
    "INCONCLUSIVE": "INCONCLUSIVE",
}


@dataclass(frozen=True)
class G6Classification:
    classification: str
    evaluable_blocks: int
    reasons: tuple[str, ...]
    test_opening_permitted: bool
    g7_blocked: bool
    closes_gate: bool


def classify_g6(evaluability: EvaluabilityReport,
                d27_classification: str | None = None,
                *, experiment_valid: bool | None = None) -> G6Classification:
    """Determinista y fail-closed.

    - Fase A insatisfecha o experimento inválido → NON_EVALUABLE, sin fase
      económica, sin apertura de test, gate cerrable.
    - PASS/FAIL exigen >=12 bloques (garantizado por Fase A + regla D-27).
    - Solo PASS permite SOLICITAR la apertura de test (D-39); jamás la
      ejecuta. G7 queda bloqueado salvo PASS auditado (D-40), y aun entonces
      solo pendiente de mandato humano.
    """
    if not evaluability.satisfied:
        return G6Classification(
            classification="NON_EVALUABLE",
            evaluable_blocks=evaluability.evaluable_blocks,
            reasons=evaluability.reasons or ("evaluability not satisfied",),
            test_opening_permitted=False,
            g7_blocked=True,
            closes_gate=True)
    if experiment_valid is False:
        return G6Classification(
            classification="NON_EVALUABLE",
            evaluable_blocks=evaluability.evaluable_blocks,
            reasons=("invalid experiment",),
            test_opening_permitted=False,
            g7_blocked=True,
            closes_gate=True)
    if d27_classification is None:
        raise ProtocolViolation(
            "economic classification absent with evaluability satisfied")
    if d27_classification not in D27_TO_G6:
        raise ProtocolViolation(
            f"unknown D-27 classification: {d27_classification}")
    outcome = D27_TO_G6[d27_classification]
    if (outcome in {"PASS", "FAIL"} and
            evaluability.evaluable_blocks < protocol.MIN_COMPLETE_BLOCKS):
        raise ProtocolViolation(
            "PASS/FAIL require at least 12 evaluable complete blocks")
    return G6Classification(
        classification=outcome,
        evaluable_blocks=evaluability.evaluable_blocks,
        reasons=(),
        test_opening_permitted=outcome == "PASS",
        g7_blocked=outcome != "PASS",
        closes_gate=True)
