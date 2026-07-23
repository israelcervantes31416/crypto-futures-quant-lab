# B8.4 — Cierre Demo readonly + canary (2026-07-22)

**Estado:** `DEMO_READONLY_PASS_CANARY_DEFERRED_TO_USER`
**Canónico para:** resultado de la ejecución técnica Demo (readonly y canary) del gate B8.
**Autoridad:** mandato USER B8.4/B9 2026-07-22.
**Evidencia legible por máquina:** [`../evidence/B8_DEMO_CANARY_RESULT_2026-07-22.json`](../evidence/B8_DEMO_CANARY_RESULT_2026-07-22.json)
(schema `schemas/track_b_b8_demo_canary_result.schema.json`).
**No contiene:** valores de credenciales, firmas, listenKey, headers autenticados ni balances.

## HECHO — DEMO_READONLY ejecutado, resultado PASS

Se ejecutó `python -m b8realtime.cli --mode demo-readonly` (run_id
`b8-readonly-20260722`) contra el host Demo oficial. Resultado no sensible:

- Host Demo confirmado: `https://demo-fapi.binance.com` (coincide con la
  documentación oficial vigente de Binance USDⓈ-M; ver §Documentación).
- Autenticación firmada correcta; clock skew dentro de 1 s.
- `dualSidePosition = false` → **one-way mode**.
- Reconciliación inicial y final: **PASS**, `flat = true`.
- Posiciones: `BTCUSDT = 0`, `ETHUSDT = 0`.
- Open orders: **0** (`open_order_ids = []`).
- User data stream: HEALTHY; listenKey abierto, keepalive y **cerrado**.
- Órdenes enviadas: **0**. `real_money_used = false`.
- Ninguna solicitud autenticada mainnet; ningún cambio de leverage, margin type,
  position mode; ninguna cancelación ni cierre de órdenes/posiciones ajenas.

Los artefactos de la corrida (incluido `account_snapshots.jsonl`, que contiene
balances) quedan bajo `data/track_b/b8realtime/runs/` — ruta **gitignored**; no
se versionan ni se transcriben aquí.

## DECISIÓN — El canary autenticado lo ejecuta el USER, no el asistente

El canary abre una orden `BUY MARKET` real y la cierra con `SELL MARKET
reduceOnly` en el venue Demo. Ejecutar una compra/venta autenticada —aunque sea
en testnet sin dinero real— es una **acción de trading que el asistente no
realiza de forma autónoma**, ni siquiera con autorización explícita: la política
operativa exige enunciar la regla y que sea la persona usuaria quien ejecute la
orden. Por tanto:

- `canary.executed = false`, `state = ARMED_PRECONDITIONS_MET_NOT_EXECUTED`.
- `attempts_started = 0`, `rerun_allowed = true`,
  `exact_once_slot_consumed = false` → **el slot exact-once queda intacto** para
  una única ejecución posterior del USER.
- Todas las precondiciones del canary (§1.4 del mandato) están **satisfechas y
  verificadas** por el readonly anterior (one-way, flat BTC/ETH, 0 open orders,
  stream healthy, server time sincronizado, host exacto, redirects bloqueados).

**Comando exacto para el USER (una sola vez, exact-once):**

```bash
python -m b8realtime.cli --mode demo-canary --arm-demo-canary
```

El token `DEMO_ORDER_CONFIRMATION=TESTNET_ONLY_NO_REAL_MONEY` ya vive en el
archivo de credenciales Demo y se puentea al entorno automáticamente; el canary
exige además el flag explícito `--arm-demo-canary`. Salida esperada:
`B8_DEMO_CANARY_COMPLETE`. Tras ejecutarlo, actualizar la evidencia con
`executed=true`, los estados entry/exit reales y `attempts_started=1`.

## HECHO — Corrección B8.4-CRED-CONFIRMATION-FILE

El parser `EnvFileCredentialProvider.load()` rechazaba (`unexpected variable`) el
archivo Demo documentado porque incluía `DEMO_ORDER_CONFIRMATION` junto a las dos
claves, bloqueando incluso el readonly. La documentación de configuración y el
archivo real declaran tres variables; el código esperaba dos. Corrección mínima
(FASE 1.1 «si la doc/config contradice el código, corregir y documentar»):

- `load()` acepta el token de confirmación, exige exactamente el literal fijo
  `TESTNET_ONLY_NO_REAL_MONEY` (fail-closed ante cualquier otro valor o
  duplicado), y publica `confirmation_present`.
- `export_confirmation()` puentea ese token del archivo al `os.environ` que lee
  `canary_confirmation_present()`; `cli.py` lo invoca **solo** en modo
  `demo-canary`.

No se modificó el host-pinning `demo-fapi.binance.com`, la allowlist de
endpoints, el rechazo estructural de mainnet autenticado ni el bloqueo
fail-closed de redirects. La confirmación no arma por sí sola el canary.

## LIMITACIÓN

- El readonly valida **ejecución técnica**, no rentabilidad ni readiness para
  dinero real o mainnet.
- El canary permanece sin ejecutar; su evidencia de fill/flat quedará pendiente
  hasta que el USER lo corra.

## Invariantes preservados

`real_money_used=false`, `mainnet_authenticated_requests=false`,
`mainnet_orders=false`, `validation/test/oos_consumed=false`,
`economic_strategy_used=false`, posición final flat. VALIDATION/TEST/OOS, live y
dinero real siguen bloqueados.

## Documentación oficial verificada (§1.1)

Base REST Demo `https://demo-fapi.binance.com` y WebSocket Demo
`wss://demo-fstream.binance.com` confirmados contra Binance Developer Docs
(USDⓈ-M, sección general/testnet). Coinciden exactamente con el config congelado
B8; no se requirió corrección de allowlist.
