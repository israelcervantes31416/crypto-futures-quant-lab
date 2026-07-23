# B10 — Acta de freeze de investigación (2026-07-23)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** acto de congelamiento pre-resultados de la campaña B10.
**Autoridad:** mandato USER B10 2026-07-23.
**Última revisión:** 2026-07-23
**Sustituye:** ninguno.
**No contiene:** resultados, métricas ni selección de candidatos.

## DECISIÓN — Freeze previo a observar resultados

Antes de ejecutar el primer trial quedan congelados, en
[`configs/track_b/b10_systematic_multiasset_v1.0.json`](../../../../configs/track_b/b10_systematic_multiasset_v1.0.json)
(validado por su schema fail-closed) y en el
[contrato B10](../../../specs/INTRADAY_B10_SYSTEMATIC_MULTI_ASSET_CONTRACT.md):

1. **Ventana**: buffer `2024-10-01`; económica `[2025-01-01, 2026-07-23)` UTC,
   568 días completos; sin barras incompletas.
2. **Splits 60/20/20**: TRAIN 341 d / VALIDATION 114 d / TEST 113 d,
   cronológicos; VALIDATION/TEST sellados físicamente con hash; sólo TRAIN
   abrible en B10.
3. **Símbolos elegibles y proceso de selección**: USDⓈ-M PERPETUAL USDT,
   mensual, top-12 (mín. 8) por mediana trailing 30 d de quote volume diario,
   ≥ 90 d desde listing, cobertura trailing completa, exclusiones de
   stablecoins/apalancados/delivery, aplicación desde el periodo siguiente.
   `survivorship_bias_fully_eliminated=false` declarado.
4. **Frecuencia y horizontes**: 15m primario; derivados 1h/4h/1d; rebalanceos
   1h/4h; holding hasta el siguiente rebalanceo; forced-flat diario UTC.
5. **Costos**: TAKER_BASE obligatorio para PASS y TAKER_ADVERSE obligatorio;
   fórmulas de spread/slippage/participación congeladas; maker sólo
   diagnóstico; equity notional 100 000 USDT.
6. **Límites de cartera**: gross ≤ 1.0, |net| ≤ 0.05, peso ≤ 0.15, 4+4 máx.,
   2+2 mín., inverse-vol, band 0.02, turnover cap 0.5, sin overnight.
7. **Familias de señales**: A–F (momentum, reversal, residual neutral,
   funding/basis, vol/liquidez, régimen); estrategias exactamente M1–M4.
8. **Presupuesto**: 36 trials (8/8/8/12), registro previo a ejecución,
   inmutable.
9. **Seeds**: master 20260723; random-rank seeds [11,22,33,44,55].
10. **Walk-forward**: expanding purgado, 8 folds, embargo=purge=96 barras 15m,
    todo fold-local.
11. **Benchmarks**: los nueve congelados (el no-cost jamás justifica PASS).
12. **Gate y criterio PASS/NO_PASS**: los 23 criterios simultáneos del config;
    máximo un candidato; sin retuning tras selección; `B10_CLOSED_NO_PASS` si
    ninguno pasa.

## Prohibiciones vinculadas

No cambiar este freeze después del primer trial. No relajar gates tras observar
resultados. No seleccionar retrospectivamente ventanas, símbolos o costos. No
abrir VALIDATION/TEST/OOS. No usar Demo para señales, ni mainnet, ni dinero
real. No repetir trials ni borrar negativos.
