"""Exact B21 champion replay and limited B21.2 holding-policy comparison.

Every economic result produced here is KNOWN_HISTORICAL_DEVELOPMENT.  This
module neither opens a new OOS split nor transmits orders.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from dataclasses import dataclass

import numpy as np

from b20bot import b21_research as oracle

LABEL = "KNOWN_HISTORICAL_DEVELOPMENT"
M15_MS = 900_000
DAY_MS = 86_400_000

POLICY_DEFINITIONS = (
    {
        "id": "A_HISTORICAL_B21_ADAPTED_23H_CAP",
        "kind": "HISTORICAL_WITH_HARD_CAP",
        "maximum_holding_bars": 92,
    },
    {
        "id": "B_FIXED_2H",
        "kind": "FIXED",
        "maximum_holding_bars": 8,
    },
    {
        "id": "C_FIXED_4H",
        "kind": "FIXED",
        "maximum_holding_bars": 16,
    },
    {
        "id": "D_FIXED_8H",
        "kind": "FIXED",
        "maximum_holding_bars": 32,
    },
    {
        "id": "E_CAUSAL_ADAPTIVE_2H_4H_8H",
        "kind": "CAUSAL_ADAPTIVE",
        "minimum_holding_bars": 8,
        "central_holding_bars": 16,
        "maximum_holding_bars": 32,
        "extend_at_2h": (
            "same source side and signed close return since entry > 0"),
        "extend_at_4h": (
            "same source side and signed close return since entry > 0"),
    },
)

SELECTION_RULE = {
    "net_base_gt": 0.0,
    "net_adverse_gt": 0.0,
    "costs_x1_5_gt": 0.0,
    "delayed_entry_gt": 0.0,
    "positive_folds_required": 8,
    "maximum_drawdown": 0.15,
    "profit_factor_min": 1.25,
    "long_gross_gt": 0.0,
    "short_gross_gt": 0.0,
    "exclude_best_symbol_gt": 0.0,
    "instrument_round_trips_min": 600,
    "active_days_min": 250,
    "duration_median_min_bars": 8,
    "duration_median_max_bars": 32,
    "duration_p90_max_bars": 92,
    "choose": (
        "maximize minimum(net_adverse,costs_x1_5,delayed_entry,"
        "exclude_best_symbol); then Calmar; then Profit Factor; "
        "then lower MaxDD; then policy id"
    ),
}


class ParityError(RuntimeError):
    pass


def _hash_array(value: np.ndarray) -> str:
    return hashlib.sha256(
        np.ascontiguousarray(value).tobytes()).hexdigest()


def _flat_rows(opens: np.ndarray) -> np.ndarray:
    n = opens.size
    day = opens // DAY_MS
    mask = np.zeros(n, dtype=bool)
    for row in range(n):
        if (
            row + 2 >= n
            or (
                row + 1 < n
                and day[row + 1] != day[min(row + 2, n - 1)]
            )
        ):
            mask[row] = True
    return mask


def _candidates(row: int, active: np.ndarray, *values) -> np.ndarray:
    mask = active[row].copy()
    for value in values:
        mask &= np.isfinite(value[row])
    return np.nonzero(mask)[0]


def _day_entries(context: dict, definition: dict) -> dict[int, list]:
    sig = context["sig"]
    active = context["active"]
    output: dict[int, list] = {}
    rows = np.nonzero(
        sig["on_hour"]
        & np.isin(sig["hour"], tuple(definition["hours"]))
    )[0]
    for row in rows:
        values = []
        for symbol in _candidates(
            int(row), active, sig["dsf"], sig["sigma_d"]
        ):
            sigma = sig["sigma_d"][row, symbol]
            if sigma < 1e-9:
                continue
            score = sig["dsf"][row, symbol] / sigma
            if score >= float(definition["z_entry"]):
                values.append((abs(float(score)), int(symbol), 1, None))
            if score <= -float(definition["z_entry"]):
                values.append((abs(float(score)), int(symbol), -1, None))
        if values:
            output[int(row)] = values
    return output


def _breakout_entries(context: dict, definition: dict) -> dict[int, list]:
    sig = context["sig"]
    mats = context["mats"]
    active = context["active"]
    output: dict[int, list] = {}
    rows = np.nonzero(
        sig["on_hour"]
        & np.isin(sig["hour"], tuple(definition["hours"]))
    )[0]
    for row in rows:
        values = []
        for symbol in _candidates(
            int(row), active, mats["close"], sig["hi96"],
            sig["lo96"], sig["rv24"],
        ):
            close = mats["close"][row, symbol]
            high = sig["hi96"][row, symbol]
            low = sig["lo96"][row, symbol]
            volatility = sig["rv24"][row, symbol]
            average_volatility = sig["rv_mean_30d"][row, symbol]
            if volatility < 1e-9:
                continue
            if (
                not np.isfinite(average_volatility)
                or not volatility
                < float(definition["compression_factor"])
                * average_volatility
            ):
                continue
            if close > high:
                strength = (close / high - 1.0) / volatility
                values.append(
                    (float(strength), int(symbol), 1, None))
            elif close < low:
                strength = (low / close - 1.0) / volatility
                values.append(
                    (float(strength), int(symbol), -1, None))
        if values:
            output[int(row)] = values
    return output


def _assemble(entries: dict[int, list], opens: np.ndarray, *,
              symbols: int, weight: float,
              max_per_side: int, max_gross: float
              ) -> tuple[np.ndarray, dict[int, list]]:
    n = opens.size
    decided = np.zeros((n, symbols), dtype=float)
    flat = _flat_rows(opens)
    day = opens // DAY_MS
    book: dict[int, tuple[int, int | None]] = {}
    entered_today: set[int] = set()
    selected: dict[int, list] = {}
    for row in range(n):
        if row and day[row] != day[row - 1]:
            book.clear()
            entered_today.clear()
        if flat[row]:
            book.clear()
            continue
        book = {
            symbol: value for symbol, value in book.items()
            if value[1] is None or row < value[1]
        }
        ranked = sorted(
            entries.get(row, ()), key=lambda item: (-item[0], item[1]))
        for strength, symbol, side, exit_row in ranked:
            if symbol in book or symbol in entered_today:
                continue
            if sum(
                1 for current_side, _ in book.values()
                if current_side == side
            ) >= max_per_side:
                continue
            if (len(book) + 1) * weight > max_gross + 1e-12:
                continue
            book[symbol] = (side, exit_row)
            entered_today.add(symbol)
            selected.setdefault(row, []).append(
                (float(strength), int(symbol), int(side)))
        for symbol, (side, _) in book.items():
            decided[row, symbol] = weight * side
    return decided, selected


def exact_champion_decisions(context: dict, variant: dict,
                             preregistration: dict
                             ) -> tuple[np.ndarray, dict]:
    """Independent implementation of the frozen R1-V02 decision contract."""
    day = _day_entries(context, variant["day"])
    breakout = _breakout_entries(context, variant["breakout"])
    combined: dict[int, list] = {}
    for source in (day, breakout):
        for row, values in source.items():
            combined.setdefault(row, []).extend(values)
    ranking = variant["ranking"]
    decided, selected = _assemble(
        combined, context["mats"]["opens"],
        symbols=context["mats"]["close"].shape[1],
        weight=float(ranking["weight"]),
        max_per_side=int(ranking["max_per_side"]),
        max_gross=float(ranking["max_gross"]))
    decided[_flat_rows(context["mats"]["opens"])] = 0.0
    maximum_positions = int(
        preregistration["risk"]["maximum_initial_positions"])
    maximum_symbol = float(
        preregistration["risk"]["maximum_symbol_fraction"])
    for row in range(decided.shape[0]):
        active = np.nonzero(np.abs(decided[row]) > 1e-12)[0]
        if active.size > maximum_positions:
            order = active[np.lexsort((
                active, -np.abs(decided[row, active])))]
            decided[row, order[maximum_positions:]] = 0.0
    decided = np.clip(decided, -maximum_symbol, maximum_symbol)
    trace = {
        "day_candidate_events": sum(len(v) for v in day.values()),
        "breakout_candidate_events": sum(
            len(v) for v in breakout.values()),
        "combined_candidate_events": sum(
            len(v) for v in combined.values()),
        "selected_entry_events": sum(
            len(v) for v in selected.values()),
        "ranking_rows": len(selected),
    }
    return decided, trace


def replay_parity(bundle: dict, context: dict,
                  preregistration: dict) -> dict:
    variant = next(
        item for item in preregistration["round_1"]
        if item["variant_id"] == "R1-V02-RANKED-B13-ENSEMBLE")
    live, trace = exact_champion_decisions(
        context, variant, preregistration)
    oracle_raw = oracle.build_variant_decisions(variant, context)
    expected = oracle.apply_risk_overlay(
        oracle_raw, preregistration)
    differences = np.argwhere(live != expected)
    segment = oracle._segment(context)
    expected_result = oracle._simulate(
        expected, context, bundle["runtime"], "TAKER_BASE")
    live_result = oracle._simulate(
        live, context, bundle["runtime"], "TAKER_BASE")
    effective = oracle._effective_positions(
        live, context, bundle["runtime"])
    local_decided = live[segment]
    t_plus_one_mismatches = 0
    if effective.shape[0] > 1:
        target_sign = np.sign(local_decided[:-1])
        effective_sign = np.sign(effective[1:])
        # Illiquid partial fills may change magnitude, but not introduce an
        # opposite side. New UTC days are intentionally flat.
        days = context["mats"]["opens"][segment] // DAY_MS
        comparable = days[1:] == days[:-1]
        conflict = (
            (effective_sign * target_sign < 0)
            & comparable[:, None])
        t_plus_one_mismatches = int(np.count_nonzero(conflict))
    return {
        "classification": LABEL,
        "champion_id": variant["variant_id"],
        "status": (
            "PASS" if differences.size == 0
            and expected_result["net_return"] == live_result["net_return"]
            and _hash_array(expected_result["pnl_net_series"])
            == _hash_array(live_result["pnl_net_series"])
            and t_plus_one_mismatches == 0
            else "FAIL"
        ),
        "bars": int(live.shape[0]),
        "symbols": int(live.shape[1]),
        "decision_cells_compared": int(live.size),
        "decision_differences": int(differences.shape[0]),
        "maximum_absolute_difference": (
            float(np.max(np.abs(live - expected)))
            if differences.size else 0.0),
        "side_differences": int(np.count_nonzero(
            np.sign(live) != np.sign(expected))),
        "entry_exit_abstention_differences": int(
            np.count_nonzero((live == 0) != (expected == 0))),
        "t_plus_one_side_conflicts": t_plus_one_mismatches,
        "oracle_decision_sha256": _hash_array(expected),
        "runtime_decision_sha256": _hash_array(live),
        "oracle_pnl_sha256": _hash_array(
            expected_result["pnl_net_series"]),
        "runtime_pnl_sha256": _hash_array(
            live_result["pnl_net_series"]),
        "oracle_net_return": expected_result["net_return"],
        "runtime_net_return": live_result["net_return"],
        "trace": trace,
        "exact_semantics": {
            "same_bars": True,
            "same_timestamps": True,
            "same_active_mask": True,
            "same_universe": True,
            "same_long_short_rules": True,
            "same_ranking_and_tie_break": True,
            "same_forced_flat": True,
            "same_costs_and_funding": True,
            "execution_t_plus_one": True,
        },
        "live_exceptions": [],
    }


def _fixed_holding(decided: np.ndarray, opens: np.ndarray,
                   maximum_bars: int) -> np.ndarray:
    output = np.zeros_like(decided)
    days = opens // DAY_MS
    for symbol in range(decided.shape[1]):
        entered_day = None
        entered_this_day = False
        remaining = 0
        side = 0.0
        for row in range(decided.shape[0]):
            day = int(days[row])
            if entered_day != day:
                entered_day = day
                entered_this_day = False
                remaining = 0
                side = 0.0
            source = float(decided[row, symbol])
            if remaining > 0:
                if source == 0 or np.sign(source) != np.sign(side):
                    remaining = 0
                    side = 0.0
                else:
                    output[row, symbol] = side
                    remaining -= 1
                continue
            if source != 0 and not entered_this_day:
                entered_this_day = True
                side = source
                output[row, symbol] = side
                remaining = maximum_bars - 1
    output[_flat_rows(opens)] = 0.0
    return output


def _adaptive_holding(decided: np.ndarray, opens: np.ndarray,
                      close: np.ndarray) -> np.ndarray:
    output = np.zeros_like(decided)
    days = opens // DAY_MS
    for symbol in range(decided.shape[1]):
        entered_day = None
        entry_row = None
        entry_price = None
        side = 0.0
        exit_row = None
        for row in range(decided.shape[0]):
            day = int(days[row])
            if entered_day != day:
                entered_day = day
                entry_row = None
                entry_price = None
                side = 0.0
                exit_row = None
            source = float(decided[row, symbol])
            if entry_row is None:
                if source != 0:
                    entry_row = row
                    entry_price = float(close[row, symbol])
                    side = source
                    exit_row = row + 8
                    output[row, symbol] = side
                continue
            if source == 0 or np.sign(source) != np.sign(side):
                continue
            age = row - entry_row
            if age == 8:
                signed_return = (
                    np.sign(side)
                    * (float(close[row, symbol]) / entry_price - 1.0))
                if signed_return > 0:
                    exit_row = entry_row + 16
            if age == 16 and exit_row == entry_row + 16:
                signed_return = (
                    np.sign(side)
                    * (float(close[row, symbol]) / entry_price - 1.0))
                if signed_return > 0:
                    exit_row = entry_row + 32
            if row < int(exit_row):
                output[row, symbol] = side
    output[_flat_rows(opens)] = 0.0
    return output


def apply_policy(decided: np.ndarray, context: dict,
                 definition: dict) -> np.ndarray:
    kind = definition["kind"]
    opens = context["mats"]["opens"]
    if kind == "HISTORICAL_WITH_HARD_CAP":
        return _fixed_holding(
            decided, opens, int(definition["maximum_holding_bars"]))
    if kind == "FIXED":
        return _fixed_holding(
            decided, opens, int(definition["maximum_holding_bars"]))
    if kind == "CAUSAL_ADAPTIVE":
        return _adaptive_holding(
            decided, opens, context["mats"]["close"])
    raise ParityError(f"unknown policy kind {kind}")


def _evaluate_policy(decided: np.ndarray, context: dict, bundle: dict,
                     preregistration: dict, definition: dict) -> dict:
    candidate = apply_policy(decided, context, definition)
    metrics = oracle._core_metrics(candidate, context, bundle)
    cost_runtime = oracle.cost_stress_runtime(
        bundle["runtime"], 1.5)
    costs_x1_5 = oracle._net_only(
        candidate, context, bundle, cost_runtime)
    delayed = oracle._delay_decisions(candidate, context, 1)
    delayed_net = oracle._net_only(
        delayed, context, bundle)
    dominant_index = bundle["symbols"].index(
        metrics["dominant_symbol"])
    excluded = candidate.copy()
    excluded[:, dominant_index] = 0.0
    exclude_best_net = oracle._net_only(
        excluded, context, bundle)
    diagnostics = metrics["trade_diagnostics"]
    checks = {
        "net_base_positive":
            metrics["net_base"] > SELECTION_RULE["net_base_gt"],
        "net_adverse_positive":
            metrics["net_adverse"] > SELECTION_RULE["net_adverse_gt"],
        "costs_x1_5_positive":
            costs_x1_5 > SELECTION_RULE["costs_x1_5_gt"],
        "delayed_entry_positive":
            delayed_net > SELECTION_RULE["delayed_entry_gt"],
        "all_temporal_folds_positive":
            metrics["positive_folds"]
            >= SELECTION_RULE["positive_folds_required"],
        "drawdown_within_limit":
            metrics["max_drawdown"]
            <= SELECTION_RULE["maximum_drawdown"],
        "profit_factor":
            metrics["profit_factor"]
            >= SELECTION_RULE["profit_factor_min"],
        "long_short_stable":
            metrics["long_gross"] > SELECTION_RULE["long_gross_gt"]
            and metrics["short_gross"] > SELECTION_RULE["short_gross_gt"],
        "exclude_best_symbol_positive":
            exclude_best_net
            > SELECTION_RULE["exclude_best_symbol_gt"],
        "activity_sufficient":
            metrics["instrument_round_trips"]
            >= SELECTION_RULE["instrument_round_trips_min"]
            and metrics["active_days"]
            >= SELECTION_RULE["active_days_min"],
        "duration_compatible":
            SELECTION_RULE["duration_median_min_bars"]
            <= diagnostics["duration_bars_median"]
            <= SELECTION_RULE["duration_median_max_bars"]
            and diagnostics["duration_bars_p90"]
            <= SELECTION_RULE["duration_p90_max_bars"],
    }
    robust_minimum = min(
        metrics["net_adverse"], costs_x1_5,
        delayed_net, exclude_best_net)
    return {
        "policy": definition,
        "classification": LABEL,
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "metrics": {
            key: metrics[key] for key in (
                "net_base", "net_adverse", "gross_return", "funding_pnl",
                "costs", "max_drawdown", "profit_factor",
                "expectancy_per_round_trip", "calmar",
                "instrument_round_trips", "active_days", "fold_nets",
                "positive_folds", "dominant_symbol",
                "dominant_symbol_fraction", "long_gross", "short_gross",
                "trade_diagnostics",
            )
        },
        "robustness": {
            "costs_x1_5_net": costs_x1_5,
            "delayed_entry_net": delayed_net,
            "exclude_best_symbol": metrics["dominant_symbol"],
            "exclude_best_symbol_net": exclude_best_net,
            "robust_minimum": robust_minimum,
        },
        "decision_sha256": _hash_array(candidate),
    }


def compare_policies(bundle: dict, context: dict,
                     preregistration: dict,
                     decided: np.ndarray) -> dict:
    records = [
        _evaluate_policy(
            decided, context, bundle, preregistration, definition)
        for definition in POLICY_DEFINITIONS
    ]
    passing = [record for record in records if record["status"] == "PASS"]
    passing.sort(key=lambda record: (
        -record["robustness"]["robust_minimum"],
        -record["metrics"]["calmar"],
        -record["metrics"]["profit_factor"],
        record["metrics"]["max_drawdown"],
        record["policy"]["id"],
    ))
    selected = passing[0] if passing else None
    return {
        "classification": LABEL,
        "clean_oos_claim": False,
        "new_validation_or_test_opened": False,
        "candidate_count": len(records),
        "mass_search": False,
        "selection_rule": SELECTION_RULE,
        "records": records,
        "status": "PASS" if selected else "FAIL",
        "selected_policy_id": (
            selected["policy"]["id"] if selected else None),
        "selected_policy_sha256": (
            hashlib.sha256(json.dumps(
                selected["policy"], sort_keys=True,
                separators=(",", ":")).encode()).hexdigest()
            if selected else None),
        "automatic_retuning": False,
        "automatic_promotion": False,
    }


def _atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(
            value, sort_keys=True, indent=2,
            ensure_ascii=True, allow_nan=False) + "\n",
        encoding="ascii")
    os.replace(temporary, path)


def main() -> int:
    from b13bot import development

    root = Path(__file__).resolve().parents[1]
    preregistration, preregistration_sha256 = (
        oracle.load_preregistration())
    bundle = development.load_known_history()
    context = development.build_context(bundle)
    variant = next(
        item for item in preregistration["round_1"]
        if item["variant_id"] == "R1-V02-RANKED-B13-ENSEMBLE")
    decided, _ = exact_champion_decisions(
        context, variant, preregistration)
    parity = replay_parity(
        bundle, context, preregistration)
    parity["preregistration_sha256"] = preregistration_sha256
    parity["dataset_id"] = bundle["dataset_id"]
    policies = compare_policies(
        bundle, context, preregistration, decided)
    policies["preregistration_sha256"] = preregistration_sha256
    policies["dataset_id"] = bundle["dataset_id"]
    evidence = root / "docs/gates/b21_2/evidence"
    _atomic_json(
        evidence / "B21_2_CHAMPION_PARITY_2026-07-25.json",
        parity)
    _atomic_json(
        evidence / "B21_2_OPERATIONAL_POLICY_SELECTION_2026-07-25.json",
        policies)
    print(json.dumps({
        "parity": parity["status"],
        "decision_differences": parity["decision_differences"],
        "policy_selection": policies["status"],
        "selected_policy_id": policies["selected_policy_id"],
        "passing_policies": [
            row["policy"]["id"] for row in policies["records"]
            if row["status"] == "PASS"
        ],
    }, sort_keys=True))
    return 0 if (
        parity["status"] == "PASS"
        and policies["status"] == "PASS"
    ) else 1


if __name__ == "__main__":
    raise SystemExit(main())
