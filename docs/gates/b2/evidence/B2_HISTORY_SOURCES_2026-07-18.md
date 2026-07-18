# Fuentes oficiales para histórico 1m B2.2 — Binance USDⓈ-M Futures

**Estado:** ACTIVE_CANONICAL
**Canónico para:** semántica y límites oficiales de klines históricos B2.2
**Autoridad:** documentación oficial Binance USDⓈ-M Futures y acto USER B2.2 2026-07-18
**Última revisión:** 2026-07-18
**Sustituye:** limitaciones no verificadas de la evidencia B2.1 para klines
**No contiene:** credenciales, endpoints autenticados, señales, retornos ni trading

**Fecha de consulta:** 2026-07-18. Se consultó únicamente el portal oficial
`developers.binance.com`; no se usaron blogs, Stack Overflow, repositorios de
terceros ni SDKs para implementar la adquisición.

## Kline/Candlestick Data

- **Fuente oficial:** <https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Kline-Candlestick-Data>
- **Método y ruta:** `GET /fapi/v1/klines`.
- **Seguridad:** `NONE`; datos públicos, sin API key ni firma.
- **Parámetros:** `symbol` e `interval` obligatorios; `startTime`, `endTime` y
  `limit` opcionales, todos los timestamps en epoch milisegundos.
- **Orden:** respuesta ascendente, barra más antigua primero.
- **Límite:** máximo documentado **1500**. B2.2 fija **1000** porque permanece
  en el tramo de peso 5 y evita el tramo de peso 10.

| `limit` solicitado | peso IP documentado |
|---:|---:|
| `[1, 100)` | 1 |
| `[100, 500)` | 2 |
| `[500, 1000]` | 5 |
| `> 1000` | 10 |

El peso documentado es el costo de la petición según `limit`; el peso observado
es el acumulado que Binance devuelve en headers `x-mbx-used-weight-*`. B2.2
registra solamente esos headers permitidos y conserva ambos conceptos separados.

### Peso observado en la corrida única B2.2

Para las páginas `limit=1000`, el peso documentado es 5. El header acumulado
`x-mbx-used-weight-1m` recorrió valores entre 5 y 300; sus incrementos fueron 5
salvo un incremento 6, coherente con que el header mide uso acumulado de IP y
puede incluir actividad externa a esta petición. Para las dos páginas finales
`limit=200`, el incremento observado fue 2, igual al tramo documentado. El
header no se interpreta como peso exclusivo de una llamada ni sustituye la
tabla oficial.

## Fronteras temporales y campos utilizados

La API acepta `startTime` y `endTime` en milisegundos y devuelve klines cuyos
`openTime` caen dentro de la consulta, en orden ascendente. El contrato local
es estrictamente `[start_ms, end_ms_exclusive)`: cada petición envía
`startTime=cursor` y `endTime=end_ms_exclusive-1`, por lo que nunca admite una
barra abierta exactamente en `end_ms_exclusive`. La continuidad local verifica
además que el primer `openTime` sea el cursor solicitado y que el siguiente
cursor sea `last_open_ms + 60000`.

Campos del array oficial preservado: `[0] openTime`, `[1] open`, `[2] high`,
`[3] low`, `[4] close`, `[5] volume`, `[6] closeTime`, `[7] quoteAssetVolume`,
`[8] numberOfTrades`, `[9] takerBuyBaseAssetVolume`,
`[10] takerBuyQuoteAssetVolume`, `[11] ignore`. B2.2 utiliza `openTime` y
`closeTime` para continuidad/cierre y conserva todos los bytes raw sin
transformación.

La semántica de exclusión es una regla local explícita y comprobada; no se
atribuye a Binance una notación de intervalo que la página oficial no formula
literalmente. No se permite rellenar gaps, cambiar de fuente ni deduplicar.
