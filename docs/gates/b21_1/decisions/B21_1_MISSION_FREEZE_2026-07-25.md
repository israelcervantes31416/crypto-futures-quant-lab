# B21.1 — freeze de misión self-contained y campaña Demo

**Estado:** HUMAN_GATE_AUTHORIZATION_RECORD
**Autoridad:** mandato USER B21.1 de 2026-07-25
**Base:** `bot/b21-ambitious-autonomous-economic-champion@0a5c91d`
**Champion:** `R1-V02-RANKED-B13-ENSEMBLE`
**Clasificación económica:** `KNOWN_HISTORICAL_DEVELOPMENT`
**Última revisión:** 2026-07-25

## Decisiones vinculantes

| ID | Decisión |
|---|---|
| B21.1-D01 | B21.1 será un runtime propio; no leerá journals, checkpoints, heartbeats ni decisiones B13/B20/B21. |
| B21.1-D02 | Las señales conservan exactamente la definición, pesos, filtros, ranking, sizing, riesgo y hashes del champion B21. |
| B21.1-D03 | Market data procede directamente de REST/WebSocket públicos de Binance USDⓈ-M. |
| B21.1-D04 | Toda autenticación se limita al host exacto `https://demo-fapi.binance.com`; mainnet autenticado no tiene fallback. |
| B21.1-D05 | El prefijo exclusivo de órdenes es `b21-1-`; account lock, lease y reconciliación son fail-closed. |
| B21.1-D06 | Horizonte objetivo 2–8 h, centro 4 h, TTL desde primer fill y forced-flat antes de 23 h. |
| B21.1-D07 | Máximo 3 posiciones, 12.5 % por símbolo y 2.5 % de riesgo abierto agregado. |
| B21.1-D08 | Toda posición nueva requiere protección reduce-only; un fallo de protección bloquea entradas y reduce/flatten de forma segura. |
| B21.1-D09 | El champion permanece congelado; challengers corren separados y nunca se promueven automáticamente. |
| B21.1-D10 | No hay cuota de trades. FLAT/abstención es una decisión válida. |
| B21.1-D11 | P&L histórico, shadow, Demo y stress se mantienen segregados; stress no recibe crédito económico. |
| B21.1-D12 | Demo se habilita sin nuevo acto sólo si pasan todos los gates del preflight B21.1. |
| B21.1-D13 | B13 permanece detenido con su kill switch y evidencia intactos. |
| B21.1-D14 | B20/B21 previos sólo se detienen con gracia después de probar independencia, recovery y persistencia B21.1. |
| B21.1-D15 | Mainnet, dinero real y promoción de challengers requieren un acto USER posterior. |
| B21.1-D16 | `profitable_strategy_demonstrated=false` permanece vinculante. |

## Freeze del champion

Se conserva sin ajuste:

- DAY_TSMOM simétrico a las 16:00 UTC, `z_entry=1.25`;
- breakout simétrico tras compresión `0.60`, 04:00–20:00 UTC;
- ranking por convicción nativa absoluta y desempate estable por símbolo;
- peso nominal y exposición efectiva máxima por símbolo `0.125`;
- top-3, riesgo inicial `0.008333333333333333` y riesgo abierto máximo `0.025`;
- stop diario `0.03`, kill de drawdown `0.08`;
- sin martingala, grid, averaging down ni adds a pérdidas.

Hash canónico del config del champion:
`be70e0f0548be8553688a29f4fe194704ce484cc979d28f4a562102ad7095b87`.
Hash canónico del freeze B21.1:
`fe7b2198e86692c1036643911685e47c1e6ed4bd4d3c222e2f563024e10c1d71`.

## Gate de transmisión Demo

Antes de una orden real Demo deben pasar simultáneamente: datos frescos,
journal/checkpoint propios, hash del champion, diez ciclos sanos, reconnect,
restart/recovery, exact-once, protección, forced-flat, host exacto, cuenta flat,
cero unknowns, reconciliación y propiedad exclusiva. Hasta entonces
`demo_transmission_enabled=false`.

## Fronteras

Este freeze autoriza únicamente fondos ficticios en Binance Futures Demo. No
autoriza mainnet autenticado, live, dinero real, cambios económicos del
champion ni claims de rentabilidad futura.
