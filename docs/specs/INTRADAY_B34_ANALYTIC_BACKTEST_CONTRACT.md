# Contrato B3/B4 mínimo — dataset analítico y backtester por barras

**Estado:** ACTIVE_CANONICAL
**Canónico para:** semántica causal, económica y de artefactos del incremento Track B B3/B4 mínimo
**Autoridad:** mandatos USER 2026-07-18, B1 y contratos B2
**Última revisión:** 2026-07-18
**Sustituye:** ninguna implementación B3/B4 previa
**No contiene:** estrategia candidata, selección, evaluación OOS, órdenes ni autorización de ejecución

## Alcance autorizado

El incremento implementa exclusivamente `B3-bar-data` y
`B4-minimal-backtester`: transforma los datasets locales B2.2/B2.3a en barras
causales de 15m y ejecuta los benchmarks de ingeniería `FLAT` y
`LONG_INTRADAY` sobre TRAIN. No declara B2 globalmente terminado ni B3/B4
completos para estrategias futuras. `aggTrades` B2.3b y WebSocket B2.4 siguen
diferidos y no bloquean una futura estrategia basada en barras.

Quedan fuera: estrategia, señales, búsqueda, optimización, ML, walk-forward,
selección, evaluación económica, consumo de VALIDATION/TEST, testnet, shadow,
órdenes, live, trading y dinero real.

## Autoridad y configuración cerrada

El acto USER del 2026-07-18 fija para Track B, sin herencia del Track A:

- fee taker conservador por lado `0.0005`, aplicado una sola vez como
  `abs(new_exposure-old_exposure) × 0.0005`;
- slippage residual B1, escenario base: BTCUSDT 1 bp y ETHUSDT 2 bps por lado;
- ventana `[2026-06-18T00:00:00Z, 2026-07-18T00:00:00Z)`;
- TRAIN `[2026-06-18, 2026-07-06)`, VALIDATION `[2026-07-06, 2026-07-12)` y
  TEST `[2026-07-12, 2026-07-18)`, siempre UTC;
- benchmarks económicos únicamente sobre TRAIN; VALIDATION y TEST permanecen
  etiquetados pero sellados.

La autoridad machine-readable única es
`../../configs/track_b/b34_backtester_v1.0.json`; su schema cerrado rechaza
overrides económicos, temporales, de fuentes o de autorizaciones.

## B34-REQ-001 — Verificación integral de entradas

Antes de agregar, el builder MUST ejecutar las verificaciones existentes de
`HistoryDatasetStore.verified_complete_manifest` y la cadena B2.3a
`verify_progress` → `quality_report` → `manifest_header` →
`verified_complete_manifest`. Ambas recalculan raw, hashes, tamaños,
procedencia, páginas, controles, reportes, manifests y conjuntos exactos de
archivos. Después se vuelven a comprobar IDs, símbolos, ventana y conteos
contra el config B34. Faltantes, extras, corrupción o incompatibilidad fallan
cerrado; B34 no repara ni reabre B2.

Fuentes únicas:

- `b2_history_cb1a4adb714db33995f5`: OHLCV transado 1m;
- `b2_public_feeds_3ac3e165b268e0c64988`: mark/index 1m y funding real.

## B34-REQ-002 — Agregación causal 15m

Cada barra exige exactamente 15 observaciones consecutivas y alineadas de
trade, mark e index. Open/close son primero/último; high/low son extremos;
volume, quote-volume y trade-count se suman. No se ordena, deduplica, rellena,
interpola ni forward-fillea. Cualquier gap, duplicado, extra, desorden o bloque
incompleto invalida la construcción.

`bar_close_ms=bar_open_ms+900000-1` y
`decision_time_ms=bar_open_ms+900000`. En la decisión solo existen datos con
timestamp estrictamente menor. `basis_close=mark_close/index_close-1`.

La salida exacta es 2,880 barras por símbolo y 5,760 totales, CSV estable por
símbolo, con `quality_report.json`, `split_manifest.json` y
`analytic_manifest.json`. El ID depende solo de IDs fuente, símbolos, ventana,
frecuencia, versiones de config/schema, agregación y splits. Todos los paths
son relativos, los hashes SHA-256 se recalculan, la escritura es atómica y no
se permite overwrite.

## B34-REQ-003 — Funding temporal y signo

Los eventos se asignan por `fundingTime` al intervalo
`[bar_open_ms, decision_time_ms)`, sin cadencia supuesta y admitiendo cero o
múltiples eventos. Se conservan timestamp, rate, suma y conteo. Un evento en
el borde derecho pertenece a la barra siguiente.

El cashflow usa la exposición abierta inmediatamente antes del evento. En un
evento exactamente en `bar_open_ms`, el funding precede al fill de esa misma
marca temporal y usa la exposición anterior. Funding positivo: long paga y
short recibe; funding negativo invierte los signos.

## B34-REQ-004 — Splits sellados

Las fronteras se calculan una sola vez, son cronológicas, sin shuffle ni
solapamiento y son idénticas para BTC/ETH. Conteos por símbolo: TRAIN 1,728,
VALIDATION 576, TEST 576. Totales: 3,456/1,152/1,152. Las pruebas pueden leer
estructura, continuidad y hashes de los tres; solo TRAIN puede entrar al
backtester o producir métricas. `out_of_sample_consumption_allowed=false`.

## B34-REQ-005 — Backtester mínimo

El target pertenece a `{-1,0,1}` y la decisión en `t` se ejecuta al open de la
barra siguiente; la posición previa permanece hasta el fill. Turnover es
`abs(new-old)`. Fee, slippage y funding son componentes separados:

```text
gross = executed_exposure × (mark_close / mark_open - 1)
fee = turnover × 0.0005
slippage = turnover × symbol_base_slippage_bps / 10000
funding_cashflow = -held_exposure × funding_rate
net = gross - fee - slippage + funding_cashflow
equity[t] = equity[t-1] × (1 + net)
```

No se cobra en barras sin cambio; un flip 1→-1 tiene turnover 2 y fee 0.0010,
sin recargo round-trip adicional. Equity inicia en 1, debe ser finita y
positiva. El motor fuerza flat en la barra 23:45 UTC, termina flat, registra
cero posiciones overnight y no admite exposición absoluta mayor a 1.

## B34-REQ-006 — Benchmarks y artefactos

`FLAT` solicita siempre 0 y debe producir bruto, fee, slippage, funding y neto
exactamente 0, equity 1. `LONG_INTRADAY` solicita long y sirve solo para probar
lag, mark P&L, fricciones, funding y cierre diario. No es candidato ni evidencia
de alpha. `ALTERNATING_SYNTHETIC` existe solo en fixtures offline.

El comando `benchmark` verifica primero todo el dataset analítico, filtra
exclusivamente TRAIN y escribe en `data/track_b/b34/benchmarks/` sin modificar
el dataset. Summary y manifest registran hashes, split consumido y que
VALIDATION/TEST no fueron consumidos.

## Trazabilidad y pruebas

| Requisito | Autoridad/evidencia | Prueba directa |
|---|---|---|
| B34-REQ-001 | stores/manifests B2 verificados | casos 1–2, 9–10, 17 |
| B34-REQ-002 | B2 + config B34 | casos 3–18, 19, 23–24 |
| B34-REQ-003 | acto USER + funding B2.3a | casos 26–33 y borde pre-fill |
| B34-REQ-004 | acto USER 60/20/20 | casos 12–13, 23–25, 52 |
| B34-REQ-005 | acto USER fee + B1 slippage/reloj | casos 20–22 y 34–50 |
| B34-REQ-006 | mandato B3/B4 mínimo | casos 34, 48–52 |

Evidencia de la clausura real única:
[`../gates/b34/evidence/B34_REAL_BUILD_2026-07-18.md`](../gates/b34/evidence/B34_REAL_BUILD_2026-07-18.md).
