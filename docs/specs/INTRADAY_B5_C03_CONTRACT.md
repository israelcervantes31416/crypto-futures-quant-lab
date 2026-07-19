# Contrato congelado B5-C03 — breakout del rango de cierres UTC previo 15m

**Estado:** ACTIVE_CANONICAL
**Canónico para:** reglas, pantalla TRAIN y consumo exact-once del candidato B5-C03
**Autoridad:** acto humano USER de congelación B5-C03 del 2026-07-19
**Última revisión:** 2026-07-19
**Sustituye:** ninguno; C01 y C02 permanecen intactos y consumidos
**No contiene:** VALIDATION, TEST, búsqueda, retuning ni autorización operativa

## Alcance e identidad

`B5-C03-BRK15-PREVUTC` es el candidato 3/6 y el primer slot 15m de la
familia nueva `SESSION_BREAKOUT` (1/2). Este acto USER introduce la familia sin
reciclar C01/C02 ni ampliar el presupuesto total. BTCUSDT es discovery;
ETHUSDT se ejecuta después como `LOCKED_FROM_BTC`, con reglas, fingerprint y
pantalla congelados, sin retuning ni derecho a descarte. Una corrida que publique
manifest `COMPLETE` consume C03 ante PASS, FAIL o actividad insuficiente.

Fuera de alcance: parámetros alternativos, buffers, ATR, volumen, selección de
dirección, optimización, VALIDATION, TEST, Track A, testnet, shadow, live,
órdenes, trading o dinero real.

## B5-C03-REQ-001 — Fuente y niveles causales

La única fuente es B34 `b34_analytic_e1f02dbe8cd0daf30c3c`, manifest SHA-256
`b15b8fd8b2e2807d67e92faed1003ab37048fc4f7f4053789516fe95d6b10997`.
Solo se consumen económicamente 1,728 barras TRAIN por símbolo en
`[2026-06-18, 2026-07-06)`; VALIDATION/TEST se verifican estructuralmente y
siguen sellados.

Para cada día UTC `d`, high/low son el máximo/mínimo de `mark_close` de las 96
barras continuas 00:00–23:45 de `d-1`, siempre dentro de TRAIN. El primer día
TRAIN es warmup. Un previo incompleto, duplicado o no continuo no se sustituye
ni interpola. Los niveles permanecen constantes durante `d`; no usan la barra
actual, un rolling 96, datos externos ni splits reservados.

## B5-C03-REQ-002 — Señal, lag y actividad

Flat pide long si `mark_close > previous_day_high_close` y short si
`mark_close < previous_day_low_close`; las igualdades no entran. Long sale con
`mark_close <= high` y short con `mark_close >= low`; una señal contraria solo
cierra. No hay reversal, reentrada, pyramiding ni addons. La única entrada
ejecutada consume el derecho del símbolo/día y una salida no lo restaura.

La decisión usa el cierre confirmado de la barra etiquetada `t`; el target se
ejecuta en la barra siguiente, con lag exacto 1 y sin same-bar. Las etiquetas
de decisión para entradas son 00:00–19:30 UTC, que producen ejecuciones
00:15–19:45 UTC. Salidas siempre pueden decidirse. Señales bloqueadas no se
difieren.

## B5-C03-REQ-003 — Holding y cierre diario

Tras 16 barras ejecutadas se pide flat y la siguiente barra lo ejecuta. Holding
`>24` es invalidez técnica. La barra 23:45 ejecuta y solicita flat; el día
siguiente inicia flat y overnight debe ser cero. Exposición exclusiva
`{-1,0,1}`, tamaño normalizado 1 y turnover máximo ordinario 2 por símbolo/día.

## B5-C03-REQ-004 — Motor y costos

La estrategia solo produce targets. `b34.backtester` es la única autoridad de
mark-to-market, equity multiplicativa, funding, turnover, fee y slippage. Fee
taker por lado 0.0005. Slippage por lado BASE BTC/ETH 1/2 bps, ADVERSE 3/5 y
STRESS 8/12. Señales, targets y exposiciones son idénticos entre escenarios;
solo cambia slippage. BTC y sus tres escenarios terminan antes de ETH.

## B5-C03-REQ-005 — Pantalla TRAIN predefinida

Precedencia: `TECHNICALLY_INVALID` → `TRAIN_INSUFFICIENT_ACTIVITY` →
`TRAIN_SCREEN_PASS` → `TRAIN_SCREEN_FAIL`. BTC pasa solo con cero infracciones,
≥10 entradas, ≥5 días activos, neto BASE >0, neto ADVERSE >0, MaxDD BASE <0.06
y overnight 0. STRESS es diagnóstico y ETH no decide. PASS no abre VALIDATION.

La invalidez se deriva desde signals y ledgers y cubre causalidad, días/niveles,
lag, exposición, flips/reversals, más de una entrada o reentrada diaria, reloj,
turnover, holding, forced-flat, overnight, divergencia de escenarios/fingerprint,
retuning y cualquier consumo VALIDATION/TEST.

## B5-C03-REQ-006 — Artefactos y exact-once

El paquete local usa candidato/fingerprint y contiene exactamente 17 artefactos:
snapshot, referencia de fuente, pantalla, dos signals, seis ledgers y seis
summaries, más manifest no autorreferente publicado último. Manifest y summaries
registran `execution_commit_sha`. Paths relativos seguros, hashes/tamaños,
escritura atómica y no-overwrite son obligatorios. El verificador recalcula
niveles, señales, métricas y pantalla desde signals/ledgers, concilia
`mark_close` con B34 TRAIN y exige contrato=manifest=filesystem.

El freeze pre-run usó `CANDIDATE_RUN_STATE = "AUTHORIZED_ONCE"` para permitir
una sola corrida. El manifest `COMPLETE` ya fue publicado y el estado vigente
es `CONSUMED`: la corrida queda cerrada permanentemente antes de B34 o
filesystem, independientemente de output root, unidad, equipo, directorio o
ausencia de artefactos. Solo `verify_candidate_manifest` permanece operativo
read-only y no consume datos ni slots.

## Trazabilidad

| Requisito | Decisión/evidencia | Prueba directa |
|---|---|---|
| B5-C03-REQ-001 | acto USER C03 + manifest B34 | `PreviousUtcDayLevelTests` |
| B5-C03-REQ-002 | reglas USER congeladas | `SignalTimingAndActivityTests` |
| B5-C03-REQ-003 | reloj/holding USER | `SignalTimingAndActivityTests` y regresiones técnicas |
| B5-C03-REQ-004 | B34 + costos USER | `CostsScenariosAndScreenTests` |
| B5-C03-REQ-005 | pantalla USER previa | tests de los cuatro estados y precedencia |
| B5-C03-REQ-006 | política local + exact-once | `BundleAndCliTests` |

La evidencia de la corrida única se registra en
[`../gates/b5/evidence/B5_C03_TRAIN_RESULT_2026-07-19.md`](../gates/b5/evidence/B5_C03_TRAIN_RESULT_2026-07-19.md).
