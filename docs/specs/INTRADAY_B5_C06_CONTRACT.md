# Contrato congelado B5-C06 — microstructure flow continuation 15m

**Estado:** ACTIVE_CANONICAL
**Canónico para:** reglas, features de microestructura, política causal de cobertura, pantalla TRAIN y consumo exact-once del candidato B5-C06
**Autoridad:** acto humano USER de congelación B5-C06 del 2026-07-21
**Última revisión:** 2026-07-21
**Sustituye:** ninguno; C01–C05 permanecen intactos y consumidos
**No contiene:** VALIDATION, TEST, búsqueda, retuning ni autorización operativa

## Alcance e identidad

`B5-C06-FLOW15-MICRO` (`MICROSTRUCTURE_FLOW_CONTINUATION_15M`) es el candidato
6/6 y el único slot de la familia `MICROSTRUCTURE_FLOW` (1/1). BTCUSDT es
discovery y decide la pantalla; ETHUSDT se ejecuta después como
`LOCKED_PARAMETERS_FROM_BTC`: usa exactamente las mismas fórmulas, ventanas,
umbrales, política de cobertura, exits y costos, sin ningún parámetro estimado
ni por símbolo (a diferencia de C05, C06 no ajusta ningún modelo). Una corrida
que publique manifest `COMPLETE` consume C06 6/6 y MICROSTRUCTURE_FLOW 1/1 ante
PASS, FAIL o actividad insuficiente. Cerrar la campaña B5 (6/6) no crea C07.

Fuera de alcance: indicadores alternos, otros horizontes o umbrales, búsqueda o
calibración de parámetros, imputación de datos, VALIDATION, TEST, Track A,
testnet, shadow, live, órdenes, trading o dinero real.

## B5-C06-REQ-001 — Fuentes duales

Dos fuentes verificadas íntegramente:

1. **Ejecución/costos/funding:** B34 180d `b34_analytic_d2c50179e5ff5fcf61fa`,
   manifest SHA-256
   `2d4d2f4fe12557b24e829bbc333a70042e04cd14adcf5ed0baa9d44c8b51d52c`,
   verificado por `b34.extension_180d.verify`. P&L, fees, slippage, funding,
   equity, forced-flat y lag son autoridad exclusiva de `b34.backtester`. La
   fila B34 aporta además la **autoridad kline** `volume`/`quote_volume` usada
   por la política de cobertura.
2. **Microestructura:** aggTrades 180d v3-A `b2_aggtrades_180d_edc849c445b1de26`,
   manifest SHA-256
   `c9ca8c02ba7a5679cb4d774e6e7d41927fe33fdb70c7353a383d1a529b3db7bc`,
   verificado light (hash de manifest y de artefactos declarados, sin reprocesar
   ZIP) bajo la raíz del entorno `AGGTRADES_DATA_ROOT`.

Solo se consumen económicamente 16,128 barras TRAIN por símbolo (168 días UTC)
en `[2026-01-19, 2026-07-06)` (`train_start_ms 1768780800000`,
`train_end_ms_exclusive 1783296000000`, 241,920 minutos fuente por símbolo).
VALIDATION/TEST se verifican estructuralmente y siguen sellados; no se leen como
warmup, diagnóstico, entrenamiento, verificación ni selección.

## B5-C06-REQ-002 — Agregación causal 1m → 15m

Los aggTrades 1m canónicos se agregan a 15m sumando exactamente los 15 minutos
contiguos `floor(transact_time/60000)` de cada barra: `total_base_qty`,
`total_quote_qty`, `taker_buy_base_qty`, `taker_sell_base_qty`; `close` es el
`close` del minuto 15 (último minuto de la barra). Cada barra 15m DEBE estar
respaldada por 15 minutos contiguos y `close>0`; incumplir falla cerrado. Los
trades nunca se mueven, dividen, imputan ni reasignan.

## B5-C06-REQ-003 — Features causales

Tres features float64, todas causales, con ventana de 96 barras previas que
**excluye la barra actual** (`epsilon = 1e-12`, `std_floor = 1e-12`):

- `flow_ratio_t = (taker_buy_base_t − taker_sell_base_t) / max(total_base_t, ε)`.
- `flow_z_t = (flow_ratio_t − media(flow_ratio[t−96:t])) / std(flow_ratio[t−96:t])`.
- `volume_z_t = (ln(1+total_base_t) − media(ln(1+total_base)[t−96:t])) / std(...)`.
- `ret4_t = close_t / close_{t−4} − 1` (close de aggTrades 15m).

Si cualquier desviación estándar de la ventana es ≤ `1e-12`, la barra es
inválida (no genera entrada) sin ser error. No se usan RSI, EMA, MACD ni
indicadores alternativos, ni se buscan parámetros.

## B5-C06-REQ-004 — Política causal de cobertura

Ventana móvil de 30 minutos = barras `t−1` y `t` (`window_bars = 2`). Contra la
autoridad kline B34:
`base_gap_t = |1 − (agg_base_{t−1}+agg_base_t)/(kline_base_{t−1}+kline_base_t)|`
y análogamente `quote_gap_t`. La barra es **limpia** solo si ambos denominadores
son finitos y positivos y `base_gap_t ≤ 0.005` y `quote_gap_t ≤ 0.005`
(umbral congelado). La entrada exige recuperación de **2 barras limpias
consecutivas** (`clean_t ∧ clean_{t−1}`). Si una posición abierta cae en barra
no limpia se ejecuta `DATA_QUALITY_EXIT` (solicitud flat para el open
siguiente). Prohibido imputar, rellenar con klines, reasignar trades o descartar
días por información futura.

## B5-C06-REQ-005 — Entradas, exit y timing

Con features válidas, cobertura de entrada OK y sin posición abierta:

- LONG si `flow_z_t ≥ 1.5` y `volume_z_t ≥ 0.5` y `ret4_t > 0`.
- SHORT si `flow_z_t ≤ −1.5` y `volume_z_t ≥ 0.5` y `ret4_t < 0`.

Lag exacto 1 (decisión en el cierre de `t`, ejecución en el open de `t+1`), sin
ejecución same-bar. Exposición `{-1,0,1}`, tamaño normalizado 1, una posición por
símbolo, sin reentry, reversal, pyramiding, addons ni overnight. Exits: único
ordinario time-stop a `max_hold = 4` barras ejecutadas; extraordinario
`DATA_QUALITY_EXIT`; sin stop-loss, take-profit ni trailing. Forced-flat 23:45
UTC (autoridad B34): esa barra ejecuta 0 y ningún día termina con exposición.

## B5-C06-REQ-006 — Costos y escenarios

Fee taker por lado 0.0005. Slippage por lado BASE BTC/ETH 1/2 bps, ADVERSE 3/5,
STRESS 8/12. Maker/rebate/BNB/VIP false. Funding real y separado bajo autoridad
B34. Señales y exposiciones idénticas entre escenarios; solo cambia el slippage.
BTC y sus tres escenarios terminan antes de ETH.

## B5-C06-REQ-007 — Pantalla TRAIN

Precedencia `TECHNICALLY_INVALID` → `TRAIN_INSUFFICIENT_ACTIVITY` →
`TRAIN_SCREEN_PASS` → `TRAIN_SCREEN_FAIL`. Actividad insuficiente si BTC tiene
<20 entradas o <20 días UTC activos. BTC pasa solo con cero infracciones,
entradas entre 20 y 80 inclusive, ≥20 días activos, turnover ≤160, neto BASE >0,
neto ADVERSE >0, MaxDD BASE <0.06, overnight 0, rule_violations 0 y
VALIDATION/TEST no consumidos. Más de 80 entradas o turnover >160 es
`TRAIN_SCREEN_FAIL`. STRESS es diagnóstico; ETH locked no decide; un PASS solo
habilita proponer un acto humano posterior y no abre VALIDATION.

## B5-C06-REQ-008 — Artefactos y exact-once

El paquete local usa candidato/fingerprint y contiene exactamente 19 artefactos:
snapshot de config, referencia de fuente, pantalla, dos signals, dos coverage,
seis ledgers y seis summaries, más el manifest no autorreferente publicado
último. Paths relativos seguros, hashes/tamaños, escritura atómica y no-overwrite
obligatorios. La ejecución verifica identidad/hash de B34, verificación light de
aggTrades, límites y conteo TRAIN exactos, y que el conjunto publicado sea
idéntico al contrato. Manifest y summaries registran `execution_commit_sha` (git
HEAD exacto de 40 hex con árbol limpio); candidate slot 6/6,
MICROSTRUCTURE_FLOW 1/1 y VALIDATION/TEST false.

El freeze pre-run usa `CANDIDATE_RUN_STATE = "AUTHORIZED_ONCE"`; el candidato se
ejecuta exactamente una vez. Un defecto de implementación detectado antes de la
ejecución no consume el candidato.

## Trazabilidad

| Requisito | Decisión/evidencia | Prueba directa |
|---|---|---|
| B5-C06-REQ-001 | acto USER C06 + manifests B34/aggTrades | `EngineSeamIntegrationTests`, `AggregationAlignmentTests` |
| B5-C06-REQ-002 | agregación causal congelada | `AggregationAlignmentTests` |
| B5-C06-REQ-003 | features USER congeladas | `FeatureCausalityTests` |
| B5-C06-REQ-004 | política de cobertura USER | `CoveragePolicyTests` |
| B5-C06-REQ-005 | entradas/reloj/exit USER | `EntryExitTests`, `ForcedFlatAndTrainOnlyTests` |
| B5-C06-REQ-006 | B34 + costos USER | `EngineSeamIntegrationTests` |
| B5-C06-REQ-007 | pantalla USER previa | `EngineSeamIntegrationTests` (summarize/screen) |
| B5-C06-REQ-008 | política local + exact-once | `run_c06` + verificación de manifest |

La evidencia de la corrida única se registra en
[`../gates/b5/evidence/B5_C06_TRAIN_RESULT_2026-07-22.md`](../gates/b5/evidence/B5_C06_TRAIN_RESULT_2026-07-22.md).
