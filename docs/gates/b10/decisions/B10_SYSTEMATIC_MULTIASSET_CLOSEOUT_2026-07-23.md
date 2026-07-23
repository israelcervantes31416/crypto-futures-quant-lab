# B10 — Cierre científico TRAIN multi-activo (2026-07-23)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** resultado y dictamen de la campaña TRAIN del motor multi-activo B10.
**Autoridad:** mandato USER B10 2026-07-23; freeze `B10_RESEARCH_FREEZE.md`; config congelado v1.0.
**Última revisión:** 2026-07-23
**Sustituye:** ninguno.
**No contiene:** VALIDATION/TEST/OOS, shadow económico ni autorización de ejecución.

## Dictamen: `B10_CLOSED_NO_PASS`

La campaña TRAIN de `B10-SYSTEMATIC-MULTIASSET-ALPHA-V1` cerró **sin candidato
PASS**: **14 de 36 trials** (M1 4/8, M2 4/8, M3 4/8, M4 2/12), **0 passers** del
gate de 23 criterios. No se crean trials adicionales, no se relajan gates, no se
abre VALIDATION y no se ejecuta shadow económico. La campaña completa se
conserva en el registry inmutable (gitignored) y en la evidencia versionada.

## Alcance y datos (HECHO)

- Dataset `b10_multiasset_6d0133d5494d6aa2a3a0` (manifest SHA-256 en evidencia):
  panel 15m de 35 símbolos × 57 504 barras, ventana económica
  `[2025-01-01, 2026-07-23)`; VALIDATION/TEST **físicamente sellados** y jamás
  abiertos (loader fail-closed + tests). Sólo TRAIN (341 d, 12 meses de universo).
- Universo mensual point-in-time top-12 por mediana trailing 30 d de quote
  volume diario (≥90 d listing); `survivorship_bias_fully_eliminated=false`
  declarado (exchangeInfo público no expone delistings históricos).
- Descarga exclusivamente de endpoints públicos (8 782 páginas verificadas por
  SHA-256; cero credenciales, cero requests autenticados).

## Resultado (HECHO)

- **Todos los trials con neto negativo** bajo TAKER_BASE y TAKER_ADVERSE. Mejor
  neto BASE: `-0.4154` (`B10-M3-010`, carry 4h). MaxDD BASE 0.43–0.90.
- **PBO = 0.0**: el fracaso es consistente en los 8 folds, no un artefacto de
  selección; Sharpe negativo en 14/14.
- **Hallazgo relevante:** M2 (reversal cross-sectional) mostró **rank IC
  positivo** (+0.007 a +0.030, positivo en la mayoría de folds) — existe señal
  direccional relativa real a horizontes 1h/4h — pero el edge bruto no cubre la
  barrera de costos taker (fees 10 bps ida/vuelta + spread + impacto) al
  turnover que exige capturarla (1 000–3 800 en TRAIN).
- **Benchmarks:** market factor con forced-flat diario `-0.611` neto; random
  ranks `-0.517` medio; confirman que el régimen de costos domina cualquier
  construcción a esta cadencia. El benchmark sin costos es sólo diagnóstico y
  no justifica PASS.

## Interpretación (LIMITACIÓN)

El objetivo económico —ventaja neta robusta cross-sectional intradía con
ejecución taker y forced-flat diario— **no se alcanzó en TRAIN**. La conclusión
económica es consistente con B5/B5.1/B7/B9: en esta superficie (intradía, taker,
sin overnight) los costos de ida y vuelta exceden el edge capturable. La señal
de reversal con IC positivo sugiere que una futura campaña tendría que atacar
la **reducción estructural de costos** (ejecución maker/pasiva, horizontes más
largos con overnight controlado, o menor rotación), lo cual excede el freeze de
B10 y exigiría un acto USER nuevo. No se retunea ni se reejecuta nada de B10.

## Consecuencias (DECISIÓN)

- `profitable_strategy_demonstrated=false`. Sin producción, sin live, sin
  mainnet, sin dinero real, sin Demo para señales.
- No se abre VALIDATION/TEST/OOS; sellados intactos con hash.
- No se ejecuta smoke shadow (requiere TRAIN PASS, que no existe).
- Se preservan `B8_DEMO_CANARY_CONSUMED_RECOVERED`, `B9_CLOSED_NO_PASS` (17
  trials), B5/B5.1/B7 y releases.

Evidencia legible por máquina:
[`../evidence/B10_SYSTEMATIC_MULTIASSET_RESULT_2026-07-23.json`](../evidence/B10_SYSTEMATIC_MULTIASSET_RESULT_2026-07-23.json)
(schema `schemas/track_b_b10_result.schema.json`).
