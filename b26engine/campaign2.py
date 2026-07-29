"""Controlled, staged and resumable B26 TRAIN Confirmation 2."""
from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from b25engine.audit import audit_replay
from b25engine.costs import (
    ADVERSE_EXECUTABLE,
    HYBRID_MAKER_TAKER_EXECUTABLE,
    PROMOTIONAL_SCENARIO,
)
from b25engine.data import load_research_panel, sha256_file
from b25engine.folds import build_folds
from b25engine.policy import PolicyConfig
from b25engine.replay import EvaluationMode, ReplayConfig

from .campaign import (
    B25_RESULT_PATH,
    _compact_signal_diagnostics,
    _context_without_regime,
    _core_pass,
    _derived_signals,
    _multiplicity,
    _run,
)
from .durable import (
    STAGES,
    StageStore,
    atomic_write,
    canonical_json,
    sha256_bytes,
    utc_now,
)
from .evaluation import calibration_for_signals
from .gate import evaluate_gate
from .governance import (
    CONFIRMATION_2_CLAIM_PATH,
    CONFIRMATION_2_ROOT,
    append_confirmation_2_result,
    claim_confirmation_2,
    load_confirmation_2_claim,
    register_confirmation_2,
)
from .model import (
    CONFIRMATION_CANDIDATE,
    EXPERTS,
    HORIZONS,
    VARIANT_IDS,
    build_signal_variants,
)
from .pipeline import build_context, load_or_build_features
from .protocol import (
    CONFIRMATION_2_EVIDENCE_PATH,
    CONFIRMATION_2_EXTERNAL_FREEZE_PATH,
    PROMOTION_CRITERIA,
    REPO_ROOT,
    aggregate_code_hash,
    data_contract_hash,
    load_confirmation_2_freeze,
    load_protocol_freeze,
    write_confirmation_2_freeze,
)
from .regime import REGIMES

EVIDENCE_ROOT = REPO_ROOT / "docs/gates/b26/evidence/confirmation_2"
RESULT_PATH = EVIDENCE_ROOT / "B26_CONFIRMATION_2_TRAIN_RESULT.json"
TECHNICAL_ABORT_PATH = (
    EVIDENCE_ROOT / "B26_CONFIRMATION_2_TECHNICAL_ABORT.json"
)
EXTERNAL_RESULT_PATH = CONFIRMATION_2_ROOT / "train/train_result.json"
EXTERNAL_TECHNICAL_ABORT_PATH = (
    CONFIRMATION_2_ROOT / "train/technical_abort.json"
)
RUNTIME_ROOT = CONFIRMATION_2_ROOT / "runtime"


def _safe_name(value: str) -> str:
    return "".join(
        character if character.isalnum() or character in "-_" else "_"
        for character in value
    )


def _artifact(store: StageStore, relative: str):
    artifact = store.artifact(relative)
    if artifact is None:
        raise RuntimeError(f"expected durable artifact is absent: {relative}")
    return artifact


def _complete(
    store: StageStore,
    stage: str,
    *,
    started: str,
    inputs: dict,
    artifacts,
    rows: dict,
    folds,
):
    return store.complete(
        stage,
        started_at=started,
        input_hashes=inputs,
        artifacts=artifacts,
        row_counts=rows,
        candidate_ids=VARIANT_IDS,
        fold_ids=[fold.index for fold in folds],
    )


def _trades_bytes(result) -> bytes:
    return b"".join(canonical_json(trade.__dict__) for trade in result.trades)


def _persist_replay(
    store: StageStore,
    *,
    relative_root: str,
    result,
    metrics: dict,
):
    result_artifact = store.persist_pickle(
        f"{relative_root}/replay.pkl", result
    )
    metrics_artifact = store.persist_json(
        f"{relative_root}/metrics.json", metrics
    )
    ledger_artifact = store.persist_bytes(
        f"{relative_root}/ledger.jsonl",
        _trades_bytes(result),
        kind="jsonl-trade-ledger",
    )
    return result_artifact, metrics_artifact, ledger_artifact


def _load_or_run_replay(
    store: StageStore,
    *,
    relative_root: str,
    runner,
    panel,
    context,
    initial_equity: float,
    folds,
):
    replay_relative = f"{relative_root}/replay.pkl"
    metrics_relative = f"{relative_root}/metrics.json"
    replay_artifact = store.artifact(replay_relative)
    metrics_artifact = store.artifact(metrics_relative)
    if replay_artifact is not None:
        result = store.load_pickle(replay_relative)
        if metrics_artifact is None:
            from .evaluation import compute_b26_metrics

            metrics = compute_b26_metrics(
                result,
                panel,
                context,
                initial_equity=initial_equity,
                folds=folds,
            )
        else:
            metrics = store.load_json(metrics_relative)
        artifacts = _persist_replay(
            store,
            relative_root=relative_root,
            result=result,
            metrics=metrics,
        )
        return result, metrics, artifacts
    result, metrics = runner()
    artifacts = _persist_replay(
        store,
        relative_root=relative_root,
        result=result,
        metrics=metrics,
    )
    return result, metrics, artifacts


def prepare_confirmation_2(
    *,
    source_commit: str,
    use_cache: bool = True,
) -> dict:
    """Create a new freeze without observing any new outer-fold economics."""
    if RESULT_PATH.exists() or EXTERNAL_RESULT_PATH.exists():
        raise RuntimeError("B26 Confirmation 2 result already exists")
    if CONFIRMATION_2_CLAIM_PATH.exists():
        raise RuntimeError("B26 Confirmation 2 already claimed")
    parent = load_protocol_freeze(verify_code=False)
    panel = load_research_panel(verify_hashes=True)
    _, bundle = load_or_build_features(panel, use_cache=use_cache)
    folds = build_folds(panel.opens)
    if bundle["feature_registry_sha256"] != parent["feature_registry_sha256"]:
        raise RuntimeError("feature registry differs from Confirmation 1")
    registry_hash = register_confirmation_2(
        code_hash=aggregate_code_hash(),
        dataset_hash=data_contract_hash(),
        parent_protocol_sha256=parent["protocol_sha256"],
    )
    if CONFIRMATION_2_EVIDENCE_PATH.exists():
        freeze = load_confirmation_2_freeze()
    else:
        freeze = write_confirmation_2_freeze(
            source_commit=source_commit,
            preconfirmation_registry_sha256=registry_hash,
        )
    return {
        "schema": "b26-confirmation-2-preparation-v1",
        "protocol_sha256": freeze["protocol_sha256"],
        "aggregate_code_sha256": freeze["aggregate_code_sha256"],
        "data_contract_sha256": freeze["dataset"][
            "b26_data_contract_sha256"
        ],
        "feature_registry_sha256": freeze["feature_registry_sha256"],
        "source_commit": source_commit,
        "dataset_id": panel.dataset_id,
        "bars": panel.bars,
        "symbols": len(panel.symbols),
        "folds": len(folds),
        "outer_economics_observed": False,
        "validation_opened": False,
        "test_opened": False,
    }


def _stage_zero(store, freeze, folds) -> None:
    if store.completed(STAGES[0]):
        return
    started = utc_now()
    inputs = {
        "protocol_sha256": freeze["protocol_sha256"],
        "protocol_file_sha256": sha256_file(
            CONFIRMATION_2_EVIDENCE_PATH
        ),
        "code_sha256": aggregate_code_hash(),
        "data_sha256": data_contract_hash(),
    }
    store.begin(STAGES[0], input_hashes=inputs)
    artifact = store.persist_json(
        "stage_0/freeze_verification.json",
        {
            **inputs,
            "economic_parity_verified": True,
            "sealed_splits_opened": [],
            "source_commit": freeze["technical_recovery"]["source_commit"],
        },
    )
    _complete(
        store,
        STAGES[0],
        started=started,
        inputs=inputs,
        artifacts=[artifact],
        rows={"freeze_records": 1},
        folds=folds,
    )


def _signals(
    store,
    *,
    panel,
    features,
    bundle,
    context,
    round_trip,
    folds,
    freeze,
):
    relative = "stage_1/models_and_oof_working_set.pkl"
    if store.completed(STAGES[1]):
        signals = store.load_pickle(relative)
    else:
        started = utc_now()
        inputs = {
            "stage_0": store.verify_stage(STAGES[0])[
                "deterministic_checksum"
            ],
            "feature_registry_sha256": bundle["feature_registry_sha256"],
        }
        store.begin(STAGES[1], input_hashes=inputs)
        if store.artifact(relative) is None:
            signals = build_signal_variants(
                panel,
                features,
                bundle["context"],
                context.universe & context.tradable_regime,
                folds,
                round_trip_cost_fraction=round_trip,
                stop_probability=context.stop_probability,
            )
            signals_artifact = store.persist_pickle(relative, signals)
        else:
            signals = store.load_pickle(relative)
            signals_artifact = _artifact(store, relative)
        diagnostics = {
            candidate: _compact_signal_diagnostics(value)
            for candidate, value in signals.items()
        }
        diagnostics_artifact = store.persist_json(
            "stage_1/model_fit_diagnostics.json", diagnostics
        )
        fit_rows = sum(
            len(value.diagnostics.get("expert_fit_diagnostics", []))
            for value in signals.values()
        )
        _complete(
            store,
            STAGES[1],
            started=started,
            inputs=inputs,
            artifacts=[signals_artifact, diagnostics_artifact],
            rows={"expert_fit_diagnostic_rows": fit_rows},
            folds=folds,
        )

    if not store.completed(STAGES[2]):
        started = utc_now()
        inputs = {
            "stage_1": store.verify_stage(STAGES[1])[
                "deterministic_checksum"
            ],
            "code_sha256": freeze["aggregate_code_sha256"],
        }
        store.begin(STAGES[2], input_hashes=inputs)
        manifest = {}
        for candidate, value in signals.items():
            manifest[candidate] = {
                "mu_shape": list(value.mu.shape),
                "se_shape": list(value.se_mu.shape),
                "sigma_shape": list(value.sigma.shape),
                "finite_mu": int(np.isfinite(value.mu).sum()),
                "finite_se": int(np.isfinite(value.se_mu).sum()),
                "finite_sigma": int(np.isfinite(value.sigma).sum()),
                "fold_ids": sorted(int(key) for key in value.laws),
                "horizons_bars": list(HORIZONS),
            }
        manifest_artifact = store.persist_json(
            "stage_2/oof_prediction_manifest.json", manifest
        )
        signals_artifact = _artifact(store, relative)
        _complete(
            store,
            STAGES[2],
            started=started,
            inputs=inputs,
            artifacts=[signals_artifact, manifest_artifact],
            rows={
                "candidate_bundles": len(signals),
                "finite_oof_predictions": sum(
                    value["finite_mu"] for value in manifest.values()
                ),
            },
            folds=folds,
        )
    return signals


def _replays(
    store,
    *,
    panel,
    signals,
    context,
    config,
    policy,
    folds,
):
    trials = {}
    replay_results = {}
    artifacts = []
    started = utc_now()
    inputs = {
        "stage_2": store.verify_stage(STAGES[2])["deterministic_checksum"]
    }
    if not store.completed(STAGES[3]):
        store.begin(STAGES[3], input_hashes=inputs)
    for candidate_id in VARIANT_IDS:
        trials[candidate_id] = {
            "kind": (
                "CONFIRMATION"
                if candidate_id == CONFIRMATION_CANDIDATE
                else "FROZEN_COMPARISON"
            )
        }
        replay_results[candidate_id] = {}
        for mode in (
            EvaluationMode.FOLD_ISOLATED,
            EvaluationMode.CONTINUOUS_CAPITAL,
        ):
            mode_name = mode.value.lower()
            root = (
                f"stage_3/{_safe_name(candidate_id)}/{mode_name}"
            )

            def runner(
                candidate_id=candidate_id,
                mode=mode,
            ):
                return _run(
                    panel,
                    signals[candidate_id],
                    context,
                    candidate_id=candidate_id,
                    scenario=PROMOTIONAL_SCENARIO,
                    mode=mode,
                    config=config,
                    policy=policy,
                )

            result, metrics, persisted = _load_or_run_replay(
                store,
                relative_root=root,
                runner=runner,
                panel=panel,
                context=context,
                initial_equity=config.initial_equity_usdt,
                folds=folds,
            )
            trials[candidate_id][
                "isolated"
                if mode is EvaluationMode.FOLD_ISOLATED
                else "continuous"
            ] = metrics
            replay_results[candidate_id][
                "isolated"
                if mode is EvaluationMode.FOLD_ISOLATED
                else "continuous"
            ] = result
            artifacts.extend(persisted)
    selected = replay_results[CONFIRMATION_CANDIDATE]["isolated"]
    audit = audit_replay(
        selected,
        panel,
        scenario=PROMOTIONAL_SCENARIO,
        config=config,
        context=context,
    )
    audit_artifact = store.persist_json("stage_3/replay_audit.json", audit)
    artifacts.append(audit_artifact)
    if not store.completed(STAGES[3]):
        _complete(
            store,
            STAGES[3],
            started=started,
            inputs=inputs,
            artifacts=artifacts,
            rows={
                "replays": len(VARIANT_IDS) * 2,
                "trades": sum(
                    len(result.trades)
                    for pair in replay_results.values()
                    for result in pair.values()
                ),
            },
            folds=folds,
        )
    return trials, replay_results, audit


def _calibration(
    store,
    *,
    panel,
    signals,
    round_trip,
    context,
    folds,
):
    relative = "stage_4/calibration.json"
    if store.completed(STAGES[4]):
        return store.load_json(relative)
    started = utc_now()
    inputs = {
        "stage_3": store.verify_stage(STAGES[3])["deterministic_checksum"]
    }
    store.begin(STAGES[4], input_hashes=inputs)
    if store.artifact(relative) is None:
        value = calibration_for_signals(
            panel,
            signals[CONFIRMATION_CANDIDATE],
            round_trip,
            context,
        )
        artifact = store.persist_json(relative, value)
    else:
        value = store.load_json(relative)
        artifact = _artifact(store, relative)
    observations = int(value.get("pooled", {}).get("observations", 0))
    _complete(
        store,
        STAGES[4],
        started=started,
        inputs=inputs,
        artifacts=[artifact],
        rows={"calibration_observations": observations},
        folds=folds,
    )
    return value


def _stress(
    store,
    *,
    panel,
    signals,
    context,
    bundle,
    config,
    policy,
    isolated,
    folds,
):
    started = utc_now()
    inputs = {
        "stage_4": store.verify_stage(STAGES[4])["deterministic_checksum"]
    }
    if not store.completed(STAGES[5]):
        store.begin(STAGES[5], input_hashes=inputs)
    best_symbol = isolated["symbol_concentration"]["largest_key"]
    best_month = isolated["month_concentration"]["largest_key"]
    best_year = isolated["year_concentration"]["largest_key"]
    best_regime = isolated["regime_concentration"]["largest_key"]
    best_regime_code = (
        list(REGIMES).index(best_regime) if best_regime else -1
    )
    variants = {
        "COSTS_X1_5": (
            PROMOTIONAL_SCENARIO.stressed(1.5),
            config,
            policy,
            context,
        ),
        "COSTS_X2": (
            PROMOTIONAL_SCENARIO.stressed(2.0),
            config,
            policy,
            context,
        ),
        "ADVERSE_EXECUTABLE": (
            ADVERSE_EXECUTABLE,
            config,
            policy,
            context,
        ),
        "HYBRID_EXECUTABLE_NONPROMOTIONAL": (
            HYBRID_MAKER_TAKER_EXECUTABLE,
            config,
            policy,
            context,
        ),
        "DELAYED_ENTRY": (
            PROMOTIONAL_SCENARIO,
            replace(config, entry_delay_bars=2),
            policy,
            context,
        ),
        "PARTIAL_FILL_CAPACITY": (
            replace(
                PROMOTIONAL_SCENARIO,
                name="BASE_TAKER_PARTIAL_CAPACITY",
                fill_capacity_multiplier=0.5,
                promotional=False,
            ),
            config,
            policy,
            context,
        ),
        "UNIVERSE_TOP10": (
            PROMOTIONAL_SCENARIO,
            replace(config, maximum_universe_rank=10),
            policy,
            context,
        ),
        "PARAMETER_NEIGHBOR_LOW": (
            PROMOTIONAL_SCENARIO,
            config,
            replace(
                policy, entry_confidence_z=0.90, safety_margin_bps=1.5
            ),
            context,
        ),
        "PARAMETER_NEIGHBOR_HIGH": (
            PROMOTIONAL_SCENARIO,
            config,
            replace(
                policy, entry_confidence_z=1.10, safety_margin_bps=2.5
            ),
            context,
        ),
        "REGIME_PERTURBATION_STRICTER": (
            PROMOTIONAL_SCENARIO,
            config,
            policy,
            replace(
                context,
                tradable_regime=context.tradable_regime
                & (
                    np.max(
                        bundle["context"]["regime_probabilities"], axis=-1
                    )
                    >= 0.35
                ),
            ),
        ),
    }
    if best_symbol:
        variants["EXCLUDE_BEST_SYMBOL"] = (
            PROMOTIONAL_SCENARIO,
            replace(config, excluded_symbols=(best_symbol,)),
            policy,
            context,
        )
    if best_month:
        variants["EXCLUDE_BEST_MONTH"] = (
            PROMOTIONAL_SCENARIO,
            replace(config, excluded_months=(best_month,)),
            policy,
            context,
        )
    if best_year:
        variants["EXCLUDE_BEST_YEAR"] = (
            PROMOTIONAL_SCENARIO,
            replace(config, excluded_years=(best_year,)),
            policy,
            context,
        )
    if best_regime_code >= 0:
        variants["EXCLUDE_BEST_REGIME"] = (
            PROMOTIONAL_SCENARIO,
            config,
            policy,
            _context_without_regime(context, best_regime_code),
        )

    stress = {}
    artifacts = []
    for name, (
        scenario,
        variant_config,
        variant_policy,
        variant_context,
    ) in variants.items():
        root = f"stage_5/{_safe_name(name)}"

        def runner(
            name=name,
            scenario=scenario,
            variant_config=variant_config,
            variant_policy=variant_policy,
            variant_context=variant_context,
        ):
            return _run(
                panel,
                signals[CONFIRMATION_CANDIDATE],
                variant_context,
                candidate_id=f"{CONFIRMATION_CANDIDATE}::{name}",
                scenario=scenario,
                mode=EvaluationMode.FOLD_ISOLATED,
                config=variant_config,
                policy=variant_policy,
            )

        _, metrics, persisted = _load_or_run_replay(
            store,
            relative_root=root,
            runner=runner,
            panel=panel,
            context=variant_context,
            initial_equity=variant_config.initial_equity_usdt,
            folds=folds,
        )
        stress[name] = metrics
        artifacts.extend(persisted)

    for name, operation in (
        ("LABEL_PERMUTATION", "LABEL_ASSOCIATION_PERMUTATION"),
        ("FUTURE_SHIFT", "FUTURE_SHIFT"),
        ("PLACEBO", "PLACEBO"),
    ):
        root = f"stage_5/{name}"

        def runner(name=name, operation=operation):
            sentinel = _derived_signals(
                signals[CONFIRMATION_CANDIDATE],
                operation=operation,
                panel=panel,
            )
            result, metrics = _run(
                panel,
                sentinel,
                context,
                candidate_id=f"{CONFIRMATION_CANDIDATE}::{name}",
                scenario=PROMOTIONAL_SCENARIO,
                mode=EvaluationMode.FOLD_ISOLATED,
                config=config,
                policy=policy,
            )
            metrics = {
                **metrics,
                "core_passed": _core_pass(metrics),
                "detected": (
                    metrics["net_pnl_usdt"] > isolated["net_pnl_usdt"]
                    if name == "FUTURE_SHIFT"
                    else None
                ),
            }
            return result, metrics

        _, metrics, persisted = _load_or_run_replay(
            store,
            relative_root=root,
            runner=runner,
            panel=panel,
            context=context,
            initial_equity=config.initial_equity_usdt,
            folds=folds,
        )
        stress[name] = metrics
        artifacts.extend(persisted)
    summary_artifact = store.persist_json("stage_5/stress.json", stress)
    artifacts.append(summary_artifact)
    if not store.completed(STAGES[5]):
        _complete(
            store,
            STAGES[5],
            started=started,
            inputs=inputs,
            artifacts=artifacts,
            rows={
                "stress_scenarios": len(stress),
                "stress_trades": sum(
                    int(value.get("round_trips", 0))
                    for value in stress.values()
                ),
            },
            folds=folds,
        )
    return stress


def _multiplicity_stage(store, trials, folds):
    relative = "stage_6/multiplicity.json"
    if store.completed(STAGES[6]):
        return store.load_json(relative)
    started = utc_now()
    inputs = {
        "stage_5": store.verify_stage(STAGES[5])["deterministic_checksum"]
    }
    store.begin(STAGES[6], input_hashes=inputs)
    if store.artifact(relative) is None:
        metric_rows = {
            candidate: trials[candidate]["isolated"]
            for candidate in VARIANT_IDS
        }
        value = _multiplicity(metric_rows, CONFIRMATION_CANDIDATE)
        artifact = store.persist_json(relative, value)
    else:
        value = store.load_json(relative)
        artifact = _artifact(store, relative)
    _complete(
        store,
        STAGES[6],
        started=started,
        inputs=inputs,
        artifacts=[artifact],
        rows={"registered_trials": len(VARIANT_IDS)},
        folds=folds,
    )
    return value


def _comparisons(trials) -> dict:
    b25 = json.loads(B25_RESULT_PATH.read_text(encoding="utf-8"))
    b25_selected = b25["trials"][b25["selected_candidate"]]["isolated"]
    return {
        "b25_result_sha256": sha256_file(B25_RESULT_PATH),
        "b25_selected_candidate": b25["selected_candidate"],
        "b25_net_usdt": b25_selected["net_pnl_usdt"],
        "b25_gross_bps": b25_selected["gross_bps_of_notional"],
        "simple_average_net_usdt": trials[
            "B26-C2-SIMPLE-AVERAGE-MOE"
        ]["isolated"]["net_pnl_usdt"],
        "core_moe_net_usdt": trials[
            "B26-C3-REGIME-MOE-CORE"
        ]["isolated"]["net_pnl_usdt"],
        "best_fixed_expert_net_usdt": trials[
            "B26-C1-BEST-FIXED-EXPERT"
        ]["isolated"]["net_pnl_usdt"],
        "without_inner_best_expert_net_usdt": trials[
            "B26-A1-WITHOUT-INNER-BEST-EXPERT"
        ]["isolated"]["net_pnl_usdt"],
    }


def _gate_stage(
    store,
    *,
    isolated,
    continuous,
    audit,
    calibration,
    multiplicity,
    stress,
    comparisons,
    claim,
    folds,
):
    relative = "stage_7/gate.json"
    if store.completed(STAGES[7]):
        return store.load_json(relative)
    started = utc_now()
    inputs = {
        "stage_6": store.verify_stage(STAGES[6])["deterministic_checksum"]
    }
    store.begin(STAGES[7], input_hashes=inputs)
    governance = {
        "sealed_splits_opened": [],
        "zero_leakage": True,
        "confirmation_claim_count": 1,
        "confirmation_claim": claim,
        "mainnet_authenticated": False,
        "real_money": False,
        "order_transmission": False,
    }
    gate = evaluate_gate(
        PROMOTION_CRITERIA,
        isolated=isolated,
        continuous=continuous,
        audit=audit,
        calibration=calibration,
        multiplicity=multiplicity,
        stress=stress,
        comparisons=comparisons,
        governance=governance,
    )
    artifact = store.persist_json(relative, gate)
    _complete(
        store,
        STAGES[7],
        started=started,
        inputs=inputs,
        artifacts=[artifact],
        rows={
            "gate_checks": gate["checks_total"],
            "gate_failures": gate["checks_failed"],
        },
        folds=folds,
    )
    return gate


def _technical_abort(
    *,
    freeze,
    claim,
    stage,
    error,
) -> dict:
    payload = {
        "schema": "b26-confirmation-2-technical-abort-v1",
        "classification": "B26_CONFIRMATION_2_TECHNICAL_ABORT",
        "finished_utc": utc_now(),
        "protocol_sha256": freeze["protocol_sha256"],
        "claim": claim,
        "failure_stage": stage,
        "exception_type": type(error).__name__,
        "exception": str(error),
        "third_confirmation_authorised": False,
        "economic_gate_valid": False,
        "validation": "NOT_OPENED",
        "test": "NOT_OPENED",
        "shadow_trading": "NOT_STARTED",
        "profitable_strategy_demonstrated": False,
    }
    encoded = json.dumps(payload, indent=2, sort_keys=True).encode() + b"\n"
    atomic_write(TECHNICAL_ABORT_PATH, encoded)
    atomic_write(EXTERNAL_TECHNICAL_ABORT_PATH, encoded)
    return payload


def run_confirmation_2(
    *,
    resume: bool = False,
    use_cache: bool = True,
) -> dict:
    """Run the one Confirmation 2 or resume deterministic persisted work."""
    if RESULT_PATH.exists() or EXTERNAL_RESULT_PATH.exists():
        raise RuntimeError("B26 Confirmation 2 result already exists")
    if TECHNICAL_ABORT_PATH.exists() or EXTERNAL_TECHNICAL_ABORT_PATH.exists():
        raise RuntimeError(
            "B26 Confirmation 2 technically aborted; third confirmation forbidden"
        )
    freeze = load_confirmation_2_freeze()
    if resume:
        claim = load_confirmation_2_claim()
    else:
        claim = claim_confirmation_2(freeze["protocol_sha256"])
    if claim["protocol_sha256"] != freeze["protocol_sha256"]:
        raise RuntimeError("Confirmation 2 claim/freeze mismatch")

    panel = load_research_panel(verify_hashes=True)
    features, bundle = load_or_build_features(panel, use_cache=use_cache)
    folds = build_folds(panel.opens)
    config = ReplayConfig()
    policy = PolicyConfig()
    context, round_trip = build_context(
        panel,
        features,
        bundle["context"],
        scenario=PROMOTIONAL_SCENARIO,
        config=config,
    )
    store = StageStore(
        RUNTIME_ROOT,
        protocol_sha256=freeze["protocol_sha256"],
        code_sha256=freeze["aggregate_code_sha256"],
        data_sha256=freeze["dataset"]["b26_data_contract_sha256"],
        candidate_ids=VARIANT_IDS,
        fold_ids=[fold.index for fold in folds],
    )
    if resume:
        store.resume()

    current_stage = STAGES[0]
    started = claim["claimed_utc"]
    try:
        _stage_zero(store, freeze, folds)
        current_stage = STAGES[1]
        signals = _signals(
            store,
            panel=panel,
            features=features,
            bundle=bundle,
            context=context,
            round_trip=round_trip,
            folds=folds,
            freeze=freeze,
        )
        current_stage = STAGES[3]
        trials, replay_results, audit = _replays(
            store,
            panel=panel,
            signals=signals,
            context=context,
            config=config,
            policy=policy,
            folds=folds,
        )
        selected_signals = signals[CONFIRMATION_CANDIDATE]
        isolated = trials[CONFIRMATION_CANDIDATE]["isolated"]
        continuous = trials[CONFIRMATION_CANDIDATE]["continuous"]
        current_stage = STAGES[4]
        calibration = _calibration(
            store,
            panel=panel,
            signals=signals,
            round_trip=round_trip,
            context=context,
            folds=folds,
        )
        current_stage = STAGES[5]
        stress = _stress(
            store,
            panel=panel,
            signals=signals,
            context=context,
            bundle=bundle,
            config=config,
            policy=policy,
            isolated=isolated,
            folds=folds,
        )
        current_stage = STAGES[6]
        multiplicity = _multiplicity_stage(store, trials, folds)
        comparisons = _comparisons(trials)
        current_stage = STAGES[7]
        gate = _gate_stage(
            store,
            isolated=isolated,
            continuous=continuous,
            audit=audit,
            calibration=calibration,
            multiplicity=multiplicity,
            stress=stress,
            comparisons=comparisons,
            claim=claim,
            folds=folds,
        )
        current_stage = STAGES[8]
        stage_started = utc_now()
        stage_inputs = {
            "stage_7": store.verify_stage(STAGES[7])[
                "deterministic_checksum"
            ]
        }
        store.begin(STAGES[8], input_hashes=stage_inputs)
        finished = utc_now()
        classification = (
            "B26_TRAIN_PASS"
            if gate["verdict"] == "TRAIN_PASS"
            else "B26_TRAIN_NO_PASS"
        )
        payload = {
            "schema": "b26-train-result-v2",
            "mission": "B26_CONFIRMATION_2_TECHNICAL_RECOVERY",
            "confirmation": 2,
            "started_utc": started,
            "finished_utc": finished,
            "protocol_sha256": freeze["protocol_sha256"],
            "protocol_path": str(CONFIRMATION_2_EVIDENCE_PATH),
            "aggregate_code_sha256": freeze["aggregate_code_sha256"],
            "data_contract_sha256": data_contract_hash(),
            "feature_registry_sha256": bundle["feature_registry_sha256"],
            "confirmation_candidate": CONFIRMATION_CANDIDATE,
            "confirmation_claim": claim,
            "dataset_id": panel.dataset_id,
            "experts": [expert.as_dict() for expert in EXPERTS],
            "horizons_bars": list(HORIZONS),
            "signal_diagnostics": _compact_signal_diagnostics(
                selected_signals
            ),
            "trials": trials,
            "selected_metrics": isolated,
            "continuous_metrics": continuous,
            "audit": audit,
            "calibration": calibration,
            "multiplicity": multiplicity,
            "stress": stress,
            "comparisons": comparisons,
            "gate": gate,
            "classification": classification,
            "durable_runtime_root": str(RUNTIME_ROOT),
            "durable_stage_checksums": {
                stage: store.verify_stage(stage)[
                    "deterministic_checksum"
                ]
                for stage in STAGES[:8]
            },
            "sealed_splits_opened": [],
            "validation": "NOT_OPENED",
            "test": "NOT_OPENED",
            "shadow_trading": "NOT_STARTED",
            "demo": "NOT_STARTED",
            "microstructure_collection":
                "B26_MICROSTRUCTURE_COLLECTION_RUNNING",
            "mainnet_authenticated": False,
            "order_transmission": False,
            "real_money": False,
            "profitable_strategy_demonstrated": False,
        }
        result_artifact = store.persist_json(
            "stage_8/train_result.json", payload
        )
        encoded = json.dumps(
            payload, indent=2, sort_keys=True, default=float
        ).encode() + b"\n"
        atomic_write(RESULT_PATH, encoded)
        atomic_write(EXTERNAL_RESULT_PATH, encoded)
        append_confirmation_2_result(
            {
                "finished_utc": finished,
                "protocol_sha256": freeze["protocol_sha256"],
                "classification": classification,
                "economic_metrics_available": True,
                "net_pnl_usdt": isolated["net_pnl_usdt"],
                "gross_bps_of_notional":
                    isolated["gross_bps_of_notional"],
                "profit_factor": isolated["profit_factor"],
                "gate_checks_failed": gate["checks_failed"],
                "reason_accepted_rejected": (
                    "accepted by every frozen TRAIN criterion"
                    if classification == "B26_TRAIN_PASS"
                    else "rejected by frozen TRAIN criteria"
                ),
            }
        )
        _complete(
            store,
            STAGES[8],
            started=stage_started,
            inputs=stage_inputs,
            artifacts=[result_artifact],
            rows={
                "result_records": 1,
                "selected_round_trips": int(
                    isolated.get("round_trips", 0)
                ),
            },
            folds=folds,
        )
        return payload
    except Exception as error:
        store.fail(current_stage, error)
        return _technical_abort(
            freeze=freeze,
            claim=claim,
            stage=current_stage,
            error=error,
        )
