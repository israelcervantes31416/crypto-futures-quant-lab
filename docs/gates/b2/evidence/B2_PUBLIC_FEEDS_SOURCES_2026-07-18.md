# Fuentes oficiales B2.3 — feeds públicos de microestructura (Binance USDⓈ-M)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** endpoints/fuentes oficiales verificados para la adquisición B2.3
**Autoridad:** documentación oficial Binance USDⓈ-M; autorización USER del archivo oficial 2026-07-18
**Última revisión:** 2026-07-18
**Sustituye:** ninguno
**No contiene:** credenciales, endpoints autenticados, señales ni instrucciones de trading

**Fecha de consulta:** 2026-07-18. Solo documentación **oficial** de Binance
(`developers.binance.com`) y el archivo público oficial `data.binance.vision`
(repo oficial `github.com/binance/binance-public-data`). Sin blogs, Stack
Overflow ni SDKs/repos de terceros. Todos los endpoints REST son **seguridad
NONE** (públicos, sin clave API, sin firma).

## mark price klines

- **Endpoint:** `GET /fapi/v1/markPriceKlines` · **Seguridad:** NONE
- **Parámetros:** `symbol`, `interval` (B2.3 usa `1m`), `startTime`, `endTime`, `limit` (default 500; **máx 1500**)
- **Peso (IP):** por `limit` — [1,100):1, [100,500):2, [500,1000]:5, >1000:10
- **Respuesta:** array de arrays de 12 — `[openTime, open, high, low, close, ignore, closeTime, ignore, ignore, ignore, ignore, ignore]`; timestamps epoch **ms UTC**, orden ascendente
- **Campos usados:** `openTime`(0) y `closeTime`(6) para continuidad; resto raw
- **Fuente:** <https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Mark-Price-Kline-Candlestick-Data>

## index price klines

- **Endpoint:** `GET /fapi/v1/indexPriceKlines` · **Seguridad:** NONE
- **Parámetro clave:** usa **`pair`** (no `symbol`); además `interval`, `startTime`, `endTime`, `limit` (default 500; **máx 1500**)
- **Peso (IP):** idéntico a mark klines
- **Respuesta:** array de 12, misma forma; ms UTC ascendente
- **Fuente:** <https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Index-Price-Kline-Candlestick-Data>

## funding rate history

- **Endpoint:** `GET /fapi/v1/fundingRate` · **Seguridad:** NONE
- **Parámetros:** `symbol`, `startTime`/`endTime` **inclusivos**, `limit` (default 100; **máx 1000**); sin tiempos → 200 recientes
- **Peso:** comparte el límite 500/5min/IP con `/fapi/v1/fundingInfo`
- **Respuesta:** orden **ascendente**; `{symbol, fundingRate, fundingTime, markPrice}`
- **Cadencia:** NO se asume 8h fija; se registran los intervalos observados
- **Fuente:** <https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History>

## L1 book ticker (snapshot)

- **Endpoint:** `GET /fapi/v1/ticker/bookTicker` · **Seguridad:** NONE · **Peso:** 1 con `symbol`
- **Respuesta:** `{symbol, bidPrice, bidQty, askPrice, askQty, time, lastUpdateId}`
- **Alcance B2.3:** una única observación REST por símbolo (el stream continuo L1 es B2.4)
- **Fuente:** <https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Symbol-Order-Book-Ticker>

## premium index / mark-index-funding actual (snapshot)

- **Endpoint:** `GET /fapi/v1/premiumIndex` · **Seguridad:** NONE · **Peso:** 1 con `symbol`
- **Respuesta:** `{symbol, markPrice, indexPrice, estimatedSettlePrice, lastFundingRate, interestRate, nextFundingTime, time}`
- **Fuente:** <https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Mark-Price>

## aggTrades históricos (archivo oficial)

- **Limitación decisiva del REST:** `GET /fapi/v1/aggTrades` es público (NONE, limit máx 1000, peso 20, rango `<1h`) pero **"support querying futures trade histories that are not older than 24 hours"**. La ventana fija `[2026-07-17T00:00Z, 2026-07-18T00:00Z)` ya excede esas 24h en esta sesión, por lo que el REST **no** puede servirla (verificado el 2026-07-18T22:46Z).
  Fuente: <https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Compressed-Aggregate-Trades-List>
- **Sustituto oficial autorizado (acto USER 2026-07-18):** archivo público oficial de Binance `data.binance.vision` (no third-party, sin credenciales).
  - **Ruta:** `data/futures/um/daily/aggTrades/<SYMBOL>/<SYMBOL>-aggTrades-2026-07-17.zip`
  - **Integridad:** cada `.zip` tiene un `.CHECKSUM` (SHA-256 hex + nombre) que se verifica antes de aceptar.
  - **CSV:** columnas `Aggregate tradeId, Price, Quantity, First tradeId, Last tradeId, Timestamp, Was the buyer the maker`.
  - **NO VERIFICADO en doc oficial:** presencia de fila de header y unidad exacta del `Timestamp` de futuros en 2026 (SPOT pasó a microsegundos desde 2025-01-01; futuros no explicitado). Se resuelven por **autodetección determinista** (header = primer campo no entero; unidad = magnitud, normalizada a ms) y **validación fail-closed dentro de la ventana**; nunca por memoria.
  - **Fuente:** <https://github.com/binance/binance-public-data>

## Alcance y prohibiciones

Solo lectura pública. B2.3 no produce histórico L1 continuo (eso es B2.4 por
WebSocket). No se autoriza clave API, endpoints autenticados, órdenes, testnet,
shadow, live, dinero real, señales, indicadores, features, labels, retornos,
backtests ni ejecución.
