# Resumen de resultados G5

> **ALCANCE: v1 y v2.0 únicamente.** Las afirmaciones de este documento
> (`results_present=false`, `selection_trial_budget_remaining=1`) describen el
> estado del 2026-07-16, antes de v2.1. La autoridad legible por máquina es
> [`G5_STATUS.json`](G5_STATUS.json), que registra
> `G5_V2_1_TRIAL_EXECUTED_INCONCLUSIVE_G5_CLOSED_G6_BLOCKED`:
> `results_present: true`, `v2_1_selection_trial_budget_remaining: 0` y
> `v2_1_trial_classification: "INCONCLUSIVE"`. G5 ejecutó exactamente un
> selection trial, clasificado `INCONCLUSIVE`; la reevaluación posterior en G6
> quedó `NON_EVALUABLE`. Ningún número del cuerpo de abajo fue modificado.

**Estado:** ACTIVE_CANONICAL
**Canónico para:** declaración de ausencia de resultados económicos en G5
**Autoridad:** `G5_SELECTION_TRIAL_REPORT.md` y `G5_STATUS.json`
**Sustituye:** ninguno
**Última revisión:** 2026-07-16
**No contiene:** métricas de mercado, P&L, Sharpe ni clasificación de hipótesis

**No existen resultados.** V1 cerró como no ejecutable y v2.0 quedó
ratificada/frozen sin auditoría independiente ni autorización de trial; ningún
selection_trial fue reservado o ejecutado. En
consecuencia:

- Media base 30d, intervalos bootstrap, `media(delta_k)`, media adversa:
  **NO CALCULADOS** (ningún precio real entró al motor).
- Benchmark sin banda y demás controles D-26: **NO EJECUTADOS** sobre datos
  reales (solo paridad sintética en la suite).
- Escenarios base/adverso/stress: **NO EJECUTADOS** sobre datos reales.
- Clasificación POSITIVE/NEGATIVE/INCONCLUSIVE: **NO APLICA** — no hay
  experimento que clasificar; esto no es un resultado INCONCLUSO del
  protocolo, es la ausencia deliberada de consumo de N=1.

`results_present=false`, `selection_trial_budget_remaining=1`,
`optimization_performed=false`. El cierre v1 está en `v1/` y la barrera v2 en
`../g2/frozen/G2_PREREGISTRATION_v2.0_STATUS.json`.
