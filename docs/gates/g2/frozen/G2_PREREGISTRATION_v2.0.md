# Preinscripción G2 v2.0 — ratificada y congelada

**Estado:** G2_V2_RATIFIED_AND_FROZEN_PENDING_INDEPENDENT_AUDIT
**Canónico para:** protocolo científico `research_continuous_v2` ratificado antes de resultados
**Autoridad:** ratificación USER de 2026-07-16 y manifest SHA-256 externo
**Última revisión:** 2026-07-16
**Sustituye:** `../candidates/v2/G2_PREREGISTRATION_v2.0_DRAFT.md` solo para v2
**No contiene:** auditoría independiente aprobatoria, pretrial freeze G5, autorización de trial ni resultados

## 1. Gobierno, linaje y bloqueo

El USER ratificó este protocolo sin haber observado resultados económicos de
v2. El registro vinculante es
`../ratifications/G2_V2_RATIFICATION_2026-07-16.md`; su representación
machine-readable liga el acto a la config draft SHA-256
`a22a0f6ab88ace54f87b3b2df2378f6831322553402b094717c3179f88915229`.

La config final congelada es
`configs/g5/v2/g5_evaluation_v2_final.json`, SHA-256
`5f30576faf8515f9277947f30be7a5ae9bfd431968eecc5d2c47a61a41dcd7b1`.
El draft y la config candidata se conservan como linaje; no gobiernan una
ejecución futura.

Antes de cualquier `selection_trial` MUST existir una auditoría independiente
aprobatoria posterior a este freeze y una transición humana separada que
autorice el trial. Este freeze no es el pretrial freeze G5, no crea
TrialRegistry y no reserva N=1. Validation, test final y G6 siguen bloqueados.

V1 permanece íntegra con SHA-256
`4164934b91fa0bd42ba8b1d7698cdd34b6f746b4c1aaece6e52c4ad6e5c1db3b`
y cierre `G5_V1_CLOSED_AS_NOT_EXECUTABLE_N1_UNCONSUMED`.

## 2. Instrumento, venue, universo y datos

- Instrumento: perpetuo lineal USDT-margined; isolated margin conceptual.
- Venue conceptual: Binance USD-M condicionado por D-21; fallback OKX como
  venue separado, sin mezcla de datos, schedules o resultados.
- Universo: BTCUSDT y ETHUSDT point-in-time.
- Frecuencia primaria: 4h; control: daily.
- Datos: artefactos cerrados G3 con `available_time`; funding settlement
  point-in-time G3, sin interpolación y exact-once.
- Capital exclusivamente simulado: 10,000 USDT.

## 3. Estrategia inmutable respecto de v1

La familia es TSMOM simple con estados LONG/SHORT/FLAT. `r90` usa exactamente
540 barras 4h completas anteriores y `sigma30` exactamente 180 barras 4h bajo
la definición v1. La banda conserva la fricción round-trip predecible v1 sin
hysteresis; funding no entra en la señal.

Los símbolos activos se ponderan inverse-vol con normalización bruta idéntica
a v1. Se conservan benchmark, split 60/20/20, objetivo, bootstrap, seeds,
clasificación POSITIVE/NEGATIVE/INCONCLUSIVE, D-31/D-32/D-33, caps, margin,
liquidación, riesgo y presupuesto N=1. No hay entrenamiento, optimización,
pyramiding, martingale ni selección de parámetros.

## 4. Causalidad y ejecución

Una decisión solo puede usar registros con
`available_time <= decision_time`. Está prohibido llenar al mismo close; cada
fill tiene lag positivo y usa el primer precio de referencia causal ejecutable
según G4. Estrategia y benchmark comparten datos, reloj, sizing, motor, timing,
fee, escenario de shortfall y funding. El benchmark no consume otro trial.

## 5. Costos ratificados ex ante

### Fee

Fee taker fija `0.0005` (5 bps) por lado y por fill:

`fee = abs(quantity × fill_price × contract_multiplier) × 0.0005`.

Se aplica exact-once a entrada, salida, fill parcial y cada pierna de un flip.
No hay maker, rebate, VIP, BNB, promoción, referral ni selección histórica
favorable. Es un supuesto fijo de investigación, no una reconstrucción
histórica exacta.

### Implementation shortfall

| Escenario | Decimal one-way | Basis points por lado |
|---|---:|---:|
| base | `0.0003` | 3 bps |
| adverse | `0.0006` | 6 bps |
| stress | `0.0012` | 12 bps |

Los valores son idénticos para BTCUSDT y ETHUSDT. Para compra:
`fill_price = reference_price × (1 + scenario_rate)`. Para venta:
`fill_price = reference_price × (1 - scenario_rate)`.

Shortfall afecta únicamente el precio de fill y agrega half-spread efectivo,
slippage, impacto de una orden taker pequeña respecto del mercado y efecto de
latencia. No incluye fee, funding ni liquidation fee; no se añade otra
penalización de spread/impact/latencia. Funding permanece separado y
exact-once. Liquidación usa stress; las demás operaciones usan el escenario
del recorrido. Los tres escenarios pertenecen al mismo trial futuro y no
forman un grid.

Estos valores no se interpretan como p50/p90/worst ni como calibración
histórica exacta. No hay ajuste por símbolo, régimen, participación o turnover.

## 6. Perfil continuo de investigación y frontera G7

`research_continuous_v2` usa `Decimal` continuo para quantity y notional. No
usa tick size, step size, minQty, minNotional ni rounding histórico. El perfil
es research-grade, no venue-exact y no afirma replicar fills históricos.

`venue_realistic_testnet_g7` queda prohibido en G5/G6. G7 requiere nuevo acto
humano, exchangeInfo actual, precision, filtros, rechazos, rate limits y
órdenes testnet. Este protocolo no contiene endpoints, credenciales ni
adapters de órdenes.

## 7. Particiones, objetivo y multiplicidad

- Warmup y development son las únicas particiones accesibles; validation y
  test final permanecen bloqueados.
- Objetivo primario, benchmark sin banda, moving-block bootstrap 180×4h y
  mínimo 12 bloques completos conservan la asignación v1.
- Clasificación cerrada: POSITIVE/NEGATIVE/INCONCLUSIVE.
- Presupuesto: exactamente un `selection_trial`; escenarios y benchmark no
  crean trials independientes.
- N=1 permanece sin reservar y sin ejecutar.

## 8. Estado y salidas prohibidas

`human_ratified=true`, `frozen=true`,
`v2_independent_audit_passed=false`, `v2_trial_authorized=false`,
`v2_selection_trial_reserved=false`, `v2_selection_trial_executed=false` y
`v2_selection_trial_budget_remaining=1`.

No se pueden producir señales, métricas económicas, P&L ni clasificación.
`validation_open=false`, `test_final_locked=true`, `g6_authorized=false`,
`testnet_authorized=false`, `live_authorized=false` y
`real_money_authorized=false`. El siguiente acto permitido es exclusivamente
una auditoría independiente read-only de este frozen y sus hashes.
