# B24 — fuentes públicas Binance para histórico multianual

**Fecha de verificación:** 2026-07-28
**Alcance:** datos públicos; cero credenciales y cero ejecución.

La fuente primaria es el repositorio oficial
[`binance/binance-public-data`](https://github.com/binance/binance-public-data/blob/master/README.md),
que documenta Data Vision, archivos diarios/mensuales, columnas de klines de
futuros USD-M y archivos `.CHECKSUM`. B24 usa exclusivamente
`https://data.binance.vision/data/futures/um/monthly/` para `klines`,
`markPriceKlines`, `indexPriceKlines`, `premiumIndexKlines` y `fundingRate`.

La referencia actual de filtros se obtiene por el endpoint público
[`GET /fapi/v1/exchangeInfo`](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data#exchange-information).
Esa fotografía no es históricamente causal y por ello no selecciona el universo
ni crea alpha; sólo queda inventariada como referencia de ejecución futura.

La documentación oficial también limita varios feeds ENHANCED: por ejemplo,
open-interest statistics expone historia reciente limitada. B24 no los exige
para la estrategia CORE y no presenta una reconstrucción sintética como dato
observado.

Cada ZIP aceptado coincide con el SHA-256 publicado por Binance. Un 404 se
registra como ausencia observada; no se rellena.
