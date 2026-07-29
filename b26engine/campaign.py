"""Exactly-once B26 TRAIN confirmation and frozen comparison campaign."""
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
from b25engine.folds import build_folds, decision_indices
from b25engine.metrics import daily_matrix, monthly_matrix
from b25engine.policy import PolicyConfig
from b25engine.replay import (
    EvaluationMode,
    MarketContext,
    ReplayConfig,
    SignalBundle,
)
from b25engine.stats import (
    B25StatsError,
    block_bootstrap_interval,
    cscv_pbo,
    deflated_sharpe_ratio,
    reality_check,
)

from .evaluation import calibration_for_signals, compute_b26_metrics
from .gate import evaluate_gate
from .governance import (
    append_confirmation_result,
    claim_confirmation,
    register_preconfirmation,
)
from .model import (
    CONFIRMATION_CANDIDATE,
    EXPERTS,
    HORIZONS,
    VARIANT_IDS,
    build_signal_variants,
)
from .paths import B26_RESEARCH_ROOT
from .pipeline import build_context, load_or_build_features
from .protocol import (
    FREEZE_EVIDENCE_PATH,
    PROMOTION_CRITERIA,
    REPO_ROOT,
    aggregate_code_hash,
    data_contract_hash,
    load_protocol_freeze,
    write_protocol_freeze,
)
from .regime import REGIMES
# B26 owns its terminal replay semantics; B25's module stays frozen.
from .replay import run_replay
from .stats import spa_test

EVIDENCE_ROOT = REPO_ROOT / "docs/gates/b26/evidence"
RESULT_PATH = EVIDENCE_ROOT / "B26_TRAIN_RESULT.json"
EXTERNAL_RESULT_PATH = B26_RESEARCH_ROOT / "train/train_result.json"
B25_RESULT_PATH = REPO_ROOT / "docs/gates/b25/evidence/B25_TRAIN_RESULT.json"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _core_pass(metrics: dict) -> bool:
    return bool(
        metrics["net_pnl_usdt"] > 0.0
        and metrics["profit_factor"] >= PROMOTION_CRITERIA["profit_factor_minimum"]
        and metrics["positive_fold_share"]
        >= PROMOTION_CRITERIA["positive_fold_share_minimum"]
        and metrics["median_fold_net_usdt"] > 0.0
    )


def _run(
    panel,
    signals,
    context,
    *,
    candidate_id: str,
    scenario,
    mode: EvaluationMode,
    config: ReplayConfig,
    policy: PolicyConfig,
):
    result = run_replay(
        panel,
        signals,
        context,
        candidate_id=candidate_id,
        scenario=scenario,
        mode=mode,
        config=config,
        policy=policy,
    )
    metrics = compute_b26_metrics(
        result,
        panel,
        context,
        initial_equity=config.initial_equity_usdt,
        folds=signals.folds,
    )
    return result, metrics


def _derived_signals(
    source: SignalBundle,
    *,
    operation: str,
    panel,
) -> SignalBundle:
    mu = source.mu.copy()
    se = source.se_mu.copy()
    sigma = source.sigma.copy()
    if operation == "FUTURE_SHIFT":
        moved = np.full_like(mu, np.nan)
        moved[:-4] = mu[4:]
        mu = moved
        moved = np.full_like(se, np.nan)
        moved[:-4] = se[4:]
        se = moved
        moved = np.full_like(sigma, np.nan)
        moved[:-4] = sigma[4:]
        sigma = moved
    elif operation == "LABEL_ASSOCIATION_PERMUTATION":
        generator = np.random.default_rng(20260728)
        for fold in source.folds:
            rows = decision_indices(
                panel.opens, fold.evaluation_start, fold.evaluation_end
            )
            order = rows.copy()
            generator.shuffle(order)
            mu[rows] = source.mu[order]
            se[rows] = source.se_mu[order]
            sigma[rows] = source.sigma[order]
    elif operation == "PLACEBO":
        mu[np.isfinite(mu)] = 0.0
    else:
        raise ValueError(operation)
    return SignalBundle(
        mu=mu,
        se_mu=se,
        sigma=sigma,
        horizon_bars=source.horizon_bars,
        laws=source.laws,
        folds=source.folds,
        diagnostics={"derived_sentinel": operation},
    )


def _context_without_regime(
    context: MarketContext, regime_code: int
) -> MarketContext:
    tradable = context.tradable_regime.copy()
    tradable[context.regime_codes == regime_code] = False
    return replace(context, tradable_regime=tradable)


def _compact_signal_diagnostics(signals: SignalBundle) -> dict:
    diagnostic = signals.diagnostics
    fits = diagnostic.get("expert_fit_diagnostics", [])
    counts: dict[str, dict[str, int]] = {}
    for row in fits:
        expert = row["expert"]
        status = row["status"]
        counts.setdefault(expert, {})
        counts[expert][status] = counts[expert].get(status, 0) + 1
    folds = []
    for row in diagnostic.get("folds", []):
        folds.append(
            {
                "fold": row["fold"],
                "inner_best_expert": row["router"]["inner_best_expert"],
                "distribution": row["distribution"],
            }
        )
    return {
        "candidate_id": diagnostic["candidate_id"],
        "confirmation_candidate": diagnostic["confirmation_candidate"],
        "all_horizons_jointly_modelled": diagnostic[
            "all_horizons_jointly_modelled"
        ],
        "hard_cap_bars": diagnostic["hard_cap_bars"],
        "expert_fit_status_counts": counts,
        "folds": folds,
    }


def _multiplicity(metric_rows: dict[str, dict], selected_id: str) -> dict:
    output: dict = {}
    monthly, monthly_names = monthly_matrix(metric_rows)
    try:
        value = cscv_pbo(monthly, slices=8)
        output["cscv"] = {
            "method": value.method,
            "probability_of_backtest_overfitting":
                value.probability_of_backtest_overfitting,
            "combinations": value.combinations,
            "slices": value.slices,
            "trials": value.trials,
            "median_logit": value.median_logit,
            "performance_degradation_slope": value.performance_degradation_slope,
            "trial_order": monthly_names,
        }
        output["cscv_pbo"] = value.probability_of_backtest_overfitting
    except B25StatsError as error:
        output["cscv"] = {"error": str(error)}
        output["cscv_pbo"] = float("nan")
    daily, names = daily_matrix(metric_rows)
    try:
        value = reality_check(daily, block=20, resamples=2_000)
        output["reality_check"] = value
        output["reality_check_p_value"] = value["p_value"]
    except B25StatsError as error:
        output["reality_check"] = {"error": str(error)}
        output["reality_check_p_value"] = float("nan")
    try:
        value = spa_test(daily, block=20, resamples=2_000)
        output["spa"] = value
        output["spa_p_value"] = value["p_value"]
    except B25StatsError as error:
        output["spa"] = {"error": str(error)}
        output["spa_p_value"] = float("nan")
    try:
        column = names.index(selected_id)
        daily_return = daily[:, column] / ReplayConfig().initial_equity_usdt
        sharpes = []
        for index in range(daily.shape[1]):
            values = daily[:, index] / ReplayConfig().initial_equity_usdt
            scale = float(np.std(values, ddof=1))
            sharpes.append(float(np.mean(values) / scale) if scale > 0.0 else 0.0)
        value = deflated_sharpe_ratio(
            daily_return, trial_sharpes=np.asarray(sharpes)
        )
        output["deflated_sharpe"] = {
            "observed_sharpe": value.observed_sharpe,
            "expected_maximum_sharpe": value.expected_maximum_sharpe,
            "deflated_sharpe_ratio": value.deflated_sharpe_ratio,
            "trials": value.trials,
            "observations": value.observations,
            "skewness": value.skewness,
            "kurtosis": value.kurtosis,
        }
        output["deflated_sharpe_ratio"] = value.deflated_sharpe_ratio
        output["temporal_block_bootstrap"] = block_bootstrap_interval(
            daily[:, column], block=20, resamples=2_000
        )
    except (B25StatsError, ValueError) as error:
        output["deflated_sharpe"] = {"error": str(error)}
        output["deflated_sharpe_ratio"] = float("nan")
    return output


def prepare_confirmation(*, use_cache: bool = True) -> dict:
    """Build causal inputs and freeze the protocol; do not inspect outer economics."""
    if RESULT_PATH.exists() or EXTERNAL_RESULT_PATH.exists():
        raise RuntimeError("B26 result already exists")
    panel = load_research_panel(verify_hashes=True)
    features, bundle = load_or_build_features(panel, use_cache=use_cache)
    folds = build_folds(panel.opens)
    registry_hash = bundle["feature_registry_sha256"]
    if FREEZE_EVIDENCE_PATH.is_file():
        freeze = load_protocol_freeze(verify_code=True)
        if freeze["feature_registry_sha256"] != registry_hash:
            raise RuntimeError("feature registry changed after B26 freeze")
        return {
            "protocol_sha256": freeze["protocol_sha256"],
            "dataset_id": panel.dataset_id,
            "feature_registry_sha256": registry_hash,
            "bars": panel.bars,
            "symbols": len(panel.symbols),
            "folds": len(folds),
            "outer_economics_observed": False,
        }
    code_hash = aggregate_code_hash()
    dataset_hash = data_contract_hash()
    registry = register_preconfirmation(
        code_hash=code_hash, dataset_hash=dataset_hash
    )
    freeze = write_protocol_freeze(
        panel,
        feature_registry_sha256=registry_hash,
        folds=folds,
        preconfirmation_registry_sha256=registry,
    )
    return {
        "protocol_sha256": freeze["protocol_sha256"],
        "dataset_id": panel.dataset_id,
        "feature_registry_sha256": registry_hash,
        "bars": panel.bars,
        "symbols": len(panel.symbols),
        "folds": len(folds),
        "outer_economics_observed": False,
    }


def run_train_confirmation(*, use_cache: bool = True) -> dict:
    if RESULT_PATH.exists() or EXTERNAL_RESULT_PATH.exists():
        raise RuntimeError("B26 TRAIN result exists; refusing a second run")
    started = _now()
    prepared = prepare_confirmation(use_cache=use_cache)
    claim = claim_confirmation(prepared["protocol_sha256"])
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
    print("[B26] fitting nested OOF experts and routers", flush=True)
    signals = build_signal_variants(
        panel,
        features,
        bundle["context"],
        context.universe & context.tradable_regime,
        folds,
        round_trip_cost_fraction=round_trip,
        stop_probability=context.stop_probability,
    )

    trials = {}
    replay_results = {}
    for candidate_id in VARIANT_IDS:
        print(f"[B26] replay {candidate_id}", flush=True)
        isolated_result, isolated = _run(
            panel,
            signals[candidate_id],
            context,
            candidate_id=candidate_id,
            scenario=PROMOTIONAL_SCENARIO,
            mode=EvaluationMode.FOLD_ISOLATED,
            config=config,
            policy=policy,
        )
        continuous_result, continuous = _run(
            panel,
            signals[candidate_id],
            context,
            candidate_id=candidate_id,
            scenario=PROMOTIONAL_SCENARIO,
            mode=EvaluationMode.CONTINUOUS_CAPITAL,
            config=config,
            policy=policy,
        )
        trials[candidate_id] = {
            "kind": "CONFIRMATION"
            if candidate_id == CONFIRMATION_CANDIDATE
            else "FROZEN_COMPARISON",
            "isolated": isolated,
            "continuous": continuous,
        }
        replay_results[candidate_id] = {
            "isolated": isolated_result,
            "continuous": continuous_result,
        }

    selected_signals = signals[CONFIRMATION_CANDIDATE]
    selected_result = replay_results[CONFIRMATION_CANDIDATE]["isolated"]
    isolated = trials[CONFIRMATION_CANDIDATE]["isolated"]
    continuous = trials[CONFIRMATION_CANDIDATE]["continuous"]
    audit = audit_replay(
        selected_result,
        panel,
        scenario=PROMOTIONAL_SCENARIO,
        config=config,
        context=context,
    )
    calibration = calibration_for_signals(
        panel, selected_signals, round_trip, context
    )

    best_symbol = isolated["symbol_concentration"]["largest_key"]
    best_month = isolated["month_concentration"]["largest_key"]
    best_year = isolated["year_concentration"]["largest_key"]
    best_regime = isolated["regime_concentration"]["largest_key"]
    best_regime_code = (
        list(REGIMES).index(best_regime)
        if best_regime
        else -1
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
        "ADVERSE_EXECUTABLE": (ADVERSE_EXECUTABLE, config, policy, context),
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
            replace(policy, entry_confidence_z=0.90, safety_margin_bps=1.5),
            context,
        ),
        "PARAMETER_NEIGHBOR_HIGH": (
            PROMOTIONAL_SCENARIO,
            config,
            replace(policy, entry_confidence_z=1.10, safety_margin_bps=2.5),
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
                    np.max(bundle["context"]["regime_probabilities"], axis=-1)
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
    for name, (scenario, variant_config, variant_policy, variant_context) in variants.items():
        print(f"[B26] stress {name}", flush=True)
        _, metrics = _run(
            panel,
            selected_signals,
            variant_context,
            candidate_id=f"{CONFIRMATION_CANDIDATE}::{name}",
            scenario=scenario,
            mode=EvaluationMode.FOLD_ISOLATED,
            config=variant_config,
            policy=variant_policy,
        )
        stress[name] = metrics

    for name, operation in (
        ("LABEL_PERMUTATION", "LABEL_ASSOCIATION_PERMUTATION"),
        ("FUTURE_SHIFT", "FUTURE_SHIFT"),
        ("PLACEBO", "PLACEBO"),
    ):
        sentinel = _derived_signals(
            selected_signals, operation=operation, panel=panel
        )
        _, metrics = _run(
            panel,
            sentinel,
            context,
            candidate_id=f"{CONFIRMATION_CANDIDATE}::{name}",
            scenario=PROMOTIONAL_SCENARIO,
            mode=EvaluationMode.FOLD_ISOLATED,
            config=config,
            policy=policy,
        )
        stress[name] = {
            **metrics,
            "core_passed": _core_pass(metrics),
            "detected": metrics["net_pnl_usdt"] > isolated["net_pnl_usdt"]
            if name == "FUTURE_SHIFT"
            else None,
        }

    metric_rows = {
        candidate: trials[candidate]["isolated"] for candidate in VARIANT_IDS
    }
    multiplicity = _multiplicity(metric_rows, CONFIRMATION_CANDIDATE)
    b25 = json.loads(B25_RESULT_PATH.read_text(encoding="utf-8"))
    b25_selected = b25["trials"][b25["selected_candidate"]]["isolated"]
    comparisons = {
        "b25_result_sha256": sha256_file(B25_RESULT_PATH),
        "b25_selected_candidate": b25["selected_candidate"],
        "b25_net_usdt": b25_selected["net_pnl_usdt"],
        "b25_gross_bps": b25_selected["gross_bps_of_notional"],
        "simple_average_net_usdt":
            trials["B26-C2-SIMPLE-AVERAGE-MOE"]["isolated"]["net_pnl_usdt"],
        "core_moe_net_usdt":
            trials["B26-C3-REGIME-MOE-CORE"]["isolated"]["net_pnl_usdt"],
        "best_fixed_expert_net_usdt":
            trials["B26-C1-BEST-FIXED-EXPERT"]["isolated"]["net_pnl_usdt"],
        "without_inner_best_expert_net_usdt":
            trials["B26-A1-WITHOUT-INNER-BEST-EXPERT"]["isolated"]["net_pnl_usdt"],
    }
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
    payload = {
        "schema": "b26-train-result-v1",
        "mission": "B26-ORTHOGONAL-REGIME-MOE-INTRADAY-ALPHA",
        "started_utc": started,
        "finished_utc": _now(),
        "protocol_sha256": prepared["protocol_sha256"],
        "protocol_path": str(FREEZE_EVIDENCE_PATH),
        "confirmation_candidate": CONFIRMATION_CANDIDATE,
        "confirmation_claim": claim,
        "dataset_id": panel.dataset_id,
        "data_contract_sha256": data_contract_hash(),
        "feature_registry_sha256": bundle["feature_registry_sha256"],
        "experts": [expert.as_dict() for expert in EXPERTS],
        "horizons_bars": list(HORIZONS),
        "signal_diagnostics": _compact_signal_diagnostics(selected_signals),
        "trials": trials,
        "selected_metrics": isolated,
        "continuous_metrics": continuous,
        "audit": audit,
        "calibration": calibration,
        "multiplicity": multiplicity,
        "stress": stress,
        "comparisons": comparisons,
        "portfolio_optimizer": {
            "challenger": "robust mean-CVaR exact enumeration",
            "promoted": False,
            "reason": "no integrated inner-OOF economic improvement over the "
            "inherited greedy replay was demonstrated; greedy remains binding",
        },
        "execution_promotion": {
            "scenario": PROMOTIONAL_SCENARIO.name,
            "hybrid_promoted": False,
            "reason": "insufficient multiyear queue/fill history",
        },
        "gate": gate,
        "classification": gate["verdict"],
        "sealed_splits_opened": [],
        "validation": "NOT_OPENED",
        "test": "NOT_OPENED",
        "shadow_trading": "NOT_STARTED",
        "demo": "NOT_STARTED",
        "microstructure_collection": "RUNNING_SEPARATE_PUBLIC_DATA_ONLY",
        "mainnet_authenticated": False,
        "real_money": False,
        "profitable_strategy_demonstrated": False,
    }
    EVIDENCE_ROOT.mkdir(parents=True, exist_ok=True)
    EXTERNAL_RESULT_PATH.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(
        payload, indent=2, sort_keys=True, default=float
    ) + "\n"
    RESULT_PATH.write_text(encoded, encoding="utf-8")
    EXTERNAL_RESULT_PATH.write_text(encoded, encoding="utf-8")
    append_confirmation_result(
        {
            "protocol_sha256": prepared["protocol_sha256"],
            "classification": gate["verdict"],
            "net_pnl_usdt": isolated["net_pnl_usdt"],
            "gross_bps_of_notional": isolated["gross_bps_of_notional"],
            "profit_factor": isolated["profit_factor"],
            "reason_accepted_rejected": (
                "accepted by every frozen TRAIN criterion"
                if gate["verdict"] == "TRAIN_PASS"
                else f"rejected: {gate['checks_failed']} frozen criteria failed"
            ),
        }
    )
    print(
        f"[B26] {gate['verdict']} failed={gate['checks_failed']} "
        f"net={isolated['net_pnl_usdt']:.2f}",
        flush=True,
    )
    return payload
