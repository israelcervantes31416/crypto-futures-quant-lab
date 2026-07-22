# Cierre B6 paper local v1 (Track B)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** dictamen de cierre de B6 paper local v1 (infraestructura verificada, no rentabilidad)
**Autoridad:** acto USER 2026-07-22 que autoriza exclusivamente B6 paper local; runner determinista B6.3 y evidencia machine-readable
**Última revisión:** 2026-07-22
**Sustituye:** ninguno
**No contiene:** rentabilidad, evaluación económica, estrategias nuevas, VALIDATION/TEST/OOS, testnet, shadow, live, órdenes reales ni dinero real

## Dictamen

**B6 PAPER LOCAL v1 COMPLETE.** Los tres incrementos están implementados y
verificados sobre replay determinista local. El escenario canónico
`SCENARIO_FLAT_PUBLIC_REPLAY` consume barras públicas TRAIN reales ya existentes;
los fixtures sintéticos quedan limitados a las pruebas mecánicas que los declaran
explícitamente:

- **B6.1 foundation:** modelos de eventos, replay, reloj determinista, estrategia
  (FLAT/SYNTHETIC_PULSE), broker simulado, portfolio, journal con cadena de hash y
  artefactos con manifest.
- **B6.2 riesgo y reconciliación:** RiskEngine con controles operativos congelados,
  kill switch (manual y automático, persistente), checkpoint atómico, reconciliación
  fail-closed y recuperación determinista basada en el journal.
- **B6.3 replay end-to-end:** los diez escenarios obligatorios de infraestructura
  pasan (`all_scenarios_pass=true`, `state=COMPLETE`).

Evidencia machine-readable:
[`../evidence/B6_PAPER_LOCAL_V1_RESULT_2026-07-22.json`](../evidence/B6_PAPER_LOCAL_V1_RESULT_2026-07-22.json)
(`schema=track-b-b6-paper-local-v1-result`). Config congelado SHA-256
`2327463141349ac8f0e3538858a9e7d4d15b8f02f6621bb07486b9988e36b3c8`.

## Escenarios verificados

`SCENARIO_FLAT_PUBLIC_REPLAY` (cero órdenes/fills sobre una ventana fija de barras
públicas locales TRAIN reales),
`SCENARIO_SYNTHETIC_LIFECYCLE` (ciclo LONG→flat→SHORT→flat),
`SCENARIO_DUPLICATE_EVENT` (duplicado sin efecto),
`SCENARIO_GAP_AND_OUT_OF_ORDER` (halt fail-closed),
`SCENARIO_CRASH_AFTER_ORDER_ACCEPTED` (reinicio con exactamente un fill),
`SCENARIO_CRASH_AFTER_FILL` (reconstrucción por journal sin repetir fill),
`SCENARIO_KILL_SWITCH` (bloqueo de entradas, cierre y persistencia),
`SCENARIO_FORCED_FLAT` (cierre 23:45 UTC, overnight cero),
`SCENARIO_RECONCILIATION_FAILURE` (mismatch detectado, halt y kill switch),
`SCENARIO_DETERMINISM` (hashes de contenido idénticos en dos corridas).

## Input público canónico del escenario FLAT

- `source_kind=PUBLIC_LOCAL_TRAIN_BARS`, `public_real_bars_used=true` y
  `builtin_fixture_used=false`; no existe fallback sintético.
- Dataset `b34_analytic_d2c50179e5ff5fcf61fa`; manifest SHA-256
  `2d4d2f4fe12557b24e829bbc333a70042e04cd14adcf5ed0baa9d44c8b51d52c`.
- Split `TRAIN`, símbolos `BTCUSDT`/`ETHUSDT`, intervalo `15m`; ventana de
  `2026-01-19T00:00:00Z` a `2026-01-19T01:45:00Z` por `bar_open`, ocho barras
  por símbolo y dieciséis totales.
- Fuentes relativas `bars/BTCUSDT_15m.csv` (4,601,440 bytes, SHA-256
  `cbf91c00ede897434bd37f708f232ee1af2653b131dba67838ded81e924f8d50`) y
  `bars/ETHUSDT_15m.csv` (4,576,160 bytes, SHA-256
  `d54ad17b99daf0f1b4e7fc64ac68f194346db29114f962049e274a4fdfe2955e`).
- `input_reference.json` registra identidades relativas y el método no sensible
  `data_root_resolution=REPOSITORY_DEFAULT_B34_OUTPUT_ROOT`; no publica una ruta
  privada absoluta.

## Invariantes de seguridad

`economic_strategy_used=false`, `economic_evaluation_performed=false`,
`public_real_bars_used=true`, `builtin_fixture_used=false`,
`validation_consumed=false`, `test_consumed=false`, `oos_consumed=false`,
`network_used=false`, `testnet_used=false`, `live_used=false`,
`real_orders_sent=false`, `real_money_used=false`.

## Distinción explícita de estado

- **`B6_PAPER_LOCAL_COMPLETE`**: la infraestructura paper local está verificada.
- **`B6_TESTNET_BLOCKED`**: testnet **no está autorizado ni iniciado**.

El resultado de B6 **no constituye evidencia de rentabilidad** ni readiness para
dinero real, testnet o producción. B5 y B5.1 permanecen `CLOSED_NO_PASS` con nueve
candidatos consumidos y cero `TRAIN_SCREEN_PASS`; VALIDATION/TEST/OOS siguen
sellados. El siguiente paso (shadow conectado, testnet, live) **no queda
autorizado automáticamente** y requiere un acto USER nuevo y separado.
