"""Read-only consistency checks for the post-G1 research dossier.

Modes:
  repo       checks only reproducible, Git-tracked repository state.
  local-full adds ignored downloads, local-only material and backup integrity.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parent.parent
ALLOWED_LEDGER_STATES = {
    "COMPLETE_ARTICLE",
    "RELEVANT_CHAPTERS_COMPLETE",
    "DIRECTED_READING",
    "PARTIAL",
    "UNREADABLE",
    "ACCESS_PENDING",
    "VERIFIED_METADATA_ONLY",
}
# The two historical PDFs that lived here moved to
# LocalArchive/GlobalKnowledge/00_RAW_SOURCES on 2026-08-29 (commit 301bd55),
# hash-verified at the destination before removal.  Their SHA-256 digests remain
# in docs/archive/source_material/README.md.  With the set empty every private
# binary suffix is now rejected without exception, which is stricter than before.
ALLOWED_TRACKED_BINARIES: set[str] = set()
PRIVATE_BINARY_SUFFIXES = {
    ".pdf", ".epub", ".mobi", ".jpg", ".jpeg", ".png", ".doc", ".docx"
}
TEXT_SUFFIXES = {
    ".md", ".py", ".csv", ".bib", ".txt", ".json", ".yml", ".yaml", ".toml", ".ini", ".cfg"
}
LOCAL_EXCLUDED_PREFIXES = (
    "_baseline_original", "_pre_claude_review", "_archive_deprecated",
    "_pre_v12_cleanup", "_pre_expert_consolidation", ".git", ".claude",
)
EXPECTED_PYTHON_FILES = {
    "examples/execution_costs.py",
    "examples/offline_reconciliation.py",
    "examples/temporal_validation.py",
    "tests/test_public_examples.py",
    # Superficie pública offline: figura derivada de los ejemplos, salidas
    # documentadas y enlaces. Biblioteca estándar, sin red ni datos.
    "scripts/render_offline_examples.py",
    "tests/test_public_surface.py",
    "bibliografia/hash_preregistration.py",
    "bibliografia/validate_research.py",
    "tests/test_b0_1_canonical_consistency.py",
    "tests/test_canonical_docs.py",
    "tests/test_hash_preregistration.py",
    "tests/test_track_b_b1_contract.py",
    # B2.1 (autorización USER 2026-07-18): adquisición pública read-only Track B.
    "b2data/__init__.py",
    "b2data/artifacts.py",
    "b2data/binance_usdm_public.py",
    "b2data/cli.py",
    "b2data/extension_180d.py",
    "b2data/history.py",
    "b2data/public_feeds.py",
    "tests/test_b2_historical_continuity.py",
    "tests/test_b2_public_feeds.py",
    "tests/test_b2_public_rest_foundation.py",
    # B2.3b (acto USER 2026-07-20): archivo público aggTrades 180d (Data Vision).
    "b2data/aggtrades_archive.py",
    "tests/test_b2_aggtrades_archive.py",
    # B3/B4 mínimo (acto USER 2026-07-18): analítica causal y benchmarks TRAIN.
    "b34/__init__.py",
    "b34/analytic.py",
    "b34/backtester.py",
    "b34/cli.py",
    "b34/extension_180d.py",
    "tests/test_b34_analytic_backtester.py",
    "tests/test_b234_180d_extension.py",
    # B5-C01 (acto USER 2026-07-18): candidato Donchian congelado, solo TRAIN.
    "b5/__init__.py",
    "b5/c01_breakout.py",
    "b5/c02_basis_mean_reversion.py",
    "b5/c03_prev_utc_breakout.py",
    "b5/c04_cumulative_vwap_reversion.py",
    "b5/c05_walkforward_logistic.py",
    # B5-C06 (acto USER 2026-07-21): candidato microstructure flow congelado, solo TRAIN.
    "b5/c06_microstructure_flow.py",
    # B5.1-C01 (acto USER 2026-07-22): campaña rápida B5.1, reversión por agotamiento de flujo, solo TRAIN.
    "b5/b51_c01_flow_exhaustion.py",
    # B5.1-C02 (acto USER 2026-07-22): absorción flujo/precio.
    "b5/b51_c02_flow_absorption.py",
    # B5.1-C03 (acto USER 2026-07-22): ruptura de rango inicial con flujo; solo TRAIN.
    "b5/b51_c03_opening_range_flow.py",
    "b5/cli.py",
    "tests/test_b5_c01_breakout.py",
    "tests/test_b5_c02_basis_mean_reversion.py",
    "tests/test_b5_c03_prev_utc_breakout.py",
    "tests/test_b5_c04_cumulative_vwap_reversion.py",
    "tests/test_b5_c05_walkforward_logistic.py",
    "tests/test_b5_c06_microstructure_flow.py",
    "tests/test_b51_c01_flow_exhaustion.py",
    "tests/test_b51_c02_flow_absorption.py",
    "tests/test_b51_c03_opening_range_flow.py",
    # Cierre científico consolidado B5/B5.1 (acto USER 2026-07-22), sin recomputación económica.
    "tests/test_b5_b51_scientific_closeout.py",
    # B6 paper local v1 (acto USER 2026-07-22): infraestructura paper local,
    # replay determinista y órdenes/fills SIMULADOS; sin red, testnet, live,
    # órdenes reales, dinero real ni estrategia económica. B6.1 foundation.
    "b6paper/__init__.py",
    "b6paper/events.py",
    "b6paper/config.py",
    "b6paper/clock.py",
    "b6paper/replay.py",
    "b6paper/strategy.py",
    "b6paper/portfolio.py",
    "b6paper/journal.py",
    "b6paper/artifacts.py",
    "b6paper/broker.py",
    "b6paper/engine.py",
    "b6paper/cli.py",
    "tests/test_b6_foundation.py",
    # B6.2: riesgo, kill switch, checkpoint atómico, reconciliación fail-closed y
    # recuperación determinista basada en el journal.
    "b6paper/risk.py",
    "b6paper/killswitch.py",
    "b6paper/checkpoint.py",
    "b6paper/reconcile.py",
    "tests/test_b6_risk_reconciliation.py",
    # B6.3: runner determinista de los diez escenarios de infraestructura y evidencia.
    "b6paper/public_train.py",
    "b6paper/scenarios.py",
    "tests/test_b6_replay_e2e.py",
    # Auditoría independiente final y release candidate v0.1.0 paper local.
    "tests/test_b6_final_independent_audit.py",
    # Campaña B7 (actos USER 2026-07-22): tres runners TRAIN exact-once congelados
    # C01/C02/C03, sin VALIDATION/TEST/OOS, red, testnet, live ni órdenes reales.
    "b5/b7_c01_trend_pullback.py",
    "b5/b7_c02_shock_rejection.py",
    "b5/b7_c03_post_funding_unwind.py",
    "tests/test_b7_alpha_research_freeze.py",
    "tests/test_b7_c01_trend_pullback.py",
    "tests/test_b7_c02_shock_rejection.py",
    "tests/test_b7_c03_post_funding_unwind.py",
    # B8 (acto USER 2026-07-22): realtime shadow público y Binance Demo v1,
    # sin mainnet autenticado, live, dinero real ni consumo OOS.
    "b8realtime/__init__.py",
    "b8realtime/artifacts.py",
    "b8realtime/bar_builder.py",
    "b8realtime/checkpoint.py",
    "b8realtime/cli.py",
    "b8realtime/clock_sync.py",
    "b8realtime/config.py",
    "b8realtime/demo_auth.py",
    "b8realtime/demo_orders.py",
    "b8realtime/demo_reconcile.py",
    "b8realtime/demo_rest.py",
    "b8realtime/demo_runtime.py",
    "b8realtime/demo_user_stream.py",
    "b8realtime/events.py",
    "b8realtime/gap_recovery.py",
    "b8realtime/interfaces.py",
    "b8realtime/journal.py",
    "b8realtime/market_stream.py",
    "b8realtime/rest_client.py",
    "b8realtime/risk.py",
    "b8realtime/shadow_runner.py",
    "b8realtime/state.py",
    "b8realtime/supervisor.py",
    "b9alpha/__init__.py",
    "b9alpha/campaign.py",
    "b9alpha/cli.py",
    "b9alpha/dataset.py",
    "b9alpha/features.py",
    "b9alpha/models.py",
    "b9alpha/shadow.py",
    "b9alpha/target.py",
    "b9alpha/validation.py",
    "b10alpha/__init__.py",
    "b10alpha/backtest.py",
    "b10alpha/campaign.py",
    "b10alpha/cli.py",
    "b10alpha/dataset.py",
    "b10alpha/download.py",
    "b10alpha/features.py",
    "b10alpha/portfolio.py",
    "b10alpha/strategies.py",
    "b10alpha/universe.py",
    "tests/test_b8_demo_canary.py",
    "tests/test_b8_realtime_shadow_demo.py",
    "tests/test_b9_predictive_engine.py",
    "tests/test_b10_systematic_multiasset_engine.py",
    "tests/test_b10_systematic_multiasset_freeze.py",
    "tests/test_b11_cost_aware_reversal_freeze.py",
    # B11-A (mandato USER 2026-07-23): campaña TRAIN-only del reversal 2h-8h
    # sobre el dataset B10 existente; sin descargas, sin sellados, sin maker,
    # sin red ni órdenes; motor B10 reutilizado sin modificación.
    "b11alpha/__init__.py",
    "b11alpha/campaign.py",
    "b11alpha/cli.py",
    "b11alpha/config.py",
    "b11alpha/schedule.py",
    "b11alpha/signal.py",
    "tests/test_b11_a_campaign.py",
    # Diagnóstico de atribución B11 (mandato USER 2026-07-23): replay
    # determinista de trials registrados; cero trials nuevos, cero tuning.
    "b11alpha/attribution.py",
    "tests/test_b11_reversal_attribution.py",
    # B12 (mandato USER 2026-07-23): descubrimiento autónomo de alpha,
    # TRAIN-only, 30 experimentos máx con registro previo; sin red ni órdenes.
    "b12alpha/__init__.py",
    "b12alpha/campaign.py",
    "b12alpha/cli.py",
    "b12alpha/config.py",
    "b12alpha/closeout.py",
    "b12alpha/signals.py",
    "b12alpha/strategies.py",
    "tests/test_b12_autonomous_alpha.py",
    # Validación única E14 (mandato USER 2026-07-23): apertura exact-once de
    # VALIDATION solo para E14; TEST/OOS sellados; sin red ni órdenes.
    "b12alpha/validation.py",
    "tests/test_b12_e14_validation_freeze.py",
    # TEST final E14 (mandato USER 2026-07-23, control tecnico integral):
    # exact-once tras conciliacion contable exacta; OOS adicional bloqueado.
    "b12alpha/final_test.py",
    "tests/test_b12_e14_final_test_freeze.py",
    # B13 (mandato USER 2026-07-23, bot forward): evaluaciones de desarrollo
    # KNOWN_HISTORICAL_DEVELOPMENT (12 max), candidato congelado y bot shadow
    # con datos publicos reales; cero ordenes, cero mainnet autenticado.
    "b13bot/__init__.py",
    "b13bot/development.py",
    "b13bot/engine.py",
    "b13bot/events15.py",
    "b13bot/stream15.py",
    "b13bot/restpub.py",
    "b13bot/paper.py",
    "b13bot/journal13.py",
    "b13bot/risk13.py",
    "b13bot/universe13.py",
    "b13bot/runner13.py",
    "b13bot/report13.py",
    "b13bot/replay13.py",
    "b13bot/demo_dryrun.py",
    "b13bot/cli.py",
    "tests/test_b13_bot.py",
    "tests/test_b13_engine_parity.py",
    # Gate acelerado 72h (mandato USER 2026-07-24): estres local masivo y
    # campana Demo predictiva exact-once (ordenes SOLO en Binance Demo, 1x,
    # ISOLATED, limites duros); mainnet imposible por allowlist.
    "b13bot/stress.py",
    "b13bot/demo72.py",
    "tests/test_b13_demo72.py",
    "tests/test_b13_stress.py",
    # B13A autorizado por mandato USER 2026-07-24: evaluación histórica
    # separada y ejecución exclusivamente Binance Demo.
    "b13bot/aggressive.py",
    "b13bot/aggressive_demo.py",
    "b13bot/execution_stress_demo.py",
    "tests/test_b13a_aggressive.py",
    "tests/test_b13a_aggressive_demo.py",
    "tests/test_b13a_execution_stress_demo.py",
    # B20 (mandato USER 2026-07-24): fundación de percepción pública, estado
    # durable y guards Demo; sin transmisión en este incremento.
    "b20bot/__init__.py",
    "b20bot/config.py",
    "b20bot/types.py",
    "b20bot/storage.py",
    "b20bot/market.py",
    "tests/test_b20_market.py",
    # B20 inferencia: ocho motores exactos, régimen cross-market, benchmark
    # logístico, tabular, calibración y challenger secuencial shadow.
    "b20bot/alpha.py",
    "b20bot/regime.py",
    "b20bot/models.py",
    "tests/test_b20_alpha.py",
    "tests/test_b20_models.py",
    # B20 decisión: ranking auditable y asignación portfolio-level con
    # correlación, beta, ES y leverage derivado del stop.
    "b20bot/ranking.py",
    "b20bot/portfolio.py",
    "tests/test_b20_ranking_portfolio.py",
    # B20 seguridad/ejecución: account arbiter, reconcile, exact-once, exits,
    # piramidación sólo ganadora y adapter exclusivamente Binance Demo.
    "b20bot/safety.py",
    "b20bot/execution.py",
    "tests/test_b20_safety.py",
    "tests/test_b20_execution.py",
    # B20 operación autónoma: champion/challenger, orquestador, supervisor,
    # CLI, dashboard localhost y alertas locales sin credenciales.
    "b20bot/alerts.py",
    "b20bot/champion.py",
    "b20bot/dashboard.py",
    "b20bot/engine.py",
    "b20bot/service.py",
    "b20bot/cli.py",
    "tests/test_b20_champion.py",
    "tests/test_b20_operations.py",
    # B20 diagnóstico causal sobre histórico consumido; nunca crédito OOS.
    "b20bot/validation.py",
    "tests/test_b20_validation.py",
    # B20 stress determinista; ejecución sintética siempre NOT_ALPHA.
    "b20bot/stress.py",
    "tests/test_b20_stress.py",
    # B21 (mandato USER 2026-07-24): harness causal sobre histórico conocido,
    # selección preregistrada y controles económicos; sin órdenes ni OOS.
    "b20bot/b21_research.py",
    "tests/test_b21_research.py",
    # B21 integración exclusivamente shadow y stress sintético NOT_ALPHA.
    "b20bot/b21_shadow.py",
    "b20bot/b21_stress.py",
    "tests/test_b21_shadow.py",
    "tests/test_b21_stress.py",
    # B21.1 (mandato USER 2026-07-25): runtime autónomo Demo-only. Este
    # primer incremento contiene freeze/guards, market data público directo,
    # estado propio y champion live sin superficie de órdenes.
    "b21_1bot/__init__.py",
    "b21_1bot/config.py",
    "b21_1bot/state.py",
    "b21_1bot/market.py",
    "b21_1bot/strategy.py",
    "tests/test_b21_1_market_state.py",
    # B21.1 account ownership, reconciliación, riesgo y ejecución Demo-only.
    "b21_1bot/safety.py",
    "b21_1bot/execution.py",
    "tests/test_b21_1_execution.py",
    # B21.1 persistent runtime, observabilidad, servicio y aprendizaje Demo.
    "b21_1bot/telemetry.py",
    "b21_1bot/dashboard.py",
    "b21_1bot/runtime.py",
    "b21_1bot/service.py",
    "b21_1bot/cli.py",
    "b21_1bot/__main__.py",
    "tests/test_b21_1_runtime.py",
    "b21_1bot/stress.py",
    "tests/test_b21_1_stress.py",
    # B21.2 (mandato USER 2026-07-25): corrección focal Demo-only con
    # Algo Service, User Data Stream, lifecycle, paridad y campaña.
    "b21_2bot/__init__.py",
    "b21_2bot/__main__.py",
    "b21_2bot/cli.py",
    "b21_2bot/config.py",
    "b21_2bot/dashboard.py",
    "b21_2bot/execution.py",
    "b21_2bot/lifecycle.py",
    "b21_2bot/market.py",
    "b21_2bot/parity.py",
    "b21_2bot/risk_analytics.py",
    "b21_2bot/runtime.py",
    "b21_2bot/safety.py",
    "b21_2bot/service.py",
    "b21_2bot/state.py",
    "b21_2bot/strategy.py",
    "b21_2bot/stress.py",
    "b21_2bot/telemetry.py",
    "b21_2bot/user_stream.py",
    "tests/test_b21_2_execution.py",
    "tests/test_b21_2_runtime.py",
    # B21.3 (mandato USER 2026-07-25): scheduler de slots reales,
    # champion C2 congelado, leverage adaptativo y campaña Demo-only.
    "b21_3bot/__init__.py",
    "b21_3bot/__main__.py",
    "b21_3bot/cli.py",
    "b21_3bot/config.py",
    "b21_3bot/dashboard.py",
    "b21_3bot/execution.py",
    # B21.3.1 (mandato USER 2026-07-25, recuperacion del runtime economico):
    # modelo de intenciones explicitas y maquina de tenencia durable (puro,
    # sin red) y replay que ejecuta las MISMAS clases del runtime para
    # verificar paridad transicion por transicion. Cero ordenes.
    "b21_3bot/intent.py",
    "b21_3bot/replay.py",
    "b21_3bot/lifecycle.py",
    "b21_3bot/market.py",
    "b21_3bot/policy_eval.py",
    "b21_3bot/risk_analytics.py",
    "b21_3bot/runtime.py",
    "b21_3bot/safety.py",
    "b21_3bot/scheduler.py",
    "b21_3bot/service.py",
    "b21_3bot/state.py",
    "b21_3bot/strategy.py",
    "b21_3bot/stress.py",
    "b21_3bot/telemetry.py",
    "b21_3bot/user_stream.py",
    "tests/test_b21_3_aggressive_runtime.py",
    "tests/test_b21_3_1_lifecycle_recovery.py",
    "tests/test_b21_3_1_status_projection.py",
    "tests/test_b21_3_1_adversarial_lifecycle.py",
    "tests/test_b21_3_1_risk_wiring.py",
    "tests/test_b21_3_1_replay_parity.py",
    "tests/test_b21_3_1_evidence_isolation.py",
    # B21.3.2: autoridad exclusiva del intent sobre entradas, gates duros de
    # riesgo, ventana de crash, protección durable, resize real y paridad
    # económica del replay.
    "tests/test_b21_3_2_intent_authority.py",
    "tests/test_b21_3_2_risk_hard_gates.py",
    "tests/test_b21_3_2_crash_window.py",
    "tests/test_b21_3_2_protection.py",
    "tests/test_b21_3_2_resize.py",
    "tests/test_b21_3_2_economic_parity.py",
    "tests/test_b21_3_2_hold_probe.py",
    "tests/test_b21_3_2_service_install.py",
    "tests/test_b21_3_2_safety_wiring.py",
    "tests/test_b21_3_2_gate_binding.py",
    "tests/test_b21_3_2_checkpoint_material.py",
    "tests/test_b21_3_3_contamination_reproduction.py",
    "tests/test_b21_3_3_campaign_integrity.py",
    "tests/test_b21_3_3_migration.py",
    "tests/test_b21_3_3_runtime_wiring.py",
    "tests/test_b21_3_3_dual_binding.py",
    "tests/test_b21_3_3_partial_identity.py",
    "tests/test_b21_3_3_partial_exactly_once.py",
    "tests/test_b21_3_3_resize_close_identity.py",
    "tests/test_b21_3_3_stop_after_resize.py",
    "tests/test_b21_3_3_de_risk_decision.py",
    "tests/test_b21_3_3_migration_restart.py",
    "tests/test_b21_3_3_seal_campaign.py",
    "tests/test_b21_3_4_single_writer_recovery.py",
    "b21_3bot/accounting.py",
    "b21_3bot/migration.py",
    # Herramienta de mutación contable: prueba que las pruebas sostienen algo.
    # No es código de trading; no toca red, exchange ni datos sellados.
    "tools/b21_3_3_accounting_mutations.py",
    # B24 (mandato USER 2026-07-28): laboratorio multianual causal. El único
    # acceso de red es adquisición GET de archivos públicos y exchangeInfo.
    "b24alpha/__init__.py",
    "b24alpha/__main__.py",
    "b24alpha/archive.py",
    "b24alpha/audit.py",
    "b24alpha/campaign.py",
    "b24alpha/cli.py",
    "b24alpha/costs.py",
    "b24alpha/decision.py",
    "b24alpha/features.py",
    "b24alpha/forecast.py",
    "b24alpha/gates.py",
    "b24alpha/metrics.py",
    "b24alpha/panel.py",
    "b24alpha/paths.py",
    "b24alpha/protocol.py",
    "b24alpha/replay.py",
    "b24alpha/safety.py",
    "tests/test_b24_data.py",
    "tests/test_b24_features.py",
    "tests/test_b24_protocol.py",
    "tests/test_b24_replay.py",
    "tests/test_b24_safety.py",
    "b25engine/__init__.py",
    "b25engine/__main__.py",
    "b25engine/audit.py",
    "b25engine/calibration.py",
    "b25engine/campaign.py",
    "b25engine/cli.py",
    "b25engine/clock.py",
    "b25engine/costs.py",
    "b25engine/data.py",
    "b25engine/distribution.py",
    "b25engine/features.py",
    "b25engine/folds.py",
    "b25engine/gate.py",
    "b25engine/labels.py",
    "b25engine/metrics.py",
    "b25engine/model.py",
    "b25engine/paths.py",
    "b25engine/pipeline.py",
    "b25engine/policy.py",
    "b25engine/protocol.py",
    "b25engine/regime.py",
    "b25engine/replay.py",
    "b25engine/statespace.py",
    "b25engine/stats.py",
    "b25engine/synthetic.py",
    "b25engine/volatility.py",
    "tests/test_b25_phase1_repair.py",
    "tests/test_b25_phase234_models.py",
    "tests/test_b25_properties.py",
    "tests/test_b25_sentinels.py",
    # B26 (mandato USER 2026-07-28): datos ortogonales públicos, colector
    # microestructural sin órdenes y confirmación TRAIN exact-once fail-closed.
    "b26engine/__init__.py",
    "b26engine/__main__.py",
    "b26engine/acquisition.py",
    "b26engine/campaign.py",
    "b26engine/campaign2.py",
    "b26engine/cli.py",
    "b26engine/collector.py",
    "b26engine/durable.py",
    "b26engine/evaluation.py",
    "b26engine/features.py",
    "b26engine/gate.py",
    "b26engine/governance.py",
    "b26engine/model.py",
    "b26engine/paths.py",
    "b26engine/pipeline.py",
    "b26engine/portfolio.py",
    "b26engine/protocol.py",
    "b26engine/regime.py",
    # Semánticas terminales de B26 aisladas del código congelado de B25
    # (autorización USER 2026-07-29). Sin red y sin órdenes.
    "b26engine/replay.py",
    "b26engine/router.py",
    "b26engine/stats.py",
    "b26engine/survival.py",
    "b26engine/terminal.py",
    "tests/test_b26_data_collector.py",
    "tests/test_b26_durable_recovery.py",
    "tests/test_b26_models_governance.py",
    "tests/test_b26_regime_features.py",
    "tests/test_b26_router_portfolio.py",
    "tests/test_b26_terminal_recovery.py",
    # B22 (autorizacion 2026-07-28): laboratorio de investigacion offline. No
    # importa superficie de ejecucion autenticada, no contiene credenciales y no
    # puede transmitir ordenes; un test lo comprueba modulo por modulo.
    "b22lab/__init__.py",
    "b22lab/data.py",
    "b22lab/protocol.py",
    "b22lab/costs.py",
    "b22lab/features.py",
    "b22lab/backtest.py",
    "b22lab/policies.py",
    "b22lab/forecast.py",
    "b22lab/candidates.py",
    "b22lab/evaluate.py",
    "b22lab/metrics.py",
    "tests/test_b22_laboratory.py",
    "tools/b22_judge_candidates.py",
    # B23 (autorizacion USER 2026-07-28): auditoria y laboratorio TRAIN-only.
    # Sin adaptadores de ordenes, credenciales, mainnet ni acceso a sellos.
    "b23lab/__init__.py",
    "b23lab/__main__.py",
    "b23lab/audit.py",
    "b23lab/backtest.py",
    "b23lab/campaign.py",
    "b23lab/cli.py",
    "b23lab/costs.py",
    "b23lab/inventory.py",
    "b23lab/models.py",
    "b23lab/paths.py",
    "b23lab/protocol.py",
    "b23lab/result_audit.py",
    "tests/test_b23_audit.py",
    "tests/test_b23_engine.py",
    "tests/test_b23_freezes.py",
    "tests/test_b23_result.py",
    # G3 (autorización 2026-07-15): paquete de adquisición read-only de datos.
    "g3data/__init__.py",
    "g3data/timeutil.py",
    "g3data/canonical.py",
    "g3data/pathsafe.py",
    "g3data/config.py",
    "g3data/httpclient.py",
    "g3data/rawstore.py",
    "g3data/schemas.py",
    "g3data/runmanifest.py",
    "g3data/normalize.py",
    "g3data/quality.py",
    "g3data/lineage.py",
    "g3data/acquire.py",
    "g3data/cli.py",
    "g3data/venues/__init__.py",
    "g3data/venues/binance.py",
    "g3data/venues/okx.py",
    "tests/g3_fixtures.py",
    "tests/test_g3_core.py",
    "tests/test_g3_store_normalize.py",
    "tests/test_g3_quality.py",
    "tests/test_g3_acquire_offline.py",
    "tests/test_g3_gate_guards.py",
    "tests/test_g3_net_optin.py",
    # G4 (autorización USER 2026-07-15): simulación mecánica sintética, sin G5.
    "g4sim/__init__.py",
    "g4sim/types.py",
    "g4sim/clock.py",
    "g4sim/events.py",
    "g4sim/gatekeeper.py",
    "g4sim/sizing.py",
    "g4sim/allocation.py",
    "g4sim/risk.py",
    "g4sim/costs.py",
    "g4sim/funding.py",
    "g4sim/margin.py",
    "g4sim/liquidation.py",
    "g4sim/execution.py",
    "g4sim/positions.py",
    "g4sim/ledger.py",
    "g4sim/registry.py",
    "g4sim/artifacts.py",
    "g4sim/engine.py",
    "g4sim/fixtures.py",
    "g4sim/cli.py",
    "tests/g4_oracles.py",
    "tests/test_g4_core.py",
    "tests/test_g4_accounting.py",
    "tests/test_g4_risk_execution.py",
    "tests/test_g4_registry_artifacts.py",
    "tests/test_g4_gate_guards.py",
    # G5 (autorización USER 2026-07-15): evaluación preinscrita; trial bloqueado
    # pre-consumo por fuentes point-in-time ausentes (G5-BLK-001/002/003).
    "g5eval/__init__.py",
    "g5eval/errors.py",
    "g5eval/protocol.py",
    "g5eval/partitions.py",
    "g5eval/dataio.py",
    "g5eval/direction.py",
    "g5eval/volatility.py",
    "g5eval/weights.py",
    "g5eval/band.py",
    "g5eval/eligibility.py",
    "g5eval/bootstrap.py",
    "g5eval/blocks.py",
    "g5eval/classification.py",
    "g5eval/scenarios.py",
    "g5eval/strategy.py",
    "g5eval/benchmark.py",
    "g5eval/metrics.py",
    "g5eval/registry.py",
    "g5eval/preflight.py",
    "g5eval/engineadapter.py",
    "g5eval/pretrial.py",
    "g5eval/splitbuild.py",
    "g5eval/cli.py",
    "tests/g5_fixtures.py",
    "tests/test_g5_protocol_math.py",
    "tests/test_g5_bootstrap_classification.py",
    "tests/test_g5_partitions_access.py",
    "tests/test_g5_engine_parity.py",
    "tests/test_g5_registry_trial.py",
    "tests/test_g5_preflight_gates.py",
    # Subfase de evidencia point-in-time G5 (mandato USER 2026-07-16): solo
    # adquisición/verificación de evidencia oficial; sin estrategia ni trial.
    "g5evidence/__init__.py",
    "g5evidence/errors.py",
    "g5evidence/sources.py",
    "g5evidence/httpsafe.py",
    "g5evidence/snapshots.py",
    "g5evidence/searchlog.py",
    "g5evidence/s3listing.py",
    "g5evidence/acquire.py",
    "g5evidence/feehistory.py",
    "g5evidence/specshistory.py",
    "g5evidence/shortfallmeta.py",
    "g5evidence/coverage.py",
    "g5evidence/registry.py",
    "g5evidence/verdicts.py",
    "g5evidence/cli.py",
    "tests/test_g5e_evidence.py",
    # Candidata G5 v2 (acto USER 2026-07-16): verificación/mecánica sintética,
    # sin superficie de trial, datos económicos ni transición de gate.
    "g5eval/v2/__init__.py",
    "g5eval/v2/protocol.py",
    "g5eval/v2/costs.py",
    "g5eval/v2/continuous_execution.py",
    "g5eval/v2/ratification.py",
    "g5eval/v2/guards.py",
    "g5eval/v2/preflight.py",
    "g5eval/v2/cli.py",
    "tests/test_g5_v2_candidate.py",
    # G5 v2.1 (mandato USER/D-35 2026-07-16): candidato causal ejecutable,
    # todavía sin reserva ni acceso económico hasta freeze/auditoría/pretrial.
    "g5eval/v2_1/__init__.py",
    "g5eval/v2_1/canonical.py",
    "g5eval/v2_1/protocol.py",
    "g5eval/v2_1/data_access.py",
    "g5eval/v2_1/portfolio.py",
    "g5eval/v2_1/engine.py",
    "g5eval/v2_1/state_machine.py",
    "g5eval/v2_1/guards.py",
    "g5eval/v2_1/registry.py",
    "g5eval/v2_1/result_writer.py",
    "g5eval/v2_1/runner.py",
    "g5eval/v2_1/cli.py",
    "tests/v21_fixtures.py",
    "tests/test_g5_v21_causality_partitions.py",
    "tests/test_g5_v21_portfolio_costs.py",
    "tests/test_g5_v21_exact_once_artifacts.py",
    "tests/test_g5_v21_protocol_guards.py",
    # G6 (contrato v1.1 auditado): motor congelado, solo verificación sintética.
    "g6eval/__init__.py",
    "g6eval/protocol.py",
    "g6eval/evaluability.py",
    "g6eval/data_access.py",
    "g6eval/guards.py",
    "g6eval/classification.py",
    "g6eval/state_machine.py",
    "g6eval/registry.py",
    "g6eval/result_writer.py",
    "g6eval/engine.py",
    "g6eval/validation_run.py",
    "tests/test_g6_protocol_guards.py",
    "tests/test_g6_evaluability.py",
    "tests/test_g6_partitions_access.py",
    "tests/test_g6_classification.py",
    "tests/test_g6_costs.py",
    "tests/test_g6_causality.py",
    "tests/test_g6_registry.py",
    "tests/test_g6_artifacts.py",
    "tests/test_g6_state_machine.py",
    # Tooling de conocimiento (PR #74): validador read-only de la capa derivada
    # Markdown. No contiene datos, red ni lógica de trading.
    "scripts/validate_knowledge.py",
    # FASE 2 de la misión intradía: reproduce la campaña TRAIN de B25 contra el
    # código económico congelado en un workspace aislado. Sin red, sin órdenes,
    # sin splits sellados y sin reescribir evidencia terminal.
    "scripts/b25_reproduce.py",
    # Atribución B25->B26 preregistrada y TRAIN-only. Crea routers diagnósticos
    # sólo en memoria, exige auto-tests delta cero y escribe fuera del repo.
    "scripts/b25_b26_attribution.py",
    "tests/test_b25_b26_attribution.py",
    # Identidad determinista de contenido de un protocolo, separada de
    # `created_utc`, y guards contra mutación de fuentes congeladas.
    "scripts/protocol_identity.py",
    "tests/test_frozen_sources.py",
    # B27 (mandato USER 2026-07-29): fundación prospectiva de order flow en
    # bordes de cuarto de hora. Sin red, sin credenciales, sin órdenes: lee los
    # segmentos durables del colector público B26 y emite decisiones shadow.
    "b27flow/__init__.py",
    # B27.1: operador compacto y piloto económico retrospectivo, ambos read-only.
    "b27flow/__main__.py",
    "b27flow/pilot.py",
    "tests/test_b27_1_collector_flow.py",
    # B27.2/B27.2R: shadow prospectivo congelado sobre el registro durable,
    # reparación causal/contable y supervisión sin credenciales ni órdenes.
    "b27flow/prospective.py",
    "tests/test_b27_2_prospective_shadow.py",
    "tests/test_b27_2r_integrity.py",
    "b27flow/contracts.py",
    "b27flow/coverage.py",
    "b27flow/decision.py",
    "b27flow/features.py",
    "b27flow/reader.py",
    "b27flow/shadow.py",
    "tests/test_b27_prospective_foundation.py",
    # B28 (mandato USER 2026-07-29, autoridad Codex): exactamente tres
    # familias matemáticas sobre WARMUP+TRAIN público. Sin red, credenciales,
    # órdenes, splits sellados ni shadow tras el NO_PASS económico.
    "b28alpha/__init__.py",
    "b28alpha/__main__.py",
    "b28alpha/contracts.py",
    "b28alpha/data.py",
    "b28alpha/economics.py",
    "b28alpha/experiment.py",
    "b28alpha/features.py",
    "b28alpha/mathutils.py",
    "b28alpha/models.py",
    "b28alpha/status.py",
    "tests/test_b28_alpha.py",
    # B29 (mandato USER 2026-07-29): mecanismo integrado event-level sobre
    # archivos públicos oficiales. Adquisición GET-only, cero credenciales,
    # órdenes, splits sellados o shadow tras el NO_PASS económico.
    "b29alpha/__init__.py",
    "b29alpha/__main__.py",
    "b29alpha/cli.py",
    "b29alpha/contracts.py",
    "b29alpha/data.py",
    "b29alpha/economics.py",
    "b29alpha/experiment.py",
    "b29alpha/model.py",
    "b29alpha/paths.py",
    "b29alpha/status.py",
    "tests/test_b29_alpha.py",
    # B30 (mandato USER 2026-07-30): ley distribucional de trayectorias y control
    # estocastico volatility-first. Sin red: consume de solo lectura el panel
    # event-level B29 verificado por hash. Cero credenciales, ordenes, splits
    # sellados, freeze o shadow tras el NO_PASS economico.
    "b30alpha/__init__.py",
    "b30alpha/__main__.py",
    "b30alpha/calibration.py",
    "b30alpha/channels.py",
    "b30alpha/cli.py",
    "b30alpha/contracts.py",
    "b30alpha/control.py",
    "b30alpha/data.py",
    "b30alpha/economics.py",
    "b30alpha/experiment.py",
    "b30alpha/freeze.py",
    "b30alpha/measures.py",
    "b30alpha/pathlaw.py",
    "b30alpha/paths.py",
    "b30alpha/status.py",
    "b30alpha/summarise.py",
    "tests/test_b30_pathlaw.py",
    # B31 (mandato USER 2026-07-30): sintesis final. Consume de solo lectura el
    # panel B24 WARMUP+TRAIN y adquiere klines 1m publicos oficiales (GET, sin
    # credenciales). Cero ordenes, splits sellados, freeze promovido o shadow tras
    # el NO_PASS economico en confirmacion.
    "b31final/__init__.py",
    "b31final/__main__.py",
    "b31final/acquire.py",
    "b31final/cli.py",
    "b31final/contracts.py",
    "b31final/data.py",
    "b31final/diagnose.py",
    "b31final/economics.py",
    "b31final/execution.py",
    "b31final/experiment.py",
    "b31final/paths.py",
    "b31final/policy.py",
    "b31final/status.py",
    "b31final/summarise.py",
    "tests/test_b31_final.py",
    # B32 (mandato USER 2026-07-30): motor de futuros horizon-agnostic,
    # investigación WARMUP+TRAIN y SELECTION sin red, credenciales u órdenes.
    # CONFIRMATION quedó sin adquirir/abrir tras fallar la floor completa.
    "b32engine/__init__.py",
    "b32engine/__main__.py",
    "b32engine/cli.py",
    "b32engine/confirmation.py",
    "b32engine/contracts.py",
    "b32engine/data.py",
    "b32engine/economics.py",
    "b32engine/experiment.py",
    "b32engine/features.py",
    "b32engine/health.py",
    "b32engine/paths.py",
    "b32engine/policy.py",
    "tests/test_b32_engine.py",
    # B33 (mandato USER 2026-07-30): flujo, posicionamiento y microestructura de
    # futuros. Adquisición pública verificada por checksum, panel causal de cinco
    # minutos, política 24/7, replay exacto taker-only y envolturas de leverage
    # bloqueadas antes de CONFIRMATION. Sin red privada, credenciales ni órdenes.
    "b33flow/__init__.py",
    "b33flow/__main__.py",
    "b33flow/acquire.py",
    "b33flow/cli.py",
    "b33flow/contracts.py",
    "b33flow/costs.py",
    "b33flow/datagate.py",
    "b33flow/economics.py",
    "b33flow/engine.py",
    "b33flow/experiment.py",
    "b33flow/features.py",
    "b33flow/grid.py",
    "b33flow/health.py",
    "b33flow/leverage.py",
    "b33flow/mechanism.py",
    "b33flow/panel.py",
    "b33flow/paths.py",
    "b33flow/replay.py",
    "b33flow/report.py",
    "b33flow/screen.py",
    "b33flow/shadow.py",
    "tests/test_b33_flow_positioning.py",
    "tests/test_b33_leverage_and_health.py",
    "tests/test_b33_shadow.py",
    "tests/test_b33_split_isolation.py",
}

# Hosts públicos read-only autorizados por G3 SOLO dentro de g3data/ y sus tests.
# Cualquier endpoint de órdenes/privado sigue prohibido en todo el repositorio.
G3_READONLY_ALLOWED_PREFIXES = ("g3data/", "tests/g3_", "tests/test_g3_", "configs/g3/",
                                "g5evidence/", "tests/test_g5e_",
                                "docs/evidence/g5_point_in_time/")
G3_ENDPOINT_ENFORCEMENT_FILES = {
    "bibliografia/validate_research.py", "g3data/httpclient.py",
    "tests/test_canonical_docs.py", "tests/test_g3_gate_guards.py",
    "tests/test_g3_core.py", "tests/test_g5_preflight_gates.py",
    "g5evidence/sources.py", "tests/test_g5e_evidence.py",
}
# Hosts públicos read-only autorizados por B2 (apertura USER 2026-07-18) SOLO
# dentro del paquete de adquisición pública b2data/ y sus config/schema/tests.
# Trading, órdenes y endpoints privados siguen prohibidos en todo el repositorio.
B2_READONLY_ALLOWED_PREFIXES = (
    "b2data/", "configs/track_b/b2_data", "schemas/track_b_b2_data",
    "tests/test_b2_public_rest", "configs/track_b/b2_history",
    "schemas/track_b_b2_history", "tests/test_b2_historical_continuity",
    "configs/track_b/b2_public_feeds", "schemas/track_b_b2_public_feeds",
    "tests/test_b2_public_feeds",
)
B2_ENDPOINT_ENFORCEMENT_FILES = {
    "b2data/binance_usdm_public.py",
    "tests/test_b2_historical_continuity.py",
    "tests/test_b2_public_rest_foundation.py",
}
B8_NETWORK_ALLOWED_PREFIXES = (
    "b8realtime/", "configs/track_b/b8_realtime_shadow_demo_",
    "schemas/track_b_b8_realtime_shadow_demo",
    "docs/gates/b8/evidence/B8_REALTIME_SHADOW_DEMO_RESULT_",
    "tests/test_b8_realtime_shadow_demo.py",
)


def is_b8_network_path(relative_path: str) -> bool:
    return relative_path.startswith(B8_NETWORK_ALLOWED_PREFIXES)


# B13 (mandato USER 2026-07-23): bot shadow con datos públicos reales.
# b13bot reutiliza la allowlist B8 (assert_endpoint) para todo acceso de red;
# demo_dryrun.py cita el token de orden mainnet EXCLUSIVAMENTE para verificar
# que la blocklist lo rechaza (misma clase que los enforcement files).
B13_NETWORK_ALLOWED_PREFIXES = (
    "b13bot/", "configs/track_b/b13_forward_candidate_",
    "configs/track_b/b13_demo_accelerated_",
    "configs/track_b/b13a_",
    "tests/test_b13_",
)
B13_ENDPOINT_ENFORCEMENT_FILES = {
    "b13bot/demo_dryrun.py", "tests/test_b13_bot.py",
}
# B27 (mandato USER 2026-07-29): no necesita excepción. `b27flow/reader.py`
# ensambla sus tokens prohibidos por fragmentos, así que ningún literal de
# endpoint de órdenes o credencial entra al repositorio.
B27_ENDPOINT_ENFORCEMENT_FILES: set[str] = set()
B29_READONLY_NETWORK_FILES = {
    "b29alpha/data.py",
    "configs/track_b/b29_event_level_v1.json",
}
# B31 (mandato USER 2026-07-30): descarga de archivos mensuales publicos oficiales y
# del historial publico de funding. GET exclusivamente, sin credenciales, sin firma y
# sin ningun endpoint de ordenes o privado; misma clase read-only que b29alpha/data.py.
B31_READONLY_NETWORK_FILES = {
    "b31final/acquire.py",
    "configs/track_b/b31_final_candidate_v1.json",
}


def is_b13_network_path(relative_path: str) -> bool:
    return relative_path.startswith(B13_NETWORK_ALLOWED_PREFIXES)


# B20 (mandato USER 2026-07-24): sólo estos archivos pueden materializar la
# superficie Demo ya protegida por el host guard ejecutable. No amplía mainnet.
B20_NETWORK_ALLOWED_FILES = {
    "b20bot/market.py", "b20bot/execution.py",
    "tests/test_b20_market.py", "tests/test_b20_execution.py",
}


def is_b20_network_path(relative_path: str) -> bool:
    return relative_path in B20_NETWORK_ALLOWED_FILES


# B21.1 (mandato USER 2026-07-25): runtime self-contained con market data
# mainnet exclusivamente público/read-only y autenticación exclusivamente
# Binance Futures Demo. Los paths narrativos/config se permiten porque fijan
# los hosts exactos; sólo execution y sus pruebas pueden citar endpoints de
# orden para materializar y verificar la guardia Demo.
B21_1_NETWORK_ALLOWED_PREFIXES = (
    "b21_1bot/",
    "configs/track_b/b21_1_",
    "schemas/track_b_b21_1_",
    "docs/gates/b21_1/",
    "docs/specs/INTRADAY_B21_1_",
    "docs/runbooks/B21_1_",
    "tests/test_b21_1_",
)
B21_1_TRADING_ENDPOINT_FILES = {
    "b21_1bot/config.py",
    "b21_1bot/execution.py",
    "tests/test_b21_1_execution.py",
    "tests/test_b21_1_runtime.py",
}


def is_b21_1_network_path(relative_path: str) -> bool:
    return relative_path.startswith(B21_1_NETWORK_ALLOWED_PREFIXES)


B21_2_NETWORK_ALLOWED_PREFIXES = (
    "b21_2bot/",
    "configs/track_b/b21_2_",
    "schemas/track_b_b21_2_",
    "docs/gates/b21_2/",
    "docs/specs/INTRADAY_B21_2_",
    "docs/runbooks/B21_2_",
    "tests/test_b21_2_",
)
B21_2_TRADING_ENDPOINT_FILES = {
    "b21_2bot/config.py",
    "b21_2bot/execution.py",
    "b21_2bot/user_stream.py",
    "b21_2bot/runtime.py",
    "configs/track_b/b21_2_mission_freeze_v1.0.json",
    "configs/track_b/b21_2_self_contained_demo_runtime_v1.0.json",
    "schemas/track_b_b21_2_mission_freeze.schema.json",
    "schemas/track_b_b21_2_self_contained_demo_runtime.schema.json",
    "tests/test_b21_2_execution.py",
}


def is_b21_2_network_path(relative_path: str) -> bool:
    return relative_path.startswith(B21_2_NETWORK_ALLOWED_PREFIXES)


B21_3_NETWORK_ALLOWED_PREFIXES = (
    "b21_3bot/",
    "configs/track_b/b21_3_",
    "schemas/track_b_b21_3_",
    "docs/gates/b21_3/",
    "docs/specs/INTRADAY_B21_3_",
    "docs/runbooks/B21_3_",
    "tests/test_b21_3_",
)
B21_3_TRADING_ENDPOINT_FILES = {
    "b21_3bot/config.py",
    "b21_3bot/execution.py",
    "b21_3bot/user_stream.py",
    "b21_3bot/runtime.py",
    "configs/track_b/b21_3_aggressive_live_decision_runtime_v1.0.json",
    "schemas/track_b_b21_3_aggressive_live_decision_runtime.schema.json",
    "tests/test_b21_3_aggressive_runtime.py",
}


def is_b21_3_network_path(relative_path: str) -> bool:
    return relative_path.startswith(B21_3_NETWORK_ALLOWED_PREFIXES)


# B24 (mandato USER 2026-07-28): descarga reproducible de archivos públicos
# Data Vision y exchangeInfo público. safety.py y su prueba citan los hosts
# Demo/mainnet únicamente para imponer el guard ejecutable de no-mainnet.
B24_NETWORK_ALLOWED_PREFIXES = (
    "b24alpha/",
    "configs/track_b/b24_",
    "docs/gates/b24/",
    "docs/specs/INTRADAY_B24_",
    "tests/test_b24_",
)


def is_b24_network_path(relative_path: str) -> bool:
    return relative_path.startswith(B24_NETWORK_ALLOWED_PREFIXES)


# B26 (mandato USER 2026-07-28): el único acceso de red nuevo es el colector
# público GET/WebSocket de microestructura. La prueba cita un endpoint privado
# exclusivamente como caso negativo para comprobar que la allowlist lo rechaza.
B26_READONLY_NETWORK_FILES = {
    "b26engine/collector.py",
    "tests/test_b26_data_collector.py",
}
B26_ENDPOINT_ENFORCEMENT_FILES = {
    "tests/test_b26_data_collector.py",
}


def is_b26_network_path(relative_path: str) -> bool:
    return relative_path in B26_READONLY_NETWORK_FILES


def is_readonly_live_endpoint_allowed(relative_path: str) -> bool:
    return (
        relative_path.startswith(G3_READONLY_ALLOWED_PREFIXES)
        or relative_path in G3_ENDPOINT_ENFORCEMENT_FILES
        or relative_path.startswith(B2_READONLY_ALLOWED_PREFIXES)
        or relative_path in B2_ENDPOINT_ENFORCEMENT_FILES
        or is_b8_network_path(relative_path)
        or is_b13_network_path(relative_path)
        or is_b20_network_path(relative_path)
        or is_b21_1_network_path(relative_path)
        or is_b21_2_network_path(relative_path)
        or is_b21_3_network_path(relative_path)
        or is_b24_network_path(relative_path)
        or is_b26_network_path(relative_path)
        or relative_path in B29_READONLY_NETWORK_FILES
        or relative_path in B31_READONLY_NETWORK_FILES
        # B10: descargador de datos públicos (GET sin credenciales, allowlist
        # interna de paths fapi públicos; misma clase read-only que b2data)
        or relative_path == "b10alpha/download.py"
    )


G3_PUBLIC_DATA_HOSTS = {"data.binance.vision", "fapi.binance.com", "www.binance.com", "www.okx.com"}
G3_FORBIDDEN_URL_TOKENS = (
    "listenkey", "signature", "apikey", "api_key", "timestamp=", "recvwindow",
    "/order", "/account", "/balance", "/positionrisk", "/leverage",
    "/withdraw", "/userdatastream", "/private/", "batchorders",
)
FORBIDDEN_TRADING_ENDPOINT = re.compile(
    r"(?i)(/fapi/v1/order|/fapi/v1/batchOrders|/api/v5/trade|listenKey|"
    r"X-MBX-APIKEY|OK-ACCESS-KEY|/sapi/v1/|withdraw|userDataStream)")


def validate_g3_provenance_urls(text: str) -> list[str]:
    """Valida URLs de evidencia local G3 sin confundirlas con configuración live."""
    errors: list[str] = []
    if FORBIDDEN_TRADING_ENDPOINT.search(unquote(text)):
        errors.append("forbidden trading/private endpoint token")
    for raw_url in re.findall(r"https?://[^\s\"'<>]+", text, flags=re.IGNORECASE):
        url = unquote(raw_url.rstrip(",.;)]}"))
        parsed = urlsplit(url)
        low = url.lower()
        if parsed.scheme != "https" or parsed.hostname not in G3_PUBLIC_DATA_HOSTS:
            errors.append("non-allowlisted provenance URL")
        elif any(token in low for token in G3_FORBIDDEN_URL_TOKENS):
            errors.append("forbidden provenance URL")
    return errors
CANONICAL_METADATA_FIELDS = (
    "**Estado:**", "**Canónico para:**", "**Autoridad:**",
    "**Última revisión:**", "**Sustituye:**", "**No contiene:**",
)
CANONICAL_MANIFEST_FIELDS = {
    "path", "title", "canonical_for", "status", "authority",
    "required_for_tasks", "supersedes", "last_reviewed", "gate", "validation_ids",
}
LEGACY_ACTIVE_PREFIXES = (
    "docs/architecture/", "docs/audit/", "docs/decisions/", "docs/handoffs/",
    "docs/history/", "docs/knowledge/", "docs/preregistration/", "docs/research/",
    "docs/roadmaps/", "docs/source_material/",
)
G2_UNRESOLVED = ["O-06", "O-07", "O-08", "O-10", "O-11", "O-12", "O-13", "O-14"]
G2_STATE_NAMES = {
    "G2_READY_FOR_HUMAN_RATIFICATION",
    "G2_RATIFIED_PENDING_FREEZE",
    "G2_RATIFIED_AND_FROZEN",
    "G2_CLOSED_G3_AUTHORIZED",
}
G2_STATUS_KEYS = {
    "schema_version", "gate", "preregistration_id", "preregistration_version", "status",
    "ratified", "frozen", "g3_transition_authorized", "document_path", "hash_algorithm",
    "hash_path", "hash_value", "freeze_version", "created_at", "ratified_at", "frozen_at",
    "g3_authorized_at", "ratification_authority", "ratification_record_path",
    "freeze_record_path", "g3_authorization_record_path", "unresolved_decisions",
    "next_allowed_gate", "g3_blocked", "results_present", "backtests_authorized",
    "signals_authorized", "test_final_locked", "testnet_authorized", "live_authorized",
    "real_money_authorized",
}
G1_NORMATIVE_FIELDS = (
    "Alternativas", "Decisión", "Justificación", "Consecuencias", "Riesgos",
    "Condición de reversión", "Impacto arquitectónico", "Pruebas necesarias",
    "Ratificación requerida",
)
REQUIREMENT_AUTHORITIES = {
    "SA": "docs/specs/SYSTEM_ARCHITECTURE.md",
    "DATA": "docs/specs/DATA_CONTRACT.md",
    "BT": "docs/specs/BACKTEST_CONTRACT.md",
    "CF": "docs/specs/COST_AND_FUNDING_MODEL.md",
    "RP": "docs/specs/RISK_POLICY.md",
    "RM": "docs/theory/RESEARCH_METHODS.md",
    "TS": "docs/specs/TEST_STRATEGY.md",
    "EQ-DOM": "docs/theory/DOMAIN_MODEL.md",
    "G5": "docs/gates/g5/G5_EVALUATION_CONTRACT.md",
}
REQUIREMENT_FORMATS = {
    family: re.compile(rf"{re.escape(family)}-\d{{{2 if family == 'EQ-DOM' else 3}}}")
    for family in REQUIREMENT_AUTHORITIES
}
REQUIREMENT_ID_PATTERN = re.compile(
    r"\b(?:EQ-DOM-\d{2}|(?:SA|DATA|BT|CF|RP|RM|TS|G5)-\d{3})\b"
)
SPECIAL_EVIDENCE_STATES = {"NOT_LEDGERED", "VENUE_SNAPSHOT"}


class Results:
    def __init__(self) -> None:
        self.failures: list[str] = []
        self.warnings: list[str] = []
        self.info: list[str] = []

    def check(self, condition: bool, message: str) -> None:
        if not condition:
            self.failures.append(message)

    def warn(self, condition: bool, message: str) -> None:
        if not condition:
            self.warnings.append(message)


def digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest().upper()


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="strict")


def is_safe_posix_relative(value: object) -> bool:
    if not isinstance(value, str) or not value or "\\" in value or "\x00" in value:
        return False
    path = PurePosixPath(value)
    return (
        not path.is_absolute()
        and ".." not in path.parts
        and path != PurePosixPath(".")
        and path.as_posix() == value
    )


def is_iso_timestamp(value: object) -> bool:
    if not isinstance(value, str) or not value:
        return False
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def validate_preregistration_state(status: object) -> list[str]:
    """Validate the G2 state machine without reading repository files."""
    errors: list[str] = []
    if not isinstance(status, dict):
        return ["status root must be a JSON object"]

    keys = set(status)
    if keys != G2_STATUS_KEYS:
        errors.append(f"schema keys differ: {sorted(keys ^ G2_STATUS_KEYS)}")
    if status.get("schema_version") != "1.2":
        errors.append("schema_version must be 1.2")
    if status.get("gate") != "G2":
        errors.append("gate must be G2")
    if status.get("preregistration_id") != "G2-CRYPTO-PERP-MVP":
        errors.append("unexpected preregistration_id")
    if not isinstance(status.get("preregistration_version"), str) or not status.get("preregistration_version"):
        errors.append("preregistration_version must be a non-empty string")
    if status.get("hash_algorithm") != "SHA-256":
        errors.append("hash_algorithm must be SHA-256")
    if status.get("ratification_authority") != "USER":
        errors.append("ratification_authority must be USER")
    if not is_iso_timestamp(status.get("created_at")):
        errors.append("created_at must be an ISO date or timestamp")

    for field in (
        "ratified", "frozen", "g3_transition_authorized", "g3_blocked",
        "results_present", "backtests_authorized", "signals_authorized",
        "test_final_locked", "testnet_authorized", "live_authorized",
        "real_money_authorized",
    ):
        if type(status.get(field)) is not bool:
            errors.append(f"{field} must be boolean")
    for field in (
        "document_path", "hash_path", "ratification_record_path", "freeze_record_path",
        "g3_authorization_record_path",
    ):
        value = status.get(field)
        if value is not None and not is_safe_posix_relative(value):
            errors.append(f"{field} must be a canonical repository-relative POSIX path")

    state_name = status.get("status")
    if state_name not in G2_STATE_NAMES:
        errors.append(f"unsupported state: {state_name}")
        return errors

    expected = {
        "G2_READY_FOR_HUMAN_RATIFICATION": (False, False, False, True, None),
        "G2_RATIFIED_PENDING_FREEZE": (True, False, False, True, None),
        "G2_RATIFIED_AND_FROZEN": (True, True, False, True, None),
        "G2_CLOSED_G3_AUTHORIZED": (True, True, True, False, "G3"),
    }[state_name]
    for field, value in zip(
        ("ratified", "frozen", "g3_transition_authorized", "g3_blocked", "next_allowed_gate"),
        expected,
    ):
        if status.get(field) != value:
            errors.append(f"{field} is incompatible with {state_name}")

    safety_invariants = {
        "results_present": False,
        "backtests_authorized": False,
        "signals_authorized": False,
        "test_final_locked": True,
        "testnet_authorized": False,
        "live_authorized": False,
        "real_money_authorized": False,
    }
    for field, value in safety_invariants.items():
        if status.get(field) is not value:
            errors.append(f"{field} must remain {str(value).lower()} through G3 authorization")

    ratified, frozen, g3_authorized = expected[:3]
    expected_unresolved = [] if ratified else G2_UNRESOLVED
    if status.get("unresolved_decisions") != expected_unresolved:
        errors.append("unresolved_decisions is incompatible with ratification state")

    if ratified:
        if not is_iso_timestamp(status.get("ratified_at")):
            errors.append("ratified_at is required after ratification")
        if not is_safe_posix_relative(status.get("ratification_record_path")):
            errors.append("ratification_record_path is required after ratification")
    else:
        if status.get("ratified_at") is not None:
            errors.append("ratified_at must be null before ratification")
        if status.get("ratification_record_path") is not None:
            errors.append("ratification_record_path must be null before ratification")

    if frozen:
        if not is_iso_timestamp(status.get("frozen_at")):
            errors.append("frozen_at is required after freeze")
        if not re.fullmatch(r"[0-9a-f]{64}", str(status.get("hash_value"))):
            errors.append("hash_value must be lowercase SHA-256 after freeze")
        document_path = status.get("document_path")
        hash_path = status.get("hash_path")
        frozen_pattern = r"docs/gates/g2/frozen/G2_PREREGISTRATION_v(\d+\.\d+)\.md"
        frozen_match = re.fullmatch(frozen_pattern, document_path) if isinstance(document_path, str) else None
        if frozen_match is None:
            errors.append("frozen document_path must use a versioned frozen filename")
        elif status.get("freeze_version") != frozen_match.group(1):
            errors.append("freeze_version must match the frozen document filename")
        if not is_safe_posix_relative(status.get("freeze_record_path")):
            errors.append("freeze_record_path is required after freeze")
        expected_hash_path = (
            document_path.removesuffix(".md") + ".sha256"
            if isinstance(document_path, str) and document_path.endswith(".md") else None
        )
        if hash_path != expected_hash_path:
            errors.append("hash_path must be the version-matched .sha256 manifest")
    else:
        if status.get("frozen_at") is not None:
            errors.append("frozen_at must be null before freeze")
        if status.get("hash_value") is not None:
            errors.append("hash_value must be null before freeze")
        if status.get("hash_path") is not None:
            errors.append("hash_path must be null before freeze")
        if status.get("freeze_version") is not None:
            errors.append("freeze_version must be null before freeze")
        if status.get("freeze_record_path") is not None:
            errors.append("freeze_record_path must be null before freeze")
        if status.get("document_path") != "docs/gates/g2/G2_PREREGISTRATION_TEMPLATE.md":
            errors.append("unfrozen document_path must reference the editable template")

    if g3_authorized:
        if not is_iso_timestamp(status.get("g3_authorized_at")):
            errors.append("g3_authorized_at is required for G3 authorization")
        if not is_safe_posix_relative(status.get("g3_authorization_record_path")):
            errors.append("g3_authorization_record_path is required for G3 authorization")
        if is_iso_timestamp(status.get("frozen_at")) and is_iso_timestamp(status.get("g3_authorized_at")):
            frozen_at = datetime.fromisoformat(str(status["frozen_at"]).replace("Z", "+00:00"))
            authorized_at = datetime.fromisoformat(str(status["g3_authorized_at"]).replace("Z", "+00:00"))
            if authorized_at <= frozen_at:
                errors.append("g3_authorized_at must be later than frozen_at")
    else:
        if status.get("g3_authorized_at") is not None:
            errors.append("g3_authorized_at must be null without G3 authorization")
        if status.get("g3_authorization_record_path") is not None:
            errors.append("g3_authorization_record_path must be null without G3 authorization")
    return errors


def validate_canonical_metadata(text: str) -> list[str]:
    """Validate the visible metadata block of an ACTIVE_CANONICAL Markdown file."""
    head = "\n".join(text.splitlines()[:14])
    return [f"missing canonical metadata field {field}" for field in CANONICAL_METADATA_FIELDS if field not in head]


def validate_canonical_manifest(manifest: object, root: Path = ROOT) -> list[str]:
    """Validate canonical-document authority without consulting Git."""
    errors: list[str] = []
    if not isinstance(manifest, dict) or manifest.get("schema_version") not in {
            "1.0", "2.0"}:
        return ["canonical manifest must be a schema_version 1.0 or 2.0 object"]
    documents = manifest.get("documents")
    if not isinstance(documents, list) or not documents:
        return ["canonical manifest documents must be a non-empty list"]
    consolidated = manifest.get("schema_version") == "2.0"
    if consolidated:
        declared_count = manifest.get("canonical_document_count")
        if declared_count != len(documents):
            errors.append("canonical_document_count must match documents")
        if len(documents) >= 50:
            errors.append("consolidated canonical manifest must contain fewer than 50 documents")

    paths: list[str] = []
    authorities: list[str] = []
    for index, record in enumerate(documents):
        label = f"canonical record {index}"
        if not isinstance(record, dict):
            errors.append(f"{label} must be an object")
            continue
        missing = CANONICAL_MANIFEST_FIELDS - set(record)
        extra = set(record) - CANONICAL_MANIFEST_FIELDS
        if missing or extra:
            errors.append(f"{label} fields differ: missing={sorted(missing)} extra={sorted(extra)}")
            continue
        path = record.get("path")
        canonical_for = record.get("canonical_for")
        if not is_safe_posix_relative(path):
            errors.append(f"{label} has unsafe path")
            continue
        paths.append(path)
        if not isinstance(canonical_for, str) or not canonical_for.strip():
            errors.append(f"{label} canonical_for must be non-empty")
        else:
            authorities.append(canonical_for.strip().casefold())
        record_status = record.get("status")
        if record_status not in {
                "ACTIVE_CANONICAL", "ACTIVE_RULES", "FROZEN_CANONICAL",
                "HUMAN_GATE_CLOSURE_RECORD", "HUMAN_GATE_AUTHORIZATION_RECORD",
                "HUMAN_TRANSITION_AUTHORIZATION_RECORD", "ACTIVE_CLOSURE_RECORD",
                "ACTIVE_CLOSURE_STATUS", "DRAFT_CANDIDATE",
                "ACTIVE_CANDIDATE_STATUS", "CANDIDATE_PACKET",
                "ACTIVE_AUDIT_RECORD", "HUMAN_RATIFICATION_RECORD",
                "HUMAN_AUTHORIZED_TECHNICAL_FREEZE_RECORD",
                "ACTIVE_FROZEN_STATUS", "ACTIVE_LINEAGE_RECORD",
                "ACTIVE_VALIDATION_RECORD", "HUMAN_RATIFIED_CANDIDATE",
                "ACTIVE_TRACEABILITY_RECORD", "ACTIVE_REMEDIATION_RECORD"}:
            errors.append(f"{label} has unsupported status")
        scoped_status_prefixes = {
            "HUMAN_TRANSITION_AUTHORIZATION_RECORD": "docs/gates/g5/authorizations/",
            "ACTIVE_CLOSURE_RECORD": "docs/gates/g5/v1/",
            "ACTIVE_CLOSURE_STATUS": "docs/gates/g5/v1/",
            "DRAFT_CANDIDATE": "docs/gates/g2/candidates/v2",
            "HUMAN_RATIFIED_CANDIDATE": "docs/gates/g2/candidates/v2.1/",
            "ACTIVE_CANDIDATE_STATUS": "docs/gates/g2/candidates/v2",
            "CANDIDATE_PACKET": "docs/gates/g2/candidates/v2",
            "ACTIVE_AUDIT_RECORD": "docs/audits/",
            "HUMAN_RATIFICATION_RECORD": "docs/gates/g2/ratifications/",
            "HUMAN_AUTHORIZED_TECHNICAL_FREEZE_RECORD": "docs/gates/g2/freezes/",
            "ACTIVE_FROZEN_STATUS": "docs/gates/g2/frozen/",
            "ACTIVE_LINEAGE_RECORD": "docs/gates/g2/candidates/v2",
            "ACTIVE_TRACEABILITY_RECORD": "docs/gates/g2/candidates/v2.1/",
            "ACTIVE_REMEDIATION_RECORD": "docs/gates/g2/candidates/v2.1/",
            "ACTIVE_VALIDATION_RECORD": "docs/audits/",
        }
        if record_status in scoped_status_prefixes and not str(path).startswith(
                scoped_status_prefixes[record_status]):
            errors.append(f"{label} status/path scope mismatch")
        if record.get("status") == "FROZEN_CANONICAL" and not str(path).startswith("docs/gates/g2/frozen/"):
            errors.append(f"{label} frozen canonical path must live under docs/gates/g2/frozen/")
        for field in ("required_for_tasks", "supersedes", "validation_ids"):
            if not isinstance(record.get(field), list):
                errors.append(f"{label} {field} must be a list")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(record.get("last_reviewed"))):
            errors.append(f"{label} last_reviewed must be YYYY-MM-DD")
        file_path = root / path
        if not file_path.is_file():
            errors.append(f"canonical path missing: {path}")
        elif not consolidated and record_status in {
                "ACTIVE_CANONICAL", "HUMAN_TRANSITION_AUTHORIZATION_RECORD",
                "ACTIVE_CLOSURE_RECORD", "DRAFT_CANDIDATE", "CANDIDATE_PACKET",
                "ACTIVE_AUDIT_RECORD"} and file_path.suffix.lower() == ".md":
            errors.extend(f"{path}: {message}" for message in validate_canonical_metadata(read_text(file_path)))

    if len(paths) != len(set(paths)):
        errors.append("duplicate canonical path")
    if len(authorities) != len(set(authorities)):
        errors.append("duplicate canonical authority")
    return errors


def validate_archive_banner(text: str) -> list[str]:
    lines = text.splitlines()
    expected = (
        "> HISTÓRICO / NO OPERATIVO.",
        "> No usar como instrucción actual.",
    )
    errors: list[str] = []
    if tuple(lines[:2]) != expected:
        errors.append("archive banner missing or malformed")
    if len(lines) < 3 or not re.fullmatch(r"> Sustituido por: `[^`]+`\.", lines[2]):
        errors.append("archive canonical replacement missing")
    return errors


def validate_active_archive_links(text: str) -> list[str]:
    """Allow archive links only under an explicit H2 lineage section."""
    errors: list[str] = []
    section = ""
    link_pattern = re.compile(r"!?\[[^\]]*\]\((<[^>]+>|[^)\s]+)")
    for line_number, line in enumerate(text.splitlines(), start=1):
        heading = re.match(r"^##\s+(.+)$", line)
        if heading:
            section = heading.group(1).strip().casefold()
        for match in link_pattern.finditer(line):
            target = unquote(match.group(1).strip("<>")).replace("\\", "/")
            if "archive/" in target and not section.startswith("linaje"):
                errors.append(f"active archive link outside lineage at line {line_number}: {target}")
    return errors


def validate_skill_file(skill_path: Path, root: Path = ROOT) -> list[str]:
    errors: list[str] = []
    if not skill_path.is_file():
        return [f"missing skill: {skill_path}"]
    text = read_text(skill_path)
    match = re.match(r"\A---\n(.*?)\n---\n", text, flags=re.DOTALL)
    if not match:
        return [f"skill frontmatter missing: {skill_path}"]
    frontmatter = match.group(1)
    fields = [line.split(":", 1)[0].strip() for line in frontmatter.splitlines() if ":" in line]
    if fields != ["name", "description"]:
        errors.append(f"skill frontmatter must contain only name and description: {skill_path}")
    name_match = re.search(r"(?m)^name:\s*(\S+)\s*$", frontmatter)
    description_match = re.search(r"(?m)^description:\s*(.+)$", frontmatter)
    expected_name = skill_path.parent.name
    if not name_match or name_match.group(1) != expected_name:
        errors.append(f"skill name does not match directory: {skill_path}")
    if not description_match or "TODO" in description_match.group(1) or len(description_match.group(1)) < 40:
        errors.append(f"skill description is incomplete: {skill_path}")
    workflow_matches = re.findall(r"`([^`]*docs/workflows/[A-Z_]+\.md)`", text)
    if len(workflow_matches) != 1:
        errors.append(f"skill must reference exactly one canonical workflow: {skill_path}")
    else:
        workflow = (skill_path.parent / workflow_matches[0]).resolve()
        try:
            workflow.relative_to(root.resolve())
        except ValueError:
            errors.append(f"skill workflow escapes repository: {skill_path}")
        else:
            if not workflow.is_file():
                errors.append(f"skill workflow missing: {workflow_matches[0]}")
    if "validator" not in text.casefold() or "git diff --check" not in text:
        errors.append(f"skill lacks required validation outputs: {skill_path}")
    if "Never authorize" not in text and "does not" not in text:
        errors.append(f"skill must deny gate authority: {skill_path}")
    return errors


def validate_agent_entrypoints(root: Path = ROOT) -> list[str]:
    errors: list[str] = []
    expected_root = {"AGENTS.md", "CLAUDE.md", "README.md"}
    # Resolve only the three governed entrypoints.  Deliberately do not glob or
    # inspect unrelated root Markdown: local-only material can be explicitly
    # outside the repository's documentation authority.
    missing_root = sorted(
        name for name in expected_root if not (root / name).is_file())
    if missing_root:
        errors.append(f"missing root markdown entrypoints: {missing_root}")
    agents = root / "AGENTS.md"
    claude = root / "CLAUDE.md"
    docs_claude = root / "docs" / "CLAUDE.md"
    if not agents.is_file() or len(read_text(agents).splitlines()) > 160:
        errors.append("AGENTS.md must be present and <=160 lines")
    if not claude.is_file() or len(read_text(claude).splitlines()) > 20:
        errors.append("CLAUDE.md must be present and <=20 lines")
    elif not read_text(claude).startswith("@AGENTS.md\n"):
        errors.append("CLAUDE.md must import @AGENTS.md first")
    if not docs_claude.is_file() or not read_text(docs_claude).startswith("@AGENTS.md\n"):
        errors.append("docs/CLAUDE.md must import local @AGENTS.md first")
    return errors


def validate_g1_protected_decisions(current: str, tagged: str) -> list[str]:
    errors: list[str] = []
    for decision in ("D-20", "D-21", "D-22"):
        current_match = re.search(rf"(?ms)^## {decision} —.*?(?=^## |\Z)", current)
        tagged_match = re.search(rf"(?ms)^## {decision} —.*?(?=^## |\Z)", tagged)
        if not current_match:
            errors.append(f"missing current protected decision block: {decision}")
        if not tagged_match:
            errors.append(f"missing tagged protected decision block: {decision}")
        if not current_match or not tagged_match:
            continue
        for label in G1_NORMATIVE_FIELDS:
            pattern = rf"(?m)^- \*\*{re.escape(label)}:\*\*.*$"
            current_field = re.search(pattern, current_match.group(0))
            tagged_field = re.search(pattern, tagged_match.group(0))
            if not current_field or not tagged_field or current_field.group(0) != tagged_field.group(0):
                errors.append(f"{decision} normative field differs from g1-ratified: {label}")
    return errors


def validate_archive_index(index_text: str, root: Path, tracked: set[str]) -> list[str]:
    errors: list[str] = []
    listed: set[str] = set()
    for line in index_text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) < 9:
            continue
        rel = cells[1].strip("` ")
        sha = cells[7].strip("` ")
        if not rel.startswith("docs/archive/"):
            continue
        listed.add(rel)
        path = root / rel
        if not path.is_file() or rel not in tracked:
            errors.append(f"archive index target missing/untracked: {rel}")
            continue
        if not re.fullmatch(r"[0-9a-f]{64}", sha):
            errors.append(f"archive index hash malformed: {rel}")
        elif digest(path).lower() != sha:
            errors.append(f"archive index hash mismatch: {rel}")
    archived_files = {
        rel for rel in tracked
        if rel.startswith("docs/archive/") and rel != "docs/archive/ARCHIVE_INDEX.md"
    }
    if listed != archived_files:
        errors.append(f"archive index inventory differs: {sorted(listed ^ archived_files)}")
    return errors


def parse_ledger_states(ledger_text: str) -> dict[str, str]:
    """Return the explicit reading state for each key represented in ledger tables."""
    states: dict[str, str] = {}
    for line in ledger_text.splitlines():
        if not line.startswith("|") or re.match(r"^\|\s*[-:]", line):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if not cells or cells[0].casefold() in {"clave", "fuente"}:
            continue
        state = next((cell.strip("`") for cell in cells[1:] if cell.strip("`") in ALLOWED_LEDGER_STATES), None)
        if state is None:
            continue
        for key in re.findall(r"[A-Za-z][A-Za-z0-9_:-]+", cells[0]):
            states[key] = state
    return states


def validate_evidence_map_coverage(evidence_text: str, ledger_text: str) -> list[str]:
    """Prevent the evidence map from claiming more reading than the ledger records."""
    errors: list[str] = []
    ledger_states = parse_ledger_states(ledger_text)
    state_pattern = re.compile(r"\b(" + "|".join(sorted(ALLOWED_LEDGER_STATES)) + r")\b")
    for line_number, line in enumerate(evidence_text.splitlines(), start=1):
        if not line.startswith("|") or re.match(r"^\|\s*[-:]", line):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) < 3:
            continue
        keys = re.findall(r"@([A-Za-z][A-Za-z0-9_:-]+)", cells[0])
        if not keys:
            continue
        coverage = cells[2]
        claimed_states = set(state_pattern.findall(coverage))
        for key in keys:
            expected = ledger_states.get(key)
            if expected is None:
                if "NOT_LEDGERED" not in coverage:
                    errors.append(f"evidence map line {line_number}: {key} is absent from ledger without NOT_LEDGERED")
            elif claimed_states != {expected}:
                errors.append(
                    f"evidence map line {line_number}: {key} coverage {sorted(claimed_states)} "
                    f"differs from ledger {expected}"
                )
    return errors


def h2_section(text: str, title: str) -> str:
    """Return an exact H2 section body, or an empty string when absent."""
    match = re.search(rf"(?ms)^## {re.escape(title)}\s*\n(.*?)(?=^## |\Z)", text)
    return match.group(1) if match else ""


def markdown_table_rows(text: str) -> list[list[str]]:
    rows: list[list[str]] = []
    for line in text.splitlines():
        if not line.startswith("|") or re.match(r"^\|\s*[-:]", line):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if cells:
            rows.append(cells)
    return rows


def table_row(text: str, first_cell: str) -> list[str] | None:
    for cells in markdown_table_rows(text):
        if cells[0].strip("` ") == first_cell:
            return cells
    return None


def require_tokens(errors: list[str], label: str, text: str, tokens: set[str]) -> None:
    missing = sorted(token for token in tokens if token not in text)
    if missing:
        errors.append(f"{label} missing structured tokens: {missing}")


def require_table_contract(
    errors: list[str], label: str, section: str, rows: dict[str, set[str]]
) -> None:
    """Require named Markdown-table rows and the semantic fields within each row."""
    for name, tokens in rows.items():
        cells = table_row(section, name)
        if cells is None:
            errors.append(f"{label} missing structured row: {name}")
            continue
        require_tokens(errors, f"{label} row {name}", " ".join(cells[1:]), tokens)


def validate_evidence_states(evidence_text: str) -> list[str]:
    """Require one exact canonical coverage state per evidence-map row."""
    errors: list[str] = []
    allowed = ALLOWED_LEDGER_STATES | SPECIAL_EVIDENCE_STATES
    state_tokens = re.compile(r"\b[A-Z]+(?:_[A-Z]+)+\b")
    section = h2_section(evidence_text, "Mapa operativo")
    if not section:
        return ["evidence map is missing Mapa operativo"]
    for line_number, cells in enumerate(markdown_table_rows(section), start=1):
        if len(cells) < 3 or cells[0].casefold() == "fuente":
            continue
        declared = cells[2].split("+", 1)[0].strip("` ")
        if declared not in allowed:
            errors.append(
                f"evidence row {line_number} has non-canonical state: {declared or '<empty>'}"
            )
    for forbidden in ("METADATA_ONLY", "PENDING_ACCESS"):
        if forbidden in state_tokens.findall(evidence_text):
            errors.append(f"evidence map uses obsolete state: {forbidden}")
    return errors


def extract_requirement_definitions(text: str, family: str) -> tuple[list[str], list[str]]:
    """Extract definition IDs from the first cell of Markdown tables."""
    definitions: list[str] = []
    errors: list[str] = []
    pattern = REQUIREMENT_FORMATS[family]
    prefix = f"{family}-"
    for cells in markdown_table_rows(text):
        candidate = cells[0].strip("` ")
        if not candidate.startswith(prefix):
            continue
        if not pattern.fullmatch(candidate):
            errors.append(f"malformed {family} definition ID: {candidate}")
        else:
            definitions.append(candidate)
    return definitions, errors


def validate_requirement_coverage(
    authority_texts: dict[str, str], test_strategy: str
) -> tuple[list[str], dict[str, int]]:
    """Validate individual requirement/equation authority and TEST_STRATEGY coverage."""
    errors: list[str] = []
    counts: dict[str, int] = {}
    definitions: set[str] = set()

    for family, path in REQUIREMENT_AUTHORITIES.items():
        text = authority_texts.get(path)
        if text is None:
            errors.append(f"missing requirement authority input: {path}")
            counts[family] = 0
            continue
        ids, format_errors = extract_requirement_definitions(text, family)
        errors.extend(f"{path}: {message}" for message in format_errors)
        duplicates = sorted(item for item, count in Counter(ids).items() if count > 1)
        if duplicates:
            errors.append(f"{path}: duplicate definition IDs: {duplicates}")
        counts[family] = len(set(ids))
        definitions.update(ids)

    coverage = h2_section(test_strategy, "Matriz de cobertura normativa")
    if not coverage:
        errors.append("TEST_STRATEGY missing Matriz de cobertura normativa")
        return errors, counts
    id_atom = r"(?:EQ-DOM-\d{2}|(?:SA|DATA|BT|CF|RP|RM|TS)-\d{3})"
    if re.search(rf"{id_atom}\s*(?:…|\.\.|–|—|-)\s*{id_atom}", coverage):
        errors.append("TEST_STRATEGY coverage must not use requirement ID ranges")
    coverage_ids = REQUIREMENT_ID_PATTERN.findall(coverage)
    duplicate_coverage = sorted(item for item, count in Counter(coverage_ids).items() if count > 1)
    if duplicate_coverage:
        errors.append(f"duplicate individual coverage IDs: {duplicate_coverage}")
    missing = sorted(definitions - set(coverage_ids))
    orphan = sorted(set(coverage_ids) - definitions)
    if missing:
        errors.append(f"requirements without individual TEST_STRATEGY coverage: {missing}")
    if orphan:
        errors.append(f"orphan TEST_STRATEGY coverage IDs: {orphan}")
    return errors, counts


def validate_engineering_contracts(documents: dict[str, str]) -> list[str]:
    """Validate the structured hardening contracts without implementing them."""
    errors: list[str] = []
    required_paths = set(REQUIREMENT_AUTHORITIES.values()) | {"docs/theory/EVIDENCE_MAP.md"}
    missing_paths = sorted(required_paths - set(documents))
    if missing_paths:
        return [f"missing engineering contract input: {path}" for path in missing_paths]

    domain = documents["docs/theory/DOMAIN_MODEL.md"]
    research = documents["docs/theory/RESEARCH_METHODS.md"]
    evidence = documents["docs/theory/EVIDENCE_MAP.md"]
    architecture = documents["docs/specs/SYSTEM_ARCHITECTURE.md"]
    data = documents["docs/specs/DATA_CONTRACT.md"]
    backtest = documents["docs/specs/BACKTEST_CONTRACT.md"]
    costs = documents["docs/specs/COST_AND_FUNDING_MODEL.md"]
    risk = documents["docs/specs/RISK_POLICY.md"]
    tests = documents["docs/specs/TEST_STRATEGY.md"]

    accounting_tokens = {
        "wallet_balance_t", "unrealized_pnl_t", "pending_cashflows_t", "equity_t",
        "realized_price_pnl", "settled_funding", "pending_funding", "trading_fee",
        "liquidation_fee", "hypothetical_transfer_deposit", "other_signed_cashflow",
    }
    accounting_rows = {
        "wallet_balance_t": {"saldo realizado", "liquidados"},
        "unrealized_pnl_t": {"posiciones abiertas", "mark"},
        "pending_cashflows_t": {"únicamente", "no asentados"},
        "equity_t": {"wallet_balance_t", "unrealized_pnl_t", "pending_cashflows_t"},
        "cashflow_exact_once": {"exactamente una vez", "wallet_balance_t", "pending_cashflows_t", "nunca en ambos"},
        "pending_to_settled": {"pendiente", "wallet"},
    }
    domain_accounting = h2_section(domain, "Semántica contable de equity y cashflows")
    backtest_ledger = h2_section(backtest, "Ledger, posiciones y P&L")
    require_tokens(errors, "DOMAIN_MODEL accounting", domain_accounting, accounting_tokens)
    require_tokens(errors, "BACKTEST ledger", backtest_ledger, accounting_tokens)
    require_table_contract(errors, "DOMAIN_MODEL accounting", domain_accounting, accounting_rows)
    require_table_contract(errors, "BACKTEST ledger", backtest_ledger, accounting_rows)
    require_tokens(errors, "COST accounting", h2_section(costs, "Identidad y signos"), accounting_tokens - {"equity_t"})

    envelope = h2_section(data, "Envelope común")
    temporal = h2_section(data, "Contrato temporal por dataset")
    require_tokens(
        errors,
        "DATA envelope",
        envelope,
        {"event_time", "available_time", "observed_at", "ingested_at", "valid_from", "valid_to", "interval_start", "interval_end", "int64", "milisegundos"},
    )
    temporal_fields = (
        "event_time", "available_time", "observed_at", "ingested_at",
        "valid_from", "valid_to", "interval_start", "interval_end",
    )
    for field in temporal_fields:
        row = table_row(envelope, field)
        if row is None or len(row) < 3:
            errors.append(f"DATA envelope missing temporal field row: {field}")
            continue
        if "int64" not in row[1] or "epoch ms UTC" not in row[1]:
            errors.append(f"DATA envelope temporal field is not canonical int64 epoch ms UTC: {field}")
    if "ns/ms declarado" in data:
        errors.append("DATA_CONTRACT retains ambiguous normalized ns/ms representation")
    require_tokens(
        errors,
        "DATA temporal contract",
        temporal,
        {"event_time=interval_end", "event_time=funding_time", "event_time=observed_at", "event_time=valid_from", "source_version"},
    )
    require_table_contract(
        errors,
        "DATA temporal contract",
        temporal,
        {
            "barras": {"interval_start", "inclusivo", "interval_end", "exclusivo", "event_time=interval_end", "latencia"},
            "funding settlement": {"event_time=funding_time", "available_time"},
            "funding estimate": {"event_time=observed_at", "target_funding_time", "available_time", "revision_id"},
            "open interest": {"event_time=observed_at", "available_time"},
            "specs, tiers y schedule": {"event_time=valid_from", "valid_to", "observed_at", "available_time"},
            "corrección del proveedor": {"event_time", "source_version", "available_time", "raw anterior"},
        },
    )
    for dataset in ("funding_settlement", "funding_estimate", "premium_index", "funding_schedule"):
        if table_row(h2_section(data, "Datasets requeridos"), dataset) is None:
            errors.append(f"DATA_CONTRACT missing distinct dataset row: {dataset}")

    funding_tokens = {"funding_settlement", "funding_estimate", "premium_index"}
    for label, text in (
        ("DOMAIN_MODEL funding", h2_section(domain, "Funding")),
        ("RESEARCH_METHODS point-in-time", h2_section(research, "Point-in-time y amenazas de leakage")),
        ("DATA temporal", temporal),
        ("BACKTEST funding", h2_section(backtest, "Costos y funding")),
        ("COST funding", h2_section(costs, "Funding")),
        ("TEST timestamps", h2_section(tests, "Pruebas de causalidad y timestamps")),
    ):
        require_tokens(errors, label, text, funding_tokens)

    liquidation = h2_section(architecture, "Liquidación sin ciclo")
    flow = [
        "LedgerStateSnapshot", "MarginEvaluator/LiquidationModel", "LiquidationIntent",
        "ExecutionSimulator", "Fill/LiquidationEvent", "Ledger.apply(event)",
    ]
    require_tokens(errors, "SYSTEM liquidations", liquidation, set(flow) | {"maintenance_requirement", "equity", "liquidation_fee"})
    positions = [liquidation.find(token) for token in flow]
    if any(position < 0 for position in positions) or positions != sorted(positions):
        errors.append("SYSTEM liquidation flow is missing or out of order")
    arc12 = table_row(h2_section(architecture, "Módulos y responsabilidades"), "ARC-12")
    if arc12 is None or len(arc12) < 4:
        errors.append("SYSTEM_ARCHITECTURE missing ARC-12 module row")
    elif "CostModel" in arc12[3] or "ARC-11" in arc12[3]:
        errors.append("LiquidationModel dependency cell must not include CostModel/ARC-11")

    risk_states = {
        "BLOCK_NEW_EXPOSURE", "REDUCE_ONLY_INTENT", "EMERGENCY_FLATTEN_INTENT",
        "FLATTEN_PENDING", "CONFIRMED_FLAT", "PAUSED", "FAILED_CLOSED",
    }
    require_tokens(errors, "RISK pause state machine", h2_section(risk, "Pausa, degradación y rearme"), risk_states | {"fills/eventos reconciliados"})

    schedule_text = temporal + h2_section(tests, "Pruebas de causalidad y timestamps")
    require_tokens(errors, "funding schedules", schedule_text, {"8h", "4h", "2h", "1h", "schedule", "símbolos"})
    for line in tests.splitlines():
        if "00/08/16" in line and ("fixture" not in line or "universal" not in line):
            errors.append("00/08/16 may appear only as a non-universal representative fixture")

    numeric = h2_section(backtest, "Contrato numérico y de serialización")
    require_tokens(
        errors,
        "BACKTEST numeric contract",
        numeric,
        {"Decimal", "float", "NaN", "infinito", "-0.0", "UTF-8", "claves ordenadas", "int64", "locale", "LF", "Windows/Linux", "normalized_logical_hash", "artifact_byte_hash", "ingested_at", "versión de Python", "environment lock"},
    )
    rounding = h2_section(backtest, "Reglas exactas de redondeo")
    for intent in ("cantidad", "precio ejecutable buy", "precio ejecutable sell", "orden límite simulada"):
        if table_row(rounding, intent) is None:
            errors.append(f"BACKTEST rounding table missing intent: {intent}")
    require_tokens(errors, "BACKTEST rounding validation", rounding, {"tickSize", "stepSize", "minQty", "maxQty", "minNotional", "multiplier", "residual"})

    sa007 = table_row(h2_section(architecture, "Requisitos y pruebas"), "SA-007")
    if sa007 is None:
        errors.append("SYSTEM_ARCHITECTURE missing SA-007")
    else:
        require_tokens(errors, "SA-007", " ".join(sa007), {"G0–G9", "LiveOrderTransport", "G10", "proyecto separado", "mandato humano"})

    g5 = table_row(h2_section(tests, "Criterios por gate"), "G5")
    if g5 is None:
        errors.append("TEST_STRATEGY missing G5 acceptance row")
    else:
        g5_text = " ".join(g5)
        require_tokens(errors, "G5 acceptance", g5_text, {"verifica", "congelado en G2", "no crea ni modifica", "versión/ADR", "clasificación material"})

    universe_tokens = {"estrictamente rezagada", "available_time <= universe_decision_time", "warm-up", "retornos futuros"}
    require_tokens(errors, "DATA point-in-time universe", h2_section(data, "Universo point-in-time"), universe_tokens)
    require_tokens(errors, "RESEARCH point-in-time universe", h2_section(research, "Point-in-time y amenazas de leakage"), universe_tokens)

    hashes = h2_section(data, "Versionado, checksums y manifests")
    require_tokens(errors, "DATA hash layers", hashes, {"source_byte_hash", "normalized_logical_hash", "artifact_byte_hash", "ingested_at", "metadata externa"})
    errors.extend(validate_evidence_states(evidence))
    return errors


def git_tracked(results: Results) -> set[str]:
    try:
        process = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=ROOT,
            check=True,
            capture_output=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        results.failures.append(f"git ls-files failed: {exc}")
        return set()
    return {item.decode("utf-8").replace("\\", "/") for item in process.stdout.split(b"\0") if item}


def bib_entries(text: str) -> list[tuple[str, str, dict[str, str]]]:
    starts = list(re.finditer(r"(?m)^@(\w+)\s*\{\s*([^,\s]+)\s*,", text))
    parsed: list[tuple[str, str, dict[str, str]]] = []
    for index, match in enumerate(starts):
        end = starts[index + 1].start() if index + 1 < len(starts) else len(text)
        body = text[match.end():end]
        fields = {
            name.lower(): value.strip()
            for name, value in re.findall(
                r"(?m)^\s*(\w+)\s*=\s*\{([^}]*(?:\}[^,\n]*)?)\}\s*,?", body
            )
        }
        parsed.append((match.group(1).lower(), match.group(2), fields))
    return parsed


def tracked_paths(tracked: set[str], suffixes: set[str] | None = None) -> list[Path]:
    paths: list[Path] = []
    for rel in sorted(tracked):
        path = ROOT / rel
        if not path.is_file():
            continue
        if suffixes is None or path.suffix.lower() in suffixes:
            paths.append(path)
    return paths


def is_active_local(path: Path) -> bool:
    rel = path.relative_to(ROOT).as_posix()
    return not rel.startswith(LOCAL_EXCLUDED_PREFIXES)


def check_bibtex_and_citations(results: Results, tracked: set[str]) -> tuple[int, int]:
    bib_path = ROOT / "references.bib"
    results.check("references.bib" in tracked and bib_path.is_file(), "references.bib is not tracked/present")
    if not bib_path.is_file():
        return 0, 0

    entries = bib_entries(read_text(bib_path))
    keys = [key for _, key, _ in entries]
    results.check(not [key for key, count in Counter(keys).items() if count > 1], "duplicate BibTeX key")

    dois: list[str] = []
    for entry_type, key, fields in entries:
        required = {"author", "title", "year"}
        if entry_type == "article":
            required |= {"journal", "volume", "pages"}
        elif entry_type == "book":
            required.add("publisher")
        elif entry_type == "techreport":
            required.add("institution")
        results.check(required <= fields.keys(), f"missing required BibTeX field: {key}")
        if "doi" in fields:
            dois.append(fields["doi"].lower().removeprefix("https://doi.org/"))
    results.check(not [doi for doi, count in Counter(dois).items() if count > 1], "duplicate DOI")

    cited: set[str] = set()
    for path in tracked_paths(tracked, {".md"}):
        for group in re.findall(r"\[\s*@([^\]]+)\]", read_text(path)):
            cited |= set(re.findall(r"@?([A-Za-z][A-Za-z0-9_:-]*)", group))
    results.check(not (cited - set(keys)), f"orphan citations: {sorted(cited - set(keys))}")
    results.check(not (set(keys) - cited), f"unused entries: {sorted(set(keys) - cited)}")
    return len(entries), len(cited)


def load_download_manifest(results: Results) -> list[dict[str, str]]:
    path = ROOT / "bibliografia" / "sources_manifest.csv"
    if not path.is_file():
        results.failures.append("missing bibliografia/sources_manifest.csv")
        return []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    required = {"title", "sha256", "size_bytes", "relative_path", "verification_status"}
    results.check(bool(rows) and required <= set(rows[0]), "download manifest missing required columns")
    results.check(len(rows) == 27, f"expected 27 download rows, found {len(rows)}")
    relative_paths = [row.get("relative_path", "") for row in rows]
    hashes = [row.get("sha256", "").upper() for row in rows]
    results.check(not [item for item, count in Counter(relative_paths).items() if count > 1], "duplicate download path")
    results.check(not [item for item, count in Counter(hashes).items() if count > 1], "duplicate download SHA-256")
    for row in rows:
        rel = row.get("relative_path", "")
        sha = row.get("sha256", "")
        size = row.get("size_bytes", "")
        results.check(bool(rel) and not Path(rel).is_absolute() and ".." not in Path(rel).parts, f"unsafe download path: {rel}")
        results.check(bool(re.fullmatch(r"[A-Fa-f0-9]{64}", sha)), f"invalid manifest SHA-256: {rel}")
        results.check(size.isdigit(), f"invalid manifest size: {rel}")
    return rows


def check_canonical_documentation(results: Results, tracked: set[str]) -> None:
    for message in validate_agent_entrypoints():
        results.failures.append(message)

    manifest_rel = "docs/CANONICAL_DOCS.json"
    manifest_path = ROOT / manifest_rel
    results.check(manifest_rel in tracked and manifest_path.is_file(), "canonical manifest missing/untracked")
    manifest: object = {}
    if manifest_path.is_file():
        try:
            manifest = json.loads(read_text(manifest_path))
        except (json.JSONDecodeError, UnicodeError) as exc:
            results.failures.append(f"invalid canonical manifest JSON: {exc}")
        else:
            for message in validate_canonical_manifest(manifest):
                results.failures.append(f"canonical manifest: {message}")
            if isinstance(manifest, dict) and isinstance(manifest.get("documents"), list):
                for record in manifest["documents"]:
                    if isinstance(record, dict) and isinstance(record.get("path"), str):
                        results.check(record["path"] in tracked, f"canonical document is untracked: {record['path']}")

    legacy = sorted(rel for rel in tracked if rel.startswith(LEGACY_ACTIVE_PREFIXES))
    results.check(not legacy, f"legacy canonical paths remain active: {legacy}")

    archive_markdown = sorted(rel for rel in tracked if rel.startswith("docs/archive/") and rel.endswith(".md"))
    results.check(bool(archive_markdown), "archive must retain historical Markdown")
    for rel in archive_markdown:
        for message in validate_archive_banner(read_text(ROOT / rel)):
            results.failures.append(f"{rel}: {message}")

    index_rel = "docs/archive/ARCHIVE_INDEX.md"
    index_path = ROOT / index_rel
    if index_path.is_file():
        index_text = read_text(index_path)
        results.check("PENDING_COMMIT" not in index_text, "archive index contains unresolved commit placeholder")
        for message in validate_archive_index(index_text, ROOT, tracked):
            results.failures.append(message)

    migration = ROOT / "docs" / "archive" / "audits" / "CANONICAL_DOCUMENTATION_MIGRATION_REPORT.md"
    if migration.is_file():
        migration_text = read_text(migration)
        results.check("PENDING_COMMIT" not in migration_text, "migration report contains unresolved commit placeholder")
        results.check(len(re.findall(r"(?m)^\| `", migration_text)) == 67, "migration report must contain 67 baseline Markdown rows")

    skill_paths = [
        ROOT / root / "skills" / name / "SKILL.md"
        for root in (".claude", ".agents")
        for name in ("quant-research-change", "pre-commit-audit")
    ]
    for skill_path in skill_paths:
        for message in validate_skill_file(skill_path):
            results.failures.append(message)


def check_engineering_contracts(results: Results, tracked: set[str]) -> None:
    paths = sorted(set(REQUIREMENT_AUTHORITIES.values()) | {"docs/theory/EVIDENCE_MAP.md"})
    documents: dict[str, str] = {}
    for rel in paths:
        path = ROOT / rel
        results.check(rel in tracked and path.is_file(), f"engineering contract missing/untracked: {rel}")
        if path.is_file():
            documents[rel] = read_text(path)
    if set(paths) != set(documents):
        return

    for message in validate_engineering_contracts(documents):
        results.failures.append(f"engineering contract: {message}")
    test_strategy = documents["docs/specs/TEST_STRATEGY.md"]
    coverage_errors, counts = validate_requirement_coverage(documents, test_strategy)
    for message in coverage_errors:
        results.failures.append(f"requirement coverage: {message}")

    normative_families = ("SA", "DATA", "BT", "CF", "RP", "RM")
    normative = sum(counts.get(family, 0) for family in normative_families)
    test_system = counts.get("TS", 0)
    equations = counts.get("EQ-DOM", 0)
    breakdown = ", ".join(f"{family}={counts.get(family, 0)}" for family in REQUIREMENT_AUTHORITIES)
    results.info.append(
        f"engineering IDs: normative={normative}; TS={test_system}; "
        f"EQ-DOM={equations}; combined={normative + test_system + equations} ({breakdown})"
    )


def check_structure_and_decisions(results: Results, tracked: set[str]) -> tuple[int, int, int]:
    check_canonical_documentation(results, tracked)
    check_engineering_contracts(results, tracked)
    for rel in (
        ".gitignore", ".gitattributes", "references.bib",
        "bibliografia/REDISTRIBUTION_POLICY.md", "bibliografia/hash_preregistration.py",
        "bibliografia/validate_research.py", "tests/test_hash_preregistration.py",
        "tests/test_canonical_docs.py",
    ):
        results.check(rel in tracked and (ROOT / rel).is_file(), f"missing/untracked required support file: {rel}")

    decisions_path = ROOT / "docs" / "core" / "DECISIONS.md"
    if not decisions_path.is_file():
        results.failures.append("missing docs/core/DECISIONS.md")
        return 0, 0, 0
    decisions = read_text(decisions_path)
    blocks = re.split(r"(?m)(?=^## D-\d+ —)", decisions)[1:]
    labels = [
        "Estado", "Fecha", "Problema", "Alternativas", "Evidencia", "Decisión", "Justificación",
        "Consecuencias", "Riesgos", "Condición de reversión", "Impacto arquitectónico",
        "Pruebas necesarias", "Ratificación requerida",
    ]
    results.check(len(blocks) == 40, f"expected 40 ADR, found {len(blocks)}")
    for block in blocks:
        match = re.search(r"D-\d+", block)
        decision = match.group(0) if match else "unknown ADR"
        for label in labels:
            results.check(f"**{label}:**" in block, f"{decision} missing {label}")

    try:
        tagged_process = subprocess.run(
            ["git", "show", "g1-ratified:02_DECISIONS.md"],
            cwd=ROOT,
            check=True,
            capture_output=True,
        )
        tagged_decisions = tagged_process.stdout.decode("utf-8", errors="strict")
    except (OSError, subprocess.CalledProcessError, UnicodeError) as exc:
        tagged_decisions = ""
        results.failures.append(
            f"cannot load ratified Git baseline g1-ratified:02_DECISIONS.md: {exc}"
        )
    for message in validate_g1_protected_decisions(decisions, tagged_decisions):
        results.failures.append(message)

    open_path = ROOT / "docs" / "core" / "OPEN_DECISIONS.md"
    if not open_path.is_file():
        results.failures.append("missing docs/core/OPEN_DECISIONS.md")
        return len(blocks), 0, 0
    open_doc = read_text(open_path)
    rows = re.findall(r"(?m)^\|\s*(O-\d+)\s*\|", open_doc)
    results.check(len(rows) == 26, f"expected 26 open-decision rows, found {len(rows)}")
    results.check(len(set(rows)) == len(rows), "duplicate open decision IDs")
    resolved = len(re.findall(r"(?m)^\|\s*O-\d+\s*\|[^|]*\|\s*RESUELTA", open_doc))
    results.check(resolved == 26, f"expected 26 resolved decisions, found {resolved}")
    return len(blocks), len(rows), resolved


def check_notes_and_ledger(results: Results, tracked: set[str]) -> tuple[int, int]:
    p0_notes = sorted((ROOT / "bibliografia" / "notes").glob("*.md"))
    results.check(len(p0_notes) == 6, f"expected 6 P0 notes, found {len(p0_notes)}")
    for note in p0_notes:
        rel = note.relative_to(ROOT).as_posix()
        results.check(rel in tracked, f"P0 note is not tracked: {rel}")
        fields = {int(number) for number in re.findall(r"(?m)^(\d+)\.\s+\*\*", read_text(note))}
        results.check(fields == set(range(1, 19)), f"incomplete P0 note: {note.name}")

    manual_notes = sorted((ROOT / "bibliografia" / "notes" / "manual").glob("*.md"))
    results.check(len(manual_notes) >= 4, f"expected >=4 manual notes, found {len(manual_notes)}")
    for note in manual_notes:
        rel = note.relative_to(ROOT).as_posix()
        results.check(rel in tracked, f"manual note is not tracked: {rel}")
        numbers = [int(number) for number in re.findall(r"(?m)^(\d+)\.\s+\*\*", read_text(note))]
        results.check(numbers == list(range(1, 26)), f"manual note must have exactly ordered fields 1..25: {note.name}")

    ledger_path = ROOT / "docs" / "references" / "READING_LEDGER.md"
    if not ledger_path.is_file():
        results.failures.append("missing READING_LEDGER.md")
        return len(p0_notes), len(manual_notes)
    ledger = read_text(ledger_path)
    for note_ref in sorted(set(re.findall(r"`(notes/(?:manual/)?[^`]+\.md)`", ledger))):
        note_path = ROOT / "bibliografia" / note_ref
        results.check(note_path.is_file(), f"ledger cites missing note: {note_ref}")
        results.check(note_path.relative_to(ROOT).as_posix() in tracked, f"ledger cites untracked note: {note_ref}")

    for line_number, line in enumerate(ledger.splitlines(), start=1):
        if not line.startswith("|") or re.match(r"^\|\s*[-:]+", line):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if not cells or cells[0].lower() in {"clave", "fuente"}:
            continue
        state_cell = cells[2] if len(cells) >= 4 else cells[1] if len(cells) >= 3 else ""
        state = state_cell.strip("`")
        results.check(state in ALLOWED_LEDGER_STATES, f"invalid ledger state at line {line_number}: {state_cell}")
        if state == "COMPLETE_ARTICLE":
            refs = re.findall(r"`(notes/(?:manual/)?[^`]+\.md)`", line)
            results.check(bool(refs), f"COMPLETE_ARTICLE without note at ledger line {line_number}")

    evidence_path = ROOT / "docs" / "theory" / "EVIDENCE_MAP.md"
    results.check(evidence_path.is_file(), "missing docs/theory/EVIDENCE_MAP.md")
    if evidence_path.is_file():
        for message in validate_evidence_map_coverage(read_text(evidence_path), ledger):
            results.failures.append(message)
    return len(p0_notes), len(manual_notes)


def check_markdown_links(results: Results, tracked: set[str]) -> None:
    link_pattern = re.compile(r"!?\[[^\]]*\]\((<[^>]+>|[^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\)")
    for path in tracked_paths(tracked, {".md"}):
        rel = path.relative_to(ROOT).as_posix()
        if rel.startswith("docs/archive/"):
            continue
        text = read_text(path)
        for message in validate_active_archive_links(text):
            results.failures.append(f"{rel}: {message}")
        for match in link_pattern.finditer(text):
            raw = match.group(1).strip("<>")
            if raw.startswith("#"):
                continue
            parsed = urlsplit(raw)
            if parsed.scheme or raw.startswith("//"):
                continue
            target_text = unquote(raw.split("#", 1)[0])
            if not target_text:
                continue
            target = (ROOT / target_text.lstrip("/")) if target_text.startswith("/") else (path.parent / target_text)
            results.check(target.exists(), f"broken Markdown link in {path.relative_to(ROOT)}: {raw}")


def check_post_g1_language(results: Results, tracked: set[str]) -> None:
    current_markdown = [
        path for path in tracked_paths(tracked, {".md"})
        if not path.relative_to(ROOT).as_posix().startswith("docs/archive/")
    ]
    forbidden = {
        r"g1\s+ratificado\s+en\s+rama": "G1 ratificado en rama",
        r"g1\s+cerrado\s+en\s+rama": "G1 cerrado en rama",
        r"d-16\s+abierta": "D-16 abierta",
        r"g2\s+no\s+est[aá].{0,20}listo": "G2 no está listo",
        r"cierre\s+de\s+g2/g3": "cierre de G2/G3",
        r"alpha\s+confirmad[oa]": "alpha confirmado",
    }
    for path in current_markdown:
        text = read_text(path)
        for pattern, label in forbidden.items():
            results.check(not re.search(pattern, text, flags=re.IGNORECASE), f"obsolete active phrase '{label}' in {path.relative_to(ROOT)}")

    readme = read_text(ROOT / "README.md")
    agents = read_text(ROOT / "AGENTS.md")
    brief = read_text(ROOT / "docs" / "gates" / "g2" / "G2_READINESS.md")
    legacy_state = read_text(ROOT / "docs" / "core" / "CURRENT_STATE.md")
    consolidated = False
    try:
        canonical_manifest = json.loads(
            read_text(ROOT / "docs" / "CANONICAL_DOCS.json")
        )
        consolidated = canonical_manifest.get("schema_version") == "2.0"
    except (OSError, UnicodeError, json.JSONDecodeError, AttributeError):
        pass
    state = (
        read_text(ROOT / "docs" / "CURRENT_STATE.md")
        if consolidated
        else legacy_state
    )
    try:
        g2_status = json.loads(read_text(ROOT / "docs" / "gates" / "g2" / "G2_PREREGISTRATION_STATUS.json"))
    except (json.JSONDecodeError, UnicodeError):
        g2_status = {}
    state_name = g2_status.get("status")
    state_targets = (
        (
            ("docs/CURRENT_STATE.md", state),
            ("docs/gates/g2/G2_READINESS.md", brief),
            ("docs/core/CURRENT_STATE.md", legacy_state),
        )
        if consolidated
        else (
            ("README.md", readme),
            ("AGENTS.md", agents),
            ("docs/gates/g2/G2_READINESS.md", brief),
            ("docs/core/CURRENT_STATE.md", state),
        )
    )
    for rel, text in state_targets:
        results.check(isinstance(state_name, str) and state_name in text, f"current G2 state marker missing from {rel}")
    if g2_status.get("g3_transition_authorized") is True:
        transition_text = state if consolidated else readme
        transition_rel = "current state" if consolidated else "README"
        results.check(bool(re.search(r"G3.{0,60}(CERRADO|autorizado)", transition_text,
                                     flags=re.IGNORECASE)),
                      f"{transition_rel} must state controlled G3 authorization/closure")
        if not consolidated:
            try:
                g4_status = json.loads(
                    read_text(ROOT / "docs/gates/g4/G4_STATUS.json")
                )
            except (OSError, UnicodeError, json.JSONDecodeError):
                g4_status = {}
            if g4_status.get("g4_authorized") is True:
                results.check(bool(re.search(r"G4.{0,80}(AUTORIZADO|CERRADO|AUDITORÍA)",
                                             state, flags=re.IGNORECASE)),
                              "current state must state authorized/closed G4")
                results.check(bool(re.search(r"G5.{0,40}BLOQUEADO", state,
                                             flags=re.IGNORECASE)),
                              "current state must keep G5 blocked")
            else:
                results.check(bool(re.search(r"G4.{0,40}BLOQUEADO", state,
                                             flags=re.IGNORECASE)),
                              "current state must keep G4 blocked")
    else:
        results.check("G3 permanece bloqueado" in readme, "README must keep G3 blocked before separate authorization")
    g1_targets = (
        (
            ("docs/CURRENT_STATE.md", state),
            ("docs/core/CURRENT_STATE.md", legacy_state),
        )
        if consolidated
        else (("AGENTS.md", agents), ("docs/core/CURRENT_STATE.md", state))
    )
    for rel, text in g1_targets:
        results.check(
            bool(re.search(r"G1.{0,40}CERRADO.{0,20}RATIFICADO", text, flags=re.IGNORECASE)),
            f"missing G1 closed/ratified marker in {rel}",
        )
    decision_state = legacy_state if consolidated else state
    for decision in G2_UNRESOLVED:
        results.check(decision in decision_state and decision in brief, f"resolved G2 decision missing from current state/readiness: {decision}")
    decisions = read_text(ROOT / "docs" / "core" / "DECISIONS.md")
    for number in range(23, 31):
        results.check(f"## D-{number}" in decisions, f"ratified G2 ADR missing: D-{number}")
    for number in range(31, 34):
        results.check(f"## D-{number}" in decisions, f"ratified G4 ADR missing: D-{number}")


def validate_g2_protocol_contract(packet: str, template: str) -> list[str]:
    """Reject ambiguous or incompatible variants of the proposed G2 metric/cost contract."""
    errors: list[str] = []
    required_template = (
        "**Versión:** 0.3-draft",
        "`b(i,t)=fee_taker_round_trip(i,t)+shortfall_adverse_round_trip(i,t)`",
        "`delta_k=max_{i in E(t_k)} b(i,t_k)`",
        "para cada bloque `k`, `t_k` es el primer `decision_time`",
        "El bloque no es evaluable",
        "`delta_k` no se resta",
        "mismo universo, reloj, `sigma30`, ponderación inversa a volatilidad, normalización bruta, costos y elegibilidad",
        "`BOOTSTRAP_INPUT: CHRONOLOGICAL_NET_SIMPLE_RETURNS_4H`",
        "`BOOTSTRAP_RESAMPLE_BLOCK_LENGTH: 180`",
        "`BOOTSTRAP_RESAMPLE: CONTIGUOUS_BLOCKS_WITH_REPLACEMENT`",
        "`BOOTSTRAP_OUTPUT_LENGTH: ORIGINAL_EVALUATED_LENGTH`",
        "`BOOTSTRAP_TRUNCATE_TO_ORIGINAL_LENGTH: true`",
        "`BOOTSTRAP_30D_RETURN: GEOMETRIC_COMPOSITION_OF_180_CONSECUTIVE_4H_RETURNS`",
        "`BOOTSTRAP_30D_FORMULA: RSTAR_K=PRODUCT_J_1_180(1+RSTAR_4H_J)-1`",
        "`BOOTSTRAP_ESTIMAND: ARITHMETIC_MEAN_OF_NONOVERLAPPING_30D_SIMPLE_RETURNS`",
        "`BOOTSTRAP_FORBID_DIRECT_4H_MEAN: true`",
        "`BOOTSTRAP_REPLICATIONS: 10000`",
        "`BOOTSTRAP_PERCENTILES: 2.5,97.5`",
        "`BOOTSTRAP_SEED: SHA-256(\"G2-CRYPTO-PERP-MVP|O-11|v0.2\")_FIRST_64_BITS`",
        "`BOOTSTRAP_MIN_COMPLETE_30D_BLOCKS: 12`",
        "`ECONOMIC_RELEVANCE_COMPARISON: OBSERVED_MEAN_30D_GTE_MEAN_DELTA_K`",
        "**Umbral de rechazo:** únicamente límite superior 95 % base `<=0`.",
        "`CONSERVATIVE_FEE_BACKFILL`",
        "supera 20 % del turnover total del tramo evaluado",
        "proporción de fills y turnover afectados",
        "Ausencia total de documentación oficial verificable invalida el resultado neto",
    )
    required_packet = (
        "`b(i,t)=fee_taker_round_trip(i,t)+shortfall_adverse_round_trip(i,t)`",
        "`delta_k=max_{i in E(t_k)} b(i,t_k)`",
        "su única diferencia es retirar `b(i,t)`",
        "composición geométrica `R*_k=product_{j=1}^{180}(1+r*_{180(k-1)+j})-1`",
        "Está prohibido promediar directamente retornos 4h",
        "**NEGATIVO** exige límite superior 95 % base `<=0`",
        "por sí solo no convierte evidencia base positiva en NEGATIVO",
        "`CONSERVATIVE_FEE_BACKFILL`",
        "No se mezclan schedules Binance/OKX",
        "versión 0.3-draft",
    )
    for marker in required_template:
        if marker not in template:
            errors.append(f"template missing metric/cost marker: {marker}")
    for marker in required_packet:
        if marker not in packet:
            errors.append(f"packet missing metric/cost marker: {marker}")

    combined = f"{packet}\n{template}"
    for obsolete in (
        "`delta=b`",
        "`b=delta`",
        "`delta` es `b`",
        "media base `>=delta`",
        "pesos iguales entre estados activos",
        "pesos iguales entre activos activos",
    ):
        if obsolete in combined:
            errors.append(f"obsolete/ambiguous G2 protocol remains: {obsolete}")
    return errors


def check_preregistration(results: Results, tracked: set[str]) -> None:
    status_rel = "docs/gates/g2/G2_PREREGISTRATION_STATUS.json"
    template_rel = "docs/gates/g2/G2_PREREGISTRATION_TEMPLATE.md"
    packet_rel = "docs/gates/g2/G2_DECISION_PACKET.md"
    candidate_rel = "docs/gates/g2/candidate/G2_PREREGISTRATION_v1.0.md"
    evidence_rel = "docs/evidence/BINANCE_USDM_AUTHENTICATED_ACCESS_2026-07-13.md"
    for rel in (status_rel, template_rel, packet_rel, evidence_rel):
        results.check(rel in tracked and (ROOT / rel).is_file(), f"missing/untracked G2 artifact: {rel}")
    if not (ROOT / status_rel).is_file():
        return

    try:
        status = json.loads(read_text(ROOT / status_rel))
    except (json.JSONDecodeError, UnicodeError) as exc:
        results.failures.append(f"invalid G2 status JSON: {exc}")
        return
    for message in validate_preregistration_state(status):
        results.failures.append(f"G2 status: {message}")

    ratified = status.get("ratified") is True
    frozen = status.get("frozen") is True
    for field in ("ratification_record_path", "freeze_record_path", "g3_authorization_record_path"):
        rel = status.get(field)
        if isinstance(rel, str) and is_safe_posix_relative(rel):
            results.check(rel in tracked and (ROOT / rel).is_file(), f"G2 {field} is missing/untracked: {rel}")

    obsolete_manifest = "docs/gates/g2/G2_PREREGISTRATION_FROZEN.sha256"
    results.check(
        obsolete_manifest not in tracked and not (ROOT / obsolete_manifest).exists(),
        "unversioned preregistration manifest is prohibited",
    )
    if ratified and not frozen:
        record_rel = status.get("ratification_record_path")
        results.check(candidate_rel in tracked and (ROOT / candidate_rel).is_file(), f"ratified G2 candidate missing/untracked: {candidate_rel}")
        results.check(
            not any(rel.startswith("docs/gates/g2/frozen/") for rel in tracked),
            "frozen G2 artifact tracked before freeze authorization",
        )
        if isinstance(record_rel, str) and (ROOT / record_rel).is_file():
            record = read_text(ROOT / record_rel)
            for marker in (
                "Ratifico, sin haber observado resultados, backtests ni señales",
                "Autorizo registrar estas ocho decisiones y preparar una copia versionada para freeze",
                "Esta ratificación no congela por sí sola el documento",
                "no autoriza G3",
            ):
                results.check(marker in record, f"G2 ratification record missing declaration marker: {marker}")
        if (ROOT / candidate_rel).is_file():
            candidate = read_text(ROOT / candidate_rel)
            results.check("**Estado:** CANDIDATE_FOR_FREEZE" in candidate, "G2 versioned candidate lacks candidate state")
            results.check("**Versión candidata:** 1.0" in candidate, "G2 versioned candidate lacks version 1.0")
            results.check("RESULTS_PRESENT: false" in candidate, "G2 versioned candidate must state no results")
            results.check("G3_BLOCKED: true" in candidate, "G2 versioned candidate must keep G3 blocked")
    if frozen:
        document_rel = status.get("document_path")
        hash_rel = status.get("hash_path")
        hash_value = status.get("hash_value")
        freeze_record_rel = status.get("freeze_record_path")
        results.check(candidate_rel in tracked and (ROOT / candidate_rel).is_file(), f"frozen G2 source candidate missing/untracked: {candidate_rel}")
        if isinstance(document_rel, str) and isinstance(hash_rel, str):
            document_path = ROOT / document_rel
            manifest_path = ROOT / hash_rel
            results.check(document_rel in tracked and document_path.is_file(), f"frozen document missing/untracked: {document_rel}")
            results.check(hash_rel in tracked and manifest_path.is_file(), f"frozen manifest missing/untracked: {hash_rel}")
            if document_path.is_file() and manifest_path.is_file():
                try:
                    manifest_text = manifest_path.read_bytes().decode("ascii")
                except UnicodeDecodeError:
                    results.failures.append(f"frozen manifest must be ASCII: {hash_rel}")
                else:
                    lines = manifest_text.splitlines()
                    results.check(len(lines) == 1, f"frozen manifest must contain one line: {hash_rel}")
                    expected_line = f"{hash_value}  {document_rel}"
                    results.check(lines == [expected_line], f"frozen manifest differs from JSON/document: {hash_rel}")
                    results.check(digest(document_path).lower() == hash_value, f"frozen document hash mismatch: {document_rel}")
                    if (ROOT / candidate_rel).is_file():
                        results.check(digest(ROOT / candidate_rel).lower() == hash_value, "frozen document differs from authorized candidate bytes")
                    frozen_text = read_text(document_path)
                    results.check("RESULTS_PRESENT: false" in frozen_text, "frozen G2 document must state no results")
                    results.check("NOT_AVAILABLE_NO_EXPERIMENT_RUN" in frozen_text, "frozen G2 document contains an empirical conclusion")
        if isinstance(freeze_record_rel, str) and (ROOT / freeze_record_rel).is_file():
            freeze_record = read_text(ROOT / freeze_record_rel)
            for marker in (
                "**Autoridad:** USER",
                "**Versión congelada:** v1.0",
                str(hash_value),
                "este freeze no autorizaba por sí solo G3",
                "G2_RATIFIED_AND_FROZEN",
            ):
                results.check(marker in freeze_record, f"G2 freeze record missing marker: {marker}")

    if status.get("g3_transition_authorized") is True:
        authorization_rel = status.get("g3_authorization_record_path")
        if isinstance(authorization_rel, str) and (ROOT / authorization_rel).is_file():
            authorization = read_text(ROOT / authorization_rel)
            for marker in (
                "**Autoridad:** USER",
                "G2_CLOSED_G3_AUTHORIZED",
                "read-only",
                "test final",
                "O-15/O-16/O-17",
                "D-21 continúa condicionado",
            ):
                results.check(marker in authorization, f"G3 authorization record missing marker: {marker}")

    if (ROOT / template_rel).is_file():
        template = read_text(ROOT / template_rel)
        version = status.get("preregistration_version")
        if isinstance(version, str):
            results.check(f"**Versión:** {version}" in template, "G2 template/status version mismatch")
        expected_marker = "PREREGISTRATION_STATE: RATIFIED_PENDING_FREEZE" if ratified else "PREREGISTRATION_STATE: DRAFT_UNRATIFIED"
        results.check(expected_marker in template, f"G2 template state marker missing: {expected_marker}")
        results.check("RESULTS_PRESENT: false" in template, "template must explicitly state no results")
        results.check("G3_BLOCKED: true" in template, "editable template must keep G3 blocked")
        results.check("NOT_AVAILABLE_NO_EXPERIMENT_RUN" in template, "template conclusion must remain unavailable")
        results.check(
            "PENDING_HUMAN_RATIFICATION" not in template if ratified else "PENDING_HUMAN_RATIFICATION" in template,
            "G2 template human-ratification markers contradict status",
        )
        required_template_fields = (
            "**Gate:**", "**Fecha de ratificación:**", "**Autor de preparación:**",
            "**Regla de inclusión ex ante:**", "**Regla de exclusión ex ante:**",
            "**Tratamiento de listings:**", "**Tratamiento de delistings:**",
            "**Activos sin historia suficiente:**", "**Datos permitidos:**", "**Datos prohibidos:**",
            "**Timestamps y zona horaria:**", "**Regla de conocimiento point-in-time:**",
            "**Latencia de disponibilidad:**", "**Features permitidas:**",
            "**Transformaciones permitidas:**", "**Warm-up separado de evaluación:**",
            "**Reglas de entrada:**", "**Reglas de salida:**", "**Reglas de permanencia/holding:**",
            "**Función objetivo:**", "**Métricas primarias:**", "**Métricas secundarias:**",
            "**Validación temporal (sin random split):**", "**TrialRegistry y campos obligatorios:**",
            "**Impacto de mercado y umbral de materialidad:**",
            "**Redondeo de precio/cantidad/nocional:**", "**Control negativo y semillas:**",
            "**Protocolo de cambios materiales:**", "**Referencia externa de ratificación:**",
        )
        for field in required_template_fields:
            results.check(field in template, f"G2 template missing required field: {field}")
        forbidden_empirical = [
            r"RESULTS_PRESENT:\s*true", r"Sharpe\s+observado\s*[:=]\s*[-+0-9]",
            r"P&L\s+observado\s*[:=]\s*[-+0-9]", r"alpha\s+(confirmad[oa]|demostrad[oa])",
        ]
        for pattern in forbidden_empirical:
            results.check(not re.search(pattern, template, flags=re.IGNORECASE), f"template contains premature empirical result: {pattern}")
        for forbidden_text in (
            "**SHA-256 final:**", "**Ruta del manifest final:**", "Commit ratificado",
            "copiar el valor a este registro", "next_allowed_gate=\"G3\"",
        ):
            results.check(forbidden_text not in template, f"template contains self-referential/future metadata: {forbidden_text}")
        results.check(
            "nunca se incrusta en los bytes del documento congelado" in template,
            "template must state that SHA-256 is recorded externally",
        )

    if (ROOT / packet_rel).is_file():
        packet = read_text(ROOT / packet_rel)
        version = status.get("preregistration_version")
        if isinstance(version, str):
            results.check(f"versión {version}" in packet, "G2 packet/status version mismatch")
        for decision in G2_UNRESOLVED:
            results.check(f"## {decision} —" in packet, f"decision packet missing section {decision}")
            match = re.search(rf"(?ms)^## {decision} —.*?(?=^## |\Z)", packet)
            if match:
                for label in (
                    "**Pregunta:**", "**Alternativas:**", "**Evidencia disponible:**",
                    "**Ventajas:**", "**Riesgos:**", "**Limitaciones:**",
                    "**Recomendación técnica:**", "**Opción que selecciona el usuario:**",
                    "**Consecuencias para módulos/pruebas:**", "**Estado:**",
                ):
                    results.check(label in match.group(0), f"{decision} decision packet missing {label}")
        if ratified:
            results.check("PENDING_HUMAN_RATIFICATION" not in packet, "ratified decision packet retains pending markers")
            results.check(packet.count("RATIFIED_BY_USER") >= len(G2_UNRESOLVED), "ratified decision packet lacks resolved markers")
        else:
            results.check(packet.count("PENDING_HUMAN_RATIFICATION") >= len(G2_UNRESOLVED), "decision packet may imply premature resolution")
        if (ROOT / template_rel).is_file():
            template = read_text(ROOT / template_rel)
            for message in validate_g2_protocol_contract(packet, template):
                results.failures.append(f"G2 protocol: {message}")
            if ratified and not frozen and (ROOT / candidate_rel).is_file():
                candidate = read_text(ROOT / candidate_rel)
                for message in validate_g2_protocol_contract(packet, candidate):
                    results.failures.append(f"G2 candidate protocol: {message}")
            if frozen:
                document_rel = status.get("document_path")
                if isinstance(document_rel, str) and (ROOT / document_rel).is_file():
                    frozen_text = read_text(ROOT / document_rel)
                    for message in validate_g2_protocol_contract(packet, frozen_text):
                        results.failures.append(f"G2 frozen protocol: {message}")

    if (ROOT / evidence_rel).is_file():
        evidence = read_text(ROOT / evidence_rel)
        for marker in ("USER_ATTESTED", "AUTHENTICATED_UI_OBSERVATION", "SCREENSHOTS_REVIEWED_OUTSIDE_REPOSITORY"):
            results.check(marker in evidence, f"Binance evidence missing class: {marker}")
        for marker in ("[HECHO", "[DECISIÓN]", "[INFERENCIA]", "[LIMITACIÓN]", "[PROHIBICIÓN]"):
            results.check(marker in evidence, f"Binance evidence missing epistemic label: {marker}")
        amount_pattern = re.compile(r"(?i)(?:\b(?:USDT|MXN|USD)\s*[-+]?\d|\b[-+]?\d[\d.,]*\s*(?:USDT|MXN|USD)\b)")
        results.check(not amount_pattern.search(evidence), "Binance evidence contains a private monetary amount")
        results.check("20x" in evidence and "no son parámetros del proyecto" in evidence, "UI leverage value must be explicitly non-normative")


G3_ALLOWED_STATUSES = {"G3_IN_PROGRESS", "G3_READY_FOR_FINAL_AUDIT",
                       "G3_BLOCKED_INCOMPLETE_ACQUISITION", "G3_CLOSED_G4_BLOCKED"}
G3_SURFACE_REQUIRED = (
    "docs/gates/g3/G3_README.md",
    "docs/gates/g3/G3_ACQUISITION_CONTRACT.md",
    "docs/gates/g3/G3_FIXTURES_CATALOG.md",
)


def check_g3_gate(results: Results, tracked: set[str]) -> None:
    """G3: estado legible por máquina coherente, superficie presente y datos reales fuera de Git."""
    status_rel = "docs/gates/g3/G3_STATUS.json"
    status_path = ROOT / status_rel
    tracked_data = sorted(rel for rel in tracked if rel.startswith("data/"))
    results.check(not tracked_data, f"real market data tracked under data/: {tracked_data[:5]}")
    if not status_path.is_file():
        results.check(not any(rel.startswith("docs/gates/g3/") for rel in tracked),
                      "G3 surface exists without G3_STATUS.json")
        return
    try:
        status = json.loads(read_text(status_path))
    except json.JSONDecodeError as exc:
        results.failures.append(f"G3_STATUS.json invalid JSON: {exc}")
        return
    results.check(status_rel in tracked, "G3_STATUS.json must be tracked")
    results.check(status.get("status") in G3_ALLOWED_STATUSES,
                  f"G3 status not allowed: {status.get('status')}")
    for flag in ("backtests_authorized", "signals_authorized", "testnet_authorized",
                 "live_authorized", "real_money_authorized", "results_present"):
        results.check(status.get(flag) is False, f"G3 invariant must be false: {flag}")
    results.check(status.get("test_final_locked") is True, "G3 invariant: test_final_locked")
    results.check(status.get("next_allowed_gate") is None,
                  "G3 must not authorize a next gate (human act required)")
    if status.get("status") == "G3_CLOSED_G4_BLOCKED":
        results.check(status.get("g3_closed") is True, "closed G3 must set g3_closed=true")
        results.check(status.get("g3_final_audit_passed") is True,
                      "closed G3 must set g3_final_audit_passed=true")
        results.check(status.get("g4_authorized") is False,
                      "closed G3 must keep g4_authorized=false")
        results.check(status.get("validation_open") is False,
                      "closed G3 must keep validation_open=false")
        closure_rel = status.get("closure_record_path")
        results.check(isinstance(closure_rel, str) and closure_rel in tracked
                      and (ROOT / closure_rel).is_file(),
                      "closed G3 must reference a tracked closure record")
    for rel in G3_SURFACE_REQUIRED:
        results.check(rel in tracked and (ROOT / rel).is_file(), f"missing G3 surface doc: {rel}")
    results.check(status.get("frozen_g2_hash") == "4164934b91fa0bd42ba8b1d7698cdd34b6f746b4c1aaece6e52c4ad6e5c1db3b",
                  "G3_STATUS must pin the frozen G2 hash")


G4_ALLOWED_STATUSES = {"G4_IN_PROGRESS_G5_BLOCKED", "G4_READY_FOR_FINAL_AUDIT",
                       "G4_CLOSED_G5_BLOCKED"}
G4_SURFACE_REQUIRED = (
    "docs/gates/g4/README.md",
    "docs/gates/g4/G4_IMPLEMENTATION_CONTRACT.md",
    "docs/gates/g4/G4_RISK_DECISION_PACKET.md",
    "docs/gates/g4/G4_FIXTURES_CATALOG.md",
    "docs/gates/g4/G4_VALIDATION_REPORT.md",
    "docs/gates/g4/G4_LIMITATIONS.md",
)


def check_g4_gate(results: Results, tracked: set[str]) -> None:
    """G4: USER authorization, hashed profile, exact coverage and G5 boundary."""
    status_rel = "docs/gates/g4/G4_STATUS.json"
    status_path = ROOT / status_rel
    if not status_path.is_file():
        results.check(not any(rel.startswith("g4sim/") for rel in tracked),
                      "G4 code exists without G4_STATUS.json")
        return
    try:
        status = json.loads(read_text(status_path))
    except json.JSONDecodeError as exc:
        results.failures.append(f"G4_STATUS.json invalid JSON: {exc}")
        return
    results.check(status_rel in tracked, "G4_STATUS.json must be tracked")
    results.check(status.get("status") in G4_ALLOWED_STATUSES,
                  f"G4 status not allowed: {status.get('status')}")
    results.check(status.get("g4_authorized") is True,
                  "G4 must retain explicit human authorization")
    results.check(status.get("authorization_authority") == "USER",
                  "G4 authorization authority must be USER")
    results.check(status.get("frozen_g2_hash") ==
                  "4164934b91fa0bd42ba8b1d7698cdd34b6f746b4c1aaece6e52c4ad6e5c1db3b",
                  "G4_STATUS must pin frozen G2 hash")
    results.check(status.get("g3_status") == "G3_CLOSED_G4_BLOCKED",
                  "G4 must pin the closed historical G3 status")
    results.check(status.get("decision_ids") == ["D-31", "D-32", "D-33"],
                  "G4 decision IDs must be D-31/D-32/D-33")
    for flag in ("g5_authorized", "real_market_execution", "selection_trial_executed",
                 "signals_evaluated", "backtest_market_results_present", "validation_open",
                 "testnet_authorized", "live_authorized", "real_money_authorized"):
        results.check(status.get(flag) is False, f"G4 invariant must be false: {flag}")
    results.check(status.get("test_final_locked") is True,
                  "G4 invariant: test_final_locked=true")
    results.check(status.get("next_allowed_gate") is None,
                  "G4 must not authorize a next gate")

    authorization_rel = status.get("authorized_by")
    results.check(isinstance(authorization_rel, str) and authorization_rel in tracked
                  and (ROOT / authorization_rel).is_file(),
                  "G4 authorization record must be tracked")
    if isinstance(authorization_rel, str) and (ROOT / authorization_rel).is_file():
        auth_text = read_text(ROOT / authorization_rel)
        results.check("**Autoridad:** USER" in auth_text,
                      "G4 authorization record must name USER authority")
        for marker in ("G5", "datos reales", "validation", "test final", "testnet", "live"):
            results.check(marker.casefold() in auth_text.casefold(),
                          f"G4 authorization record missing prohibition: {marker}")

    for path_key, hash_key in (("profile_path", "profile_sha256"),
                               ("requirement_test_map_path",
                                "requirement_test_map_sha256")):
        rel = status.get(path_key)
        expected_hash = status.get(hash_key)
        results.check(isinstance(rel, str) and rel in tracked and (ROOT / rel).is_file(),
                      f"G4 {path_key} missing/untracked")
        if isinstance(rel, str) and (ROOT / rel).is_file():
            results.check(isinstance(expected_hash, str)
                          and digest(ROOT / rel).casefold() == expected_hash.casefold(),
                          f"G4 {path_key} SHA-256 mismatch")

    coverage_rel = status.get("requirement_test_map_path")
    if isinstance(coverage_rel, str) and (ROOT / coverage_rel).is_file():
        try:
            coverage = json.loads(read_text(ROOT / coverage_rel))
        except json.JSONDecodeError as exc:
            results.failures.append(f"G4 requirement map invalid JSON: {exc}")
        else:
            required = ({f"SA-{n:03d}" for n in range(1, 9)}
                        | {f"DATA-{n:03d}" for n in range(1, 11)}
                        | {f"BT-{n:03d}" for n in range(1, 13)}
                        | {f"CF-{n:03d}" for n in range(1, 10)}
                        | {f"RP-{n:03d}" for n in range(1, 11)}
                        | {f"TS-{n:03d}" for n in range(1, 6)})
            mapping = coverage.get("requirements", {})
            results.check(isinstance(mapping, dict) and set(mapping) == required,
                          "G4 requirement map must contain the exact 55 applicable IDs")
            results.check(isinstance(mapping, dict)
                          and all(isinstance(value, list) and value for value in mapping.values()),
                          "G4 requirement map contains an empty/non-list test mapping")

    for rel in G4_SURFACE_REQUIRED:
        results.check(rel in tracked and (ROOT / rel).is_file(),
                      f"missing G4 surface doc: {rel}")
    results.check("g4sim/engine.py" in tracked and "g4sim/gatekeeper.py" in tracked,
                  "G4 mechanical engine/gatekeeper missing")
    results.check("tests/test_g4_gate_guards.py" in tracked,
                  "G4 gate/security tests missing")
    try:
        catalog_process = subprocess.run(
            [sys.executable, "-c",
             "import json; from g4sim.fixtures import verify_catalog; "
             "print(json.dumps(verify_catalog(), sort_keys=True))"],
            cwd=ROOT, check=True, capture_output=True, text=True,
        )
        catalog = json.loads(catalog_process.stdout)
    except (OSError, subprocess.CalledProcessError, json.JSONDecodeError) as exc:
        results.failures.append(f"G4 fixture catalog validation failed: {exc}")
    else:
        results.check(catalog.get("fixtures") == 60 and catalog.get("golden") == 12,
                      "G4 fixture catalog must contain 60 fixtures and 12 golden")
        results.check(catalog.get("catalog_hash") ==
                      status.get("fixture_catalog_logical_hash"),
                      "G4 fixture catalog logical hash mismatch")

    if status.get("status") in {"G4_READY_FOR_FINAL_AUDIT", "G4_CLOSED_G5_BLOCKED"}:
        results.check(status.get("g4_implemented") is True,
                      "ready/closed G4 must set g4_implemented=true")
    if status.get("status") == "G4_CLOSED_G5_BLOCKED":
        results.check(status.get("g4_final_audit_passed") is True,
                      "closed G4 must set g4_final_audit_passed=true")
        results.check(status.get("g4_closed") is True,
                      "closed G4 must set g4_closed=true")
        closure_rel = status.get("closure_record_path")
        results.check(isinstance(closure_rel, str) and closure_rel in tracked
                      and (ROOT / closure_rel).is_file(),
                      "closed G4 must reference a tracked closure record")
        if isinstance(closure_rel, str) and (ROOT / closure_rel).is_file():
            closure = read_text(ROOT / closure_rel)
            results.check("**Autoridad:** USER" in closure and "G5" in closure,
                          "G4 closure must preserve USER authority and G5 block")


G5_ALLOWED_STATUSES = {
    "G5_IN_PROGRESS_G6_BLOCKED", "G5_PRETRIAL_FROZEN_G6_BLOCKED",
    "G5_SELECTION_TRIAL_RUNNING", "G5_SELECTION_TRIAL_CONSUMED_PENDING_AUDIT",
    "G5_READY_FOR_FINAL_AUDIT_G6_BLOCKED", "G5_BLOCKED_BEFORE_SELECTION_TRIAL",
    "G5_TECHNICAL_FAILURE_RETRY_GOVERNED",
    "G5_V2_CANDIDATE_PENDING_HUMAN_RATIFICATION_G6_BLOCKED",
    "G5_V2_RATIFIED_FROZEN_PENDING_INDEPENDENT_AUDIT_G6_BLOCKED",
    "G5_V2_FROZEN_INDEPENDENT_AUDIT_FAILED_N1_INTACT_G6_BLOCKED",
    "G5_V2_1_HUMAN_RATIFIED_IMPLEMENTED_PENDING_FREEZE_AUDIT_N1_INTACT_G6_BLOCKED",
    "G5_V2_1_RATIFIED_FROZEN_PENDING_INDEPENDENT_AUDIT_N1_INTACT_G6_BLOCKED",
    "G5_V2_1_CORRECTED_PENDING_REFREEZE_AND_REAUDIT_N1_INTACT_G6_BLOCKED",
    "G5_V2_1_CORRECTED_AFTER_ROUND2_PENDING_REFREEZE_AND_REAUDIT_N1_INTACT_G6_BLOCKED",
    "G5_V2_1_CORRECTED_AFTER_ROUND3_PENDING_REFREEZE_AND_REAUDIT_N1_INTACT_G6_BLOCKED",
    "G5_V2_1_CORRECTED_AFTER_ROUND4_PENDING_REFREEZE_AND_REAUDIT_N1_INTACT_G6_BLOCKED",
    "G5_V2_1_REFROZEN_PENDING_SECOND_INDEPENDENT_AUDIT_N1_INTACT_G6_BLOCKED",
    "G5_V2_1_REFROZEN_PENDING_THIRD_INDEPENDENT_AUDIT_N1_INTACT_G6_BLOCKED",
    "G5_V2_1_REFROZEN_PENDING_FOURTH_INDEPENDENT_AUDIT_N1_INTACT_G6_BLOCKED",
    "G5_V2_1_REFROZEN_PENDING_FIFTH_INDEPENDENT_AUDIT_N1_INTACT_G6_BLOCKED",
    "G5_V2_1_FIFTH_AUDIT_PASSED_N1_INTACT_TRIAL_NOT_AUTHORIZED_G6_BLOCKED",
    "G5_V2_1_TRIAL_EXECUTED_INCONCLUSIVE_G5_CLOSED_G6_BLOCKED",
}
G5_CLOSED_STATUS = "G5_V2_1_TRIAL_EXECUTED_INCONCLUSIVE_G5_CLOSED_G6_BLOCKED"
G5_SURFACE_DOCS = (
    "docs/gates/g5/README.md",
    "docs/gates/g5/G5_EVALUATION_CONTRACT.md",
    "docs/gates/g5/G5_PROTOCOL_IMPLEMENTATION_MAP.md",
    "docs/gates/g5/G5_PARTITION_LOCK_REPORT.md",
    "docs/gates/g5/G5_PRETRIAL_VALIDATION_REPORT.md",
    "docs/gates/g5/G5_SELECTION_TRIAL_REPORT.md",
    "docs/gates/g5/G5_RESULTS_SUMMARY.md",
    "docs/gates/g5/G5_LIMITATIONS.md",
    "docs/gates/g5/authorizations/G5_AUTHORIZATION_2026-07-15.md",
    "docs/gates/g5/pretrial/G5_SPLIT_MANIFEST.json",
)


def check_g5_gate(results: Results, tracked: set[str]) -> None:
    """G5: autorización USER, invariantes de seguridad, N=1 y candado de particiones."""
    status_rel = "docs/gates/g5/G5_STATUS.json"
    status_path = ROOT / status_rel
    if not status_path.is_file():
        results.check(not any(rel.startswith("g5eval/") for rel in tracked),
                      "G5 code exists without G5_STATUS.json")
        return
    try:
        status = json.loads(read_text(status_path))
    except json.JSONDecodeError as exc:
        results.failures.append(f"G5_STATUS.json invalid JSON: {exc}")
        return
    results.check(status_rel in tracked, "G5_STATUS.json must be tracked")
    results.check(status.get("status") in G5_ALLOWED_STATUSES,
                  f"G5 status not allowed: {status.get('status')}")
    results.check(status.get("authorization_authority") == "USER"
                  and status.get("g5_authorized") is True,
                  "G5 requires USER authorization")
    authorization_rel = status.get("authorized_by")
    results.check(isinstance(authorization_rel, str) and authorization_rel in tracked
                  and (ROOT / authorization_rel).is_file(),
                  "G5 authorization record must be tracked")
    results.check(status.get("frozen_g2_hash") ==
                  "4164934b91fa0bd42ba8b1d7698cdd34b6f746b4c1aaece6e52c4ad6e5c1db3b",
                  "G5_STATUS must pin frozen G2 hash")
    g5_closed = status.get("status") == G5_CLOSED_STATUS
    for flag, expected in (
            ("validation_open", False), ("test_final_locked", True),
            ("g5_closed", g5_closed), ("g6_authorized", False),
            ("testnet_authorized", False), ("live_authorized", False),
            ("real_money_authorized", False), ("optimization_performed", False),
            ("parameters_changed_after_results", False)):
        results.check(status.get(flag) is expected,
                      f"G5 invariant violated: {flag} must be {expected}")
    if g5_closed:
        for flag, expected in (
                ("selection_trial_reserved", True),
                ("selection_trial_executed", True),
                ("selection_trial_budget_remaining", 0),
                ("selection_trial_valid", True),
                ("results_present", True),
                ("v2_1_selection_trial_reserved", True),
                ("v2_1_selection_trial_executed", True),
                ("v2_1_selection_trial_budget_remaining", 0),
                ("v2_1_trial_classification", "INCONCLUSIVE"),
                ("v2_1_pretrial_frozen", True),
                ("v2_1_trial_authorized", True)):
            results.check(status.get(flag) == expected,
                          f"G5 closed invariant: {flag} must be {expected}")
        for rel in ("docs/gates/g5/closures/G5_V2_1_CLOSURE_2026-07-16.json",
                    "docs/audits/G5_V2_1_POST_RESULT_INDEPENDENT_AUDIT.json",
                    "docs/gates/g5/runtime_v2_1/control.json"):
            results.check(rel in tracked and (ROOT / rel).is_file(),
                          f"G5 closed evidence missing or untracked: {rel}")
    results.check(status.get("next_allowed_gate") is None,
                  "G5 must not authorize a next gate")
    results.check(status.get("allowed_partition") == "development"
                  and status.get("locked_partitions") == ["validation", "test"],
                  "G5 partitions must be development-only with validation/test locked")
    for rel in G5_SURFACE_DOCS:
        results.check(rel in tracked and (ROOT / rel).is_file(),
                      f"G5 surface doc missing or untracked: {rel}")
    if status.get("status") == "G5_BLOCKED_BEFORE_SELECTION_TRIAL":
        results.check(status.get("selection_trial_reserved") is False
                      and status.get("selection_trial_executed") is False
                      and status.get("selection_trial_budget_remaining") == 1
                      and status.get("results_present") is False,
                      "blocked G5 must preserve N=1 and contain no results")
        blocker = status.get("blocker") or {}
        results.check(blocker.get("codes") == ["G5-BLK-001", "G5-BLK-002",
                                               "G5-BLK-003"],
                      "blocked G5 must document its blocker codes")
    if status.get("status") == "G5_V2_CANDIDATE_PENDING_HUMAN_RATIFICATION_G6_BLOCKED":
        for flag, expected in (
                ("v1_frozen_unchanged", True),
                ("v1_trial_reserved", False),
                ("v1_trial_executed", False),
                ("v1_trial_budget_remaining", 1),
                ("v1_closed_as_not_executable", True),
                ("v2_draft", True),
                ("v2_human_ratified", False),
                ("v2_frozen", False),
                ("v2_independent_audit_passed", False),
                ("v2_trial_authorized", False),
                ("v2_selection_trial_reserved", False),
                ("v2_selection_trial_executed", False),
                ("v2_selection_trial_budget_remaining", 1),
                ("v2_tests_and_validators_green", True)):
            results.check(status.get(flag) == expected,
                          f"G5 v1/v2 transition invariant: {flag} must be {expected}")
        results.check(status.get("selection_trial_reserved") is False
                      and status.get("selection_trial_executed") is False
                      and status.get("selection_trial_budget_remaining") == 1
                      and status.get("results_present") is False,
                      "G5 v2 candidate must preserve N=1 and contain no results")
        results.check(status.get("v2_candidate_config_sha256") ==
                      "a22a0f6ab88ace54f87b3b2df2378f6831322553402b094717c3179f88915229",
                      "G5 status must pin the v2 candidate config")
    if status.get("status") == "G5_V2_RATIFIED_FROZEN_PENDING_INDEPENDENT_AUDIT_G6_BLOCKED":
        for flag, expected in (
                ("v1_frozen_unchanged", True),
                ("v1_trial_reserved", False),
                ("v1_trial_executed", False),
                ("v1_trial_budget_remaining", 1),
                ("v1_closed_as_not_executable", True),
                ("v2_draft", False),
                ("v2_source_draft_preserved", True),
                ("v2_human_ratified", True),
                ("v2_frozen", True),
                ("v2_independent_audit_passed", False),
                ("v2_trial_authorized", False),
                ("v2_selection_trial_reserved", False),
                ("v2_selection_trial_executed", False),
                ("v2_selection_trial_budget_remaining", 1)):
            results.check(status.get(flag) == expected,
                          f"G5 frozen v2 invariant: {flag} must be {expected}")
        results.check(status.get("pretrial_frozen") is False
                      and status.get("selection_trial_reserved") is False
                      and status.get("selection_trial_executed") is False
                      and status.get("selection_trial_budget_remaining") == 1
                      and status.get("results_present") is False,
                      "G5 frozen v2 must preserve N=1 and contain no results")
        results.check(status.get("v2_candidate_config_sha256") ==
                      "a22a0f6ab88ace54f87b3b2df2378f6831322553402b094717c3179f88915229",
                      "G5 frozen status must preserve source candidate hash")
        results.check(status.get("v2_final_config_sha256") ==
                      "5f30576faf8515f9277947f30be7a5ae9bfd431968eecc5d2c47a61a41dcd7b1",
                      "G5 frozen status must pin final config hash")
        results.check(status.get("v2_frozen_sha256") ==
                      "2ce3b43a942cd9b467daf4c3351579068ec3a487f061dfe510de0a880de8b73c",
                      "G5 frozen status must pin frozen v2 hash")
    if status.get("status") == "G5_V2_FROZEN_INDEPENDENT_AUDIT_FAILED_N1_INTACT_G6_BLOCKED":
        for flag, expected in (
                ("v1_frozen_unchanged", True),
                ("v1_trial_reserved", False),
                ("v1_trial_executed", False),
                ("v1_trial_budget_remaining", 1),
                ("v2_human_ratified", True),
                ("v2_frozen", True),
                ("v2_independent_audit_completed", True),
                ("v2_independent_audit_passed", False),
                ("v2_independent_audit_verdict", "FAIL"),
                ("v2_trial_authorized", False),
                ("v2_selection_trial_reserved", False),
                ("v2_selection_trial_executed", False),
                ("v2_selection_trial_budget_remaining", 1)):
            results.check(status.get(flag) == expected,
                          f"G5 failed audit invariant: {flag} must be {expected}")
        results.check(status.get("pretrial_frozen") is False
                      and status.get("results_present") is False
                      and status.get("validation_open") is False
                      and status.get("test_final_locked") is True
                      and status.get("g5_closed") is False
                      and status.get("g6_authorized") is False
                      and status.get("next_allowed_gate") is None,
                      "G5 failed audit must preserve all downstream blocks")
        audit_rel = status.get("v2_independent_audit_record_path", "")
        audit_json_rel = status.get("v2_independent_audit_json_path", "")
        results.check(audit_rel in tracked and (ROOT / audit_rel).is_file()
                      and audit_json_rel in tracked and (ROOT / audit_json_rel).is_file(),
                      "G5 failed audit must bind tracked Markdown and JSON records")
    if status.get("status") == "G5_V2_1_HUMAN_RATIFIED_IMPLEMENTED_PENDING_FREEZE_AUDIT_N1_INTACT_G6_BLOCKED":
        for flag, expected in (
                ("v2_1_candidate", True), ("v2_1_human_ratified", True),
                ("v2_1_implemented", True), ("v2_1_frozen", False),
                ("v2_1_independent_audit_passed", False),
                ("v2_1_pretrial_frozen", False),
                ("v2_1_trial_authorized", False),
                ("v2_1_selection_trial_reserved", False),
                ("v2_1_selection_trial_executed", False),
                ("v2_1_selection_trial_budget_remaining", 1)):
            results.check(status.get(flag) == expected,
                          f"G5 v2.1 pre-freeze invariant: {flag} must be {expected}")
        results.check(status.get("selection_trial_reserved") is False
                      and status.get("selection_trial_executed") is False
                      and status.get("selection_trial_budget_remaining") == 1
                      and status.get("results_present") is False,
                      "G5 v2.1 pre-freeze must preserve N=1 and contain no results")
    if status.get("status") in {
            "G5_V2_1_RATIFIED_FROZEN_PENDING_INDEPENDENT_AUDIT_N1_INTACT_G6_BLOCKED",
            "G5_V2_1_REFROZEN_PENDING_SECOND_INDEPENDENT_AUDIT_N1_INTACT_G6_BLOCKED",
            "G5_V2_1_REFROZEN_PENDING_THIRD_INDEPENDENT_AUDIT_N1_INTACT_G6_BLOCKED",
            "G5_V2_1_REFROZEN_PENDING_FOURTH_INDEPENDENT_AUDIT_N1_INTACT_G6_BLOCKED",
            "G5_V2_1_REFROZEN_PENDING_FIFTH_INDEPENDENT_AUDIT_N1_INTACT_G6_BLOCKED"}:
        for flag, expected in (
                ("v2_1_candidate", True), ("v2_1_human_ratified", True),
                ("v2_1_implemented", True), ("v2_1_frozen", True),
                ("v2_1_independent_audit_passed", False),
                ("v2_1_pretrial_frozen", False),
                ("v2_1_trial_authorized", False),
                ("v2_1_selection_trial_reserved", False),
                ("v2_1_selection_trial_executed", False),
                ("v2_1_selection_trial_budget_remaining", 1)):
            results.check(status.get(flag) == expected,
                          f"G5 v2.1 frozen invariant: {flag} must be {expected}")
        results.check(status.get("selection_trial_reserved") is False
                      and status.get("selection_trial_executed") is False
                      and status.get("selection_trial_budget_remaining") == 1
                      and status.get("results_present") is False,
                      "G5 v2.1 frozen must preserve N=1 and contain no results")
    if status.get("status") == "G5_V2_1_FIFTH_AUDIT_PASSED_N1_INTACT_TRIAL_NOT_AUTHORIZED_G6_BLOCKED":
        for flag, expected in (
                ("v2_1_candidate", True), ("v2_1_human_ratified", True),
                ("v2_1_implemented", True), ("v2_1_frozen", True),
                ("v2_1_refreeze_required", False),
                ("v2_1_independent_audit_completed", True),
                ("v2_1_independent_audit_passed", True),
                ("v2_1_independent_audit_verdict", "PASS"),
                ("v2_1_pretrial_frozen", False),
                ("v2_1_trial_authorized", False),
                ("v2_1_selection_trial_reserved", False),
                ("v2_1_selection_trial_executed", False),
                ("v2_1_selection_trial_budget_remaining", 1)):
            results.check(status.get(flag) == expected,
                          f"G5 v2.1 audit-passed invariant: {flag} must be {expected}")
        results.check(status.get("selection_trial_reserved") is False
                      and status.get("selection_trial_executed") is False
                      and status.get("selection_trial_budget_remaining") == 1
                      and status.get("results_present") is False
                      and status.get("pretrial_frozen") is False
                      and status.get("validation_open") is False
                      and status.get("test_final_locked") is True
                      and status.get("g5_closed") is False
                      and status.get("g6_authorized") is False
                      and status.get("next_allowed_gate") is None,
                      "G5 v2.1 audit-passed must preserve N=1 and downstream blocks")
        audit_rel = status.get("v2_1_independent_audit_record_path", "")
        audit_json_rel = status.get("v2_1_independent_audit_json_path", "")
        results.check(audit_rel in tracked and (ROOT / audit_rel).is_file()
                      and audit_json_rel in tracked and (ROOT / audit_json_rel).is_file(),
                      "G5 v2.1 audit-passed must bind tracked Markdown and JSON records")
    if status.get("status") in {"G5_SELECTION_TRIAL_CONSUMED_PENDING_AUDIT",
                                "G5_READY_FOR_FINAL_AUDIT_G6_BLOCKED"}:
        results.check(status.get("selection_trial_reserved") is True
                      and status.get("selection_trial_executed") is True
                      and status.get("selection_trial_budget_remaining") == 0,
                      "consumed G5 must reflect an executed selection trial")


G5_V2_REQUIRED = (
    "docs/gates/g5/authorizations/G5_V1_TO_V2_AUTHORIZATION_2026-07-16.md",
    "docs/gates/g5/v1/G5_V1_EXECUTABILITY_CLOSURE.md",
    "docs/gates/g5/v1/G5_V1_EXECUTABILITY_STATUS.json",
    "docs/gates/g5/v1/G5_V1_BLOCKER_RECONCILIATION.md",
    "docs/gates/g5/v1/G5_V1_N1_PRESERVATION_REPORT.md",
    "docs/gates/g5/v1/G5_V1_TO_V2_TRANSITION.md",
    "docs/gates/g2/candidates/v2/G2_PREREGISTRATION_v2.0_DRAFT.md",
    "docs/gates/g2/candidates/v2/G2_PREREGISTRATION_v2.0_DRAFT_STATUS.json",
    "docs/gates/g2/candidates/v2/G2_V1_V2_CHANGELOG.md",
    "docs/gates/g2/candidates/v2/G2_V2_DECISION_MATRIX.md",
    "docs/gates/g2/candidates/v2/G2_V2_RATIFICATION_PACKET.md",
    "docs/gates/g2/candidates/v2/G2_V2_LIMITATIONS.md",
    "docs/gates/g2/candidates/v2/G2_V2_REQUIREMENT_IMPLEMENTATION_MAP.md",
    "docs/gates/g2/candidates/v2/G2_V2_SHORTFALL_DECISION_PACKET.md",
    "docs/gates/g2/candidates/v2/G2_V2_DRAFT_TO_FROZEN_DIFF.md",
    "configs/g5/v2/g5_evaluation_v2_candidate.json",
    "configs/g5/v2/g5_cost_scenarios_v2_candidate.json",
    "configs/g5/v2/g5_research_execution_profile_v2.json",
    "configs/g5/v2/g5_venue_realistic_testnet_boundary.json",
    "configs/g5/v2/g5_v2_requirement_test_map.json",
    "schemas/g5/g5_v2_config.schema.json",
    "schemas/g5/g5_v2_ratification.schema.json",
    "docs/audits/G5_V2_CANDIDATE_FINAL_ADVERSARIAL_AUDIT.md",
    "docs/gates/g2/ratifications/G2_V2_RATIFICATION_2026-07-16.md",
    "docs/gates/g2/ratifications/G2_V2_RATIFICATION_2026-07-16.json",
    "docs/gates/g2/freezes/G2_V2_FREEZE_2026-07-16.md",
    "docs/gates/g2/frozen/G2_PREREGISTRATION_v2.0.md",
    "docs/gates/g2/frozen/G2_PREREGISTRATION_v2.0.sha256",
    "docs/gates/g2/frozen/G2_PREREGISTRATION_v2.0_STATUS.json",
    "configs/g5/v2/g5_evaluation_v2_final.json",
    "configs/g5/v2/g5_cost_scenarios_v2_final.json",
    "configs/g5/v2/g5_research_execution_profile_v2_final.json",
    "schemas/g5/g5_v2_final_config.schema.json",
    "docs/audits/G2_V2_FREEZE_VALIDATION_REPORT.md",
    "docs/audits/G2_V2_INDEPENDENT_FINAL_AUDIT.md",
    "docs/audits/G2_V2_INDEPENDENT_FINAL_AUDIT.json",
)


def check_g5_v2_candidate(results: Results, tracked: set[str]) -> None:
    """Validate draft lineage plus ratified/frozen v2 without market data."""
    status_rel = ("docs/gates/g2/candidates/v2/"
                  "G2_PREREGISTRATION_v2.0_DRAFT_STATUS.json")
    if status_rel not in tracked:
        return
    for rel in G5_V2_REQUIRED:
        results.check(rel in tracked and (ROOT / rel).is_file(),
                      f"missing G5 v2 candidate surface: {rel}")
    forbidden_candidate_freeze = (ROOT / "docs/gates/g2/candidates/v2/"
                                  "G2_PREREGISTRATION_v2.0.sha256")
    results.check(not forbidden_candidate_freeze.exists(),
                  "v2 hash manifest must live only beside the frozen document")
    try:
        status = json.loads(read_text(ROOT / status_rel))
        config_rel = status.get("candidate_config_path", "")
        config = json.loads(read_text(ROOT / config_rel))
    except (OSError, json.JSONDecodeError, TypeError) as exc:
        results.failures.append(f"G5 v2 candidate JSON invalid: {exc}")
        return
    results.check(status.get("status") ==
                  "G2_V2_DRAFT_READY_FOR_HUMAN_RATIFICATION",
                  "G5 v2 candidate status mismatch")
    for key, expected in (
            ("candidate", True), ("human_ratified", False), ("frozen", False),
            ("independent_audit_passed", False), ("trial_authorized", False),
            ("selection_trial_reserved", False),
            ("selection_trial_executed", False),
            ("selection_trial_budget_remaining", 1),
            ("results_present", False), ("validation_open", False),
            ("test_final_locked", True), ("g6_authorized", False),
            ("testnet_authorized", False), ("live_authorized", False),
            ("real_money_authorized", False)):
        results.check(status.get(key) == expected,
                      f"G5 v2 candidate invariant: {key} must be {expected}")
    config_path = ROOT / config_rel
    digest = hashlib.sha256(config_path.read_bytes()).hexdigest() \
        if config_path.is_file() else ""
    results.check(digest == status.get("candidate_config_sha256"),
                  "G5 v2 candidate config hash mismatch")
    results.check(config.get("fee_rate_per_side") == "0.0005"
                  and config.get("shortfall_base_candidate") == "0.0003"
                  and config.get("shortfall_adverse_candidate") == "0.0006"
                  and config.get("shortfall_stress_candidate") == "0.0012",
                  "G5 v2 fee/shortfall candidate mismatch")
    results.check(config.get("continuous_quantities") is True
                  and config.get("historical_exchange_specs_required") is False
                  and config.get("exact_exchange_specs_gate") == "G7",
                  "G5 v2 continuous/G7 boundary mismatch")
    final_status_rel = "docs/gates/g2/frozen/G2_PREREGISTRATION_v2.0_STATUS.json"
    try:
        final_status = json.loads(read_text(ROOT / final_status_rel))
        final_config_rel = final_status.get("final_config_path", "")
        final_config = json.loads(read_text(ROOT / final_config_rel))
        ratification = json.loads(read_text(
            ROOT / "docs/gates/g2/ratifications/G2_V2_RATIFICATION_2026-07-16.json"))
    except (OSError, json.JSONDecodeError, TypeError) as exc:
        results.failures.append(f"G5 frozen v2 JSON invalid: {exc}")
        return
    results.check(final_status.get("status") in {
                      "G2_V2_RATIFIED_AND_FROZEN_PENDING_INDEPENDENT_AUDIT",
                      "G2_V2_FROZEN_INDEPENDENT_AUDIT_FAILED_N1_INTACT"},
                  "G2 frozen v2 status mismatch")
    for key, expected in (
            ("human_ratified", True), ("frozen", True),
            ("independent_audit_passed", False), ("trial_authorized", False),
            ("tests_and_validators_green", True),
            ("selection_trial_reserved", False),
            ("selection_trial_executed", False),
            ("selection_trial_budget_remaining", 1),
            ("results_present", False), ("validation_open", False),
            ("test_final_locked", True), ("g6_authorized", False),
            ("testnet_authorized", False), ("live_authorized", False),
            ("real_money_authorized", False)):
        results.check(final_status.get(key) == expected,
                      f"G2 frozen v2 invariant: {key} must be {expected}")
    results.check(ratification.get("authority") == "USER"
                  and ratification.get("ratified") is True
                  and ratification.get("results_observed_before_decision") is False
                  and ratification.get("trial_authorized") is False,
                  "G2 v2 ratification authority/scope mismatch")
    final_digest = hashlib.sha256((ROOT / final_config_rel).read_bytes()).hexdigest() \
        if (ROOT / final_config_rel).is_file() else ""
    results.check(final_digest == final_status.get("final_config_sha256") ==
                  "5f30576faf8515f9277947f30be7a5ae9bfd431968eecc5d2c47a61a41dcd7b1",
                  "G2 v2 final config hash mismatch")
    frozen_rel = final_status.get("frozen_document_path", "")
    frozen_digest = hashlib.sha256((ROOT / frozen_rel).read_bytes()).hexdigest() \
        if (ROOT / frozen_rel).is_file() else ""
    results.check(frozen_digest == final_status.get("frozen_sha256") ==
                  "2ce3b43a942cd9b467daf4c3351579068ec3a487f061dfe510de0a880de8b73c",
                  "G2 v2 frozen document hash mismatch")
    manifest_rel = final_status.get("frozen_hash_manifest_path", "")
    expected_manifest = f"{frozen_digest}  {frozen_rel}\n"
    results.check((ROOT / manifest_rel).is_file()
                  and (ROOT / manifest_rel).read_text(encoding="ascii") == expected_manifest,
                  "G2 v2 frozen manifest mismatch")
    results.check(final_config.get("human_ratified") is True
                  and final_config.get("frozen") is True
                  and final_config.get("v2_independent_audit_passed") is False
                  and final_config.get("v2_trial_authorized") is False,
                  "G2 v2 final config state mismatch")
    validation_rel = final_status.get("validation_evidence_path", "")
    results.check(validation_rel == "docs/audits/G2_V2_FREEZE_VALIDATION_REPORT.md"
                  and validation_rel in tracked and (ROOT / validation_rel).is_file(),
                  "G2 frozen v2 must bind tracked validation evidence")
    results.check(final_config.get("fee_rate_per_side") == "0.0005"
                  and final_config.get("shortfall_base") == "0.0003"
                  and final_config.get("shortfall_adverse") == "0.0006"
                  and final_config.get("shortfall_stress") == "0.0012",
                  "G2 v2 ratified fee/shortfall mismatch")
    if final_status.get("status") == "G2_V2_FROZEN_INDEPENDENT_AUDIT_FAILED_N1_INTACT":
        results.check(final_status.get("independent_audit_completed") is True
                      and final_status.get("independent_audit_passed") is False
                      and final_status.get("independent_audit_verdict") == "FAIL"
                      and final_status.get("trial_authorized") is False
                      and final_status.get("selection_trial_reserved") is False
                      and final_status.get("selection_trial_executed") is False
                      and final_status.get("selection_trial_budget_remaining") == 1,
                      "G2 failed independent audit must preserve N=1 and block trial")
        try:
            audit = json.loads(read_text(
                ROOT / "docs/audits/G2_V2_INDEPENDENT_FINAL_AUDIT.json"))
        except (OSError, json.JSONDecodeError) as exc:
            results.failures.append(f"G2 v2 independent audit JSON invalid: {exc}")
        else:
            results.check(audit.get("verdict") == "FAIL"
                          and audit.get("finding_counts", {}).get("BLOCKER") == 8
                          and audit.get("finding_counts", {}).get("MATERIAL") == 4
                          and audit.get("experimental_state", {}).get(
                              "selection_trial_budget_remaining") == 1,
                          "G2 v2 failed audit record mismatch")
    try:
        requirement_map = json.loads(read_text(
            ROOT / "configs/g5/v2/g5_v2_requirement_test_map.json"))
        mapping = requirement_map.get("requirements", {})
    except (OSError, json.JSONDecodeError) as exc:
        results.failures.append(f"G5 v2 requirement map invalid: {exc}")
    else:
        results.check(set(mapping) == {f"V2-C{i:02d}" for i in range(1, 57)},
                      "G5 v2 requirement map must contain V2-C01..V2-C56")
        results.check(len(set(mapping.values())) == 56,
                      "G5 v2 requirements must map to 56 explicit tests")
    for command in ("verify-v2-config", "verify-v2-frozen",
                    "verify-frozen-hash", "verify-ratification-guard"):
        process = subprocess.run(
            [sys.executable, "-m", "g5eval.v2.cli", command], cwd=ROOT,
            capture_output=True, text=True,
        )
        results.check(process.returncode == 0,
                      f"G5 v2 CLI {command} failed: {process.stdout[-400:]}")
    results.check(not (ROOT / "artifacts/g5/registry/g5_trials.jsonl").exists(),
                  "G5 frozen v2 must not create TrialRegistry")


def check_g5_v2_1(results: Results, tracked: set[str]) -> None:
    """D-35: verify the new frozen bundle while N=1 remains untouched."""
    rels = {
        "candidate": "docs/gates/g2/candidates/v2.1/G2_PREREGISTRATION_v2.1.md",
        "candidate_config": "configs/g5/v2.1/g5_evaluation_v2_1_candidate.json",
        "ratification": "docs/gates/g2/ratifications/G2_V2_1_RATIFICATION.json",
        "final_config": "configs/g5/v2.1/g5_evaluation_v2_1_final.json",
        "frozen": "docs/gates/g2/frozen/G2_PREREGISTRATION_v2.1.md",
        "manifest": "docs/gates/g2/frozen/G2_PREREGISTRATION_v2.1.sha256",
        "status": "docs/gates/g2/frozen/G2_PREREGISTRATION_v2.1_STATUS.json",
        "transitions": "docs/gates/g2/frozen/G2_PREREGISTRATION_v2.1_TRANSITIONS.jsonl",
        "freeze": "docs/gates/g2/freezes/G2_V2_1_FREEZE_REPORT.md",
        "validation": "docs/audits/G2_V2_1_FREEZE_VALIDATION_REPORT.md",
    }
    for label, rel in rels.items():
        results.check(rel in tracked and (ROOT / rel).is_file(),
                      f"G5 v2.1 {label} artifact missing or untracked")
    try:
        status = json.loads(read_text(ROOT / rels["status"]))
        gate_status = json.loads(read_text(ROOT / "docs/gates/g5/G5_STATUS.json"))
        config = json.loads(read_text(ROOT / rels["final_config"]))
        ratification = json.loads(read_text(ROOT / rels["ratification"]))
        requirement_map = json.loads(read_text(
            ROOT / "configs/g5/v2.1/g5_v2_1_requirement_test_map.json"))
    except (OSError, json.JSONDecodeError) as exc:
        results.failures.append(f"G5 v2.1 JSON invalid: {exc}")
        return
    for rel in (
            "docs/audits/G2_V2_1_INDEPENDENT_AUDIT_ROUND1.md",
            "docs/audits/G2_V2_1_INDEPENDENT_AUDIT_ROUND1.json",
            "docs/audits/G2_V2_1_INDEPENDENT_AUDIT_ROUND2.md",
            "docs/audits/G2_V2_1_INDEPENDENT_AUDIT_ROUND2.json",
            "docs/audits/G2_V2_1_INDEPENDENT_AUDIT_ROUND3.md",
            "docs/audits/G2_V2_1_INDEPENDENT_AUDIT_ROUND3.json",
            "docs/audits/G2_V2_1_INDEPENDENT_AUDIT_ROUND4.md",
            "docs/audits/G2_V2_1_INDEPENDENT_AUDIT_ROUND4.json"):
        results.check(rel in tracked and (ROOT / rel).is_file(),
                      f"missing v2.1 independent-audit round evidence: {rel}")
    if gate_status.get("status") in {
            "G5_V2_1_CORRECTED_PENDING_REFREEZE_AND_REAUDIT_N1_INTACT_G6_BLOCKED",
            "G5_V2_1_CORRECTED_AFTER_ROUND2_PENDING_REFREEZE_AND_REAUDIT_N1_INTACT_G6_BLOCKED",
            "G5_V2_1_CORRECTED_AFTER_ROUND3_PENDING_REFREEZE_AND_REAUDIT_N1_INTACT_G6_BLOCKED",
            "G5_V2_1_CORRECTED_AFTER_ROUND4_PENDING_REFREEZE_AND_REAUDIT_N1_INTACT_G6_BLOCKED"}:
        results.check(status.get("frozen_valid_for_trial") is False
                      and status.get("refreeze_required") is True
                      and status.get("independent_audit_passed") is False,
                      "G5 v2.1 corrective state must invalidate preliminary freeze")
        results.check(gate_status.get("selection_trial_reserved") is False
                      and gate_status.get("selection_trial_executed") is False
                      and gate_status.get("selection_trial_budget_remaining") == 1
                      and gate_status.get("results_present") is False,
                      "G5 v2.1 corrective state must preserve N=1")
        results.check(not (ROOT / "docs/gates/g5/runtime_v2_1/control.json").exists(),
                      "G5 v2.1 corrective state must not contain TrialRegistry")
        return
    expected_hashes = {
        "candidate_sha256": (rels["candidate"], "9d046937cf486d185cab3a3deada1d209e3717e9e34657b938cbb3bcfb7b707b"),
        "candidate_config_sha256": (rels["candidate_config"], "f9e557d7414ffe0572fdcc444b88eb0e7c5692fe8ffecf3619f3f7ac83aa56f6"),
        "ratification_sha256": (rels["ratification"], "6ed8f84f0018fda58f4cd3903e64feabccf10425c1b137ceb7e43401f2f72252"),
        "final_config_sha256": (rels["final_config"], "7a02fea915b38539b454d132426f5319e43a83dd8e75782acaefe2bb219ac387"),
        "frozen_sha256": (rels["frozen"], "2c85d00b582b84793b82f82d4be53cba68ee0255adeade4cf7a46f8185f58a58"),
    }
    for field, (rel, expected) in expected_hashes.items():
        observed = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() \
            if (ROOT / rel).is_file() else ""
        results.check(observed == status.get(field) == expected,
                      f"G5 v2.1 hash mismatch: {field}")
    expected_manifest = f"{expected_hashes['frozen_sha256'][1]}  {rels['frozen']}\n"
    results.check((ROOT / rels["manifest"]).read_text("ascii") == expected_manifest,
                  "G5 v2.1 frozen manifest mismatch")
    results.check(config.get("candidate") is False
                  and config.get("human_ratified") is True
                  and config.get("frozen") is True
                  and config.get("objective", {}).get("authority") == "D-27_ONLY",
                  "G5 v2.1 final config state/objective mismatch")
    results.check(ratification.get("authority") == "USER"
                  and ratification.get("human_ratified") is True
                  and ratification.get("economic_results_observed_before_ratification") is False,
                  "G5 v2.1 ratification authority mismatch")
    for key, expected in (
            ("selection_trial_reserved", False),
            ("selection_trial_executed", False),
            ("selection_trial_budget_remaining", 1),
            ("results_present", False), ("pretrial_frozen", False),
            ("trial_authorized", False), ("validation_open", False),
            ("test_final_locked", True), ("g6_authorized", False),
            ("testnet_authorized", False), ("live_authorized", False),
            ("real_money_authorized", False)):
        results.check(status.get(key) is expected if isinstance(expected, bool)
                      else status.get(key) == expected,
                      f"G5 v2.1 frozen safety invariant: {key}={expected}")
    mapping = requirement_map.get("requirements", {})
    results.check(set(mapping) == {
        "G5V21-OBJ-001", "G5V21-PRICE-001", "G5V21-CAUSAL-001",
        "G5V21-PART-001", "G5V21-FUND-001", "G5V21-REG-001",
        "G5V21-RUN-001", "G5V21-PORT-001", "G5V21-STATE-001",
        "G5V21-HASH-001", "G5V21-TRACE-001", "G5V21-TEST-001",
        "G5V21-COST-ASSUMPTION-001", "G5V21-D25-001",
        "G5V21-D26-001", "G5V21-D27-GAP-001"},
        "G5 v2.1 requirement map must cover exactly 16 requirements")
    if gate_status.get("status") != "G5_V2_1_TRIAL_EXECUTED_INCONCLUSIVE_G5_CLOSED_G6_BLOCKED":
        results.check(not (ROOT / "docs/gates/g5/runtime_v2_1/control.json").exists(),
                      "G5 v2.1 frozen state must not contain a TrialRegistry")
        results.check(not (ROOT / "artifacts/g5/v2_1/results").exists(),
                      "G5 v2.1 frozen state must not contain results")


def check_b6_final_release(results: Results, tracked: set[str]) -> None:
    rels = (
        "docs/audits/B6_FINAL_INDEPENDENT_AUDIT_2026-07-22.json",
        "docs/audits/B6_FINAL_INDEPENDENT_AUDIT_2026-07-22.md",
        "docs/releases/V0_1_0_PAPER_LOCAL_RELEASE_NOTES.md",
        "schemas/b6_final_independent_audit.schema.json",
        "tests/test_b6_final_independent_audit.py",
    )
    for rel in rels:
        results.check(rel in tracked and (ROOT / rel).is_file(),
                      f"B6 final release artifact missing or untracked: {rel}")
    if not all((ROOT / rel).is_file() for rel in rels):
        return
    try:
        audit = json.loads(read_text(ROOT / rels[0]))
        schema = json.loads(read_text(ROOT / rels[3]))
    except (OSError, json.JSONDecodeError, UnicodeError) as exc:
        results.failures.append(f"B6 final release JSON invalid: {exc}")
        return
    results.check(
        audit.get("schema") == "b6-final-independent-audit-v1"
        and audit.get("audit_id") == "B6-FINAL-INDEPENDENT-AUDIT-2026-07-22"
        and audit.get("audited_head") == "96f26a6da3c9d3df6cab3d1eaeea2853074cbbb0"
        and audit.get("release_candidate") == "v0.1.0-paper-local",
        "B6 final audit identity mismatch")
    results.check(
        audit.get("final_verdict") in {"PASS", "PASS_WITH_MINOR_FINDINGS"}
        and audit.get("blocking_findings") == 0
        and audit.get("major_findings") == 0
        and audit.get("findings_open") == 0
        and audit.get("full_suite_failures") == 0
        and audit.get("full_suite_errors") == 0,
        "B6 final release approval counts mismatch")
    true_controls = (
        "validator_pass", "deterministic_replay_pass", "forced_flat_pass",
        "recovery_pass", "reconciliation_pass", "journal_integrity_pass",
        "public_train_replay_pass", "no_network_path_pass",
        "release_safe_for_paper_local_only",
    )
    false_controls = (
        "validation_consumed", "test_consumed", "oos_consumed",
        "testnet_used", "live_used", "real_orders_sent", "real_money_used",
        "profitable_strategy_demonstrated", "testnet_authorized", "live_authorized",
    )
    results.check(all(audit.get(key) is True for key in true_controls),
                  "B6 final mandatory pass control mismatch")
    results.check(all(audit.get(key) is False for key in false_controls),
                  "B6 final safety boundary mismatch")
    history = audit.get("historical_integrity", {})
    results.check(
        history.get("pr6_head_oid") == "f5a416ab2757825814972b1e2962691c107c10d4"
        and history.get("pr7_head_oid") == "f3954d44857eb376a325885f28567b9d8ce63f34"
        and history.get("remote_ref_dependency") is False,
        "B6 final historical OID identity mismatch")
    results.check(
        schema.get("properties", {}).get("schema", {}).get("const")
        == "b6-final-independent-audit-v1",
        "B6 final audit schema marker mismatch")
    state = read_text(ROOT / "docs/core/CURRENT_STATE.md")
    roadmap = read_text(ROOT / "docs/roadmap/INTRADAY_AUTOMATION_ROADMAP.md")
    release = read_text(ROOT / rels[2])
    for rel, text in (("CURRENT_STATE", state), ("roadmap", roadmap)):
        results.check("FINAL_AUDIT_PASS" in text
                      and "RELEASE_CANDIDATE_v0.1.0-paper-local" in text,
                      f"B6 final release marker missing from {rel}")
    results.check(
        "Esta versión está cerrada exclusivamente para investigación e infraestructura "
        "paper local. No autoriza operar capital." in release,
        "B6 release notes capital boundary missing")


def check_b7_alpha_research_freeze(results: Results, tracked: set[str]) -> None:
    campaign_rel = "configs/track_b/b7_alpha_research_campaign_v1.0.json"
    candidate_rels = (
        "configs/track_b/b7_c01_v1.0.json",
        "configs/track_b/b7_c02_v1.0.json",
        "configs/track_b/b7_c03_v1.0.json",
    )
    postmortem_rel = (
        "docs/gates/b7/evidence/"
        "B7_POSTMORTEM_AND_CAMPAIGN_FREEZE_2026-07-22.json"
    )
    decision_rel = "docs/gates/b7/decisions/B7_ALPHA_RESEARCH_FREEZE_2026-07-22.md"
    campaign_schema_rel = "schemas/track_b_b7_alpha_research_campaign.schema.json"
    candidate_schema_rel = "schemas/track_b_b7_candidate.schema.json"
    postmortem_schema_rel = "schemas/track_b_b7_postmortem_freeze.schema.json"
    test_rel = "tests/test_b7_alpha_research_freeze.py"
    closeout_rel = "docs/gates/b7/evidence/B7_CAMPAIGN_CLOSEOUT_2026-07-22.json"
    closeout_schema_rel = "schemas/track_b_b7_campaign_closeout.schema.json"
    closeout_decision_rel = "docs/gates/b7/decisions/B7_CAMPAIGN_CLOSEOUT_2026-07-22.md"
    # Every B7 candidate was consumed exactly once with TRAIN_SCREEN_FAIL; the
    # campaign is closed with no pass.  Each candidate keeps a full exact-once
    # evidence chain (runner, test, result schema, result, freeze, ledger,
    # manifest) that is verified below in candidate order.
    candidate_specs = [
        {
            "id": "B7-C01",
            "runner": "b5/b7_c01_trend_pullback.py",
            "test": "tests/test_b7_c01_trend_pullback.py",
            "result_schema": "schemas/track_b_b7_c01_result.schema.json",
            "result": "docs/gates/b7/evidence/B7_C01_TRAIN_RESULT_2026-07-22.json",
            "result_md": "docs/gates/b7/evidence/B7_C01_TRAIN_RESULT_2026-07-22.md",
            "freeze": "docs/gates/b7/evidence/B7_C01_EXECUTION_FREEZE_2026-07-22.json",
            "ledger": "docs/gates/b7/evidence/B7_C01_EXACT_ONCE_LEDGER_2026-07-22.json",
            "manifest": "docs/gates/b7/evidence/B7_C01_CANDIDATE_MANIFEST_2026-07-22.json",
            "execution_commit": "989610b8ba69025103922702b8e060f09ab3d095",
            "budget_consumed": 1,
            "next_scope": "B7_C02_ONLY",
        },
        {
            "id": "B7-C02",
            "runner": "b5/b7_c02_shock_rejection.py",
            "test": "tests/test_b7_c02_shock_rejection.py",
            "result_schema": "schemas/track_b_b7_c02_result.schema.json",
            "result": "docs/gates/b7/evidence/B7_C02_TRAIN_RESULT_2026-07-22.json",
            "result_md": "docs/gates/b7/evidence/B7_C02_TRAIN_RESULT_2026-07-22.md",
            "freeze": "docs/gates/b7/evidence/B7_C02_EXECUTION_FREEZE_2026-07-22.json",
            "ledger": "docs/gates/b7/evidence/B7_C02_EXACT_ONCE_LEDGER_2026-07-22.json",
            "manifest": "docs/gates/b7/evidence/B7_C02_CANDIDATE_MANIFEST_2026-07-22.json",
            "execution_commit": "5d14b212ecae02d109a561baab9258b374b1cab7",
            "budget_consumed": 2,
            "next_scope": "B7_C03_ONLY",
        },
        {
            "id": "B7-C03",
            "runner": "b5/b7_c03_post_funding_unwind.py",
            "test": "tests/test_b7_c03_post_funding_unwind.py",
            "result_schema": "schemas/track_b_b7_c03_result.schema.json",
            "result": "docs/gates/b7/evidence/B7_C03_TRAIN_RESULT_2026-07-22.json",
            "result_md": "docs/gates/b7/evidence/B7_C03_TRAIN_RESULT_2026-07-22.md",
            "freeze": "docs/gates/b7/evidence/B7_C03_EXECUTION_FREEZE_2026-07-22.json",
            "ledger": "docs/gates/b7/evidence/B7_C03_EXACT_ONCE_LEDGER_2026-07-22.json",
            "manifest": "docs/gates/b7/evidence/B7_C03_CANDIDATE_MANIFEST_2026-07-22.json",
            "execution_commit": "5a6f3133c308fd61bc50739ee0d7666827345a62",
            "budget_consumed": 3,
            "next_scope": "NONE_B7_CLOSED",
        },
    ]
    expected_runners = sorted([spec["runner"] for spec in candidate_specs])
    rels = [
        campaign_rel, *candidate_rels, postmortem_rel, decision_rel,
        campaign_schema_rel, candidate_schema_rel, postmortem_schema_rel, test_rel,
        closeout_rel, closeout_schema_rel, closeout_decision_rel,
    ]
    for spec in candidate_specs:
        rels.extend([spec["runner"], spec["test"], spec["result_schema"],
                     spec["result"], spec["result_md"], spec["freeze"],
                     spec["ledger"], spec["manifest"]])
    for rel in rels:
        results.check(rel in tracked and (ROOT / rel).is_file(),
                      f"B7 freeze artifact missing or untracked: {rel}")
    if not all((ROOT / rel).is_file() for rel in rels):
        return
    try:
        campaign = json.loads(read_text(ROOT / campaign_rel))
        candidates = [json.loads(read_text(ROOT / rel)) for rel in candidate_rels]
        postmortem = json.loads(read_text(ROOT / postmortem_rel))
        campaign_schema = json.loads(read_text(ROOT / campaign_schema_rel))
        candidate_schema = json.loads(read_text(ROOT / candidate_schema_rel))
        postmortem_schema = json.loads(read_text(ROOT / postmortem_schema_rel))
        closeout = json.loads(read_text(ROOT / closeout_rel))
        prior_screen = json.loads(read_text(
            ROOT / "configs/track_b/b5_c06_v1.0.json"))["train_screen"]
    except (OSError, KeyError, json.JSONDecodeError, UnicodeError) as exc:
        results.failures.append(f"B7 freeze JSON invalid: {exc}")
        return
    results.check(campaign_schema.get("const") == campaign,
                  "B7 campaign must equal its exact fail-closed schema")
    results.check(postmortem_schema.get("const") == postmortem,
                  "B7 postmortem must equal its exact fail-closed schema")
    results.check(candidate_schema.get("enum") == candidates,
                  "B7 candidate schema must enumerate exactly C01/C02/C03 configs")
    expected_ids = ["B7-C01", "B7-C02", "B7-C03"]
    results.check(
        campaign.get("campaign_id") == "B7-ALPHA-RESEARCH-2026-01"
        and campaign.get("version_target") == "v0.2.0-alpha-research"
        and campaign.get("state") == "CLOSED_NO_PASS"
        and campaign.get("candidate_order") == expected_ids
        and campaign.get("budget_total") == 3
        and campaign.get("budget_consumed") == 3,
        "B7 campaign identity budget order or state mismatch")
    results.check([item.get("candidate_id") for item in candidates] == expected_ids
                  and all(item.get("execution_state") == "NOT_EXECUTED"
                          for item in candidates),
                  "B7 candidate identity or execution state mismatch")
    pinned = {item.get("candidate_id"): item for item in campaign.get("candidates", [])}
    for rel, candidate in zip(candidate_rels, candidates):
        digest = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
        item = pinned.get(candidate.get("candidate_id"), {})
        results.check(item.get("config_path") == rel
                      and item.get("config_sha256") == digest
                      and item.get("execution_state") == "CONSUMED_TRAIN_SCREEN_FAIL",
                      f"B7 candidate hash/path/state mismatch: {rel}")
    results.check(
        postmortem.get("schema") == "track-b-b7-postmortem-freeze-v1"
        and postmortem.get("state") == "FROZEN_NOT_EXECUTED"
        and postmortem.get("previous_candidates") == 9
        and postmortem.get("previous_train_pass") == 0
        and postmortem.get("budget_total") == 3
        and postmortem.get("budget_consumed") == 0
        and len(postmortem.get("previous_candidate_diagnostics", [])) == 9
        and len(postmortem.get("candidates", [])) == 3,
        "B7 postmortem identity counts or budget mismatch")
    false_flags = (
        "execution_performed", "economic_recomputation_performed",
        "validation_consumed", "test_consumed", "oos_consumed",
        "testnet_used", "live_used", "real_orders_sent", "real_money_used",
    )
    results.check(all(postmortem.get(key) is False for key in false_flags),
                  "B7 postmortem safety boundary mismatch")
    locks = campaign.get("scope_locks", {})
    results.check(locks.get("execution_performed") is True
                  and locks.get("backtest_runner_created") is True
                  and locks.get("train_result_created") is True
                  and all(locks.get(key) is False for key in false_flags
                          if key != "execution_performed"),
                  "B7 campaign execution/OOS safety lock mismatch")
    screen = campaign.get("train_screen", {})
    inherited = (
        "precedence", "minimum_entries", "maximum_entries",
        "minimum_active_utc_days", "maximum_turnover",
        "base_net_return_strictly_greater_than",
        "adverse_net_return_strictly_greater_than",
        "base_max_drawdown_strictly_less_than",
        "required_overnight_positions", "required_rule_violations",
    )
    results.check(all(screen.get(key) == prior_screen.get(key) for key in inherited)
                  and screen.get("gross_return_strictly_greater_than") == "0",
                  "B7 TRAIN screen was relaxed or gross-positive guard is missing")
    symbols = campaign.get("symbol_policy", {})
    results.check(symbols.get("decisive_symbol") == "BTCUSDT"
                  and symbols.get("replication_symbol") == "ETHUSDT"
                  and symbols.get("replication_decides") is False,
                  "B7 BTC/ETH decision policy mismatch")
    next_increment = campaign.get("next_increment", {})
    results.check(next_increment.get("only_candidate") == "NONE"
                  and next_increment.get("scope") == "CAMPAIGN_CLOSED_NO_PASS"
                  and next_increment.get("next_authorized_scope") == "NONE_B7_CLOSED"
                  and campaign.get("execution_policy", {}).get("candidate_c04_allowed") is False,
                  "B7 next increment must be closed with no C04")
    actual_candidate_files = sorted(
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "configs/track_b").glob("b7_c*.json")
    )
    results.check(actual_candidate_files == list(candidate_rels),
                  f"B7 must contain exactly three candidate configs: {actual_candidate_files}")
    actual_runners = sorted(
        path.relative_to(ROOT).as_posix() for path in (ROOT / "b5").glob("b7_*.py"))
    results.check(actual_runners == expected_runners,
                  f"B7 must implement exactly the three authorized runners: {actual_runners}")
    for spec in candidate_specs:
        try:
            result = json.loads(read_text(ROOT / spec["result"]))
            execution_freeze = json.loads(read_text(ROOT / spec["freeze"]))
            exact_once_ledger = json.loads(read_text(ROOT / spec["ledger"]))
            candidate_manifest = json.loads(read_text(ROOT / spec["manifest"]))
        except (OSError, json.JSONDecodeError, UnicodeError) as exc:
            results.failures.append(f"B7 {spec['id']} evidence invalid: {exc}")
            continue
        results.check(
            result.get("candidate_id") == spec["id"]
            and result.get("final_state") == "TRAIN_SCREEN_FAIL"
            and result.get("budget_consumed") == spec["budget_consumed"]
            and result.get("execution_commit_sha") == spec["execution_commit"]
            and result.get("next_authorized_scope") == spec["next_scope"]
            and result.get("validation_consumed") is False
            and result.get("test_consumed") is False
            and result.get("oos_consumed") is False
            and result.get("rerun_allowed") is False,
            f"B7 {spec['id']} result identity state or safety boundary mismatch")
        results.check(
            execution_freeze.get("state") == "ARMED_NOT_EXECUTED"
            and exact_once_ledger.get("state") == "CONSUMED"
            and exact_once_ledger.get("attempts_started") == 1
            and exact_once_ledger.get("execution_freeze_sha256")
            == hashlib.sha256((ROOT / spec["freeze"]).read_bytes()).hexdigest()
            and exact_once_ledger.get("result_sha256")
            == hashlib.sha256((ROOT / spec["result"]).read_bytes()).hexdigest()
            and exact_once_ledger.get("candidate_manifest_sha256")
            == hashlib.sha256((ROOT / spec["manifest"]).read_bytes()).hexdigest()
            and candidate_manifest.get("state") == "COMPLETE"
            and candidate_manifest.get("train_screen_state") == "TRAIN_SCREEN_FAIL",
            f"B7 {spec['id']} exact-once freeze ledger or manifest hash chain mismatch")
    results.check(
        closeout.get("schema") == "track-b-b7-campaign-closeout-v1"
        and closeout.get("state") == "CLOSED_NO_PASS"
        and closeout.get("budget_consumed") == 3
        and closeout.get("train_screen_pass") == 0
        and closeout.get("train_screen_fail") == 3
        and closeout.get("train_insufficient_activity") == 0
        and closeout.get("technically_invalid") == 0
        and closeout.get("profitable_strategy_demonstrated") is False
        and closeout.get("train_candidate_passed") is False
        and closeout.get("real_money_authorized") is False
        and closeout.get("candidate_c04_allowed") is False
        and closeout.get("budget_extension_allowed") is False
        and closeout.get("next_authorized_scope") == "NONE_B7_CLOSED"
        and len(closeout.get("candidates", [])) == 3
        and all(closeout.get(key) is False for key in (
            "validation_consumed", "test_consumed", "oos_consumed",
            "testnet_used", "live_used", "real_orders_sent", "real_money_used")),
        "B7 closeout safety boundary or no-pass tally mismatch")
    state = read_text(ROOT / "docs/core/CURRENT_STATE.md")
    roadmap = read_text(ROOT / "docs/roadmap/INTRADAY_AUTOMATION_ROADMAP.md")
    decision = read_text(ROOT / decision_rel)
    closeout_decision = read_text(ROOT / closeout_decision_rel)
    for rel, text in (("CURRENT_STATE", state), ("roadmap", roadmap)):
        results.check("B7-ALPHA-RESEARCH-2026-01" in text
                      and "CLOSED_NO_PASS" in text
                      and "3/3" in text
                      and "TRAIN_SCREEN_FAIL" in text
                      and "B7-C03" in text
                      and "VALIDATION/TEST/OOS" in text,
                      f"B7 closeout marker missing from {rel}")
    results.check("FROZEN_NOT_EXECUTED" in decision and "0/3" in decision,
                  "B7 original human freeze decision was rewritten")
    results.check("CLOSED_NO_PASS" in closeout_decision
                  and "NONE_B7_CLOSED" in closeout_decision,
                  "B7 closeout decision missing terminal markers")
    release_digest = hashlib.sha256((
        ROOT / "docs/releases/V0_1_0_PAPER_LOCAL_RELEASE_NOTES.md"
    ).read_bytes()).hexdigest()
    results.check(release_digest
                  == "45fceb29e0126f7ddf8bb92bf4c8eec642e2eb6707bc759c34f82528f7f6fcae",
                  "v0.1.0-paper-local release notes changed during B7 freeze")


def check_b8_realtime_demo(results: Results, tracked: set[str]) -> None:
    required = {
        "configs/track_b/b8_realtime_shadow_demo_v1.0.json",
        "schemas/track_b_b8_realtime_shadow_demo.schema.json",
        "schemas/track_b_b8_realtime_shadow_demo_result.schema.json",
        "docs/specs/INTRADAY_B8_REALTIME_DEMO_CONTRACT.md",
        "docs/gates/b8/evidence/B8_REALTIME_SHADOW_DEMO_RESULT_2026-07-22.json",
        "docs/gates/b8/decisions/B8_REALTIME_SHADOW_DEMO_CLOSEOUT_2026-07-22.md",
        "docs/runbooks/BINANCE_FUTURES_DEMO_SETUP.md",
        "docs/runbooks/B8_REALTIME_OPERATIONS.md",
        "tests/test_b8_realtime_shadow_demo.py",
        "secrets/binance-demo.env.example",
        "requirements-b8.txt",
    }
    for rel in sorted(required):
        results.check(rel in tracked and (ROOT / rel).is_file(),
                      f"B8 required artifact missing or untracked: {rel}")
    if not required <= tracked:
        return
    try:
        config = json.loads((ROOT / "configs/track_b/b8_realtime_shadow_demo_v1.0.json").read_text(encoding="utf-8"))
        config_schema = json.loads((ROOT / "schemas/track_b_b8_realtime_shadow_demo.schema.json").read_text(encoding="utf-8"))
        evidence = json.loads((ROOT / "docs/gates/b8/evidence/B8_REALTIME_SHADOW_DEMO_RESULT_2026-07-22.json").read_text(encoding="utf-8"))
        result_schema = json.loads((ROOT / "schemas/track_b_b8_realtime_shadow_demo_result.schema.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        results.failures.append(f"B8 config/evidence JSON invalid: {type(exc).__name__}")
        return
    inserted_root = str(ROOT) not in sys.path
    if inserted_root:
        sys.path.insert(0, str(ROOT))
    try:
        from b2data import artifacts as b2_artifacts
    finally:
        if inserted_root:
            sys.path.pop(0)
    results.check(not b2_artifacts.validate_json_schema(config, config_schema),
                  "B8 config does not match its frozen schema")
    results.check(not b2_artifacts.validate_json_schema(evidence, result_schema),
                  "B8 evidence does not match its fail-closed schema")
    canonical = (json.dumps(config, sort_keys=True, indent=2, ensure_ascii=True) + "\n").encode("ascii")
    config_hash = hashlib.sha256(canonical).hexdigest()
    # Refreeze B8.4 (2026-07-23, autorización humana): demo.symbol BTCUSDT->ETHUSDT
    # porque MIN_NOTIONAL de BTCUSDT en el venue Demo (50 USDT) excede el hard cap
    # congelado (25). La evidencia shadow histórica conserva su pin original.
    b8_frozen_config_sha256 = "2e98846d01f92d8a563ea04df65b8f90dad06e69c3a9631d21092c043e57d357"
    b8_shadow_evidence_config_sha256 = "2e675737f95ccb2d786ccae8c765e0d46b3f76397d9244ccf133127fd5d0cb0c"
    results.check(config_hash == b8_frozen_config_sha256,
                  "B8 frozen config hash drift")
    auth = config.get("authorizations", {})
    results.check(
        auth.get("mainnet_public_market_data_allowed") is True
        and all(auth.get(field) is False for field in (
            "mainnet_authenticated_requests_allowed", "mainnet_orders_allowed",
            "real_money_allowed", "economic_strategy_allowed",
            "validation_consumption_allowed", "test_consumption_allowed",
            "oos_consumption_allowed")),
        "B8 authorization boundary drift")
    results.check(config.get("allowed_modes") == [
        "REPLAY", "SHADOW_PUBLIC_REALTIME", "DEMO_READONLY", "DEMO_CANARY"],
        "B8 allowed mode set/order drift")
    results.check(config.get("endpoints") == {
        "mainnet_public_rest": "https://fapi.binance.com",
        "mainnet_market_websocket": "wss://fstream.binance.com/market/stream",
        "demo_rest": "https://demo-fapi.binance.com",
        "demo_websocket_base": "wss://demo-fstream.binance.com",
        "host_override_allowed": False,
        "mainnet_authenticated_host_allowlisted": False,
    }, "B8 endpoint allowlist drift")
    demo_rest = read_text(ROOT / "b8realtime/demo_rest.py")
    results.check("https://fapi.binance.com" not in demo_rest
                  and "MAINNET_PUBLIC_REST" not in demo_rest,
                  "B8 Demo adapter references mainnet REST")
    module_names = {Path(rel).name for rel in tracked if rel.startswith("b8realtime/")}
    results.check(not ({"mainnet_orders.py", "live_execution.py", "production_execution.py"} & module_names),
                  "B8 contains a prohibited mainnet/live execution module")
    cli = read_text(ROOT / "b8realtime/cli.py")
    results.check(all(token in cli for token in (
        "--real-money", "--production-orders", "--mainnet-api-key",
        "live", "mainnet-trading")), "B8 CLI prohibition tokens missing")
    example = read_text(ROOT / "secrets/binance-demo.env.example").splitlines()
    results.check("BINANCE_DEMO_API_KEY=" in example
                  and "BINANCE_DEMO_API_SECRET=" in example
                  and not any(line.startswith("BINANCE_API_") for line in example),
                  "B8 Demo credential example is ambiguous or non-empty")
    results.check(evidence.get("state") == "SHADOW_COMPLETE_DEMO_READY"
                  and evidence.get("config_sha256") == b8_shadow_evidence_config_sha256
                  and evidence.get("execution_worktree_pinned") is True,
                  "B8 result identity or execution pin mismatch")
    shadow = evidence.get("public_shadow", {})
    results.check(shadow.get("state") == "PASS"
                  and shadow.get("duration_seconds", 0) >= 900
                  and shadow.get("connection_generations", 0) >= 2
                  and shadow.get("reconnects", 0) >= 1
                  and shadow.get("checkpoint_recoveries", 0) >= 1
                  and shadow.get("duplicates_rejected", 0) >= 1
                  and shadow.get("final_gaps") == 0
                  and shadow.get("orders") == 0
                  and shadow.get("fills") == 0
                  and shadow.get("open_orders") == 0
                  and shadow.get("reconciliation") == "PASS"
                  and shadow.get("final_positions") == {"BTCUSDT": "0", "ETHUSDT": "0"},
                  "B8 public shadow evidence does not prove the required operational smoke")
    demo = evidence.get("demo", {})
    results.check(demo.get("credentials_present") is False
                  and demo.get("adapter_implemented") is True
                  and demo.get("mock_tests") == "PASS"
                  and demo.get("readonly_stage") == "NOT_EXECUTED"
                  and demo.get("canary_stage") == "NOT_EXECUTED"
                  and demo.get("ready_for_credentials") is True,
                  "B8 Demo stage overclaims execution or readiness")
    security = evidence.get("security", {})
    results.check(all(security.get(field) is False for field in (
        "real_money_used", "mainnet_authenticated_requests", "mainnet_orders",
        "validation_consumed", "test_consumed", "oos_consumed",
        "economic_strategy_used", "profitable_strategy_demonstrated",
        "live_mode_exists")), "B8 security/OOS boundary mismatch")
    state = read_text(ROOT / "docs/core/CURRENT_STATE.md")
    roadmap = read_text(ROOT / "docs/roadmap/INTRADAY_AUTOMATION_ROADMAP.md")
    closeout = read_text(ROOT / "docs/gates/b8/decisions/B8_REALTIME_SHADOW_DEMO_CLOSEOUT_2026-07-22.md")
    for label, text in (("CURRENT_STATE", state), ("roadmap", roadmap), ("closeout", closeout)):
        results.check("SHADOW_COMPLETE_DEMO_READY" in text
                      and "NOT_EXECUTED" in text
                      and "VALIDATION/TEST/OOS" in text,
                      f"B8 closure boundary missing from {label}")
    results.check("12 candidatos" in closeout and "0 PASS" in closeout,
                  "B8 closeout changed the preserved twelve-candidate no-pass tally")


def check_security_and_tracked_files(results: Results, tracked: set[str]) -> None:
    private = sorted(
        rel for rel in tracked
        if Path(rel).suffix.lower() in PRIVATE_BINARY_SUFFIXES and rel not in ALLOWED_TRACKED_BINARIES
    )
    results.check(not private, f"tracked private binary files: {private}")
    for allowed in ALLOWED_TRACKED_BINARIES:
        results.check(allowed in tracked, f"allowed historical PDF is unexpectedly untracked/missing: {allowed}")

    python_files = {rel for rel in tracked if Path(rel).suffix.lower() == ".py"}
    results.check(python_files == EXPECTED_PYTHON_FILES, f"unexpected Python files (trading code prohibited): {sorted(python_files)}")

    secret_patterns = [
        re.compile(r"(?i)api[_-]?key\s*[:=]\s*[\"']?[A-Za-z0-9/+_\-]{16,}"),
        re.compile(r"(?i)(secret|token)\s*[:=]\s*[\"']?[A-Za-z0-9._/+\-]{16,}"),
        re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----"),
        re.compile(r"AKIA[0-9A-Z]{16}"),
        re.compile(r"(?i)(mnemonic|seed phrase)\s*[:=]"),
    ]
    for path in tracked_paths(tracked, TEXT_SUFFIXES):
        text = path.read_text(encoding="utf-8", errors="ignore")
        for pattern in secret_patterns:
            if pattern.search(text):
                results.failures.append(f"possible secret pattern in {path.relative_to(ROOT)} (redacted)")
                break

    allowed_env_example = "secrets/binance-demo.env.example"
    env_files = [
        rel for rel in tracked
        if ((Path(rel).name.startswith(".env")
             or Path(rel).name.endswith(".env")
             or ".env." in Path(rel).name)
            and rel != allowed_env_example
            and Path(rel).name != ".env.example")
    ]
    results.check(not env_files, f"tracked environment files: {env_files}")

    config_suffixes = {".py", ".json", ".yml", ".yaml", ".toml", ".ini", ".cfg"}
    live_endpoint_patterns = [
        re.compile(r"(?i)https?://(?:api|fapi|dapi|stream|fstream)\.binance\.com"),
        re.compile(r"(?i)https?://(?:www\.)?okx\.com/api"),
        re.compile(r"(?i)https?://api\.bybit\.com"),
        re.compile(r"(?i)wss://(?:stream|fstream)\.binance\.com"),
    ]
    for path in tracked_paths(tracked, config_suffixes):
        rel = path.relative_to(ROOT).as_posix()
        text = path.read_text(encoding="utf-8", errors="ignore")
        # Endpoints de trading/privados: prohibidos SIEMPRE, en todo el repo.
        # Excepción única: los módulos/pruebas cuyo propósito es DEFINIR y VERIFICAR
        # la blocklist citan los tokens para rechazarlos.
        if (FORBIDDEN_TRADING_ENDPOINT.search(text)
                and rel not in G3_ENDPOINT_ENFORCEMENT_FILES
                and rel not in B2_ENDPOINT_ENFORCEMENT_FILES
                and rel not in B13_ENDPOINT_ENFORCEMENT_FILES
                and not is_b8_network_path(rel)
                # b13bot/demo72.py y su test son la capa de ejecución Demo
                # autorizada (mandato USER 2026-07-24), misma clase que
                # b8realtime/demo_orders.py: host Demo congelado, sin mainnet.
                and not is_b13_network_path(rel)
                and not is_b20_network_path(rel)
                and rel not in B21_1_TRADING_ENDPOINT_FILES
                and rel not in B21_2_TRADING_ENDPOINT_FILES
                and rel not in B21_3_TRADING_ENDPOINT_FILES
                and rel not in B26_ENDPOINT_ENFORCEMENT_FILES
                and rel not in B27_ENDPOINT_ENFORCEMENT_FILES):
            results.failures.append(f"forbidden trading/private endpoint token in {rel}")
        if any(pattern.search(text) for pattern in live_endpoint_patterns):
            # Hosts públicos read-only permitidos únicamente dentro de los paquetes
            # de datos autorizados y sus tests/config: G3 (2026-07-15) y B2 (2026-07-18).
            if is_readonly_live_endpoint_allowed(rel):
                continue
            results.failures.append(f"live endpoint configured in {rel}")


def verify_file_against_row(results: Results, path: Path, sha: str, size: str, label: str) -> None:
    results.check(path.is_file(), f"missing local file: {label}")
    if not path.is_file():
        return
    try:
        expected_size = int(size)
    except ValueError:
        results.failures.append(f"invalid expected size for {label}")
        return
    results.check(path.stat().st_size == expected_size, f"size mismatch: {label}")
    results.check(digest(path) == sha.upper(), f"hash mismatch: {label}")
    if path.suffix.lower() == ".pdf":
        with path.open("rb") as stream:
            results.check(stream.read(5) == b"%PDF-", f"bad PDF header: {label}")


def verify_pipe_manifest(results: Results, backup: Path, manifest_name: str) -> None:
    manifest = backup / manifest_name
    results.check(manifest.is_file(), f"missing backup manifest: {backup.name}/{manifest_name}")
    if not manifest.is_file():
        return
    for line_number, line in enumerate(read_text(manifest).splitlines(), start=1):
        if not line or line.startswith("#"):
            continue
        parts = line.split("|")
        results.check(len(parts) >= 4, f"malformed backup manifest line: {manifest}:{line_number}")
        if len(parts) < 4:
            continue
        sha, size, rel = parts[0], parts[1], parts[-1]
        results.check(bool(re.fullmatch(r"[A-Fa-f0-9]{64}", sha)), f"invalid backup hash: {manifest}:{line_number}")
        verify_file_against_row(results, backup / rel, sha, size, f"{backup.name}/{rel}")


def check_local_full(results: Results, downloads: list[dict[str, str]]) -> None:
    for row in downloads:
        rel = row["relative_path"]
        verify_file_against_row(
            results,
            ROOT / "bibliografia" / rel,
            row["sha256"],
            row["size_bytes"],
            f"bibliografia/{rel}",
        )

    manual_manifest_path = ROOT / "bibliografia" / "user_provided" / "manifests" / "manual_bibliography_manifest.csv"
    with manual_manifest_path.open(encoding="utf-8-sig", newline="") as stream:
        manual_rows = list(csv.DictReader(stream))
    results.check(bool(manual_rows), "manual bibliography manifest is empty")
    for row in manual_rows:
        rel = row.get("new_path", "")
        if not rel:
            results.failures.append("manual bibliography row without new_path")
            continue
        verify_file_against_row(results, ROOT / rel, row.get("sha256", ""), row.get("size_bytes", ""), rel)
        provenance = " ".join((row.get("recommended_action", ""), row.get("notes", ""))).lower()
        if "procedencia" in provenance and "confirm" in provenance:
            results.warn(False, f"local provenance confirmation pending: {rel}")

    backup_specs = [
        ("_pre_claude_review_*", "PRE_REVIEW_MANIFEST.txt"),
        ("_pre_v12_cleanup_*", "PRE_V12_MANIFEST.txt"),
        ("_pre_expert_consolidation_*", "PRE_CONSOLIDATION_MANIFEST.txt"),
    ]
    for pattern, manifest_name in backup_specs:
        backups = sorted(path for path in ROOT.glob(pattern) if path.is_dir())
        results.check(bool(backups), f"missing local backup: {pattern}")
        for backup in backups:
            verify_pipe_manifest(results, backup, manifest_name)

    archives = sorted(path for path in ROOT.glob("_archive_deprecated_*") if path.is_dir())
    results.check(bool(archives), "missing deprecated archive backup")
    for archive in archives:
        manifest = archive / "ARCHIVE_MANIFEST.md"
        results.check(manifest.is_file(), f"archive without manifest: {archive.name}")
        if not manifest.is_file():
            continue
        for line in read_text(manifest).splitlines():
            if not line.startswith("|") or "SHA-256" in line or re.match(r"^\|\s*[-:]+", line):
                continue
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if len(cells) < 3 or not re.fullmatch(r"[A-Fa-f0-9]{64}", cells[2]):
                continue
            target = archive / cells[0]
            results.check(target.is_file(), f"archived file missing: {archive.name}/{cells[0]}")
            if target.is_file():
                results.check(digest(target) == cells[2].upper(), f"archive hash mismatch: {archive.name}/{cells[0]}")

    baseline_dirs = sorted(path for path in ROOT.glob("_baseline_original_*") if path.is_dir())
    results.check(bool(baseline_dirs), "missing original baseline backup")
    original_pdfs = ["Marco de investigación a fondo.pdf", "MVP Trading Cuantitativo en Python.pdf"]
    for baseline in baseline_dirs:
        for name in ["01_EXECUTIVE_SUMMARY.md", "02_DECISIONS.md", "03_BIBLIOGRAPHY.md", "references.bib", *original_pdfs]:
            results.check((baseline / name).is_file(), f"missing baseline file: {baseline.name}/{name}")
        for name in original_pdfs:
            baseline_pdf = baseline / name
            active_pdf = ROOT / "docs" / "archive" / "source_material" / name
            if baseline_pdf.is_file() and active_pdf.is_file():
                results.check(digest(active_pdf) == digest(baseline_pdf), f"historical source PDF changed: {name}")

    # Preserve the original validator's local safety sweep without making repo mode
    # depend on ignored files. Backups and editor-local state remain excluded.
    local_python = [
        path.relative_to(ROOT).as_posix()
        for path in ROOT.rglob("*.py")
        if path.is_file() and is_active_local(path)
    ]
    results.check(set(local_python) == EXPECTED_PYTHON_FILES, f"unexpected local Python files: {local_python}")

    secret_patterns = [
        re.compile(r"(?i)api[_-]?key\s*[:=]\s*[\"']?[A-Za-z0-9/+_\-]{16,}"),
        re.compile(r"(?i)(secret|token)\s*[:=]\s*[\"']?[A-Za-z0-9._/+\-]{16,}"),
        re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----"),
        re.compile(r"AKIA[0-9A-Z]{16}"),
        re.compile(r"(?i)(mnemonic|seed phrase)\s*[:=]"),
    ]
    live_endpoint_patterns = [
        re.compile(r"(?i)https?://(?:api|fapi|dapi|stream|fstream)\.binance\.com"),
        re.compile(r"(?i)https?://(?:www\.)?okx\.com/api"),
        re.compile(r"(?i)https?://api\.bybit\.com"),
        re.compile(r"(?i)wss://(?:stream|fstream)\.binance\.com"),
    ]
    config_suffixes = {".py", ".json", ".yml", ".yaml", ".toml", ".ini", ".cfg"}

    def validate_g3_local_evidence(path: Path, rel_local: str, text: str) -> None:
        for message in validate_g3_provenance_urls(text):
            results.failures.append(f"{message} in local file {rel_local}")
        if path.name == "run_manifest.json" or path.name.endswith(".manifest.json"):
            try:
                payload = json.loads(text)
            except json.JSONDecodeError as exc:
                results.failures.append(f"invalid G3 local manifest {rel_local}: {exc}")
                return
            records = [payload]
            if path.name == "run_manifest.json":
                records.extend(payload.get("snapshots", []))
                records.extend(payload.get("normalized_artifacts", []))
            for record in records:
                for field in ("path", "payload_path", "manifest_path"):
                    value = record.get(field) if isinstance(record, dict) else None
                    if value is None:
                        continue
                    posix = PurePosixPath(str(value))
                    if Path(str(value)).is_absolute() or "\\" in str(value) or ".." in posix.parts:
                        results.failures.append(
                            f"unsafe/non-portable {field} in local manifest {rel_local}")

    for path in ROOT.rglob("*"):
        if not path.is_file() or not is_active_local(path):
            continue
        if path.suffix.lower() in TEXT_SUFFIXES:
            text = path.read_text(encoding="utf-8", errors="ignore")
            if any(pattern.search(text) for pattern in secret_patterns):
                results.failures.append(f"possible secret pattern in local file {path.relative_to(ROOT)} (redacted)")
            if path.suffix.lower() in config_suffixes and any(pattern.search(text) for pattern in live_endpoint_patterns):
                rel_local = path.relative_to(ROOT).as_posix()
                if rel_local.startswith("data/"):
                    validate_g3_local_evidence(path, rel_local, text)
                elif not is_readonly_live_endpoint_allowed(rel_local):
                    results.failures.append(f"live endpoint configured in local file {rel_local}")
            elif path.suffix.lower() in config_suffixes:
                rel_local = path.relative_to(ROOT).as_posix()
                if rel_local.startswith("data/"):
                    validate_g3_local_evidence(path, rel_local, text)
        if path.name.startswith(".env") and path.name != ".env.example":
            results.failures.append(f"local environment file present: {path.relative_to(ROOT)}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("repo", "local-full"), default="repo")
    return parser.parse_args()


def check_frozen_b25_sources(results: Results) -> None:
    """The B25 protocol pins its economic code; a later fix must not edit it.

    Commit a41c584 repaired B26 inside `b25engine/replay.py` and nothing
    complained, which cost B25 its reproducibility contract.  This check makes
    that mutation fail the canonical gate instead of surfacing months later.
    """
    freeze_path = ROOT / "docs/gates/b25/evidence/B25_PROTOCOL_FREEZE.json"
    if not freeze_path.is_file():
        results.failures.append("B25 protocol freeze is absent")
        return
    try:
        frozen = json.loads(read_text(freeze_path)).get("code_hashes", {})
    except (json.JSONDecodeError, UnicodeError):
        results.failures.append("B25 protocol freeze is not readable JSON")
        return
    results.check(bool(frozen), "B25 protocol freeze declares no code hashes")
    for name, expected in sorted(frozen.items()):
        source = ROOT / "b25engine" / name
        if not source.is_file():
            results.failures.append(f"frozen B25 economic source missing: {name}")
            continue
        results.check(
            hashlib.sha256(source.read_bytes()).hexdigest() == expected,
            f"frozen B25 economic source mutated: b25engine/{name}",
        )


def main() -> int:
    args = parse_args()
    results = Results()
    tracked = git_tracked(results)

    entry_count, cited_count = check_bibtex_and_citations(results, tracked)
    downloads = load_download_manifest(results)
    adr_count, decision_rows, resolved = check_structure_and_decisions(results, tracked)
    p0_count, manual_count = check_notes_and_ledger(results, tracked)
    check_markdown_links(results, tracked)
    check_post_g1_language(results, tracked)
    check_preregistration(results, tracked)
    check_g3_gate(results, tracked)
    check_g4_gate(results, tracked)
    check_g5_gate(results, tracked)
    check_g5_v2_candidate(results, tracked)
    check_g5_v2_1(results, tracked)
    check_b6_final_release(results, tracked)
    check_b7_alpha_research_freeze(results, tracked)
    check_b8_realtime_demo(results, tracked)
    check_security_and_tracked_files(results, tracked)
    check_frozen_b25_sources(results)
    if args.mode == "local-full":
        check_local_full(results, downloads)
    else:
        results.info.append("repo mode: ignored/local-only files and backups intentionally not inspected")

    if results.failures:
        status = "FAIL"
    elif results.warnings:
        status = "PASS WITH WARNINGS"
    else:
        status = "PASS"

    print(
        f"{status} [{args.mode}]: {entry_count} BibTeX entries; {cited_count} cited keys; "
        f"{len(downloads)} manifest downloads; {adr_count} ADR; {p0_count} P0 notes; "
        f"{manual_count} manual notes; {decision_rows} decision rows ({resolved} resolved)"
    )
    for message in results.failures:
        print(f"- {message}")
    for message in results.warnings:
        print(f"~ {message}")
    for message in results.info:
        print(f"i {message}")
    return 1 if results.failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
