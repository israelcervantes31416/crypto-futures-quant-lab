"""Immutable B25 TRAIN protocol: candidates, thresholds and the gate.

Every numeric threshold in :data:`PROMOTION_CRITERIA` is written here **before any
candidate is executed** and is hashed into the freeze file together with the SHA-256
of every economic source file.  Changing a threshold after a result exists changes
the protocol hash and the freeze refuses to overwrite itself.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from .clock import ABSOLUTE_HARD_CAP_MS, HOUR_MS
from .costs import PROMOTIONAL_SCENARIO, cost_contract
from .data import sha256_file
from .model import Candidate
from .paths import B25_RESEARCH_ROOT, UPSTREAM_MANIFEST_PATH
from .policy import PolicyConfig, policy_contract
from .regime import PageHinkleyConfig, regime_contract
from .replay import ReplayConfig
from .statespace import SwitchingDLMConfig, state_contract

REPO_ROOT = Path(__file__).resolve().parents[1]
FREEZE_EVIDENCE_PATH = (
    REPO_ROOT / "docs/gates/b25/evidence/B25_PROTOCOL_FREEZE.json"
)
EXTERNAL_FREEZE_PATH = B25_RESEARCH_ROOT / "protocol/protocol_freeze.json"

ECONOMIC_SOURCES = (
    "clock.py",
    "costs.py",
    "data.py",
    "folds.py",
    "labels.py",
    "statespace.py",
    "volatility.py",
    "regime.py",
    "features.py",
    "distribution.py",
    "calibration.py",
    "model.py",
    "policy.py",
    "replay.py",
    "audit.py",
    "metrics.py",
    "stats.py",
    "pipeline.py",
    "protocol.py",
    # The gate decides the verdict and the campaign decides what is run and in what
    # order; both are economically load-bearing and belong inside the freeze.
    "gate.py",
    "campaign.py",
)

# --------------------------------------------------------------------------
# Feature blocks.  A candidate is a declared economic hypothesis over a block.
# --------------------------------------------------------------------------

VOLATILITY_BLOCK = (
    "ewma_vol_4h",
    "ewma_vol_24h",
    "ewma_vol_7d",
    "vol_compression",
    "vol_of_vol",
    "downside_semivol_24h",
)
LIQUIDITY_BLOCK = ("log_quote_mean_24h", "quote_surprise", "range_mean_4h")
STATE_BLOCK = (
    "beta_btc_dynamic",
    "beta_eth_dynamic",
    "beta_state_uncertainty",
    "idiosyncratic_drift_24h",
    "idiosyncratic_drift_uncertainty",
    "innovation_z",
    "xs_innovation_z",
    "turbulent_posterior",
    "break_intensity",
)
RESIDUAL_MOMENTUM_BLOCK = (
    "residual_momentum_4h",
    "residual_momentum_12h",
    "residual_momentum_24h",
    "xs_residual_momentum_4h",
    "xs_residual_momentum_12h",
    "xs_residual_momentum_24h",
)
PRICE_MOMENTUM_BLOCK = (
    "return_1h",
    "return_4h",
    "return_8h",
    "return_12h",
    "return_24h",
    "return_72h",
)
MICROSTRUCTURE_BLOCK = (
    "flow_imbalance_4h",
    "flow_imbalance_12h",
    "flow_persistence",
    "xs_flow_imbalance_4h",
    "basis_mark_index",
    "premium_close",
    "funding_mean_24h",
    "funding_mean_7d",
)
CALENDAR_BLOCK = (
    "bars_to_funding_sin",
    "bars_to_funding_cos",
    "hour_sin",
    "hour_cos",
)

CANDIDATES: tuple[Candidate, ...] = (
    Candidate(
        candidate_id="B25-H1-SIMPLE-BASELINE",
        family="BASELINE",
        economic_hypothesis=(
            "the cheapest defensible statement of an intraday edge: cross-sectional "
            "residual momentum against the BTC/ETH factor, scaled by volatility and "
            "liquidity, with a constant predictive scale.  Every more complex "
            "candidate must beat this on net economics or it is not worth its risk."
        ),
        features=(
            "xs_residual_momentum_4h",
            "xs_residual_momentum_12h",
            "ewma_vol_24h",
            "log_quote_mean_24h",
        ),
        ridge=50.0,
        scale_kind="CONSTANT",
    ),
    Candidate(
        candidate_id="B25-H2-STATE-SPACE-RESIDUAL",
        family="STATE_SPACE",
        economic_hypothesis=(
            "a switching dynamic linear model separates market motion from "
            "idiosyncratic drift better than any rolling regression, so the filtered "
            "residual state plus its own posterior uncertainty forecasts an "
            "executable 4-23h return that a rolling beta cannot see."
        ),
        features=STATE_BLOCK + RESIDUAL_MOMENTUM_BLOCK + VOLATILITY_BLOCK + LIQUIDITY_BLOCK,
        ridge=100.0,
        scale_kind="HAR",
    ),
    Candidate(
        candidate_id="B25-H3-MICROSTRUCTURE-CARRY",
        family="MICROSTRUCTURE",
        economic_hypothesis=(
            "taker-flow persistence, basis and funding carry are the observable "
            "footprints of positioning pressure, and that pressure mean-reverts or "
            "extends over 4-23h by more than the taker cost of trading it."
        ),
        features=MICROSTRUCTURE_BLOCK + VOLATILITY_BLOCK + LIQUIDITY_BLOCK + CALENDAR_BLOCK,
        ridge=50.0,
        scale_kind="HAR",
    ),
    Candidate(
        candidate_id="B25-H4-HIERARCHICAL-FULL",
        family="HIERARCHICAL",
        economic_hypothesis=(
            "market latent state, asset latent state, microstructure pressure and "
            "calendar structure are complementary rather than redundant, so the joint "
            "model beats each block alone after the extra estimation variance is paid."
        ),
        features=(
            STATE_BLOCK
            + RESIDUAL_MOMENTUM_BLOCK
            + PRICE_MOMENTUM_BLOCK
            + MICROSTRUCTURE_BLOCK
            + VOLATILITY_BLOCK
            + LIQUIDITY_BLOCK
            + CALENDAR_BLOCK
        ),
        ridge=250.0,
        scale_kind="HAR",
    ),
)

ABLATIONS: tuple[Candidate, ...] = (
    Candidate(
        candidate_id="B25-A1-H2-WITHOUT-STATE-SPACE",
        family="ABLATION",
        economic_hypothesis=(
            "removing the state-space block from H2 must degrade net economics, "
            "otherwise the Kalman layer is decoration."
        ),
        features=RESIDUAL_MOMENTUM_BLOCK + VOLATILITY_BLOCK + LIQUIDITY_BLOCK,
        ridge=100.0,
        scale_kind="HAR",
        notes="ablation of B25-H2-STATE-SPACE-RESIDUAL",
    ),
    Candidate(
        candidate_id="B25-A2-H4-CONSTANT-SCALE",
        family="ABLATION",
        economic_hypothesis=(
            "replacing the HAR conditional scale with a constant must degrade "
            "calibration and net economics, otherwise the scale model is decoration."
        ),
        features=CANDIDATES[3].features,
        ridge=250.0,
        scale_kind="CONSTANT",
        notes="ablation of B25-H4-HIERARCHICAL-FULL",
    ),
)

SENTINELS = (
    {
        "id": "B25-S1-LABEL-PERMUTATION",
        "purpose": "a block-permuted target must not produce an edge",
        "expectation": "net PnL indistinguishable from zero; gate must fail",
    },
    {
        "id": "B25-S2-FUTURE-SHIFT",
        "purpose": "features shifted one bar into the future must look spectacular",
        "expectation": "large positive net PnL, proving the harness detects leakage",
    },
)

# --------------------------------------------------------------------------
# The gate.  Frozen before results.
# --------------------------------------------------------------------------

PROMOTION_CRITERIA: dict = {
    "candidate_selection_rule": (
        "among the registered candidates (ablations and sentinels excluded), the "
        "highest FOLD_ISOLATED net PnL under the promotional scenario; if none "
        "satisfies every mandatory criterion the verdict is B25_TRAIN_NO_PASS and no "
        "candidate is promoted"
    ),
    "evaluation_mode_for_generalisation": "FOLD_ISOLATED",
    "evaluation_mode_for_survival": "CONTINUOUS_CAPITAL",
    "promotional_scenario": PROMOTIONAL_SCENARIO.name,
    "gross_pnl_usdt_strictly_positive": True,
    "net_pnl_usdt_strictly_positive": True,
    "expectancy_usdt_strictly_positive": True,
    "profit_factor_minimum": 1.10,
    "positive_fold_share_minimum": 0.60,
    "median_fold_net_usdt_strictly_positive": True,
    "cscv_pbo_maximum": 0.50,
    "deflated_sharpe_ratio_minimum": 0.90,
    "reality_check_p_value_maximum": 0.10,
    "maximum_drawdown_fraction": 0.20,
    "minimum_round_trips": 150,
    "minimum_active_days": 150,
    "maximum_turnover_equity_units": 300.0,
    "maximum_symbol_absolute_share": 0.35,
    "maximum_symbol_hhi": 0.25,
    "maximum_month_absolute_share": 0.30,
    "maximum_year_absolute_share": 0.50,
    "net_without_best_symbol_positive": True,
    "net_without_best_month_positive": True,
    "net_without_best_year_positive": True,
    "costs_x1_5_net_strictly_positive": True,
    "costs_x2_net_minimum_usdt": -100.0,
    "adverse_scenario_net_minimum_usdt": -100.0,
    "maximum_hard_cap_exit_share": 0.35,
    "minimum_each_direction_trade_share": 0.15,
    "mean_duration_hours_minimum": 1.0,
    "mean_duration_hours_maximum": ABSOLUTE_HARD_CAP_MS / HOUR_MS,
    "central_90_coverage_minimum": 0.82,
    "central_90_coverage_maximum": 0.96,
    "expected_calibration_error_maximum": 0.06,
    "must_beat_simple_baseline_net": True,
    "continuous_capital_net_strictly_positive": True,
    "ledger_audit_valid": True,
    "sentinel_future_shift_must_be_detected": True,
    "sentinel_label_permutation_must_fail": True,
    "zero_leakage_or_governance_violations": True,
}


def _hash_payload(payload: dict) -> str:
    value = {key: item for key, item in payload.items() if key != "protocol_sha256"}
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def protocol_payload(panel, feature_registry_hash: str, fold_contract: list[dict]) -> dict:
    payload = {
        "schema": "b25-protocol-freeze-v1",
        "mission": "B25-INTRADAY-STOCHASTIC-ALPHA-ENGINE",
        "scope": "TRAIN_ONLY",
        "frozen_before_candidate_results": True,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "bot": {
            "which_of_the_three": "INTRADAY",
            "scalping_bot_implemented": False,
            "swing_bot_implemented": False,
            "minimum_ordinary_hold_hours": 1,
            "core_horizons_hours": [4, 8, 12],
            "absolute_hard_cap_hours": ABSOLUTE_HARD_CAP_MS / HOUR_MS,
            "no_overnight_mechanism": (
                "the 23-hour absolute cap; in a 24/7 perpetual market no calendar "
                "close exists, and a UTC-midnight flat would truncate the 4-12h core "
                "band by clock accident.  The optional UTC flat is off by default."
            ),
        },
        "dataset": {
            "source": "B24 frozen multiyear acquisition, consumed read-only",
            "upstream_manifest_sha256": sha256_file(UPSTREAM_MANIFEST_PATH),
            "dataset_id": panel.dataset_id,
            "split_used_for_train": panel.split,
            "bars_including_warmup": panel.bars,
            "symbols": len(panel.symbols),
            "sealed_splits": ["VALIDATION", "TEST"],
            "sealed_splits_opened": [],
        },
        "feature_registry_sha256": feature_registry_hash,
        "code_hashes": {
            name: sha256_file(REPO_ROOT / "b25engine" / name)
            for name in ECONOMIC_SOURCES
        },
        "folds": fold_contract,
        "nesting": {
            "outer": "rolling-origin six-month evaluation windows inside TRAIN",
            "inner": "final 120 days of calibration, purged from the fit",
            "mean_model_fitted_on": "inner fit window only",
            "scale_and_conformal_law_fitted_on": "inner validation window",
            "horizon_selected_on": "inner validation window, economic criterion",
            "evaluation_window_never_used_for_any_choice": True,
        },
        "decision_grid": "confirmed 15m close landing on the hour",
        "execution": {
            "entry_delay_bars": 1,
            "entry_fill": "open[t+1]",
            "discretionary_exit_fill": "open[t+1]",
            "protective_stop": "intrabar adverse-or-equal with gap risk",
            "same_close_execution": False,
            "funding": "charged per settlement inside the holding window, gaps included",
            "hard_cap_enforcement": "exchange clock with an unconditional backstop",
            "quantity_step": 0.001,
            "minimum_notional_usdt": 100.0,
        },
        "costs": cost_contract(),
        "uncertainty": {
            "estimation_uncertainty": (
                "time-block cluster-robust sandwich standard error of the "
                "conditional mean; clusters are calendar weeks, which absorbs both "
                "overlapping-horizon serial dependence and cross-sectional "
                "dependence across the 40 perpetuals"
            ),
            "predictive_dispersion": (
                "HAR-style conditional scale on log squared residuals, with an "
                "empirical law of standardised residuals from the inner window"
            ),
            "conformal": "split conformal on scaled residuals, inner window",
            "separated_from_estimation_error": True,
            "rmse_over_sqrt_n_used_as_predictive_interval": False,
        },
        "state_space": state_contract(SwitchingDLMConfig()),
        "regime": regime_contract(PageHinkleyConfig()),
        "policy": policy_contract(PolicyConfig()),
        "risk": {
            "economic_leverage_primary": 1.0,
            "demo_maximum_leverage_if_authorised": 2.0,
            "leverage_3x_enabled": False,
            "leverage_5x_enabled": False,
            "leverage_6x_enabled": False,
            "isolated": True,
            "risk_fraction_per_position": ReplayConfig().risk_fraction_per_position,
            "maximum_notional_fraction": ReplayConfig().maximum_notional_fraction,
            "maximum_positions": ReplayConfig().maximum_positions,
            "maximum_same_direction": ReplayConfig().maximum_same_direction,
            "maximum_aggregate_absolute_beta":
                ReplayConfig().maximum_aggregate_absolute_beta,
            "maximum_drawdown_fraction": ReplayConfig().maximum_drawdown_fraction,
            "daily_loss_limit_fraction": ReplayConfig().daily_loss_limit_fraction,
            "daily_kill_releases_at_utc_rollover": True,
            "drawdown_kill_is_terminal": True,
            "stop_required": True,
            "add_to_loser": False,
            "resize_up": False,
            "martingale": False,
            "averaging_down": False,
            "grid_without_stop": False,
        },
        "candidates": [candidate.as_dict() for candidate in CANDIDATES],
        "ablations": [candidate.as_dict() for candidate in ABLATIONS],
        "sentinels": list(SENTINELS),
        "trial_budget": {
            "registered_candidates": len(CANDIDATES),
            "registered_ablations": len(ABLATIONS),
            "sentinels": len(SENTINELS),
            "post_result_retuning": False,
            "threshold_changes_after_results": False,
            "all_trials_enter_the_deflation": True,
        },
        "mandatory_stress": [
            "BASE_TAKER_EXECUTABLE",
            "HYBRID_MAKER_TAKER_EXECUTABLE",
            "ADVERSE_EXECUTABLE",
            "COSTS_X1_5",
            "COSTS_X2",
            "DELAYED_ENTRY_ONE_EXTRA_BAR",
            "EXCLUDE_BEST_SYMBOL",
            "EXCLUDE_BEST_MONTH",
            "EXCLUDE_BEST_YEAR",
            "REDUCED_UNIVERSE_TOP10",
            "ABLATIONS",
            "LABEL_PERMUTATION",
            "FUTURE_SHIFT_SENTINEL",
        ],
        "promotion_criteria": PROMOTION_CRITERIA,
        "authorised_terminal_states": [
            "B25_REPLAY_REPAIR_FAILED",
            "B25_TRAIN_NO_PASS",
            "B25_VALIDATION_FAIL",
            "B25_TEST_FAIL",
            "B25_SHADOW_CANDIDATE_RUNNING",
            "B25_DEMO_CANDIDATE_RUNNING",
        ],
        "conditional_next_steps": {
            "open_validation_only_if_train_pass": True,
            "open_test_only_if_validation_pass": True,
            "shadow_only_if_test_pass": True,
            "demo_only_if_shadow_and_parity_pass": True,
        },
        "mainnet_authenticated": False,
        "real_money": False,
        "profitable_strategy_demonstrated": False,
    }
    return {**payload, "protocol_sha256": _hash_payload(payload)}


def verify_protocol(payload: dict) -> str:
    actual = _hash_payload(payload)
    if payload.get("protocol_sha256") != actual:
        raise ValueError("B25 protocol hash mismatch")
    if not payload.get("frozen_before_candidate_results"):
        raise ValueError("B25 protocol is not pre-result frozen")
    if payload["scope"] != "TRAIN_ONLY":
        raise ValueError("B25 protocol scope is not TRAIN_ONLY")
    if payload["dataset"]["sealed_splits_opened"]:
        raise ValueError("a sealed split was opened before TRAIN")
    return actual


def verify_frozen_code_hashes(payload: dict) -> None:
    frozen = payload.get("code_hashes", {})
    if set(frozen) != set(ECONOMIC_SOURCES):
        raise ValueError("B25 frozen economic-code inventory mismatch")
    for name, expected in frozen.items():
        actual = sha256_file(REPO_ROOT / "b25engine" / name)
        if actual != expected:
            raise ValueError(f"B25 frozen code hash mismatch: {name}")


def write_protocol_freeze(panel, feature_registry_hash: str, fold_contract: list[dict]) -> dict:
    payload = protocol_payload(panel, feature_registry_hash, fold_contract)
    verify_protocol(payload)
    for path in (EXTERNAL_FREEZE_PATH, FREEZE_EVIDENCE_PATH):
        if path.exists():
            existing = json.loads(path.read_text(encoding="utf-8"))
            if existing.get("protocol_sha256") != payload["protocol_sha256"]:
                raise ValueError(
                    f"refusing to overwrite the B25 freeze with different content: {path}"
                )
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    return payload


def load_protocol_freeze() -> dict:
    external = json.loads(EXTERNAL_FREEZE_PATH.read_text(encoding="utf-8"))
    versioned = json.loads(FREEZE_EVIDENCE_PATH.read_text(encoding="utf-8"))
    if external != versioned:
        raise ValueError("external and versioned B25 freezes differ")
    verify_protocol(external)
    return external
