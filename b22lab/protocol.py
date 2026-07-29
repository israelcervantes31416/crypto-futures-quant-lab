"""B22 — protocolo científico, congelado antes de mirar resultados.

Este módulo existe para quitarme la posibilidad de hacer trampa a mí mismo.

Cuando los criterios se eligen después de ver los resultados, siempre hay un
candidato favorito que "casi pasa" y siempre aparece una razón razonable para
mover un umbral. La defensa no es la buena intención: es escribir los números
antes, con un hash, y no volver a tocarlos. Si un candidato no pasa, el
candidato es el que se descarta.

Tres piezas:

* **folds walk-forward purgados** dentro de TRAIN. Como la etiqueta de un
  instante mira hasta 23 horas hacia delante, el final de la ventana de
  calibración y el inicio de la de evaluación tienen que separarse al menos ese
  horizonte, o el modelo se calibra con información que solape la evaluación.
  Encima se añade un embargo, porque la autocorrelación no termina justo donde
  termina la etiqueta.
* **métricas** definidas de una sola manera, para que "profit factor" signifique
  lo mismo en todos los candidatos.
* **criterios de promoción** con números exactos y su justificación.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

BARS_PER_DAY = 96
M15_MS = 900_000

#: Horizonte máximo de una etiqueta, en barras de 15 minutos. Es el hard cap
#: operativo del incumbent (23 horas) y por tanto el solape máximo posible.
MAXIMUM_LABEL_BARS = 92

#: Purga entre calibración y evaluación: el horizonte completo de la etiqueta.
#: Menos que esto deja que una etiqueta de calibración termine dentro de la
#: ventana evaluada, que es fuga por solape aunque ninguna barra se repita.
PURGE_BARS = MAXIMUM_LABEL_BARS

#: Embargo posterior, un día completo. La autocorrelación de volatilidad y de
#: flujo no se corta en seco al terminar la etiqueta, así que se deja un margen
#: adicional antes de volver a calibrar sobre ese tramo.
EMBARGO_BARS = BARS_PER_DAY

#: Configuración congelada de los folds. Ventana de calibración expansiva con
#: bloques de evaluación fijos: es el diseño que más se parece a cómo operaría
#: de verdad, que recalibra con todo el pasado disponible y opera hacia delante.
INITIAL_CALIBRATION_DAYS = 90
EVALUATION_BLOCK_DAYS = 28
MINIMUM_FOLDS = 6


@dataclass(frozen=True)
class Fold:
    """Un fold causal: calibrar en [c0, c1), purgar, evaluar en [e0, e1)."""

    index: int
    calibration_start: int
    calibration_end: int
    evaluation_start: int
    evaluation_end: int

    @property
    def purge_bars(self) -> int:
        return self.evaluation_start - self.calibration_end

    def payload(self) -> dict:
        return {
            "index": self.index,
            "calibration_start": self.calibration_start,
            "calibration_end": self.calibration_end,
            "evaluation_start": self.evaluation_start,
            "evaluation_end": self.evaluation_end,
            "purge_bars": self.purge_bars,
            "calibration_bars": (
                self.calibration_end - self.calibration_start),
            "evaluation_bars": self.evaluation_end - self.evaluation_start,
        }


def build_folds(*, first_evaluable_index: int, total_bars: int,
                initial_calibration_days: int = INITIAL_CALIBRATION_DAYS,
                evaluation_block_days: int = EVALUATION_BLOCK_DAYS,
                purge_bars: int = PURGE_BARS,
                embargo_bars: int = EMBARGO_BARS) -> tuple[Fold, ...]:
    """Folds walk-forward expansivos, purgados y con embargo.

    ``first_evaluable_index`` es donde acaba el warmup: la calibración puede
    usar el warmup como historia, pero la evaluación nunca empieza antes.
    """
    calibration_bars = int(initial_calibration_days) * BARS_PER_DAY
    block = int(evaluation_block_days) * BARS_PER_DAY
    folds: list[Fold] = []
    calibration_end = int(first_evaluable_index) + calibration_bars
    while True:
        evaluation_start = calibration_end + int(purge_bars)
        evaluation_end = evaluation_start + block
        if evaluation_end > int(total_bars):
            break
        folds.append(Fold(
            index=len(folds),
            calibration_start=0,
            calibration_end=calibration_end,
            evaluation_start=evaluation_start,
            evaluation_end=evaluation_end))
        # La siguiente calibración puede incorporar el bloque evaluado, pero
        # sólo tras el embargo: si lo absorbiera inmediatamente, el fold
        # siguiente calibraría sobre el borde que acaba de operar.
        calibration_end = evaluation_end + int(embargo_bars)
    return tuple(folds)


#: Métricas primarias. Deciden la promoción.
PRIMARY_METRICS = (
    "net_pnl_usdt",
    "calmar",
    "expectancy_usdt",
    "profit_factor",
    "maximum_drawdown_fraction",
)

#: Métricas secundarias. Describen y pueden vetar, pero no promueven por sí
#: solas. Estar aquí no las hace decorativas: varias son criterios de descarte.
SECONDARY_METRICS = (
    "sharpe_informative", "downside_deviation", "expected_shortfall_fraction",
    "turnover_notional", "fees_usdt", "funding_usdt", "slippage_usdt",
    "round_trips", "active_days", "median_duration_hours",
    "mean_duration_hours", "win_rate", "average_win_usdt",
    "average_loss_usdt", "payoff_ratio", "mean_mae_fraction",
    "mean_mfe_fraction", "long_net_pnl_usdt", "short_net_pnl_usdt",
    "symbol_concentration_hhi", "fold_positive_share", "aggregate_beta_mean",
)

#: Escenarios adversos obligatorios. Un candidato se evalúa en todos.
ADVERSE_SCENARIOS = (
    "base",
    "costs_x1_5",
    "costs_x2",
    "costs_x3",
    "delayed_entry_one_bar",
    "adverse_slippage",
    "partial_fill_half",
    "worst_symbol_excluded",
    "best_symbol_excluded",
    "best_month_excluded",
)

#: Criterios de promoción, con número exacto y motivo. Se congelan aquí y el
#: hash se publica en la evidencia antes de ejecutar candidatos.
PROMOTION_CRITERIA = {
    "material_improvement": {
        "rule": (
            "net_pnl_usdt >= 1.25x el del incumbent en el mismo protocolo, O "
            "calmar >= incumbent_calmar + 0.50, y en ambos casos la otra "
            "metrica no puede empeorar mas de un 10 por ciento relativo"),
        "net_pnl_ratio_minimum": 1.25,
        "calmar_absolute_gain_minimum": 0.50,
        "other_metric_maximum_relative_degradation": 0.10,
        "why": (
            "un 25 por ciento no se consigue por ruido de un fold, y exigir "
            "que la otra metrica no se hunda evita comprar P&L con drawdown"),
    },
    "expectancy_positive": {"minimum": 0.0, "strict": True},
    "profit_factor_minimum": {"minimum": 1.0, "strict": True},
    "positive_at_base_and_x1_5": {
        "rule": "net_pnl_usdt > 0 en base y en costos x1.5",
        "why": (
            "el incumbent ya muere entre x2 y x3; un candidato que no aguante "
            "x1.5 es mas fragil que lo que pretende sustituir"),
    },
    "no_collapse_at_x2": {
        "rule": "net_pnl_usdt en costos x2 >= 0",
        "why": (
            "no se exige que gane a x2, se exige que no destruya capital; el "
            "colapso a x2 fue la reserva dominante de B21.3.2"),
    },
    "drawdown_ceiling": {
        "maximum_drawdown_fraction": 0.08,
        "why": (
            "0.08 es el kill switch de drawdown del contrato vigente: un "
            "candidato que lo supera en TRAIN moriria en produccion"),
    },
    "fold_consistency": {
        "minimum_positive_fold_share": 0.60,
        "why": (
            "mayoria clara de folds positivos; con 6 folds significa al menos "
            "4, que no se consigue con un unico tramo afortunado"),
    },
    "symbol_independence": {
        "rule": "net_pnl_usdt > 0 excluyendo el mejor simbolo",
        "maximum_symbol_concentration_hhi": 0.40,
        "why": "una estrategia que es un simbolo disfrazado no es una estrategia",
    },
    "month_independence": {
        "rule": "net_pnl_usdt > 0 excluyendo el mejor mes",
        "why": "un mes extraordinario no es una ventaja repetible",
    },
    "sufficient_activity": {
        "minimum_round_trips": 60,
        "minimum_active_day_share": 0.20,
        "why": (
            "menos de 60 round trips en 341 dias no permite distinguir "
            "ventaja de suerte, y menos de un 20 por ciento de dias activos "
            "es una estrategia que casi no existe"),
    },
    "not_overtrading": {
        "maximum_round_trips": 3000,
        "why": (
            "por encima de eso el resultado lo domina la ejecucion y no la "
            "hipotesis, y el modelo de costos deja de ser creible"),
    },
    "direction_balance": {
        "rule": (
            "LONG y SHORT positivos, o la asimetria justificada con una razon "
            "economica registrada antes de verla"),
        "why": (
            "un resultado que solo existe en una direccion suele ser la "
            "deriva del mercado en la muestra, no una ventaja"),
    },
    "ablation_survival": {
        "rule": (
            "quitar cualquier bloque de features no puede convertir el "
            "resultado en negativo, y quitar el bloque mas importante no "
            "puede mejorarlo"),
        "why": (
            "si mejora al quitar algo, ese algo era ruido ajustado; si muere "
            "al quitar cualquier cosa, la ventaja era una feature fragil"),
    },
    "perturbation_survival": {
        "parameter_relative_perturbation": 0.20,
        "rule": "net_pnl_usdt > 0 bajo perturbacion del 20 por ciento",
        "why": "un optimo que se cae al 20 por ciento es un pico de ruido",
    },
    "beats_trivial_baselines": {
        "rule": (
            "supera a FLAT y a LONG constante en el mismo protocolo, y supera "
            "a la version mas simple de su propia hipotesis"),
        "why": (
            "la complejidad tiene que pagarse a si misma; si la version simple "
            "iguala, se promueve la simple"),
    },
    "placebo_and_permutation": {
        "rule": (
            "con etiquetas permutadas el resultado no puede ser positivo de "
            "forma significativa, y desplazar las features hacia el futuro "
            "debe MEJORAR el resultado (si no, hay algo mal cableado)"),
        "why": "detecta fuga y detecta un backtest que no mide lo que dice",
    },
    "multiple_testing": {
        "maximum_hypotheses_registered": 12,
        "probability_of_backtest_overfitting_maximum": 0.50,
        "why": (
            "pocas hipotesis de verdad distintas y una medida explicita de "
            "sobreajuste por seleccion; PBO por encima de 0.5 significa que el "
            "ganador probablemente no es el mejor fuera de muestra"),
    },
}

#: Reglas de descarte inmediato. No admiten discusión posterior.
REJECTION_RULES = (
    "cualquier uso de VALIDATION, TEST u OOS durante la generacion",
    "cualquier feature sin disponibilidad causal demostrada",
    "cualquier etiqueta que use informacion posterior a la decision",
    "net_pnl_usdt <= 0 en base",
    "drawdown > 0.08",
    "profit_factor <= 1",
    "dependencia de un unico simbolo o de un unico mes",
    "resultado positivo con etiquetas permutadas",
    "un modelo complejo que no mejora a su version simple",
    "criterios modificados despues de observar resultados",
)

#: Criterio de complejidad. La arquitectura crece sólo si se paga.
COMPLEXITY_CRITERION = {
    "rule": (
        "cada capa adicional (regime router, multi-horizonte, incertidumbre, "
        "action-value, rotacion) debe aportar por si sola una mejora "
        "incremental de al menos un 10 por ciento en net_pnl_usdt O de 0.25 en "
        "calmar frente a la arquitectura sin esa capa, medida en el mismo "
        "protocolo"),
    "minimum_incremental_net_pnl_ratio": 1.10,
    "minimum_incremental_calmar_gain": 0.25,
    "why": (
        "sin esta regla la arquitectura crece hasta que el sobreajuste es "
        "inevitable y nadie sabe que pieza aporta"),
}


def protocol_payload(folds) -> dict:
    """Contrato completo del protocolo, listo para congelar y hashear."""
    return {
        "schema": "b22-protocol-v1",
        "label_horizon_maximum_bars": MAXIMUM_LABEL_BARS,
        "purge_bars": PURGE_BARS,
        "embargo_bars": EMBARGO_BARS,
        "initial_calibration_days": INITIAL_CALIBRATION_DAYS,
        "evaluation_block_days": EVALUATION_BLOCK_DAYS,
        "minimum_folds": MINIMUM_FOLDS,
        "folds": [fold.payload() for fold in folds],
        "primary_metrics": list(PRIMARY_METRICS),
        "secondary_metrics": list(SECONDARY_METRICS),
        "adverse_scenarios": list(ADVERSE_SCENARIOS),
        "promotion_criteria": PROMOTION_CRITERIA,
        "rejection_rules": list(REJECTION_RULES),
        "complexity_criterion": COMPLEXITY_CRITERION,
        "sealed_splits": ["VALIDATION", "TEST", "OOS"],
        "generation_data": "TRAIN_ONLY",
    }


def protocol_sha256(payload: dict) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True,
                   separators=(",", ":")).encode("utf-8")).hexdigest()
