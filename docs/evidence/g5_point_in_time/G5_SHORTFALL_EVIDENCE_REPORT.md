# Evidencia de microestructura para shortfall (G5-BLK-002)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** inventario oficial de datasets de microestructura y determinación del frozen
**Autoridad:** mandato USER de remediación de evidencia G5 (2026-07-16); frozen G2 y cierres G3/G4
**Sustituye:** ninguno
**Última revisión:** 2026-07-16
**No contiene:** señales, métricas económicas, P&L, clasificación de hipótesis ni reservas de trial

## Inventario oficial (listings S3 sellados; sin descargar payloads)

| Dataset | Primer archivo BTCUSDT | Cobertura de development (2020-03-31→2024-01-09) | Tamaño típico |
|---|---|---|---|
| bookTicker (L1, daily/monthly) | **2023-05-16** | ≈17.3 % (solo el tramo final) | 50–190 MB/día comprimido |
| bookDepth (daily) | **2023-01-01** | ≈27.0 % | ≈0.5 MB/día |
| trades (monthly) | 2019-09 | 100 % | ≈15–55 MB/mes (2019) |
| aggTrades (monthly) | 2020-01 | 100 % | ≈100 MB/mes (2020) |
| markPriceKlines 1m (monthly) | 2020-01 | 100 % | ≈1.4 MB/mes |
| indexPriceKlines 1m (monthly) | 2020-01 | 100 % | ≈1.2 MB/mes |
| premiumIndexKlines 1m (monthly) | 2020-01 | 100 % | ≈0.5 MB/mes |

ETHUSDT: mismas fechas de inicio en bookTicker/bookDepth. Presupuesto: el corpus
bookTicker disponible (2023-05→2024-01, 2 símbolos) superaría ~15–30 GB
comprimido ⇒ por encima del límite operativo de 15 GB; irrelevante mientras la
metodología no esté determinada (no se descargó ningún payload de mercado).

## Determinación del frozen (literal en `g5evidence/shortfallmeta.py`)

Determinado: estadístico (shortfall one-way vs mid del primer instante
ejecutable), dimensiones (símbolo, bucket UTC 4h, participación), partición
(development), percentiles (p50/p90/peor) y regla de congelación por bloque.
**NO determinado:** dataset exacto («muestra pública L1/trades» sin fijar
bookTicker vs bookDepth vs trades), selección temporal de la muestra, muestreo
intra-día, estimador concreto desde L1/trades, modelo de participación y tamaño
mínimo muestral. El mid exige bid/ask (L1): **inexistente oficialmente antes de
2023-05-16**, con lo que ni siquiera una metodología humana podría calibrar con
L1 la mayor parte de development; trades cubren todo el periodo pero no
contienen bid/ask.

## Veredicto

`REQUIRES_HUMAN_PROTOCOL_DECISION` — calibrar exigiría decisiones científicas no preinscritas
(prohibido inventarlas) y la fuente L1 no cubre development. La CLI
`calibrate-shortfall-development` permanece bloqueada fail-closed (probado).
