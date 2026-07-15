# Contrato de adquisición G3 — fuentes oficiales, corte y política local-only

**Estado:** ACTIVE_CANONICAL
**Canónico para:** fuentes autorizadas, corte temporal, layout de almacenamiento y política Git de datos en G3
**Autoridad:** `docs/specs/DATA_CONTRACT.md`, D-21/D-22 y autorización `docs/gates/g2/authorizations/G3_AUTHORIZATION_2026-07-15.md`
**Sustituye:** ninguno
**Última revisión:** 2026-07-15
**No contiene:** credenciales, endpoints privados, señales ni resultados

## 1. Registro de fuentes oficiales

| Venue | Dataset | Fuente oficial | Endpoint/patrón |
|---|---|---|---|
| Binance USD-M | klines 4h/1d (historia) | archivos mensuales oficiales con `CHECKSUM` SHA-256 | `https://data.binance.vision/data/futures/um/monthly/klines/{SYM}/{ivl}/{SYM}-{ivl}-{YYYY-MM}.zip` |
| Binance USD-M | klines 4h/1d (borde del mes en curso) | REST público | `GET /fapi/v1/klines` (limit 1500, paginado) |
| Binance USD-M | funding settlements | REST público | `GET /fapi/v1/fundingRate` (limit 1000, paginado) |
| Binance USD-M | specs/listing | REST público | `GET /fapi/v1/exchangeInfo` (snapshot; `onboardDate` = inferencia de listing) |
| Binance USD-M | tarifas | página oficial (HTML snapshot con hash) | FAQ/fee schedule de binance.com |
| Binance USD-M | muestra L1/trades | REST público | `GET /fapi/v1/ticker/bookTicker`, `GET /fapi/v1/aggTrades` |
| OKX (fallback) | specs + muestras de mapping | REST público | `GET /api/v5/public/instruments`, `/market/candles`, `/public/funding-rate-history` |

Prohibido como fuente primaria: Kaggle, GitHub de terceros, TradingView, CoinGecko,
CryptoCompare, agregadores, datasets redistribuidos y los dos Markdown locales del
usuario. El cliente HTTP impone allowlist de hosts, bloquea patrones privados
(`listenKey`, `signature`, `apiKey`, headers de autenticación) y solo emite GET.

## 2. Corte temporal reproducible

`run_started_at_utc` único por corrida; `data_cutoff_utc` = último `interval_end`
4h completamente finalizado y disponible (`now - publication_latency_ms`,
redondeado hacia abajo a la retícula 4h; daily usa el mismo instante, que siempre
es frontera válida `[start,end)`). Barras parciales quedan excluidas por
construcción; funding solo hasta el último settlement `<= cutoff`. El cutoff se
registra en config de corrida, run manifest, reportes y nombres de corrida.
Reejecución con el mismo cutoff ⇒ mismo conjunto lógico (verificado por
`logical_summary_hash`); una revisión del venue crea snapshot nuevo versionado.

## 3. Layout de almacenamiento (local-only)

```
data/                        ← IGNORADO por Git en su totalidad (salvo schemas/fixtures vacíos)
├── raw/{venue}/{dataset}/{symbol}/{snapshot_id}/payload + snapshot_manifest.json
├── normalized/{venue}/{dataset}/{symbol}/*.jsonl + *.manifest.json
├── quarantine/{venue}/...   ← conflictos de clave (evidencia, jamás se borra)
└── runs/{run_id}/run_manifest.json + quality_coverage_report.json + lineage_report.json
```

Snapshots content-addressed e inmutables (temp+rename, verificación de hash antes
y después de publicar); los manifests registran rutas POSIX relativas a `data/`
y la reproducción rechaza escapes o rutas absolutas. Tres hashes por contrato:
`source_byte_hash`, `normalized_logical_hash` (excluye `ingested_at`) y
`artifact_byte_hash`.

## 4. Política Git

SÍ se versiona: código `g3data/`, `configs/g3/`, fixtures sintéticos, catálogo,
reportes resumidos de `docs/gates/g3/reports/` (conteos, rangos, hashes,
clasificaciones de gaps — sin series de precios) y estados. NO se versiona: raw,
normalized, quarantine, runs, logs ni ningún byte de mercado real.
`tests/test_g3_gate_guards.py` falla si aparece data real tracked.

## 5. Limitaciones registradas (honestas)

- `available_time` de barras usa `interval_end + publication_latency_ms`
  (supuesto operativo conservador de 120 s, versionado en config); el venue no
  publica latencia oficial por barra.
- `available_time` del funding settlement usa el propio `funding_time` como cota
  contractual inferior; la fuente no publica el instante de publicación de la tasa.
- El historial oficial de specs/filtros no existe: el snapshot vale desde
  `observed_at` (`valid_from = observed_at`), sin aplicación retroactiva; el
  listing por `onboardDate` y por primer archivo mensual queda marcado como
  INFERENCIA con su evidencia de sondeo.
- La página de tarifas puede requerir verificación humana del contenido
  renderizado; la corrida auditada recibió cuerpo vacío, por lo que el hash solo
  prueba esa respuesta vacía y **no** constituye evidencia histórica de tarifa. El endpoint de comisión por
  cuenta es privado y está prohibido. La estructura `CONSERVATIVE_FEE_BACKFILL`
  (D-30/O-14) se aplicará en G4+, nunca en G3.
- OKX conserva el fallback de D-21, pero G3 materializó únicamente specs y muestras
  de mapping aisladas. Si se activa como venue principal, preflight bloquea una
  sustitución silenciosa hasta disponer de una adquisición histórica completa OKX.
- Liquidaciones históricas y L2 profundo no tienen fuente oficial gratuita:
  ausencia declarada; la muestra L1/trades valida esquema y provenance, no
  calibra costos en G3.
