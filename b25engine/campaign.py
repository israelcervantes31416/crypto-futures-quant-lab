"""B25 TRAIN campaign: run every registered trial once, then judge against the freeze.

Order matters and is enforced: the protocol (with its numeric thresholds) is frozen
and written to disk *before* the first candidate is executed, and the gate reads its
thresholds back out of that file.
"""
from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timezone

import numpy as np

from .audit import audit_replay
from .calibration import (
    brier_score,
    calibration_report,
    coverage,
    expected_calibration_error,
    log_score,
    pinball_loss,
    reliability_table,
)
from .costs import (
    ADVERSE_EXECUTABLE,
    HYBRID_MAKER_TAKER_EXECUTABLE,
    PROMOTIONAL_SCENARIO,
)
from .data import load_research_panel
from .distribution import PredictiveDistribution
from .features import feature_registry_sha256
from .folds import build_folds, decision_indices, fold_contract
from .gate import evaluate_gate
from .metrics import compute_metrics, daily_matrix, monthly_matrix
from .model import Candidate, build_signals, forward_open_return
from .paths import B25_RESEARCH_ROOT
from .pipeline import build_context, load_or_build_features
from .policy import PolicyConfig
from .protocol import (
    ABLATIONS,
    CANDIDATES,
    FREEZE_EVIDENCE_PATH,
    REPO_ROOT,
    load_protocol_freeze,
    protocol_payload,
    write_protocol_freeze,
)
from .replay import EvaluationMode, ReplayConfig, run_replay
from .stats import (
    B25StatsError,
    block_bootstrap_interval,
    cscv_pbo,
    deflated_sharpe_ratio,
    reality_check,
)

RESULTS_ROOT = B25_RESEARCH_ROOT / "train"
EVIDENCE_ROOT = REPO_ROOT / "docs/gates/b25/evidence"
TRIAL_REGISTRY_PATH = EVIDENCE_ROOT / "B25_TRIAL_REGISTRY.jsonl"
RESULT_PATH = EVIDENCE_ROOT / "B25_TRAIN_RESULT.json"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def shift_features_into_the_future(
    features: dict[str, np.ndarray], names: tuple[str, ...]
) -> dict[str, np.ndarray]:
    """``features[t] <- features[t+1]`` for the model's own inputs only.

    Deliberate leakage.  Only the arrays the candidate actually consumes are
    shifted, which is both the precise definition of the probe and 1.4 GB of arrays
    not copied: shifting the whole registry would also move features the model never
    reads, so a null result would be ambiguous.
    """
    shifted = dict(features)
    for name in names:
        value = features[name]
        moved = np.full_like(value, np.nan)
        moved[:-1] = value[1:]
        shifted[name] = moved
    return shifted


def _distribution_for_fold(signals, fold, panel, rows, columns):
    horizon = int(signals.horizon_bars[fold.index])
    # The last decision bars of TRAIN have no observable outcome: their execution
    # bar plus the horizon falls past the end of the panel.  They are excluded from
    # the calibration score rather than padded, because inventing an outcome for
    # them is exactly the kind of silent fallback this engine forbids.
    rows = rows[rows + 1 + horizon < panel.bars]
    mu = signals.mu[rows].reshape(-1).astype(np.float64)
    se_mu = signals.se_mu[rows].reshape(-1).astype(np.float64)
    sigma = signals.sigma[rows].reshape(-1).astype(np.float64)
    forward = forward_open_return(panel.field("open").astype(np.float64), horizon)
    outcome = forward[rows + 1].reshape(-1)
    usable = np.isfinite(mu) & np.isfinite(se_mu) & np.isfinite(sigma) & np.isfinite(outcome)
    distribution = PredictiveDistribution(
        mu=mu[usable],
        sigma=sigma[usable],
        se_mu=se_mu[usable],
        law=signals.laws[fold.index],
    )
    return distribution, outcome[usable], usable, rows


QUANTILE_LEVELS = (0.05, 0.25, 0.50, 0.75, 0.95)

#: The arrays scale_design() reads, which the future-shift sentinel must also move.
SCALE_DESIGN_NAMES = (
    "log_rv_daily",
    "log_rv_weekly",
    "log_rv_monthly",
    "ewma_vol_24h",
)


def calibration_for_candidate(panel, signals, round_trip, folds) -> dict:
    """Per-fold calibration, pooled on *predictions* rather than on one law.

    Each fold has its own conformal law, so concatenating mu/sigma and then applying
    a single fold's law would score six folds with the seventh's quantiles.  The
    quantile predictions and probabilities are formed inside each fold and only the
    resulting prediction/outcome pairs are pooled.
    """
    columns = len(panel.symbols)
    per_fold: dict[str, dict] = {}
    pooled_outcome: list[np.ndarray] = []
    pooled_probability: list[np.ndarray] = []
    pooled_event: list[np.ndarray] = []
    pooled_mu: list[np.ndarray] = []
    pooled_se: list[np.ndarray] = []
    pooled_sigma: list[np.ndarray] = []
    pooled_quantiles: dict[float, list[np.ndarray]] = {
        level: [] for level in QUANTILE_LEVELS
    }
    for fold in folds:
        rows = decision_indices(panel.opens, fold.evaluation_start, fold.evaluation_end)
        distribution, outcome, usable, scored_rows = _distribution_for_fold(
            signals, fold, panel, rows, columns
        )
        if outcome.size < 500:
            continue
        cost = round_trip[scored_rows].reshape(-1)[usable]
        per_fold[str(fold.index)] = calibration_report(
            outcome=outcome, distribution=distribution, threshold=cost
        )
        probability = distribution.probability_above(cost)
        pooled_outcome.append(outcome)
        pooled_probability.append(probability)
        pooled_event.append((outcome > cost).astype(np.float64))
        pooled_mu.append(distribution.mu)
        pooled_se.append(distribution.se_mu)
        pooled_sigma.append(distribution.sigma)
        for level in QUANTILE_LEVELS:
            pooled_quantiles[level].append(distribution.quantile(level))
    if not pooled_outcome:
        return {"pooled": {}, "by_fold": per_fold}

    outcome = np.concatenate(pooled_outcome)
    probability = np.concatenate(pooled_probability)
    event = np.concatenate(pooled_event)
    mu = np.concatenate(pooled_mu)
    report: dict = {"quantile_coverage": {}, "pinball": {}}
    for level in QUANTILE_LEVELS:
        prediction = np.concatenate(pooled_quantiles[level])
        report["quantile_coverage"][f"{level:.2f}"] = float(
            np.mean(outcome <= prediction)
        )
        report["pinball"][f"{level:.2f}"] = pinball_loss(outcome, prediction, level)
    lower = np.concatenate(pooled_quantiles[0.05])
    upper = np.concatenate(pooled_quantiles[0.95])
    report["central_90_coverage"] = coverage(outcome, lower, upper)
    report["brier"] = brier_score(probability, event)
    report["log_score"] = log_score(probability, event)
    report["expected_calibration_error"] = expected_calibration_error(
        probability, event
    )
    report["reliability"] = reliability_table(probability, event)
    report["mean_forecast_bias"] = float(np.mean(mu - outcome))
    report["mean_absolute_error"] = float(np.mean(np.abs(mu - outcome)))
    report["information_coefficient"] = (
        float(np.corrcoef(mu, outcome)[0, 1]) if mu.size > 2 else None
    )
    report["mean_se_mu_bps"] = float(np.mean(np.concatenate(pooled_se)) * 10_000.0)
    report["mean_sigma_bps"] = float(np.mean(np.concatenate(pooled_sigma)) * 10_000.0)
    report["observations"] = int(outcome.size)
    return {"pooled": report, "by_fold": per_fold}


def _run_pair(
    panel, signals, context, candidate_id, scenario, config, policy
) -> dict[str, object]:
    out = {}
    for mode in (EvaluationMode.FOLD_ISOLATED, EvaluationMode.CONTINUOUS_CAPITAL):
        out[mode.value] = run_replay(
            panel,
            signals,
            context,
            candidate_id=candidate_id,
            scenario=scenario,
            mode=mode,
            config=config,
            policy=policy,
        )
    return out


def run_train_campaign(*, use_cache: bool = True, smoke: bool = False) -> dict:
    """Run every registered trial once and judge against the frozen gate.

    ``smoke=True`` exercises the whole pipeline without writing the protocol freeze
    and without emitting a single economic figure.  It exists so that a crash in a
    late stage cannot force the freeze to be discarded and rewritten, which would
    look like -- and eventually become -- threshold drift.
    """
    started = _now()
    print(f"B25 TRAIN campaign start {started} smoke={smoke}", flush=True)

    def economics(message: str) -> None:
        if not smoke:
            print(message, flush=True)

    panel = load_research_panel(verify_hashes=True)
    print(
        f"panel: {panel.split} bars={panel.bars} symbols={len(panel.symbols)} "
        f"dataset={panel.dataset_id}",
        flush=True,
    )
    features, bundle = load_or_build_features(panel, use_cache=use_cache)
    extras = bundle["context"]
    registry_hash = feature_registry_sha256(bundle["registry"])
    folds = build_folds(panel.opens)
    config = ReplayConfig()
    policy = PolicyConfig()
    context, round_trip = build_context(
        panel, features, extras, scenario=PROMOTIONAL_SCENARIO, config=config
    )
    active = context.universe

    # ---- freeze BEFORE any candidate result exists --------------------------
    if smoke:
        verified = protocol_payload(
            panel, registry_hash, fold_contract(folds, panel.opens)
        )
        print("protocol NOT frozen (smoke)", flush=True)
    else:
        write_protocol_freeze(
            panel, registry_hash, fold_contract(folds, panel.opens)
        )
        verified = load_protocol_freeze()
        print(f"protocol frozen sha256={verified['protocol_sha256']}", flush=True)
    criteria = verified["promotion_criteria"]

    RESULTS_ROOT.mkdir(parents=True, exist_ok=True)
    EVIDENCE_ROOT.mkdir(parents=True, exist_ok=True)
    registry_rows: list[dict] = []

    trials: dict[str, dict] = {}
    all_candidates = list(CANDIDATES) + list(ABLATIONS)
    for candidate in all_candidates:
        print(f"\n[{candidate.candidate_id}] fitting {len(candidate.features)} features", flush=True)
        signals = build_signals(
            panel,
            features,
            active,
            candidate,
            folds,
            policy=policy,
            round_trip_cost_fraction=round_trip,
            verbose=not smoke,
        )
        results = _run_pair(
            panel, signals, context, candidate.candidate_id,
            PROMOTIONAL_SCENARIO, config, policy,
        )
        isolated = results[EvaluationMode.FOLD_ISOLATED.value]
        continuous = results[EvaluationMode.CONTINUOUS_CAPITAL.value]
        isolated_metrics = compute_metrics(
            isolated, panel, context,
            initial_equity=config.initial_equity_usdt, folds=folds,
        )
        continuous_metrics = compute_metrics(
            continuous, panel, context,
            initial_equity=config.initial_equity_usdt, folds=folds,
        )
        audit = audit_replay(
            isolated, panel, scenario=PROMOTIONAL_SCENARIO,
            config=config, context=context,
        )
        calibration = calibration_for_candidate(panel, signals, round_trip, folds)
        trials[candidate.candidate_id] = {
            "candidate": candidate.as_dict(),
            "isolated": isolated_metrics,
            "continuous": continuous_metrics,
            "audit": audit,
            "calibration": calibration,
            "signal_diagnostics": signals.diagnostics,
        }
        economics(
            f"  isolated: gross={isolated_metrics['gross_pnl_usdt']:.2f} "
            f"net={isolated_metrics['net_pnl_usdt']:.2f} "
            f"trips={isolated_metrics['round_trips']} "
            f"PF={isolated_metrics['profit_factor']:.4f} "
            f"folds+={isolated_metrics['positive_fold_share']:.2f}"
        )
        economics(
            f"  continuous: net={continuous_metrics['net_pnl_usdt']:.2f} "
            f"maxDD={continuous_metrics['maximum_drawdown_fraction']:.4f} "
            f"audit_valid={audit['valid']}"
        )
        if smoke:
            print(
                f"  ok: trips={isolated_metrics['round_trips']} "
                f"audit_valid={audit['valid']} "
                f"calibrated_observations="
                f"{isolated_metrics['round_trips'] and calibration['pooled'].get('observations')}",
                flush=True,
            )
        registry_rows.append(
            {
                "trial_id": candidate.candidate_id,
                "kind": "ABLATION" if candidate.family == "ABLATION" else "CANDIDATE",
                "registered_utc": started,
                "rationale": candidate.economic_hypothesis,
                "features": list(candidate.features),
                "ridge": candidate.ridge,
                "scale_kind": candidate.scale_kind,
                "protocol_sha256": verified["protocol_sha256"],
                "feature_registry_sha256": registry_hash,
                "dataset_id": panel.dataset_id,
                "isolated_net_usdt": isolated_metrics["net_pnl_usdt"],
                "isolated_gross_usdt": isolated_metrics["gross_pnl_usdt"],
                "round_trips": isolated_metrics["round_trips"],
                "audit_valid": audit["valid"],
            }
        )

    # ---------------------------- sentinels ---------------------------------
    print("\n[sentinels]", flush=True)
    sentinel_candidate = CANDIDATES[1]
    permuted = build_signals(
        panel, features, active, sentinel_candidate, folds,
        policy=policy, round_trip_cost_fraction=round_trip,
        verbose=False, permute_target_seed=20260728,
    )  # noqa: E501
    permuted_result = run_replay(
        panel, permuted, context,
        candidate_id="B25-S1-LABEL-PERMUTATION",
        scenario=PROMOTIONAL_SCENARIO,
        mode=EvaluationMode.FOLD_ISOLATED, config=config, policy=policy,
    )
    permuted_metrics = compute_metrics(
        permuted_result, panel, context,
        initial_equity=config.initial_equity_usdt, folds=folds,
    )
    shifted_features = shift_features_into_the_future(
        features, sentinel_candidate.features + tuple(SCALE_DESIGN_NAMES)
    )
    shifted = build_signals(
        panel, shifted_features, active, sentinel_candidate, folds,
        policy=policy, round_trip_cost_fraction=round_trip, verbose=False,
    )
    shifted_result = run_replay(
        panel, shifted, context,
        candidate_id="B25-S2-FUTURE-SHIFT",
        scenario=PROMOTIONAL_SCENARIO,
        mode=EvaluationMode.FOLD_ISOLATED, config=config, policy=policy,
    )
    shifted_metrics = compute_metrics(
        shifted_result, panel, context,
        initial_equity=config.initial_equity_usdt, folds=folds,
    )
    # The probe has to be evaluated, not asserted.  These are the core economic
    # criteria from the freeze; if a block-permuted target can satisfy them the
    # harness is measuring something other than signal.
    permutation_core = bool(
        permuted_metrics["net_pnl_usdt"] > 0.0
        and permuted_metrics["profit_factor"] >= criteria["profit_factor_minimum"]
        and permuted_metrics["positive_fold_share"]
        >= criteria["positive_fold_share_minimum"]
        and permuted_metrics["median_fold_net_usdt"] > 0.0
    )
    sentinels = {
        "label_permutation_net_usdt": permuted_metrics["net_pnl_usdt"],
        "label_permutation_gross_usdt": permuted_metrics["gross_pnl_usdt"],
        "label_permutation_round_trips": permuted_metrics["round_trips"],
        "label_permutation_profit_factor": permuted_metrics["profit_factor"],
        "label_permutation_positive_fold_share":
            permuted_metrics["positive_fold_share"],
        "label_permutation_median_fold_net_usdt":
            permuted_metrics["median_fold_net_usdt"],
        "label_permutation_gate_passed": permutation_core,
        "future_shift_net_usdt": shifted_metrics["net_pnl_usdt"],
        "future_shift_gross_usdt": shifted_metrics["gross_pnl_usdt"],
        "future_shift_round_trips": shifted_metrics["round_trips"],
    }
    economics(
        f"  permutation net={sentinels['label_permutation_net_usdt']:.2f} "
        f"trips={sentinels['label_permutation_round_trips']}"
    )
    economics(
        f"  future-shift net={sentinels['future_shift_net_usdt']:.2f} "
        f"trips={sentinels['future_shift_round_trips']}"
    )
    for name, key in (
        ("B25-S1-LABEL-PERMUTATION", "label_permutation"),
        ("B25-S2-FUTURE-SHIFT", "future_shift"),
    ):
        registry_rows.append(
            {
                "trial_id": name,
                "kind": "SENTINEL",
                "registered_utc": started,
                "rationale": "pre-registered falsification probe",
                "isolated_net_usdt": sentinels[f"{key}_net_usdt"],
                "round_trips": sentinels[f"{key}_round_trips"],
                "protocol_sha256": verified["protocol_sha256"],
            }
        )

    # -------------------------- selection ------------------------------------
    candidate_ids = [candidate.candidate_id for candidate in CANDIDATES]
    baseline_id = CANDIDATES[0].candidate_id
    baseline_net = trials[baseline_id]["isolated"]["net_pnl_usdt"]
    selected_id = max(
        candidate_ids, key=lambda name: trials[name]["isolated"]["net_pnl_usdt"]
    )
    economics(f"\nselected by frozen rule: {selected_id}")
    selected = next(c for c in CANDIDATES if c.candidate_id == selected_id)
    selected_signals = build_signals(
        panel, features, active, selected, folds,
        policy=policy, round_trip_cost_fraction=round_trip, verbose=False,
    )

    # ---------------------------- stress ------------------------------------
    print("[stress]", flush=True)
    isolated_metrics = trials[selected_id]["isolated"]
    best_symbol = isolated_metrics["symbol_concentration"]["largest_key"]
    best_month = isolated_metrics["month_concentration"]["largest_key"]
    best_year = isolated_metrics["year_concentration"]["largest_key"]
    variants: dict[str, tuple] = {
        "COSTS_X1_5": (PROMOTIONAL_SCENARIO.stressed(1.5), config),
        "COSTS_X2": (PROMOTIONAL_SCENARIO.stressed(2.0), config),
        "ADVERSE_EXECUTABLE": (ADVERSE_EXECUTABLE, config),
        "HYBRID_MAKER_TAKER_EXECUTABLE": (HYBRID_MAKER_TAKER_EXECUTABLE, config),
        "DELAYED_ENTRY_ONE_EXTRA_BAR": (
            PROMOTIONAL_SCENARIO, replace(config, entry_delay_bars=2)
        ),
        "REDUCED_UNIVERSE_TOP10": (
            PROMOTIONAL_SCENARIO, replace(config, maximum_universe_rank=10)
        ),
    }
    if best_symbol:
        variants["EXCLUDE_BEST_SYMBOL"] = (
            PROMOTIONAL_SCENARIO, replace(config, excluded_symbols=(best_symbol,))
        )
    if best_month:
        variants["EXCLUDE_BEST_MONTH"] = (
            PROMOTIONAL_SCENARIO, replace(config, excluded_months=(best_month,))
        )
    if best_year:
        variants["EXCLUDE_BEST_YEAR"] = (
            PROMOTIONAL_SCENARIO, replace(config, excluded_years=(best_year,))
        )
    stress: dict[str, dict] = {}
    for name, (scenario, variant_config) in variants.items():
        result = run_replay(
            panel, selected_signals, context,
            candidate_id=f"{selected_id}::{name}",
            scenario=scenario, mode=EvaluationMode.FOLD_ISOLATED,
            config=variant_config, policy=policy,
        )
        metrics = compute_metrics(
            result, panel, context,
            initial_equity=config.initial_equity_usdt, folds=folds,
        )
        stress[name] = {
            "scenario": scenario.name,
            "net_pnl_usdt": metrics["net_pnl_usdt"],
            "gross_pnl_usdt": metrics["gross_pnl_usdt"],
            "round_trips": metrics["round_trips"],
            "profit_factor": metrics["profit_factor"],
            "maximum_drawdown_fraction": metrics["maximum_drawdown_fraction"],
            "positive_fold_share": metrics["positive_fold_share"],
        }
        economics(
            f"  {name}: net={metrics['net_pnl_usdt']:.2f} "
            f"trips={metrics['round_trips']}"
        )
        if smoke:
            print(f"  ok: {name} trips={metrics['round_trips']}", flush=True)

    # ------------------------- multiplicity ---------------------------------
    print("[multiplicity]", flush=True)
    metric_rows = {name: row["isolated"] for name, row in trials.items()}
    multiplicity: dict = {}
    monthly, names = monthly_matrix(metric_rows)
    try:
        pbo = cscv_pbo(monthly, slices=8)
        multiplicity["cscv"] = {
            "method": pbo.method,
            "probability_of_backtest_overfitting": pbo.probability_of_backtest_overfitting,
            "combinations": pbo.combinations,
            "slices": pbo.slices,
            "trials": pbo.trials,
            "median_logit": pbo.median_logit,
            "performance_degradation_slope": pbo.performance_degradation_slope,
            "trial_order": names,
        }
        multiplicity["cscv_pbo"] = pbo.probability_of_backtest_overfitting
    except B25StatsError as error:
        multiplicity["cscv"] = {"error": str(error)}
        multiplicity["cscv_pbo"] = float("nan")

    daily, daily_names = daily_matrix(metric_rows)
    try:
        check = reality_check(daily, block=20, resamples=2_000)
        multiplicity["reality_check"] = check
        multiplicity["reality_check_p_value"] = check["p_value"]
    except B25StatsError as error:
        multiplicity["reality_check"] = {"error": str(error)}
        multiplicity["reality_check_p_value"] = float("nan")

    try:
        column = daily_names.index(selected_id)
        selected_daily = daily[:, column] / config.initial_equity_usdt
        trial_sharpes = []
        for index in range(daily.shape[1]):
            series = daily[:, index] / config.initial_equity_usdt
            scale = float(np.std(series, ddof=1))
            trial_sharpes.append(
                float(np.mean(series) / scale) if scale > 0 else 0.0
            )
        dsr = deflated_sharpe_ratio(
            selected_daily, trial_sharpes=np.asarray(trial_sharpes)
        )
        multiplicity["deflated_sharpe"] = {
            "observed_sharpe": dsr.observed_sharpe,
            "expected_maximum_sharpe": dsr.expected_maximum_sharpe,
            "deflated_sharpe_ratio": dsr.deflated_sharpe_ratio,
            "trials": dsr.trials,
            "observations": dsr.observations,
            "skewness": dsr.skewness,
            "kurtosis": dsr.kurtosis,
        }
        multiplicity["deflated_sharpe_ratio"] = dsr.deflated_sharpe_ratio
        multiplicity["bootstrap_daily_net"] = block_bootstrap_interval(
            daily[:, column], block=20, resamples=2_000
        )
    except (B25StatsError, ValueError) as error:
        multiplicity["deflated_sharpe"] = {"error": str(error)}
        multiplicity["deflated_sharpe_ratio"] = float("nan")

    economics(
        f"  PBO={multiplicity.get('cscv_pbo')} "
        f"DSR={multiplicity.get('deflated_sharpe_ratio')} "
        f"RC_p={multiplicity.get('reality_check_p_value')}"
    )
    if smoke:
        print(
            "  ok: multiplicity computed "
            f"cscv={'error' not in multiplicity['cscv']} "
            f"rc={'error' not in multiplicity['reality_check']} "
            f"dsr={'error' not in multiplicity['deflated_sharpe']}",
            flush=True,
        )

    # ------------------------------ gate ------------------------------------
    verdict = evaluate_gate(
        criteria,
        isolated=trials[selected_id]["isolated"],
        continuous=trials[selected_id]["continuous"],
        baseline_net=baseline_net,
        audit=trials[selected_id]["audit"],
        multiplicity=multiplicity,
        calibration=trials[selected_id]["calibration"]["pooled"],
        stress=stress,
        sentinels=sentinels,
    )
    economics(
        f"\nVERDICT {verdict['verdict']} "
        f"({verdict['checks_failed']}/{verdict['checks_total']} failed)"
    )
    for name in verdict["failed_criteria"]:
        economics(f"  FAILED {name}")

    payload = {
        "schema": "b25-train-result-v1",
        "mission": "B25-INTRADAY-STOCHASTIC-ALPHA-ENGINE",
        "started_utc": started,
        "finished_utc": _now(),
        "protocol_sha256": verified["protocol_sha256"],
        "protocol_freeze_path": str(FREEZE_EVIDENCE_PATH),
        "dataset_id": panel.dataset_id,
        "feature_registry_sha256": registry_hash,
        "folds": fold_contract(folds, panel.opens),
        "selected_candidate": selected_id,
        "selection_rule": criteria["candidate_selection_rule"],
        "baseline_candidate": baseline_id,
        "baseline_net_usdt": baseline_net,
        "trials": trials,
        "sentinels": sentinels,
        "stress": stress,
        "multiplicity": multiplicity,
        "gate": verdict,
        "classification": verdict["verdict"],
        "sealed_splits_opened": [],
        "mainnet_authenticated": False,
        "real_money": False,
        "profitable_strategy_demonstrated": False,
    }
    if smoke:
        print("\nSMOKE OK: full pipeline completed, nothing written", flush=True)
        return payload
    RESULT_PATH.write_text(
        json.dumps(payload, indent=2, sort_keys=True, default=float) + "\n",
        encoding="utf-8",
    )
    (RESULTS_ROOT / "train_result.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True, default=float) + "\n",
        encoding="utf-8",
    )
    with open(TRIAL_REGISTRY_PATH, "w", encoding="utf-8") as handle:
        for row in registry_rows:
            handle.write(json.dumps(row, sort_keys=True, default=float) + "\n")
    print(f"\nwrote {RESULT_PATH}", flush=True)
    return payload
