# B27 — contrato de datos

**Estado:** ACTIVE_CONTRACT
**Canónico para:** qué datos consume B27, con qué relojes y con qué reglas de
rechazo
**Autoridad implementada:** [`b27flow/contracts.py`](../../../b27flow/contracts.py),
[`b27flow/reader.py`](../../../b27flow/reader.py)
**Última revisión:** 2026-07-29
**No contiene:** economía, promoción, órdenes ni acceso autenticado

## 1. Fuente

Única fuente admitida: los segmentos gzip JSONL que escribe el colector público
B26, esquema de fila `b26-shadow-event-v1`. B27 no abre conexiones: no importa
ningún cliente de red y una prueba estática lo verifica.

## 2. Relojes

| Campo | Origen | Uso permitido |
|---|---|---|
| `exchange_time_ms` | venue | **único** reloj que decide pertenencia a una ventana, orden causal y disponibilidad de features |
| `receive_time_ns` | máquina local | diagnóstico, latencia de publicación, salud de la colección |
| `latency_ms` | derivado | diagnóstico |

Una fila sin `exchange_time_ms` no se puede situar en el reloj del exchange y se
**rechaza**; no se sustituye por el reloj local.

## 3. Reglas de aceptación de filas

1. `schema` debe ser exactamente `b26-shadow-event-v1`.
2. El tipo de evento debe pertenecer al mapa conocido: `aggTrade`, `bookTicker`,
   `depthUpdate`, `forceOrder`, `markPriceUpdate`, `openInterest`,
   `premiumIndexRest`.
3. `symbol` no vacío.
4. `exchange_time_ms` presente.
5. Ninguna fila con `exchange_time_ms` dentro del intervalo prospectivo de
   confirmación puede leerse: el lector lanza `B27SealedPartitionError`.

## 4. Streams requeridos y opcionales

| Clase | Streams | Comportamiento si falta |
|---|---|---|
| Requeridos | `aggTrade`, `bookTicker`, `depth` | abstención del evento; nunca imputación |
| Opcionales | `forceOrder`, `markPrice`, `openInterest`, `premiumIndex` | feature marcada como faltante, distinta de cero |

## 5. Frescura

| Entrada | Antigüedad máxima en el borde |
|---|---|
| `bookTicker` | 2 000 ms |
| `depthUpdate` | 2 000 ms |
| `openInterest` | 900 000 ms |
| `premiumIndexRest` | 900 000 ms |

Excedida la cota, el evento se abstiene con `STALE_BOOK` (libro) o marca la
feature como faltante (REST).

## 6. Integridad de secuencia

El lector reconstruye la continuidad de `depthUpdate` con `U`, `u` y `pu`. Una
discontinuidad **invalida el libro de ese símbolo** y todo evento posterior se
abstiene con `DEPTH_SEQUENCE_GAP` hasta que una resincronización explícita
restablece la secuencia. No hay recuperación silenciosa.

## 7. Particiones prospectivas

| Partición | Intervalo UTC | Estado |
|---|---|---|
| Pre-colección | antes de 2026-07-31T00:00Z | no evaluable |
| Desarrollo | 2026-07-31T00:00Z → 2026-08-28T00:00Z | legible |
| Embargo | 2026-08-28T00:00Z → 2026-08-28T04:00Z | legible, no evaluable |
| Confirmación | 2026-08-28T04:00Z → 2026-09-25T04:00Z | **SELLADA, intacta** |

No existe registro de apertura. VALIDATION, TEST y OOS de B24/B25 no se tocan:
B27 no lee esos datasets.

## 8. Missingness

Tres estados distintos, nunca colapsados: valor observado, valor ausente por
frescura, y stream no recolectado. El registro de decisión lleva la lista
`missing_features` de cada evento.
