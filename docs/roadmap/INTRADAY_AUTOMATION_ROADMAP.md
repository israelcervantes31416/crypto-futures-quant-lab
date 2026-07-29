# Roadmap de automatización intradía (Track B)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** único roadmap operativo principal (Track B): secuencia de gates B0–B12 del track intradía
**Autoridad:** realineación intradía 2026-07-17, apertura B2, mandatos B3/B4 mínimo 2026-07-18, campañas B5/B5.1, auditoría/release B6, cierre B7 `CLOSED_NO_PASS`, mandato/cierre B8 realtime shadow + Demo ready, B8.4/B8.5 Demo canary `CONSUMED_RECOVERED`, cierre B9 systematic predictive shadow `CLOSED_NO_PASS`, mandato/cierre B10 systematic multi-asset `CLOSED_NO_PASS`, freeze B11 + mandato/cierre B11-A + diagnóstico de atribución, y mandato/cierre B12 autonomous alpha `B12_CLOSED_NO_ROBUST_ALPHA` 2026-07-23 (USER)
**Última revisión:** 2026-07-23
**Sustituye:** ninguno
**No contiene:** implementación, parámetros congelados ni autorización de gates posteriores

Cada gate: objetivo · entregables · entrada · salida · riesgo · evidencia ·
decisión humana · prohibido. B1 sigue siendo una formalización documental. La
apertura B2 autorizó datos públicos; actos USER posteriores autorizan solo el
dataset 15m, motor mínimo y benchmarks de ingeniería TRAIN descritos en B3/B4.

**Estado de gates (B2, 2026-07-22):** **B0 COMPLETADO** · **B0.1 COMPLETADO** ·
**B1 COMPLETADO** · **B2 ACTUAL / AUTORIZADO** para datos públicos, con
**B2.1/B2.2/B2.3a COMPLETADOS; B2.3b aggTrades 180d COMPLETE (v3-A); B2.4 DIFERIDO** ·
**B2/B34 180d COMPLETE CON SOLO TRAIN EXTENDIDO; OOS PRESERVADO** ·
**B3-bar-data y B4-minimal-backtester INTEGRADOS** · **B5 `CLOSED_NO_PASS` 6/6:**
C01/C02/C03/C04/C06 `TRAIN_SCREEN_FAIL` y C05
`TRAIN_INSUFFICIENT_ACTIVITY` (C06 `B5-C06-FLOW15-MICRO` consumió slot 6/6 y
`MICROSTRUCTURE_FLOW` 1/1) · **B5.1 `CLOSED_NO_PASS` 3/3:** C01 FAIL, C02
`TRAIN_INSUFFICIENT_ACTIVITY`, C03 `TRAIN_SCREEN_FAIL` · **9 candidatos
consumidos, 0 PASS; VALIDATION/TEST/OOS intactos** · **B6 PAPER LOCAL v1 COMPLETE**
(infraestructura, no rentabilidad; 10/10 escenarios PASS), **`FINAL_AUDIT_PASS`,
`RELEASE_CANDIDATE_v0.1.0-paper-local` y release `v0.1.0-paper-local` publicada** ·
**B7 `CLOSED_NO_PASS` 3/3, campaña `B7-ALPHA-RESEARCH-2026-01`: C01/C02/C03
`TRAIN_SCREEN_FAIL`, 0 PASS; siguiente alcance `NONE_B7_CLOSED`** · **B8
`SHADOW_COMPLETE_DEMO_READY`: shadow público PASS; Demo autenticado
`NOT_EXECUTED`; live/dinero real bloqueados**. Este es el **único roadmap operativo
principal**; `docs/core/ROADMAP.md` (gates G0–G10) es **histórico de Track A**,
no operativo.

## B0 — Realineación y limpieza — **COMPLETADO**
- **Objetivo:** reorientar el repo a intradía; preservar Track A; limpiar ruido.
- **Entregables:** README/charter/tracks/roadmap/mapas; ramas y snapshots
  archivados; índices actualizados.
- **Entrada:** main limpio, Track A pausado y preservado.
- **Salida:** este mandato fusionado; próximo paso B1.
- **Riesgo:** perder evidencia. **Evidencia:** tags/archive, validator PASS.
- **Decisión humana:** aprobar realineación. **Prohibido:** implementar motor.

## B0.1 — Consolidación canónica — **COMPLETADO**
- **Objetivo:** eliminar ambigüedad entre el roadmap histórico Track A y Track B.
- **Entregables:** canon, índices, estado y guard focal coherentes.
- **Entrada:** B0. **Salida:** B1 como única transición de diseño.
- **Riesgo:** reactivar gates históricos. **Evidencia:** guard B0.1.
- **Decisión humana:** aprobar canon. **Prohibido:** alterar el snapshot Track A.

## B1 — Especificación de mercado, horizonte y riesgo — **COMPLETADO**
- **Objetivo:** fijar frecuencia, horizonte, universo y límites de riesgo.
- **Entregables:** spec/config/schema focales, ratificación y B1-ADR-01…05.
- **Entrada:** B0/B0.1 hechos. **Salida:** contrato B1 formalizado por acto USER.
- **Riesgo:** sobreajustar el diseño a intuiciones. **Evidencia:** ADR nuevas.
- **Decisión humana:** completada 2026-07-17. **Prohibido:** usar datos para
  elegir parámetros tras observar desempeño o interpretar B1 como autorización B2.

## B2 — Datos intradía y microestructura — **PARCIAL; REBANADAS BAR-BASED COMPLETAS**
- **Objetivo:** datos 1m point-in-time, spread/funding/velas, calidad y gaps.
- **Entregables:** contrato de datos intradía, adquisición local, manifests/hash.
- **Entrada:** SATISFECHA por B1 formalizado + focal PASS + acto USER 2026-07-18
  que confirmó elegibilidad Binance-MX/Futures/API y abrió B2.
- **Salida:** dataset verificado por hash, fuera de Git.
- **Riesgo:** look-ahead/survivorship. **Evidencia:** cobertura y calidad.
- **Decisión humana:** completada 2026-07-18 para Binance y datos públicos.
  El alcance B2 por sí solo no autorizó backtests. B3/B4 y el acto B5-C01 son
  autorizaciones posteriores, separadas y limitadas; no habilitan proxies,
  otra estrategia, VALIDATION/TEST ni ejecución.
- **Progresión B2:** **B2.1** REST foundation (COMPLETADO) · **B2.2**
  historical bars and continuity (IMPLEMENTADO Y DATASET LOCAL VERIFICADO:
  43,200+43,200 barras, 44+44 páginas, cero gaps/duplicados) · **B2.3a**
  mark/index/funding + snapshots bookTicker/premiumIndex (COMPLETADO Y DATASET
  LOCAL VERIFICADO: cuatro series de 43,200, funding válido para ambos símbolos,
  cuatro snapshots y cero gaps/duplicados mark/index) · **B2.3b** aggTrades
  180d **COMPLETE** (contrato v3-A reforzado; 46 ZIP Data Vision verificados,
  259,200 min/símbolo, dataset `b2_aggtrades_180d_edc849c445b1de26`; cross-check
  klines DIAGNÓSTICO con 45/42 días `COVERAGE_GAP` y
  `market_coverage_is_complete=false`; B2.3 global NO completado) · **B2.4**
  live public streams and quality closure (DIFERIDO). Ambos son no bloqueantes únicamente para la
  primera estrategia futura basada en barras.
- **Extensión 180d completada:** nuevos datasets versionados history/feeds
  `1m` y B34 `15m` cubren `[2026-01-19, 2026-07-18)`. Solo se adquirió el
  prefijo anterior al 18-jun; el solapamiento y VALIDATION/TEST son idénticos
  al linaje previo. No hubo señales, métricas, candidatos ni consumo OOS.

## B3 — Backtester — **B3-BAR-DATA INTEGRADO; MOTOR UNIVERSAL PENDIENTE**
- **Objetivo mínimo:** dataset causal 15m y motor determinista de exposición por
  barra con lag, mark, funding, fee, slippage y cierre UTC.
- **Entregables:** CSV/manifests locales, motor mínimo, oráculos offline y
  evidencia real COMPLETE de FLAT/LONG_INTRADAY sobre TRAIN.
- **Entrada:** B2.2/B2.3a verificados + actos USER B3/B4. **Salida:** suficiente
  para comenzar después una estrategia bar-based.
- **Riesgo:** confundir benchmark mecánico con ventaja. **Prohibido:** estrategia,
  evaluación económica, VALIDATION/TEST, órdenes o ejecución.
- **Dataset analítico extendido:** 17,280 barras/símbolo; TRAIN 16,128,
  VALIDATION 576 y TEST 576. La nueva versión no reconstruyó benchmarks y
  preservó sin cambios fórmulas, columnas, costos, lag y atribución funding.

## B4 — Estrategias candidatas y benchmarks — **BACKTESTER MÍNIMO INTEGRADO; OTRAS ESTRATEGIAS PENDIENTES**
- **Objetivo mínimo cumplido:** FLAT y LONG_INTRADAY como benchmarks de
  ingeniería TRAIN; ALTERNATING solo sintético.
- **Candidatos:** C01 Donchian 4×15m y C02 basis z-score 32×15m permanecen
  cerrados, consumidos y sin retuning. C03 previous UTC day close-range
  breakout también cerró consumido como slot 3/6, `SESSION_BREAKOUT` 1/2 y
  máximo una entrada diaria. C04 cumulative VWAP reversion cerró consumido
  como slot 4/6 y `VWAP_MEAN_REVERSION` 1/2 sobre el TRAIN 180d. C05 logístico
  walk-forward cost-aware cerró consumido como slot 5/6 y `FIXED_LOGISTIC` 1/1.
  C06 microstructure flow continuation cerró consumido como slot 6/6 y
  `MICROSTRUCTURE_FLOW` 1/1, agotando la campaña B5 (6/6). Todos usaron BTC
  discovery y ETH locked replication.
- **Riesgo:** p-hacking. **Evidencia:** contrato/config/test B34 y clausura real.
- **Prohibido:** TSMOM, búsqueda, selección, ML, optimización, evaluación
  económica o uso de VALIDATION/TEST.

## B5 — Selección y validación fuera de muestra — **CAMPAÑA CERRADA 6/6; C01–C06 SIN PASS; VALIDATION PENDIENTE/BLOQUEADA**
- **Objetivo:** evaluar en development, validar OOS, test bloqueado.
- **Incremento completado:** C01 se ejecutó una vez sobre TRAIN con pantalla
  predefinida: `TRAIN_SCREEN_FAIL`; C01 1/6 y momentum 1/2 consumidos. BTC tuvo
  actividad suficiente pero netos BASE/ADVERSE negativos y MaxDD BASE 9.50%.
  ETH fue replicación locked. No es clasificación OOS; C01 no se retunea.
- **Incremento completado:** C02 `B5-C02-MR15-BASISZ32` publicó paquete
  `COMPLETE` y clasificó `TRAIN_SCREEN_FAIL`; consumió C02 2/6 y familia
  `BASIS_MEAN_REVERSION` 15m 1/2. BTC tuvo 72 entradas/18 días, netos
  BASE/ADVERSE/STRESS -0.0868177796547292427696768804 /
  -0.1127622508692472333286950541 / -0.1744665177447156056055419703 y
  MaxDD BASE 0.0868479875742836219403832768. ETH locked tuvo 71 entradas/18
  días y netos -0.1440713457390710617479968753 /
  -0.1798106832207822707593809499 / -0.2575450060735095499545645873.
  Cero infracciones técnicas, overnight cero y cero consumo OOS.
- **Incremento completado:** C03 `B5-C03-BRK15-PREVUTC` publicó `COMPLETE` y
  clasificó `TRAIN_SCREEN_FAIL`; consumió C03 3/6 y `SESSION_BREAKOUT` 15m 1/2.
  BTC tuvo 14 entradas/14 días, turnover 28, holding 4.5/16 y netos
  BASE/ADVERSE/STRESS -0.0174562921533223473872216158 /
  -0.0229530073139350120141895935 / -0.0365653769108286965263012393;
  MaxDD BASE 0.05684630704518149978029470114. ETH locked tuvo 14 entradas/14
  días, turnover 28, holding 4.785714285714285714285714286/16 y netos
  -0.0524279172305966771268269355 / -0.0603757221249109731525523909 /
  -0.0786714063684648132547877802. Cero infracciones, overnight y consumo OOS;
  runner `CONSUMED`.
- **Incremento completado:** C04 `B5-C04-MR15-CUMVWAP20` (reversión al VWAP
  acumulado UTC, H=0.0020, TRAIN extendido 180d de 168 días) publicó `COMPLETE`
  y clasificó `TRAIN_SCREEN_FAIL`; consumió C04 4/6 y `VWAP_MEAN_REVERSION`
  1/2. BTC tuvo 167 entradas/167 días (>60 entradas y turnover 334 >120 ya
  clasifican FAIL), netos BASE/ADVERSE/STRESS
  -0.1600038255123226795143009872 / -0.2143144114215600029581403202 /
  -0.3352596231780958174940782025 y MaxDD BASE 0.1830379021103134930480376398.
  ETH locked tuvo 168 entradas/168 días y netos
  -0.0892864397140480975944054413 / -0.1766518537779469436120113681 /
  -0.3493666101611216385769559979. Cero infracciones, overnight y consumo OOS;
  runner `CONSUMED`.
- **Incremento completado:** C05 `B5-C05-LOG15-WF4H-COST20` (logístico ridge
  IRLS walk-forward determinista, refit diario expanding tras 42 días, 11
  features causales, target dirección 4h, filtro cost-aware H=0.0020, TRAIN
  180d) publicó `COMPLETE` y clasificó `TRAIN_INSUFFICIENT_ACTIVITY`; consumió
  C05 5/6 y `FIXED_LOGISTIC` 1/1. 126 refits FITTED por símbolo, cero
  model_failures. BTC tuvo 12 entradas/12 días (<20 → actividad insuficiente),
  turnover 24, holding 16/16 y netos BASE/ADVERSE/STRESS
  -0.0148024431832075441503977494 / -0.0195292778392714818664140988 /
  -0.0312514697151798300093285803; MaxDD BASE 0.05538428763579018815182836168.
  ETH locked tuvo 36 entradas/36 días, turnover 72 y netos
  0.138062176024414209780800645 / 0.113734001947509674361630101 /
  0.058944812754231269648980056; ETH no decide. Cero infracciones, overnight y
  consumo OOS; runner `CONSUMED`.
- **Incremento completado (cierre de campaña):** C06 `B5-C06-FLOW15-MICRO`
  (continuación de flujo de microestructura 15m, fuentes duales B34 + aggTrades
  180d v3-A, features causales flow_z/volume_z de 96 barras previas que excluyen
  la actual y ret4, política causal de cobertura 30m con recuperación de 2
  barras) publicó `COMPLETE` y clasificó `TRAIN_SCREEN_FAIL`; consumió C06 6/6 y
  `MICROSTRUCTURE_FLOW` 1/1. BTC discovery tuvo 438 entradas/159 días (>80 y
  turnover 876 → FAIL), netos BASE/ADVERSE/STRESS -0.5699329796549540583029742341 /
  -0.6391000880443883074491572397 / -0.7672194685932944225299367139 y MaxDD BASE
  0.5768563880031378211618527377. ETH locked tuvo 458 entradas/160 días,
  turnover 916 y netos -0.5685839783342979922588068064 /
  -0.6723245127353835728654469557 / -0.8275821139894112690375055941. Cobertura
  BTC 16,040 limpias/88 bloqueadas (9 `DATA_QUALITY_EXIT`), ETH 16,059/69. Cero
  infracciones, overnight y consumo OOS; runner `CONSUMED`. Con C06 la campaña
  B5 queda agotada (6/6).
- **Entregables:** protocolo de partición/validación intradía, clasificación.
- **Entrada:** B4. **Salida:** clasificación reproducible y auditada.
- **Riesgo:** fuga de test. **Evidencia:** auditoría independiente.
- **Decisión humana:** apertura del test. **Prohibido:** repetir por resultado.
- **Siguiente acción posible:** la campaña B5 está **cerrada (6/6)**; no se crea
  C07 ni se autoriza otra corrida de estrategia.
  C01/C02/C03 no se retunean ni reejecutan; C04, C05 ni C06 tampoco.
  VALIDATION no se abre tras FAIL o actividad insuficiente y
  requiere un acto humano nuevo que solo podría proponerse ante un PASS, que no
  ocurrió. La extensión 180d no consumió slot; los actos C01–C06 dejaron B5 en
  6/6 y agotaron las familias de candidatos. B6 y toda ejecución posterior
  permanecen bloqueados.
- **Campaña B5.1 `B5.1-RAPID-2026-01` CERRADA 3/3; C01 COMPLETO `TRAIN_SCREEN_FAIL`
  (1/3, acto USER 2026-07-22):** campaña rápida separada de B5, presupuesto de 3
  candidatos, formulada **después de observar B5** (`independent_train_evidence=
  false`). El slot 1/3 `B51-C01-FLOW-EXHAUSTION` (reversión por agotamiento de
  flujo **contraria** al flujo taker extremo, features y cobertura 30m
  reutilizadas de C06, holding 2, cooldown 16, máximo una entrada por símbolo y día
  UTC) publicó `COMPLETE` y clasificó `TRAIN_SCREEN_FAIL`. BTC discovery tuvo 66
  entradas/66 días, turnover 132, **bruto BASE positivo** 0.0292 pero netos
  BASE/ADVERSE/STRESS -0.0491/-0.0739/-0.1331 y MaxDD BASE 0.0655 (neto BASE ≤ 0 y
  MaxDD ≥ 0.06 → FAIL). ETH locked tuvo 74 entradas/74 días, turnover 148 y netos
  -0.1452/-0.1824/-0.2630; ETH no decide. Cero overnight, infracciones y consumo
  OOS; runner `CONSUMED`. El bruto positivo no demuestra rentabilidad (los costos
  lo vuelven negativo) y, por formularse tras observar B5, un PASS habría exigido
  VALIDATION OOS estricta sin ser evidencia independiente. FAIL deja B5.1 en 1/3
  **sin ejecutar automáticamente el candidato 2** y **sin abrir VALIDATION**; B6 y
  toda ejecución posterior siguen bloqueados. Contrato y evidencia:
  `../specs/INTRADAY_B5_1_C01_CONTRACT.md`,
  `../gates/b5/evidence/B5_1_C01_TRAIN_RESULT_2026-07-22.md`.
- **B5.1-C02 completo `TRAIN_INSUFFICIENT_ACTIVITY` (acto USER 2026-07-22):**
  el freeze conjunto C02/C03 (`3178caf12e87576e0e43f4faa3e854f3143e85d128848134034c13d9b9c5827e`)
  precedió a la corrida única C02. BTC tuvo 3 señales (0 LONG/3 SHORT), 2
  entradas/2 días, turnover 4, holding 4/4 y netos BASE/ADVERSE/STRESS
  0.0034598/0.0026573/0.0006531; la precedencia de actividad (<20 entradas y
  <20 días) dicta `TRAIN_INSUFFICIENT_ACTIVITY`. ETH locked tuvo 3 entradas/3
  días, turnover 6 y netos -0.0146219/-0.0163960/-0.0205252; no decide. Cero
  infracciones, overnight y consumo OOS. C02 queda consumido y B5.1 en 2/3.
  C03 `B51-C03-OPENING-RANGE-FLOW` se ejecutó exactamente una vez como slot 3/3
  y familia 1/1 y clasificó `TRAIN_SCREEN_FAIL`. BTC tuvo 182 señales, 110
  entradas/110 días, turnover 220, holding 7.9364/8, netos BASE/ADVERSE/STRESS
  -0.1466723/-0.1834240/-0.2685547 y MaxDD BASE 0.1766963. ETH locked tuvo 102
  entradas/102 días, turnover 204 y netos 0.1005951/0.0352236/-0.1026708; no
  decide. Cero infracciones, overnight y consumo OOS; runner `CONSUMED`. B5.1
  queda cerrada 3/3, el freeze conjunto permanece inmutable, no se crea C04 y no
  se abre VALIDATION/TEST/OOS.

## B6 — Paper local — **v1 COMPLETE (infraestructura, no rentabilidad); TESTNET BLOQUEADO**
- **Alcance implementado:** infraestructura paper local con datos públicos locales
  y órdenes/fills simulados; estrategia FLAT y señal sintética determinista solo
  para probar mecánica, sin afirmación de rentabilidad.
- **Incrementos COMPLETE:** B6.1 foundation (eventos, replay, reloj, estrategia,
  broker, portfolio, journal con cadena de hash, artefactos); B6.2 riesgo, kill
  switch, checkpoint, reconciliación fail-closed y recuperación por journal; B6.3
  replay end-to-end con los **diez escenarios obligatorios en PASS**.
- **Entrada:** cierre B5/B5.1 `CLOSED_NO_PASS`. **Salida:** reconciliación local
  reproducible y determinista de decisiones y órdenes simuladas. **Riesgo:**
  confundir una prueba de infraestructura con evidencia económica.
- **Estado:** `B6_PAPER_LOCAL_COMPLETE`. Config congelado SHA-256
  `2327463141349ac8f0e3538858a9e7d4d15b8f02f6621bb07486b9988e36b3c8`; evidencia en
  `../gates/b6/evidence/B6_PAPER_LOCAL_V1_RESULT_2026-07-22.json`.
- **Auditoría final/release:** `FINAL_AUDIT_PASS`, cero BLOCKING/MAJOR abiertos
  y `RELEASE_CANDIDATE_v0.1.0-paper-local`. Sólo autoriza la infraestructura
  paper local; no demuestra rentabilidad, no consume VALIDATION/TEST/OOS y no
  autorizó automáticamente testnet ni B7. El acto USER posterior y separado
  abrió exclusivamente el freeze B7 descrito abajo.
- **Distinción:** `B6_PAPER_LOCAL_COMPLETE` no implica `B6_TESTNET`.
- **Bloqueado:** VALIDATION/TEST/OOS, testnet, shadow conectado, live, órdenes
  reales y dinero real. La única estrategia económica autorizada después fue el
  freeze B7; C01 se ejecutó después en su propio incremento exact-once.

## B7 — Alpha research v0.2.0 — **`CLOSED_NO_PASS` 3/3; C01/C02/C03 `TRAIN_SCREEN_FAIL`**
- **Objetivo:** campaña económica postmortem-driven compacta, con máximo tres
  hipótesis materialmente distintas y evaluación futura exact-once sobre TRAIN.
- **Campaña:** `B7-ALPHA-RESEARCH-2026-01`; objetivo de versión
  `v0.2.0-alpha-research`; orden congelado `B7-C01 → B7-C02 → B7-C03`.
- **Candidatos:** trend-pullback-resumption; liquidity-shock rejection; post-
  funding crowding unwind. BTCUSDT decide; ETHUSDT replica fórmula y parámetros
  locked sin decidir.
- **Estado:** `CLOSED_NO_PASS`; C01/C02/C03 consumidos exact-once con
  `TRAIN_SCREEN_FAIL` (budget 3/3, 0 PASS); sin retuning ni rerun.
- **Pantalla:** bruto, BASE y ADVERSE >0; 20–80 entradas; ≥20 días; turnover
  ≤160; MaxDD BASE <0.06; integridad/overnight; precedencia determinista. Costos
  BASE/ADVERSE/STRESS y fee se heredan sin relajación de B5-C06.
- **Secuencia:** una sola corrida por candidato; stop inmediato en el primer
  TRAIN PASS; cero reemplazo, C04, retuning, sweep o ampliación. VALIDATION solo
  por autorización humana posterior.
- **Evidencia:** freeze
  `../gates/b7/evidence/B7_POSTMORTEM_AND_CAMPAIGN_FREEZE_2026-07-22.json` y
  resultado C01 `../gates/b7/evidence/B7_C01_TRAIN_RESULT_2026-07-22.json`;
  **decisión humana:**
  `../gates/b7/decisions/B7_ALPHA_RESEARCH_FREEZE_2026-07-22.md`.
- **Resultado C01:** BTC 30 entradas/30 días, bruto y BASE positivos, ADVERSE
  negativo; falló exclusivamente `adverse_net_return_gt_0`. ETH locked no decide.
- **Resultado C02:** `LIQUIDITY_SHOCK_REJECTION_REVERSAL_15M`; BTC 42 entradas/42
  días, bruto positivo pero netos BASE/ADVERSE negativos; el borde no sobrevive
  costos. Execution commit `5d14b212ecae02d109a561baab9258b374b1cab7`. Evidencia
  `../gates/b7/evidence/B7_C02_TRAIN_RESULT_2026-07-22.json`.
- **Resultado C03:** `POST_FUNDING_CROWDING_UNWIND_15M`; BTC 24 entradas/24 días,
  bruto negativo (sin borde bruto); falló bruto y netos. Execution commit
  `5a6f3133c308fd61bc50739ee0d7666827345a62`. Evidencia
  `../gates/b7/evidence/B7_C03_TRAIN_RESULT_2026-07-22.json`.
- **Cierre:** `CLOSED_NO_PASS`, 3/3, 0 PASS; siguiente alcance `NONE_B7_CLOSED`.
  No existe C04 ni ampliación de presupuesto; ningún resultado abre VALIDATION.
  Cierre `../gates/b7/evidence/B7_CAMPAIGN_CLOSEOUT_2026-07-22.json`; dictamen
  `../gates/b7/decisions/B7_CAMPAIGN_CLOSEOUT_2026-07-22.md`.
- **Prohibido:** VALIDATION/TEST/OOS, testnet, shadow conectado, live, órdenes
  reales, dinero real y declarar `v0.2.0` completa o estrategia rentable.

## B8 — Realtime shadow y Binance Demo v1 — **`SHADOW_COMPLETE_DEMO_READY`**
- **Objetivo:** conectar datos públicos reales a B6 paper y preparar un adaptador
  Binance Futures Demo técnicamente incapaz de autenticar mainnet.
- **Entregables:** `b8realtime/`, config/schema/contrato congelados, modos replay,
  shadow, Demo readonly y Demo canary, supervisor, runbooks y evidencia.
- **Shadow:** PASS durante 930.478 s con FLAT, BTCUSDT/ETHUSDT, 2 generaciones,
  reconnect/resubscribe, dedup y checkpoint recovery; 62 barras 1m, 2 barras
  15m, cero gaps finales, órdenes/fills/open orders, posiciones flat y
  reconciliación final PASS.
- **Demo:** adaptador y mocks PASS.
- **B8.4 (2026-07-22/23):** **DEMO_READONLY PASS** contra `demo-fapi.binance.com`.
  Primer intento de canary bloqueado fail-closed en preflight (`RiskError`:
  MIN_NOTIONAL BTCUSDT 50 USDT > hard cap 25; intento NO consumido); por
  decisión humana el símbolo pasó a **ETHUSDT** (refreeze, cap/guards sin
  cambios).
- **B8.5 (2026-07-23): canary CONSUMIDO y RECUPERADO —
  `B8_DEMO_CANARY_CONSUMED_RECOVERED`.** Apertura BUY 0.011 ETHUSDT **FILLED**;
  el user stream murió sin eventos y el runtime detuvo sin crear el cierre
  reduceOnly (defecto `wait_for_order` sin fallback REST) → 0.011 ETH residual,
  cierre manual del USER, planitud verificada por readonly
  (`b8-readonly-b85-flat-verify-20260723`). `attempts_started=1`,
  `rerun_allowed=false`; **no** es PASS técnico completo. Corrección
  `B8.5-STREAM-LOSS-RECOVERY` (fallback REST + kill switch + sólo reduceOnly +
  marca persistente exact-once), verificada con mocks.
- **Evidencia:** `../gates/b8/evidence/B8_REALTIME_SHADOW_DEMO_RESULT_2026-07-22.json`,
  `../gates/b8/evidence/B8_DEMO_CANARY_RESULT_2026-07-22.json`.
- **Prohibido:** mainnet autenticado, modo live, dinero real, estrategia
  económica, VALIDATION/TEST/OOS o interpretar B8 como rentabilidad.

## B9 — Systematic predictive alpha engine (shadow-only) — **`CLOSED_NO_PASS`**
- **Objetivo:** motor causal probabilístico cost-aware (LONG/SHORT/FLAT con
  abstención) que busque ventaja neta de costos; shadow-only, sin dinero real.
- **Entregables:** `b9alpha/` (dataset, features, target, models, validation,
  campaign, shadow), contrato/schemas/evidencia, runbook y tests focales.
- **Resultado (2026-07-22):** campaña TRAIN **17/48 trials** (M1 4, M2 8,
  CRG-CAE 5), **0 passers**; todos neto negativo tras barrera de costos
  (~15/17 bps), mejor neto BASE `-0.0416`/ADVERSE `-0.0817`, PBO 0.25 →
  `B9_CLOSED_NO_PASS`. Sólo forecasts diagnósticos al shadow; cero paper orders
  del modelo, cero exchange/mainnet/dinero real. No se abrió VALIDATION;
  `profitable_strategy_demonstrated=false`.
- **Evidencia:** `../gates/b9/evidence/B9_PREDICTIVE_TRAIN_RESULT_2026-07-22.json`;
  dictamen `../gates/b9/decisions/B9_PREDICTIVE_CLOSEOUT_2026-07-22.md`.
- **Prohibido:** forzar PASS, sobreajuste, abrir VALIDATION/TEST/OOS, paper
  orders del modelo sin TRAIN_PASS, mainnet/live/dinero real.

## Producción autónoma limitada (futuro) — **BLOQUEADO**
- **Objetivo:** operación autónoma con límites, monitoreo, alertas y kill switch.
- **Entrada:** requiere evidencia económica/OOS válida (hoy inexistente) y acto
  USER nuevo. **Prohibido:** sobreapalancar.

## B10 — Systematic multi-asset alpha (shadow-only) — **`CLOSED_NO_PASS`**
- **Objetivo:** portafolio intradía multi-activo cross-sectional beta-neutral y
  cost-aware sobre perpetuos USDⓈ-M; sólo datos públicos y simulación local.
- **Entregables:** `b10alpha/` (descarga journaled, universo point-in-time,
  panel sellado, features A–F, M1–M4, portafolio, costos, campaña), freeze,
  contrato, schemas, evidencia, runbook y tests.
- **Resultado (2026-07-23):** dataset `b10_multiasset_6d0133d5494d6aa2a3a0`
  (35 símbolos, 15m, económico `[2025-01-01, 2026-07-23)`, VALIDATION/TEST
  sellados); campaña TRAIN **14/36 trials** (M1 4, M2 4, M3 4, M4 2), **0
  passers** → `B10_CLOSED_NO_PASS`. Todos neto negativo BASE/ADVERSE (mejor
  BASE −0.4154); PBO 0.0; M2 reversal con **rank IC positivo** (+0.007..+0.030)
  que no sobrevive costos taker al turnover requerido; benchmarks netos también
  negativos. Sin VALIDATION, sin shadow económico (exige PASS),
  `profitable_strategy_demonstrated=false`,
  `survivorship_bias_fully_eliminated=false` declarado.
- **Evidencia:** `../gates/b10/evidence/B10_SYSTEMATIC_MULTIASSET_RESULT_2026-07-23.json`;
  dictamen `../gates/b10/decisions/B10_SYSTEMATIC_MULTIASSET_CLOSEOUT_2026-07-23.md`;
  freeze `../gates/b10/decisions/B10_RESEARCH_FREEZE.md`.
- **Prohibido:** forzar PASS, relajar gates, abrir VALIDATION/TEST/OOS, Demo
  para señales, mainnet, dinero real.

## B11 — Cost-aware intraday reversal 2h–8h — **B11-A `B11_A_CLOSED_NO_EXECUTION_CASE`; B11-B `NOT_AUTHORIZED`**
- **Objetivo:** atacar la brecha exacta de B10 (M2 reversal con IC positivo
  destruido por costos taker) con la misma señal a rotación estructuralmente
  menor (etapa A) y, solo con caso económico probado, investigar ejecución
  pasiva (etapa B).
- **Entregables:** freeze en dos etapas (config/schema v1.0, contrato,
  requisitos de datos de ejecución), `b11alpha/` (señal M2+filtros, histéresis,
  retención por horizonte, campaña, registry inmutable), mandato USER de
  ejecución, evidencia y closeout.
- **Resultado B11-A (2026-07-23):** dataset B10 reutilizado (sin descargas;
  sellados intactos; `b10_artifacts_unmodified=true`), solo TRAIN. **9/18
  trials** ejecutados (brazo lookback 1h) y **stop condition congelada**: tras
  9 trials ningún candidato con bruto>0 e IC>0 → cierre anticipado. Los 9
  brutos negativos (mejor −0.0309); neto BASE mejor −0.2544; IC decae
  +0.0294→+0.0050 de 2h a 8h; turnover mínimo 310 (−70 % vs M2 B10, cumple el
  cap 420); **diagnóstico sin costos −0.094** → la premisa de B11-B (ahorro
  pasivo 40–60 % de costos podría volver el neto positivo) queda refutada:
  no hay edge bruto que rescatar. **Cero candidatos elegibles; B11-B no se
  investiga.** Trials 10–18 PLANNED sin ejecutar; sin trial 19.
- **Evidencia:** `../gates/b11/evidence/B11_A_ECONOMIC_VIABILITY_RESULT_2026-07-23.json`;
  registry `../gates/b11/evidence/B11_A_TRIAL_REGISTRY.jsonl`; dictamen
  `../gates/b11/decisions/B11_A_ECONOMIC_VIABILITY_CLOSEOUT_2026-07-23.md`;
  mandato `../gates/b11/decisions/B11_A_EXECUTION_MANDATE.md`; freeze
  `../gates/b11/decisions/B11_RESEARCH_FREEZE.md`.
- **Diagnóstico de atribución (2026-07-23):**
  `PORTFOLIO_CONSTRUCTION_DESTROYS_GROSS_EDGE` — spread de cola +0.00021/fila
  (2h, 7/8 folds) y captura cruda +0.0433 destruidos por la construcción
  congelada (forced-flat −0.025; grid/histéresis/sizing según cadencia); la
  pierna LONG destruye y sólo la SHORT paga; edge crudo 0.054 bps por unidad
  de turnover ≈ 100× bajo la barrera taker. Cero trials nuevos; replay
  verificado por hash. No reabre B11 ni autoriza B11-B/B12. Evidencia
  `../gates/b11/evidence/B11_REVERSAL_ATTRIBUTION_RESULT_2026-07-23.json`;
  dictamen `../gates/b11/decisions/B11_REVERSAL_ATTRIBUTION_CLOSEOUT_2026-07-23.md`.
- **Prohibido:** implementar/autorizar B11-B sin acto USER nuevo, relajar el
  gate congelado, ejecutar trials 10–18 o un trial 19, maker para producir
  PASS, abrir VALIDATION/TEST/OOS, shadow, Demo, mainnet, dinero real.

## B12 — Autonomous alpha discovery — **`B12_CLOSED_NO_ROBUST_ALPHA`; near-miss E14 documentado**
- **Objetivo:** descubrir de forma autónoma una estrategia intradía con
  rentabilidad neta que sobreviva costos reales, con libertad de hipótesis y
  cero libertad para leakage/manipulación/gates móviles.
- **Diseño:** freeze pre-resultados (config/schema/contrato v1.0); 6 familias;
  presupuesto 30 experimentos (etapa 1 ≤18, etapa 2 ≤12) con registro previo
  inmutable; gate finalista de 17 criterios congelado; dataset B10 TRAIN-only.
- **Resultado (2026-07-23):** 22/30 ejecutados; **primeros netos positivos
  BASE+ADVERSE del proyecto** (DAY_TSMOM tardío 16:00–18:00 y ruptura tras
  compresión); mejor `B12-E14` (H16, z≥1.25): neto BASE +0.526 / ADVERSE
  +0.481, Sharpe 2.00, DD 0.119, 34 bps/u, DSR 0.928 — **falla solo PBO
  (0.429>0.25)** → **cero finalistas**, cierre sin alpha robusto. Familias
  eliminadas en falsificación: momentum matinal, residual, breakout sin
  compresión, carry de funding. Benchmark aleatorio −0.19.
- **Evidencia:** `../gates/b12/evidence/B12_DISCOVERY_RESULT_2026-07-23.json`;
  registry `../gates/b12/evidence/B12_EXPERIMENT_REGISTRY.jsonl`; dictamen
  `../gates/b12/decisions/B12_DISCOVERY_CLOSEOUT_2026-07-23.md`; contrato
  `../specs/INTRADAY_B12_AUTONOMOUS_ALPHA_CONTRACT.md`.
- **Prohibido:** ejecutar los 8 experimentos restantes o un experimento 31,
  debilitar el gate, abrir VALIDATION/TEST/OOS sin acto USER nuevo, maker,
  shadow, Demo, mainnet, dinero real, o usar apalancamiento como fuente de edge.
- **TEST final E14 (acto USER de control integral, 2026-07-23):
  `E14_REJECTED_AFTER_FINAL_TEST` — TEST consumido exact-once; no queda
  ningún split sellado.** Netos aún positivos (BASE +0.0636, ADVERSE +0.0495,
  22 bps/u) pero FAIL del gate congelado por estabilidad: Sharpe 0.70, 3/8
  bloques, 6 símbolos positivos, concentración 0.358 (SIRENUSDT); pierna
  SHORT casi nula. E14 cerrado sin tuning ni variantes; el futuro fuera de
  muestra es exclusivamente forward (shadow prospectivo) bajo freeze y acto
  USER nuevos. Contrato `../specs/INTRADAY_B12_E14_FINAL_TEST_CONTRACT.md`;
  evidencia `../gates/b12/evidence/B12_E14_FINAL_TEST_RESULT_2026-07-23.json`;
  dictamen `../gates/b12/decisions/B12_E14_FINAL_TEST_CLOSEOUT_2026-07-23.md`.
- **Validación E14 (acto USER posterior, 2026-07-23):
  `B12_E14_VALIDATION_PASS` — VALIDATION consumida exact-once.** Protocolo y
  gate de 16 criterios congelados antes de abrir; corrida única sobre 114 días
  [2025-12-08, 2026-03-28): neto BASE +0.4022, ADVERSE +0.3851, Sharpe 4.15,
  DD 0.059, 68 bps/u, 116 trades, 7/8 bloques y 3/4 meses positivos,
  conciliación exacta, cero overnight. Limitaciones: un régimen, enero 57 %
  del |P&L| mensual, costos modelados. **TEST y OOS siguen sellados; el PASS
  no autoriza nada posterior ni demuestra rentabilidad.** Contrato
  `../specs/INTRADAY_B12_E14_VALIDATION_CONTRACT.md`; evidencia
  `../gates/b12/evidence/B12_E14_VALIDATION_RESULT_2026-07-23.json`; dictamen
  `../gates/b12/decisions/B12_E14_VALIDATION_CLOSEOUT_2026-07-23.md`.

## B13 — Bot forward shadow (mandato USER 2026-07-23) — **`FORWARD_CANDIDATE_FROZEN`; bot construido**
- **Objetivo:** candidato único congelado + bot completo conectado a datos
  públicos reales en shadow (cero órdenes), con la evidencia forward como
  única prueba fuera de muestra restante.
- **Diseño:** todos los splits históricos están consumidos → desarrollo
  etiquetado `KNOWN_HISTORICAL_DEVELOPMENT` con presupuesto pre-registrado de
  12 evaluaciones (10 usadas, erratum de ventanas documentado); candidato
  `B13-ENS-DAYMOM-VCB-V1` = ensemble 50/50 de continuación tardía (H16,
  z≥1.25, w0.125) + ruptura post-compresión (0.6×, w0.125); freeze completo
  con gate forward precongelado; bot `b13bot/` reutiliza B8/B10/B12 con
  paridad byte-exacta motor↔backtest y paper↔simulador.
- **Métricas de desarrollo (no OOS):** neto BASE +0.324 / ADVERSE +0.301
  (568 d), Sharpe 2.07, DD 0.045, 26 símbolos, concentración 0.128, tramos
  T/V/Te +0.157/+0.142/+0.003; robustez a exclusión del dominante,
  perturbaciones y costos ×1.5. `profitable_strategy_demonstrated=false`.
- **Evidencia:** `../gates/b13/decisions/B13_CANDIDATE_SELECTION_2026-07-23.md`;
  freeze `../gates/b13/decisions/B13_FORWARD_CANDIDATE_FREEZE.md`; config
  `../../configs/track_b/b13_forward_candidate_v1.0.json`; runs
  `../gates/b13/evidence/B13_DEVELOPMENT_RUNS.jsonl`.
- **Prohibido:** modificar el candidato durante shadow, órdenes reales o Demo
  sin acto USER tras `FORWARD_SHADOW_PASS`, mainnet autenticado, dinero real.

## Escalamiento y retiros controlados (futuro) — **PENDIENTE**
- **Objetivo:** escalar capital de forma reversible y retirar ganancias.
- **Entregables:** política de escalamiento/retiro y separación de capital.
- **Entrada:** un gate económico con track record OOS válido (hoy inexistente).
  **Salida:** escalamiento gradual. **Riesgo:** degradación al escalar.
  **Evidencia:** desempeño por nivel. **Decisión humana:** cada salto de
  tamaño. **Prohibido:** usar capital familiar.

## Estado contractual B1

La autoridad narrativa es `../specs/INTRADAY_B1_SPEC.md`; el estado legible por
máquina es `../../configs/track_b/b1_v1.0.json`. Las decisiones B1 están
cerradas. El acto USER 2026-07-18 resolvió B1-EXT-01; permanecen vivos solo los
detalles `DEFERRED_TO_B2` registrados en `../core/OPEN_DECISIONS.md`:
`b2_authorized=true`,
`next_allowed_gate="B2"` y `data_acquisition_authorized=true`. B2 debe comenzar
con endpoints públicos. Los actos USER B3/B4 y B5-C01 posteriores autorizan
solo sus incrementos documentados; otra estrategia, VALIDATION/TEST, B6–B10 y
ejecución continúan pendientes o bloqueados.
