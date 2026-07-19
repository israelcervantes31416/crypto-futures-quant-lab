# Contrato de datos intradía B2 (Track B)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** adquisición pública B2.1 REST, histórico B2.2 y cinco feeds REST B2.3a de Binance USDⓈ-M
**Autoridad:** apertura B2 USER 2026-07-18; `INTRADAY_B1_SPEC.md`; fuentes oficiales verificadas
**Última revisión:** 2026-07-18
**Sustituye:** ninguno
**No contiene:** señales, indicadores, retornos, labels, P&L, credenciales ni datos normalizados

Espejos legibles por máquina: [`../../configs/track_b/b2_data_v1.0.json`](../../configs/track_b/b2_data_v1.0.json),
[`../../configs/track_b/b2_history_v1.0.json`](../../configs/track_b/b2_history_v1.0.json)
y [`../../configs/track_b/b2_public_feeds_v1.0.json`](../../configs/track_b/b2_public_feeds_v1.0.json),
validados por [`../../schemas/track_b_b2_data.schema.json`](../../schemas/track_b_b2_data.schema.json),
[`../../schemas/track_b_b2_history.schema.json`](../../schemas/track_b_b2_history.schema.json)
y [`../../schemas/track_b_b2_public_feeds.schema.json`](../../schemas/track_b_b2_public_feeds.schema.json).
Fuentes oficiales verificadas: [`../gates/b2/evidence/B2_PUBLIC_REST_SOURCES_2026-07-18.md`](../gates/b2/evidence/B2_PUBLIC_REST_SOURCES_2026-07-18.md)
y [`../gates/b2/evidence/B2_HISTORY_SOURCES_2026-07-18.md`](../gates/b2/evidence/B2_HISTORY_SOURCES_2026-07-18.md),
más [`../gates/b2/evidence/B2_PUBLIC_FEEDS_SOURCES_2026-07-18.md`](../gates/b2/evidence/B2_PUBLIC_FEEDS_SOURCES_2026-07-18.md).
Política de almacenamiento local: [`../core/LOCAL_DATA_AND_ARTIFACT_POLICY.md`](../core/LOCAL_DATA_AND_ARTIFACT_POLICY.md).

## Alcance y no-alcance

- **HECHO.** Fuente: **Binance USDⓈ-M Futures** (`fapi.binance.com`), solo
  endpoints **públicos** y **read-only**; sin clave API, sin cabeceras de
  autenticación, sin órdenes, posiciones ni retiros.
- **DECISIÓN.** Universo B2.1: **BTCUSDT** como símbolo de *discovery* y
  **ETHUSDT** como *replication* (réplica locked, sin selección independiente),
  validados contra `exchangeInfo` oficial antes de solicitar velas.
- **DECISIÓN.** Resolución base **1m**. Otras resoluciones y su construcción
  causal (15m primaria, 5m challenger) son trabajo posterior; 1m no es
  frecuencia de señal.
- **LIMITACIÓN.** Este contrato **no** introduce señales, indicadores, retornos,
  labels ni P&L. Solo adquisición y preservación de datos crudos.
- **DECISIÓN B2.2.** Ventana histórica única `[2026-06-18T00:00:00Z,
  2026-07-18T00:00:00Z)`: 30 días UTC, **43,200** barras 1m por símbolo y
  **86,400** total. Fechas, símbolos, intervalo, conteos y `page_limit=1000`
  viven solo en el config histórico versionado; la CLI no admite overrides.
- **DECISIÓN B2.3a.** La misma ventana fija y retícula 1m gobiernan mark-price
  e index-price klines: 43,200 registros por símbolo/pair en cada feed. Funding
  usa esa ventana con conteo y cadencia observados, sin imponer 8h. BookTicker
  L1 y premiumIndex son una observación REST puntual por símbolo.
- **FUERA DE ALCANCE B2.3a.** aggTrades queda `DEFERRED_B2_3B`; archivos ZIP,
  WebSocket, señales, features, retornos, labels y backtests no forman parte del
  dataset COMPLETE B2.3a.

## Tiempo y semántica de barras

- **HECHO.** Todos los timestamps son **UTC** expresados como **enteros Unix en
  milisegundos** (`int64`). UTC es el único reloj; cualquier zona local es
  display.
- **DECISIÓN.** Se distinguen tres tiempos: **exchange/event time** (el que
  emite el venue: `serverTime`, `openTime`, `closeTime`), y **local receipt
  time** (UTC capturado inmediatamente tras recibir la respuesta). El receipt
  time nunca sustituye al event time como autoridad de mercado.
- **DECISIÓN.** Una barra ordinaria es **utilizable solo cuando está cerrada**:
  `closeTime < serverTime`. La ventana de klines se **deriva del server time**
  del exchange, no del reloj local del equipo, y **excluye la barra aún
  abierta**.
- **DECISIÓN.** Las barras se almacenan y verifican en **orden ascendente** por
  `openTime`, contiguas y alineadas a la retícula del intervalo.
- **DECISIÓN B2.2.** La semántica local es `[start_ms, end_ms_exclusive)`; la
  petición pública convierte el borde final a `endTime=end_ms_exclusive-1`.
  El primer cursor es `start_ms` y cada cursor posterior es exactamente
  `last_open_ms+60000`. La última página puede contener menos de 1000 barras;
  ninguna petición sale de la ventana.

## Integridad, deduplicación y almacenamiento

- **DECISIÓN.** Clave natural de deduplicación: `(venue, symbol, interval,
  openTime)` para klines; `(venue, endpoint, exchange_time)` para snapshots
  puntuales (server time, exchangeInfo).
- **DECISIÓN.** La **raw response se preserva sin transformación destructiva**
  (bytes exactos tal como se reciben). La normalización es una **capa futura y
  separada** que nunca reescribe el raw.
- **DECISIÓN.** **Escritura atómica** (archivo temporal + `fsync` + `replace`).
  La adquisición es **idempotente** por corrida y **no sobrescribe
  silenciosamente**: una corrida existente es un conflicto fail-closed.
- **DECISIÓN.** **SHA-256 sobre los bytes exactos almacenados** por artefacto.
- **DECISIÓN.** Cada corrida emite un **manifest de procedencia** con endpoint,
  parámetros, HTTP status, headers de peso de rate limit, exchange server time,
  receipt time, tamaño en bytes, número de registros, primer/último `openTime`,
  hashes y versiones de schema/config; con **rutas relativas** y **sin secretos,
  cabeceras sensibles ni rutas personales**.
- **DECISIÓN B2.2.** `dataset_id` es determinista a partir de venue, símbolos,
  intervalo, ventana y versión, nunca de reloj/usuario/ruta. Las páginas raw
  son inmutables y viven en `history/<dataset_id>/pages/<symbol>/`; cada una
  conserva bytes exactos, SHA-256, secuencia, request, status, receipt time y
  únicamente headers de peso permitidos.
- **DECISIÓN B2.2.** `progress.json` es el único estado mutable de resume y se
  reemplaza atómicamente; nunca declara COMPLETE. Antes de reanudar se verifican
  hashes, rutas, secuencias, parámetros, conteos y fronteras de toda página ya
  registrada. Una página verificada no vuelve a solicitarse.
- **DECISIÓN B2.2.** La publicación de cada página usa el journal determinista
  `pending_page.json`: primero registra dataset, metadata, request, hash y
  tamaño; después publica raw, actualiza `progress.json` y solo entonces elimina
  el journal. Un pending sin raw ni progress se descarta para volver a solicitar;
  pending+raw se verifica y consolida sin red; pending+raw+progress se reconcilia
  por igualdad exacta. Cualquier mismatch conserva la evidencia y falla.
- **DECISIÓN B2.2.** `continuity_report.json` registra expected/actual,
  first/last, gaps, duplicados y páginas por símbolo y global. Solo después de
  ambos símbolos completos se publica `dataset_manifest.json` con
  `state=COMPLETE` y hashes completos de todos los artefactos; su propio hash
  no se incluye recursivamente.
- **DECISIÓN B2.2.** El fast path COMPLETE vuelve a calcular hashes, tamaños,
  metadata y continuidad desde las páginas raw y exige igualdad exacta entre
  filesystem, manifest, progress, report y archivos estructurales. Rechaza
  listas vacías/parciales, paths duplicados, faltantes, extras y cualquier
  `pending_page.json`; no confía solo en estados o conteos declarados.
- **DECISIÓN B2.3a.** `public_feeds/<dataset_id>/` reutiliza esas mismas
  primitivas: raw bytes inmutables, SHA-256, `progress.json` mutable que nunca
  declara COMPLETE, journal `pending_page.json`, recuperación raw→progress,
  rechazo de raw huérfana e igualdad exacta entre filesystem, progress,
  `quality_report.json` y `dataset_manifest.json`.
- **DECISIÓN B2.3a.** Mark/index delegan continuidad exclusivamente a
  `b2data/history.py`. Funding exige `fundingTime` entero, único y ascendente y
  `fundingRate` decimal finito; conserva y reporta intervalos observados sin
  convertir variabilidad de cadencia en error. Los snapshots exigen precios
  finitos, L1 no cruzado y timestamps enteros.
- **DECISIÓN B2.3a.** El manifest COMPLETE existe solo con cuatro series
  mark/index de 43,200 filas, funding no vacío y válido para ambos símbolos,
  dos bookTicker y dos premiumIndex, cero gaps/duplicados mark/index y todos los
  hashes/tamaños verificados. Un COMPLETE válido termina sin crear cliente ni
  usar red; uno inválido falla antes de red.

## Manejo fail-closed

- **DECISIÓN.** Ante payload incompleto o incoherente (conteo inesperado, orden
  no ascendente, barra no cerrada, timestamps no alineados, JSON inválido,
  símbolo incompatible con `exchangeInfo`), la adquisición **falla y no
  almacena** resultado parcial.
- **DECISIÓN.** HTTP **418** detiene de inmediato; **429** respeta `Retry-After`
  sin reintento agresivo; **5xx** reintenta de forma acotada con backoff; otros
  **4xx** son fail-closed. Sin bucles infinitos ni concurrencia en B2.1.
- **DECISIÓN B2.2.** Página vacía prematura, ausencia de progreso, overlap,
  gap, duplicado, desorden, `closeTime` incoherente, barra fuera de ventana,
  corrupción o metadata incompatible fallan sin ordenar, recortar, deduplicar
  ni rellenar. Se conservan páginas válidas y se escribe reporte INCOMPLETE;
  no existe manifest COMPLETE hasta alcanzar exactamente 86,400 barras.
- **DECISIÓN B2.2.** Una raw huérfana es recuperable únicamente cuando un
  `pending_page.json` válido prueba la transacción interrumpida. Raw sin journal
  es evidencia no confiable y bloquea fail-closed; no se incorpora, borra ni
  sobrescribe automáticamente. Un manifest COMPLETE inválido tampoco se repara
  silenciosamente ni permite continuar hacia red.
- **PROHIBICIÓN B2.2.** No hay fuente alterna, backfill favorable, gap filling
  ni overwrite. Un dataset COMPLETE válido termina idempotentemente tras la
  verificación local integral, sin red adicional.
- **PROHIBICIÓN B2.3a.** Sin recorte, ordenamiento, deduplicación silenciosa,
  overwrite, fuente alterna, credenciales, endpoint autenticado ni ampliación
  de autorización. Un funding vacío inicial, sin progreso o fuera de ventana
  bloquea; aggTrades no se simula ni se declara adquirido.

## Estado de feeds B2

| Feed | Estado |
|---|---|
| server time (`/fapi/v1/time`) | **IMPLEMENTED_B2_1** |
| exchange info (`/fapi/v1/exchangeInfo`) | **IMPLEMENTED_B2_1** |
| klines 1m (`/fapi/v1/klines`) | **IMPLEMENTED_B2_1** |
| aggTrades | **DEFERRED_B2_3B / ACTUAL-PENDIENTE** |
| best bid/ask L1 | **IMPLEMENTED_B2_3A_SNAPSHOT / DATASET VERIFICADO** |
| mark price | **IMPLEMENTED_B2_3A / DATASET VERIFICADO** |
| index price | **IMPLEMENTED_B2_3A / DATASET VERIFICADO** |
| funding | **IMPLEMENTED_B2_3A / DATASET VERIFICADO** |
| WebSocket receipt stream | **PENDING** |
| L2 order book | **DEFERRED** bajo los triggers de `INTRADAY_B1_SPEC.md` |

## Progresión B2 (referencia, no autorización)

- **B2.1** REST foundation — **COMPLETADO**.
- **B2.2** historical bars and continuity — **IMPLEMENTADO Y DATASET LOCAL
  VERIFICADO** por la corrida única: 43,200 barras BTCUSDT, 43,200 ETHUSDT,
  86,400 total, 44 páginas por símbolo, cero gaps y cero duplicados.
- **B2.3a** mark/index/funding + snapshots L1/premiumIndex — **COMPLETADO Y
  DATASET LOCAL VERIFICADO** por una corrida real única: cuatro series de
  43,200, funding válido no vacío en ambos símbolos, cuatro snapshots y cero
  gaps/duplicados mark/index.
- **B2.3b** aggTrades históricos oficiales — **ACTUAL/PENDIENTE**. Por ello
  **B2.3 global todavía no está completado**.
- **B2.4** live public streams and quality closure — **PENDING**.

Backtests, señales, selección de estrategias, testnet, shadow, live y dinero
real **permanecen bloqueados**; este contrato no los autoriza.
