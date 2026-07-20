# Contrato congelado B5-C04 — reversión al VWAP acumulado UTC 15m

**Estado:** ACTIVE_CANONICAL
**Canónico para:** reglas, pantalla TRAIN y consumo exact-once del candidato B5-C04
**Autoridad:** acto humano USER de congelación B5-C04 del 2026-07-20
**Última revisión:** 2026-07-20
**Sustituye:** ninguno; C01, C02 y C03 permanecen intactos y consumidos
**No contiene:** VALIDATION, TEST, búsqueda, retuning ni autorización operativa

## Alcance e identidad

`B5-C04-MR15-CUMVWAP20` (`UTC_CUMULATIVE_VWAP_REVERSION_COST20_15M`) es el
candidato 4/6 y el primer slot de la familia nueva `VWAP_MEAN_REVERSION` (1/2).
Este acto USER introduce la familia sin reciclar C01–C03 ni ampliar el
presupuesto total. BTCUSDT es discovery; ETHUSDT se ejecuta después como
`LOCKED_FROM_BTC`, con reglas, fingerprint y pantalla congelados, sin retuning
ni derecho a descarte. Una corrida que publique manifest `COMPLETE` consume
C04 4/6 y VWAP_MEAN_REVERSION 1/2 ante PASS, FAIL o actividad insuficiente.

Fuera de alcance: parámetros alternativos, otros umbrales, ventanas móviles,
selección de dirección, optimización, VALIDATION, TEST, Track A, testnet,
shadow, live, órdenes, trading o dinero real.

## B5-C04-REQ-001 — Fuente y variables

La única fuente es el B34 180d `b34_analytic_d2c50179e5ff5fcf61fa`, manifest
SHA-256 `2d4d2f4fe12557b24e829bbc333a70042e04cd14adcf5ed0baa9d44c8b51d52c`,
verificado integralmente por `b34.extension_180d.verify` antes de consumir.
Solo se consumen económicamente 16,128 barras TRAIN por símbolo (168 días UTC)
en `[2026-01-19, 2026-07-06)`; VALIDATION/TEST (576+576 por símbolo) se
verifican estructuralmente y siguen sellados, sin uso como datos, warmup,
diagnóstico ni verificación económica.

Variables de señal exactas: `bar_open_ms`, `close`, `volume`, `quote_volume`.
P&L, equity, funding, fees y slippage son autoridad exclusiva de
`b34.backtester` sobre mark price.

## B5-C04-REQ-002 — Fórmula causal VWAP

Para cada día UTC los acumulados se reinician a las 00:00. Para la barra
confirmada `t`: `cumulative_volume_t` y `cumulative_quote_volume_t` suman
desde 00:00 hasta `t` inclusive; `vwap_t = cumulative_quote_volume_t /
cumulative_volume_t`; `deviation_t = close_t / vwap_t - 1`. Todo en Decimal.
Volume, quote_volume, VWAP y precios deben ser finitos y positivos; cualquier
denominador no positivo o valor inválido falla cerrado. No se cruzan días ni
se usan barras futuras; la barra `t` se incluye porque su cierre está
confirmado y la ejecución ocurre en `t+1`.

## B5-C04-REQ-003 — Umbral, entradas y actividad

`H = 0.0020` exacto, común para BTC y ETH; justificación congelada: round trip
ADVERSE de ETH = 2 × (fee 0.0005 + slippage 0.0005) = 0.0020. H no se cambia
después de observar resultados.

Warmup: al menos cuatro barras completas del día UTC y `deviation_(t-1)`
disponible. Estando flat y con derecho diario disponible, LONG entra con
`deviation_(t-1) >= -H` y `deviation_t < -H`; SHORT con `deviation_(t-1) <= H`
y `deviation_t > H`. La igualdad actual con ±H no entra. Solo el primer cruce
ejecutado del día consume el derecho diario; máximo una entrada nueva por
símbolo y día UTC; una salida no restaura el derecho. No reentry, no reversal,
no pyramiding, no addons; las señales bloqueadas no se difieren.

Reloj: primera decisión de entrada 00:45 UTC (primera ejecución 01:00);
última decisión 19:30 UTC (última ejecución 19:45). Las salidas pueden
decidirse fuera de esa ventana.

## B5-C04-REQ-004 — Salidas, holding y cierre diario

LONG solicita flat con `deviation_t >= 0`; SHORT con `deviation_t <= 0`. Time
stop: tras 16 barras ejecutadas solicita flat para la barra siguiente. Holding
`>24` barras es invalidez técnica. Forced flat en la barra 23:45 UTC; overnight
cero. Exposición exclusiva `{-1, 0, 1}`, tamaño normalizado 1, lag exacto 1
barra sin same-bar y turnover máximo ordinario 2 por símbolo/día.

## B5-C04-REQ-005 — Motor y costos

La estrategia solo produce targets. `b34.backtester` con el config 180d es la
única autoridad de mark-to-market, equity multiplicativa, funding, turnover,
fee y slippage. Fee taker por lado 0.0005. Slippage por lado BASE BTC/ETH 1/2
bps, ADVERSE 3/5 y STRESS 8/12. Maker, rebate, BNB y VIP false. Funding
separado y real. Señales, targets y exposiciones son idénticos entre
escenarios; solo cambia slippage. BTC y sus tres escenarios terminan antes de
ETH.

## B5-C04-REQ-006 — Pantalla TRAIN predefinida

Precedencia: `TECHNICALLY_INVALID` → `TRAIN_INSUFFICIENT_ACTIVITY` →
`TRAIN_SCREEN_PASS` → `TRAIN_SCREEN_FAIL`. Actividad insuficiente si BTC tiene
menos de 30 entradas o menos de 30 días activos. BTC pasa únicamente con cero
infracciones, entradas entre 30 y 60 inclusive, ≥30 días activos, turnover
≤120, neto BASE >0, neto ADVERSE >0, MaxDD BASE <0.06 y overnight 0, con
VALIDATION/TEST no consumidos. Más de 60 entradas o turnover >120 clasifican
`TRAIN_SCREEN_FAIL`, no invalidez técnica. STRESS es diagnóstico; ETH es
replicación locked y no decide; PASS no abre VALIDATION.

La invalidez se deriva desde signals y ledgers y cubre causalidad, VWAP
recomputado, cruces de entrada, lag, exposición, flips/reversals, más de una
entrada o reentrada diaria, reloj, turnover, holding, forced-flat, overnight,
divergencia de escenarios/fingerprint, retuning y cualquier consumo
VALIDATION/TEST.

## B5-C04-REQ-007 — Artefactos y exact-once

El paquete local usa candidato/fingerprint y contiene exactamente 17
artefactos: snapshot, referencia de fuente, pantalla, dos signals, seis
ledgers y seis summaries, más manifest no autorreferente publicado último.
Manifest y summaries registran `execution_commit_sha`. Paths relativos
seguros, hashes/tamaños, escritura atómica y no-overwrite son obligatorios. El
verificador recalcula VWAP, señales, métricas y pantalla desde
signals/ledgers, concilia `close`/`volume`/`quote_volume` con el B34 180d
TRAIN verificado y exige contrato=manifest=filesystem, candidate slot 4/6,
VWAP_MEAN_REVERSION slot 1/2 y VALIDATION/TEST false.

El freeze pre-run usa `CANDIDATE_RUN_STATE = "AUTHORIZED_ONCE"` para permitir
una sola corrida. Tras publicar el manifest `COMPLETE`, el estado pasa a
`CONSUMED`: la corrida queda cerrada permanentemente antes de verificar B34,
resolver output root, leer filesystem, escribir evidencia o crear directorios,
independientemente de output root, unidad, equipo, directorio o ausencia de
artefactos. Solo `verify_candidate_manifest` permanece operativo read-only y
no consume datos ni slots.

## Trazabilidad

| Requisito | Decisión/evidencia | Prueba directa |
|---|---|---|
| B5-C04-REQ-001 | acto USER C04 + manifest B34 180d | `ConfigAndIdentityTests` |
| B5-C04-REQ-002 | fórmula VWAP USER congelada | `VwapFormulaTests` |
| B5-C04-REQ-003 | umbral/reloj USER congelados | `SignalTimingAndActivityTests` |
| B5-C04-REQ-004 | salidas/holding USER | `SignalTimingAndActivityTests` y regresiones técnicas |
| B5-C04-REQ-005 | B34 + costos USER | `CostsScenariosAndScreenTests` |
| B5-C04-REQ-006 | pantalla USER previa | tests de los cuatro estados y precedencia |
| B5-C04-REQ-007 | política local + exact-once | `BundleAndCliTests` |

La evidencia de la corrida única se registra en
[`../gates/b5/evidence/B5_C04_TRAIN_RESULT_2026-07-20.md`](../gates/b5/evidence/B5_C04_TRAIN_RESULT_2026-07-20.md).
