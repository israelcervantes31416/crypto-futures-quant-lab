"""Immutable B24 TRAIN protocol and candidate registry."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from .archive import CONFIG_PATH, sha256_file
from .costs import cost_contract
from .features import feature_registry_sha256
from .forecast import build_folds
from .panel import Panel
from .paths import B24_RESEARCH_ROOT

REPO_ROOT = Path(__file__).resolve().parents[1]
FREEZE_EVIDENCE_PATH = (
    REPO_ROOT / "docs/gates/b24/evidence/B24_PROTOCOL_FREEZE.json"
)
EXTERNAL_FREEZE_PATH = B24_RESEARCH_ROOT / "protocol/protocol_freeze.json"

CANDIDATES = (
    {
        "candidate_id": "B24-A-REGULARIZED-STATISTICAL",
        "family": "BASELINE_STATISTICAL",
        "economic_hypothesis": (
            "persistent multi-horizon return, flow and basis information can "
            "forecast a real 4h/8h/12h return large enough to clear executable "
            "taker costs without high turnover"
        ),
        "features": (
            "return_1h",
            "return_4h",
            "return_8h",
            "return_12h",
            "return_24h",
            "return_72h",
            "ewma_vol_4h",
            "ewma_vol_24h",
            "realised_vol_7d",
            "flow_imbalance_4h",
            "flow_imbalance_12h",
            "range_mean_4h",
            "basis_mark_index",
            "premium_close",
            "funding_mean_24h",
            "log_quote_mean_24h",
        ),
        "model": "pooled winsorized standardized ridge ensemble",
        "calibration_windows_days": (180, 365, "expanding"),
        "ridge": 25.0,
        "horizons_bars": (16, 32, 48),
        "entry": "one-sided 80% coefficient-stability LCB clears full cost+safety",
        "exit": "forecast deterioration, stop, risk, or 23h hard cap",
        "sizing": "0.35% equity risk; <=12.5% equity notional; no resize-up",
        "rejection": "any mandatory TRAIN criterion fails",
    },
    {
        "candidate_id": "B24-B-DYNAMIC-FACTOR-RESIDUAL",
        "family": "DYNAMIC_FACTOR",
        "economic_hypothesis": (
            "a causal 30-day BTC/ETH common-factor beta separates persistent "
            "idiosyncratic returns from market motion, improving executable "
            "multi-horizon forecasts and temporal stability"
        ),
        "features": (
            "return_1h",
            "return_4h",
            "return_8h",
            "return_12h",
            "return_24h",
            "common_return_4h",
            "common_return_12h",
            "common_return_24h",
            "beta_common_30d",
            "residual_return_4h",
            "residual_return_12h",
            "residual_return_24h",
            "ewma_vol_4h",
            "ewma_vol_24h",
            "realised_vol_7d",
            "flow_imbalance_4h",
            "flow_imbalance_12h",
            "basis_mark_index",
            "premium_close",
            "funding_mean_24h",
            "funding_mean_7d",
            "log_quote_mean_24h",
            "relative_return_4h",
            "relative_return_24h",
        ),
        "model": "dynamic-factor pooled ridge ensemble",
        "calibration_windows_days": (180, 365, "expanding"),
        "ridge": 50.0,
        "horizons_bars": (16, 32, 48),
        "entry": "one-sided 80% coefficient-stability LCB clears full cost+safety",
        "exit": "forecast deterioration, stop, risk, or 23h hard cap",
        "sizing": "0.35% equity risk; <=12.5% equity notional; no resize-up",
        "rejection": "any mandatory TRAIN criterion fails",
        "ablations": (
            {
                "id": "B24-B-ABLATION-NO-RESIDUAL",
                "remove": (
                    "beta_common_30d",
                    "residual_return_4h",
                    "residual_return_12h",
                    "residual_return_24h",
                ),
                "purpose": "factor/residual layer must improve net economics",
            },
        ),
    },
)


def _hash_payload(payload: dict) -> str:
    value = dict(payload)
    value.pop("protocol_sha256", None)
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, separators=(",", ":")
    ).encode()).hexdigest()


def protocol_payload(panel: Panel, feature_registry: dict) -> dict:
    folds = build_folds(panel)
    candidates = []
    for candidate in CANDIDATES:
        row = dict(candidate)
        row["features"] = list(row["features"])
        row["calibration_windows_days"] = list(
            row["calibration_windows_days"]
        )
        row["horizons_bars"] = list(row["horizons_bars"])
        if "ablations" in row:
            row["ablations"] = [
                {**ablation, "remove": list(ablation["remove"])}
                for ablation in row["ablations"]
            ]
        candidates.append(row)
    payload = {
        "schema": "b24-protocol-freeze-v1",
        "mission": "B24",
        "scope": "TRAIN_ONLY",
        "frozen_before_candidate_results": True,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "dataset": {
            "dataset_id": panel.dataset_id,
            "manifest_sha256": panel.manifest_sha256,
            "split": panel.split,
            "bars_including_warmup": panel.bars,
            "symbols": len(panel.symbols),
            "sealed_splits": ["VALIDATION", "TEST"],
            "sealed_splits_opened": [],
        },
        "data_config_sha256": sha256_file(CONFIG_PATH),
        "feature_registry_sha256": feature_registry_sha256(
            feature_registry
        ),
        "code_hashes": {
            path.name: sha256_file(path)
            for path in (
                REPO_ROOT / "b24alpha/features.py",
                REPO_ROOT / "b24alpha/forecast.py",
                REPO_ROOT / "b24alpha/costs.py",
                REPO_ROOT / "b24alpha/decision.py",
                REPO_ROOT / "b24alpha/replay.py",
                REPO_ROOT / "b24alpha/metrics.py",
                REPO_ROOT / "b24alpha/audit.py",
                REPO_ROOT / "b24alpha/gates.py",
                REPO_ROOT / "b24alpha/safety.py",
                REPO_ROOT / "b24alpha/campaign.py",
                REPO_ROOT / "b24alpha/protocol.py",
            )
        },
        "folds": [
            {
                "index": fold.index,
                "calibration_start": fold.calibration_start,
                "calibration_end": fold.calibration_end,
                "evaluation_start": fold.evaluation_start,
                "evaluation_end": fold.evaluation_end,
                "purge_bars": fold.purge_bars,
                "embargo_bars": 8,
            }
            for fold in folds
        ],
        "decision_grid": "hourly at confirmed 15m close where index%4==3",
        "execution": {
            "entry_delay_bars": 1,
            "entry_fill": "open[t+1]",
            "discretionary_exit_fill": "open[t+1]",
            "protective_stop": "intrabar adverse-or-equal stop with gap risk",
            "same_close_execution": False,
            "funding": "observed settlement applied after the held bar",
            "partial_fills": True,
            "missed_fills_in_adverse": True,
            "quantity_step": 0.001,
            "minimum_notional_usdt": 100.0,
        },
        "costs": cost_contract(),
        "risk": {
            "economic_leverage_primary": 1.0,
            "operational_leverage_diagnostic": 2.0,
            "demo_maximum_leverage_if_authorized": 2.0,
            "leverage_3x_enabled": False,
            "leverage_5x_enabled": False,
            "leverage_6x_enabled": False,
            "isolated": True,
            "risk_fraction_per_position": 0.0035,
            "maximum_notional_fraction": 0.125,
            "maximum_positions": 3,
            "maximum_same_direction": 2,
            "maximum_drawdown_fraction": 0.20,
            "daily_loss_limit_fraction": 0.04,
            "hard_cap_bars": 92,
            "hard_cap_hours": 23,
            "minimum_hold_bars": 4,
            "stop_required": True,
            "add_to_loser": False,
            "resize_up": False,
            "martingale": False,
        },
        "candidates": candidates,
        "candidate_budget": {
            "maximum_families": 3,
            "registered_now": 2,
            "candidate_c_condition": (
                "only if A or B has positive gross edge and failures are "
                "localized; otherwise C is not built"
            ),
            "post_result_retuning": False,
            "fourth_family": False,
            "maximum_complete_attempts": 3,
            "candidate_c_template": {
                "id": "B24-C-CAUSAL-REGIME-SELECTOR",
                "source": "better positive-gross forecast among A/B",
                "volatility_ratio_minimum": 0.75,
                "volatility_ratio_maximum": 1.50,
                "absolute_dynamic_beta_maximum": 2.0,
                "new_model_fit": False,
            },
        },
        "mandatory_stress": [
            "BASE_EXECUTABLE",
            "MAKER_DIAGNOSTIC_NON_PROMOTIONAL",
            "COSTS_X1_5",
            "COSTS_X2",
            "DELAYED_ENTRY_ONE_EXTRA_BAR",
            "ADVERSE_EXECUTABLE",
            "PARTIAL_AND_MISSED_FILLS",
            "EXCLUDE_BEST_SYMBOL",
            "EXCLUDE_BEST_MONTH",
            "EXCLUDE_BEST_YEAR",
            "SAFETY_MARGIN_MINUS20PCT",
            "SAFETY_MARGIN_PLUS20PCT",
            "REDUCED_UNIVERSE_TOP10",
            "ABLATIONS",
            "LABEL_PERMUTATION",
            "FUTURE_SHIFT_SENTINEL",
            "PLACEBO_30D_SHIFT",
        ],
        "promotion_criteria": {
            "gross_pnl_strictly_positive": True,
            "net_base_strictly_positive": True,
            "expectancy_strictly_positive": True,
            "profit_factor_minimum": 1.10,
            "positive_fold_share_minimum": 0.60,
            "median_fold_net_strictly_positive": True,
            "pbo_maximum": 0.50,
            "costs_x1_5_net_strictly_positive": True,
            "costs_x2_net_minimum_usdt": -100.0,
            "maximum_drawdown_fraction": 0.20,
            "minimum_round_trips": 120,
            "minimum_active_days": 120,
            "maximum_turnover_equity_units": 300.0,
            "maximum_symbol_absolute_share": 0.35,
            "maximum_symbol_hhi": 0.25,
            "maximum_month_absolute_share": 0.30,
            "maximum_year_absolute_share": 0.50,
            "both_safety_margin_neighbors_net_positive": True,
            "net_without_best_symbol_positive": True,
            "net_without_best_month_positive": True,
            "net_without_best_year_positive": True,
            "maximum_hard_cap_exit_share": 0.35,
            "minimum_each_direction_trade_share": 0.15,
            "accounting_error_maximum": 1e-9,
            "zero_leakage_or_governance_violations": True,
        },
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
    claimed = payload.get("protocol_sha256")
    actual = _hash_payload(payload)
    if claimed != actual:
        raise ValueError("B24 protocol hash mismatch")
    if not payload.get("frozen_before_candidate_results"):
        raise ValueError("B24 protocol is not pre-result frozen")
    if payload["scope"] != "TRAIN_ONLY":
        raise ValueError("B24 protocol scope is not TRAIN_ONLY")
    if payload["dataset"]["sealed_splits_opened"]:
        raise ValueError("sealed split was opened before TRAIN")
    return actual


def verify_frozen_code_hashes(payload: dict) -> None:
    frozen = payload.get("code_hashes", {})
    expected_names = {
        "features.py",
        "forecast.py",
        "costs.py",
        "decision.py",
        "replay.py",
        "metrics.py",
        "audit.py",
        "gates.py",
        "safety.py",
        "campaign.py",
        "protocol.py",
    }
    if set(frozen) != expected_names:
        raise ValueError("B24 frozen economic-code inventory mismatch")
    for name, expected_sha256 in frozen.items():
        current_sha256 = sha256_file(REPO_ROOT / "b24alpha" / name)
        if current_sha256 != expected_sha256:
            raise ValueError(f"B24 frozen code hash mismatch: {name}")


def write_protocol_freeze(panel: Panel, feature_registry: dict) -> dict:
    payload = protocol_payload(panel, feature_registry)
    verify_protocol(payload)
    for path in (EXTERNAL_FREEZE_PATH, FREEZE_EVIDENCE_PATH):
        if path.exists():
            existing = json.loads(path.read_text(encoding="utf-8"))
            if existing != payload:
                raise ValueError(f"refusing to overwrite B24 freeze: {path}")
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    return payload


def load_protocol_freeze() -> dict:
    external = json.loads(
        EXTERNAL_FREEZE_PATH.read_text(encoding="utf-8")
    )
    versioned = json.loads(
        FREEZE_EVIDENCE_PATH.read_text(encoding="utf-8")
    )
    if external != versioned:
        raise ValueError("external and versioned B24 freezes differ")
    verify_protocol(external)
    verify_frozen_code_hashes(external)
    return external
