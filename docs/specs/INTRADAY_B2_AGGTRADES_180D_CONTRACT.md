# Contrato B2.3b — Archivo público aggTrades 180d (Binance Data Vision)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** contrato del dataset histórico público de aggTrades USDⓈ-M (BTCUSDT/ETHUSDT) alineado a la ventana B34 de 180 días, con agregación canónica a un minuto y reconciliación contra el histórico 1m de B2
**Autoridad:** acto USER 2026-07-20 (incremento estructural B2.3b), `INTRADAY_B2_DATA_CONTRACT.md`, fuentes oficiales verificadas y la ventana B34 180d
**Última revisión:** 2026-07-20
**Sustituye:** la reconciliación exacta por minuto vs klines del freeze inicial (v1), reemplazada por el contrato dual v2 (ADR 2026-07-20); el feed REST `agg_trades` permanece DEFERRED
**No contiene:** señales, estrategia, backtest, métricas económicas, P&L, consumo OOS, credenciales ni endpoints privados

## Propósito

HECHO. B2.3b adquiere, verifica, agrega y registra un **dataset histórico
reanudable de aggTrades públicos** de Binance USDⓈ-M para `BTCUSDT` y `ETHUSDT`,
alineado exactamente con la ventana B34 de 180 días
`[2026-01-19T00:00:00Z, 2026-07-18T00:00:00Z)` (259,200 minutos por símbolo).
Es un incremento **exclusivamente estructural y de datos**: no consume slot B5,
no toca C01–C05, no abre VALIDATION/TEST y deja C06 disponible y no autorizado.

## Fuente oficial congelada

DECISIÓN. El histórico **no** usa el endpoint REST `aggTrades`. La única fuente
autoritativa es **Binance Data Vision**:

```
https://data.binance.vision/data/futures/um/
monthly/aggTrades/{SYMBOL}/{SYMBOL}-aggTrades-{YYYY-MM}.zip
daily/aggTrades/{SYMBOL}/{SYMBOL}-aggTrades-{YYYY-MM-DD}.zip
```

Cada ZIP se acompaña de su `.CHECKSUM` oficial (SHA-256). Inventario esperado:
6 mensuales (`2026-01`…`2026-06`) + 17 diarios (`2026-07-01`…`2026-07-17`) por
símbolo = **23 archivos por símbolo, 46 ZIP y 46 CHECKSUM en total**. Sin API
key, sin endpoints privados, sin WebSocket. Las filas de enero anteriores a
`2026-01-19` se verifican como parte del ZIP mensual pero se **excluyen** del
CSV canónico.

## Adquisición reanudable

Archivo temporal `.part`; renombrado atómico solo tras verificar el SHA-256
contra el `.CHECKSUM` oficial; reutilización únicamente de archivos cuyo hash
coincide; redescarga de parciales/corruptos; journal reanudable; máximo dos
descargas concurrentes; backoff acotado y determinista; sin extracción de rutas
inseguras; sin escribir fuera del output root. Un fallo de red previo al
manifest COMPLETE puede reanudarse; un mismatch de datos no se "repara"
cambiando el contrato.

## Precheck de disco y fuente

Antes de descargar se consulta Content-Length de los 46 ZIP y el espacio libre
del volumen de salida. Se exige `free >= 2.2 × comprimido + 5 GiB`. Si no hay
espacio suficiente no se descarga nada, se reporta el déficit exacto y se
detiene antes del commit de ejecución.

## Schema aggTrades (siete columnas)

`agg_trade_id, price, quantity, first_trade_id, last_trade_id, transact_time,
is_buyer_maker`. Se acepta CSV con el header oficial o sin header con exactamente
siete campos; cualquier otro schema se rechaza. Mapeo de lado:
`is_buyer_maker=false` → compra agresora (taker buy); `is_buyer_maker=true` →
venta agresora (taker sell). Validación por fila fail-closed: IDs enteros no
negativos; `first_trade_id <= last_trade_id`; `price`/`quantity` Decimal finitos
y `>0`; `transact_time` entero en ms; boolean exacto `true`/`false`;
`agg_trade_id` único y estrictamente creciente por símbolo; `transact_time` no
decreciente; sin duplicados; sin timestamps fuera del periodo del archivo. Los
gaps de ID se registran pero no implican corrupción.

## Agregación canónica a un minuto

Se construyen `microstructure/BTCUSDT_1m.csv` y `microstructure/ETHUSDT_1m.csv`
con 259,200 minutos por símbolo; cada minuto debe tener ≥1 aggTrade (minuto
vacío falla cerrado). Columnas exactas (25, en orden): `symbol, minute_open_ms,
first_event_ms, last_event_ms, first_agg_trade_id, last_agg_trade_id,
agg_event_count, constituent_trade_span_count, open, high, low, close, vwap,
total_base_qty, total_quote_qty, taker_buy_base_qty, taker_sell_base_qty,
taker_buy_quote_qty, taker_sell_quote_qty, signed_base_qty, signed_quote_qty,
quote_imbalance, side_switch_count, max_event_base_qty, max_event_quote_qty`.

Definiciones: `event_quote_qty = price × quantity`;
`total_quote_qty = Σ event_quote_qty`; `vwap = total_quote_qty / total_base_qty`;
`signed_base_qty = taker_buy_base_qty − taker_sell_base_qty`;
`signed_quote_qty = taker_buy_quote_qty − taker_sell_quote_qty`;
`quote_imbalance = signed_quote_qty / total_quote_qty`;
`constituent_trade_span_count = Σ (last_trade_id − first_trade_id + 1)`;
`side_switch_count` = número de cambios consecutivos de `is_buyer_maker` en el
minuto, ordenados por `transact_time` y `agg_trade_id`; `open`/`close` = precio
del primer/último evento. Cantidades, precios, notional, VWAP e imbalance usan
Decimal; `vwap` e `quote_imbalance` se cuantizan de forma determinista a 1e-12;
serialización canónica de punto fijo dependiente solo del valor.

**Identidades internas HARD (fail-closed, umbral 1e-8, no ampliable):** por
minuto se exige `taker_buy_base_qty + taker_sell_base_qty = total_base_qty`,
`taker_buy_quote_qty + taker_sell_quote_qty = total_quote_qty`,
`signed_* = taker_buy_* − taker_sell_*` y
`|vwap × total_base_qty − total_quote_qty| / total_quote_qty <= 1e-8`. Estas
identidades gobiernan el propio dataset y son independientes del cross-check
contra klines.

## Reconciliación contra B2/B34 — contrato DUAL (v2)

DECISIÓN (ver [ADR](../gates/b2/decisions/B2_AGGTRADES_RECONCILIATION_ADR_2026-07-20.md)).
Los aggTrades y los klines `/fapi/v1/klines` son productos oficiales que
bucketean distinto los trades de frontera de minuto; la reconciliación exacta
por minuto es empíricamente inalcanzable (diferencia de construcción, no
corrupción). El histórico 1m verificado (`b2_history_3906454b27a12bbacec8`) es
autoridad de cross-check, **no** autoridad del minuto.

- **HARD (bloqueante):** por día UTC completo y por toda la ventana,
  `total_base_qty` y `total_quote_qty` de aggTrades contra el `volume` y
  `quote_volume` del kline agregados, con
  `relative_error = |agg − kline| / max(1, |kline|)` y **tolerancia congelada
  `<= 1e-5`**. Un día o la ventana que la supere ⇒ estado `DATA_MISMATCH`, no
  publica manifest COMPLETE, no debilita tolerancias, registra ejemplos y se
  detiene. Los días de frontera inicial/final se registran por separado.
- **DIAGNÓSTICO (no bloqueante):** por minuto se registran mismatches de OHLC,
  base, quote y `trade_count`, el máximo error relativo por minuto y la
  conservación a 5m/15m/60m/diario, etiquetados como diferencia de construcción
  entre productos, **nunca** como corrección aplicada al dataset ni como gate de
  COMPLETE.

Los aggTrades no se mueven, dividen ni reasignan para imitar los klines. El
umbral interno `1e-8` gobierna solo las identidades internas del propio dataset
(ver validaciones) y **no** se amplía ni se reutiliza para el cross-check.

## Reportes, manifest y verifier

Se generan `source_inventory.json`, `quality_report.json` y
`reconciliation_report.json`. El `aggtrades_manifest.json` se escribe último, no
es autorreferente, declara `state=COMPLETE`, e incluye `execution_commit_sha`,
dataset ID determinista `b2_aggtrades_180d_<hash>` (derivado del config/schema
canónicos, inventario de checksums oficiales, ventana, símbolos y versión del
agregador), hashes/tamaños de todos los artefactos, referencias B2/B34 y las
banderas `economic_metrics_computed=false`, `candidate_executed=false`,
`c06_consumed=false`, `validation_consumed=false`, `test_consumed=false`. El
comando `verify` es read-only: sin red, reconstruye en streaming los dos CSV,
regenera los tres reportes, compara bytes canónicos, verifica los 46 ZIP contra
el SHA-256 oficial y todos los artefactos del manifest, y confirma las banderas
económicas en false.

## Salida (local, no versionada)

```
data/track_b/b2/aggtrades/
  archives/{BTCUSDT,ETHUSDT}/
  datasets/<dataset_id>/microstructure/*.csv + *.json + aggtrades_manifest.json
  journal/
```

LIMITACIÓN. No se afirma alpha ni rentabilidad; el dataset es infraestructura.
PENDIENTE. La adquisición real (FASE 2) es un paso reanudable separado; su
resultado se registra en la evidencia B2.3b.

## Artefactos canónicos

- Config: `configs/track_b/b2_aggtrades_180d_v1.0.json`.
- Schema: `schemas/track_b_b2_aggtrades_180d.schema.json`.
- Código: `b2data/aggtrades_archive.py` (+ subcomando `aggtrades` en `b2data/cli.py`).
- Pruebas: `tests/test_b2_aggtrades_archive.py`.
- Evidencia: `docs/gates/b2/evidence/B2_AGGTRADES_180D_2026-07-20.md`.
