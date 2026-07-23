# Contrato B12 — Descubrimiento autónomo de alpha (TRAIN-only)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** contrato técnico y científico del gate B12 (descubrimiento autónomo, campaña TRAIN autorizada).
**Autoridad:** mandato USER B12 2026-07-23; config congelado `configs/track_b/b12_autonomous_alpha_v1.0.json`.
**Última revisión:** 2026-07-23
**Sustituye:** ninguno (nuevo gate B12).
**No contiene:** VALIDATION/TEST/OOS, maker, shadow, Demo, mainnet ni dinero real.

## Motivación (HECHO)

Toda la evidencia B5–B11 converge en una métrica vinculante: **edge bruto por
unidad de turnover** contra una barrera taker ≥5.5 bps/unidad (BASE). Lo más
cercano a pasar fue B7-C01 (trend-continuation selectivo, 7.3 bps/u, neto BASE
positivo, falló solo ADVERSE). B11 demostró que el reversal es real pero ~100×
inferior a costos, que la pierna SHORT pagó y la LONG destruyó, y que el
forced-flat diario convierte el cierre en salida gratuita para estrategias que
mantienen hasta el fin del día.

## Diseño congelado (DECISIÓN)

- **Dataset:** B10 `b10_multiasset_6d0133d5494d6aa2a3a0` (manifest verificado),
  15m, **solo TRAIN**, universo mensual point-in-time B10, sin descargas.
- **Estructura común:** pocas decisiones por día en horas UTC fijas; posiciones
  a peso fijo 0.25, máximo 4 por lado, gross ≤ 1, exposición base 1×;
  tenencia hasta el cierre del día o salida fija pre-congelada; forced-flat
  diario; overnight imposible; costos TAKER_BASE/ADVERSE del modelo B10.
- **Familias (6):** DAY_TSMOM (momentum día-en-curso, brazos simétrico/por
  lado/por hora), RESIDUAL_DAY_TSMOM (residual vs mercado), BREAKOUT_RANGE
  (ruptura de rango 24h por lado), VOL_COMPRESSION_BREAKOUT (ruptura tras
  compresión), FUNDING_EVENT_CARRY (captura de evento de funding con predictor
  causal de premium), REVERSAL_OFFSPRING_SHORT_ONLY (descendiente no-principal
  del hallazgo B11, solo corto). El reversal como familia principal está
  prohibido.
- **Presupuesto:** 30 experimentos máximo (etapa 1 falsificación ≤18; etapa 2
  profundización ≤12), registro previo inmutable por experimento, sin
  experimento 31. Promoción a etapa 2 solo si `gross>0 ∧ gross/turnover≥3 bps/u
  ∧ concentración por símbolo ≤0.60 ∧ ≥4/8 folds bruto positivos`. Stop: sin
  promociones tras etapa 1 → `B12_CLOSED_NO_ROBUST_ALPHA`.
- **Validación:** walk-forward expanding purgado 8 folds, embargo=purge=96
  barras; métricas por fold/mes/símbolo/lado; DSR y PBO para finalistas;
  benchmarks FLAT, random-entry-days con seeds y referencias congeladas B10/B11.
- **Gate finalista (congelado, todo simultáneo sobre TRAIN):** bruto>0; neto
  BASE ≥ +0.02; ADVERSE >0 o (>−0.01 con bruto ≥1.5× costos ADVERSE); Sharpe
  neto BASE ≥1.0; MaxDD BASE <0.15 y ADVERSE <0.20; ≥5/8 folds y ≥58 % de
  meses netos positivos; ≥5 símbolos; concentración ≤0.40 símbolo / ≤0.35 mes
  / ≤0.20 día; **gross/turnover ≥ 6 bps/u**; DSR ≥0.90; PBO ≤0.25; cero
  leakage/overnight/sellados. Ningún candidato se selecciona por retorno
  acumulado aislado.
- **Apalancamiento:** capa de sizing, jamás fuente de edge; análisis de
  sensibilidad simulado solo para candidatos ya positivos a exposición base.

## Cierres posibles

`B12_CANDIDATE_FOUND` (no autoriza VALIDATION/TEST/shadow/Demo/dinero real),
`B12_CLOSED_NO_ROBUST_ALPHA`, `B12_INCONCLUSIVE_TECHNICAL`.

## Invariantes

Se preservan todos los cierres previos y sellados; los trials B11 10–18 no se
ejecutan; `profitable_strategy_demonstrated=false` salvo evidencia canónica
posterior distinta. Los gates no se debilitan tras observar resultados; los
experimentos fallidos se reportan íntegros.
