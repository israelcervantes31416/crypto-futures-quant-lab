# Contrato de datos intradía B2 (Track B)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** contrato de adquisición de datos públicos B2 (rebanada B2.1 REST) de Binance USDⓈ-M
**Autoridad:** apertura B2 USER 2026-07-18; `INTRADAY_B1_SPEC.md`; fuentes oficiales verificadas
**Última revisión:** 2026-07-18
**Sustituye:** ninguno
**No contiene:** señales, indicadores, retornos, labels, P&L, credenciales ni datos normalizados

Espejo legible por máquina: [`../../configs/track_b/b2_data_v1.0.json`](../../configs/track_b/b2_data_v1.0.json),
validado por [`../../schemas/track_b_b2_data.schema.json`](../../schemas/track_b_b2_data.schema.json).
Fuentes oficiales verificadas: [`../gates/b2/evidence/B2_PUBLIC_REST_SOURCES_2026-07-18.md`](../gates/b2/evidence/B2_PUBLIC_REST_SOURCES_2026-07-18.md).
Política de almacenamiento local: [`../core/LOCAL_DATA_AND_ARTIFACT_POLICY.md`](../core/LOCAL_DATA_AND_ARTIFACT_POLICY.md).

## Alcance y no-alcance

- **HECHO.** Fuente: **Binance USDⓈ-M Futures** (`fapi.binance.com`), solo
  endpoints **públicos** y **read-only**; sin clave API, sin cabeceras de
  autenticación, sin órdenes, posiciones ni retiros.
- **DECISIÓN.** Universo B2.1: **BTCUSDT** como símbolo de *discovery* y
  **ETHUSDT** como *replication* (réplica locked, sin selección independiente),
  validados contra `exchangeInfo` oficial antes de solicitar velas.
- **DECISIÓN.** Resolución base **1m**. Otras resoluciones y su construcción
  causal (15m primaria, 5m challenger) son trabajo posterior; 1m no es
  frecuencia de señal.
- **LIMITACIÓN.** Este contrato **no** introduce señales, indicadores, retornos,
  labels ni P&L. Solo adquisición y preservación de datos crudos.

## Tiempo y semántica de barras

- **HECHO.** Todos los timestamps son **UTC** expresados como **enteros Unix en
  milisegundos** (`int64`). UTC es el único reloj; cualquier zona local es
  display.
- **DECISIÓN.** Se distinguen tres tiempos: **exchange/event time** (el que
  emite el venue: `serverTime`, `openTime`, `closeTime`), y **local receipt
  time** (UTC capturado inmediatamente tras recibir la respuesta). El receipt
  time nunca sustituye al event time como autoridad de mercado.
- **DECISIÓN.** Una barra ordinaria es **utilizable solo cuando está cerrada**:
  `closeTime < serverTime`. La ventana de klines se **deriva del server time**
  del exchange, no del reloj local del equipo, y **excluye la barra aún
  abierta**.
- **DECISIÓN.** Las barras se almacenan y verifican en **orden ascendente** por
  `openTime`, contiguas y alineadas a la retícula del intervalo.

## Integridad, deduplicación y almacenamiento

- **DECISIÓN.** Clave natural de deduplicación: `(venue, symbol, interval,
  openTime)` para klines; `(venue, endpoint, exchange_time)` para snapshots
  puntuales (server time, exchangeInfo).
- **DECISIÓN.** La **raw response se preserva sin transformación destructiva**
  (bytes exactos tal como se reciben). La normalización es una **capa futura y
  separada** que nunca reescribe el raw.
- **DECISIÓN.** **Escritura atómica** (archivo temporal + `fsync` + `replace`).
  La adquisición es **idempotente** por corrida y **no sobrescribe
  silenciosamente**: una corrida existente es un conflicto fail-closed.
- **DECISIÓN.** **SHA-256 sobre los bytes exactos almacenados** por artefacto.
- **DECISIÓN.** Cada corrida emite un **manifest de procedencia** con endpoint,
  parámetros, HTTP status, headers de peso de rate limit, exchange server time,
  receipt time, tamaño en bytes, número de registros, primer/último `openTime`,
  hashes y versiones de schema/config; con **rutas relativas** y **sin secretos,
  cabeceras sensibles ni rutas personales**.

## Manejo fail-closed

- **DECISIÓN.** Ante payload incompleto o incoherente (conteo inesperado, orden
  no ascendente, barra no cerrada, timestamps no alineados, JSON inválido,
  símbolo incompatible con `exchangeInfo`), la adquisición **falla y no
  almacena** resultado parcial.
- **DECISIÓN.** HTTP **418** detiene de inmediato; **429** respeta `Retry-After`
  sin reintento agresivo; **5xx** reintenta de forma acotada con backoff; otros
  **4xx** son fail-closed. Sin bucles infinitos ni concurrencia en B2.1.

## Estado de feeds B2

| Feed | Estado |
|---|---|
| server time (`/fapi/v1/time`) | **IMPLEMENTED_B2_1** |
| exchange info (`/fapi/v1/exchangeInfo`) | **IMPLEMENTED_B2_1** |
| klines 1m (`/fapi/v1/klines`) | **IMPLEMENTED_B2_1** |
| aggTrades | **PENDING** |
| best bid/ask L1 | **PENDING** |
| mark price | **PENDING** |
| index price | **PENDING** |
| funding | **PENDING** |
| WebSocket receipt stream | **PENDING** |
| L2 order book | **DEFERRED** bajo los triggers de `INTRADAY_B1_SPEC.md` |

## Progresión B2 (referencia, no autorización)

- **B2.1** REST foundation (este contrato).
- **B2.2** historical bars and continuity — **PENDING**.
- **B2.3** trades / L1 / mark / index / funding — **PENDING**.
- **B2.4** live public streams and quality closure — **PENDING**.

Backtests, señales, selección de estrategias, testnet, shadow, live y dinero
real **permanecen bloqueados**; este contrato no los autoriza.
