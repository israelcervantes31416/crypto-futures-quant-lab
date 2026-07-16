# Cobertura temporal de development

**Estado:** ACTIVE_CANONICAL
**Canónico para:** cobertura point-in-time conseguida por blocker sobre 2020-03-31→2023-11-10
**Autoridad:** mandato USER de remediación de evidencia G5 (2026-07-16); frozen G2 y cierres G3/G4
**Sustituye:** ninguno
**Última revisión:** 2026-07-16
**No contiene:** señales, métricas económicas, P&L, clasificación de hipótesis ni reservas de trial

| Dimensión | Cobertura verificable | Detalle |
|---|---|---|
| Tarifa taker por intervalo efectivo | 0 % | transición 0.04→0.05 sin announcement; fallback 0.0005 cubre el 100 % con la consecuencia INCONCLUSO (>20 % turnover) |
| L1 (bookTicker) | ≈13.5 % | desde 2023-05-16 |
| bookDepth | ≈23.7 % | desde 2023-01-01 |
| trades/aggTrades | 100 % | sin bid/ask (no calibran mid) |
| min_notional (specs) | 100 % | cronología oficial completa desde 2021-02-24; antes, sin claim |
| specs conjuntas (tick+step+minQty+minNotional) | **0 %** | tick/step/minQty sin historia oficial |
| Bloques 30d evaluables por metadata | **0 / 43** | mínimo congelado 12 (frozen §9) |

Los cómputos usan solo timestamps e intervalos de evidencia (sin precios ni
retornos) y son reproducibles: `python -m g5evidence.cli compute-coverage` y
`evaluate-blockers` (hash de veredicto `a21c7d75938a8dfee0cd577386951c44192422a555bb7c3bae80d6c3dcdc54d0`).
