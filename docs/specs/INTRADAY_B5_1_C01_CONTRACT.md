# Contrato congelado B5.1-C01 — microstructure flow exhaustion reversion 15m

**Estado:** ACTIVE_CANONICAL
**Canónico para:** reglas, hipótesis de reversión, reutilización del núcleo C06, cooldown, límite diario, pantalla TRAIN y consumo exact-once del candidato B5.1-C01
**Autoridad:** acto humano USER de apertura de la campaña B5.1 y congelación B5.1-C01 del 2026-07-22
**Última revisión:** 2026-07-22
**Sustituye:** ninguno; B5 (C01–C06) permanece cerrado y consumido
**No contiene:** VALIDATION, TEST, búsqueda, retuning ni autorización operativa

## Campaña B5.1 y alcance

`B5.1-RAPID-2026-01` es una campaña rápida **separada de B5**, con presupuesto
máximo de **3 candidatos**. Este incremento congela y consume el **slot 1/3**:
`B51-C01-FLOW-EXHAUSTION` (`MICROSTRUCTURE_FLOW_EXHAUSTION_REVERSION_15M`),
único slot de la familia `MICROSTRUCTURE_FLOW_EXHAUSTION` (1/1). BTCUSDT es
discovery y decide la pantalla; ETHUSDT se ejecuta después como
`LOCKED_PARAMETERS_FROM_BTC` con parámetros idénticos, sin ningún valor estimado
ni por símbolo. Una corrida que publique manifest `COMPLETE` consume el slot 1/3
ante PASS, FAIL o actividad insuficiente. No se crea B5.1-C02 en este incremento.

**Motivación e independencia.** La corrida C06 (continuación de flujo) produjo un
retorno bruto fuertemente negativo y sobreoperación. Eso **no** demuestra que
invertir C06 sea rentable; solo justifica **formular como hipótesis nueva** que
un flujo taker extremo, acompañado de volumen y movimiento extremos en la misma
dirección, pueda representar agotamiento temporal de liquidez y reversión corta.
B5.1 se formula **después de observar B5**; por tanto `independent_train_evidence`
es `false` y cualquier PASS TRAIN futuro **no es evidencia independiente** y
requeriría una VALIDATION OOS estricta bajo un acto humano nuevo.

Fuera de alcance: indicadores alternos, otros horizontes o umbrales, búsqueda o
calibración de parámetros, imputación de datos, VALIDATION, TEST, Track A,
testnet, shadow, live, órdenes, trading o dinero real.

## B5.1-C01-REQ-001 — Fuentes duales (reutilizadas de B5-C06)

Dos fuentes verificadas íntegramente, idénticas a C06:

1. **Ejecución/costos/funding:** B34 180d `b34_analytic_d2c50179e5ff5fcf61fa`,
   manifest SHA-256 `2d4d2f4fe12557b24e829bbc333a70042e04cd14adcf5ed0baa9d44c8b51d52c`,
   verificado por `b34.extension_180d.verify`. P&L, fees, slippage, funding,
   equity, forced-flat y lag son autoridad exclusiva de `b34.backtester`. La fila
   B34 aporta la autoridad kline `volume`/`quote_volume` para la cobertura.
2. **Microestructura:** aggTrades 180d v3-A `b2_aggtrades_180d_edc849c445b1de26`,
   manifest SHA-256 `c9ca8c02ba7a5679cb4d774e6e7d41927fe33fdb70c7353a383d1a529b3db7bc`,
   verificado light (hash de manifest y de artefactos declarados, sin reprocesar
   los ZIP) bajo la raíz del entorno `AGGTRADES_DATA_ROOT`. La ruta personal no
   se versiona; se recibe por CLI o `AGGTRADES_DATA_ROOT`.

Solo se consumen económicamente 16,128 barras TRAIN por símbolo (168 días UTC)
en `[2026-01-19, 2026-07-06)`. VALIDATION/TEST se verifican estructuralmente y
siguen sellados; no se leen como warmup, diagnóstico, entrenamiento ni selección.

## B5.1-C01-REQ-002 — Features y cobertura (reutilizadas sin cambios de C06)

La agregación causal 1m→15m, las features causales `flow_ratio`, `flow_z` y
`volume_z` (ventana de 96 barras previas que **excluye** la barra actual,
`epsilon=std_floor=1e-12`), `ret4 = close_t/close_{t-4} − 1`, y la política causal
de cobertura de 30 minutos (`base_gap ≤ 0.005`, `quote_gap ≤ 0.005`, recuperación
de 2 barras limpias consecutivas, `DATA_QUALITY_EXIT` ante barra no limpia con
posición abierta) se **reutilizan sin ninguna modificación** de
`INTRADAY_B5_C06_CONTRACT.md` (`config.features.reused_from` y
`config.coverage_policy.reused_from = B5-C06-FLOW15-MICRO`; el módulo invoca
literalmente `b5.c06_microstructure_flow.compute_features`). No se añaden RSI,
EMA, VWAP, basis, funding signal ni volatilidad; no se cambian ventanas ni se
barren parámetros.

## B5.1-C01-REQ-003 — Entradas de reversión (contrarias al flujo extremo)

Con features válidas, cobertura de entrada OK, sin posición abierta, cooldown
cumplido y sin haber entrado ya ese día UTC:

- **LONG** (agotamiento de venta → reversión al alza) si
  `flow_z_t ≤ −2.0` y `volume_z_t ≥ 1.0` y `ret4_t < 0`.
- **SHORT** (agotamiento de compra → reversión a la baja) si
  `flow_z_t ≥ 2.0` y `volume_z_t ≥ 1.0` y `ret4_t > 0`.

La dirección operada es **opuesta** al flujo taker extremo. Los umbrales
(`flow_z` |2.0|, `volume_z` 1.0) son más exigentes que los de C06 (|1.5|, 0.5).
El fallo de C06 no se interpreta como garantía de inversión rentable.

## B5.1-C01-REQ-004 — Ejecución, salida, cooldown y límite diario

- Decisión al cierre de `t`, ejecución con lag exacto de 1 barra (open de `t+1`),
  sin ejecución same-bar. Exposición `{−1,0,1}`, tamaño normalizado 1, una
  posición por símbolo, sin reentry/reversal/pyramiding/addons ni overnight.
- **Holding máximo 2 barras ejecutadas** (time-stop ordinario); salida
  extraordinaria `DATA_QUALITY_EXIT`; sin stop-loss, take-profit ni trailing.
- **Cooldown de 16 barras** tras cerrar una posición: sea `c` la barra en que la
  exposición ejecutada vuelve a 0, no se admite nueva entrada mientras
  `t − c ≤ 16`; la barra de cierre y las 16 siguientes quedan bloqueadas y la
  primera barra elegible es `c+17`. Cualquier cierre (time-stop, DATA_QUALITY_EXIT
  o forced-flat) reinicia el cooldown.
- **Máximo una entrada por símbolo y día UTC.** Una segunda señal el mismo día se
  bloquea (`DAILY_LIMIT_BLOCKED`) aunque el cooldown haya expirado.
- Forced-flat 23:45 UTC (autoridad B34): esa barra ejecuta 0 y ningún día termina
  con exposición.

Cooldown, umbrales y holding no se ajustan tras observar resultados.

## B5.1-C01-REQ-005 — Costos y escenarios (idénticos a B5-C06)

Fee taker por lado 0.0005. Slippage por lado BASE BTC/ETH 1/2 bps, ADVERSE 3/5,
STRESS 8/12. Maker/rebate/BNB/VIP false. Funding real y separado bajo autoridad
B34. Señales y exposiciones idénticas entre escenarios; solo cambia el slippage.
BTC y sus tres escenarios terminan antes de ETH.

## B5.1-C01-REQ-006 — Pantalla TRAIN (idéntica a B5)

Precedencia `TECHNICALLY_INVALID` → `TRAIN_INSUFFICIENT_ACTIVITY` →
`TRAIN_SCREEN_PASS` → `TRAIN_SCREEN_FAIL`. Actividad insuficiente si BTC tiene
<20 entradas o <20 días UTC activos. BTC pasa solo con cero infracciones,
entradas entre 20 y 80 inclusive, ≥20 días activos, turnover ≤160, neto BASE >0,
neto ADVERSE >0, MaxDD BASE <0.06, overnight 0 y VALIDATION/TEST no consumidos.
Más de 80 entradas o turnover >160 es `TRAIN_SCREEN_FAIL`. STRESS es diagnóstico;
ETH locked no decide. Un PASS solo habilitaría proponer un acto humano posterior
con VALIDATION OOS estricta y **no abre VALIDATION**.

## B5.1-C01-REQ-007 — Anti-cheat mecánico

Además de los invariantes de C06 (lag, flip/reversal, reentry, holding,
forced-flat, overnight, paridad de exposición entre escenarios, no-retuning), el
verificador recomputa desde el ledger dos invariantes propios: `daily_limit_violations`
(a lo sumo una entrada ejecutada por día UTC) y `cooldown_violations` (toda
entrada ejecutada respeta `decisión − cierre_previo > 16`). Cualquier violación
técnica clasifica `TECHNICALLY_INVALID`.

## B5.1-C01-REQ-008 — Artefactos y exact-once

El paquete local usa candidato/fingerprint y contiene exactamente 19 artefactos:
snapshot de config, referencia de fuente, pantalla, dos signals, dos coverage,
seis ledgers y seis summaries, más el manifest no autorreferente publicado
último. Paths relativos seguros, hashes/tamaños, escritura atómica y no-overwrite
obligatorios. Manifest y summaries registran `execution_commit_sha` (git HEAD de
40 hex con árbol limpio), `candidate_slot 1/3`, `campaign_id B5.1-RAPID-2026-01`,
`independent_train_evidence false` y VALIDATION/TEST false. El freeze pre-run usa
`CANDIDATE_RUN_STATE = "AUTHORIZED_ONCE"`; se ejecuta exactamente una vez. Un
defecto detectado antes de la ejecución no consume el candidato.

## Trazabilidad

| Requisito | Decisión/evidencia | Prueba directa |
|---|---|---|
| B5.1-C01-REQ-001 | acto USER B5.1 + manifests B34/aggTrades | `FrozenConfigIntegrityTests` |
| B5.1-C01-REQ-002 | núcleo C06 reutilizado | `ReuseFromC06Tests` |
| B5.1-C01-REQ-003 | entradas de reversión USER | `ReversalDirectionTests` |
| B5.1-C01-REQ-004 | timing/cooldown/límite diario USER | `HoldingCooldownDailyTests`, `CoverageAndForcedFlatTests` |
| B5.1-C01-REQ-005 | B34 + costos USER | `EngineSeamTests` |
| B5.1-C01-REQ-006 | pantalla B5 previa | `EngineSeamTests` (summarize/screen) |
| B5.1-C01-REQ-007 | anti-cheat cooldown/diario | `EngineSeamTests`, `HoldingCooldownDailyTests` |
| B5.1-C01-REQ-008 | política local + exact-once | `run_c01` + verificación de manifest |

La evidencia de la corrida única se registra en
[`../gates/b5/evidence/B5_1_C01_TRAIN_RESULT_2026-07-22.md`](../gates/b5/evidence/B5_1_C01_TRAIN_RESULT_2026-07-22.md).
