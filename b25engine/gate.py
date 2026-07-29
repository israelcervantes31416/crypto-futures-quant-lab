"""Deterministic evaluation of the frozen TRAIN gate.

The gate reads the thresholds out of the freeze file, never out of live code, so a
threshold cannot be adjusted after a result exists without invalidating the hash.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Check:
    name: str
    passed: bool
    observed: object
    required: object

    def as_dict(self) -> dict:
        return {
            "criterion": self.name,
            "passed": self.passed,
            "observed": _plain(self.observed),
            "required": _plain(self.required),
        }


def _plain(value):
    if isinstance(value, (np.floating, np.integer)):
        return value.item()
    if isinstance(value, bool):
        return value
    return value


def _finite(value) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return float("nan")
    return number


def evaluate_gate(
    criteria: dict,
    *,
    isolated: dict,
    continuous: dict,
    baseline_net: float,
    audit: dict,
    multiplicity: dict,
    calibration: dict,
    stress: dict,
    sentinels: dict,
) -> dict:
    checks: list[Check] = []

    def add(name: str, passed: bool, observed, required) -> None:
        checks.append(Check(name, bool(passed), observed, required))

    net = _finite(isolated.get("net_pnl_usdt"))
    gross = _finite(isolated.get("gross_pnl_usdt"))
    add("gross_pnl_usdt_strictly_positive", gross > 0.0, gross, "> 0")
    add("net_pnl_usdt_strictly_positive", net > 0.0, net, "> 0")
    expectancy = _finite(isolated.get("expectancy_usdt"))
    add("expectancy_usdt_strictly_positive", expectancy > 0.0, expectancy, "> 0")

    profit_factor = _finite(isolated.get("profit_factor"))
    minimum = criteria["profit_factor_minimum"]
    add("profit_factor_minimum", profit_factor >= minimum, profit_factor, f">= {minimum}")

    share = _finite(isolated.get("positive_fold_share"))
    minimum = criteria["positive_fold_share_minimum"]
    add("positive_fold_share_minimum", share >= minimum, share, f">= {minimum}")

    median = _finite(isolated.get("median_fold_net_usdt"))
    add("median_fold_net_usdt_strictly_positive", median > 0.0, median, "> 0")

    pbo = _finite(multiplicity.get("cscv_pbo"))
    maximum = criteria["cscv_pbo_maximum"]
    add("cscv_pbo_maximum", pbo <= maximum, pbo, f"<= {maximum}")

    dsr = _finite(multiplicity.get("deflated_sharpe_ratio"))
    minimum = criteria["deflated_sharpe_ratio_minimum"]
    add("deflated_sharpe_ratio_minimum", dsr >= minimum, dsr, f">= {minimum}")

    p_value = _finite(multiplicity.get("reality_check_p_value"))
    maximum = criteria["reality_check_p_value_maximum"]
    add("reality_check_p_value_maximum", p_value <= maximum, p_value, f"<= {maximum}")

    drawdown = _finite(isolated.get("maximum_drawdown_fraction"))
    maximum = criteria["maximum_drawdown_fraction"]
    add("maximum_drawdown_fraction", drawdown <= maximum, drawdown, f"<= {maximum}")

    trips = _finite(isolated.get("round_trips"))
    minimum = criteria["minimum_round_trips"]
    add("minimum_round_trips", trips >= minimum, trips, f">= {minimum}")

    days = _finite(isolated.get("active_days"))
    minimum = criteria["minimum_active_days"]
    add("minimum_active_days", days >= minimum, days, f">= {minimum}")

    turnover = _finite(isolated.get("turnover_equity_units"))
    maximum = criteria["maximum_turnover_equity_units"]
    add("maximum_turnover_equity_units", turnover <= maximum, turnover, f"<= {maximum}")

    symbol = isolated.get("symbol_concentration", {})
    maximum = criteria["maximum_symbol_absolute_share"]
    observed = _finite(symbol.get("largest_absolute_share"))
    add("maximum_symbol_absolute_share", observed <= maximum, observed, f"<= {maximum}")
    maximum = criteria["maximum_symbol_hhi"]
    observed = _finite(symbol.get("hhi"))
    add("maximum_symbol_hhi", observed <= maximum, observed, f"<= {maximum}")

    maximum = criteria["maximum_month_absolute_share"]
    observed = _finite(isolated.get("month_concentration", {}).get("largest_absolute_share"))
    add("maximum_month_absolute_share", observed <= maximum, observed, f"<= {maximum}")

    maximum = criteria["maximum_year_absolute_share"]
    observed = _finite(isolated.get("year_concentration", {}).get("largest_absolute_share"))
    add("maximum_year_absolute_share", observed <= maximum, observed, f"<= {maximum}")

    for key, label in (
        ("net_without_best_symbol", "net_without_best_symbol_positive"),
        ("net_without_best_month", "net_without_best_month_positive"),
        ("net_without_best_year", "net_without_best_year_positive"),
    ):
        observed = _finite(isolated.get(key))
        add(label, observed > 0.0, observed, "> 0")

    observed = _finite(stress.get("COSTS_X1_5", {}).get("net_pnl_usdt"))
    add("costs_x1_5_net_strictly_positive", observed > 0.0, observed, "> 0")

    minimum = criteria["costs_x2_net_minimum_usdt"]
    observed = _finite(stress.get("COSTS_X2", {}).get("net_pnl_usdt"))
    add("costs_x2_net_minimum_usdt", observed >= minimum, observed, f">= {minimum}")

    minimum = criteria["adverse_scenario_net_minimum_usdt"]
    observed = _finite(stress.get("ADVERSE_EXECUTABLE", {}).get("net_pnl_usdt"))
    add("adverse_scenario_net_minimum_usdt", observed >= minimum, observed, f">= {minimum}")

    maximum = criteria["maximum_hard_cap_exit_share"]
    observed = _finite(isolated.get("hard_cap_exit_share"))
    add("maximum_hard_cap_exit_share", observed <= maximum, observed, f"<= {maximum}")

    minimum = criteria["minimum_each_direction_trade_share"]
    observed = _finite(isolated.get("minimum_direction_share"))
    add("minimum_each_direction_trade_share", observed >= minimum, observed, f">= {minimum}")

    observed = _finite(isolated.get("mean_duration_hours"))
    low = criteria["mean_duration_hours_minimum"]
    high = criteria["mean_duration_hours_maximum"]
    add(
        "mean_duration_hours_within_band",
        low <= observed <= high,
        observed,
        f"[{low}, {high}]",
    )

    coverage = calibration.get("central_90_coverage", {})
    observed = _finite(coverage.get("coverage"))
    low = criteria["central_90_coverage_minimum"]
    high = criteria["central_90_coverage_maximum"]
    add(
        "central_90_coverage_within_band",
        low <= observed <= high,
        observed,
        f"[{low}, {high}]",
    )

    maximum = criteria["expected_calibration_error_maximum"]
    observed = _finite(calibration.get("expected_calibration_error"))
    add("expected_calibration_error_maximum", observed <= maximum, observed, f"<= {maximum}")

    add(
        "must_beat_simple_baseline_net",
        net > _finite(baseline_net),
        {"candidate": net, "baseline": _finite(baseline_net)},
        "candidate > baseline",
    )

    observed = _finite(continuous.get("net_pnl_usdt"))
    add("continuous_capital_net_strictly_positive", observed > 0.0, observed, "> 0")

    add("ledger_audit_valid", bool(audit.get("valid")), audit.get("valid"), True)

    # The permutation probe must be *evaluated* against the same core economic
    # criteria and must fail them.  A hardcoded "did not pass" would be a decorative
    # check that can never fire.
    permutation_passed = sentinels.get("label_permutation_gate_passed")
    if permutation_passed is None:
        raise ValueError(
            "label_permutation_gate_passed missing: the sentinel was not evaluated"
        )
    add(
        "sentinel_label_permutation_must_fail",
        not bool(permutation_passed),
        {
            "net": _finite(sentinels.get("label_permutation_net_usdt")),
            "profit_factor": _finite(
                sentinels.get("label_permutation_profit_factor")
            ),
            "positive_fold_share": _finite(
                sentinels.get("label_permutation_positive_fold_share")
            ),
            "core_criteria_passed": bool(permutation_passed),
        },
        "a block-permuted target must fail the core economic criteria",
    )
    shift = _finite(sentinels.get("future_shift_net_usdt"))
    add(
        "sentinel_future_shift_must_be_detected",
        shift > 0.0,
        shift,
        "> 0 (leakage must be visible to the harness)",
    )

    failed = [check for check in checks if not check.passed]
    return {
        "verdict": "TRAIN_PASS" if not failed else "B25_TRAIN_NO_PASS",
        "checks_total": len(checks),
        "checks_failed": len(failed),
        "failed_criteria": [check.name for check in failed],
        "checks": [check.as_dict() for check in checks],
    }
