# Contrato congelado B5.1-C02 — flow/price absorption 15m

**Estado:** ACTIVE_CANONICAL
**Canónico para:** hipótesis, features, entradas, cobertura, ejecución, costos, pantalla, artefactos y exact-once de B5.1-C02
**Autoridad:** mandato USER y freeze conjunto B5.1-C02/C03 del 2026-07-22
**Última revisión:** 2026-07-22
**Sustituye:** ninguno
**No contiene:** resultados, retuning, C03 implementado, VALIDATION, TEST ni autorización operativa

## B5.1-C02-REQ-001 — Identidad, presupuesto y adaptatividad

`B51-C02-FLOW-ABSORPTION` / `MICROSTRUCTURE_FLOW_PRICE_ABSORPTION_15M` es el
slot B5.1 2/3 y el único slot de `MICROSTRUCTURE_FLOW_ABSORPTION`. BTCUSDT es
discovery y ETHUSDT `LOCKED_PARAMETERS_FROM_BTC`; ETH no decide. B5.1 fue
formulada después de observar B5 y B51-C01, de modo que TRAIN no aporta
evidencia independiente. El freeze conjunto C02/C03 tiene SHA-256 canónico
`3178caf12e87576e0e43f4faa3e854f3143e85d128848134034c13d9b9c5827e`.

## B5.1-C02-REQ-002 — Fuentes y partición sellada

La ejecución/costos/funding usa exclusivamente B34
`b34_analytic_d2c50179e5ff5fcf61fa`, manifest
`2d4d2f4fe12557b24e829bbc333a70042e04cd14adcf5ed0baa9d44c8b51d52c`.
Microestructura usa aggTrades
`b2_aggtrades_180d_edc849c445b1de26`, manifest
`c9ca8c02ba7a5679cb4d774e6e7d41927fe33fdb70c7353a383d1a529b3db7bc`,
por `AGGTRADES_DATA_ROOT` o argumento CLI. Se verifican manifest COMPLETE y
hashes/tamaños declarados sin reprocesar ZIP. Solo se leen económicamente
16,128 barras por símbolo de TRAIN `[2026-01-19, 2026-07-06)`; VALIDATION y
TEST permanecen sin consumo.

## B5.1-C02-REQ-003 — Features causales congeladas

Se reutilizan literalmente de C06 los cálculos `flow_ratio`, `flow_z` y
`volume_z`: z-score contra las 96 barras completas anteriores, excluyendo `t`,
con `epsilon=std_floor=1e-12`. De B34 se calculan:

- `ret1_t = mark_close_t / mark_close_(t-1) - 1`;
- `close_location_t = (2*mark_close_t-mark_high_t-mark_low_t) /
  max(mark_high_t-mark_low_t, 1e-12)`.

Un cierre cerca del máximo se aproxima a +1 y uno cerca del mínimo a -1. Un
rango cero usa epsilon y permanece finito. C02 no usa `ret4`, indicadores
adicionales, parámetros estimados ni búsqueda de ventanas/umbrales.

## B5.1-C02-REQ-004 — Absorción y entradas

Con coverage de entrada OK, sin posición, sin entrada ejecutada previa ese día
UTC y cooldown cumplido:

- LONG (absorción de ventas): `flow_z <= -2.0`, `volume_z >= 1.0`, `ret1 >= 0`
  y `close_location >= 0`;
- SHORT (absorción de compras): `flow_z >= 2.0`, `volume_z >= 1.0`, `ret1 <= 0`
  y `close_location <= 0`.

Las comparaciones con cero son inclusivas. La señal es contraria al flujo
agresivo extremo. A diferencia de C01, C02 exige divergencia contemporánea
entre flujo agresivo y respuesta del precio; no invierte mecánicamente C01.

## B5.1-C02-REQ-005 — Cobertura

Se reutiliza literalmente la política C06/C51-C01: ventana `t-1,t`, gaps base y
quote `<=0.005`, denominadores positivos/finitos, dos barras limpias
consecutivas para entrada y `DATA_QUALITY_EXIT` si la cobertura se vuelve no
limpia con posición abierta. No se imputan, completan, mueven, dividen, eliminan
ni reasignan trades.

## B5.1-C02-REQ-006 — Ejecución y riesgo mecánico

Decisión al cierre de `t`, lag 1 y máximo una entrada **ejecutada** por símbolo
y día UTC. Holding máximo 4 barras ejecutadas. El cooldown comienza cuando la
exposición ejecutada vuelve a cero; se bloquean la barra de cierre y las 16
siguientes, y la primera elegible es cierre+17. Una posición por símbolo; sin
reentry mientras abre, reversal, piramidación, addons, stop, take-profit o
trailing. Forced-flat 23:45 UTC y overnight cero.

## B5.1-C02-REQ-007 — Costos y pantalla

Fee taker por lado 0.0005, funding real B34 y slippage BASE BTC/ETH 1/2 bps,
ADVERSE 3/5 y STRESS 8/12. La pantalla BTC requiere 20–80 entradas, >=20 días
activos, turnover <=160, netos BASE y ADVERSE >0, MaxDD BASE <0.06, overnight 0
y cero infracciones. STRESS es diagnóstico y ETH locked no decide.

## B5.1-C02-REQ-008 — Artefactos y observabilidad

El paquete contiene snapshot de config, referencia de fuentes, pantalla,
signals y coverage por símbolo, seis ledgers y seis summaries, más manifest
COMPLETE publicado al final. Signals registra `ret1`, `close_location`, señal
bruta, exposición solicitada/ejecutada, límites daily/cooldown, coverage y
motivo. Summaries registra señales LONG/SHORT, entradas LONG/SHORT, actividad,
bloqueos, exits, holding, exposición, turnover, bruto, costos, funding, neto,
equity, MaxDD, overnight e infracciones.

## B5.1-C02-REQ-009 — Exact-once y consumo

El runner inicia `AUTHORIZED_ONCE`, exige Git limpio y SHA completo, verifica
el hash del freeze conjunto, fail-closed schema/config y no-overwrite. Un
manifest COMPLETE consume C02 y deja B5.1 en 2/3 ante PASS, FAIL, actividad
insuficiente o resultado económico válido. Un defecto pre-run permite una sola
corrección focal sin cambiar hipótesis, fórmulas ni parámetros. No se repite por
resultado y no se ejecuta C03 automáticamente.

## B5.1-C02-REQ-010 — Fronteras

Un PASS no abre VALIDATION: requiere revisión y acto humano separado para OOS
estricto. FAIL o actividad insuficiente solo se registran. C03 permanece
congelado, no implementado y no ejecutado. TEST, testnet, shadow, live, órdenes,
trading y dinero real permanecen bloqueados.

## Trazabilidad

| Requisito | Autoridad/evidencia | Prueba focal |
|---|---|---|
| REQ-001/009 | freeze conjunto + acto USER | freeze hash/schema, no-overwrite, commit limpio |
| REQ-002/005 | manifests B34/aggTrades + núcleo C06 | manifest exacto, TRAIN-only, coverage/recovery/exit |
| REQ-003/004 | freeze conjunto | rolling causal, futuro, ret1, close_location, dirección/divergencia |
| REQ-006 | B34 + freeze conjunto | lag, holding 4, daily ejecutado, cooldown +17, forced-flat |
| REQ-007/008 | pantalla B5 + política de artefactos | escenarios/exposición, summaries, reproducibilidad |
| REQ-010 | acto USER | authorizations fail-closed y ausencia de C03 runner/resultados |

La evidencia PENDING/resultante vive en
[`../gates/b5/evidence/B5_1_C02_TRAIN_RESULT_2026-07-22.md`](../gates/b5/evidence/B5_1_C02_TRAIN_RESULT_2026-07-22.md).
