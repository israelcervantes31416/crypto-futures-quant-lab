"""Strict, deterministic B26 TRAIN gate over a pre-result freeze."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Check:
    criterion: str
    passed: bool
    observed: object
    required: object

    def as_dict(self) -> dict:
        return {
            "criterion": self.criterion,
            "passed": bool(self.passed),
            "observed": self.observed,
            "required": self.required,
        }


def _number(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return float("nan")


def evaluate_gate(
    criteria: dict,
    *,
    isolated: dict,
    continuous: dict,
    audit: dict,
    calibration: dict,
    multiplicity: dict,
    stress: dict,
    comparisons: dict,
    governance: dict,
) -> dict:
    checks: list[Check] = []

    def add(name: str, passed: bool, observed, required) -> None:
        checks.append(Check(name, bool(passed), observed, required))

    gross = _number(isolated.get("gross_pnl_usdt"))
    net = _number(isolated.get("net_pnl_usdt"))
    gross_bps = _number(isolated.get("gross_bps_of_notional"))
    net_bps = _number(isolated.get("expectancy_bps_of_notional"))
    add("gross_pnl_positive", gross > 0.0, gross, "> 0")
    add(
        "gross_edge_bps_material",
        gross_bps >= criteria["gross_edge_bps_minimum"],
        gross_bps,
        f">= {criteria['gross_edge_bps_minimum']}",
    )
    add(
        "net_pnl_usdt_minimum",
        net >= criteria["net_pnl_usdt_minimum"],
        net,
        f">= {criteria['net_pnl_usdt_minimum']}",
    )
    add(
        "net_edge_bps_minimum",
        net_bps >= criteria["net_edge_bps_minimum"],
        net_bps,
        f">= {criteria['net_edge_bps_minimum']}",
    )
    expectancy = _number(isolated.get("expectancy_usdt"))
    add("expectancy_positive", expectancy > 0.0, expectancy, "> 0")
    pf = _number(isolated.get("profit_factor"))
    add(
        "profit_factor",
        pf >= criteria["profit_factor_minimum"],
        pf,
        f">= {criteria['profit_factor_minimum']}",
    )
    folds = _number(isolated.get("positive_fold_share"))
    add(
        "positive_fold_share",
        folds >= criteria["positive_fold_share_minimum"],
        folds,
        f">= {criteria['positive_fold_share_minimum']}",
    )
    median = _number(isolated.get("median_fold_net_usdt"))
    add("median_fold_positive", median > 0.0, median, "> 0")
    continuous_net = _number(continuous.get("net_pnl_usdt"))
    add("continuous_capital_positive", continuous_net > 0.0, continuous_net, "> 0")

    add(
        "positive_year_share",
        _number(isolated.get("positive_year_share"))
        >= criteria["positive_year_share_minimum"],
        isolated.get("positive_year_share"),
        f">= {criteria['positive_year_share_minimum']}",
    )
    add(
        "worst_year_resilience",
        _number(isolated.get("worst_year_net_usdt"))
        >= criteria["worst_year_net_minimum_usdt"],
        isolated.get("worst_year_net_usdt"),
        f">= {criteria['worst_year_net_minimum_usdt']}",
    )
    add(
        "net_without_best_year",
        _number(isolated.get("net_without_best_year")) > 0.0,
        isolated.get("net_without_best_year"),
        "> 0",
    )
    add(
        "net_without_best_symbol",
        _number(isolated.get("net_without_best_symbol")) > 0.0,
        isolated.get("net_without_best_symbol"),
        "> 0",
    )
    add(
        "net_without_best_regime",
        _number(isolated.get("net_without_best_regime")) > 0.0,
        isolated.get("net_without_best_regime"),
        "> 0",
    )
    for key, field in (
        ("maximum_symbol_absolute_share", "symbol_concentration"),
        ("maximum_year_absolute_share", "year_concentration"),
        ("maximum_regime_absolute_share", "regime_concentration"),
    ):
        observed = _number(
            isolated.get(field, {}).get("largest_absolute_share")
        )
        add(key, observed <= criteria[key], observed, f"<= {criteria[key]}")

    add(
        "minimum_round_trips",
        _number(isolated.get("round_trips"))
        >= criteria["minimum_round_trips"],
        isolated.get("round_trips"),
        f">= {criteria['minimum_round_trips']}",
    )
    add(
        "minimum_active_days",
        _number(isolated.get("active_days"))
        >= criteria["minimum_active_days"],
        isolated.get("active_days"),
        f">= {criteria['minimum_active_days']}",
    )
    add(
        "maximum_drawdown",
        _number(isolated.get("maximum_drawdown_fraction"))
        <= criteria["maximum_drawdown_fraction"],
        isolated.get("maximum_drawdown_fraction"),
        f"<= {criteria['maximum_drawdown_fraction']}",
    )
    add(
        "maximum_turnover",
        _number(isolated.get("turnover_equity_units"))
        <= criteria["maximum_turnover_equity_units"],
        isolated.get("turnover_equity_units"),
        f"<= {criteria['maximum_turnover_equity_units']}",
    )
    add(
        "hard_cap_not_primary",
        _number(isolated.get("hard_cap_exit_share"))
        <= criteria["maximum_hard_cap_exit_share"],
        isolated.get("hard_cap_exit_share"),
        f"<= {criteria['maximum_hard_cap_exit_share']}",
    )
    add(
        "both_directions_sampled",
        _number(isolated.get("minimum_direction_share"))
        >= criteria["minimum_each_direction_trade_share"],
        isolated.get("minimum_direction_share"),
        f">= {criteria['minimum_each_direction_trade_share']}",
    )

    for key, maximum in (
        ("cscv_pbo", criteria["cscv_pbo_maximum"]),
        ("reality_check_p_value", criteria["reality_check_p_value_maximum"]),
        ("spa_p_value", criteria["spa_p_value_maximum"]),
    ):
        observed = _number(multiplicity.get(key))
        add(key, observed <= maximum, observed, f"<= {maximum}")
    observed = _number(multiplicity.get("deflated_sharpe_ratio"))
    add(
        "deflated_sharpe_ratio",
        observed >= criteria["deflated_sharpe_ratio_minimum"],
        observed,
        f">= {criteria['deflated_sharpe_ratio_minimum']}",
    )

    pooled = calibration.get("pooled", {})
    coverage = _number(pooled.get("central_90_coverage", {}).get("coverage"))
    add(
        "central_90_coverage",
        criteria["central_90_coverage_minimum"]
        <= coverage
        <= criteria["central_90_coverage_maximum"],
        coverage,
        [
            criteria["central_90_coverage_minimum"],
            criteria["central_90_coverage_maximum"],
        ],
    )
    ece = _number(pooled.get("expected_calibration_error"))
    add(
        "expected_calibration_error",
        ece <= criteria["expected_calibration_error_maximum"],
        ece,
        f"<= {criteria['expected_calibration_error_maximum']}",
    )

    for name, minimum in (
        ("COSTS_X1_5", 0.0),
        ("COSTS_X2", criteria["costs_x2_net_minimum_usdt"]),
        ("ADVERSE_EXECUTABLE", criteria["adverse_net_minimum_usdt"]),
        ("DELAYED_ENTRY", criteria["delayed_entry_net_minimum_usdt"]),
        ("PARAMETER_NEIGHBOR_LOW", criteria["parameter_neighbor_net_minimum_usdt"]),
        ("PARAMETER_NEIGHBOR_HIGH", criteria["parameter_neighbor_net_minimum_usdt"]),
    ):
        observed = _number(stress.get(name, {}).get("net_pnl_usdt"))
        add(f"stress_{name.lower()}", observed >= minimum, observed, f">= {minimum}")
    add(
        "label_permutation_must_fail",
        not bool(stress.get("LABEL_PERMUTATION", {}).get("core_passed")),
        stress.get("LABEL_PERMUTATION", {}).get("core_passed"),
        False,
    )
    add(
        "future_shift_detected",
        bool(stress.get("FUTURE_SHIFT", {}).get("detected")),
        stress.get("FUTURE_SHIFT", {}).get("detected"),
        True,
    )
    add(
        "placebo_must_fail",
        not bool(stress.get("PLACEBO", {}).get("core_passed")),
        stress.get("PLACEBO", {}).get("core_passed"),
        False,
    )

    add(
        "beats_b25_net_materially",
        net
        >= _number(comparisons.get("b25_net_usdt"))
        + criteria["minimum_net_improvement_over_b25_usdt"],
        {"b26": net, "b25": comparisons.get("b25_net_usdt")},
        f"improvement >= {criteria['minimum_net_improvement_over_b25_usdt']} USDT",
    )
    add(
        "beats_b25_gross_edge_materially",
        gross_bps
        >= _number(comparisons.get("b25_gross_bps"))
        + criteria["minimum_gross_bps_improvement_over_b25"],
        {"b26": gross_bps, "b25": comparisons.get("b25_gross_bps")},
        f"improvement >= {criteria['minimum_gross_bps_improvement_over_b25']} bps",
    )
    add(
        "router_beats_simple_average",
        net > _number(comparisons.get("simple_average_net_usdt")),
        {"routed": net, "simple": comparisons.get("simple_average_net_usdt")},
        "routed > simple",
    )
    add(
        "orthogonal_beats_core",
        net > _number(comparisons.get("core_moe_net_usdt")),
        {"orthogonal": net, "core": comparisons.get("core_moe_net_usdt")},
        "orthogonal > core",
    )
    add("ledger_audit", bool(audit.get("valid")), audit.get("valid"), True)
    add(
        "exact_reconciliation",
        _number(audit.get("maximum_ledger_identity_error")) <= 1e-6,
        audit.get("maximum_ledger_identity_error"),
        "<= 1e-6",
    )
    add(
        "sealed_splits_unopened",
        governance.get("sealed_splits_opened") == [],
        governance.get("sealed_splits_opened"),
        [],
    )
    add(
        "zero_leakage",
        bool(governance.get("zero_leakage")),
        governance.get("zero_leakage"),
        True,
    )
    add(
        "single_confirmation_claim",
        governance.get("confirmation_claim_count") == 1,
        governance.get("confirmation_claim_count"),
        1,
    )
    failed = [row for row in checks if not row.passed]
    return {
        "verdict": "TRAIN_PASS" if not failed else "B26_TRAIN_NO_PASS",
        "checks_total": len(checks),
        "checks_failed": len(failed),
        "failed_criteria": [row.criterion for row in failed],
        "checks": [row.as_dict() for row in checks],
    }

