# Contrato de datos

**Estado:** ACTIVE_CANONICAL
**Canónico para:** schemas, tiempo, calidad, linaje y artefactos de datos de G3
**Autoridad:** D-04/D-21/D-22, `DOMAIN_MODEL.md` y futuras reglas G2 congeladas
**Última revisión:** 2026-07-14
**Sustituye:** reglas de datos del blueprint, due diligence, dossier y roadmap
**No contiene:** descargas, credenciales, URLs live configuradas ni datos de mercado

## Alcance, entradas y salidas

G3 podrá ingerir fuentes públicas oficiales read-only después de autorización separada. Entradas: archivos/API pública, metadata de fuente y snapshot de schema. Salidas: raw inmutable, normalized, quality report, manifest/checksum, universe snapshot y golden fixtures. Este documento no autoriza G3.

## Fuentes permitidas

Primaria: archivos oficiales gratuitos del venue D-21; fallback OKX según condición ratificada. API pública MAY auditar integridad. Muestras legalmente utilizables MAY servir de contraste. Datos de otro venue MUST etiquetarse como mercado distinto. Scraping, endpoints autenticados/live de trading, fuentes sin licencia y secretos MUST NOT usarse.

## Envelope común

Todo registro normalizado MUST incluir:

| Campo | Tipo | Unidad/regla |
|---|---|---|
| `venue` | enum/string | identificador versionado |
| `instrument_id` | string | símbolo canónico + contrato |
| `event_time` | UTC timestamp ns/ms declarado | tiempo económico |
| `available_time` | UTC timestamp | primer instante utilizable; `>=event_time` |
| `ingested_at` | UTC timestamp | auditoría, nunca feature |
| `source_version` | string | URL/ruta/as-of/schema hash |
| `record_id` | string/hash | determinista e idempotente |

## Datasets requeridos

| Dataset | Campos mínimos | Unidades/semántica | Frecuencia |
|---|---|---|---|
| `bars` | open/high/low/close, volume, quote_volume, open/close time | precio USDT/base; volumen base/cotización separados | 4h y 1d |
| `mark_bars` | OHLC mark | USDT/base; no trade price | 4h/1d o fuente disponible |
| `index_bars` | OHLC index | USDT/base | 4h/1d |
| `premium_bars` | OHLC premium | convención del venue declarada | 4h/1d |
| `funding` | rate, funding_time, mark/notional basis si aplica | tasa decimal por intervalo; signo documentado | evento oficial |
| `open_interest` | value, unit | contratos/base/quote explícito | frecuencia nativa |
| `instrument_specs` | listing/delisting, tick, step, multiplier, margin asset | point-in-time | snapshot por vigencia |
| `margin_tiers` | bounds, maintenance rate/amount, effective time | moneda/tasa explícita | snapshot por vigencia |

Liquidaciones históricas/L2 no son requisito MVP si no existe fuente legal gratuita; la ausencia MUST declararse. Ningún recolector se implementa antes de G3 y decisión de infraestructura.

## Tiempo y barras

UTC es obligatorio; DST MUST NOT alterar grids. Barras 4h abren `00/04/08/12/16/20 UTC` y son intervalos `[open, close)`. La barra es observable solo después de `close_time` más latencia publicada/medida. Funding conserva su timestamp propio y MUST NOT agregarse por simple inclusión en una barra.

## Universo point-in-time

O-08 congelará la regla. El selector MUST usar listing, delisting, historia mínima, liquidez y elegibilidad conocidas en cada fecha; MUST emitir snapshot por rebalanceo. Una lista actual aplicada al pasado es FAIL. G3 MAY materializar fechas solo aplicando la regla congelada, sin escoger según retornos.

## Calidad y correcciones

- Orden estrictamente creciente por clave; duplicado exacto se deduplica de forma determinista y queda contado.
- Conflicto de mismo key/diferente payload MUST fallar y generar quarantine.
- Huecos MUST clasificarse: ausencia esperada, incidente de fuente, símbolo no listado o desconocido. Nunca ffill precios/funding silenciosamente.
- OHLC MUST cumplir `low≤open,close≤high`; volúmenes no negativos; tasas/unidades validan dominio, no “winsorize” sin regla.
- Corrección de proveedor crea versión nueva con lineage; raw jamás se sobrescribe.

## Versionado, checksums y manifests

Raw es content-addressed o append-only. SHA-256 se calcula sobre bytes exactos. Cada manifest MUST registrar path POSIX relativo, tamaño, hash, fuente, rango de evento/disponibilidad, schema version, count y parent. Un manifest existente MUST NOT sobrescribirse. Normalized MUST referenciar hashes raw y código/config.

## Reintentos y snapshots

Reintentos MUST ser idempotentes, con backoff acotado, límite, motivo y conteo; no pueden cambiar contenido ya aceptado. Snapshots de specs/universo MUST tener `valid_from`, `observed_at` y hash. Una fuente mutable sin snapshot bloquea reproducibilidad.

## Golden fixtures

Antes de datos reales MUST existir fixtures sintéticos versionados: barras válidas, hueco, duplicado, conflicto, out-of-order, funding en frontera, listing/delisting, cambio de tier, timezone inválido y revisión de proveedor. No contienen mercado real.

## Requisitos y pruebas

| ID | Requisito | Prueba prevista |
|---|---|---|
| DATA-001 | `available_time>=event_time` y causalidad | property test + prefix invariance |
| DATA-002 | grids 4h/daily UTC exactos | boundary/DST tests |
| DATA-003 | funding es evento único separado | fixture en `00/08/16` y no doble conteo |
| DATA-004 | raw/manifest inmutables | overwrite y hash mutation tests |
| DATA-005 | duplicados/conflictos explícitos | idempotency/quarantine tests |
| DATA-006 | huecos nunca se rellenan silenciosamente | completeness report assertion |
| DATA-007 | universo point-in-time | listing/delisting prefix test |
| DATA-008 | unidades/schema estables | schema contract y dimensional tests |
| DATA-009 | lineage llega a bytes fuente | manifest graph integrity |
| DATA-010 | fuente/venue secundario no se mezcla | provenance partition test |

## Supuestos, limitaciones y decisiones abiertas

O-08 define universo; O-12 tiempo; O-14 escenarios/costos. Cobertura real se confirmará en G3. Liquidaciones y L2 históricos pueden faltar. Las specs del venue MUST revalidarse; ninguna cifra del legado se convierte aquí en constante.

## Referencias

Mecánica y evidencia: [`../theory/DOMAIN_MODEL.md`](../theory/DOMAIN_MODEL.md) y [`../theory/EVIDENCE_MAP.md`](../theory/EVIDENCE_MAP.md). Autoridad: D-04/D-21/D-22 en [`../core/DECISIONS.md`](../core/DECISIONS.md); verificación: [`TEST_STRATEGY.md`](TEST_STRATEGY.md).
