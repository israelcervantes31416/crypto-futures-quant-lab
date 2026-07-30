# B27 — matriz vinculante de capacidades del colector (2026-07-29)

**Estado:** ACTIVE_AUDIT_RECORD
**Canónico para:** qué captura realmente el colector público B26, medido sobre su
registro durable
**Autoridad:** segmentos gzip cerrados, `manifest.jsonl`, `gaps.jsonl`,
`resync.jsonl`, `disconnects.jsonl`, `recovery.jsonl`, `quality-current.json` y
`b26engine/collector.py`
**Última revisión:** 2026-07-29
**No contiene:** autorización de órdenes, credenciales, Demo, mainnet ni promoción

Reporte machine-readable:
[`B27_COLLECTOR_CAPABILITY_MATRIX_2026-07-29.json`](B27_COLLECTOR_CAPABILITY_MATRIX_2026-07-29.json)
(SHA-256 `5949df33ec7fd07bb097b6a108552507ff26c5eb32b254ade1f92e4e36f77bb8`).

## 1. Alcance de la auditoría

- Raíz auditada: `…\track_b\b26_shadow` (local-only).
- 23 segmentos cerrados disponibles, todos con SHA-256 en `manifest.jsonl`.
- Muestra determinista: primero, medio, último y los dos mayores segmentos;
  120 000 filas por segmento; 593 213 filas normalizadas en total.
- Instancia en ejecución: commit `06f71a06`, 4 símbolos, 54 700 000 mensajes
  contados por el propio colector, `public_only=true`,
  `credentials_used=false`, `order_transmission=false`.
- Método: lectura read-only con `b27flow/coverage.py`. No se abrió ningún socket
  ni se escribió en la raíz del colector.

## 2. Matriz

| Stream | Presente | Fuente | Frecuencia | Timestamp de exchange | Timestamp de recepción | Manejo de gaps | Uso causal | Veredicto |
|---|---:|---|---|---|---|---|---|---|
| `aggTrade` | **no** | suscrito en `stream_url()`, ausente del registro | por trade (WS) | — | — | n/a | flujo agresivo firmado, OFI, presión/capacidad | **BLOCKING_ABSENT** |
| `bookTicker` | sí | `PUBLIC_WEBSOCKET` | por cambio de mejor cotización | 570 690/570 690 | 570 690/570 690 | `u` presente | mid, spread relativo, estado de volatilidad, referencias de ejecución | USABLE |
| `depth` (`depthUpdate`) | sí | `PUBLIC_WEBSOCKET` | 20 niveles cada 100 ms | 22 487/22 487 | 22 487/22 487 | `U`/`u`/`pu` + 54 gaps y 60 resyncs registrados | desbalance de profundidad, denominador de capacidad, integridad de secuencia | USABLE |
| `forceOrder` | no | suscrito, ausente del registro | por liquidación (WS) | — | — | n/a | intensidad de liquidaciones | OPTIONAL_ABSENT |
| `markPrice` | no | suscrito, ausente del registro | 1 s (WS) | — | — | n/a | estado streaming de funding/mark | OPTIONAL_ABSENT |
| `openInterest` | sí | `PUBLIC_REST_GET` | poll REST | 32/32 | 32/32 | sin secuencia | cambio de open interest | USABLE |
| `premiumIndex` | sí | `PUBLIC_REST_GET` | poll REST | 4/4 | 4/4 | sin secuencia | estado de funding | USABLE |

Ambos relojes están presentes en cada fila persistida: `exchange_time_ms` del
venue y `receive_time_ns` local, más `latency_ms` derivada. La mediana de latencia
observada en los segmentos auditados va de 87 ms a 402 ms.

## 3. Operación durable verificada

| Registro | Contenido observado |
|---|---|
| `gaps.jsonl` | 54 registros, todos `DEPTH_SEQUENCE_GAP` |
| `resync.jsonl` | 60 registros, todos `DEPTH_SNAPSHOT_RESYNC` vía GET público |
| `disconnects.jsonl` | 14 registros: 9 `WEBSOCKET_CLOSE`, 5 `WEBSOCKET_ERROR` |
| `recovery.jsonl` | 1 registro `ORPHAN_PARTIAL_SEGMENT_PRESERVED` |
| `manifest.jsonl` | 23 segmentos, 23 con SHA-256, esquema `b26-shadow-segment-v1` |

Gaps, desconexiones, reconexiones y resincronizaciones existen, son durables y son
auditables. Los parciales huérfanos se conservan en lugar de descartarse.

## 4. Deriva de reloj

`/fapi/v1/time` está en la allowlist REST del colector pero **no se llama en
ninguna ruta de código** y no aparece en el registro durable. Veredicto:
`ABSENT`. La latencia publicación→recepción se mide por evento, pero no hay
medición explícita de deriva del reloj local contra el del exchange.

## 5. Hallazgo bloqueante

Los tres streams ausentes están suscritos en `stream_url()` del build en
ejecución (`06f71a06`) y aun así no aparecen en ninguno de los cinco segmentos
auditados, que cubren desde 2026-07-28T22Z hasta 2026-07-29T23Z:

- `aggTrade` = 0 filas en 593 213 filas normalizadas;
- `markPriceUpdate` = 0 filas, cuando 1 s × 4 símbolos debería producir del orden
  de 14 000 filas por hora;
- `forceOrder` = 0 filas; para este stream el cero no es concluyente por sí mismo
  porque sólo emite cuando hay liquidaciones.

**HECHO:** el registro durable no contiene trades agregados.
**INFERENCIA:** la suscripción combinada se está estableciendo de forma parcial, o
los eventos llegan y se descartan antes de persistirse; el registro durable no
permite distinguir ambas causas.
**LIMITACIÓN:** determinar la causa exige una sonda pública en vivo contra el
endpoint, que esta misión no autoriza y que además tocaría la instancia única en
ejecución.

Por qué no se detectó antes: `tests/test_b26_data_collector.py::test_stream_surface_is_public_market_data_only`
verifica que la **URL de suscripción** menciona cada stream. Eso no es la misma
afirmación que "el stream está en el registro durable". La prueba de cobertura de
B27 mide lo segundo.

## 6. Consecuencia para B27

`aggTrade` es indispensable: sin él no existen `signed_aggressive_flow`,
`order_flow_imbalance` ni `pressure_to_capacity`, que son el mecanismo entero.

- La preregistración declara el bloqueo como `B27-BLOCK-1` y hace su inicio de
  colección prospectiva **condicional** a que la puerta de cobertura pase.
- `b27flow` falla cerrado: sin cobertura de trades cada evento se abstiene con
  `INSUFFICIENT_TRADE_COVERAGE`, y `liquidation_intensity` ausente se registra
  como faltante, nunca como cero.
- No se modificó `b26engine/collector.py` en esta misión: la reparación correcta
  necesita verificación pública en vivo y una decisión sobre reiniciar la
  instancia única, con la discontinuidad que eso implica en el registro.
