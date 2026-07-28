"""B23 protocol frozen before the sole main TRAIN experiment."""
from __future__ import annotations

import hashlib
import json

from b22lab.data import load_train_panel
from b22lab.protocol import build_folds

from .costs import cost_surface_sha256


def build_protocol(cost_surface: dict) -> dict:
    panel = load_train_panel()
    folds = build_folds(
        first_evaluable_index=panel.evaluation_index,
        total_bars=panel.bars)
    surface_hash = cost_surface_sha256(cost_surface)
    protocol = {
        "schema": "b23-protocol-v1",
        "frozen_before_observing_b23_candidate_results": True,
        "scope": "TRAIN_ONLY",
        "dataset": {
            "dataset_id": panel.dataset_id,
            "manifest_sha256": panel.manifest_sha256,
            "bars": panel.bars,
            "sealed_from_ms": panel.sealed_from_ms,
        },
        "sealed_splits": ["VALIDATION", "TEST", "OOS"],
        "sealed_splits_opened": [],
        "cost_surface_sha256": surface_hash,
        "folds": [fold.payload() for fold in folds],
        "same_evaluation_windows_for_every_variant": True,
        "execution": {
            "decision_information_cutoff": "confirmed close t",
            "entry_fill": "open t+1",
            "exit_fill": "open t+1 except intrabar protective stop",
            "entry_delay_bars": 1,
            "fees_slippage_funding_required": True,
            "dynamic_taker_base_is_primary": True,
            "maker_is_diagnostic_only": True,
        },
        "risk": {
            "production_sizer": "b21_3bot.risk_analytics.PortfolioRiskAnalytics",
            "initial_equity_usdt": 5000.0,
            "maximum_leverage": 2,
            "risk_fraction_per_position": 0.0035,
            "maximum_notional_fraction": 0.125,
            "maximum_positions": 3,
            "maximum_open_risk_fraction": 0.04,
            "liquidity_participation_cap": 0.001,
            "hard_cap_bars": 92,
            "one_position_per_symbol": True,
            "add_to_loser": False,
            "martingale": False,
        },
        "registered_hypothesis": {
            "id": "B23_STABLE_COST_AWARE_RESIDUAL_TREND",
            "economic_rationale": (
                "only persistent residual trend whose conservative forecast "
                "clears the full executable cost should be traded; unstable "
                "fold-local signs and low-margin forecasts abstain"
            ),
            "features": [
                "return_4h", "return_12h", "return_24h",
                "residual_z_4h", "residual_z_24h",
                "flow_imbalance_4h", "funding_mean_24h",
                "basis_mark_index", "vol_compression_ratio",
                "log_adv_usd",
            ],
            "forecast_horizon_bars": 48,
            "label": "close[t+48] / close[t] - 1",
            "decision_grid": (
                "hourly on 15m bars whose open index is 3 modulo 4; "
                "information is available only after that bar closes"
            ),
            "model": "ridge linear forecast with fold-local standardization",
            "ridge": 10.0,
            "ensemble": (
                "median prediction of three expanding calibration endpoints "
                "at one-third, two-thirds and full fold-local history"
            ),
            "minimum_expected_net_edge_bps": 4.0,
            "minimum_sign_stability": 0.67,
            "calibration_subwindows": 3,
            "maximum_entries_per_day": 3,
            "entry_rule": (
                "abs(median forecast) in bps must exceed the dynamic taker "
                "round-trip estimate plus minimum_expected_net_edge_bps; "
                "rank by surplus edge and schedule at most remaining capacity"
            ),
            "management_grid": "every confirmed 15m close",
            "minimum_hold_bars_before_edge_exit": 4,
            "edge_exit_rule": (
                "schedule exit at next open after a forecast sign flip or "
                "when forecast edge scaled by remaining horizon no longer "
                "covers one-way dynamic taker exit cost plus 2 bps"
            ),
        },
        "comparators": [
            {
                "id": "BASELINE_24H_CROSS_SECTIONAL_MOMENTUM",
                "kind": "SIMPLE_BASELINE",
                "rule": (
                    "at the first hourly decision of each UTC day rank causal "
                    "24h returns by absolute value and schedule at most three "
                    "positions in their sign for the same 48-bar horizon"
                ),
            },
            {
                "id": "ABLATION_NO_RESIDUAL_FEATURES",
                "kind": "ABLATION",
                "rule": (
                    "main hypothesis with residual_z_4h and residual_z_24h "
                    "removed; every other parameter unchanged"
                ),
            },
            {
                "id": "ABLATION_NO_SIGN_STABILITY",
                "kind": "ABLATION",
                "rule": (
                    "main hypothesis using only the full-history ridge "
                    "prediction and no sign-stability veto"
                ),
            },
        ],
        "attempt_budget": {
            "main_hypotheses": 1,
            "simple_baselines": 1,
            "ablations": 2,
            "total_executions": 4,
            "post_result_retuning_allowed": False,
        },
        "required_scenarios": [
            "base_dynamic_taker",
            "costs_x1_5",
            "costs_x2",
            "neighbor_edge_minus20pct",
            "neighbor_edge_plus20pct",
            "best_symbol_excluded",
            "best_month_excluded",
            "permuted_labels",
        ],
        "scenario_mechanics": {
            "costs_x1_5": "multiply fee and execution slippage by 1.5",
            "costs_x2": "multiply fee and execution slippage by 2.0",
            "neighbor_edge_minus20pct": (
                "minimum_expected_net_edge_bps = 3.2"),
            "neighbor_edge_plus20pct": (
                "minimum_expected_net_edge_bps = 4.8"),
            "permuted_labels": (
                "seed 20260728; permute finite fold-local calibration labels "
                "before fitting, retain real out-of-fold labels for diagnosis"
            ),
            "pbo": "leave-one-fold-out selection rank over four registered variants",
        },
        "promotion_criteria": {
            "gross_positive": True,
            "net_base_positive": True,
            "expectancy_strictly_positive": True,
            "profit_factor_strictly_above": 1.0,
            "minimum_positive_fold_share": 0.60,
            "pbo_maximum": 0.50,
            "minimum_round_trips": 60,
            "maximum_round_trips": 2000,
            "maximum_drawdown_fraction": 0.08,
            "net_without_best_symbol_positive": True,
            "symbol_concentration_hhi_maximum": 0.40,
            "net_without_best_month_positive": True,
            "costs_x1_5_positive": True,
            "costs_x2_minimum_fraction_of_base": -0.25,
            "both_parameter_neighbors_positive": True,
            "main_beats_simple_baseline": True,
            "both_ablations_do_not_dominate_main": True,
            "permuted_labels_not_positive": True,
            "ledger_reconciled": True,
            "zero_causal_or_governance_violations": True,
        },
        "conditional_next_steps": {
            "open_validation_only_if_all_train_criteria_pass": True,
            "open_test_only_if_validation_passes": True,
            "create_shadow_only_if_validation_and_test_pass": True,
            "create_demo_only_if_shadow_passes": True,
        },
        "profitable_strategy_demonstrated": False,
        "mainnet_authenticated": False,
        "real_money": False,
    }
    digest = hashlib.sha256(json.dumps(
        protocol, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")).hexdigest()
    return {**protocol, "protocol_sha256": digest}


def protocol_sha256(payload: dict) -> str:
    copy = dict(payload)
    claimed = copy.pop("protocol_sha256", None)
    actual = hashlib.sha256(json.dumps(
        copy, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")).hexdigest()
    if claimed is not None and claimed != actual:
        raise ValueError("protocol hash mismatch")
    return actual
