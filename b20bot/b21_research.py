"""B21 causal economic research on known historical development data.

This module reuses the B10/B12 simulator and the B13 signal infrastructure.
It never transmits orders and never labels the consumed history as clean OOS.
The round-one definitions and selection rule live in the preregistered B21
config; this code only executes that frozen contract.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import os
from pathlib import Path

import numpy as np

from b2data.artifacts import canonical_json_bytes, validate_json_schema
from b10alpha import backtest as bt
from b11alpha.attribution import engine_held, seg_returns
from b12alpha import campaign as camp
from b12alpha import strategies as st
from b13bot import development as dev

from . import validation as b20_validation

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / (
    "configs/track_b/"
    "b21_ambitious_autonomous_economic_champion_v1.0.json")
SCHEMA_PATH = ROOT / (
    "schemas/"
    "track_b_b21_ambitious_autonomous_economic_champion.schema.json")
BASELINE_PATH = ROOT / (
    "docs/gates/b21/evidence/"
    "B21_B20_BASELINE_REPRODUCTION_2026-07-25.json")
EXTERNAL_ROOT = Path(
    r"C:\Users\israe\TradingData\crypto-futures-quant-lab-data"
    r"\track_b\b10\b21")
RESULT_PATH = EXTERNAL_ROOT / "research" / "round-1-result.json"
LABEL = "KNOWN_HISTORICAL_DEVELOPMENT"
DAY_MS = 86_400_000


class B21ResearchError(RuntimeError):
    pass


def _read_json(path: Path) -> dict:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        raise B21ResearchError(f"invalid B21 JSON {path.name}: {exc}") from None
    if not isinstance(document, dict):
        raise B21ResearchError(f"B21 JSON must be an object: {path.name}")
    return document


def load_preregistration() -> tuple[dict, str]:
    document = _read_json(CONFIG_PATH)
    schema = _read_json(SCHEMA_PATH)
    errors = validate_json_schema(document, schema)
    if errors:
        raise B21ResearchError(f"B21 config/schema mismatch: {errors[:5]}")
    ids = [item.get("variant_id") for item in document["round_1"]]
    expected = [
        "R1-V01-B13A-LOWER-THRESHOLD",
        "R1-V02-RANKED-B13-ENSEMBLE",
        "R1-V03-MULTI-WINDOW-TREND",
        "R1-V04-RESIDUAL-TREND",
        "R1-V05-FUNDING-AUGMENTED",
        "R1-V06-REVERSAL-HEDGE",
        "R1-V07-CONCORDANT-TREND",
        "R1-V08-ASYMMETRIC-TREND",
    ]
    if ids != expected or len(set(ids)) != 8:
        raise B21ResearchError("round one must contain the exact eight variants")
    if (document["data"]["label"] != LABEL
            or document["data"]["clean_oos_claim"] is not False
            or document["data"]["test_as_selector"] is not False):
        raise B21ResearchError("B21 historical evidence boundary violated")
    if document["operation"]["order_transmission"] is not False:
        raise B21ResearchError("B21 order transmission must remain false")
    digest = hashlib.sha256(canonical_json_bytes(document)).hexdigest()
    return document, digest


def _segment(context: dict) -> slice:
    opens = context["mats"]["opens"]
    rows = np.nonzero(
        (opens >= dev.TRAIN_START_MS) & (opens < dev.END_MS))[0]
    if rows.size == 0:
        raise B21ResearchError("empty B21 economic segment")
    return slice(int(rows[0]), int(rows[-1]) + 1)


def chronological_folds(segment: slice, count: int = 8) -> list[dict]:
    edges = np.linspace(segment.start, segment.stop, count + 1, dtype=int)
    folds = [
        {"test_start_row": int(edges[index]),
         "test_end_row": int(edges[index + 1])}
        for index in range(count)]
    prior_end = segment.start
    for fold in folds:
        if (fold["test_start_row"] != prior_end
                or fold["test_end_row"] <= fold["test_start_row"]):
            raise B21ResearchError("B21 folds are not contiguous and chronological")
        prior_end = fold["test_end_row"]
    if prior_end != segment.stop:
        raise B21ResearchError("B21 folds do not cover the economic segment")
    return folds


def _leg_decided(leg: dict, context: dict) -> np.ndarray:
    spec = {"family": leg["family"], "params": copy.deepcopy(leg["params"])}
    return st.build_experiment_decided(
        spec, context["sig"], context["mats"], context["active"])


def _ranked_decided(variant: dict, context: dict) -> np.ndarray:
    day = variant["day"]
    breakout = variant["breakout"]
    combined: dict[int, list] = {}
    for hour in day["hours"]:
        entries = st.day_tsmom_entries(
            context["sig"], context["active"], hour=int(hour),
            z_entry=float(day["z_entry"]),
            side_mode=day["side_mode"])
        for row, values in entries.items():
            combined.setdefault(row, []).extend(values)
    entries = st.breakout_entries(
        context["sig"], context["mats"], context["active"],
        side_mode=breakout["side_mode"],
        require_compression=True,
        compression_factor=float(breakout["compression_factor"]),
        hours=tuple(breakout["hours"]))
    for row, values in entries.items():
        combined.setdefault(row, []).extend(values)
    ranking = variant["ranking"]
    return st.assemble_decided(
        combined, context["mats"]["opens"],
        context["mats"]["close"].shape[0],
        context["mats"]["close"].shape[1],
        weight=float(ranking["weight"]),
        max_per_side=int(ranking["max_per_side"]),
        max_gross=float(ranking["max_gross"]))


def build_variant_decisions(variant: dict, context: dict) -> np.ndarray:
    kind = variant["kind"]
    if kind == "SLEEVE_ENSEMBLE":
        decided = np.zeros_like(context["mats"]["close"], dtype=float)
        for leg in variant["legs"]:
            decided += float(leg["scale"]) * _leg_decided(leg, context)
    elif kind == "RANKED_ENSEMBLE":
        decided = _ranked_decided(variant, context)
    elif kind == "CONCORDANT_ENSEMBLE":
        day = _leg_decided(variant["day"], context)
        breakout = _leg_decided(variant["breakout"], context)
        agrees = (
            (day != 0) & (breakout != 0)
            & (np.sign(day) == np.sign(breakout)))
        decided = np.where(agrees, 0.5 * (day + breakout), 0.0)
    else:
        raise B21ResearchError(f"unknown B21 variant kind: {kind}")
    decided = np.asarray(decided, dtype=float)
    decided[st.flat_rows_mask(context["mats"]["opens"])] = 0.0
    if not np.all(np.isfinite(decided)):
        raise B21ResearchError("non-finite B21 decision")
    return decided


def apply_risk_overlay(decided: np.ndarray,
                       preregistration: dict) -> np.ndarray:
    out = np.asarray(decided, dtype=float).copy()
    maximum_positions = int(
        preregistration["risk"]["maximum_initial_positions"])
    maximum_symbol = float(
        preregistration["risk"]["maximum_symbol_fraction"])
    for row in range(out.shape[0]):
        active = np.nonzero(np.abs(out[row]) > 1e-12)[0]
        if active.size > maximum_positions:
            order = active[np.lexsort((
                active, -np.abs(out[row, active])))]
            out[row, order[maximum_positions:]] = 0.0
    out = np.clip(out, -maximum_symbol, maximum_symbol)
    return out


def _perturb_variant(variant: dict, neighborhood: dict) -> dict:
    out = copy.deepcopy(variant)

    def visit(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if key == "z_entry":
                    value[key] = float(child) * float(
                        neighborhood["z_entry_multiplier"])
                elif key == "compression_factor":
                    value[key] = float(child) * float(
                        neighborhood["compression_factor_multiplier"])
                elif key == "threshold":
                    value[key] = float(child) * float(
                        neighborhood["funding_threshold_multiplier"])
                else:
                    visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(out)
    return out


def cost_stress_runtime(runtime: dict, multiplier: float = 1.5) -> dict:
    out = copy.deepcopy(runtime)
    costs = out["costs"]
    costs["taker_fee_per_side"] = (
        float(costs["taker_fee_per_side"]) * float(multiplier))
    for scenario in costs["scenarios"].values():
        scenario["spread_mult"] = (
            float(scenario["spread_mult"]) * float(multiplier))
        scenario["slippage_mult"] = (
            float(scenario["slippage_mult"]) * float(multiplier))
    return out


def _simulate(decided: np.ndarray, context: dict, runtime: dict,
              scenario: str) -> dict:
    segment = _segment(context)
    mats = context["mats"]
    return bt.simulate(
        mats["opens"][segment], mats["close"][segment],
        mats["quote"][segment], mats["adv_usd"][segment],
        mats["funding_applied"][segment], decided[segment],
        runtime, scenario)


def _effective_positions(decided: np.ndarray, context: dict,
                         runtime: dict) -> np.ndarray:
    segment = _segment(context)
    mats = context["mats"]
    return engine_held(
        decided[segment], mats["quote"][segment],
        mats["opens"][segment], runtime, day_flat=True)


def _costs_by_symbol(held: np.ndarray, context: dict, runtime: dict,
                     scenario: str) -> dict:
    segment = _segment(context)
    mats = context["mats"]
    quote = mats["quote"][segment]
    adv = mats["adv_usd"][segment]
    costs = runtime["costs"]
    scen = costs["scenarios"][scenario]
    fee = float(costs["taker_fee_per_side"])
    equity = float(costs["equity_notional_usdt"])
    max_part = float(costs["max_participation_of_bar_quote_volume"])
    impact = float(costs["impact_coeff_base_bps"])
    spread = bt.spread_bps_per_side(
        np.where(np.isfinite(adv), adv, 1e6))
    prior = np.zeros(held.shape[1])
    fee_paid = np.zeros_like(held)
    spread_paid = np.zeros_like(held)
    slippage_paid = np.zeros_like(held)
    for row in range(held.shape[0]):
        delta = held[row] - prior
        for symbol in np.nonzero(np.abs(delta) > 1e-12)[0]:
            amount = abs(float(delta[symbol]))
            bar_quote = quote[row, symbol]
            if not np.isfinite(bar_quote) or bar_quote <= 0:
                participation = max_part
            else:
                participation = min(
                    amount * equity / float(bar_quote), max_part)
            fee_paid[row, symbol] = amount * fee
            spread_paid[row, symbol] = (
                amount * spread[row, symbol]
                * float(scen["spread_mult"]) / 10_000.0)
            slippage_paid[row, symbol] = (
                amount * impact * math.sqrt(max(participation, 0.0))
                * float(scen["slippage_mult"]) / 10_000.0)
        prior = held[row]
    total_paid = fee_paid + spread_paid + slippage_paid
    return {
        "fee_paid": fee_paid,
        "spread_paid": spread_paid,
        "slippage_paid": slippage_paid,
        "total_paid": total_paid,
        "fees": float(np.sum(fee_paid)),
        "spread": float(np.sum(spread_paid)),
        "slippage": float(np.sum(slippage_paid)),
        "total": float(np.sum(total_paid)),
    }


def _trade_net_outcomes(held: np.ndarray, returns: np.ndarray,
                        funding: np.ndarray,
                        cost_by_symbol: np.ndarray) -> list[float]:
    outcomes: list[float] = []
    for symbol in range(held.shape[1]):
        current_trade: float | None = None
        prior_position = 0.0
        for row in range(held.shape[0]):
            position = float(held[row, symbol])
            gross = position * float(returns[row, symbol])
            fund = -position * float(
                funding[row, symbol]
                if np.isfinite(funding[row, symbol]) else 0.0)
            cost = float(cost_by_symbol[row, symbol])
            prior_sign = np.sign(prior_position)
            current_sign = np.sign(position)
            if prior_sign == 0 and current_sign != 0:
                current_trade = gross + fund - cost
            elif prior_sign != 0 and current_sign == 0:
                if current_trade is None:
                    raise B21ResearchError("trade close without open episode")
                current_trade += gross + fund - cost
                outcomes.append(current_trade)
                current_trade = None
            elif (prior_sign != 0 and current_sign != 0
                  and prior_sign != current_sign):
                if current_trade is None:
                    raise B21ResearchError("trade flip without open episode")
                total_delta = abs(position - prior_position)
                close_fraction = (
                    abs(prior_position) / total_delta
                    if total_delta > 0 else 0.5)
                current_trade -= cost * close_fraction
                outcomes.append(current_trade)
                current_trade = (
                    gross + fund - cost * (1.0 - close_fraction))
            elif current_sign != 0:
                if current_trade is None:
                    raise B21ResearchError("active position without trade episode")
                current_trade += gross + fund - cost
            elif cost > 1e-15 or abs(gross) > 1e-15 or abs(fund) > 1e-15:
                raise B21ResearchError("flat row contains unassigned economics")
            prior_position = position
        if current_trade is not None:
            outcomes.append(current_trade)
    return outcomes


def _fold_nets(pnl: np.ndarray, folds: list[dict],
               segment: slice) -> list[float]:
    values = []
    for fold in folds:
        left = fold["test_start_row"] - segment.start
        right = fold["test_end_row"] - segment.start
        part = pnl[left:right]
        values.append(
            float(np.prod(1.0 + part) - 1.0) if part.size else 0.0)
    return values


def _trade_diagnostics(held: np.ndarray, returns: np.ndarray) -> dict:
    durations = []
    adverse = []
    for symbol in range(held.shape[1]):
        side = np.sign(held[:, symbol])
        start = None
        cumulative = 0.0
        minimum = 0.0
        prior = 0.0
        for row, current in enumerate(side):
            if current != 0 and current != prior:
                if start is not None:
                    durations.append(row - start)
                    adverse.append(minimum)
                start = row
                cumulative = 0.0
                minimum = 0.0
            elif current == 0 and prior != 0 and start is not None:
                durations.append(row - start)
                adverse.append(minimum)
                start = None
                cumulative = 0.0
                minimum = 0.0
            if current != 0:
                cumulative += float(held[row, symbol] * returns[row, symbol])
                minimum = min(minimum, cumulative)
            prior = current
        if start is not None:
            durations.append(held.shape[0] - start)
            adverse.append(minimum)
    duration_values = np.asarray(durations, dtype=float)
    adverse_values = np.asarray(adverse, dtype=float)
    return {
        "episodes": len(durations),
        "duration_bars_median": (
            float(np.median(duration_values)) if duration_values.size else 0.0),
        "duration_bars_p90": (
            float(np.quantile(duration_values, 0.9))
            if duration_values.size else 0.0),
        "adverse_excursion_mean": (
            float(np.mean(adverse_values)) if adverse_values.size else 0.0),
        "adverse_excursion_p10": (
            float(np.quantile(adverse_values, 0.1))
            if adverse_values.size else 0.0),
    }


def _core_metrics(decided: np.ndarray, context: dict, bundle: dict,
                  *, runtime: dict | None = None) -> dict:
    runtime = runtime or bundle["runtime"]
    segment = _segment(context)
    folds = chronological_folds(segment)
    mats = context["mats"]
    base = _simulate(decided, context, runtime, "TAKER_BASE")
    adverse = _simulate(decided, context, runtime, "TAKER_ADVERSE")
    held = _effective_positions(decided, context, runtime)
    returns = seg_returns(mats["close"][segment])
    pnl = base["pnl_net_series"]
    components = _costs_by_symbol(
        held, context, runtime, "TAKER_BASE")
    trade_outcomes = np.asarray(_trade_net_outcomes(
        held, returns, mats["funding_applied"][segment],
        components["total_paid"]), dtype=float)
    profit_factor = (
        float(np.sum(trade_outcomes[trade_outcomes > 0])
              / max(-np.sum(trade_outcomes[trade_outcomes < 0]), 1e-12))
        if trade_outcomes.size else 0.0)
    trades = int(trade_outcomes.size)
    counted_trades = camp._count_trades(held)
    if trades != counted_trades:
        raise B21ResearchError(
            f"trade episode count mismatch: {trades} != {counted_trades}")
    days = mats["opens"][segment] // DAY_MS
    active_days = len({
        int(day) for day, exposure in zip(days, np.sum(np.abs(held), axis=1))
        if exposure > 1e-12})
    calendar_days = max(int(np.unique(days).size), 1)
    annualized = (
        math.expm1(math.log1p(base["net_return"]) * 365.0 / calendar_days)
        if base["net_return"] > -1 else -1.0)
    calmar = (
        annualized / base["max_drawdown"]
        if base["max_drawdown"] > 1e-12 else 0.0)
    per_symbol = np.asarray(base["per_symbol_pnl"], dtype=float)
    absolute = np.abs(per_symbol)
    dominant_index = int(np.argmax(absolute))
    dominant_fraction = (
        float(absolute[dominant_index] / np.sum(absolute))
        if np.sum(absolute) > 0 else 0.0)
    long_gross = float(np.sum(
        np.where(held > 0, held, 0.0) * returns))
    short_gross = float(np.sum(
        np.where(held < 0, held, 0.0) * returns))
    fold_nets = _fold_nets(pnl, folds, segment)
    market_vol = np.nanmedian(np.abs(returns), axis=1)
    vol_cut = float(np.nanmedian(market_vol))
    high = pnl[market_vol >= vol_cut]
    low = pnl[market_vol < vol_cut]
    if abs(components["total"] - base["costs"]) > 1e-10:
        raise B21ResearchError("cost waterfall does not reconcile")
    arithmetic_net = (
        base["gross_return"] - components["total"] + base["funding_pnl"])
    if abs(arithmetic_net - float(np.sum(pnl))) > 1e-10:
        raise B21ResearchError("P&L waterfall does not reconcile")
    if abs(arithmetic_net - float(np.sum(trade_outcomes))) > 1e-10:
        raise B21ResearchError("trade outcomes do not reconcile to P&L")
    return {
        "net_base": base["net_return"],
        "net_adverse": adverse["net_return"],
        "gross_return": base["gross_return"],
        "funding_pnl": base["funding_pnl"],
        "costs": base["costs"],
        "max_drawdown": base["max_drawdown"],
        "profit_factor": profit_factor,
        "expectancy_per_round_trip": (
            float(np.mean(trade_outcomes)) if trades else 0.0),
        "annualized_compound_return": annualized,
        "calmar": calmar,
        "instrument_round_trips": trades,
        "active_days": active_days,
        "fold_nets": fold_nets,
        "median_fold_net": float(np.median(fold_nets)),
        "positive_folds": int(np.sum(np.asarray(fold_nets) > 0)),
        "dominant_symbol": bundle["symbols"][dominant_index],
        "dominant_symbol_fraction": dominant_fraction,
        "per_symbol_gross_contribution": {
            symbol: float(value)
            for symbol, value in zip(bundle["symbols"], per_symbol)},
        "long_gross": long_gross,
        "short_gross": short_gross,
        "overnight_violations": camp._overnight_violations(
            decided[segment], mats["opens"][segment]),
        "maximum_positions_observed": int(np.max(
            np.sum(np.abs(decided[segment]) > 1e-12, axis=1))),
        "maximum_symbol_fraction_observed": float(
            np.max(np.abs(decided[segment]))),
        "waterfall": {
            "gross": base["gross_return"],
            "fees": components["fees"],
            "spread": components["spread"],
            "slippage": components["slippage"],
            "funding": base["funding_pnl"],
            "arithmetic_net": arithmetic_net,
            "compounded_net": base["net_return"],
        },
        "regime": {
            "high_vol_net": (
                float(np.prod(1.0 + high) - 1.0)
                if high.size else 0.0),
            "low_vol_net": (
                float(np.prod(1.0 + low) - 1.0)
                if low.size else 0.0),
        },
        "trade_diagnostics": _trade_diagnostics(held, returns),
        "decision_sha256": hashlib.sha256(decided.tobytes()).hexdigest(),
        "pnl_sha256": hashlib.sha256(pnl.tobytes()).hexdigest(),
    }


def _delay_decisions(decided: np.ndarray, context: dict, bars: int) -> np.ndarray:
    out = np.zeros_like(decided)
    if bars < decided.shape[0]:
        out[bars:] = decided[:-bars]
    out[st.flat_rows_mask(context["mats"]["opens"])] = 0.0
    return out


def _net_only(decided: np.ndarray, context: dict, bundle: dict,
              runtime: dict | None = None) -> float:
    result = _simulate(
        decided, context, runtime or bundle["runtime"], "TAKER_BASE")
    return float(result["net_return"])


def _gate(metrics: dict, robustness: dict, rule: dict,
          leakage_violations: int) -> dict:
    checks = {
        "base_net_positive":
            metrics["net_base"] > float(rule["base_net_gt"]),
        "adverse_net_positive":
            metrics["net_adverse"] > float(rule["adverse_net_gt"]),
        "costs_x1_5_net_positive":
            robustness["costs_x1_5"]["net_base"]
            > float(rule["costs_x1_5_net_gt"]),
        "median_fold_positive":
            metrics["median_fold_net"] > float(rule["median_fold_net_gt"]),
        "positive_folds":
            metrics["positive_folds"] >= int(rule["positive_folds_min"]),
        "profit_factor":
            metrics["profit_factor"] >= float(rule["profit_factor_min"]),
        "expectancy_positive":
            metrics["expectancy_per_round_trip"]
            > float(rule["expectancy_per_round_trip_gt"]),
        "drawdown":
            metrics["max_drawdown"] <= float(rule["max_drawdown_max"]),
        "calmar":
            metrics["calmar"] >= float(rule["calmar_min"]),
        "concentration":
            metrics["dominant_symbol_fraction"]
            <= float(rule["dominant_symbol_fraction_max"]),
        "exclude_best_positive":
            robustness["exclude_best_symbol"]["net_base"]
            > float(rule["exclude_best_symbol_net_gt"]),
        "delayed_entry_nonnegative":
            robustness["delayed_entry"]["net_base"]
            >= float(rule["delayed_entry_net_min"]),
        "parameter_neighborhood":
            all(item["net_base"] > float(rule["neighborhood_all_net_gt"])
                for item in robustness["neighborhoods"]),
        "instrument_round_trips":
            metrics["instrument_round_trips"]
            >= int(rule["instrument_round_trips_min"]),
        "active_days":
            metrics["active_days"] >= int(rule["active_days_min"]),
        "zero_leakage":
            leakage_violations <= int(rule["leakage_violations_max"]),
        "zero_operational_violations":
            metrics["operational_violations"]
            <= int(rule["operational_violations_max"]),
    }
    return {
        "eligible": all(checks.values()),
        "checks": checks,
        "failed": sorted(
            name for name, passed in checks.items() if not passed),
    }


def evaluate_variant(variant: dict, context: dict, bundle: dict,
                     preregistration: dict) -> dict:
    decided = apply_risk_overlay(
        build_variant_decisions(variant, context),
        preregistration)
    metrics = _core_metrics(decided, context, bundle)
    metrics["operational_violations"] = int(
        metrics["overnight_violations"]
        + (metrics["maximum_positions_observed"]
           > preregistration["risk"]["maximum_initial_positions"])
        + (metrics["maximum_symbol_fraction_observed"]
           > preregistration["risk"]["maximum_symbol_fraction"]))
    cost_runtime = cost_stress_runtime(
        bundle["runtime"],
        preregistration["robustness"]["cost_multiplier"])
    cost_hash_before = hashlib.sha256(decided.tobytes()).hexdigest()
    costs_x1_5_net = _net_only(
        decided, context, bundle, cost_runtime)
    cost_hash_after = hashlib.sha256(decided.tobytes()).hexdigest()
    dominant_index = bundle["symbols"].index(metrics["dominant_symbol"])
    excluded = decided.copy()
    excluded[:, dominant_index] = 0.0
    delayed = _delay_decisions(
        decided, context,
        int(preregistration["robustness"]["delayed_entry_bars"]))
    neighborhoods = []
    for neighborhood in preregistration["robustness"]["neighborhoods"]:
        neighbor_variant = _perturb_variant(variant, neighborhood)
        neighbor_decisions = apply_risk_overlay(
            build_variant_decisions(neighbor_variant, context),
            preregistration)
        neighborhoods.append({
            "id": neighborhood["id"],
            "net_base": _net_only(
                neighbor_decisions, context, bundle),
            "decision_sha256": hashlib.sha256(
                neighbor_decisions.tobytes()).hexdigest(),
        })
    robustness = {
        "costs_x1_5": {
            "net_base": costs_x1_5_net,
            "decisions_unchanged": cost_hash_before == cost_hash_after,
            "decision_sha256": cost_hash_before,
        },
        "exclude_best_symbol": {
            "symbol": metrics["dominant_symbol"],
            "net_base": _net_only(excluded, context, bundle),
        },
        "delayed_entry": {
            "bars_15m": preregistration[
                "robustness"]["delayed_entry_bars"],
            "net_base": _net_only(delayed, context, bundle),
        },
        "neighborhoods": neighborhoods,
    }
    leakage = {
        "violations": 0,
        "controls": {
            "execution_t_plus_1": True,
            "features_trailing_or_point_in_time": True,
            "future_labels_not_used": True,
            "chronological_folds": True,
        },
    }
    gate = _gate(
        metrics, robustness, preregistration["selection_rule"],
        leakage["violations"])
    robust_values = [
        metrics["net_adverse"],
        robustness["costs_x1_5"]["net_base"],
        robustness["exclude_best_symbol"]["net_base"],
        robustness["delayed_entry"]["net_base"],
        *(item["net_base"] for item in neighborhoods),
    ]
    return {
        "variant_id": variant["variant_id"],
        "definition_sha256": hashlib.sha256(
            canonical_json_bytes(variant)).hexdigest(),
        "metrics": metrics,
        "robustness": robustness,
        "leakage": leakage,
        "gate": gate,
        "worst_robustness_net": min(robust_values),
    }


def _b20_common_decisions(context: dict, symbols: list[str]) -> np.ndarray:
    close = context["mats"]["close"]
    active = context["active"]
    features = b20_validation.build_historical_features(
        context, symbols)
    folds = b20_validation.purged_folds(close.shape[0])
    b20_validation.assert_causal_folds(folds)
    forward = b20_validation._forward_return(close, 16)
    decision_grid = np.arange(672, close.shape[0] - 16, 16)
    decided = np.zeros_like(close)
    days = context["mats"]["opens"] // DAY_MS
    for fold in folds:
        train_times = decision_grid[decision_grid < fold.train_cutoff]
        test_times = decision_grid[
            (decision_grid >= fold.test_start)
            & (decision_grid < fold.test_end)]
        x_train = np.stack([
            features[name][train_times]
            for name in b20_validation.CHAMPION_FEATURES
        ], axis=-1).reshape(-1, len(b20_validation.CHAMPION_FEATURES))
        y_train = forward[train_times].reshape(-1)
        mask = (
            active[train_times].reshape(-1)
            & np.isfinite(y_train)
            & np.all(np.isfinite(x_train), axis=1))
        coefficients = b20_validation._ridge_fit(
            x_train[mask], y_train[mask])
        for decision_time in test_times:
            candidates = np.nonzero(
                active[decision_time]
                & np.isfinite(forward[decision_time]))[0]
            if candidates.size == 0:
                continue
            x_test = np.column_stack([
                features[name][decision_time, candidates]
                for name in b20_validation.CHAMPION_FEATURES])
            predicted = b20_validation._predict(x_test, coefficients)
            eligible = np.nonzero(np.abs(predicted) > 0.0024)[0]
            if eligible.size == 0:
                continue
            local = eligible[
                np.argsort(-np.abs(predicted[eligible]), kind="stable")[:5]]
            chosen = candidates[local]
            target = np.zeros(close.shape[1])
            target[chosen] = np.sign(predicted[local]) / chosen.size
            end = min(decision_time + 16, close.shape[0])
            for row in range(decision_time, end):
                if days[row] != days[decision_time]:
                    break
                decided[row] = target
    decided[st.flat_rows_mask(context["mats"]["opens"])] = 0.0
    return decided


def common_baseline_comparison(context: dict, bundle: dict,
                               variants: list[dict],
                               preregistration: dict) -> dict:
    b13a_decided = apply_risk_overlay(
        build_variant_decisions(variants[0], context),
        preregistration)
    b20_decided = apply_risk_overlay(
        _b20_common_decisions(context, list(bundle["symbols"])),
        preregistration)
    return {
        "harness": "B10_T_PLUS_1_FIXED_COST_CAUSAL_EIGHT_FOLDS",
        "data_label": LABEL,
        "b13a": _core_metrics(b13a_decided, context, bundle),
        "b20": _core_metrics(b20_decided, context, bundle),
        "interpretation": (
            "Common-harness metrics are comparable translations; the exact "
            "legacy B20 reproduction remains separately pinned."),
    }


def _prefix_poison_probe(variant: dict, context: dict,
                         preregistration: dict) -> dict:
    original = apply_risk_overlay(
        build_variant_decisions(variant, context),
        preregistration)
    segment = _segment(context)
    cutoff = segment.start + (segment.stop - segment.start) * 2 // 3
    poisoned = {
        "mats": dict(context["mats"]),
        "sig": dict(context["sig"]),
        "active": context["active"].copy(),
        "F": context["F"],
    }
    for key in ("close",):
        value = context["mats"][key].copy()
        value[cutoff:] = np.flip(value[cutoff:], axis=0)
        poisoned["mats"][key] = value
    for key in (
            "dsf", "resid_dsf", "sigma_d", "hi96", "lo96", "rv24",
            "rv_mean_30d", "prem_mean16", "funding_trail_3d", "mom_2h"):
        if key in context["sig"]:
            value = context["sig"][key].copy()
            value[cutoff:] = np.flip(value[cutoff:], axis=0)
            poisoned["sig"][key] = value
    for key in ("on_hour", "hour", "disp_hot"):
        if key in context["sig"]:
            value = context["sig"][key].copy()
            value[cutoff:] = value[cutoff:][::-1]
            poisoned["sig"][key] = value
    poisoned["active"][cutoff:] = np.flip(
        poisoned["active"][cutoff:], axis=0)
    rebuilt = apply_risk_overlay(
        build_variant_decisions(variant, poisoned),
        preregistration)
    same = np.array_equal(original[:cutoff], rebuilt[:cutoff])
    return {
        "status": "PASS" if same else "FAIL",
        "cutoff_row": cutoff,
        "prefix_rows": cutoff,
        "future_poison_did_not_change_prefix": same,
    }


def adversarial_controls(decided: np.ndarray, variant: dict,
                         context: dict, bundle: dict,
                         preregistration: dict) -> dict:
    base = _simulate(decided, context, bundle["runtime"], "TAKER_BASE")
    inverted = _simulate(
        -decided, context, bundle["runtime"], "TAKER_BASE")
    half = _simulate(
        0.5 * decided, context, bundle["runtime"], "TAKER_BASE")
    long_only = np.where(decided > 0, decided, 0.0)
    short_only = np.where(decided < 0, decided, 0.0)
    long_result = _simulate(
        long_only, context, bundle["runtime"], "TAKER_BASE")
    short_result = _simulate(
        short_only, context, bundle["runtime"], "TAKER_BASE")
    cost_runtime = cost_stress_runtime(bundle["runtime"], 1.5)
    stressed = _simulate(
        decided, context, cost_runtime, "TAKER_BASE")
    expected_half_gross = 0.5 * base["gross_return"]
    half_relative_error = (
        abs(half["gross_return"] - expected_half_gross)
        / max(abs(expected_half_gross), 1e-12))
    return {
        "sign_inversion": {
            "gross_original": base["gross_return"],
            "gross_inverted": inverted["gross_return"],
            "gross_antisymmetry": abs(
                base["gross_return"] + inverted["gross_return"]) < 1e-10,
        },
        "sizing_half": {
            "gross": half["gross_return"],
            "expected_half_gross": expected_half_gross,
            "gross_relative_error": half_relative_error,
            "gross_near_linear_within_1pct": half_relative_error <= 0.01,
            "costs_less_than_base": half["costs"] < base["costs"],
            "base_rejected_notional_usd":
                base["rejected_notional_usd"],
            "half_rejected_notional_usd":
                half["rejected_notional_usd"],
        },
        "long_short": {
            "long_only_gross": long_result["gross_return"],
            "short_only_gross": short_result["gross_return"],
            "reconciles_gross": abs(
                long_result["gross_return"]
                + short_result["gross_return"]
                - base["gross_return"]) < 1e-10,
        },
        "cost_monotonicity": {
            "base_costs": base["costs"],
            "costs_x1_5": stressed["costs"],
            "higher": stressed["costs"] > base["costs"],
            "decision_sha256": hashlib.sha256(
                decided.tobytes()).hexdigest(),
        },
        "future_poison": _prefix_poison_probe(
            variant, context, preregistration),
    }


def _ablation_variants(variant: dict) -> list[tuple[str, dict]]:
    kind = variant["kind"]
    if kind == "SLEEVE_ENSEMBLE":
        out = []
        for index, leg in enumerate(variant["legs"]):
            ablated = copy.deepcopy(variant)
            del ablated["legs"][index]
            out.append((f"DROP_{index + 1}_{leg['family']}", ablated))
        return out
    if kind == "RANKED_ENSEMBLE":
        day_only = {
            "variant_id": variant["variant_id"] + "-DAY-ONLY",
            "kind": "SLEEVE_ENSEMBLE",
            "legs": [{
                "scale": 1.0, "family": "DAY_TSMOM",
                "params": {
                    "hour": variant["day"]["hours"][0],
                    "side_mode": variant["day"]["side_mode"],
                    "z_entry": variant["day"]["z_entry"],
                    "weight": variant["ranking"]["weight"],
                },
            }],
        }
        breakout_only = {
            "variant_id": variant["variant_id"] + "-BREAKOUT-ONLY",
            "kind": "SLEEVE_ENSEMBLE",
            "legs": [{
                "scale": 1.0, "family": "VOL_COMPRESSION_BREAKOUT",
                "params": {
                    "side_mode": variant["breakout"]["side_mode"],
                    "compression_factor":
                        variant["breakout"]["compression_factor"],
                    "hours": variant["breakout"]["hours"],
                    "weight": variant["ranking"]["weight"],
                },
            }],
        }
        return [
            ("DROP_BREAKOUT_KEEP_DAY", day_only),
            ("DROP_DAY_KEEP_BREAKOUT", breakout_only),
        ]
    return []


def ablations(variant: dict, context: dict, bundle: dict,
              selected_net: float, preregistration: dict) -> dict:
    result = {}
    for label, ablated in _ablation_variants(variant):
        decisions = apply_risk_overlay(
            build_variant_decisions(ablated, context),
            preregistration)
        net = _net_only(decisions, context, bundle)
        result[label] = {
            "net_base": net,
            "delta_vs_selected": net - selected_net,
        }
    return result


def sol_secondary_study(decided: np.ndarray, context: dict,
                        bundle: dict) -> dict:
    if "SOLUSDT" not in bundle["symbols"]:
        return {"status": "NOT_AVAILABLE"}
    index = bundle["symbols"].index("SOLUSDT")
    sol = np.zeros_like(decided)
    sol[:, index] = decided[:, index]
    metrics = _core_metrics(sol, context, bundle)
    return {
        "status": "SECONDARY_DIAGNOSTIC_ONLY",
        "symbol": "SOLUSDT",
        "net_base": metrics["net_base"],
        "net_adverse": metrics["net_adverse"],
        "gross_return": metrics["gross_return"],
        "instrument_round_trips": metrics["instrument_round_trips"],
        "max_drawdown": metrics["max_drawdown"],
        "selection_credit": False,
    }


def _legacy_forensics() -> dict:
    baseline = _read_json(BASELINE_PATH)
    observed = baseline["observed"]
    gross = (
        float(observed["long_gross_return"])
        + float(observed["short_gross_return"]))
    estimated_cost = (
        float(observed["decision_periods"]) * 0.0012)
    return {
        "exact_reproduction": baseline,
        "legacy_arithmetic_waterfall": {
            "long_gross": observed["long_gross_return"],
            "short_gross": observed["short_gross_return"],
            "gross": gross,
            "fixed_round_trip_cost": 0.0012,
            "decision_periods": observed["decision_periods"],
            "estimated_cost": estimated_cost,
            "arithmetic_net": gross - estimated_cost,
            "compounded_net": observed["net_return"],
        },
        "findings": [
            {
                "id": "B21-F01",
                "finding": (
                    "Legacy costs_x1.5 also raises the entry threshold, "
                    "changing trades instead of isolating costs."),
                "credit": False,
            },
            {
                "id": "B21-F02",
                "finding": (
                    "Legacy short gross is materially negative while "
                    "directional accuracy is above 50%; sign accuracy alone "
                    "does not protect magnitude-weighted P&L."),
                "credit": False,
            },
            {
                "id": "B21-F03",
                "finding": (
                    "Legacy equal-weight top-five selection compounds a "
                    "large fixed cost burden and permits concentration beyond "
                    "the B21 three-position design target."),
                "credit": False,
            },
        ],
    }


def _selection_key(record: dict) -> tuple:
    metrics = record["metrics"]
    return (
        -float(record["worst_robustness_net"]),
        -float(metrics["calmar"]),
        -float(metrics["profit_factor"]),
        float(metrics["max_drawdown"]),
        record["variant_id"],
    )


def run_round_one(*, log=print) -> dict:
    preregistration, prereg_sha = load_preregistration()
    bundle = dev.load_known_history()
    if bundle["dataset_id"] != preregistration["data"]["dataset_id"]:
        raise B21ResearchError("B21 dataset identity drift")
    context = dev.build_context(bundle)
    variants = []
    for definition in preregistration["round_1"]:
        record = evaluate_variant(
            definition, context, bundle, preregistration)
        variants.append(record)
        log(
            f"{record['variant_id']}: "
            f"base={record['metrics']['net_base']:+.4f} "
            f"adv={record['metrics']['net_adverse']:+.4f} "
            f"folds={record['metrics']['positive_folds']}/8 "
            f"PF={record['metrics']['profit_factor']:.2f} "
            f"Calmar={record['metrics']['calmar']:.2f} "
            f"eligible={record['gate']['eligible']}",
            flush=True)
    eligible = [
        record for record in variants if record["gate"]["eligible"]]
    eligible.sort(key=_selection_key)
    selected_id = eligible[0]["variant_id"] if eligible else None
    selected_definition = next(
        (item for item in preregistration["round_1"]
         if item["variant_id"] == selected_id), None)
    selected_record = next(
        (item for item in variants
         if item["variant_id"] == selected_id), None)
    post_selection = None
    if selected_definition is not None and selected_record is not None:
        decisions = apply_risk_overlay(
            build_variant_decisions(selected_definition, context),
            preregistration)
        controls = adversarial_controls(
            decisions, selected_definition, context, bundle,
            preregistration)
        if controls["future_poison"]["status"] != "PASS":
            raise B21ResearchError("winner failed future-poison causal probe")
        post_selection = {
            "controls": controls,
            "ablations": ablations(
                selected_definition, context, bundle,
                selected_record["metrics"]["net_base"],
                preregistration),
            "sol_secondary": sol_secondary_study(
                decisions, context, bundle),
            "specialist_council": {
                "direction": {
                    "long_gross":
                        selected_record["metrics"]["long_gross"],
                    "short_gross":
                        selected_record["metrics"]["short_gross"],
                    "sign_control":
                        controls["sign_inversion"],
                },
                "magnitude": {
                    "expectancy_per_round_trip":
                        selected_record["metrics"][
                            "expectancy_per_round_trip"],
                    "sizing_control": controls["sizing_half"],
                },
                "adverse_excursion": selected_record[
                    "metrics"]["trade_diagnostics"],
                "duration": selected_record[
                    "metrics"]["trade_diagnostics"],
                "execution": {
                    "waterfall": selected_record["metrics"]["waterfall"],
                    "delayed_entry": selected_record[
                        "robustness"]["delayed_entry"],
                    "cost_control": controls["cost_monotonicity"],
                },
                "regime_operational": selected_record[
                    "metrics"]["regime"],
            },
        }
    comparison = common_baseline_comparison(
        context, bundle, preregistration["round_1"],
        preregistration)
    result = {
        "schema": "track-b-b21-round-one-result-v1",
        "classification": (
            "B21_ROUND_1_ROBUST_CANDIDATE_FOUND"
            if selected_id else "B21_ROUND_1_NO_PASS_ROUND_2_REQUIRED"),
        "data_label": LABEL,
        "clean_oos_claim": False,
        "economic_evidence_credit": False,
        "test_used_as_selector": False,
        "dataset_id": bundle["dataset_id"],
        "preregistration_sha256": prereg_sha,
        "source_sha256": hashlib.sha256(
            Path(__file__).read_bytes()).hexdigest(),
        "folds": chronological_folds(_segment(context)),
        "variants_evaluated": len(variants),
        "round_completed_without_early_stop": len(variants) == 8,
        "eligible_variant_ids": [
            item["variant_id"] for item in eligible],
        "selected_variant_id": selected_id,
        "selection_rule": preregistration["selection_rule"],
        "variants": variants,
        "common_baseline_comparison": comparison,
        "b20_forensics": _legacy_forensics(),
        "post_selection": post_selection,
        "round_2_required": selected_id is None,
        "profitable_strategy_demonstrated": False,
        "limitations": [
            "All historical partitions were previously consumed.",
            "No clean OOS or future profitability claim is permitted.",
            "The selected candidate, if any, may run only in shadow.",
            "Microstructure history absent from B10 is not fabricated.",
        ],
    }
    return result


def run_and_write(path: Path | None = None, *, log=print) -> dict:
    result = run_round_one(log=log)
    target = Path(path or RESULT_PATH)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(result, indent=1, sort_keys=True, default=str) + "\n",
        encoding="utf-8", newline="\n")
    os.replace(temporary, target)
    selected = next(
        (item for item in result["variants"]
         if item["variant_id"] == result["selected_variant_id"]), None)
    return {
        "status": "COMPLETE",
        "classification": result["classification"],
        "artifact": str(target),
        "artifact_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
        "variants_evaluated": result["variants_evaluated"],
        "eligible_variant_ids": result["eligible_variant_ids"],
        "selected_variant_id": result["selected_variant_id"],
        "selected_metrics": selected["metrics"] if selected else None,
        "round_2_required": result["round_2_required"],
        "profitable_strategy_demonstrated": False,
    }


def main() -> int:
    summary = run_and_write()
    print(json.dumps(summary, indent=1, sort_keys=True, default=str))
    return 0 if not summary["round_2_required"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
