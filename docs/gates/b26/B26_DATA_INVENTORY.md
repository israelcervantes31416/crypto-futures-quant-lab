# B26 — inventario de datos ortogonales

**Estado:** ACTIVE_CANONICAL
**Canónico para:** cobertura, procedencia, causalidad, huecos y almacenamiento
de datos B26
**Autoridad:** journals/hash inventory B26 y archivos públicos oficiales
Binance
**Última revisión:** 2026-07-28
**Sustituye:** limitación B25 «feeds ENHANCED ausentes» para lo aquí observado
**No contiene:** autorización de trading ni datos sintéticos

Fuentes oficiales: [Binance Public Data](https://github.com/binance/binance-public-data)
y `https://data.binance.vision/data`. Sólo GET público; 0 credenciales.

## CORE MULTIYEAR

| Feed | Cobertura observada | Granularidad / publicación | Símbolos | Calidad |
|---|---|---|---:|---|
| Panel B24: OHLCV, aggTrades agregados, mark, index, premium, funding | WARMUP 2019-09–12; TRAIN 2020–2024 | 15 min / cierre confirmado | 40 | dataset congelado y hash-verificado |
| Futures UM `metrics` BTC | 2020-09-01–2024-12-31 | snapshots 5 min normalizados causalmente a 15 min | 1 | 151 826 filas; duplicados explícitos |
| Futures UM `metrics` restantes | principalmente 2021-12-01–2024-12-31 | 5 min→15 min | ADA, AVAX, BCH, BNB, DOGE, DOT, ETH, LINK, LTC, SOL, XRP | 108 147–108 151 filas por stream |

Campos: OI, OI value, top-account long/short, top-position long/short,
global-account ratio y taker long/short volume ratio. Un campo oficial vacío se
conserva como `null`; no se imputa.

## ENHANCED HISTORICAL

| Feed | Cobertura | Símbolos | Uso |
|---|---|---:|---|
| Option `BVOLIndex` | 2023-06-20–2024-12-31 | BTC, ETH | OHLC de eventos por 15 min; experto sólo dentro de dominio |

BTC BVOL contiene 53 368 barras y ETH 53 366. La disponibilidad parcial impide
que el experto reciba peso antes de 2023.

## REALTIME SHADOW

Colector público activo para BTC/ETH/SOL/BNB:

- WebSocket `aggTrade`, `bookTicker`, `depth20@100ms`, `forceOrder`,
  `markPrice@1s`;
- GET público de `openInterest` y `premiumIndex`;
- timestamp de exchange/recepción, latencia, deduplicación, secuencias,
  disconnects y gaps;
- segmentos gzip rotados, SHA-256, manifest append-only y parciales preservados
  para recuperación;
- `credentials_used=false`, `authenticated_endpoints=false`,
  `order_transmission=false`.

Los gaps de profundidad observados tras reconexión quedan en `gaps.jsonl`; no
se ocultan. Esto es colección de datos, no shadow trading.

## Conteos y huecos

- 20 118 claves solicitadas; 15 092 ZIP oficiales verificados por checksum y
  5 026 claves 404 preservadas como ausencias.
- 649 728 885 bytes raw; 14 streams normalizados; 1 448 215 filas.
- 0 observaciones sintéticas; 0 splits sellados abiertos.
- Duplicados de timestamp colapsados por última observación publicada: BTC
  metrics 75 257; otros streams 0–3. El conteo se conserva en el inventario.

## No adquiridos o no promocionables

- `bookTicker` histórico: archivo oficial parcial desde 2023-05, no adquirido
  por volumen/cobertura insuficiente para el contrato multianual.
- `aggTrades` mensual adicional: disponible pero muy voluminoso; el panel B24
  ya aporta order flow agregado y B26 no abrió otra campaña masiva.
- liquidaciones históricas: no se encontró cobertura oficial continua en el
  prefijo inspeccionado; se acumulan sólo realtime.
- spot-perp cross-exchange, term structure completa y on-chain: no se adquirió
  una historia con semántica de publicación intradía verificable.
- profundidad/cola/fill maker: sólo desde el colector; no se presenta como
  historia observada ni se usa para promoción.
