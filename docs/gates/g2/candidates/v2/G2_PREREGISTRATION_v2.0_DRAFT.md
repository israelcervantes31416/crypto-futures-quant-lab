# Preinscripción G2 v2.0 — borrador candidato

**Estado:** G2_V2_DRAFT_READY_FOR_HUMAN_RATIFICATION
**Canónico para:** especificación autosuficiente de la candidata v2 antes de ratificación
**Autoridad:** acto USER de transición G5 v1→v2 de 2026-07-16
**Sustituye:** nada; v1 frozen conserva autoridad sobre v1
**Última revisión:** 2026-07-16
**No contiene:** ratificación, freeze, autorización de trial ni resultados económicos

## 1. Frontera de gobierno

Este documento es una candidata pre-data. El único conjunto numérico de
shortfall implementado está pendiente de ratificación humana. Antes de
cualquier `selection_trial` deben existir simultáneamente: ratificación humana
versionada; documento v2 congelado y hash externo; auditoría independiente
aprobatoria posterior al freeze; configuración coincidente; y tests/validadores
en verde. La candidata actual no puede congelar pretrial, reservar ni ejecutar.

V1 permanece íntegra con SHA-256
`4164934b91fa0bd42ba8b1d7698cdd34b6f746b4c1aaece6e52c4ad6e5c1db3b`
y cierre `G5_V1_CLOSED_AS_NOT_EXECUTABLE_N1_UNCONSUMED`.

## 2. Instrumento, venue, universo y datos

- Instrumento: perpetuo lineal USDT-margined; isolated margin conceptual.
- Venue conceptual: Binance USD-M condicionado por D-21; si falla, OKX se
  trata como venue separado, sin mezclar datos, schedules o resultados.
- Universo: BTCUSDT y ETHUSDT point-in-time.
- Frecuencia primaria: 4h; control: daily.
- Datos: artefactos cerrados G3 y semántica `available_time`; funding
  `funding_settlement` point-in-time G3, sin interpolación.
- Capital exclusivamente simulado: 10,000 USDT.

## 3. Estrategia inmutable respecto de v1

La familia es TSMOM simple con estados LONG/SHORT/FLAT. Para cada símbolo, en
el instante de decisión causal `t`, `r90` usa exactamente 540 barras 4h
completas anteriores; `sigma30` usa exactamente 180 barras 4h y la definición
v1. La banda `b(i,t)` mantiene la definición v1 de fricción round-trip
predecible, sin hysteresis. Las direcciones se forman exactamente como v1 y
funding no entra en la señal.

Los símbolos activos se ponderan inverse-vol con normalización bruta idéntica
a v1. Gross exposure, net absoluto, por símbolo y suma absoluta no exceden 1×
equity reconciliada; se conservan D-31/D-32/D-33, buffers, drawdown caps,
margin, liquidación, kill/rearm y fail-closed. No hay pyramiding, martingale,
Kelly operativo, entrenamiento ni optimización.

## 4. Causalidad y ejecución

Una señal solo puede usar registros con `available_time≤decision_time`.
Continúa prohibido llenar al mismo close: todo fill tiene lag positivo y usa
el primer precio de referencia causal ejecutable que determine el motor G4.
Orden de eventos, fills, posiciones, ledger, equity, riesgo, margin y
liquidación conservan la semántica G4.

La estrategia y el benchmark usan los mismos datos, reloj, sizing, motor,
timing, fee, escenario de shortfall y funding. El benchmark es TSMOM sin banda,
con signo de `r90` y sizing comparable; no consume un trial adicional.

## 5. Costos candidatos ex ante

### Fee

Fee taker fija `0.0005` (0.05 %, 5 bps) por lado y por fill:

`fee = abs(quantity × fill_price × contract_multiplier) × 0.0005`.

Se aplica exact-once a entrada, salida, fill parcial y cada pierna de un flip.
No hay maker, rebate, VIP, BNB, promoción, referral ni selección histórica
favorable. Es un supuesto conservador de investigación fijado antes de
resultados v2, no una reconstrucción histórica exacta.

### Implementation shortfall — candidato no ratificado

| Escenario | Decimal one-way | Basis points por lado |
|---|---:|---:|
| base | `0.0003` | 3 bps |
| adverse | `0.0006` | 6 bps |
| stress | `0.0012` | 12 bps |

Para compra: `fill_price = reference_price × (1 + scenario_rate)`.
Para venta: `fill_price = reference_price × (1 - scenario_rate)`.

El shortfall agrega half-spread efectivo, slippage, impacto de una orden taker
pequeña respecto del mercado y efecto de latencia. No incluye fee, funding ni
liquidation fee, que son componentes separados. No se añade otra penalización
de spread/impact/latencia. La liquidación usa `stress`; entrada, reducción,
cierre y cada pierna de flip usan el escenario del recorrido. Los tres
escenarios forman parte del mismo futuro trial y no son un grid.

Los valores son idénticos para BTCUSDT/ETHUSDT porque no existe evidencia
pre-data inequívoca y comparable que justifique diferenciación. No se les
atribuye interpretación p50/p90/worst ni calibración histórica.

## 6. Cantidades continuas de investigación

El perfil `research_continuous_v2` usa `Decimal` continuo para quantity y
notional. No usa tick size, step size, minQty, minNotional ni rounding
histórico. Esto elimina una dependencia no reconstruible; no supone liquidez
infinita y no elimina shortfall, fees, funding, caps, margin, liquidación,
riesgo, ledger o exposición.

La simulación es research-grade, no venue-exact y no afirma replicar fills
históricos. El perfil `venue_realistic_testnet_g7` queda prohibido en G5/G6 y,
desde G7 con nuevo acto humano, deberá usar exchangeInfo actual, precision,
filtros, rechazos, rate limits y órdenes testnet.

## 7. Particiones, objetivo y multiplicidad

- Split cronológico 60/20/20 ya materializado; warmup+development son las
  únicas particiones accesibles ahora; validation/test siguen bloqueadas.
- Objetivo primario: diferencial neto de 30 días frente al benchmark sin
  banda, exactamente según la asignación v1.
- Moving-block bootstrap: longitud 180×4h y mínimo 12 bloques completos,
  únicamente conforme a la asignación del gate.
- Clasificación cerrada: POSITIVE/NEGATIVE/INCONCLUSIVE, sin nuevas reglas.
- Presupuesto: un solo `selection_trial`; escenarios y benchmark no crean
  trials independientes.
- Seeds: idénticas a v1 y materializadas en la config candidata.

## 8. Estado y salidas prohibidas

`candidate=true`, `human_ratified=false`, `frozen=false`,
`v2_independent_audit_passed=false`, `v2_trial_authorized=false`. No se pueden
producir señales, P&L ni clasificación. Validation, test final, G6, testnet,
live y dinero real permanecen bloqueados. No existe TrialRegistry G5.

La configuración candidata es
`configs/g5/v2/g5_evaluation_v2_candidate.json`, SHA-256 informativo
`a22a0f6ab88ace54f87b3b2df2378f6831322553402b094717c3179f88915229`.
Este digest identifica la candidata; no es un hash de freeze.
