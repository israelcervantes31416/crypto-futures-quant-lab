# Reporte de adquisición G3

**Estado:** ACTIVE_CANONICAL
**Canónico para:** inventario real adquirido: datasets, rangos, filas, snapshots y hashes
**Autoridad:** corrida `g3run-2026-07-15-376ec39840` y sus manifests locales
**Última revisión:** 2026-07-15
**No contiene:** series de precios ni datos de mercado redistribuibles

- **run_id:** `g3run-2026-07-15-376ec39840`  
- **data_cutoff_utc:** `2026-07-15T16:00:00.000Z` (1784131200000 ms)  
- **venue activo:** binance_usdm (fallback okx_swap: solo evidencia de mapping)  
- **config_hash:** `9569571c079a717ef5dc9ac4a9b7f1e6078d836e1a523374bd8ba44d84a293eb`  
- **git_head al iniciar:** `61e4c635ab814793be2bb0057ba670cca654f0af`  
- **logical_summary_hash:** ver `status --run g3run-2026-07-15-376ec39840`


## Inventario por dataset (raw snapshots)

| Venue | Dataset | Símbolo | Snapshots | Registros fuente | Bytes |
|---|---|---|---:|---:|---:|
| binance_usdm | exchange_info | ALL | 1 | 832 | 1,027,102 |
| binance_usdm | fee_page | ALL | 1 | 0 | 0 |
| binance_usdm | funding_settlement | BTCUSDT | 8 | 7501 | 725,846 |
| binance_usdm | funding_settlement | ETHUSDT | 8 | 7267 | 700,853 |
| binance_usdm | klines_1d | BTCUSDT | 79 | 2388 raw / 2387 elegibles | 163,978 |
| binance_usdm | klines_1d | ETHUSDT | 79 | 2388 raw / 2387 elegibles | 163,608 |
| binance_usdm | klines_4h | BTCUSDT | 79 | 14326 | 824,996 |
| binance_usdm | klines_4h | ETHUSDT | 79 | 14326 | 824,447 |
| binance_usdm | l1_sample | BTCUSDT | 1 | 12 | 1,977 |
| binance_usdm | l1_sample | ETHUSDT | 1 | 12 | 1,979 |
| binance_usdm | trades_sample | BTCUSDT | 1 | 1000 | 114,495 |
| binance_usdm | trades_sample | ETHUSDT | 1 | 1000 | 113,625 |
| okx_swap | funding_sample | BTC-USDT-SWAP | 1 | 100 | 19,592 |
| okx_swap | funding_sample | ETH-USDT-SWAP | 1 | 100 | 19,782 |
| okx_swap | instrument_specs_raw | BTC-USDT-SWAP | 1 | 1 | 1,079 |
| okx_swap | instrument_specs_raw | ETH-USDT-SWAP | 1 | 1 | 1,078 |
| okx_swap | klines_4h_sample | BTC-USDT-SWAP | 1 | 100 | 10,313 |
| okx_swap | klines_4h_sample | ETH-USDT-SWAP | 1 | 100 | 10,543 |

## Artefactos normalizados (hash lógico = identidad reproducible)

| Venue | Dataset | Símbolo | Intervalo | Filas | normalized_logical_hash | rango event_time |
|---|---|---|---|---:|---|---|
| binance_usdm | bars | BTCUSDT | 1d | 2387 | `5b439bc576550c8e…` | 2020-01-02T00:00:00.000Z → 2026-07-15T00:00:00.000Z |
| binance_usdm | bars | BTCUSDT | 4h | 14326 | `51eee1a4b604f3f1…` | 2020-01-01T04:00:00.000Z → 2026-07-15T16:00:00.000Z |
| binance_usdm | bars | ETHUSDT | 1d | 2387 | `214bfa20ea921461…` | 2020-01-02T00:00:00.000Z → 2026-07-15T00:00:00.000Z |
| binance_usdm | bars | ETHUSDT | 4h | 14326 | `925e213ff8855b9f…` | 2020-01-01T04:00:00.000Z → 2026-07-15T16:00:00.000Z |
| binance_usdm | funding_settlement | BTCUSDT | — | 7501 | `0f2b37119423c3d5…` | 2019-09-10T08:00:00.000Z → 2026-07-15T08:00:00.002Z |
| binance_usdm | funding_settlement | ETHUSDT | — | 7267 | `ad8bed91906747d8…` | 2019-11-27T08:00:00.000Z → 2026-07-15T08:00:00.002Z |
| binance_usdm | instrument_specs | BTCUSDT | — | 1 | `071f4e64ac2df30b…` | 2026-07-15T16:12:54.467Z → 2026-07-15T16:12:54.467Z |
| binance_usdm | instrument_specs | ETHUSDT | — | 1 | `8c1727be8764e81f…` | 2026-07-15T16:12:54.467Z → 2026-07-15T16:12:54.467Z |
| binance_usdm | listing_evidence | BTCUSDT | — | 1 | `4ff0afc63b1883fa…` | 2019-09-08T17:55:00.000Z → 2019-09-08T17:55:00.000Z |
| binance_usdm | listing_evidence | ETHUSDT | — | 1 | `62d7de1effa01250…` | 2019-11-27T07:45:00.000Z → 2019-11-27T07:45:00.000Z |
| okx_swap | instrument_specs | BTC-USDT-SWAP | — | 1 | `b0a2f1723e305b92…` | 2026-07-15T16:20:22.749Z → 2026-07-15T16:20:22.749Z |
| okx_swap | instrument_specs | ETH-USDT-SWAP | — | 1 | `661cc706cf375273…` | 2026-07-15T16:20:24.019Z → 2026-07-15T16:20:24.019Z |

## Notas de corrida (warnings registrados)

- listing-archive-probe BTCUSDT 4h: first=2020-01 (inference)
- listing-archive-probe BTCUSDT 1d: first=2020-01 (inference)
- listing-archive-probe ETHUSDT 4h: first=2020-01 (inference)
- listing-archive-probe ETHUSDT 1d: first=2020-01 (inference)

**Estado de la corrida:** `COMPLETED`

**Reconciliación final:** los dos snapshots REST daily incluyen una fila parcial
en los bytes raw; sus manifests registran 15 filas fuente y 14 elegibles cada uno.
La normalización excluye esas dos filas por terminar después del cutoff. El snapshot
de tarifas tiene 0 bytes y no se usa como evidencia histórica point-in-time.
