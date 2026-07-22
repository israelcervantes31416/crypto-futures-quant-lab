# B7 — cierre de campaña alpha sin PASS (`CLOSED_NO_PASS`)

**Estado:** DECISIÓN CANÓNICA
**Fecha:** 2026-07-22
**Campaña:** `B7-ALPHA-RESEARCH-2026-01` (`v0.2.0-alpha-research`)
**Autoridad:** acto USER 2026-07-22 que autorizó implementar y ejecutar
exactamente una vez B7-C02 y, tras su `TRAIN_SCREEN_FAIL`, B7-C03, y cerrar
formalmente B7.
**Fuente machine-readable:**
[`../evidence/B7_CAMPAIGN_CLOSEOUT_2026-07-22.json`](../evidence/B7_CAMPAIGN_CLOSEOUT_2026-07-22.json).

## Resultado

La campaña B7 consumió su presupuesto completo **3/3** con **cero PASS**. Los
tres candidatos congelados se implementaron literalmente desde su config, se
ejecutaron **exactamente una vez** sobre TRAIN (BTCUSDT decisor, ETHUSDT réplica
`LOCKED_FROM_BTC` no decisora) y quedaron con ledger exact-once `CONSUMED`, sin
rerun ni overwrite. No se retuneó, no hubo variantes, grid, sweep ni rescate.

| Slot | Candidato | Familia | Estado | BTC bruto | BTC neto BASE | BTC neto ADVERSE | Entradas | Turnover | MaxDD BASE |
|---|---|---|---|---:|---:|---:|---:|---:|---:|
| 1/3 | B7-C01 SLOW_TREND_PULLBACK_RESUMPTION | TREND_PULLBACK_RESUMPTION | `TRAIN_SCREEN_FAIL` | +0.0442612531180365 | +0.006393225692739943 | −0.005619065830047015 | 30 | 60 | 0.05053784449794508 |
| 2/3 | B7-C02 LIQUIDITY_SHOCK_REJECTION_REVERSAL | PRICE_SHOCK_REJECTION | `TRAIN_SCREEN_FAIL` | +0.0243218240829438 | −0.026210836467007957 | −0.042441804181097132 | 42 | 84 | 0.05110690668413673 |
| 3/3 | B7-C03 POST_FUNDING_CROWDING_UNWIND | POST_FUNDING_CROWDING_UNWIND | `TRAIN_SCREEN_FAIL` | −0.0256391247050590 | −0.053206957328333768 | −0.062261493715897937 | 24 | 48 | 0.05354964848915682 |

Precedencia de pantalla congelada aplicada sin relajación. Ningún candidato tuvo
infracciones técnicas ni posiciones overnight; ninguno clasificó
`TRAIN_INSUFFICIENT_ACTIVITY` (entradas 30/42/24, todas ≥ 20) ni
`TECHNICALLY_INVALID`. STRESS fue diagnóstico y no decidió.

## Diagnóstico por candidato (BTCUSDT decide)

- **B7-C01** tuvo bruto positivo y **neto BASE positivo**, pero falló únicamente
  `adverse_net_return > 0`: el borde sobrevive costos BASE pero no el escenario
  ADVERSE.
- **B7-C02** tuvo bruto positivo pero el borde **no sobrevive costos**: netos
  BASE y ADVERSE negativos (falló `base_net_return > 0` y `adverse_net_return > 0`).
- **B7-C03** **no tuvo borde bruto** (bruto BTC negativo): falló `gross_return > 0`,
  `base_net_return > 0` y `adverse_net_return > 0`.

ETHUSDT se replicó con fórmula y parámetros locked desde BTC y **no rescató ni
rechazó** ninguna clasificación.

## Alcance y prohibiciones tras el cierre

- `profitable_strategy_demonstrated=false`; un `TRAIN_SCREEN_FAIL` (o incluso un
  PASS TRAIN) **no** demuestra rentabilidad. `train_candidate_passed=false`.
- `next_authorized_scope=NONE_B7_CLOSED`. **No** se crea B7-C04, **no** se amplía
  presupuesto, **no** se retunea ni se reejecuta ninguna corrida económica, y
  **no** se abre otra campaña sin un acto USER nuevo y separado.
- `VALIDATION/TEST/OOS` permanecen **intactos y sellados** (`validation_consumed=`
  `test_consumed=oos_consumed=false`); no se abren automáticamente.
- Testnet, live, órdenes reales, claves API y dinero real **siguen bloqueados**
  (`testnet_used=live_used=real_orders_sent=real_money_used=false`).
- El release `v0.1.0-paper-local` permanece **inmutable**; este cierre no altera
  su alcance ni su contenido, ni los resultados B5/B5.1, B6 o B7-C01.

## Trazabilidad exact-once

Cada candidato conserva execution freeze, exact-once ledger `CONSUMED`, candidate
manifest, resultado JSON/MD y cadena de hashes verificada:

- B7-C01 execution commit `989610b8ba69025103922702b8e060f09ab3d095`.
- B7-C02 execution commit `5d14b212ecae02d109a561baab9258b374b1cab7`.
- B7-C03 execution commit `5a6f3133c308fd61bc50739ee0d7666827345a62`.

Este cierre pausa la búsqueda alpha intradía sin afirmar alpha ni prometer
ganancia; cualquier continuación requiere autorización humana explícita.
