# Contrato congelado B5-C01 — Donchian breakout 4×15m

**Estado:** ACTIVE_CANONICAL
**Canónico para:** reglas, pantalla TRAIN y límites de consumo del candidato B5-C01
**Autoridad:** acto humano USER de congelación B5-C01 del 2026-07-18
**Última revisión:** 2026-07-18
**Sustituye:** ninguna estrategia Track B previa
**No contiene:** VALIDATION, TEST, búsqueda, retuning ni autorización operativa

## Alcance e identidad

`B5-C01-MOM15-DONCHIAN4` es el candidato 1/6, familia
`MOMENTUM_BREAKOUT`, y consume el slot momentum 15m 1/2 cuando una corrida real
completa publique su manifest. BTCUSDT es discovery y se ejecuta primero;
ETHUSDT es `LOCKED_FROM_BTC`, con la misma huella, sin retuning. Un resultado
PASS, FAIL o insuficiente consume C01. Un defecto técnico anterior al manifest
COMPLETE no lo consume.

Fuera de alcance: cualquier parámetro alternativo, segunda estrategia,
optimización, búsqueda, normalización data-driven, aggTrades, WebSocket,
VALIDATION, TEST, Track A, testnet, shadow, live, órdenes, trading o dinero real.

## B5-C01-REQ-001 — Datos y causalidad

La única fuente es el dataset B34
`b34_analytic_e1f02dbe8cd0daf30c3c`, verificado integralmente contra el manifest
SHA-256 `b15b8fd8b2e2807d67e92faed1003ab37048fc4f7f4053789516fe95d6b10997`.
La verificación estructural comprueba que VALIDATION/TEST existen y siguen
sellados; solo las 1,728 barras TRAIN por símbolo entran a señales, estadísticas
o resultados. La señal decidida con la barra confirmada `t` se llena al open de
`t+1`; same-bar y datos futuros están prohibidos.

## B5-C01-REQ-002 — Canal y posiciones

`upper_t=max(high[t-4:t])` y `lower_t=min(low[t-4:t])`: la barra actual queda
excluida. `close>upper` pide long; `close<lower` pide short; ambos empates son
neutros. Exposición solo `-1/0/1`, una posición, sin pyramiding ni addons. Una
señal repetida mantiene la posición sin turnover. La señal opuesta es salida
estructural y puede revertir al open siguiente con turnover 2 y una entrada
nueva; si horario o límite diario la bloquean, solo cierra a flat.

El canal no se reinicia en medianoche y puede usar barras confirmadas del día
anterior. El warmup inicial exige cuatro barras TRAIN completas.

## B5-C01-REQ-003 — Reloj y límites fail-closed

Las nuevas entradas pueden ejecutarse entre 00:15 y 19:45 UTC inclusive, con
máximo cuatro por símbolo/día. Salidas siempre se permiten. Toda señal bloqueada
se registra y no se aplaza. A las 23:45 se fuerza flat y el día siguiente inicia
flat; overnight debe ser cero.

Tras 16 barras ejecutadas se solicita flat para el open siguiente. La cota
absoluta de 24 barras nunca puede superarse. Precedencia congelada: forced-flat
→ warmup → time stop → salida/reversal estructural → nueva entrada/mantenimiento.
Un time stop coincidente solicita flat, no una reversión.

## B5-C01-REQ-004 — Motor y costos

La estrategia solo produce targets causales. El motor `b34.backtester` es la
única autoridad de P&L: mark-to-market, equity multiplicativa, funding real,
turnover, fee y slippage. Fee fijo 0.0005 por lado sobre turnover; maker,
rebates, BNB y VIP son false. Fee, slippage y funding permanecen separados.

Slippage por lado (bps): BASE BTC/ETH 1/2, ADVERSE 3/5 y STRESS 8/12. Los tres
escenarios usan señales idénticas; BTC se completa antes de ETH y la huella del
config se vuelve a comprobar entre símbolos.

## B5-C01-REQ-005 — Pantalla TRAIN predefinida

BTC obtiene `TRAIN_SCREEN_PASS` solo con integridad causal, al menos 10
entradas, al menos 5 días activos, neto BASE >0, neto ADVERSE >0, MaxDD BASE
<0.06, overnight 0 y cero infracciones de horario/actividad/holding.
Menor actividad produce `TRAIN_INSUFFICIENT_ACTIVITY`; con actividad suficiente
pero fallo económico/riesgo produce `TRAIN_SCREEN_FAIL`; una infracción técnica
produce `TECHNICALLY_INVALID`. STRESS es diagnóstico y ETH no decide la
pantalla. Esto no es OOS.

La precedencia es `TECHNICALLY_INVALID` → `TRAIN_INSUFFICIENT_ACTIVITY` →
`TRAIN_SCREEN_PASS` → `TRAIN_SCREEN_FAIL`. Las infracciones se recalculan desde
signals y ledgers: causalidad/integridad, overnight, límite diario, ventana de
entrada, holding 16/24, dominio de exposición, fill same-bar, forced-flat,
retuning, igualdad de exposiciones por escenario, huella BTC/ETH y consumo de
VALIDATION/TEST. Ningún retorno económico puede desplazar una invalidez técnica.

## B5-C01-REQ-006 — Artefactos y exact-once

El directorio local ignorado usa candidato/fingerprint SHA-256 y publica config
snapshot, referencia fuente, dos señales CSV, seis ledgers, seis summaries,
pantalla y manifest. Todos los paths son relativos, las escrituras atómicas y
el overwrite está prohibido. El manifest aparece último, solo tras ambos
símbolos y tres escenarios, y marca los slots 1/6 y 1/2 consumidos.
El verificador exige exactamente 17 artefactos listados —tres estructurales,
dos señales, seis ledgers y seis summaries— más el manifest no autorreferente;
la igualdad entre contrato, manifest y filesystem es exacta, sin paths
duplicados, inseguros, faltantes, extras, temporales ni metadata incompatible.

## Trazabilidad

| Requisito | Decisión/evidencia | Prueba directa |
|---|---|---|
| B5-C01-REQ-001 | acto USER + manifest B34 | `ConfigAndIdentityTests`, `SignalCausalityTests` y guard TRAIN-only |
| B5-C01-REQ-002 | congelación C01 | `SignalCausalityTests` y huella BTC/ETH |
| B5-C01-REQ-003 | congelación C01 | `TimingAndActivityTests` y regresiones técnicas de reloj/holding |
| B5-C01-REQ-004 | B34 + costos USER | `CostAndScreenTests.test_36_*` a `test_42_*` |
| B5-C01-REQ-005 | pantalla USER previa | `CostAndScreenTests.test_43_*` a `test_48_*` y `TechnicalPrecedenceRegressionTests` |
| B5-C01-REQ-006 | política local + exact-once | `BoundariesArtifactsAndCliTests` y `BundleIntegrityRegressionTests` |

La evidencia real única se registra en
[`../gates/b5/evidence/B5_C01_TRAIN_RESULT_2026-07-18.md`](../gates/b5/evidence/B5_C01_TRAIN_RESULT_2026-07-18.md).
