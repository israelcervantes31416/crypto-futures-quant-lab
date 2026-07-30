# B27 — protocolo shadow de cero órdenes

**Estado:** ACTIVE_CONTRACT
**Canónico para:** cómo B27 emite decisiones shadow sin transmitir nada
**Autoridad implementada:** [`b27flow/shadow.py`](../../../b27flow/shadow.py),
[`b27flow/decision.py`](../../../b27flow/decision.py)
**Última revisión:** 2026-07-29
**No contiene:** órdenes, Demo, mainnet, credenciales ni endpoints autenticados

## 1. Invariantes

| Invariante | Cómo se garantiza |
|---|---|
| cero órdenes | el paquete no tiene cliente de red; `ShadowRunner` no expone ningún método cuyo nombre implique enviar, firmar o cancelar; cada fila lleva `orders_transmitted: 0` |
| cero endpoints autenticados | escaneo estático de `b27flow/*.py` contra 17 tokens ensamblados por fragmentos: esquemas de URL seguros, clientes de socket/HTTP/WebSocket, cabeceras y parámetros de credencial, y las rutas REST de órdenes, leverage y tipo de margen |
| cero credenciales | no hay lectura de entorno, archivo de secretos ni proveedor de credenciales |
| datos públicos únicamente | la entrada son los segmentos del colector público B26 |

## 2. Decisión

- Regla congelada: `score = 0.5·z(order_flow_imbalance) + 0.5·z(pressure_to_capacity)`.
- `LONG` si `score ≥ θ`, `SHORT` si `score ≤ −θ`, `FLAT` en cualquier otro caso.
- Variantes declaradas: θ ∈ {0.75, **1.0**, 1.25}; la primaria es `B27-V2` (θ = 1.0).
- Identidad determinista: `decision_id = blake2b(variant, symbol, boundary, features)`.
  La misma entrada produce siempre el mismo id y la misma fila.
- Razones de abstención registradas: `MISSING_REQUIRED_FEATURE`, `STALE_BOOK`,
  `DEPTH_SEQUENCE_GAP`, `SPREAD_TOO_WIDE`, `INSUFFICIENT_TRADE_COVERAGE`,
  `WARMUP_INCOMPLETE`, `HORIZON_CROSSES_DAY_BOUNDARY`, `SCORE_BELOW_THRESHOLD`,
  `SEALED_PARTITION`.

## 3. Journaling y durabilidad

- `b27-shadow-journal.jsonl`: una fila por decisión, append-only, `flush` +
  `fsync` por registro.
- `b27-shadow-ledger.jsonl`: una fila por round trip cerrado, mismo régimen.
- Reinicio: el runner recarga los `decision_id` ya escritos y **no duplica**.
  Probado reejecutando el mismo conjunto de decisiones tras reinstanciar.
- Replay: releer el journal es puro; dos lecturas son idénticas.

## 4. Costos conservadores

Aplicados sobre referencias públicas observables, ambos lados, taker:

| Componente | Valor congelado |
|---|---|
| Fee | 0.05 % por lado |
| Medio spread | el observado en la referencia de entrada y de salida |
| Slippage adicional | 1 bp por lado |
| Proxy de impacto | 0.5 bp por lado |
| Funding | tasa firmada por lado en cada timestamp de funding dentro de la ventana |
| Notional | 250 USDT por decisión, leverage 1× |

No se asume ningún fill maker. Si falta la referencia de entrada o de salida, el
round trip queda `UNSETTLED_MISSING_REFERENCE`.

## 5. Contabilidad de fin de día

`end_of_day_accounting(day)` reconcilia journal y ledger del día UTC y reporta
decisiones, accionables, abstenciones, round trips liquidados, gross, costo, net,
`open_positions_at_day_end = 0`, `orders_transmitted = 0` y el SHA-256 de la
preregistración. Una prueba verifica que el neto del día es exactamente gross
menos costos y que no queda posición abierta.

## 6. Lo que este protocolo no hace

- No declara PASS económico: la colección prospectiva no ha comenzado y el stream
  de trades está bloqueado.
- No abre la partición prospectiva de confirmación; el lector falla cerrado.
- No se integra todavía en el runtime B21.3.4: esa integración necesita mandato
  propio y hereda la prohibición de posiciones overnight.
