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

La única representación temporal normalizada es UTC como entero `int64` de milisegundos desde Unix epoch. Todos los campos temporales canónicos usan esa representación; precisión/timezone/string originales se preservan en metadata de fuente, nunca mediante una segunda representación normalizada.

Todo registro normalizado MUST incluir los campos comunes y los específicos que correspondan:

| Campo | Tipo | Unidad/regla |
|---|---|---|
| `venue` | enum/string | identificador versionado |
| `instrument_id` | string | símbolo canónico + contrato |
| `event_time` | `int64` epoch ms UTC | tiempo económico canónico; para barras es `interval_end` |
| `available_time` | `int64` epoch ms UTC | primer instante utilizable; puede ser posterior al tiempo económico |
| `observed_at` | `int64` epoch ms UTC/null | instante en que una estimación/spec fue observada |
| `ingested_at` | `int64` epoch ms UTC | auditoría operativa; nunca feature ni input del hash lógico |
| `valid_from` | `int64` epoch ms UTC/null | inicio inclusivo de vigencia para specs/tiers/schedules |
| `valid_to` | `int64` epoch ms UTC/null | fin exclusivo opcional de vigencia |
| `interval_start` | `int64` epoch ms UTC/null | inicio inclusivo de barra/ventana |
| `interval_end` | `int64` epoch ms UTC/null | fin exclusivo de barra/ventana y `event_time` canónico de barra |
| `source_version` | string | URL/ruta/as-of/schema hash |
| `record_id` | string/hash | determinista e idempotente |

## Datasets requeridos

| Dataset | Campos mínimos | Unidades/semántica | Frecuencia |
|---|---|---|---|
| `bars` | open/high/low/close, volume, quote_volume, interval_start/end, source open/close | precio USDT/base; volumen base/cotización separados | 4h y 1d |
| `mark_bars` | OHLC mark, interval_start/end | USDT/base; no trade price | 4h/1d o fuente disponible |
| `index_bars` | OHLC index, interval_start/end | USDT/base | 4h/1d |
| `premium_index` | value/OHLC, observed_at, available_time | unidad/convención del venue declarada | frecuencia nativa |
| `funding_settlement` | rate, funding_time, available_time, mark/notional basis si aplica | tasa contractual decimal; signo documentado | evento del schedule versionado |
| `funding_estimate` | estimated_rate, observed_at, available_time, target funding_time, revision_id | estimación, no cashflow contractual | cada publicación/revisión |
| `open_interest` | value, unit, observed_at, available_time | contratos/base/quote explícito | frecuencia nativa |
| `instrument_specs` | listing/delisting, tick, step, multiplier, margin asset, valid_from/to, observed_at | point-in-time | snapshot por vigencia |
| `margin_tiers` | bounds, maintenance rate/amount, valid_from/to, observed_at | moneda/tasa explícita | snapshot por vigencia |
| `funding_schedule` | contractual timestamps/interval rule, valid_from/to, observed_at | por venue+símbolo+versión | snapshot por vigencia |

Liquidaciones históricas/L2 no son requisito MVP si no existe fuente legal gratuita; la ausencia MUST declararse. Ningún recolector se implementa antes de G3 y decisión de infraestructura.

## Contrato temporal por dataset

| Dataset | Tiempo económico | Disponibilidad y vigencia |
|---|---|---|
| barras | `interval_start` inclusivo, `interval_end` exclusivo y `event_time=interval_end` | no utilizable antes de `interval_end + latencia`; open/close originales se preservan como metadata si difieren |
| funding settlement | `event_time=funding_time` contractual | `available_time` de la tasa final; sirve para contabilidad, no para señal antes de estar disponible |
| funding estimate | `event_time=observed_at`; `target_funding_time` identifica el evento estimado | cada revisión conserva su propio `available_time` y `revision_id` |
| premium index | `event_time` de observación nativo declarado | `available_time` propio; MUST NOT mezclarse con estimate o settlement |
| open interest | `event_time=observed_at` de la métrica | utilizable desde `available_time`; unidad y frecuencia nativas |
| specs, tiers y schedule | `event_time=valid_from`; `valid_from` inclusivo y `valid_to` exclusivo opcional | `observed_at` y `available_time` del snapshot; nunca aplicar antes de conocerse |
| corrección del proveedor | conserva `event_time`/intervalo económico original | nueva `source_version` y nuevo `available_time`; raw anterior permanece |

UTC es obligatorio; DST MUST NOT alterar grids. Barras 4h abren `00/04/08/12/16/20 UTC`, pero esas fronteras no implican funding. La barra no es utilizable antes de `interval_end` más latencia publicada/medida. El schedule de funding MUST ser point-in-time, versionado por símbolo e insertar solo timestamps contractuales; admite intervalos 8h/4h/2h/1h y cambios históricos. Una frontera de barra sin evento en el schedule no genera funding, y dos símbolos MAY tener schedules distintos. Funding no se interpola ni prorratea.

`funding_settlement`, `funding_estimate` y `premium_index` MUST permanecer en datasets separados. Settlement final puede contabilizarse retrospectivamente desde su disponibilidad, pero MUST NOT ser feature anticipada. Estimate solo puede usarse si `available_time <= decision_time`; revisión/ausencia se conserva explícitamente. Premium no sustituye ninguna tasa de funding.

## Universo point-in-time

D-25 ratifica la regla, pendiente de freeze. El selector MUST usar listing, delisting, historia mínima, liquidez y elegibilidad conocidas en cada `universe_decision_time`; MUST emitir snapshot por rebalanceo. Toda métrica de liquidez usa ventana estrictamente rezagada y solo filas con `available_time <= universe_decision_time`; D-25 fija ventana, agregación y umbral. Listing/delisting y warm-up insuficiente se aplican antes de evaluar. Una lista actual, volumen futuro o retornos futuros aplicados al pasado son FAIL. Tras freeze y autorización separada, G3 MAY materializar fechas solo aplicando la regla congelada, sin escoger según desempeño.

## Calidad y correcciones

- Orden estrictamente creciente por clave; duplicado exacto se deduplica de forma determinista y queda contado.
- Conflicto de mismo key/diferente payload MUST fallar y generar quarantine.
- Huecos MUST clasificarse: ausencia esperada, incidente de fuente, símbolo no listado o desconocido. Nunca ffill precios/funding silenciosamente.
- OHLC MUST cumplir `low≤open,close≤high`; volúmenes no negativos; tasas/unidades validan dominio, no “winsorize” sin regla.
- Corrección de proveedor conserva el tiempo económico original, crea `source_version` y `available_time` nuevos y mantiene lineage; raw jamás se sobrescribe.

## Versionado, checksums y manifests

Se distinguen tres hashes:

- `source_byte_hash`: SHA-256 de bytes raw exactos e inmutables;
- `normalized_logical_hash`: hash de registros normalizados con serialización canónica, excluyendo `ingested_at` y metadata operativa no determinista;
- `artifact_byte_hash`: SHA-256 de los bytes exactos del artefacto serializado.

Raw es content-addressed o append-only. Cada manifest MUST registrar path POSIX relativo, tamaño, `source_byte_hash`, fuente, rango económico/disponibilidad, schema version, count y parent. Normalized MUST referenciar hashes raw, código/config y reglas de canonicalización. `ingested_at` MAY vivir en metadata externa; si entra en bytes, MUST normalizarse o excluirse explícitamente del hash lógico. Un manifest existente MUST NOT sobrescribirse.

## Reintentos y snapshots

Reintentos MUST ser idempotentes, con backoff acotado, límite, motivo y conteo; no pueden cambiar contenido ya aceptado. Snapshots de specs/universo/schedule MUST tener `valid_from`, `valid_to` opcional, `observed_at`, `available_time` y hash. Una fuente mutable sin snapshot bloquea reproducibilidad.

## Golden fixtures

Antes de datos reales MUST existir fixtures sintéticos versionados: barras válidas, hueco, duplicado, conflicto, out-of-order, estimate antes/después de decisión, settlement distinto, estimate revisada/ausente, premium separado, schedules 8h/4h/2h/1h, cambio de schedule, evento coincidente con bar close, frontera sin funding, símbolos con schedules distintos, listing/delisting, liquidez futura inválida, cambio de tier, timezone inválido y corrección de proveedor. No contienen mercado real.

## Requisitos y pruebas

| ID | Requisito | Prueba prevista |
|---|---|---|
| DATA-001 | campos temporales por dataset usan `int64` epoch ms UTC y causalidad por `available_time` | schema/property test, revisión tardía y prefix invariance |
| DATA-002 | barras usan `[interval_start, interval_end)`, `event_time=interval_end` y latencia antes de uso | boundary/DST/source timestamp tests |
| DATA-003 | settlement, estimate, premium y schedule versionado permanecen separados; funding no se interpola/prorratea | schedules 8h/4h/2h/1h, cambio, bar-close, no-event, multi-symbol y no-leakage |
| DATA-004 | raw/manifest inmutables; `ingested_at` no cambia `normalized_logical_hash` | overwrite, corrección y hash-layer mutation tests |
| DATA-005 | duplicados/conflictos explícitos | idempotency/quarantine tests |
| DATA-006 | huecos nunca se rellenan silenciosamente | completeness report assertion |
| DATA-007 | universo usa listing/delisting/warm-up y liquidez estrictamente rezagada point-in-time | listing/delisting, future-volume/return y prefix tests |
| DATA-008 | unidades/schema estables | schema contract y dimensional tests |
| DATA-009 | lineage distingue source byte, normalized logical y artifact byte hashes con canonicalización cross-platform | manifest graph, `ingested_at` invariance y Windows/Linux hash parity |
| DATA-010 | fuente/venue secundario no se mezcla | provenance partition test |

## Supuestos, limitaciones y decisiones abiertas

D-25 define universo; D-28 tiempo; D-30 escenarios/costos. Cobertura real se confirmará solo después de autorización G3. Liquidaciones y L2 históricos pueden faltar. Las specs del venue MUST revalidarse; ninguna cifra del legado se convierte aquí en constante.

## Referencias

Mecánica y evidencia: [`../theory/DOMAIN_MODEL.md`](../theory/DOMAIN_MODEL.md) y [`../theory/EVIDENCE_MAP.md`](../theory/EVIDENCE_MAP.md). Autoridad: D-04/D-21/D-22 en [`../core/DECISIONS.md`](../core/DECISIONS.md); verificación: [`TEST_STRATEGY.md`](TEST_STRATEGY.md).
