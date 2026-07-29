# Contrato B20 — Autonomous Market Intelligence System

**Estado:** ACTIVE_CANONICAL
**Canónico para:** arquitectura, requisitos y fronteras técnicas B20
**Autoridad:** B20-D01…B20-D08 y mandato USER 2026-07-24
**Última revisión:** 2026-07-24
**Sustituye:** ninguno
**No contiene:** resultados B20 ni demostración de rentabilidad
**Config:** `../../configs/track_b/b20_autonomous_market_intelligence_v1.0.json`
**Base de código:** `76f651c091520d0aa48397e647eba123eb0416ce`
**Claim permitido:** completitud técnica y evidencia operativa observada
**Claim prohibido:** alpha robusto, rentabilidad sostenible o readiness mainnet

## Alcance y fuera de alcance

B20 integra datos públicos realtime, feature store, estado de mercado, ocho
motores homogéneos, régimen, estimadores probabilísticos, ranking global,
portafolio, trade manager, ejecución Demo, reconciliación, observabilidad y
champion–challenger. Reutiliza guards, journal, checkpoint, recuperación y
clientes Demo de B8/B13.

Quedan fuera: mainnet autenticado, dinero real, transferencias, HFT, martingala,
grid, promediar pérdidas, tuning sobre TEST consumido y auto-promoción del
champion sin gate.

## Requisitos normativos

| ID | Requisito | Prueba prevista |
|---|---|---|
| B20-001 | El guard bloquea cualquier request autenticada cuyo host no sea Demo exacto. | `test_b20_safety.py` |
| B20-002 | Process lock y account arbiter impiden campañas incompatibles y fallan cerrados. | `test_b20_safety.py` |
| B20-003 | Scout 30–50 y core 12–20; BTC/ETH siempre presentes. | `test_b20_market.py` |
| B20-004 | WS es primario; REST sólo bootstrap/backfill/reconcile/baja frecuencia, sin busy-loop. | `test_b20_market.py` |
| B20-005 | Se normalizan aggTrade, bookTicker, depth, mark/index/premium/funding, OI, liquidaciones y klines 1m/5m/15m/1h/4h. | `test_b20_market.py` |
| B20-006 | Feature store conserva frescura, integridad y procedencia sin fingir historia ausente. | `test_b20_market.py` |
| B20-007 | Existen exactamente ocho familias con salida homogénea, costos, incertidumbre, invalidación y abstención. | `test_b20_alpha.py` |
| B20-008 | Ablation por familia y agrupación de fuentes correlacionadas evitan doble conteo. | `test_b20_alpha.py` |
| B20-009 | Régimen usa BTC, ETH y agregado del universo; transición/incertidumbre reducen exposición. | `test_b20_models.py` |
| B20-010 | Benchmark logístico, modelo tabular, calibración e intervalo conformal están disponibles; secuencial inicia challenger. | `test_b20_models.py` |
| B20-011 | Toda historia reutilizada se etiqueta `KNOWN_HISTORICAL_DEVELOPMENT`. | `test_b20_models.py` |
| B20-012 | Ranking auditable incluye todos los símbolos, scores, probabilidades, costos, edge, riesgo, decisión y razón. | `test_b20_ranking_portfolio.py` |
| B20-013 | `net_edge` descuenta costos, riesgo, incertidumbre, correlación y liquidez. | `test_b20_ranking_portfolio.py` |
| B20-014 | Portafolio limita beta, correlación, concentración, ES, margen, drawdown, riesgo 3 % y cinco posiciones. | `test_b20_ranking_portfolio.py` |
| B20-015 | Leverage deriva de stop→riesgo monetario→notional→margen; champion no supera 10×. | `test_b20_ranking_portfolio.py` |
| B20-016 | Exits incluyen stop, invalidación, time stop, parcial, runner, trailing ATR/estructura, pérdida de edge y forced-flat. | `test_b20_execution.py` |
| B20-017 | Piramidación sólo añade a ganadores, máximo tres, con nueva confirmación y riesgo agregado válido. | `test_b20_execution.py` |
| B20-018 | Optimizer decide maker/taker/marketable-limit y bloquea si edge ≤ 2× costo esperado. | `test_b20_execution.py` |
| B20-019 | Toda orden usa prefijo B20, exact-once, reconcile antes/después y cierre `reduceOnly`. | `test_b20_execution.py` |
| B20-020 | Órdenes desconocidas, datos stale, gaps, pérdida diaria o drawdown activan halt/kill fail-closed. | `test_b20_safety.py` |
| B20-021 | Champion congelado; challengers shadow, drift, gate de promoción y rollback versionado. | `test_b20_champion.py` |
| B20-022 | CLI incluye preflight/start/status/reconcile/stop/install-service/uninstall-service. | `test_b20_operations.py` |
| B20-023 | Supervisor, heartbeat, recovery, logs rotables, SQLite, métricas y dashboard local operan sin agente. | `test_b20_operations.py` |
| B20-024 | Stress cubre exact-once, restart, stale, gaps, partial, cancel/replace, 429/418, skew, unknown, forced-flat y colisión. | `test_b20_stress.py` |
| B20-025 | P&L económico se separa de stress técnico y siempre muestra bruto, fees, funding, slippage, neto y R. | `test_b20_execution.py` |
| B20-026 | Si B13/B13A siguen activos, preflight clasifica `ACCOUNT_BUSY_SHADOW_ONLY` y no transmite. | `test_b20_safety.py` |

## Interfaces

`MarketEvent` es el sobre normalizado. `FeatureSnapshot` contiene valor,
timestamp, calidad y procedencia. Cada alpha implementa
`evaluate(symbol, state) -> AlphaSignal`. El ranking consume señales y
`ProbabilisticForecast`; el allocator produce `AllocationDecision`; el
execution optimizer produce `ExecutionPlan`; sólo el adapter Demo puede
transmitir tras un `ExecutionPermit` firmado por el arbiter local.

## Persistencia y causalidad

- SQLite en WAL: eventos normalizados, features, rankings, decisiones,
  posiciones, fills, modelos, métricas y heartbeats.
- JSONL hash-chain: permisos de ejecución, órdenes, fills, conciliaciones,
  kills, promociones y rollback.
- Checkpoint atómico enlazado al último hash.
- Eventos se ordenan por `(event_time, sequence)`; late/duplicate se registran,
  gaps no recuperables bloquean el símbolo.
- Features y decisiones sólo usan eventos cerrados o book snapshots con
  timestamp ≤ tiempo de decisión.

## Gate de promoción

Un challenger no modifica automáticamente al champion. La promoción requiere
una decisión explícita y evidencia suficiente: neto tras costos superior,
drawdown no peor, estabilidad por régimen, calibración aceptable, actividad
suficiente, cero violaciones y reconciliación íntegra. Una sola pérdida o
ventana pequeña nunca basta.

## Clasificación técnica

`B20_TECHNICALLY_COMPLETE_DEMO_RUNNING` sólo es válida si todos B20-001…026
pasan, la suite final termina, el validator repo pasa, la cuenta queda
conciliada y el servicio Demo está vivo. Si la cuenta está ocupada por una
campaña preservada, la clasificación máxima es
`B20_TECHNICALLY_COMPLETE_SHADOW_RUNNING_ACCOUNT_BUSY`.
