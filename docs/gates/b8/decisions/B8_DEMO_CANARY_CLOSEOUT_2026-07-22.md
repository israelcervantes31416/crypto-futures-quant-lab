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

## HECHO — Halt del canary manual 2026-07-23: `RiskError`, intento NO consumido

El USER ejecutó una vez `python -m b8realtime.cli --mode demo-canary
--arm-demo-canary` y obtuvo `B8_DEMO_HALTED reason=RiskError` (run
`b8-shadow-20260723T061650Z`). Diagnóstico fail-closed:

- **Clasificación: A — PREFLIGHT_NOT_CONSUMED.**
- **Causa exacta:** `RiskError("MINIMUM_NOTIONAL_EXCEEDS_HARD_CAP")` en
  `b8realtime/risk.py:61` (`minimum_demo_quantity`), invocada desde
  `demo_orders.py::run_canary → minimum_quantity` — **antes** de
  `risk.authorize`, de generar `clientOrderId` y de `submit`.
- **Condición que falló:** el filtro `MIN_NOTIONAL` de BTCUSDT en el venue Demo
  es **50 USDT**, superior al hard cap congelado de **25 USDT**: la condición
  `50 ≤ notional ≤ 25` es imposible a cualquier precio. Cálculo observado
  (público, no sensible): markPrice 65 685, minQty 0.0001, stepSize 0.0001 →
  qty mínima 0.0008 BTC → notional **52.55 USDT > 25**. Los mocks previos con
  minNotional=5 ocultaban la inviabilidad.
- **Intento NO consumido:** 0 órdenes enviadas, 0 `clientOrderId` generados,
  kill switch **nunca** activado, journals del run vacíos, y el readonly
  posterior (`b8-shadow-20260723T061930Z`, `COMPLETE`) confirmó BTC/ETH = 0 y
  0 open orders. El `exact_once_ledger.json` **no existe por diseño** (el
  exact-once es en memoria + `clientOrderId` determinista + no-reenvío), no por
  corrupción: su ausencia es la esperada.
- El guard funcionó exactamente como debía (fail-closed antes de tocar el
  exchange con una orden).

## DECISIÓN — Cambio autorizado de símbolo: BTCUSDT → ETHUSDT (2026-07-23)

Por decisión humana explícita del 2026-07-23 (opción recomendada aceptada), el
símbolo del canary pasa a **ETHUSDT**, que sí cabe bajo el hard cap:
minNotional 20 → qty mínima 0.011 ETH ≈ **21.15 USDT ≤ 25** (robusto mientras
ETH < ~5 000 USD). Cambios mínimos (`B8.4-SYMBOL-ETHUSDT`):

- `configs/track_b/b8_realtime_shadow_demo_v1.0.json`: `demo.symbol=ETHUSDT`;
  refreeze SHA-256 `2e98846d01f92d8a563ea04df65b8f90dad06e69c3a9631d21092c043e57d357`.
- `run_canary` parametrizado por símbolo (allowlist {BTCUSDT, ETHUSDT}); el
  runtime lo toma del config congelado.
- **Sin cambios**: hard cap 25, leverage 1, margin ISOLATED, reduceOnly,
  exact-once, host-pinning, redirects, ni ningún guard fail-closed.
- Tests nuevos reproducen el halt con los filtros reales de BTCUSDT y prueban
  que **ninguna orden sale antes de superar todos los controles**.

El comando manual único del USER no cambia:

```bash
python -m b8realtime.cli --mode demo-canary --arm-demo-canary
```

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
