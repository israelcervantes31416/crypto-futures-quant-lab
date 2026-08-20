"""Independent B22 audit with a second ledger/metrics implementation."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from b21_3bot.risk_analytics import PortfolioRiskAnalytics
from b22lab.backtest import BacktestConfig, BacktestResult, MarketView, run_backtest
from b22lab.candidates import CANDIDATE_REGISTRY
from b22lab.costs import (
    CostModel, funding_cost_fraction, quantize_quantity)
from b22lab.data import forward_return, load_train_panel
from b22lab.evaluate import evaluate_candidate, fit_fold_models
from b22lab.features import build_features
from b22lab.forecast import (
    fit_forecast, information_coefficient, stack_features)
from b22lab.metrics import compute_metrics, fold_metrics
from b22lab.policies import IncumbentPolicy
from b22lab.protocol import build_folds, protocol_payload, protocol_sha256

ROOT = Path(__file__).resolve().parents[1]
B22_EVIDENCE = ROOT / "docs/gates/b22/evidence"
M15_MS = 900_000


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _month(panel, index: int) -> str:
    return datetime.fromtimestamp(
        int(panel.opens[index]) / 1000,
        timezone.utc).strftime("%Y-%m")


def _stitch_incumbent(panel, features, folds, *, contiguous: bool) -> dict:
    config = BacktestConfig()
    if contiguous:
        result = run_backtest(
            panel, features, IncumbentPolicy(), config=config,
            first_bar=folds[0].evaluation_start,
            last_bar=folds[-1].evaluation_end)
    else:
        trades = []
        curves = []
        bars = []
        decisions = abstentions = 0
        rejected = {}
        equity = config.initial_equity
        for fold in folds:
            local = run_backtest(
                panel, features, IncumbentPolicy(),
                config=BacktestConfig(
                    **{**config.__dict__, "initial_equity": equity}),
                first_bar=fold.evaluation_start,
                last_bar=fold.evaluation_end)
            trades.extend(local.trades)
            curves.append(local.equity_curve)
            bars.append(local.bar_index)
            decisions += local.decisions
            abstentions += local.abstentions
            for key, value in local.rejected.items():
                rejected[key] = rejected.get(key, 0) + value
            if local.equity_curve.size:
                equity = float(local.equity_curve[-1])
        result = BacktestResult(
            trades=trades,
            equity_curve=np.concatenate(curves),
            bar_index=np.concatenate(bars),
            decisions=decisions,
            abstentions=abstentions,
            rejected=rejected)
    metrics = compute_metrics(
        result, panel, initial_equity=config.initial_equity)
    metrics.update(fold_metrics(
        result, panel, folds, initial_equity=config.initial_equity))
    gross = sum(trade.gross_usdt for trade in result.trades)
    notional = sum(
        abs(trade.quantity * trade.entry_price)
        for trade in result.trades)
    metrics.update({
        "gross_usdt": float(gross),
        "gross_bps_per_round_trip": (
            float(gross / notional * 10_000) if notional else 0.0),
        "cost_bps_per_round_trip": (
            float(sum(
                trade.fees_usdt + trade.slippage_usdt + trade.funding_usdt
                for trade in result.trades) / notional * 10_000)
            if notional else 0.0),
    })
    return {"result": result, "metrics": metrics}


def independent_trade_audit(result, panel, features, folds) -> dict:
    """Recompute economics without calling ``b22lab.metrics``."""
    view = MarketView(panel, features)
    costs = CostModel()
    nets = []
    by_symbol = {}
    by_month = {}
    per_fold = {fold.index: 0.0 for fold in folds}
    maximum_identity_error = 0.0
    maximum_fee_error = 0.0
    maximum_slippage_error = 0.0
    maximum_funding_error = 0.0
    stop_price_errors = []
    quantization_failures = []
    for trade in result.trades:
        identity = (
            trade.gross_usdt - trade.fees_usdt
            - trade.slippage_usdt - trade.funding_usdt)
        maximum_identity_error = max(
            maximum_identity_error, abs(identity - trade.net_usdt))
        entry_notional = trade.quantity * trade.entry_price
        exit_notional = trade.quantity * trade.exit_price
        expected_fee = (
            entry_notional + exit_notional) * costs.fee_fraction()
        maximum_fee_error = max(
            maximum_fee_error, abs(expected_fee - trade.fees_usdt))
        expected_slippage = (
            entry_notional * float(costs.slippage_fraction(
                view.spread_bps[
                    trade.entry_index,
                    view.symbol_index[trade.symbol]]))
            + exit_notional * float(costs.slippage_fraction(
                view.spread_bps[
                    trade.exit_index,
                    view.symbol_index[trade.symbol]])))
        maximum_slippage_error = max(
            maximum_slippage_error,
            abs(expected_slippage - trade.slippage_usdt))
        expected_funding = entry_notional * funding_cost_fraction(
            panel.field("funding_applied"),
            entry_index=trade.entry_index,
            exit_index=trade.exit_index,
            column=view.symbol_index[trade.symbol],
            side=trade.side)
        maximum_funding_error = max(
            maximum_funding_error,
            abs(expected_funding - trade.funding_usdt))
        if quantize_quantity(trade.quantity) != trade.quantity:
            quantization_failures.append(asdict(trade))
        if trade.exit_reason == "STOP":
            column = view.symbol_index[trade.symbol]
            sized = PortfolioRiskAnalytics.size(
                equity=5_000.0,
                price=trade.entry_price,
                risk_fraction=0.0035,
                volatility_15m=float(
                    view.volatility[trade.entry_index, column]),
                maximum_notional_fraction=0.125,
                quote_volume_15m=float(
                    view.quote_volume[trade.entry_index, column]),
                liquidity_participation_cap=0.001)
            expected_stop = trade.entry_price * (
                1.0 - float(sized["stop_fraction"])
                if trade.side > 0
                else 1.0 + float(sized["stop_fraction"]))
            stop_price_errors.append(
                abs(expected_stop - trade.exit_price))
        net = float(trade.net_usdt)
        nets.append(net)
        by_symbol[trade.symbol] = by_symbol.get(trade.symbol, 0.0) + net
        month = _month(panel, trade.exit_index)
        by_month[month] = by_month.get(month, 0.0) + net
        for fold in folds:
            if fold.evaluation_start <= trade.entry_index < fold.evaluation_end:
                per_fold[fold.index] += net
                break
    values = np.asarray(nets, dtype=np.float64)
    wins = values[values > 0]
    losses = values[values < 0]
    positive_symbol = np.asarray(
        [value for value in by_symbol.values() if value > 0],
        dtype=np.float64)
    hhi = (
        float(np.sum((positive_symbol / positive_symbol.sum()) ** 2))
        if positive_symbol.size and positive_symbol.sum() > 0 else 0.0)
    return {
        "net_pnl_usdt": float(values.sum()) if values.size else 0.0,
        "expectancy_usdt": float(values.mean()) if values.size else 0.0,
        "profit_factor": (
            float(wins.sum() / abs(losses.sum()))
            if losses.size and losses.sum() != 0 else 0.0),
        "round_trips": int(values.size),
        "per_fold_net": per_fold,
        "fold_positive_share": (
            sum(value > 0 for value in per_fold.values()) / len(folds)),
        "net_by_symbol": by_symbol,
        "net_by_month": by_month,
        "symbol_concentration_hhi": hhi,
        "best_symbol": (
            max(by_symbol, key=by_symbol.get) if by_symbol else None),
        "best_month": (
            max(by_month, key=by_month.get) if by_month else None),
        "maximum_net_identity_error": maximum_identity_error,
        "maximum_fee_recalculation_error": maximum_fee_error,
        "maximum_slippage_recalculation_error": maximum_slippage_error,
        "maximum_funding_recalculation_error": maximum_funding_error,
        "maximum_stop_price_error": (
            max(stop_price_errors) if stop_price_errors else 0.0),
        "quantization_failures": len(quantization_failures),
    }


def independent_pbo(candidate_audits: dict) -> dict:
    names = sorted(candidate_audits)
    folds = sorted(next(iter(
        candidate_audits.values()))["per_fold_net"])
    trials = []
    for held_out in folds:
        train_net = {
            name: sum(
                value for fold, value in
                candidate_audits[name]["per_fold_net"].items()
                if int(fold) != int(held_out))
            for name in names}
        selected = max(names, key=lambda name: train_net[name])
        held_values = {
            name: float(candidate_audits[name]["per_fold_net"][held_out])
            for name in names}
        median = float(np.median(list(held_values.values())))
        below = held_values[selected] <= median
        trials.append({
            "held_out_fold": int(held_out),
            "selected": selected,
            "selected_train_net": float(train_net[selected]),
            "selected_held_out_net": held_values[selected],
            "held_out_median": median,
            "below_or_equal_median": bool(below),
        })
    return {
        "method": "LEAVE_ONE_FOLD_OUT_SELECTION_RANK",
        "trials": trials,
        "probability_of_backtest_overfitting_proxy": float(
            sum(row["below_or_equal_median"] for row in trials)
            / len(trials)),
    }


def leakage_sentinels(panel, features, folds) -> dict:
    """Permutation and future-shift checks on the registered main B22 model."""
    spec = CANDIDATE_REGISTRY[0]
    names = tuple(
        name for block in spec.feature_blocks
        for name in __import__(
            "b22lab.candidates", fromlist=["FEATURE_BLOCKS"]
        ).FEATURE_BLOCKS[block])
    horizon = 92
    target = forward_return(panel.field("close"), bars_ahead=horizon)
    eligibility = panel.universe_mask() & np.isfinite(panel.field("close"))
    rng = np.random.default_rng(20260728)
    causal_ics = []
    future_ics = []
    permutation_ics = []
    permutation_positive_lcb = 0
    future_features = {
        name: np.vstack([
            matrix[4:],
            np.full((4, matrix.shape[1]), np.nan)])
        for name, matrix in features.items()}
    for fold in folds:
        causal = fit_forecast(
            features, target, names=names,
            calibration_slice=slice(0, fold.calibration_end),
            horizon_bars=horizon, eligibility=eligibility)
        future = fit_forecast(
            future_features, target, names=names,
            calibration_slice=slice(0, fold.calibration_end),
            horizon_bars=horizon, eligibility=eligibility)
        shuffled = target.copy().reshape(-1)
        finite = np.flatnonzero(np.isfinite(shuffled))
        shuffled[finite] = shuffled[rng.permutation(finite)]
        shuffled = shuffled.reshape(target.shape)
        permuted = fit_forecast(
            features, shuffled, names=names,
            calibration_slice=slice(0, fold.calibration_end),
            horizon_bars=horizon, eligibility=eligibility)
        window = slice(fold.evaluation_start, fold.evaluation_end)
        x = stack_features(features, names, window)
        xf = stack_features(future_features, names, window)
        realised = target[window].reshape(-1)
        eligible = eligibility[window].reshape(-1)
        valid = (
            np.isfinite(x).all(axis=1)
            & np.isfinite(realised) & eligible)
        valid_future = (
            np.isfinite(xf).all(axis=1)
            & np.isfinite(realised) & eligible)
        causal_ics.append(information_coefficient(
            causal.predict(x)[valid], realised[valid]))
        future_ics.append(information_coefficient(
            future.predict(xf)[valid_future], realised[valid_future]))
        permutation_ics.append(information_coefficient(
            permuted.predict(x)[valid], realised[valid]))
        lower = permuted.lower_bound(permuted.predict(x))
        permutation_positive_lcb += int(np.sum(
            (lower[valid] - 0.0013 - 0.0004) > 0))
    return {
        "horizon_bars": horizon,
        "causal_ic_mean": float(np.mean(causal_ics)),
        "future_shift_one_hour_ic_mean": float(np.mean(future_ics)),
        "permuted_label_ic_mean": float(np.mean(permutation_ics)),
        "permuted_positive_net_lcb_observations":
            permutation_positive_lcb,
        "future_shift_improves_information": (
            float(np.mean(future_ics)) > float(np.mean(causal_ics))),
        "permutation_collapses_information": (
            abs(float(np.mean(permutation_ics))) < 0.01),
    }


def run_b22_audit() -> dict:
    panel = load_train_panel()
    features, registry = build_features(panel)
    folds = build_folds(
        first_evaluable_index=panel.evaluation_index,
        total_bars=panel.bars)
    protocol = protocol_payload(folds)
    published_incumbent = json.loads(
        (B22_EVIDENCE / "B22_INCUMBENT_BENCHMARK.json").read_text(
            encoding="utf-8"))
    published_candidates = json.loads(
        (B22_EVIDENCE / "B22_CANDIDATE_RESULTS.json").read_text(
            encoding="utf-8"))
    incumbent_contiguous = _stitch_incumbent(
        panel, features, folds, contiguous=True)
    incumbent_comparable = _stitch_incumbent(
        panel, features, folds, contiguous=False)
    reproduced = {}
    independent = {}
    for spec in CANDIDATE_REGISTRY:
        result = evaluate_candidate(panel, features, spec, folds)
        reproduced[spec.candidate_id] = result
        independent[spec.candidate_id] = independent_trade_audit(
            result["result"], panel, features, folds)
    pbo = independent_pbo(independent)
    published_base = {
        name: value["metrics"]
        for name, value in published_candidates["candidates"].items()}
    exact_candidate_reproduction = all(
        abs(
            reproduced[name]["metrics"]["net_pnl_usdt"]
            - published_base[name]["net_pnl_usdt"]) <= 1e-9
        and reproduced[name]["metrics"]["round_trips"]
        == published_base[name]["round_trips"]
        for name in reproduced)
    metrics_path_matches = all(
        abs(
            independent[name]["net_pnl_usdt"]
            - reproduced[name]["metrics"]["net_pnl_usdt"]) <= 1e-9
        and abs(
            independent[name]["profit_factor"]
            - reproduced[name]["metrics"]["profit_factor"]) <= 1e-9
        and independent[name]["round_trips"]
        == reproduced[name]["metrics"]["round_trips"]
        for name in reproduced)
    published_inc = published_incumbent[
        "runs"]["INCUMBENT_B21_3_3"]["costs_x1.0"]
    missing_candidate_criteria = sorted(
        set(protocol["promotion_criteria"])
        - set(next(iter(
            published_candidates["candidates"].values()
        ))["frozen_criteria"]))
    leakage = leakage_sentinels(panel, features, folds)
    defects = [
        {
            "id": "B22-AUDIT-001",
            "severity": "MATERIAL",
            "finding": (
                "incumbent benchmark includes bars between evaluation folds "
                "while challengers exclude them"),
            "published_incumbent_evaluated_bars":
                int(published_inc["evaluated_bars"]),
            "candidate_evaluated_bars": int(
                next(iter(reproduced.values()))[
                    "metrics"]["evaluated_bars"]),
            "extra_bars": int(
                published_inc["evaluated_bars"]
                - next(iter(reproduced.values()))[
                    "metrics"]["evaluated_bars"]),
            "published_incumbent_round_trips":
                int(published_inc["round_trips"]),
            "incumbent_round_trips_inside_folds": int(
                incumbent_comparable["metrics"]["round_trips"]),
        },
        {
            "id": "B22-AUDIT-002",
            "severity": "MATERIAL",
            "finding": (
                "base engine fills an entry on the same bar close that "
                "generated the decision; next-bar execution is only an "
                "adverse scenario, not the base causal contract"),
            "base_entry_delay_bars":
                BacktestConfig().entry_delay_bars,
            "required_for_b23": 1,
        },
        {
            "id": "B22-AUDIT-003",
            "severity": "MATERIAL",
            "finding": (
                "several frozen promotion criteria are not evaluated in each "
                "candidate verdict"),
            "missing_candidate_criteria": missing_candidate_criteria,
        },
    ]
    if not leakage["permutation_collapses_information"]:
        defects.append({
            "id": "B22-AUDIT-004",
            "severity": "MATERIAL",
            "finding": (
                "the independently permuted-label information sentinel "
                "does not collapse below the frozen tolerance"),
            "permuted_label_ic_mean":
                leakage["permuted_label_ic_mean"],
            "absolute_ic_tolerance": 0.01,
        })
    return {
        "schema": "b23-b22-independent-audit-v1",
        "state": "B22_AUDIT_INVALIDATED",
        "scope": "TRAIN_ONLY",
        "sealed_splits_opened": [],
        "dataset": {
            "dataset_id": panel.dataset_id,
            "manifest_sha256": panel.manifest_sha256,
            "bars": panel.bars,
            "last_open_ms": int(panel.opens[-1]),
            "sealed_from_ms": panel.sealed_from_ms,
            "features": len(registry),
        },
        "protocol_sha256": protocol_sha256(protocol),
        "source_hashes": {
            path.name: _sha256(path)
            for path in (
                B22_EVIDENCE / "B22_PROTOCOL_FREEZE.json",
                B22_EVIDENCE / "B22_INCUMBENT_BENCHMARK.json",
                B22_EVIDENCE / "B22_CANDIDATE_RESULTS.json",
                B22_EVIDENCE / "B22_ADVERSARIAL_AUDIT.json",
            )
        },
        "published_results_reproduced_exactly":
            exact_candidate_reproduction,
        "independent_metrics_path_matches": metrics_path_matches,
        "candidate_reproduction": {
            name: {
                "net_pnl_usdt":
                    value["metrics"]["net_pnl_usdt"],
                "gross_bps_per_round_trip":
                    value["metrics"]["gross_bps_per_round_trip"],
                "round_trips": value["metrics"]["round_trips"],
                "fold_positive_share":
                    value["metrics"]["fold_positive_share"],
                "independent": independent[name],
            }
            for name, value in reproduced.items()
        },
        "incumbent": {
            "published_contiguous_reproduction":
                incumbent_contiguous["metrics"],
            "comparable_evaluation_folds_only":
                incumbent_comparable["metrics"],
        },
        "pbo_independent": pbo,
        "pbo_published": published_candidates[
            "probability_of_backtest_overfitting_proxy"],
        "leakage_sentinels": leakage,
        "engine_checks": {
            "production_sizer_wired":
                PortfolioRiskAnalytics.__module__
                == "b21_3bot.risk_analytics",
            "stop_prices_recomputed": all(
                value["maximum_stop_price_error"] <= 1e-9
                for value in independent.values()),
            "quantity_quantization_recomputed": all(
                value["quantization_failures"] == 0
                for value in independent.values()),
            "fees_slippage_funding_recomputed": all(
                value["maximum_fee_recalculation_error"] <= 1e-9
                and value[
                    "maximum_slippage_recalculation_error"] <= 1e-9
                and value[
                    "maximum_funding_recalculation_error"] <= 1e-9
                for value in independent.values()),
            "trade_net_identities_reconciled": all(
                value["maximum_net_identity_error"] <= 1e-9
                for value in independent.values()),
        },
        "defects": defects,
        "interpretation": (
            "The published arithmetic is reproducible and its no-pass "
            "direction remains plausible, but the claimed same-protocol "
            "comparison and causal base execution are not valid.  B22 cannot "
            "serve as a promoted economic baseline without correction."),
        "profitable_strategy_demonstrated": False,
        "mainnet_authenticated": False,
        "real_money": False,
    }
