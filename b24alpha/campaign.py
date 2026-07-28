"""Exact-once B24 TRAIN campaign, stress, ablations and adversarial sentinels."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, replace
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from .archive import sha256_file
from .audit import audit_replay
from .costs import (
    ADVERSE_EXECUTABLE,
    BASE_EXECUTABLE,
    MAKER_DIAGNOSTIC,
    OPTIMISTIC_EXECUTABLE,
)
from .features import build_features, feature_registry_sha256
from .forecast import ForecastBundle, build_forecasts, forward_return
from .metrics import compute_metrics, independent_pbo
from .panel import Panel, load_train_panel
from .paths import B24_RESEARCH_ROOT
from .protocol import CANDIDATES, load_protocol_freeze, verify_protocol
from .replay import ReplayConfig, ReplayResult, run_replay

RUN_ROOT = B24_RESEARCH_ROOT / "train"
RESULT_PATH = RUN_ROOT / "B24_TRAIN_RESULT.json"
CLAIM_PATH = RUN_ROOT / "TRAIN_EXACT_ONCE_CLAIM.json"


class B24CampaignError(RuntimeError):
    pass


def claim_train_attempt(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    claim = {
        "schema": "b24-train-exact-once-claim-v1",
        "claimed_utc": datetime.now(timezone.utc).isoformat(),
        **payload,
    }
    try:
        with path.open("x", encoding="utf-8") as stream:
            json.dump(claim, stream, indent=2, sort_keys=True)
            stream.write("\n")
    except FileExistsError as exc:
        raise B24CampaignError(
            "B24 TRAIN attempt already claimed; rerun/retuning forbidden"
        ) from exc


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("ascii")


def _result_hash(result: ReplayResult) -> str:
    payload = {
        "candidate_id": result.candidate_id,
        "cost_scenario": result.cost_scenario,
        "trades": [asdict(trade) for trade in result.trades],
        "decisions": result.decisions,
        "abstentions": result.abstentions,
        "rejected": result.rejected,
        "accounting_error_max": result.accounting_error_max,
    }
    return hashlib.sha256(_canonical_bytes(payload)).hexdigest()


def _bundle_hash(bundle: ForecastBundle) -> str:
    digest = hashlib.sha256()
    for array in (
        bundle.expected_return,
        bundle.uncertainty,
        bundle.horizon_bars,
    ):
        digest.update(np.ascontiguousarray(array).tobytes())
    digest.update(_canonical_bytes(bundle.diagnostics))
    return digest.hexdigest()


def _save_bundle(candidate_id: str, bundle: ForecastBundle) -> dict:
    folder = RUN_ROOT / "forecasts"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{candidate_id}.npz"
    np.savez_compressed(
        path,
        expected_return=bundle.expected_return,
        uncertainty=bundle.uncertainty,
        horizon_bars=bundle.horizon_bars,
    )
    diagnostics_path = folder / f"{candidate_id}.diagnostics.json"
    diagnostics_path.write_text(
        json.dumps(bundle.diagnostics, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return {
        "forecast_sha256": _bundle_hash(bundle),
        "artifact_sha256": sha256_file(path),
        "artifact_bytes": path.stat().st_size,
        "diagnostics_sha256": sha256_file(diagnostics_path),
    }


def _run_metrics(
    panel: Panel,
    bundle: ForecastBundle,
    *,
    candidate_id: str,
    cost=BASE_EXECUTABLE,
    config=ReplayConfig(),
) -> tuple[ReplayResult, dict]:
    result = run_replay(
        panel,
        bundle,
        candidate_id=candidate_id,
        cost=cost,
        config=config,
    )
    return result, compute_metrics(result, panel, bundle.folds)


def _mutate_bundle(
    bundle: ForecastBundle,
    *,
    expected: np.ndarray,
    uncertainty: np.ndarray | None = None,
    candidate_id: str,
) -> ForecastBundle:
    return ForecastBundle(
        expected_return=np.asarray(expected, dtype=np.float32),
        uncertainty=(
            bundle.uncertainty
            if uncertainty is None
            else np.asarray(uncertainty, dtype=np.float32)
        ),
        horizon_bars=bundle.horizon_bars.copy(),
        folds=bundle.folds,
        diagnostics={
            **bundle.diagnostics,
            "mutation": candidate_id,
        },
    )


def _permutation_bundle(bundle: ForecastBundle) -> ForecastBundle:
    rng = np.random.default_rng(20260728)
    expected = bundle.expected_return.copy()
    uncertainty = bundle.uncertainty.copy()
    finite = np.flatnonzero(np.isfinite(expected.reshape(-1)))
    permuted = rng.permutation(finite)
    flat_e = expected.reshape(-1)
    flat_u = uncertainty.reshape(-1)
    original_e = flat_e.copy()
    original_u = flat_u.copy()
    flat_e[finite] = original_e[permuted]
    flat_u[finite] = original_u[permuted]
    return _mutate_bundle(
        bundle,
        expected=expected,
        uncertainty=uncertainty,
        candidate_id="LABEL_PERMUTATION_FIXED_SEED",
    )


def _placebo_bundle(bundle: ForecastBundle) -> ForecastBundle:
    shift = 30 * 96
    expected = np.roll(bundle.expected_return, shift, axis=0)
    uncertainty = np.roll(bundle.uncertainty, shift, axis=0)
    expected[:shift] = np.nan
    uncertainty[:shift] = np.nan
    return _mutate_bundle(
        bundle,
        expected=expected,
        uncertainty=uncertainty,
        candidate_id="PLACEBO_30D_BACKWARD_SHIFT",
    )


def _regime_selector_bundle(
    bundle: ForecastBundle,
    features: dict[str, np.ndarray],
) -> ForecastBundle:
    ratio = (
        features["ewma_vol_4h"]
        / np.maximum(features["ewma_vol_24h"], 1e-12)
    )
    stable = (
        (ratio >= 0.75)
        & (ratio <= 1.50)
        & (np.abs(features["beta_common_30d"]) <= 2.0)
    )
    expected = np.where(stable, bundle.expected_return, np.nan)
    uncertainty = np.where(stable, bundle.uncertainty, np.nan)
    return _mutate_bundle(
        bundle,
        expected=expected,
        uncertainty=uncertainty,
        candidate_id="B24-C-CAUSAL-REGIME-SELECTOR",
    )


def _information_sentinels(
    panel: Panel, bundle: ForecastBundle
) -> dict:
    target = forward_return(panel.field("close"), 32)
    expected = bundle.expected_return.astype(np.float64)
    future = np.roll(expected, -4, axis=0)
    future[-4:] = np.nan
    rng = np.random.default_rng(20260728)
    permuted = target.copy().reshape(-1)
    finite_target = np.flatnonzero(np.isfinite(permuted))
    permuted[finite_target] = permuted[rng.permutation(finite_target)]
    permuted = permuted.reshape(target.shape)

    def correlation(left, right):
        valid = np.isfinite(left) & np.isfinite(right)
        if valid.sum() < 100:
            return 0.0
        a, b = left[valid], right[valid]
        if np.std(a) <= 0 or np.std(b) <= 0:
            return 0.0
        return float(np.corrcoef(a, b)[0, 1])

    causal = correlation(expected, target)
    future_ic = correlation(future, target)
    permuted_ic = correlation(expected, permuted)
    return {
        "causal_forecast_ic_8h": causal,
        "future_shift_one_hour_ic_8h": future_ic,
        "permuted_label_ic_8h": permuted_ic,
        "future_shift_mutation_detected": not np.isclose(
            causal, future_ic, atol=1e-12
        ),
        "permutation_collapses_information": abs(permuted_ic) < 0.01,
    }


def _stress_suite(
    panel: Panel,
    bundle: ForecastBundle,
    *,
    candidate_id: str,
    base_result: ReplayResult,
    base_metrics: dict,
) -> dict:
    scenarios = {}
    definitions = {
        "OPTIMISTIC_EXECUTABLE": (
            OPTIMISTIC_EXECUTABLE,
            ReplayConfig(),
        ),
        "ADVERSE_EXECUTABLE": (
            ADVERSE_EXECUTABLE,
            ReplayConfig(),
        ),
        "MAKER_DIAGNOSTIC_NON_PROMOTIONAL": (
            MAKER_DIAGNOSTIC,
            ReplayConfig(),
        ),
        "COSTS_X1_5": (
            BASE_EXECUTABLE.stressed(1.5),
            ReplayConfig(),
        ),
        "COSTS_X2": (
            BASE_EXECUTABLE.stressed(2.0),
            ReplayConfig(),
        ),
        "DELAYED_ENTRY_ONE_EXTRA_BAR": (
            BASE_EXECUTABLE,
            replace(ReplayConfig(), entry_delay_bars=2),
        ),
        "SAFETY_MARGIN_MINUS20PCT": (
            BASE_EXECUTABLE,
            replace(ReplayConfig(), safety_margin_bps=3.2),
        ),
        "SAFETY_MARGIN_PLUS20PCT": (
            BASE_EXECUTABLE,
            replace(ReplayConfig(), safety_margin_bps=4.8),
        ),
        "REDUCED_UNIVERSE_TOP10": (
            BASE_EXECUTABLE,
            replace(ReplayConfig(), maximum_universe_rank=10),
        ),
    }
    best_symbol = (
        max(
            base_metrics["net_by_symbol"],
            key=base_metrics["net_by_symbol"].get,
        )
        if base_metrics["net_by_symbol"] else None
    )
    best_month = (
        max(
            base_metrics["net_by_month"],
            key=base_metrics["net_by_month"].get,
        )
        if base_metrics["net_by_month"] else None
    )
    best_year = (
        max(
            base_metrics["net_by_year"],
            key=base_metrics["net_by_year"].get,
        )
        if base_metrics["net_by_year"] else None
    )
    if best_symbol is not None:
        definitions["EXCLUDE_BEST_SYMBOL"] = (
            BASE_EXECUTABLE,
            replace(ReplayConfig(), excluded_symbols=(best_symbol,)),
        )
    if best_month is not None:
        definitions["EXCLUDE_BEST_MONTH"] = (
            BASE_EXECUTABLE,
            replace(ReplayConfig(), excluded_months=(best_month,)),
        )
    if best_year is not None:
        definitions["EXCLUDE_BEST_YEAR"] = (
            BASE_EXECUTABLE,
            replace(ReplayConfig(), excluded_years=(best_year,)),
        )
    for name, (cost, config) in definitions.items():
        result, metrics = _run_metrics(
            panel,
            bundle,
            candidate_id=candidate_id,
            cost=cost,
            config=config,
        )
        scenarios[name] = {
            "metrics": metrics,
            "replay_sha256": _result_hash(result),
        }
        print(
            f"stress {candidate_id} {name} "
            f"net={metrics['net_pnl_usdt']:.4f}",
            flush=True,
        )
    repeated = run_replay(
        panel,
        bundle,
        candidate_id=candidate_id,
        cost=BASE_EXECUTABLE,
        config=ReplayConfig(),
    )
    permuted_result, permuted_metrics = _run_metrics(
        panel,
        _permutation_bundle(bundle),
        candidate_id=candidate_id + "-PERMUTED",
    )
    placebo_result, placebo_metrics = _run_metrics(
        panel,
        _placebo_bundle(bundle),
        candidate_id=candidate_id + "-PLACEBO",
    )
    return {
        "scenarios": scenarios,
        "deterministic_replay": {
            "first_sha256": _result_hash(base_result),
            "second_sha256": _result_hash(repeated),
            "pass": _result_hash(base_result) == _result_hash(repeated),
        },
        "independent_base_audit": audit_replay(
            base_result,
            panel,
            cost=BASE_EXECUTABLE,
            config=ReplayConfig(),
        ),
        "label_permutation": {
            "metrics": permuted_metrics,
            "replay_sha256": _result_hash(permuted_result),
        },
        "placebo_30d_shift": {
            "metrics": placebo_metrics,
            "replay_sha256": _result_hash(placebo_result),
        },
        "information_sentinels": _information_sentinels(panel, bundle),
    }


def _gate(
    metrics: dict,
    stress: dict,
    *,
    pbo: float,
    ablation_net: float | None = None,
) -> dict:
    scenario = stress["scenarios"]
    round_trips = metrics["round_trips"]
    long_share = (
        metrics["trade_count_by_side"].get("LONG", 0) / round_trips
        if round_trips else 0.0
    )
    short_share = (
        metrics["trade_count_by_side"].get("SHORT", 0) / round_trips
        if round_trips else 0.0
    )
    hard_share = (
        metrics["exit_reasons"].get("HARD_CAP", 0) / round_trips
        if round_trips else 1.0
    )
    checks = {
        "gross_pnl_strictly_positive":
            metrics["gross_pnl_usdt"] > 0,
        "net_base_strictly_positive":
            metrics["net_pnl_usdt"] > 0,
        "expectancy_strictly_positive":
            metrics["expectancy_usdt"] > 0,
        "profit_factor_minimum":
            metrics["profit_factor"] >= 1.10,
        "positive_fold_share_minimum":
            metrics["positive_fold_share"] >= 0.60,
        "median_fold_net_strictly_positive":
            metrics["median_fold_net_usdt"] > 0,
        "pbo_maximum": pbo <= 0.50,
        "costs_x1_5_net_strictly_positive":
            scenario["COSTS_X1_5"]["metrics"]["net_pnl_usdt"] > 0,
        "costs_x2_net_minimum_usdt":
            scenario["COSTS_X2"]["metrics"]["net_pnl_usdt"] >= -100.0,
        "maximum_drawdown_fraction":
            metrics["maximum_drawdown_fraction"] <= 0.20,
        "minimum_round_trips": round_trips >= 120,
        "minimum_active_days": metrics["active_days"] >= 120,
        "maximum_turnover_equity_units":
            metrics["turnover_equity_units"] <= 300.0,
        "maximum_symbol_absolute_share":
            metrics["symbol_concentration"][
                "largest_absolute_share"
            ] <= 0.35,
        "maximum_symbol_hhi":
            metrics["symbol_concentration"]["hhi_absolute"] <= 0.25,
        "maximum_month_absolute_share":
            metrics["month_concentration"][
                "largest_absolute_share"
            ] <= 0.30,
        "maximum_year_absolute_share":
            metrics["year_concentration"][
                "largest_absolute_share"
            ] <= 0.50,
        "both_safety_margin_neighbors_net_positive": (
            scenario["SAFETY_MARGIN_MINUS20PCT"]["metrics"][
                "net_pnl_usdt"
            ] > 0
            and scenario["SAFETY_MARGIN_PLUS20PCT"]["metrics"][
                "net_pnl_usdt"
            ] > 0
        ),
        "net_without_best_symbol_positive":
            scenario.get("EXCLUDE_BEST_SYMBOL", {"metrics": {
                "net_pnl_usdt": 0.0
            }})["metrics"]["net_pnl_usdt"] > 0,
        "net_without_best_month_positive":
            scenario.get("EXCLUDE_BEST_MONTH", {"metrics": {
                "net_pnl_usdt": 0.0
            }})["metrics"]["net_pnl_usdt"] > 0,
        "net_without_best_year_positive":
            scenario.get("EXCLUDE_BEST_YEAR", {"metrics": {
                "net_pnl_usdt": 0.0
            }})["metrics"]["net_pnl_usdt"] > 0,
        "maximum_hard_cap_exit_share": hard_share <= 0.35,
        "minimum_each_direction_trade_share":
            min(long_share, short_share) >= 0.15,
        "accounting_error_maximum":
            metrics["accounting_error_max"] <= 1e-9,
        "zero_leakage_or_governance_violations": (
            stress["deterministic_replay"]["pass"]
            and stress["independent_base_audit"]["valid"]
            and stress["information_sentinels"][
                "future_shift_mutation_detected"
            ]
            and stress["information_sentinels"][
                "permutation_collapses_information"
            ]
            and stress["label_permutation"]["metrics"][
                "net_pnl_usdt"
            ] <= 0
            and stress["placebo_30d_shift"]["metrics"][
                "net_pnl_usdt"
            ] <= 0
        ),
    }
    if ablation_net is not None:
        checks["complex_layer_not_dominated_by_ablation"] = (
            metrics["net_pnl_usdt"] >= ablation_net
        )
    failed = sorted(name for name, value in checks.items() if not value)
    return {
        "checks": checks,
        "failed_criteria": failed,
        "pass": not failed,
    }


def run_train_campaign() -> dict:
    if RESULT_PATH.exists() or CLAIM_PATH.exists():
        raise B24CampaignError(
            "B24 TRAIN already consumed; rerun/retuning forbidden"
        )
    protocol = load_protocol_freeze()
    verify_protocol(protocol)
    panel = load_train_panel()
    if panel.manifest_sha256 != protocol["dataset"]["manifest_sha256"]:
        raise B24CampaignError("dataset hash differs from frozen protocol")
    features, registry = build_features(panel)
    if feature_registry_sha256(registry) != protocol[
        "feature_registry_sha256"
    ]:
        raise B24CampaignError("feature registry differs from freeze")
    claim_train_attempt(CLAIM_PATH, {
        "protocol_sha256": protocol["protocol_sha256"],
        "dataset_id": panel.dataset_id,
        "dataset_manifest_sha256": panel.manifest_sha256,
        "candidate_budget_maximum": 3,
        "sealed_splits_opened": [],
    })
    records = {}
    bundles = {}
    base_results = {}
    base_metrics = {}
    for spec in CANDIDATES:
        candidate_id = spec["candidate_id"]
        bundle = build_forecasts(
            panel,
            features,
            candidate_id=candidate_id,
            feature_names=tuple(spec["features"]),
            horizons=tuple(spec["horizons_bars"]),
            ridge=float(spec["ridge"]),
        )
        artifact = _save_bundle(candidate_id, bundle)
        result, metrics = _run_metrics(
            panel, bundle, candidate_id=candidate_id
        )
        bundles[candidate_id] = bundle
        base_results[candidate_id] = result
        base_metrics[candidate_id] = metrics
        records[candidate_id] = {
            "candidate": {
                **spec,
                "features": list(spec["features"]),
                "calibration_windows_days": list(
                    spec["calibration_windows_days"]
                ),
                "horizons_bars": list(spec["horizons_bars"]),
                **({
                    "ablations": [
                        {**row, "remove": list(row["remove"])}
                        for row in spec.get("ablations", ())
                    ]
                } if spec.get("ablations") else {}),
            },
            "forecast_artifact": artifact,
            "base_metrics": metrics,
            "base_replay_sha256": _result_hash(result),
        }
        print(
            f"base {candidate_id} gross={metrics['gross_pnl_usdt']:.4f} "
            f"net={metrics['net_pnl_usdt']:.4f}",
            flush=True,
        )

    # One pre-registered ablation of the complex B factor/residual layer.
    b_spec = CANDIDATES[1]
    removed = set(b_spec["ablations"][0]["remove"])
    ablation_features = tuple(
        name for name in b_spec["features"] if name not in removed
    )
    ablation_id = "B24-B-ABLATION-NO-RESIDUAL"
    ablation_bundle = build_forecasts(
        panel,
        features,
        candidate_id=ablation_id,
        feature_names=ablation_features,
        horizons=tuple(b_spec["horizons_bars"]),
        ridge=float(b_spec["ridge"]),
    )
    ablation_result, ablation_metrics = _run_metrics(
        panel, ablation_bundle, candidate_id=ablation_id
    )
    _save_bundle(ablation_id, ablation_bundle)
    pbo_metrics = {**base_metrics, ablation_id: ablation_metrics}

    # Candidate C is allowed only under the frozen partial-edge condition.
    partial = any(
        metrics["gross_pnl_usdt"] > 0
        for metrics in base_metrics.values()
    )
    if partial:
        source_id = max(
            base_metrics,
            key=lambda name: base_metrics[name]["gross_pnl_usdt"],
        )
        c_id = "B24-C-CAUSAL-REGIME-SELECTOR"
        c_bundle = _regime_selector_bundle(
            bundles[source_id], features
        )
        c_result, c_metrics = _run_metrics(
            panel, c_bundle, candidate_id=c_id
        )
        _save_bundle(c_id, c_bundle)
        bundles[c_id] = c_bundle
        base_results[c_id] = c_result
        base_metrics[c_id] = c_metrics
        pbo_metrics[c_id] = c_metrics
        records[c_id] = {
            "candidate": {
                "candidate_id": c_id,
                "family": "CAUSAL_REGIME_SELECTOR",
                "source_forecast": source_id,
                "condition_pre_registered": True,
                "volatility_ratio_range": [0.75, 1.50],
                "absolute_beta_maximum": 2.0,
            },
            "base_metrics": c_metrics,
            "base_replay_sha256": _result_hash(c_result),
        }
    pbo = independent_pbo(pbo_metrics)
    for candidate_id in list(records):
        stress = _stress_suite(
            panel,
            bundles[candidate_id],
            candidate_id=candidate_id,
            base_result=base_results[candidate_id],
            base_metrics=base_metrics[candidate_id],
        )
        ablation_net = (
            ablation_metrics["net_pnl_usdt"]
            if candidate_id == CANDIDATES[1]["candidate_id"]
            else None
        )
        records[candidate_id]["stress"] = stress
        records[candidate_id]["gate"] = _gate(
            base_metrics[candidate_id],
            stress,
            pbo=pbo["probability_of_backtest_overfitting_proxy"],
            ablation_net=ablation_net,
        )
    passers = sorted(
        candidate_id
        for candidate_id, row in records.items()
        if row["gate"]["pass"]
    )
    result = {
        "schema": "b24-train-result-v1",
        "scope": "TRAIN_ONLY",
        "protocol_sha256": protocol["protocol_sha256"],
        "dataset_id": panel.dataset_id,
        "dataset_manifest_sha256": panel.manifest_sha256,
        "candidate_budget": {
            "maximum": 3,
            "complete_candidates": len(records),
            "candidate_c_built": partial,
            "fourth_candidate_built": False,
        },
        "candidates": records,
        "ablation": {
            "candidate_id": ablation_id,
            "metrics": ablation_metrics,
            "replay_sha256": _result_hash(ablation_result),
        },
        "pbo": pbo,
        "passers": passers,
        "state": "TRAIN_PASS" if passers else "B24_NO_PASS",
        "sealed_splits_opened": [],
        "validation_opened": False,
        "test_opened": False,
        "shadow_started": False,
        "demo_started": False,
        "mainnet_authenticated": False,
        "real_money": False,
        "profitable_strategy_demonstrated": False,
    }
    RUN_ROOT.mkdir(parents=True, exist_ok=True)
    RESULT_PATH.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return result
