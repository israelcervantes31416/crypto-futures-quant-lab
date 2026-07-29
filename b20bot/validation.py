"""Causal B20 diagnostics on already-consumed Track-B history.

This module is deliberately labelled KNOWN_HISTORICAL_DEVELOPMENT.  It checks
temporal mechanics and robustness; it cannot establish clean OOS alpha.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from b12alpha.signals import trailing_extremes
from b13bot import development

from .config import load_config
from .config import runtime_root

LABEL = "KNOWN_HISTORICAL_DEVELOPMENT"
ENGINE_IDS = (
    "MOMENTUM_MULTI_HORIZON",
    "BREAKOUT_AFTER_COMPRESSION",
    "CROSS_SECTIONAL_RELATIVE_MOMENTUM",
    "REGIME_CONDITIONAL_MEAN_REVERSION",
    "FUNDING_BASIS_OPEN_INTEREST",
    "LIQUIDATION_EXPANSION",
    "ORDER_FLOW_IMBALANCE_MICROPRICE",
    "BTC_ETH_PROPAGATION",
)
CHAMPION_FEATURES = ENGINE_IDS[:4]


@dataclass(frozen=True)
class Fold:
    test_start: int
    test_end: int
    train_cutoff: int
    purge: int
    embargo: int

    def to_dict(self) -> dict:
        return {
            "test_start": self.test_start,
            "test_end": self.test_end,
            "train_cutoff": self.train_cutoff,
            "purge": self.purge,
            "embargo": self.embargo,
        }


def purged_folds(n: int, *, warmup=672, minimum_train=3840,
                 count=8, purge=96, embargo=96,
                 maximum_horizon=32) -> list[Fold]:
    start = max(int(warmup), int(minimum_train)) + int(
        purge) + int(embargo) + int(maximum_horizon)
    if start >= n - count:
        raise ValueError("insufficient history for purged walk-forward")
    edges = np.linspace(start, n - maximum_horizon, count + 1, dtype=int)
    folds = []
    for left, right in zip(edges[:-1], edges[1:]):
        cutoff = int(left) - purge - embargo - maximum_horizon
        folds.append(Fold(
            int(left), int(right), int(cutoff),
            int(purge), int(embargo)))
    return folds


def assert_causal_folds(folds: list[Fold], *, maximum_horizon=32) -> None:
    prior_end = -1
    for fold in folds:
        if fold.train_cutoff + fold.purge + fold.embargo + maximum_horizon \
                > fold.test_start:
            raise ValueError("purge/embargo boundary is not causal")
        if fold.test_start < prior_end:
            raise ValueError("walk-forward test folds overlap")
        if fold.test_end <= fold.test_start:
            raise ValueError("empty walk-forward fold")
        prior_end = fold.test_end


def _return(close: np.ndarray, bars: int) -> np.ndarray:
    result = np.full_like(close, np.nan, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        result[bars:] = np.log(close[bars:] / close[:-bars])
    return result


def _forward_return(close: np.ndarray, bars: int) -> np.ndarray:
    result = np.full_like(close, np.nan, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        result[:-bars] = close[bars:] / close[:-bars] - 1.0
    return result


def _cross_sectional_score(value: np.ndarray) -> np.ndarray:
    score = np.zeros_like(value, dtype=float)
    for row_index in range(value.shape[0]):
        row = value[row_index]
        valid = np.isfinite(row)
        count = int(np.sum(valid))
        if count < 2:
            continue
        order = np.argsort(row[valid], kind="stable")
        ranks = np.empty(count, dtype=float)
        ranks[order] = np.arange(count, dtype=float)
        score[row_index, valid] = (
            ranks / max(count - 1, 1) * 2.0 - 1.0)
    return score


def build_historical_features(context: dict, symbols: list[str]) -> dict:
    mats = context["mats"]
    close = mats["close"]
    available = context["active"] & np.isfinite(close)
    r8, r16, r32 = (_return(close, bars) for bars in (8, 16, 32))
    rv = np.asarray(context["F"]["rv24"], dtype=float)
    scale = np.maximum(rv * math.sqrt(16.0), 1e-6)
    momentum = np.clip(
        np.nan_to_num((r16 + 0.5 * r32) / scale), -4, 4) / 4
    high, low = trailing_extremes(
        mats["high"], mats["low"], 96)
    breakout = np.zeros_like(close)
    breakout[close > high] = 1.0
    breakout[close < low] = -1.0
    relative = _cross_sectional_score(r16)
    mean_reversion = np.clip(
        -np.nan_to_num(r8 / np.maximum(rv * math.sqrt(8), 1e-6)),
        -4, 4) / 4
    mean_reversion[np.abs(momentum) > 0.45] = 0.0
    premium = np.nan_to_num(mats["premium_close"])
    funding = np.nan_to_num(mats["funding_applied"])
    derivatives = np.clip(
        -(premium + funding) * 250.0, -1, 1)
    liquidation = np.zeros_like(close)
    order_flow = np.zeros_like(close)
    btc = symbols.index("BTCUSDT")
    eth = symbols.index("ETHUSDT")
    factors = np.column_stack((r8[:, btc], r8[:, eth]))
    factor_count = np.sum(np.isfinite(factors), axis=1)
    factor_sum = np.nansum(factors, axis=1)
    factor_mean = np.divide(
        factor_sum, factor_count,
        out=np.zeros_like(factor_sum), where=factor_count > 0)
    market_lag = np.roll(factor_mean, 1)
    market_lag[0] = 0.0
    propagation = np.clip(
        market_lag[:, None] * np.nan_to_num(context["F"]["beta"])
        / np.maximum(rv, 1e-6), -1, 1)
    values = {
        ENGINE_IDS[0]: momentum,
        ENGINE_IDS[1]: breakout,
        ENGINE_IDS[2]: relative,
        ENGINE_IDS[3]: mean_reversion,
        ENGINE_IDS[4]: derivatives,
        ENGINE_IDS[5]: liquidation,
        ENGINE_IDS[6]: order_flow,
        ENGINE_IDS[7]: propagation,
    }
    for value in values.values():
        value[~available] = 0.0
    return values


def _ridge_fit(x: np.ndarray, y: np.ndarray,
               ridge=1e-3) -> np.ndarray:
    design = np.column_stack((np.ones(x.shape[0]), x))
    penalty = np.eye(design.shape[1]) * float(ridge)
    penalty[0, 0] = 0.0
    return np.linalg.solve(
        design.T @ design + penalty, design.T @ y)


def _predict(design: np.ndarray, coefficients: np.ndarray) -> np.ndarray:
    return coefficients[0] + design @ coefficients[1:]


def _maximum_drawdown(returns: list[float]) -> float:
    if not returns:
        return 0.0
    equity = np.cumprod(1.0 + np.asarray(returns, dtype=float))
    peak = np.maximum.accumulate(equity)
    return float(np.max((peak - equity) / np.maximum(peak, 1e-12)))


def _evaluate(features: dict, close: np.ndarray, active: np.ndarray,
              folds: list[Fold], symbols: list[str], opens: np.ndarray,
              *, feature_names=CHAMPION_FEATURES,
              threshold_multiplier=1.0, cost_multiplier=1.0,
              excluded_symbol: str | None = None) -> dict:
    horizon = 16
    forward = _forward_return(close, horizon)
    base_round_trip_cost = 0.0012 * float(cost_multiplier)
    safety_threshold = (
        2.0 * base_round_trip_cost * float(threshold_multiplier))
    decision_grid = np.arange(672, close.shape[0] - horizon, horizon)
    returns: list[float] = []
    fold_returns = []
    per_symbol = np.zeros(len(symbols), dtype=float)
    long_gross = short_gross = 0.0
    trades = 0
    predictions = []
    outcomes = []
    high_vol_returns = []
    low_vol_returns = []
    market_vol = np.median(
        np.nan_to_num(np.abs(_return(close, 1)), nan=0.0),
        axis=1)
    vol_cut = float(np.nanmedian(market_vol))
    for fold in folds:
        train_times = decision_grid[decision_grid < fold.train_cutoff]
        test_times = decision_grid[
            (decision_grid >= fold.test_start)
            & (decision_grid < fold.test_end)]
        x_train = np.stack(
            [features[name][train_times] for name in feature_names],
            axis=-1).reshape(-1, len(feature_names))
        y_train = forward[train_times].reshape(-1)
        mask = (
            active[train_times].reshape(-1)
            & np.isfinite(y_train)
            & np.all(np.isfinite(x_train), axis=1))
        if int(np.sum(mask)) < 1000:
            fold_returns.append(0.0)
            continue
        coefficients = _ridge_fit(x_train[mask], y_train[mask])
        fold_account = []
        for decision_time in test_times:
            candidates = np.nonzero(
                active[decision_time]
                & np.isfinite(forward[decision_time]))[0]
            if excluded_symbol is not None:
                candidates = candidates[
                    candidates != symbols.index(excluded_symbol)]
            if candidates.size == 0:
                continue
            x_test = np.column_stack([
                features[name][decision_time, candidates]
                for name in feature_names])
            predicted = _predict(x_test, coefficients)
            eligible = np.nonzero(
                np.abs(predicted) > safety_threshold)[0]
            if eligible.size == 0:
                continue
            chosen_local = eligible[
                np.argsort(
                    -np.abs(predicted[eligible]),
                    kind="stable")[:5]]
            chosen = candidates[chosen_local]
            weights = np.full(chosen.size, 1.0 / chosen.size)
            signed = np.sign(predicted[chosen_local])
            gross_vector = signed * forward[decision_time, chosen]
            gross = float(np.sum(weights * gross_vector))
            cost = base_round_trip_cost
            net = gross - cost
            fold_account.append(net)
            returns.append(net)
            trades += int(chosen.size)
            contribution = weights * (
                gross_vector - base_round_trip_cost)
            per_symbol[chosen] += contribution
            long_gross += float(np.sum(
                weights[signed > 0] * gross_vector[signed > 0]))
            short_gross += float(np.sum(
                weights[signed < 0] * gross_vector[signed < 0]))
            predictions.extend(predicted[chosen_local].tolist())
            outcomes.extend(
                forward[decision_time, chosen].tolist())
            target = (
                high_vol_returns
                if market_vol[decision_time] >= vol_cut
                else low_vol_returns)
            target.append(net)
        fold_returns.append(
            float(np.prod(1.0 + np.asarray(fold_account)) - 1.0)
            if fold_account else 0.0)
    total = (
        float(np.prod(1.0 + np.asarray(returns)) - 1.0)
        if returns else 0.0)
    dominant = int(np.argmax(np.abs(per_symbol)))
    pred = np.asarray(predictions)
    actual = np.asarray(outcomes)
    directional_accuracy = (
        float(np.mean(np.sign(pred) == np.sign(actual)))
        if pred.size else 0.0)
    return {
        "net_return": total,
        "max_drawdown": _maximum_drawdown(returns),
        "decision_periods": len(returns),
        "instrument_round_trips": trades,
        "fold_returns": fold_returns,
        "positive_fold_fraction": (
            float(np.mean(np.asarray(fold_returns) > 0))),
        "long_gross_return": long_gross,
        "short_gross_return": short_gross,
        "directional_accuracy": directional_accuracy,
        "turnover_notional": float(trades),
        "dominant_symbol": symbols[dominant],
        "dominant_symbol_contribution": float(per_symbol[dominant]),
        "per_symbol_contribution": {
            symbol: float(value)
            for symbol, value in zip(symbols, per_symbol)},
        "regime": {
            "HIGH_VOL_NET": (
                float(np.prod(1 + np.asarray(high_vol_returns)) - 1)
                if high_vol_returns else 0.0),
            "LOW_VOL_NET": (
                float(np.prod(1 + np.asarray(low_vol_returns)) - 1)
                if low_vol_returns else 0.0),
        },
        "round_trip_cost": base_round_trip_cost,
        "safety_threshold": safety_threshold,
    }


def run_known_historical_validation() -> dict:
    config = load_config()
    bundle = development.load_known_history()
    context = development.build_context(bundle)
    symbols = list(bundle["symbols"])
    folds = purged_folds(context["mats"]["close"].shape[0])
    assert_causal_folds(folds)
    features = build_historical_features(context, symbols)
    base = _evaluate(
        features, context["mats"]["close"], context["active"],
        folds, symbols, context["mats"]["opens"])
    dominant = base["dominant_symbol"]
    robustness = {
        "costs_x1_5": _evaluate(
            features, context["mats"]["close"], context["active"],
            folds, symbols, context["mats"]["opens"],
            cost_multiplier=1.5),
        "threshold_x0_8": _evaluate(
            features, context["mats"]["close"], context["active"],
            folds, symbols, context["mats"]["opens"],
            threshold_multiplier=0.8),
        "threshold_x1_2": _evaluate(
            features, context["mats"]["close"], context["active"],
            folds, symbols, context["mats"]["opens"],
            threshold_multiplier=1.2),
        "exclude_dominant": _evaluate(
            features, context["mats"]["close"], context["active"],
            folds, symbols, context["mats"]["opens"],
            excluded_symbol=dominant),
    }
    economic_checks = {
        "net_positive": base["net_return"] > 0,
        "drawdown_at_most_10pct": base["max_drawdown"] <= 0.10,
        "positive_fold_fraction_at_least_70pct": (
            base["positive_fold_fraction"] >= 0.70),
        "long_gross_positive": base["long_gross_return"] > 0,
        "short_gross_positive": base["short_gross_return"] > 0,
        "costs_x1_5_net_positive": (
            robustness["costs_x1_5"]["net_return"] > 0),
    }
    ablation = {}
    for engine_id in ENGINE_IDS:
        if engine_id in CHAMPION_FEATURES:
            retained = tuple(
                name for name in CHAMPION_FEATURES
                if name != engine_id)
            result = _evaluate(
                features, context["mats"]["close"],
                context["active"], folds, symbols,
                context["mats"]["opens"], feature_names=retained)
            ablation[engine_id] = {
                "status": "EVALUATED_KNOWN_HISTORICAL",
                "net_return": result["net_return"],
                "delta_vs_base": result["net_return"] - base["net_return"],
            }
        else:
            available = engine_id in {
                "FUNDING_BASIS_OPEN_INTEREST",
                "BTC_ETH_PROPAGATION"}
            ablation[engine_id] = {
                "status": (
                    "SHADOW_ONLY_PARTIAL_HISTORICAL_INPUT"
                    if available
                    else "SHADOW_ONLY_NO_HISTORICAL_INPUT"),
                "net_return": None, "delta_vs_base": None,
            }
    compact_source = json.dumps({
        "dataset_id": bundle["dataset_id"],
        "folds": [fold.to_dict() for fold in folds],
        "engines": ENGINE_IDS,
        "config_version": config["version"],
    }, sort_keys=True, separators=(",", ":")).encode()
    return {
        "schema": "b20-known-historical-validation-v1",
        "classification": "B20_KNOWN_HISTORICAL_DIAGNOSTIC_COMPLETE",
        "data_label": LABEL,
        "clean_oos_claim": False,
        "economic_evidence_credit": False,
        "profitable_strategy_demonstrated": False,
        "dataset_id": bundle["dataset_id"],
        "symbols": symbols,
        "bars_15m": int(context["mats"]["close"].shape[0]),
        "walk_forward": {
            "scheme": "EXPANDING_PURGED_EMBARGOED",
            "folds": [fold.to_dict() for fold in folds],
            "purge_bars_15m": 96,
            "embargo_bars_15m": 96,
            "maximum_horizon_bars_15m": 32,
            "causal_boundary_check": "PASS",
        },
        "champion_features": list(CHAMPION_FEATURES),
        "challengers_excluded_from_champion_fit": list(
            ENGINE_IDS[len(CHAMPION_FEATURES):]),
        "base": base,
        "robustness": robustness,
        "economic_diagnostic_gate": {
            "status": (
                "PASS" if all(economic_checks.values()) else "FAIL"),
            "checks": economic_checks,
            "failed": sorted(
                name for name, passed in economic_checks.items()
                if not passed),
            "authorizes_demo": False,
        },
        "ablation": ablation,
        "source_definition_sha256": hashlib.sha256(
            compact_source).hexdigest(),
        "limitations": [
            "All history was already consumed in development.",
            "No clean OOS inference is permitted.",
            "Open interest, liquidations and L2 microstructure are not "
            "reconstructed when absent.",
            "Results diagnose mechanics and robustness, not future profit.",
        ],
    }


def run_and_write(root: Path | None = None) -> dict:
    result = run_known_historical_validation()
    root = Path(root or runtime_root())
    path = root / "validation" / "known-historical-validation.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(result, indent=1, sort_keys=True) + "\n",
        encoding="utf-8", newline="\n")
    os.replace(temporary, path)
    return {
        "status": "COMPLETE",
        "classification": result["classification"],
        "artifact": str(path),
        "dataset_id": result["dataset_id"],
        "symbols": len(result["symbols"]),
        "bars_15m": result["bars_15m"],
        "folds": len(result["walk_forward"]["folds"]),
        "base": {
            key: result["base"][key]
            for key in (
                "net_return", "max_drawdown", "decision_periods",
                "instrument_round_trips", "positive_fold_fraction",
                "long_gross_return", "short_gross_return",
                "directional_accuracy", "dominant_symbol")},
        "costs_x1_5_net_return": result[
            "robustness"]["costs_x1_5"]["net_return"],
        "economic_diagnostic_gate": result[
            "economic_diagnostic_gate"]["status"],
        "profitable_strategy_demonstrated": False,
    }
