"""Clasificación trivalente exacta del frozen §9/§13 (D-27). Sin narrativa.

POSITIVO solo si (límite inferior 95 % base > 0) y (media base observada >=
media(delta_k)) y (media adversa > 0), con al menos 12 bloques completos
evaluables. NEGATIVO únicamente si el límite superior 95 % base <= 0.
Cualquier otro caso es INCONCLUSO, incluidos: base positiva pero
< media(delta_k), media adversa <= 0, menos de 12 bloques, backfill de tarifa
sobre 20 % del turnover, o insuficiencia de datos/costos/bootstrap/provenance.
La invalidez del experimento (frozen §13) se reporta por separado y nunca se
maquilla como clasificación.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from . import protocol


@dataclass(frozen=True)
class ClassificationInput:
    lower95_base: Decimal | None
    upper95_base: Decimal | None
    observed_mean_base: Decimal | None
    mean_delta_k: Decimal | None
    adverse_mean: Decimal | None
    evaluable_blocks: int
    fee_backfill_turnover_fraction: Decimal
    invalidity_flags: tuple[str, ...] = ()


@dataclass(frozen=True)
class ClassificationResult:
    experiment_valid: bool
    classification: str
    reasons: tuple[str, ...]


def classify(inputs: ClassificationInput) -> ClassificationResult:
    reasons: list[str] = []

    if inputs.invalidity_flags:
        return ClassificationResult(
            experiment_valid=False,
            classification=protocol.INCONCLUSIVE,
            reasons=tuple(f"experimento invalido (frozen §13): {flag}"
                          for flag in inputs.invalidity_flags),
        )

    forced_inconclusive = False
    if inputs.evaluable_blocks < protocol.BOOTSTRAP_MIN_COMPLETE_30D_BLOCKS:
        forced_inconclusive = True
        reasons.append(
            f"menos de {protocol.BOOTSTRAP_MIN_COMPLETE_30D_BLOCKS} bloques "
            f"completos evaluables ({inputs.evaluable_blocks})")
    if inputs.fee_backfill_turnover_fraction > protocol.FEE_BACKFILL_MAX_TURNOVER_FRACTION:
        forced_inconclusive = True
        reasons.append("CONSERVATIVE_FEE_BACKFILL supera 20 % del turnover del tramo")
    missing = [name for name, value in (
        ("lower95_base", inputs.lower95_base),
        ("upper95_base", inputs.upper95_base),
        ("observed_mean_base", inputs.observed_mean_base),
        ("mean_delta_k", inputs.mean_delta_k),
        ("adverse_mean", inputs.adverse_mean),
    ) if value is None]
    if missing:
        forced_inconclusive = True
        reasons.append(f"insumos de clasificacion ausentes: {', '.join(missing)}")

    if forced_inconclusive:
        return ClassificationResult(True, protocol.INCONCLUSIVE, tuple(reasons))

    assert (inputs.lower95_base is not None and inputs.upper95_base is not None
            and inputs.observed_mean_base is not None
            and inputs.mean_delta_k is not None and inputs.adverse_mean is not None)

    if (inputs.lower95_base > 0
            and inputs.observed_mean_base >= inputs.mean_delta_k
            and inputs.adverse_mean > 0):
        return ClassificationResult(True, protocol.POSITIVE, (
            "limite inferior 95% base > 0",
            "media base observada >= media(delta_k)",
            "media adversa > 0",
        ))
    if inputs.upper95_base <= 0:
        return ClassificationResult(True, protocol.NEGATIVE,
                                    ("limite superior 95% base <= 0",))
    if inputs.lower95_base > 0 and inputs.observed_mean_base < inputs.mean_delta_k:
        reasons.append("base positiva pero media observada < media(delta_k)")
    if inputs.adverse_mean <= 0:
        reasons.append("media adversa <= 0 impide POSITIVO (no fuerza NEGATIVO)")
    if not reasons:
        reasons.append("intervalo cruza cero sin cumplir criterios POSITIVO/NEGATIVO")
    return ClassificationResult(True, protocol.INCONCLUSIVE, tuple(reasons))
