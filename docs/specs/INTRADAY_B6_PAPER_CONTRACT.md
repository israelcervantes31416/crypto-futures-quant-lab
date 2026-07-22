# Contrato B6 paper local v1 (Track B)

**Estado:** ACTIVE_CANONICAL
**Canónico para:** contrato normativo del sistema paper local B6 v1 (infraestructura, no rentabilidad)
**Autoridad:** acto USER 2026-07-22 que autoriza exclusivamente B6 en modo paper local; cierre científico B5/B5.1 `CLOSED_NO_PASS`
**Última revisión:** 2026-07-22
**Sustituye:** ninguno
**No contiene:** estrategias económicas, evaluación de rentabilidad, VALIDATION/TEST/OOS, testnet, shadow, live, órdenes reales ni dinero real

## Propósito y alcance

B6 paper local v1 es **infraestructura de trading en papel**, reproducible y
determinista, para probar mecánica operativa (ingestión, decisión, órdenes y
fills simulados, posición, riesgo, journal, checkpoint, reconciliación y
recuperación) sobre **datos públicos locales ya existentes** y **fixtures
sintéticos deterministas**. **No es evidencia de rentabilidad** y su resultado
no habilita ningún gate posterior.

La identidad congelada vive en
[`../../configs/track_b/b6_paper_v1.0.json`](../../configs/track_b/b6_paper_v1.0.json)
(schema [`../../schemas/track_b_b6_paper.schema.json`](../../schemas/track_b_b6_paper.schema.json)).
SHA-256 canónico del config congelado:
`2327463141349ac8f0e3538858a9e7d4d15b8f02f6621bb07486b9988e36b3c8`.

Identidad: `paper_system_id=B6-PAPER-LOCAL-V1`, `mode=PAPER_LOCAL`. Todas las
banderas `network_allowed`, `testnet_allowed`, `live_allowed`,
`real_orders_allowed`, `real_money_allowed`, `economic_strategy_allowed`,
`economic_evaluation_allowed`, `validation_consumption_allowed`,
`test_consumption_allowed` y `oos_consumption_allowed` son `false` y no cambian
tras observar resultados operativos.

## Incrementos

- **B6.1 — foundation:** modelos de eventos tipados e inmutables; `ReplayBarSource`
  (solo barras locales, orden estricto por timestamp, 15m BTCUSDT/ETHUSDT, OHLC
  finito/positivo, alineación de intervalo, detección de duplicados y regresiones);
  `DeterministicClock` (avanza solo por eventos replay, UTC); protocolo de estrategia
  (FLAT por defecto; SYNTHETIC_PULSE solo con `--allow-synthetic-test-signal`,
  `economic_strategy=false`); `PaperBroker` (MARKET, decisión al cierre de t, fill al
  open de t+1, sin same-bar, `client_order_id` determinista, sin doble fill, sin
  overwrite); portfolio (`{-1,0,1}`, una posición por símbolo, sin piramidación, sin
  reversal directo, transición de signo vía flat, equity inicial 1); journal JSONL
  append-only con cadena de hash; artefactos con manifest y SHA-256.
- **B6.2 — riesgo y reconciliación:** `RiskEngine` con reglas paper congeladas
  (controles operativos, no parámetros económicos); forced-flat canónico 23:45 UTC
  (offset `85500000` ms, `bar_open_ms % 86400000`); kill switch (manual por archivo y
  automático por pérdida diaria, drawdown, reconciliación fallida y corrupción de
  journal/checkpoint); checkpoint atómico; reconciliación fail-closed; recuperación
  determinista sin duplicar órdenes ni fills.
- **B6.3 — replay end-to-end:** runner determinista que ejecuta los diez escenarios
  obligatorios de infraestructura y publica evidencia.

## Reglas del broker (congeladas)

Órdenes MARKET simuladas; sin limit; sin partial fills; sin IDs de exchange reales;
`client_order_id` determinista; decisión al cierre de `t` y fill al open de `t+1`;
ejecución same-bar prohibida; fee `0.0005` por lado y slippage por lado en bps
(BTCUSDT=1, ETHUSDT=2) solo para simulación; una orden no puede llenarse dos veces;
sin overwrite de artefactos.

## Reglas de riesgo (congeladas, controles operativos)

`max_abs_position_per_symbol=1`, `max_open_symbols=2`, `max_gross_exposure=2`,
`max_orders_per_symbol_per_day=8`, `max_total_orders_per_day=12`,
`max_daily_realized_loss_fraction=0.02`, `max_drawdown_fraction=0.05`,
`required_forced_flat_utc=23:45`, `stale_after_intervals=2`,
`gap_tolerance_intervals=0`, `reject_nonfinite_values=true`,
`reject_duplicate_events=true`, `reject_out_of_order_events=true`. Ante breach:
bloquear nuevas entradas, registrar `reason_code`, activar kill switch cuando
corresponda, preservar la capacidad de cerrar exposición y nunca aumentar riesgo
durante kill switch. Una entrada paper ya aceptada pero aún pendiente se rechaza
antes del fill si el kill switch está activo; una orden que reduce exposición
permanece permitida.

## Forced-flat, kill switch, checkpoint, reconciliación y recuperación

- **Forced-flat:** ninguna exposición cruza el día UTC; sin nuevas entradas en la
  barra de forced-flat; orden de cierre idempotente; overnight = 0.
- **Kill switch:** activación manual por archivo local configurable y automática por
  pérdida diaria, drawdown, reconciliación fallida o corrupción de journal/checkpoint;
  bloquea entradas, permite reducir riesgo, estado persistente, sin reactivación
  automática silenciosa.
- **Checkpoint:** atómico, con run_id, último sequence_number y event_hash, último bar
  por símbolo, órdenes abiertas, fills conocidos, posiciones, P&L diario, equity,
  high-water mark, estado del kill switch y contadores diarios.
- **Reconciliación:** compara posición derivada de fills vs almacenada, órdenes
  aceptadas vs fills/rechazos/abiertas, unicidad de IDs, identidad de corrida,
  journal vs checkpoint, P&L/equity, forced-flat y
  contadores; ante mismatch: `RECONCILIATION_FAIL`, halt fail-closed y kill switch.
- **Recuperación:** carga y verifica el snapshot/hash del config y la identidad
  completa del input, verifica journal y cadena de hash, valida que el checkpoint
  pertenezca a la corrida y a una secuencia/hash del journal, reproduce eventos
  posteriores, reconstruye estado, reconcilia
  y continúa desde el siguiente bar sin repetir orden ni fill. Un hash de config
  distinto impide reanudar.

## Modelo de eventos

Entidades tipadas e inmutables: `MarketBar`, `StrategyDecision`, `OrderIntent`,
`PaperOrder`, `PaperFill`, `PositionState`, `RiskDecision`, `EngineEvent`,
`CheckpointState`, `ReconciliationResult`. Cada evento lleva `schema_version`,
`run_id`, id determinista, timestamp UTC, símbolo cuando aplica, `reason_code` y
payload validable. Tipos de evento: `BAR_RECEIVED`, `BAR_ACCEPTED`, `BAR_DUPLICATE`,
`BAR_REJECTED`, `SIGNAL_CREATED`, `ORDER_INTENT_CREATED`, `ORDER_ACCEPTED`,
`ORDER_REJECTED`, `FILL_CREATED`, `POSITION_CHANGED`, `RISK_BLOCK`, `FORCED_FLAT`,
`KILL_SWITCH_ACTIVATED`, `CHECKPOINT_WRITTEN`, `RECOVERY_COMPLETED`,
`RECONCILIATION_PASS`, `RECONCILIATION_FAIL`, `RUN_COMPLETED`, `RUN_HALTED`.

## Artefactos

Cada corrida escribe bajo una ruta gitignored `data/track_b/b6paper/runs/<run_id>/`:
`config.snapshot.json`, `input_reference.json`, `events.jsonl`, `orders.csv`,
`fills.csv`, `positions.csv`, `run_summary.json` y `run_manifest.json`. Escrituras
atómicas, rutas relativas seguras, SHA-256 y tamaños, manifest publicado al final.

## Escenarios B6.3

`SCENARIO_FLAT_PUBLIC_REPLAY`, `SCENARIO_SYNTHETIC_LIFECYCLE`,
`SCENARIO_DUPLICATE_EVENT`, `SCENARIO_GAP_AND_OUT_OF_ORDER`,
`SCENARIO_CRASH_AFTER_ORDER_ACCEPTED`, `SCENARIO_CRASH_AFTER_FILL`,
`SCENARIO_KILL_SWITCH`, `SCENARIO_FORCED_FLAT`, `SCENARIO_RECONCILIATION_FAILURE`,
`SCENARIO_DETERMINISM`. B6 paper local v1 solo puede declararse COMPLETE si todos
pasan.

## Prohibiciones

MUST NOT: clientes autenticados, REST de órdenes, WebSocket privado, listen keys,
endpoints de cuenta, retiros, adaptadores de órdenes de exchange, secretos ni
variables de claves API; red, testnet, shadow conectado, live, órdenes reales o
dinero real; nuevas estrategias económicas, búsqueda de alpha, backtests de
selección, VALIDATION, TEST u OOS. No se afirma rentabilidad ni readiness para
dinero real, testnet o producción.

## Distinción de cierre

`B6_PAPER_LOCAL_COMPLETE` (infraestructura verificada) es distinto de
`B6_TESTNET_BLOCKED` (no autorizado, no iniciado). El siguiente paso no queda
autorizado automáticamente.
