# Contrato congelado B5-C05 — logístico walk-forward cost-aware 15m

**Estado:** ACTIVE_CANONICAL
**Canónico para:** reglas, modelo, pantalla TRAIN y consumo exact-once del candidato B5-C05
**Autoridad:** acto humano USER de congelación B5-C05 del 2026-07-20
**Última revisión:** 2026-07-20
**Sustituye:** ninguno; C01–C04 permanecen intactos y consumidos
**No contiene:** VALIDATION, TEST, búsqueda, retuning ni autorización operativa

## Alcance e identidad

`B5-C05-LOG15-WF4H-COST20` (`WALK_FORWARD_LOGISTIC_4H_COST_AWARE_15M`) es el
candidato 5/6 y el único slot de la familia `FIXED_LOGISTIC` (1/1). BTCUSDT es
discovery y decide la pantalla; ETHUSDT se ejecuta después como
`LOCKED_PIPELINE_FROM_BTC`: no modifica ninguna fórmula, feature,
hiperparámetro, threshold, ventana, exit, costo ni criterio. Los coeficientes
de ETH se estiman solo con el pasado de ETH usando exactamente el pipeline
congelado en BTC; son estimaciones, no hiperparámetros. Una corrida que
publique manifest `COMPLETE` consume C05 5/6 y FIXED_LOGISTIC 1/1 ante PASS,
FAIL o actividad insuficiente.

Fuera de alcance: features alternas, otros horizontes, otros thresholds,
búsqueda o calibración de hiperparámetros, VALIDATION, TEST, Track A, testnet,
shadow, live, órdenes, trading o dinero real.

## B5-C05-REQ-001 — Fuente

Única fuente: B34 180d `b34_analytic_d2c50179e5ff5fcf61fa`, manifest SHA-256
`2d4d2f4fe12557b24e829bbc333a70042e04cd14adcf5ed0baa9d44c8b51d52c`, verificada
integralmente por `b34.extension_180d.verify`. Solo se consumen económicamente
16,128 barras TRAIN por símbolo (168 días UTC) en `[2026-01-19, 2026-07-06)`.
Columnas: `bar_open_ms`, `mark_open`, `mark_high`, `mark_low`, `mark_close`,
`quote_volume`, `trade_count`, `basis_close`, `funding_rate_applied`,
`split_label`. VALIDATION/TEST se verifican estructuralmente y siguen sellados;
no se leen como warmup, diagnóstico, entrenamiento, verificación económica ni
selección. P&L, fees, slippage, funding y equity son autoridad exclusiva de
`b34.backtester`.

## B5-C05-REQ-002 — Features causales

Once features float64 en orden fijo: `r1`, `r4`, `r16` (log-returns a 1/4/16
barras), `rv16` (raíz de la suma de `r1^2` en 16 barras), `range16`
(log del rango high/low en 16 barras), `quote_volume_surprise32` y
`trade_count_surprise32` (z-score de `ln(1+x)` con media y desviación
poblacional de las 32 barras previas, excluyendo la actual), `basis_bps`
(10000×basis_close), `funding_bps` (10000×funding_rate_applied), `hour_sin` y
`hour_cos` (2π×minuto_UTC/1440). Precios/volúmenes finitos y positivos;
trade_count finito y no negativo; toda desviación estándar >1e-12; incumplir
falla cerrado. No se usan RSI, EMA, MACD ni indicadores alternativos.

## B5-C05-REQ-003 — Target y elegibilidad

Horizonte 16 barras (4h). Para la decisión `t`: `entry=mark_open(t+1)`,
`horizon_exit=mark_open(t+17)`, `forward_log_return=ln(exit/entry)`, `y=1` si
>0 y `0` si <=0. Una muestra de entrenamiento es elegible solo si sus features
son causales y válidas, `t`/entry/horizon exit están en TRAIN, su label ya era
conocido antes del cutoff, su decisión está entre 00:00 y 19:30 UTC, y entry y
horizon exit pertenecen al mismo día UTC. Sin labels parciales; sin cruce de
días; el forced-flat no sustituye el target.

## B5-C05-REQ-004 — Walk-forward y modelo

Refit exactamente una vez por día UTC antes de evaluar decisiones del día.
Primer día elegible tras 42 días UTC completos. Cutoff = inicio UTC de `d`;
solo muestras con `horizon_exit_time` estrictamente anterior al cutoff;
ventana expanding; ninguna fila/label de `d`; modelo fijo durante `d`. Cada
refit exige ≥2,500 muestras, ≥500 positivos y ≥500 negativos; si no, el día es
`MODEL_WARMUP_BLOCKED` y no genera entradas. Estandarización por refit con
media y desviación poblacional del train disponible, truncando cada feature
estandarizada a [-8, 8], sin estandarizar el intercepto; std ≤1e-12 es
`TECHNICALLY_INVALID`. Modelo: regresión logística ridge binaria determinista,
intercepto no penalizado, `lambda=1.0`, solver Newton-Raphson/IRLS,
`max_iterations=50`, `tolerance=1e-10` (`max|Δβ|≤1e-10`), álgebra float64,
sigmoid estable, sin aleatoriedad, class weights, resampling, calibración ni
búsqueda. No converger en 50 iteraciones es `TECHNICALLY_INVALID`. Se registra
por símbolo y día: cutoff, conteos, medias, desviaciones, intercepto, 11
coeficientes, iteraciones, convergencia y SHA-256 canónico del estado.

## B5-C05-REQ-005 — Filtro cost-aware, entradas y exit

Hurdle común congelado `H = 0.0020` (round trip ADVERSE ETH = 2×(fee 0.0005 +
slippage 0.0005)). Para `p_t`:
`expected_directional_edge = |2·p_t − 1| · rv16_t · sqrt(2/π)`. LONG califica
estrictamente si `p_t >= 0.60` y edge > H; SHORT si `p_t <= 0.40` y edge > H.
No entra con igualdad de edge ni con probabilidad en (0.40, 0.60); una señal
bloqueada no se difiere. Decisión 00:00–19:30 UTC, ejecución 00:15–19:45 UTC,
lag exacto 1, máximo una entrada por símbolo/día (primera señal calificadora),
sin reentry/reversal/pyramiding/addons/same-bar/overnight. Exposición
`{-1,0,1}`, tamaño 1. Único exit ordinario: time stop de 16 barras ejecutadas
solicitando flat para el open siguiente; sin probability/opposite/stop-loss/
take-profit/trailing exit. Absolute max hold 17 (exceso = `TECHNICALLY_INVALID`).
Forced flat 23:45 UTC; la decisión 19:30 ejecuta 19:45 y cierra 23:45.

## B5-C05-REQ-006 — Costos y escenarios

Fee taker por lado 0.0005. Slippage por lado BASE BTC/ETH 1/2 bps, ADVERSE
3/5, STRESS 8/12. Maker/rebate/BNB/VIP false. Funding real y separado bajo
autoridad B34. Señales y exposiciones idénticas entre escenarios; solo cambia
slippage. BTC y sus tres escenarios terminan antes de ETH.

## B5-C05-REQ-007 — Pantalla TRAIN

Precedencia `TECHNICALLY_INVALID` → `TRAIN_INSUFFICIENT_ACTIVITY` →
`TRAIN_SCREEN_PASS` → `TRAIN_SCREEN_FAIL`. Actividad insuficiente si BTC tiene
<20 entradas o <20 días activos. BTC pasa solo con cero infracciones, entradas
entre 20 y 80 inclusive, ≥20 días activos, turnover ≤160, neto BASE >0, neto
ADVERSE >0, MaxDD BASE <0.06, overnight 0, rule_violations 0, model_failures 0
y VALIDATION/TEST no consumidos. Más de 80 entradas o turnover >160 es
`TRAIN_SCREEN_FAIL`. STRESS es diagnóstico; ETH locked no decide; PASS no abre
VALIDATION.

## B5-C05-REQ-008 — Artefactos y exact-once

El paquete local usa candidato/fingerprint y contiene exactamente 19
artefactos: snapshot, referencia de fuente, pantalla, dos models diarios, dos
signals, seis ledgers y seis summaries, más manifest no autorreferente
publicado último. Paths relativos seguros, hashes/tamaños, escritura atómica y
no-overwrite obligatorios. El verificador read-only reconstruye desde B34 todas
las features, labels, cada refit diario, means/stds, coeficientes,
probabilidades, expected edge, señales, exposiciones, ledgers, summaries y
pantalla, y exige igualdad byte por byte de los 19 artefactos (no confía solo
en hashes del manifest). Manifest y summaries registran `execution_commit_sha`;
candidate slot 5/6, FIXED_LOGISTIC 1/1 y VALIDATION/TEST false.

El freeze pre-run usa `CANDIDATE_RUN_STATE = "AUTHORIZED_ONCE"`. Tras publicar
el manifest `COMPLETE` el estado pasa a `CONSUMED`: la corrida queda cerrada
permanentemente antes de verificar B34, resolver output root, leer filesystem,
crear directorios o escribir evidencia, independientemente de output root,
unidad, equipo, directorio o ausencia de artefactos. Solo
`verify_candidate_manifest` permanece operativo read-only.

## Trazabilidad

| Requisito | Decisión/evidencia | Prueba directa |
|---|---|---|
| B5-C05-REQ-001 | acto USER C05 + manifest B34 180d | `ConfigAndIdentityTests` |
| B5-C05-REQ-002 | features USER congeladas | `FeatureAndLabelTests` |
| B5-C05-REQ-003 | target USER congelado | `FeatureAndLabelTests` |
| B5-C05-REQ-004 | walk-forward/modelo USER | `ModelWalkForwardTests` |
| B5-C05-REQ-005 | filtro/reloj/exit USER | `SignalTimingTests` |
| B5-C05-REQ-006 | B34 + costos USER | `CostsScenariosAndScreenTests` |
| B5-C05-REQ-007 | pantalla USER previa | tests de los cuatro estados |
| B5-C05-REQ-008 | política local + exact-once | `BundleAndCliTests` |

La evidencia de la corrida única se registra en
[`../gates/b5/evidence/B5_C05_TRAIN_RESULT_2026-07-20.md`](../gates/b5/evidence/B5_C05_TRAIN_RESULT_2026-07-20.md).
