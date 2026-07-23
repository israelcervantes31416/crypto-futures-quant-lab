# Contrato B8 realtime shadow y Binance Demo v1

**Estado:** ACTIVE_CANONICAL
**Canónico para:** infraestructura realtime pública y Binance Futures Demo sin dinero real
**Autoridad:** mandato USER 2026-07-22
**Última revisión:** 2026-07-22
**Sustituye:** definición anterior de B8 como capital real mínimo
**No contiene:** estrategia económica, alpha, VALIDATION/TEST/OOS, mainnet autenticado, live ni dinero real

## Identidad y frontera

`B8-REALTIME-SHADOW-DEMO-V1` admite exclusivamente `REPLAY`,
`SHADOW_PUBLIC_REALTIME`, `DEMO_READONLY` y `DEMO_CANARY`. El modo por defecto
es shadow público con `FLAT`. `SYNTHETIC_CANARY` es una señal mecánica de prueba,
requiere flag explícito y nunca produce métricas económicas.

El config machine-readable está en
[`../../configs/track_b/b8_realtime_shadow_demo_v1.0.json`](../../configs/track_b/b8_realtime_shadow_demo_v1.0.json)
y su schema en
[`../../schemas/track_b_b8_realtime_shadow_demo.schema.json`](../../schemas/track_b_b8_realtime_shadow_demo.schema.json).
SHA-256 canónico: `2e675737f95ccb2d786ccae8c765e0d46b3f76397d9244ccf133127fd5d0cb0c`.

## Endpoints congelados y fuentes oficiales

- Mainnet REST público: `https://fapi.binance.com`.
- Mainnet market WebSocket: `wss://fstream.binance.com/market/stream`.
- Demo REST: `https://demo-fapi.binance.com`.
- Demo WebSocket base: `wss://demo-fstream.binance.com`.

La documentación oficial vigente separa streams `market` y `public`; B8 usa la
ruta documentada `/market/stream` para klines. El catálogo REST muestra además
un host testnet legado, pero el apartado oficial **Testnet API Information**
define `demo-fapi.binance.com`; B8 permite solo ese host y no hace fallback.
Referencias: [General Info](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/general-info),
[market streams](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/ws-streams/market),
[REST trade](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade),
[REST account](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/account) y
[User Data Streams](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/user-data-streams).

## Reglas normativas

- Mainnet admite únicamente datos públicos sin API key ni firma. No existe
  adaptador de órdenes mainnet ni modo live.
- Demo autenticado usa únicamente `BINANCE_DEMO_API_KEY` y
  `BINANCE_DEMO_API_SECRET`, HMAC-SHA256, reloj sincronizado y host fijo.
- El cliente Demo usa un opener explícito sin redirects. Todo HTTP 3xx se
  rechaza antes de construir una segunda request, aunque `Location` sea
  relativo, conserve host o cambie host/esquema/puerto/ruta. El evento deja el
  cliente `HALTED`; la evidencia de seguridad conserva solo código HTTP,
  presencia de `Location` y estado, nunca URL/query autenticada, API key,
  firma ni listenKey.
- Solo klines 1m cerradas, válidas y consecutivas alimentan decisiones; 15m se
  agrega internamente. Duplicados, regresiones, eventos stale y gaps no
  reconciliados bloquean entradas y arman el kill switch.
- El clock gate admite como máximo 3 s de offset medido y corrige timestamps
  contra server time; permanece por debajo de `recvWindow=5 s`.
- Un 503/timeout de estado desconocido nunca provoca reenvío ciego: primero se
  consulta por `origClientOrderId`, se reconcilia REST/stream y, si persiste la
  ambigüedad, se detiene.
- `DEMO_CANARY` exige arm explícito, confirmación local, cuenta one-way, cero
  posiciones/órdenes, stream privado saludable, leverage 1, notional máximo 25
  Demo USDT, una apertura MARKET y cierre `reduceOnly` obligatorio.
- Toda corrida termina flat o `HALTED`; no se inicia un segundo canary.

## Trazabilidad

| Requisito | Autoridad/evidencia | Implementación | Prueba |
|---|---|---|---|
| B8-RT-001 — allowlist y mainnet público-only | mandato + General Info | `b8realtime.config/rest_client` | endpoint/mainnet guards |
| B8-RT-002 — barras cerradas y 1m→15m causal | market stream schema | `events/bar_builder` | kline/aggregate tests |
| B8-RT-003 — reconnect/gap/stale fail-closed | mandato | `market_stream/gap_recovery/supervisor` | fault tests |
| B8-DM-001 — credenciales Demo y HMAC | General Info | `demo_auth/demo_rest` | signing/redaction tests |
| B8-DM-002 — idempotencia y UNKNOWN | HTTP 503 contract | `demo_orders/demo_reconcile` | no-blind-retry tests |
| B8-DM-003 — canary mínimo forced-flat | mandato | `demo_orders/risk` | canary mock tests |
| B8-DM-004 — redirects bloqueados sin fuga y HALT persistente | mandato de remediación USER 2026-07-22 | `demo_rest/config` | dos servidores HTTP reales, sink cero, 3xx/downgrade/allowlist |
| B8-GT-001 — OOS y economía sellados | cierre B7 + mandato | config/CLI/validator | gate tests |

## Resultado permitido

Sin credenciales Demo, el máximo cierre es `SHADOW_COMPLETE_DEMO_READY`; Demo
autenticado queda `NOT_EXECUTED`. Ningún resultado de B8 demuestra rentabilidad,
production readiness ni readiness para dinero real.
