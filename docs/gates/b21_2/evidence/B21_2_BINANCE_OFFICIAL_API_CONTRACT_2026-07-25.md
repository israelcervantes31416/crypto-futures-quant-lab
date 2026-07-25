# B21.2 — contrato Binance USDⓈ-M Futures vigente

Consulta realizada el 2026-07-25 únicamente contra documentación oficial de
Binance Developer.

## Entornos

- REST público: `https://fapi.binance.com`.
- REST Demo/Testnet: `https://demo-fapi.binance.com`.
- WebSocket Demo/Testnet: `wss://demo-fstream.binance.com`.

Fuente: [General Info](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/general-info).

## Órdenes condicionales

TP, SL y trailing de USDⓈ-M usan Algo Service:

- `POST /fapi/v1/algoOrder`;
- `GET /fapi/v1/algoOrder`;
- `DELETE /fapi/v1/algoOrder`;
- `GET /fapi/v1/openAlgoOrders`;
- `GET /fapi/v1/allAlgoOrders`;
- `DELETE /fapi/v1/algoOpenOrders`.

Los tipos `STOP_MARKET`, `TAKE_PROFIT_MARKET`, `STOP`, `TAKE_PROFIT` y
`TRAILING_STOP_MARKET` no se envían por el endpoint normal. `-4120
STOP_ORDER_SWITCH_ALGO` significa incumplimiento del contrato y no un retry
ordinario.

La solicitud `POST /fapi/v1/algoOrder` denomina `type` al tipo condicional;
las respuestas REST lo denominan `orderType`. B21.2 conserva deliberadamente
esa asimetría y usa `algoType=CONDITIONAL`, `clientAlgoId`, `triggerPrice` y
`reduceOnly=true`.

Fuentes:
[Trade REST API](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade#new-algo-order),
[Change Log](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/change-log) y
[Error Codes](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/error-code).

## Frescura pública de mark price

El contrato REST oficial expone `GET /fapi/v1/premiumIndex`; `symbol` es
opcional, la respuesta sin símbolo es la variante array y consume peso IP 10.
B21.2 mantiene la suscripción WebSocket `markPrice`, pero además refresca cada
30 segundos, en una sola solicitud pública, `markPrice`, `indexPrice` y
`lastFundingRate` para el universo congelado. Cada valor conserva fuente y
timestamp por símbolo. Esta ruta fail-closed evita que una interrupción del
stream `markPrice` convierta un book activo en una señal con mark rezagado.

Fuente: [Market Data — Mark Price](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data#mark-price).

## User Data Stream

El listen key dura 60 minutos, se renueva con `PUT`, se recrea después de
`-1125`, y una conexión WebSocket dura como máximo 24 horas. El stream
autenticado procesa `ORDER_TRADE_UPDATE`, `ACCOUNT_UPDATE`, `ALGO_UPDATE`,
`ACCOUNT_CONFIG_UPDATE` y `listenKeyExpired`. La reconciliación REST sigue a
cada reconnect.

En `ALGO_UPDATE`, el objeto está bajo `o`; sus identificadores compactos son
`caid` (client Algo ID) y `aid` (Algo ID), el estado es `X`, el tipo de orden
es `o`, el ID de la orden normal posterior al trigger es `ai` y el motivo de
rechazo es `rm`.

Fuente: [User Data Streams](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/user-data-streams).

## Estado de ejecución ambiguo

Un HTTP 503 con el mensaje de estado desconocido no es un fallo confirmado:
la orden pudo ejecutarse. B21.2 consulta primero el stream, el ID de orden, la
posición y ambos libros de órdenes; nunca reenvía ciegamente.

Fuente: [General Info — 503 handling](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/general-info).
