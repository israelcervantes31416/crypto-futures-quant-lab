# Reporte de cobertura y calidad G3

**Estado:** ACTIVE_CANONICAL
**Canónico para:** cobertura, gaps clasificados, calidad de barras/funding y schedule observado
**Autoridad:** corrida `g3run-2026-07-15-376ec39840` y sus manifests locales
**Última revisión:** 2026-07-15
**No contiene:** series de precios ni datos de mercado redistribuibles

- **run_id:** `g3run-2026-07-15-376ec39840`  
- **data_cutoff_utc:** `2026-07-15T16:00:00.000Z` (1784131200000 ms)  
- **venue activo:** binance_usdm (fallback okx_swap: solo evidencia de mapping)  
- **config_hash:** `9569571c079a717ef5dc9ac4a9b7f1e6078d836e1a523374bd8ba44d84a293eb`  
- **git_head al iniciar:** `61e4c635ab814793be2bb0057ba670cca654f0af`  
- **logical_summary_hash:** ver `status --run g3run-2026-07-15-376ec39840`


**Errores de calidad totales:** 0 · **ok:** True

## Barras

| Dataset | Filas | Primera barra | Última barra | Esperadas | Faltantes | Completitud del rango observado | Últ. 30d | Gaps internos (clase) |
|---|---:|---|---|---:|---:|---:|---:|---|
| bars.BTCUSDT.1d | 2387 | 2020-01-01T00:00:00.000Z | 2026-07-15T00:00:00.000Z | 2387 | 0 | 1.0 | 1.0 | — |
| bars.BTCUSDT.4h | 14326 | 2020-01-01T00:00:00.000Z | 2026-07-15T16:00:00.000Z | 14326 | 0 | 1.0 | 1.0 | — |
| bars.ETHUSDT.1d | 2387 | 2020-01-01T00:00:00.000Z | 2026-07-15T00:00:00.000Z | 2387 | 0 | 1.0 | 1.0 | — |
| bars.ETHUSDT.4h | 14326 | 2020-01-01T00:00:00.000Z | 2026-07-15T16:00:00.000Z | 14326 | 0 | 1.0 | 1.0 | — |

## Elegibilidad (solo infraestructura; sin señal)

| Dataset | expected | usable | ratio | ≥99% | endpoints lookback |
|---|---:|---:|---:|---|---|
| bars.BTCUSDT.4h | 180 | 179 | 0.994444 | True | first=True last=False |
| bars.ETHUSDT.4h | 180 | 179 | 0.994444 | True | first=True last=False |

## Funding settlements

| Símbolo | Filas | Primero | Último | Intervalos observados (ms→conteo) | Errores |
|---|---:|---|---|---|---:|
| BTCUSDT | 7501 | 2019-09-10T08:00:00.000Z | 2026-07-15T08:00:00.002Z | {"28799955": 1, "28799961": 2, "28799966": 1, "28799967": 1, "28799968": 1, "28799969": 3, "28799970": 1, "28799972": 2, "28799973": 1, "28799974": 1, "28799975": 2, "28799976": 1, "28799977": 1, "28799978": 4, "28799979": 11, "28799980": 9, "28799981": 15, "28799982": 24, "28799983": 27, "28799984": 33, "28799985": 38, "28799986": 35, "28799987": 50, "28799988": 56, "28799989": 69, "28799990": 65, "28799991": 93, "28799992": 123, "28799993": 107, "28799994": 133, "28799995": 158, "28799996": 172, "28799997": 182, "28799998": 215, "28799999": 570, "28800000": 3054, "28800001": 594, "28800002": 203, "28800003": 187, "28800004": 186, "28800005": 169, "28800006": 140, "28800007": 125, "28800008": 99, "28800009": 84, "28800010": 77, "28800011": 72, "28800012": 50, "28800013": 50, "28800014": 35, "28800015": 41, "28800016": 28, "28800017": 16, "28800018": 18, "28800019": 9, "28800020": 8, "28800021": 12, "28800022": 3, "28800023": 4, "28800024": 6, "28800025": 8, "28800026": 6, "28800028": 1, "28800030": 2, "28800031": 1, "28800033": 1, "28800036": 1, "28800043": 1, "28800046": 1, "28800047": 1} | 0 |
| ETHUSDT | 7267 | 2019-11-27T08:00:00.000Z | 2026-07-15T08:00:00.002Z | {"28799955": 1, "28799961": 2, "28799966": 1, "28799967": 1, "28799968": 1, "28799969": 3, "28799970": 1, "28799972": 2, "28799973": 1, "28799974": 1, "28799975": 2, "28799976": 1, "28799977": 1, "28799978": 4, "28799979": 11, "28799980": 9, "28799981": 15, "28799982": 24, "28799983": 27, "28799984": 33, "28799985": 38, "28799986": 35, "28799987": 50, "28799988": 56, "28799989": 69, "28799990": 65, "28799991": 93, "28799992": 123, "28799993": 107, "28799994": 133, "28799995": 158, "28799996": 172, "28799997": 182, "28799998": 215, "28799999": 550, "28800000": 2860, "28800001": 574, "28800002": 203, "28800003": 187, "28800004": 186, "28800005": 169, "28800006": 140, "28800007": 125, "28800008": 99, "28800009": 84, "28800010": 77, "28800011": 72, "28800012": 50, "28800013": 50, "28800014": 35, "28800015": 41, "28800016": 28, "28800017": 16, "28800018": 18, "28800019": 9, "28800020": 8, "28800021": 12, "28800022": 3, "28800023": 4, "28800024": 6, "28800025": 8, "28800026": 6, "28800028": 1, "28800030": 2, "28800031": 1, "28800033": 1, "28800036": 1, "28800043": 1, "28800046": 1, "28800047": 1} | 0 |

## Limitaciones de este reporte
- la cobertura 1.0 comienza en la primera barra observada (2020-01-01) y mide
  continuidad hasta el último cierre finalizado; no convierte esa primera fila
  en listing oficial. `exchangeInfo.onboardDate` se conserva por separado como
  inferencia observada en un snapshot actual y el periodo previo no entra al denominador.
- specs/tarifas/listing: snapshots point-in-time sin historial oficial retroactivo (ver contrato de adquisición §5).
- funding `available_time` = funding_time (cota contractual; la fuente no publica instante de publicación).
- muestra L1/trades: valida esquema/provenance; NO calibra costos en G3.
