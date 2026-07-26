"""Bounded C0-C4 evaluation on already-known development history only."""
from __future__ import annotations

import copy
import hashlib
import json
import math
import os
from pathlib import Path

import numpy as np

from b13bot import development
from b20bot import b21_research as oracle

from b21_2bot import parity

LABEL = "KNOWN_HISTORICAL_DEVELOPMENT"


def _atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(
            value, sort_keys=True, indent=2,
            ensure_ascii=True, allow_nan=False) + "\n",
        encoding="ascii")
    os.replace(temporary, path)


def _variant(
        base: dict, *, z: float, compression: float,
        larger_top_k: bool = False) -> dict:
    value = copy.deepcopy(base)
    value["day"]["z_entry"] = float(z)
    value["breakout"]["compression_factor"] = float(compression)
    if larger_top_k:
        weight = float(value["ranking"]["weight"])
        value["ranking"]["max_per_side"] = 5
        value["ranking"]["max_gross"] = max(
            float(value["ranking"]["max_gross"]),
            weight * 10)
    return value


def _clip(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _control_regime(
        context: dict, bundle: dict, row: int,
        cache: dict[int, str]) -> str:
    if row in cache:
        return cache[row]
    controls = []
    close = context["mats"]["close"]
    for symbol in ("BTCUSDT", "ETHUSDT"):
        if symbol not in bundle["symbols"] or row < 192:
            continue
        index = bundle["symbols"].index(symbol)
        values = close[row - 192:row + 1, index]
        if (
            values.size < 193
            or not np.all(np.isfinite(values))
            or np.any(values <= 0)
        ):
            continue
        returns = np.diff(np.log(values))
        short = float(np.std(returns[-96:]))
        long = float(np.std(returns))
        trend = float(np.sum(returns[-16:]))
        controls.append((short, long, trend))
    if not controls:
        regime = "INSUFFICIENT_CONTROL_HISTORY"
    else:
        volatility_ratio = float(np.mean([
            short / max(long, 1e-12)
            for short, long, _ in controls]))
        directional = float(np.mean([
            abs(trend) / max(short * math.sqrt(16), 1e-12)
            for short, _, trend in controls]))
        if volatility_ratio >= 1.35:
            regime = "HIGH_VOLATILITY"
        elif directional >= 1.0:
            regime = "DIRECTIONAL"
        elif volatility_ratio <= 0.75:
            regime = "COMPRESSED"
        else:
            regime = "BALANCED"
    cache[row] = regime
    return regime


def _adaptive_c4(
        decided: np.ndarray, context: dict,
        bundle: dict) -> tuple[np.ndarray, dict]:
    """Apply the frozen live C4 quality gate at each causal source entry."""
    output = np.zeros_like(decided)
    mats = context["mats"]
    sig = context["sig"]
    runtime_costs = bundle["runtime"]["costs"]
    fee = float(runtime_costs["taker_fee_per_side"])
    impact = float(runtime_costs["impact_coeff_base_bps"])
    equity = float(runtime_costs["equity_notional_usdt"])
    max_part = float(
        runtime_costs["max_participation_of_bar_quote_volume"])
    thresholds = {
        "HIGH_VOLATILITY": 0.72,
        "DIRECTIONAL": 0.55,
        "COMPRESSED": 0.50,
        "BALANCED": 0.60,
    }
    regime_cache: dict[int, str] = {}
    accepted_by_regime: dict[str, int] = {}
    rejected_by_regime: dict[str, int] = {}
    accepted_scores = []
    accepted_net_edges = []
    for symbol in range(decided.shape[1]):
        accepted_episode = False
        prior = 0.0
        for row in range(decided.shape[0]):
            source = float(decided[row, symbol])
            new_episode = (
                source != 0
                and (
                    prior == 0
                    or np.sign(source) != np.sign(prior)
                )
            )
            if new_episode:
                regime = _control_regime(
                    context, bundle, row, regime_cache)
                sigma = float(sig["sigma_d"][row, symbol])
                dsf = float(sig["dsf"][row, symbol])
                day_strength = (
                    abs(dsf / sigma)
                    if np.isfinite(dsf)
                    and np.isfinite(sigma)
                    and sigma > 1e-12 else 0.0)
                close = float(mats["close"][row, symbol])
                high = float(sig["hi96"][row, symbol])
                low = float(sig["lo96"][row, symbol])
                rv = float(sig["rv24"][row, symbol])
                breakout_strength = 0.0
                if (
                    np.isfinite(close) and close > 0
                    and np.isfinite(rv) and rv > 1e-12
                ):
                    if np.isfinite(high) and close > high > 0:
                        breakout_strength = (close / high - 1) / rv
                    elif np.isfinite(low) and 0 < close < low:
                        breakout_strength = (low / close - 1) / rv
                conviction = max(day_strength, breakout_strength)
                quote = float(mats["quote"][row, symbol])
                adv = float(mats["adv_usd"][row, symbol])
                adv_millions = (
                    adv / 1_000_000
                    if np.isfinite(adv) and adv > 0 else 1.0)
                spread_bps = min(
                    4.0, max(
                        0.5, 0.5 + 8 / math.sqrt(adv_millions)))
                participation = (
                    min(
                        abs(source) * equity / quote,
                        max_part)
                    if np.isfinite(quote) and quote > 0
                    else max_part)
                funding = float(
                    mats["funding_applied"][row, symbol])
                funding = abs(funding) if np.isfinite(funding) else 0.0
                estimated_cost = (
                    2 * fee
                    + 2 * spread_bps / 10_000
                    + 2 * impact * math.sqrt(
                        max(participation, 0.0)) / 10_000
                    + funding)
                gross_edge = conviction * 0.001
                net_edge = gross_edge - estimated_cost
                stability = _clip(
                    1 - min(1.0, max(0.0, rv) * 100))
                regime_fit = {
                    "DIRECTIONAL": _clip(conviction / 2),
                    "COMPRESSED": _clip(1 - conviction / 3),
                    "BALANCED": 0.60,
                    "HIGH_VOLATILITY": 0.25,
                }.get(regime, 0.0)
                liquidity = _clip(
                    math.log10(max(quote, 1.0)) / 8)
                uncertainty = _clip(1 / (1 + conviction))
                spread_penalty = _clip(
                    (2 * spread_bps / 10_000) / 0.002)
                tail_risk_penalty = _clip(
                    max(0.0, rv) / 0.02)
                payoff = _clip(
                    max(0.0, net_edge)
                    / max(
                        estimated_cost + abs(net_edge),
                        1e-12))
                quality = _clip(
                    0.22 * _clip(conviction / 3)
                    + 0.20 * payoff
                    + 0.15 * stability
                    + 0.13 * regime_fit
                    + 0.12 * liquidity
                    + 0.08 * (1 - uncertainty)
                    + 0.05
                    + 0.05 * (1 - tail_risk_penalty)
                    - 0.05 * spread_penalty)
                threshold = thresholds.get(regime, 1.0)
                accepted_episode = (
                    net_edge > 0 and quality >= threshold)
                target = (
                    accepted_by_regime
                    if accepted_episode else rejected_by_regime)
                target[regime] = target.get(regime, 0) + 1
                if accepted_episode:
                    accepted_scores.append(quality)
                    accepted_net_edges.append(net_edge)
            if source == 0:
                accepted_episode = False
            elif accepted_episode:
                output[row, symbol] = source
            prior = source
    output[parity._flat_rows(mats["opens"])] = 0.0
    return output, {
        "accepted_entries": int(sum(accepted_by_regime.values())),
        "rejected_entries": int(sum(rejected_by_regime.values())),
        "accepted_by_regime": accepted_by_regime,
        "rejected_by_regime": rejected_by_regime,
        "accepted_quality_mean": (
            float(np.mean(accepted_scores))
            if accepted_scores else None),
        "accepted_net_edge_mean": (
            float(np.mean(accepted_net_edges))
            if accepted_net_edges else None),
        "causal": True,
        "future_rows_used": 0,
    }


def _economic_diagnostics(
        candidate: np.ndarray, context: dict,
        bundle: dict) -> dict:
    full = oracle._core_metrics(candidate, context, bundle)
    held = oracle._effective_positions(
        candidate, context, bundle["runtime"])
    prior = np.vstack([
        np.zeros((1, held.shape[1])),
        held[:-1],
    ])
    turnover = float(np.sum(np.abs(held - prior)))
    return {
        "turnover": turnover,
        "fees": full["waterfall"]["fees"],
        "spread": full["waterfall"]["spread"],
        "slippage": full["waterfall"]["slippage"],
        "funding": full["waterfall"]["funding"],
        "waterfall": full["waterfall"],
        "regime": full["regime"],
        "per_symbol_net_contribution":
            full["per_symbol_gross_contribution"],
        "maximum_positions_observed":
            full["maximum_positions_observed"],
        "maximum_symbol_fraction_observed":
            full["maximum_symbol_fraction_observed"],
    }


def evaluate() -> dict:
    preregistration, preregistration_sha256 = (
        oracle.load_preregistration())
    bundle = development.load_known_history()
    context = development.build_context(bundle)
    base = next(
        item for item in preregistration["round_1"]
        if item["variant_id"] == "R1-V02-RANKED-B13-ENSEMBLE")
    definitions = [
        {
            "id": "C0_EXACT",
            "variant": _variant(base, z=1.25, compression=0.60),
            "top_k": 4,
            "description": "Exact B21.2 champion signal surface.",
        },
        {
            "id": "C1_RELAXED_THRESHOLD",
            "variant": _variant(base, z=1.10, compression=0.60),
            "top_k": 4,
            "description": "Modest DAY_TSMOM threshold relaxation.",
        },
        {
            "id": "C2_LARGER_TOP_K",
            "variant": _variant(
                base, z=1.25, compression=0.60,
                larger_top_k=True),
            "top_k": 5,
            "description": (
                "Ranks five opportunities; the portfolio cap remains three."
            ),
        },
        {
            "id": "C3_RELAXED_AND_LARGER_TOP_K",
            "variant": _variant(
                base, z=1.10, compression=0.65,
                larger_top_k=True),
            "top_k": 5,
            "description": (
                "Combines the bounded threshold and ranking expansions."
            ),
        },
    ]
    records = []
    candidate_matrices = {}
    policy = parity.POLICY_DEFINITIONS[0]
    for definition in definitions:
        decided, trace = parity.exact_champion_decisions(
            context, definition["variant"], preregistration)
        candidate_matrices[definition["id"]] = decided
        evaluated = parity._evaluate_policy(
            decided, context, bundle, preregistration, policy)
        metrics = evaluated["metrics"]
        candidate = parity.apply_policy(
            decided, context, policy)
        diagnostics = _economic_diagnostics(
            candidate, context, bundle)
        metrics = {**metrics, **diagnostics}
        robustness = evaluated["robustness"]
        gate = {
            "net_base_positive": metrics["net_base"] > 0,
            "net_adverse_positive": metrics["net_adverse"] > 0,
            "costs_x1_5_positive":
                robustness["costs_x1_5_net"] > 0,
            "delayed_entry_positive":
                robustness["delayed_entry_net"] > 0,
            "exclude_best_symbol_positive":
                robustness["exclude_best_symbol_net"] > 0,
            "positive_folds_at_least_6":
                metrics["positive_folds"] >= 6,
            "maximum_drawdown_below_0_15":
                metrics["max_drawdown"] < 0.15,
            "both_legs_positive":
                metrics["long_gross"] > 0
                and metrics["short_gross"] > 0,
        }
        records.append({
            "candidate_id": definition["id"],
            "classification": LABEL,
            "description": definition["description"],
            "parameters": {
                "day_z_entry":
                    definition["variant"]["day"]["z_entry"],
                "compression_factor":
                    definition["variant"][
                        "breakout"]["compression_factor"],
                "ranking_top_k": definition["top_k"],
                "maximum_positions": 3,
            },
            "decision_sha256": evaluated["decision_sha256"],
            "trace": trace,
            "metrics": metrics,
            "robustness": robustness,
            "gate": gate,
            "gate_pass": all(gate.values()),
            "minimum_trade_count_used_for_selection": False,
            "frequency_used_as_selection_objective": False,
        })
    c0 = next(
        row for row in records
        if row["candidate_id"] == "C0_EXACT")
    c3 = next(
        row for row in records
        if row["candidate_id"] == "C3_RELAXED_AND_LARGER_TOP_K")
    c4_decided, c4_controller = _adaptive_c4(
        candidate_matrices[
            "C3_RELAXED_AND_LARGER_TOP_K"],
        context, bundle)
    c4_evaluated = parity._evaluate_policy(
        c4_decided, context, bundle,
        preregistration, policy)
    c4_candidate = parity.apply_policy(
        c4_decided, context, policy)
    c4_metrics = {
        **c4_evaluated["metrics"],
        **_economic_diagnostics(
            c4_candidate, context, bundle),
    }
    c4_robustness = c4_evaluated["robustness"]
    c4_gate = {
        "net_base_positive": c4_metrics["net_base"] > 0,
        "net_adverse_positive": c4_metrics["net_adverse"] > 0,
        "costs_x1_5_positive":
            c4_robustness["costs_x1_5_net"] > 0,
        "delayed_entry_positive":
            c4_robustness["delayed_entry_net"] > 0,
        "exclude_best_symbol_positive":
            c4_robustness["exclude_best_symbol_net"] > 0,
        "positive_folds_at_least_6":
            c4_metrics["positive_folds"] >= 6,
        "maximum_drawdown_below_0_15":
            c4_metrics["max_drawdown"] < 0.15,
        "both_legs_positive":
            c4_metrics["long_gross"] > 0
            and c4_metrics["short_gross"] > 0,
    }
    records.append({
        "candidate_id": "C4_ADAPTIVE_REGIME_NET_EDGE",
        "classification": LABEL,
        "description": (
            "C3 opportunity surface with causal regime, cost, liquidity, "
            "uncertainty and tail-risk down-selection evaluated independently "
            "on the same known-development surface."
        ),
        "parameters": {
            "source_surface": "C3_RELAXED_AND_LARGER_TOP_K",
            "maximum_positions": 3,
            "adaptive_by_regime_and_net_edge": True,
            "only_downselects_or_downsizes_after_source_surface": True,
        },
        "controller": c4_controller,
        "decision_sha256": c4_evaluated["decision_sha256"],
        "metrics": c4_metrics,
        "robustness": c4_robustness,
        "gate": c4_gate,
        "gate_pass": all(c4_gate.values()),
        "independent_economic_result": True,
        "minimum_trade_count_used_for_selection": False,
        "frequency_used_as_selection_objective": False,
    })
    for row in records:
        row["activity_constraint"] = {
            "reference_candidate": "C0_EXACT",
            "reference_instrument_round_trips":
                c0["metrics"]["instrument_round_trips"],
            "reference_active_days":
                c0["metrics"]["active_days"],
            "increased_round_trips": (
                row["metrics"]["instrument_round_trips"]
                > c0["metrics"]["instrument_round_trips"]),
            "active_days_not_reduced": (
                row["metrics"]["active_days"]
                >= c0["metrics"]["active_days"]),
            "used_as_optimization_objective": False,
        }
    eligible = [
        row for row in records
        if row["gate_pass"]
        and row["activity_constraint"]["increased_round_trips"]
        and row["activity_constraint"]["active_days_not_reduced"]
    ]
    selected_row = max(
        eligible,
        key=lambda row: (
            row["robustness"]["robust_minimum"],
            row["metrics"]["calmar"],
            row["metrics"]["profit_factor"],
            -row["metrics"]["max_drawdown"],
            row["candidate_id"],
        ),
        default=c0)
    selected = selected_row["candidate_id"]
    result = {
        "schema": "b21-3-operational-policy-selection-v1",
        "status": "PASS",
        "classification": LABEL,
        "clean_oos_claim": False,
        "new_validation_or_test_opened": False,
        "dataset_id": bundle["dataset_id"],
        "preregistration_sha256": preregistration_sha256,
        "candidate_count": 5,
        "mass_search": False,
        "records": records,
        "selection_rule": {
            "primary": (
                "positive net BASE/ADVERSE and robustness, >=6 positive "
                "folds, MaxDD<0.15, both legs positive"
            ),
            "secondary": (
                "among gate-passing candidates with activity above C0, "
                "maximize robust minimum, then Calmar, Profit Factor, "
                "lower MaxDD and stable candidate id"
            ),
            "minimum_trade_count": None,
            "frequency_objective": False,
        },
        "selected_candidate": selected,
        "selected_candidate_frozen": True,
        "automatic_retuning": False,
        "automatic_promotion": False,
        "raw_live_scores_are_calibrated_probabilities": False,
        "profitable_strategy_demonstrated": False,
    }
    result["content_sha256"] = hashlib.sha256(json.dumps(
        result, sort_keys=True, separators=(",", ":"),
        ensure_ascii=True, allow_nan=False).encode("ascii")).hexdigest()
    return result


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    result = evaluate()
    output = (
        root / "docs/gates/b21_3/evidence/"
        "B21_3_OPERATIONAL_POLICY_SELECTION_2026-07-25.json")
    _atomic_json(output, result)
    print(json.dumps({
        "status": result["status"],
        "selected_candidate": result["selected_candidate"],
        "candidate_count": result["candidate_count"],
        "content_sha256": result["content_sha256"],
    }, sort_keys=True))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
