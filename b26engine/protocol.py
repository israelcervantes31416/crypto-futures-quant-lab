"""Immutable B26 TRAIN protocol, hashed before confirmation."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from b25engine.clock import ABSOLUTE_HARD_CAP_MS, HOUR_MS
from b25engine.costs import cost_contract
from b25engine.data import sha256_file
from b25engine.folds import fold_contract
from b25engine.paths import UPSTREAM_MANIFEST_PATH
from b25engine.policy import PolicyConfig, policy_contract
from b25engine.replay import ReplayConfig

from .governance import definitions_hash
from .durable import atomic_write, canonical_json
from .model import CONFIRMATION_CANDIDATE, VARIANT_IDS, expert_contract
from .paths import B26_DATA_ROOT, B26_RESEARCH_ROOT
from .regime import RegimeConfig, REGIMES

REPO_ROOT = Path(__file__).resolve().parents[1]
FREEZE_EVIDENCE_PATH = (
    REPO_ROOT / "docs/gates/b26/evidence/B26_PROTOCOL_FREEZE.json"
)
EXTERNAL_FREEZE_PATH = B26_RESEARCH_ROOT / "protocol/protocol_freeze.json"
NORMALIZED_INVENTORY_PATH = B26_RESEARCH_ROOT / "normalized/inventory.json"
ACQUISITION_REPORT_PATH = B26_DATA_ROOT / "acquisition/report.json"

B25_ECONOMIC_SOURCES = (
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
    "policy.py",
    "replay.py",
    "audit.py",
    "metrics.py",
    "stats.py",
)
B26_ECONOMIC_SOURCES = (
    "paths.py",
    "acquisition.py",
    "regime.py",
    "features.py",
    "pipeline.py",
    "survival.py",
    "router.py",
    "portfolio.py",
    "model.py",
    "evaluation.py",
    "stats.py",
    "governance.py",
    "gate.py",
    "protocol.py",
    "campaign.py",
    "terminal.py",
    "durable.py",
    "campaign2.py",
)

CONFIRMATION_2_EVIDENCE_PATH = (
    REPO_ROOT / "docs/gates/b26/evidence/confirmation_2/B26_PROTOCOL_FREEZE.json"
)
CONFIRMATION_2_EXTERNAL_FREEZE_PATH = (
    B26_RESEARCH_ROOT / "confirmation_2/protocol/protocol_freeze.json"
)
CONFIRMATION_2_CHANGE_MANIFEST_PATH = (
    REPO_ROOT
    / "docs/gates/b26/evidence/confirmation_2/B26_CONFIRMATION_2_CHANGE_MANIFEST.json"
)

ECONOMIC_PARITY_FIELDS = (
    "dataset",
    "feature_registry_sha256",
    "hypothesis_definitions_sha256",
    "folds",
    "nesting",
    "regime",
    "experts_and_router",
    "registered_comparisons",
    "distribution",
    "survival_and_actions",
    "portfolio",
    "execution",
    "risk",
    "mandatory_metrics",
    "mandatory_stress",
    "promotion_criteria",
    "conditional_next_steps",
)

PROMOTION_CRITERIA = {
    "confirmation_candidate": CONFIRMATION_CANDIDATE,
    "selection_rule": (
        "candidate fixed structurally before outer-fold results; no selection "
        "by maximum confirmation PnL"
    ),
    "promotional_scenario": "BASE_TAKER_EXECUTABLE",
    "gross_edge_bps_minimum": 20.0,
    "net_pnl_usdt_minimum": 250.0,
    "net_edge_bps_minimum": 5.0,
    "profit_factor_minimum": 1.10,
    "positive_fold_share_minimum": 5.0 / 7.0,
    "positive_year_share_minimum": 0.75,
    "worst_year_net_minimum_usdt": -150.0,
    "cscv_pbo_maximum": 0.50,
    "deflated_sharpe_ratio_minimum": 0.90,
    "reality_check_p_value_maximum": 0.10,
    "spa_p_value_maximum": 0.10,
    "maximum_drawdown_fraction": 0.20,
    "minimum_round_trips": 150,
    "minimum_active_days": 150,
    "maximum_turnover_equity_units": 300.0,
    "maximum_symbol_absolute_share": 0.35,
    "maximum_year_absolute_share": 0.50,
    "maximum_regime_absolute_share": 0.50,
    "costs_x2_net_minimum_usdt": -150.0,
    "adverse_net_minimum_usdt": -150.0,
    "delayed_entry_net_minimum_usdt": -100.0,
    "parameter_neighbor_net_minimum_usdt": -100.0,
    "maximum_hard_cap_exit_share": 0.35,
    "minimum_each_direction_trade_share": 0.15,
    "central_90_coverage_minimum": 0.82,
    "central_90_coverage_maximum": 0.96,
    "expected_calibration_error_maximum": 0.06,
    "minimum_net_improvement_over_b25_usdt": 200.0,
    "minimum_gross_bps_improvement_over_b25": 5.0,
}


def _hash_payload(payload: dict) -> str:
    clean = {key: value for key, value in payload.items() if key != "protocol_sha256"}
    return hashlib.sha256(
        json.dumps(clean, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def aggregate_code_hash() -> str:
    digest = hashlib.sha256()
    for folder, names in (
        ("b25engine", B25_ECONOMIC_SOURCES),
        ("b26engine", B26_ECONOMIC_SOURCES),
    ):
        for name in names:
            path = REPO_ROOT / folder / name
            digest.update(f"{folder}/{name}\0".encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def data_contract_hash() -> str:
    if not ACQUISITION_REPORT_PATH.is_file():
        raise RuntimeError("B26 acquisition report is absent")
    if not NORMALIZED_INVENTORY_PATH.is_file():
        raise RuntimeError("B26 normalized inventory is absent")
    digest = hashlib.sha256()
    for path in (
        UPSTREAM_MANIFEST_PATH,
        ACQUISITION_REPORT_PATH,
        NORMALIZED_INVENTORY_PATH,
    ):
        digest.update(str(path).encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def protocol_payload(
    panel,
    *,
    feature_registry_sha256: str,
    folds,
    preconfirmation_registry_sha256: str,
) -> dict:
    inventory = json.loads(NORMALIZED_INVENTORY_PATH.read_text(encoding="utf-8"))
    acquisition = json.loads(ACQUISITION_REPORT_PATH.read_text(encoding="utf-8"))
    code_hashes = {
        **{
            f"b25engine/{name}": sha256_file(REPO_ROOT / "b25engine" / name)
            for name in B25_ECONOMIC_SOURCES
        },
        **{
            f"b26engine/{name}": sha256_file(REPO_ROOT / "b26engine" / name)
            for name in B26_ECONOMIC_SOURCES
        },
    }
    config = ReplayConfig()
    regime = RegimeConfig()
    payload = {
        "schema": "b26-train-protocol-freeze-v1",
        "mission": "B26-ORTHOGONAL-REGIME-MOE-INTRADAY-ALPHA",
        "scope": "WARMUP_AND_TRAIN_ONLY",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "frozen_before_confirmation_results": True,
        "confirmation_attempt_limit": 1,
        "confirmation_candidate": CONFIRMATION_CANDIDATE,
        "dataset": {
            "b24_dataset_id": panel.dataset_id,
            "b24_manifest_sha256": sha256_file(UPSTREAM_MANIFEST_PATH),
            "b26_data_contract_sha256": data_contract_hash(),
            "split": panel.split,
            "bars_including_warmup": panel.bars,
            "symbols": len(panel.symbols),
            "orthogonal_acquisition": acquisition,
            "normalized_inventory": inventory,
            "sealed_splits": ["VALIDATION", "TEST"],
            "sealed_splits_opened": [],
            "synthetic_observations": False,
            "causal_availability_enforced": True,
        },
        "feature_registry_sha256": feature_registry_sha256,
        "hypothesis_definitions_sha256": definitions_hash(),
        "preconfirmation_registry_sha256": preconfirmation_registry_sha256,
        "aggregate_code_sha256": aggregate_code_hash(),
        "code_hashes": code_hashes,
        "folds": fold_contract(folds, panel.opens),
        "nesting": {
            "outer": "seven six-month rolling-origin TRAIN folds",
            "inner": "120-day validation strictly inside each fit span",
            "purge_bars": folds[0].purge_bars,
            "embargo_bars": folds[0].embargo_bars,
            "expert_fit": "inner-fit only",
            "router_fit": "inner-validation OOF predictions only",
            "outer_results_used_for_any_weight_or_parameter": False,
        },
        "regime": {
            "states": list(REGIMES),
            "trend_horizon_bars": regime.trend_horizon_bars,
            "trend_and_volatility_same_horizon": True,
            "dimensionless_inputs": True,
            "persistence": regime.persistence,
            "stress_transition_unknown_nontradable": True,
        },
        "experts_and_router": expert_contract(),
        "registered_comparisons": list(VARIANT_IDS),
        "distribution": {
            "horizons_bars": [16, 32, 48, 92],
            "single_horizon_selected_per_fold": False,
            "mean_uncertainty": "cluster-robust sandwich",
            "predictive_dispersion": "inner-validation HAR residual scale",
            "law": "fold-specific empirical scaled residual law",
            "calibration_groups": [
                "fold",
                "year",
                "regime",
                "asset",
                "dominant horizon",
                "LONG/SHORT",
                "volatility tercile",
                "liquidity tercile",
            ],
        },
        "survival_and_actions": {
            "competing_events": [
                "STOP_FIRST",
                "EDGE_DECAY_FIRST",
                "REGIME_BREAK_FIRST",
                "LIQUIDITY_BREAK_FIRST",
                "TIME_CAP_FIRST",
            ],
            "hard_cap_hours": ABSOLUTE_HARD_CAP_MS / HOUR_MS,
            "clock_primary_exit": False,
            "policy": policy_contract(PolicyConfig()),
        },
        "portfolio": {
            "incumbent": "B25 greedy maximum three positions",
            "challenger": "exact robust mean-CVaR subset enumeration",
            "promotion_rule": "only if inner OOF economics beat greedy",
            "full_kelly": False,
            "maximum_positions": config.maximum_positions,
        },
        "execution": {
            "promotional": "BASE_TAKER_EXECUTABLE",
            "hybrid": "non-promotional stress because queue history is insufficient",
            "adverse": "ADVERSE_EXECUTABLE",
            "entry": "confirmed close t -> open t+1",
            "funding": "every settlement inside half-open holding interval",
            "cost_contract": cost_contract(),
        },
        "risk": {
            "leverage_economic": 1.0,
            "maximum_demo_leverage_if_later_authorised": 2.0,
            "risk_fraction_per_position": config.risk_fraction_per_position,
            "maximum_notional_fraction": config.maximum_notional_fraction,
            "maximum_drawdown_fraction": config.maximum_drawdown_fraction,
            "stop_required": True,
            "martingale": False,
            "averaging_down": False,
            "add_to_losers": False,
            "resize_up": False,
        },
        "mandatory_metrics": [
            "gross/net/expectancy/PF/Calmar/Sharpe",
            "DSR/PBO/White Reality Check/SPA",
            "drawdown/duration/CVaR/expected shortfall",
            "turnover/costs/funding/slippage",
            "hit rate/payoff/active days/round trips/MAE/MFE",
            "calibration/coverage/concentration/stability",
        ],
        "mandatory_stress": [
            "costs x1.5",
            "costs x2",
            "adverse executable",
            "hybrid maker/taker non-promotional",
            "delayed entry",
            "maker misses/fallback/partial-fill capacity",
            "exclude best symbol/month/year/regime",
            "parameter neighbours",
            "feature/orthogonal/expert/router ablation",
            "universe reduction",
            "regime perturbation",
            "label permutation",
            "future shift",
            "placebo",
            "temporal bootstrap",
        ],
        "promotion_criteria": PROMOTION_CRITERIA,
        "conditional_next_steps": {
            "open_validation_only_if_train_pass": True,
            "open_test_only_if_validation_pass": True,
            "shadow_trading_only_if_test_pass": True,
            "demo_only_after_shadow_and_parity_pass": True,
        },
        "authorised_failure_state": "B26_TRAIN_NO_PASS",
        "mainnet_authenticated": False,
        "real_money": False,
        "profitable_strategy_demonstrated": False,
    }
    return {**payload, "protocol_sha256": _hash_payload(payload)}


def verify_protocol(payload: dict) -> str:
    actual = _hash_payload(payload)
    if payload.get("protocol_sha256") != actual:
        raise RuntimeError("B26 protocol hash mismatch")
    if payload.get("scope") != "WARMUP_AND_TRAIN_ONLY":
        raise RuntimeError("B26 protocol escaped TRAIN scope")
    if payload["dataset"].get("sealed_splits_opened"):
        raise RuntimeError("sealed split was opened")
    if not payload.get("frozen_before_confirmation_results"):
        raise RuntimeError("protocol not marked pre-result")
    return actual


def verify_frozen_code_hashes(payload: dict) -> None:
    expected = payload.get("code_hashes", {})
    for relative, digest in expected.items():
        actual = sha256_file(REPO_ROOT / relative)
        if actual != digest:
            raise RuntimeError(f"B26 frozen code hash mismatch: {relative}")


def write_protocol_freeze(
    panel,
    *,
    feature_registry_sha256: str,
    folds,
    preconfirmation_registry_sha256: str,
) -> dict:
    payload = protocol_payload(
        panel,
        feature_registry_sha256=feature_registry_sha256,
        folds=folds,
        preconfirmation_registry_sha256=preconfirmation_registry_sha256,
    )
    verify_protocol(payload)
    for path in (FREEZE_EVIDENCE_PATH, EXTERNAL_FREEZE_PATH):
        if path.exists():
            existing = json.loads(path.read_text(encoding="utf-8"))
            if existing.get("protocol_sha256") != payload["protocol_sha256"]:
                raise RuntimeError(f"refusing to overwrite B26 freeze: {path}")
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    return payload


def load_protocol_freeze(*, verify_code: bool = True) -> dict:
    external = json.loads(EXTERNAL_FREEZE_PATH.read_text(encoding="utf-8"))
    versioned = json.loads(FREEZE_EVIDENCE_PATH.read_text(encoding="utf-8"))
    if external != versioned:
        raise RuntimeError("external and versioned B26 freezes differ")
    verify_protocol(external)
    if verify_code:
        verify_frozen_code_hashes(external)
    return external


def confirmation_2_payload(
    *,
    source_commit: str,
    preconfirmation_registry_sha256: str,
) -> dict:
    """Derive Confirmation 2 by copying every economic field byte-for-byte."""
    parent = load_protocol_freeze(verify_code=False)
    if not CONFIRMATION_2_CHANGE_MANIFEST_PATH.is_file():
        raise RuntimeError("B26 Confirmation 2 change manifest is absent")
    code_hashes = {
        **{
            f"b25engine/{name}": sha256_file(REPO_ROOT / "b25engine" / name)
            for name in B25_ECONOMIC_SOURCES
        },
        **{
            f"b26engine/{name}": sha256_file(REPO_ROOT / "b26engine" / name)
            for name in B26_ECONOMIC_SOURCES
        },
    }
    payload = {
        key: parent[key]
        for key in ECONOMIC_PARITY_FIELDS
    }
    payload.update(
        {
            "schema": "b26-train-protocol-freeze-v2",
            "mission": "B26_CONFIRMATION_2_TECHNICAL_RECOVERY",
            "scope": "WARMUP_AND_TRAIN_ONLY",
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "frozen_before_confirmation_results": True,
            "confirmation_number": 2,
            "confirmation_attempt_limit": 1,
            "third_confirmation_authorised": False,
            "confirmation_candidate": parent["confirmation_candidate"],
            "parent_confirmation": {
                "number": 1,
                "classification":
                    "B26_CONFIRMATION_1_TECHNICAL_ABORT",
                "protocol_sha256": parent["protocol_sha256"],
                "protocol_file_sha256": sha256_file(FREEZE_EVIDENCE_PATH),
                "original_commit":
                    "dea328a77976eb6463866e9ec40a0cc88f334fd2",
                "resume_permitted": False,
                "reason": "OOF predictions and replay ledgers were not persisted",
            },
            "technical_recovery": {
                "authority": "USER B26 RECOVERY 2026-07-28",
                "reason":
                    "terminal calibration boundary defect before economic gate",
                "change_manifest_path": str(
                    CONFIRMATION_2_CHANGE_MANIFEST_PATH.relative_to(REPO_ROOT)
                ).replace("\\", "/"),
                "change_manifest_sha256": sha256_file(
                    CONFIRMATION_2_CHANGE_MANIFEST_PATH
                ),
                "source_commit": source_commit,
                "terminal_semantics":
                    "close[t] requires real executable open[t+1]",
                "horizon_masks": [
                    "executable_4h",
                    "executable_8h",
                    "executable_12h",
                    "executable_23h",
                ],
                "durable_stages": [
                    "STAGE_0_FREEZE_VERIFIED",
                    "STAGE_1_MODELS_FIT",
                    "STAGE_2_OOF_PREDICTIONS_PERSISTED",
                    "STAGE_3_REPLAYS_PERSISTED",
                    "STAGE_4_CALIBRATION_PERSISTED",
                    "STAGE_5_STRESS_PERSISTED",
                    "STAGE_6_MULTIPLICITY_PERSISTED",
                    "STAGE_7_GATE_PERSISTED",
                    "STAGE_8_CONFIRMATION_COMPLETE",
                ],
            },
            "preconfirmation_registry_sha256":
                preconfirmation_registry_sha256,
            "aggregate_code_sha256": aggregate_code_hash(),
            "code_hashes": code_hashes,
            "authorised_failure_states": [
                "B26_CONFIRMATION_2_TECHNICAL_ABORT",
                "B26_TRAIN_NO_PASS",
            ],
            "mainnet_authenticated": False,
            "real_money": False,
            "profitable_strategy_demonstrated": False,
        }
    )
    return {**payload, "protocol_sha256": _hash_payload(payload)}


def verify_confirmation_2_economic_parity(payload: dict) -> None:
    parent = load_protocol_freeze(verify_code=False)
    for field in ECONOMIC_PARITY_FIELDS:
        current = json.dumps(
            payload[field], sort_keys=True, separators=(",", ":")
        ).encode()
        previous = json.dumps(
            parent[field], sort_keys=True, separators=(",", ":")
        ).encode()
        if current != previous:
            raise RuntimeError(
                f"Confirmation 2 changes frozen economics: {field}"
            )
    if payload["dataset"]["b26_data_contract_sha256"] != data_contract_hash():
        raise RuntimeError("Confirmation 2 data hash changed")


def verify_confirmation_2(payload: dict, *, verify_code: bool = True) -> str:
    actual = _hash_payload(payload)
    if payload.get("protocol_sha256") != actual:
        raise RuntimeError("B26 Confirmation 2 protocol hash mismatch")
    if payload.get("confirmation_number") != 2:
        raise RuntimeError("not a B26 Confirmation 2 freeze")
    if payload.get("third_confirmation_authorised"):
        raise RuntimeError("third B26 confirmation cannot be authorised")
    if payload["dataset"].get("sealed_splits_opened"):
        raise RuntimeError("sealed split was opened")
    verify_confirmation_2_economic_parity(payload)
    if verify_code:
        verify_frozen_code_hashes(payload)
        if payload["aggregate_code_sha256"] != aggregate_code_hash():
            raise RuntimeError("B26 Confirmation 2 aggregate code hash mismatch")
    return actual


def write_confirmation_2_freeze(
    *,
    source_commit: str,
    preconfirmation_registry_sha256: str,
) -> dict:
    payload = confirmation_2_payload(
        source_commit=source_commit,
        preconfirmation_registry_sha256=preconfirmation_registry_sha256,
    )
    verify_confirmation_2(payload)
    encoded = json.dumps(payload, indent=2, sort_keys=True).encode() + b"\n"
    for path in (
        CONFIRMATION_2_EVIDENCE_PATH,
        CONFIRMATION_2_EXTERNAL_FREEZE_PATH,
    ):
        atomic_write(path, encoded)
    return payload


def load_confirmation_2_freeze(*, verify_code: bool = True) -> dict:
    external = json.loads(
        CONFIRMATION_2_EXTERNAL_FREEZE_PATH.read_text(encoding="utf-8")
    )
    versioned = json.loads(
        CONFIRMATION_2_EVIDENCE_PATH.read_text(encoding="utf-8")
    )
    if external != versioned:
        raise RuntimeError("Confirmation 2 freezes differ")
    verify_confirmation_2(external, verify_code=verify_code)
    return external
