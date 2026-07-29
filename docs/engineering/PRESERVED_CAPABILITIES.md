# Capacidades preservadas

Este inventario separa capacidad técnica, baseline metodológica y resultado
económico. “Preservado” no significa “autorizado para ejecutar”.

## A. B21.3 scheduler/runtime base

- Commit de cierre: `0ba96aef84bcb5a6842aaa55e40d54ae9db2bea8`.
- Código: `b21_3bot/scheduler.py`, `runtime.py`, `service.py`, `state.py`,
  `market.py`, `execution.py`, `safety.py`.
- Funciones: `ClosedBarScheduler.reserve/complete/recover_gap`,
  `ExchangeClock.sync`, `Runtime.run`, `service.start/stop/supervise`,
  `Journal.append/verify`, `Checkpoint.write/load`, `reconcile_account`.
- Dependencias reales: B21.2 → B20 → B13 → B8.
- Estado: preservado dentro de la baseline técnica; ejecución inactiva.

## B. B21.3.1 lifecycle

- Rango: `01704900…1241f143`; recuperación:
  `archive/claude-b21-3-1-lifecycle`.
- Código: `intent.py`, `replay.py`, más wiring en `runtime.py`,
  `risk_analytics.py`, `strategy.py`, `dashboard.py`.
- Funciones: `IntentResolver.resolve`, `PositionBook.apply_plan`,
  `LifecycleReplay.step`, `compare_matrices`.
- Pruebas: `test_b21_3_1_adversarial_lifecycle.py`,
  `test_b21_3_1_lifecycle_recovery.py`,
  `test_b21_3_1_replay_parity.py`, `test_b21_3_1_risk_wiring.py`,
  `test_b21_3_1_status_projection.py`, `test_b21_3_1_evidence_isolation.py`.
- Evidencia: `docs/gates/b21_3_1/evidence/`.

## C. B21.3.2 autonomous runtime y fill durable

- Rango: `625169da…3c0f6d16`; recuperación:
  `archive/claude-b21-3-2-autonomous-runtime`.
- Preserva autoridad única del intent, hard gates agregados, crash-window con
  journal autoritativo, protección, `RESIZE_DOWN`, replay económico, probe
  lifecycle y confirmación durable cuando `executedQty="0"`.
- Commit defect-fix clave: `e8276d8c` evita interpretar el ack cero como
  ausencia de reducción.
- Código: `execution.py`, `lifecycle.py`, `intent.py`, `replay.py`,
  `runtime.py`, `safety.py`, `state.py`, `service.py`.
- Funciones: `LifecycleBook.apply_cumulative_fill`, `FillTracker.apply`,
  `DemoAdapter.resolve_unknown/fill_delta`, `Runtime.run_hold_probe`,
  `EconomicReplay.settle_resizes`.
- Pruebas: `test_b21_3_2_intent_authority.py`, `crash_window.py`,
  `economic_parity.py`, `hold_probe.py`, `protection.py`, `resize.py`,
  `risk_hard_gates.py`, `safety_wiring.py`, `checkpoint_material.py`.
- Estado: capacidad técnica preservada; campaña económica no activa.

## D. B21.3.3 accounting/campaign

- Rango: `5a611f0a…24b9384b`; recuperación:
  `archive/claude-b21-3-3-accounting`.
- Código: `accounting.py`, `migration.py` y wiring en runtime/state/telemetry.
- Funciones: `AccountAttributionLedger.reconcile`,
  `PartialRealizationEvent.compute`, `StrategyLedger`,
  `CampaignBoundary.seal`, `dual_reconciliation`,
  `ReconciliationLatch`, `migrate_journal`.
- Pruebas: `test_b21_3_3_contamination_reproduction.py`,
  `campaign_integrity.py`, `dual_binding.py`, `migration*.py`,
  `partial_exactly_once.py`, `resize_close_identity.py`,
  `runtime_wiring.py`, `seal_campaign.py`.
- Evidencia: `docs/gates/b21_3_3/evidence/`.

## E. B21.3.4 resilience

- Commit: `ba79b8b8…`; tag:
  `archive/claude-b21-3-4-resilience`.
- Clasificación: `CANONICAL_TECHNICAL_RUNTIME_BASELINE`.
- Preserva single-writer, identidad PID+start-time, locks, journal/checkpoint
  recovery, scheduler durable, cutover y runbook.
- Prueba principal: `tests/test_b21_3_4_single_writer_recovery.py`.
- Evidencia: `docs/gates/b21_3_4/`.

## F. B22 tooling histórico

- Commit/tag: `8aa4ef21…` /
  `archive/claude-b22-research-tooling`.
- Herramientas útiles: gobierno TRAIN, folds, costos, features, forecast,
  backtest, métricas, políticas, judge y sentinels.
- Código histórico: `b22lab/`; prueba `test_b22_laboratory.py`.
- Estado: histórico `NO_PASS`; alcanzable mediante merge genealógico y
  recuperable también por tag/bundle. No es motor activo.

## G. B25 baseline estadística

- Commit/tag: `d642cb2c…` /
  `archive/claude-b25-statistical-engine`.
- Clasificación: `CANONICAL_STATISTICAL_RESEARCH_BASELINE`.
- Preserva causalidad, folds purgados, replay, costos, calibración, DLM,
  distribución, modelos, políticas, CSCV/PBO, DSR, reality check, bootstrap,
  multiplicidad, sentinels y auditoría.
- Código: `b25engine/`; pruebas `test_b25_phase1_repair.py`,
  `test_b25_phase234_models.py`, `test_b25_properties.py`,
  `test_b25_sentinels.py`.
- Resultado: `B25_TRAIN_NO_PASS`; no rentabilidad demostrada.

## H. B26 collector/durability

- Commit/tag: `4b9be7d1…` /
  `archive/b26-data-collector-durability`.
- Clasificación: `DATA_COLLECTOR_AND_DURABILITY_BASELINE`.
- Código activo: `b26engine/collector.py`, `durable.py`, `paths.py` y
  subcomando `collect` en `cli.py`.
- Funciones: `ProcessLock`, `SegmentWriter.append/close`,
  `MicrostructureCollector.request_stop/run/report`, `atomic_write`,
  `append_durable`, `StageStore.verify_stage/resume`.
- Pruebas: `test_b26_data_collector.py`,
  `test_b26_durable_recovery.py`.
- Resultado económico separado: MoE/router/régimen/mean-CVaR rechazados;
  `B26_TRAIN_NO_PASS`.

La procedencia machine-readable está en
[`CODE_PROVENANCE.json`](CODE_PROVENANCE.json).
