# Fuentes oficiales REST públicas B2.1 — Binance USDⓈ-M Futures

**Estado:** ACTIVE_CANONICAL
**Canónico para:** endpoints públicos oficiales verificados para la adquisición B2.1
**Autoridad:** documentación oficial de Binance USDⓈ-M Futures; apertura B2 USER 2026-07-18
**Última revisión:** 2026-07-18
**Sustituye:** ninguno
**No contiene:** credenciales, endpoints autenticados ni instrucciones de trading

**Fecha de consulta:** 2026-07-18. Solo se consultó documentación **oficial** de
Binance (portal `developers.binance.com`). No se usaron blogs, tutoriales,
Stack Overflow ni SDKs no oficiales. Los tres endpoints son de **seguridad
NONE** (públicos, sin clave API, sin firma).

## server time

- **Endpoint:** `GET /fapi/v1/time`
- **Seguridad:** NONE
- **Peso (IP):** 1
- **Parámetros:** ninguno
- **Respuesta:** objeto JSON `{"serverTime": <int64 ms>}`
- **Timestamps:** `serverTime` en epoch **milisegundos UTC**
- **Campos utilizados:** `serverTime` (autoridad de ventana de klines)
- **Fuente oficial:** <https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Check-Server-Time>

## exchange information

- **Endpoint:** `GET /fapi/v1/exchangeInfo`
- **Seguridad:** NONE
- **Peso (IP):** 1
- **Parámetros:** ninguno requerido para el uso B2.1
- **Respuesta:** objeto JSON con `serverTime`, `rateLimits`, `assets` y
  `symbols[]`
- **Orden de datos:** array `symbols`
- **Campos utilizados:** por cada símbolo `symbol`, `status` (se exige
  `TRADING`), `contractType` (se exige `PERPETUAL`), `baseAsset`, `quoteAsset`
  y `marginAsset` (ambos se exigen `USDT`); se ratifican BTCUSDT y ETHUSDT
  antes de pedir velas
- **Fuente oficial:** <https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Exchange-Information>

## klines / candlestick data

- **Endpoint:** `GET /fapi/v1/klines`
- **Seguridad:** NONE
- **Peso (IP):** basado en el parámetro `LIMIT`. B2.1 usa `limit=5`, por lo que
  el peso es el mínimo; B2.2 fija `limit=1000`. La tabla, el máximo oficial y
  la elección B2.2 están verificados en
  [`B2_HISTORY_SOURCES_2026-07-18.md`](B2_HISTORY_SOURCES_2026-07-18.md). Además el
  **peso real consumido se captura en vivo** desde los headers de respuesta
  (`x-mbx-used-weight-1m`) y se registra en el manifest, sin depender de cifras
  memorizadas.
- **Parámetros:** `symbol` (obligatorio), `interval` (obligatorio; B2.1 usa
  `1m`), `startTime` (ms), `endTime` (ms), `limit` (B2.1 lo fija en **5**). El
  máximo y la tabla de pesos no se fijaron en B2.1; B2.2 cierra expresamente
  esa limitación en su evidencia canónica enlazada.
- **Timestamps:** `openTime` y `closeTime` en epoch **milisegundos UTC**
- **Orden de datos:** array de arrays, **ascendente** por `openTime`
- **Campos del array (orden oficial verificado):** `[0] openTime`, `[1] open`,
  `[2] high`, `[3] low`, `[4] close`, `[5] volume`, `[6] closeTime`,
  `[7] quoteAssetVolume`, `[8] numberOfTrades`, `[9] takerBuyBaseAssetVolume`,
  `[10] takerBuyQuoteAssetVolume`, `[11] ignore`
- **Campos utilizados en B2.1:** `openTime` y `closeTime` para determinar barras
  **cerradas** (`closeTime < serverTime`) y validar orden/alineación; el resto
  del array se preserva como raw sin transformación destructiva
- **Fuente oficial:** <https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Kline-Candlestick-Data>

## Nota de método

`server time` y `exchange information` se verificaron extrayendo el detalle
directamente de las páginas oficiales el 2026-07-18. La evidencia B2.2 enlazada
completa la verificación focal de `klines`; el peso efectivo observado se sigue
registrando desde headers y no sustituye la tabla de peso documentada.

## Alcance de esta autorización de datos

Solo lectura pública. La única descarga histórica autorizada es la ventana fija
B2.2; `aggTrades`, best bid/ask L1, mark price, index price, funding y streams
WebSocket quedan **PENDING**; L2 queda **DEFERRED**. No se autoriza clave API,
endpoints autenticados, órdenes, testnet, shadow, live ni dinero real.
