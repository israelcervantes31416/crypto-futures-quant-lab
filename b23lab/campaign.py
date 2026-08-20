"""One-shot B23 TRAIN campaign and fail-closed gate classification."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from b22lab.data import load_train_panel
from b22lab.features import build_features
from b22lab.metrics import compute_metrics, fold_metrics, monthly_net
from b22lab.protocol import build_folds

from .audit import independent_pbo
from .backtest import RunResult, run_backtest
from .costs import cost_surface_sha256
from .models import (
    MAIN_FEATURES, NO_RESIDUAL_FEATURES, ForecastPolicy,
    MomentumBaselinePolicy, fit_prediction_bundle)
from .protocol import protocol_sha256

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs" / "gates" / "b23" / "evidence"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _combine(results: list[RunResult]) -> RunResult:
    rejected = {}
    for result in results:
        for key, value in result.rejected.items():
            rejected[key] = rejected.get(key, 0) + value
    return RunResult(
        trades=[trade for result in results for trade in result.trades],
        equity_curve=np.concatenate([
            result.equity_curve for result in results]),
        bar_index=np.concatenate([result.bar_index for result in results]),
        decisions=sum(result.decisions for result in results),
        abstentions=sum(result.abstentions for result in results),
        rejected=rejected,
    )


def _run_forecast_variant(
        panel, features, folds, bundles, *, variant_id: str,
        minimum_edge_bps: float = 4.0, require_stability: bool = True,
        cost_stress: float = 1.0) -> RunResult:
    equity = 5_000.0
    results = []
    for fold, bundle in zip(folds, bundles):
        policy = ForecastPolicy(
            bundle, variant_id=variant_id,
            minimum_edge_bps=minimum_edge_bps,
            require_stability=require_stability)
        result = run_backtest(
            panel, features, policy,
            first_bar=fold.evaluation_start,
            last_bar=fold.evaluation_end,
            initial_equity=equity,
            cost_stress=cost_stress)
        results.append(result)
        if result.equity_curve.size:
            equity = float(result.equity_curve[-1])
    return _combine(results)


def _run_baseline(panel, features, folds) -> RunResult:
    equity = 5_000.0
    results = []
    for fold in folds:
        result = run_backtest(
            panel, features, MomentumBaselinePolicy(),
            first_bar=fold.evaluation_start,
            last_bar=fold.evaluation_end,
            initial_equity=equity)
        results.append(result)
        if result.equity_curve.size:
            equity = float(result.equity_curve[-1])
    return _combine(results)


def _metrics(result, panel, folds) -> dict:
    metrics = compute_metrics(result, panel, initial_equity=5_000.0)
    metrics.update(fold_metrics(
        result, panel, folds, initial_equity=5_000.0))
    gross = float(sum(trade.gross_usdt for trade in result.trades))
    costs = float(sum(
        trade.fees_usdt + trade.slippage_usdt + trade.funding_usdt
        for trade in result.trades))
    by_month = monthly_net(result, panel)
    metrics.update({
        "gross_usdt": gross,
        "total_costs_usdt": costs,
        "net_identity_error": abs(
            gross - costs - metrics["net_pnl_usdt"]),
        "net_by_month": by_month,
        "best_month": max(by_month, key=by_month.get) if by_month else None,
        "net_without_best_month": (
            metrics["net_pnl_usdt"] - max(by_month.values())
            if by_month else metrics["net_pnl_usdt"]),
        "best_symbol": (
            max(metrics["net_by_symbol"], key=metrics["net_by_symbol"].get)
            if metrics["net_by_symbol"] else None),
        "net_without_best_symbol": (
            metrics["net_pnl_usdt"]
            - max(metrics["net_by_symbol"].values())
            if metrics["net_by_symbol"] else metrics["net_pnl_usdt"]),
    })
    return metrics


def _reconcile(result: RunResult) -> dict:
    identity = [
        abs(
            trade.gross_usdt - trade.fees_usdt - trade.slippage_usdt
            - trade.funding_usdt - trade.net_usdt)
        for trade in result.trades]
    entry_delays = [
        trade.entry_index - trade.signal_index for trade in result.trades]
    discretionary_exits = [
        trade.exit_index - trade.exit_signal_index
        for trade in result.trades
        if trade.exit_reason not in {"STOP", "FOLD_END_FLATTEN"}]
    return {
        "maximum_trade_identity_error": max(identity, default=0.0),
        "all_entries_next_bar": all(value == 1 for value in entry_delays),
        "all_discretionary_exits_next_bar": all(
            value == 1 for value in discretionary_exits),
        "round_trips_reconciled": len(result.trades),
    }


def _serialize_run(result, metrics) -> dict:
    return {
        "metrics": metrics,
        "reconciliation": _reconcile(result),
        "trades": [asdict(trade) for trade in result.trades],
    }


def run_train_campaign() -> tuple[dict, dict]:
    protocol_path = EVIDENCE / "B23_PROTOCOL_FREEZE.json"
    cost_path = EVIDENCE / "B23_COST_SURFACE_FREEZE.json"
    protocol = json.loads(protocol_path.read_text(encoding="utf-8"))
    surface = json.loads(cost_path.read_text(encoding="utf-8"))
    protocol_hash = protocol_sha256(protocol)
    cost_hash = cost_surface_sha256(surface)
    if protocol["cost_surface_sha256"] != cost_hash:
        raise RuntimeError("protocol/cost binding mismatch")

    panel = load_train_panel()
    features, _ = build_features(panel)
    folds = build_folds(
        first_evaluable_index=panel.evaluation_index,
        total_bars=panel.bars)

    main_bundles = [
        fit_prediction_bundle(panel, features, fold)
        for fold in folds]
    no_residual_bundles = [
        fit_prediction_bundle(
            panel, features, fold,
            feature_names=NO_RESIDUAL_FEATURES)
        for fold in folds]
    no_stability_bundles = [
        fit_prediction_bundle(
            panel, features, fold, single_model=True)
        for fold in folds]
    permuted_bundles = [
        fit_prediction_bundle(
            panel, features, fold, permuted=True)
        for fold in folds]

    base_results = {
        "B23_STABLE_COST_AWARE_RESIDUAL_TREND":
            _run_forecast_variant(
                panel, features, folds, main_bundles,
                variant_id="B23_STABLE_COST_AWARE_RESIDUAL_TREND"),
        "BASELINE_24H_CROSS_SECTIONAL_MOMENTUM":
            _run_baseline(panel, features, folds),
        "ABLATION_NO_RESIDUAL_FEATURES":
            _run_forecast_variant(
                panel, features, folds, no_residual_bundles,
                variant_id="ABLATION_NO_RESIDUAL_FEATURES"),
        "ABLATION_NO_SIGN_STABILITY":
            _run_forecast_variant(
                panel, features, folds, no_stability_bundles,
                variant_id="ABLATION_NO_SIGN_STABILITY",
                require_stability=False),
    }
    scenario_results = {
        "costs_x1_5": _run_forecast_variant(
            panel, features, folds, main_bundles,
            variant_id="B23_STABLE_COST_AWARE_RESIDUAL_TREND",
            cost_stress=1.5),
        "costs_x2": _run_forecast_variant(
            panel, features, folds, main_bundles,
            variant_id="B23_STABLE_COST_AWARE_RESIDUAL_TREND",
            cost_stress=2.0),
        "neighbor_edge_minus20pct": _run_forecast_variant(
            panel, features, folds, main_bundles,
            variant_id="B23_STABLE_COST_AWARE_RESIDUAL_TREND",
            minimum_edge_bps=3.2),
        "neighbor_edge_plus20pct": _run_forecast_variant(
            panel, features, folds, main_bundles,
            variant_id="B23_STABLE_COST_AWARE_RESIDUAL_TREND",
            minimum_edge_bps=4.8),
        "permuted_labels": _run_forecast_variant(
            panel, features, folds, permuted_bundles,
            variant_id="PLACEBO_PERMUTED_LABELS"),
    }
    base_metrics = {
        name: _metrics(result, panel, folds)
        for name, result in base_results.items()}
    scenario_metrics = {
        name: _metrics(result, panel, folds)
        for name, result in scenario_results.items()}
    main = base_metrics["B23_STABLE_COST_AWARE_RESIDUAL_TREND"]
    pbo_input = {
        name: {
            "per_fold_net": {
                fold: row["net_pnl_usdt"]
                for fold, row in metrics["per_fold"].items()}}
        for name, metrics in base_metrics.items()}
    pbo = independent_pbo(pbo_input)
    reconciliation = _reconcile(
        base_results["B23_STABLE_COST_AWARE_RESIDUAL_TREND"])
    x2_floor = (
        -0.25 * main["net_pnl_usdt"]
        if main["net_pnl_usdt"] > 0 else 0.0)
    criteria = {
        "gross_positive": main["gross_usdt"] > 0,
        "net_base_positive": main["net_pnl_usdt"] > 0,
        "expectancy_strictly_positive": main["expectancy_usdt"] > 0,
        "profit_factor_strictly_above": main["profit_factor"] > 1.0,
        "minimum_positive_fold_share":
            main["fold_positive_share"] >= 0.60,
        "pbo_maximum":
            pbo["probability_of_backtest_overfitting_proxy"] <= 0.50,
        "minimum_round_trips": main["round_trips"] >= 60,
        "maximum_round_trips": main["round_trips"] <= 2_000,
        "maximum_drawdown_fraction":
            main["maximum_drawdown_fraction"] <= 0.08,
        "net_without_best_symbol_positive":
            main["net_without_best_symbol"] > 0,
        "symbol_concentration_hhi_maximum":
            main["symbol_concentration_hhi"] <= 0.40,
        "net_without_best_month_positive":
            main["net_without_best_month"] > 0,
        "costs_x1_5_positive":
            scenario_metrics["costs_x1_5"]["net_pnl_usdt"] > 0,
        "costs_x2_minimum_fraction_of_base":
            scenario_metrics["costs_x2"]["net_pnl_usdt"] >= x2_floor,
        "both_parameter_neighbors_positive": (
            scenario_metrics["neighbor_edge_minus20pct"]["net_pnl_usdt"] > 0
            and scenario_metrics[
                "neighbor_edge_plus20pct"]["net_pnl_usdt"] > 0),
        "main_beats_simple_baseline": (
            main["net_pnl_usdt"]
            > base_metrics[
                "BASELINE_24H_CROSS_SECTIONAL_MOMENTUM"]["net_pnl_usdt"]),
        "both_ablations_do_not_dominate_main": all(
            main["net_pnl_usdt"] >= base_metrics[name]["net_pnl_usdt"]
            for name in (
                "ABLATION_NO_RESIDUAL_FEATURES",
                "ABLATION_NO_SIGN_STABILITY")),
        "permuted_labels_not_positive":
            scenario_metrics["permuted_labels"]["net_pnl_usdt"] <= 0,
        "ledger_reconciled": (
            reconciliation["maximum_trade_identity_error"] <= 1e-9),
        "zero_causal_or_governance_violations": (
            reconciliation["all_entries_next_bar"]
            and reconciliation["all_discretionary_exits_next_bar"]),
    }
    passed = all(criteria.values())
    state = "B23_TRAIN_PASS" if passed else "B23_NO_PASS"
    summary = {
        "schema": "b23-train-campaign-v1",
        "state": state,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "TRAIN_ONLY",
        "sealed_splits_opened": [],
        "dataset": {
            "dataset_id": panel.dataset_id,
            "manifest_sha256": panel.manifest_sha256,
            "bars": panel.bars,
            "folds": len(folds),
        },
        "freeze": {
            "protocol_sha256": protocol_hash,
            "cost_surface_sha256": cost_hash,
            "protocol_file_sha256": _sha256(protocol_path),
            "cost_surface_file_sha256": _sha256(cost_path),
            "preregistration_commit": "84d340d",
        },
        "base_variants": base_metrics,
        "scenarios": scenario_metrics,
        "pbo": pbo,
        "criteria": criteria,
        "all_train_criteria_passed": passed,
        "validation_opened": False,
        "test_opened": False,
        "shadow_created": False,
        "demo_created": False,
        "profitable_strategy_demonstrated": False,
        "mainnet_authenticated": False,
        "real_money": False,
    }
    ledgers = {
        **{
            f"base_{name}": _serialize_run(result, base_metrics[name])
            for name, result in base_results.items()},
        **{
            f"scenario_{name}":
                _serialize_run(result, scenario_metrics[name])
            for name, result in scenario_results.items()},
    }
    return summary, ledgers

