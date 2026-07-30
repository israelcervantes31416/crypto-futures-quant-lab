"""Frozen research, probabilistic and economic contract for B30."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = REPO_ROOT / "configs" / "track_b" / "b30_volatility_first_v1.json"
SCHEMA = "track_b.b30_volatility_first.v1"

FINAL_STATES = (
    "B30_SHADOW_RUNNING_NET_POSITIVE_HISTORICALLY",
    "B30_CANDIDATE_POSITIVE_SHADOW_BLOCKED",
    "B30_DEMO_ELIGIBLE_AWAITING_AUTHORIZATION",
    "B30_ECONOMIC_NO_PASS",
    "B30_BLOCKED_BY_DATA_OR_COMPUTE",
)


class ContractError(RuntimeError):
    """Fail-closed contract violation."""


def load_contract() -> dict:
    value = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    if value.get("schema") != SCHEMA:
        raise ContractError("unexpected B30 contract schema")
    if not value.get("declared_before_economic_evaluation"):
        raise ContractError("B30 contract was not declared before evaluation")
    upstream = value["upstream_event_dataset"]
    if upstream["symbols"] != ["BTCUSDT", "ETHUSDT"]:
        raise ContractError("B30 primary universe changed")
    if upstream["access"] != "READ_ONLY_HASH_VERIFIED":
        raise ContractError("B30 must open the B29 dataset read-only")
    if upstream["b27_prospective_outcomes_used"]:
        raise ContractError("B27.2R prospective outcomes are not B30 evidence")
    if upstream["sealed_splits_opened"]:
        raise ContractError("a sealed split is recorded as opened")
    horizon = value["horizon"]
    if horizon["selection_rule"] != "PREDECLARED_FROM_COST_GEOMETRY_NOT_FROM_PNL":
        raise ContractError("the horizon must not be selected from realised PnL")
    if not 2 <= horizon["primary_hours"] <= 8:
        raise ContractError("horizon outside the fixed intraday envelope")
    if value["drift_model"]["free_parameters"] > 4:
        raise ContractError("the drift model must stay parsimonious")
    if not value["uncertainty"]["collapse_forbidden"]:
        raise ContractError("uncertainty types must stay separate")
    barriers = value["barriers"]
    if not barriers["grid_search_forbidden"]:
        raise ContractError("barrier grid search is forbidden")
    if barriers["minimum_stop_bps"] >= barriers["hard_maximum_loss_bps"]:
        raise ContractError("the stop clamp interval is empty")
    if barriers["minimum_stop_bps"] < value["economics"]["round_trip_cost_bps_baseline"]:
        raise ContractError("a stop inside one round trip of cost is not executable")
    control = value["control"]
    if control["expected_shortfall_form"] != "LAGRANGIAN_ON_A_TAIL_RISK_BUDGET":
        raise ContractError("the ES term must be a budget Lagrangian, not a linear penalty")
    if not 0.0 < control["expected_shortfall_budget_fraction"] <= 0.2:
        raise ContractError("the tail-risk budget is outside a defensible range")
    if control["full_kelly_forbidden"] is not True:
        raise ContractError("full Kelly must stay forbidden")
    if control["kelly_fraction_cap"] > 0.5:
        raise ContractError("Kelly fraction cap is too aggressive")
    if not control["entry_model_reuse_as_continuation_model_forbidden"]:
        raise ContractError("continuation values need checkpoint-state estimation")
    if not control["reinforcement_learning_forbidden"]:
        raise ContractError("unrestricted reinforcement learning is forbidden")
    economics = value["economics"]
    if economics["leverage"] or economics["maximum_positions"] != 1:
        raise ContractError("B30 stays unlevered with one position")
    expected_cost = (
        2.0 * economics["taker_fee_bps_per_side"]
        + economics["baseline_spread_slippage_bps_roundtrip"]
        + economics["baseline_impact_bps_roundtrip"]
    )
    if abs(expected_cost - economics["round_trip_cost_bps_baseline"]) > 1e-9:
        raise ContractError("declared round-trip cost is inconsistent")
    chronology = value["chronology"]
    if chronology["random_shuffle_forbidden"] is not True:
        raise ContractError("random splits are forbidden")
    if set(chronology["train_months"]) & set(chronology["test_months"]):
        raise ContractError("train and test months overlap")
    selection = set(chronology["design_selection_months"])
    evaluation = set(chronology["evaluation_months"])
    if selection & evaluation:
        raise ContractError("design-selection and evaluation months overlap")
    if selection | evaluation != set(chronology["test_months"]):
        raise ContractError("selection and evaluation must partition the test months")
    if set(chronology["train_months"]) & (selection | evaluation):
        raise ContractError("training months leak into selection or evaluation")
    if max(selection) >= min(evaluation):
        raise ContractError("evaluation months must follow the selection months")
    if value["ablation"]["type"] != "CUMULATIVE_PROGRESSION_THEN_BACKWARD_ELIMINATION":
        raise ContractError("the ablation protocol drifted from the contract")
    if value["acceptance"]["evaluated_on"] != "evaluation_months":
        raise ContractError("acceptance must be decided on the evaluation months")
    if tuple(value["final_states"]) != FINAL_STATES:
        raise ContractError("final states drifted from the mission")
    safety = value["safety"]
    for flag in (
        "mainnet_authenticated",
        "real_money",
        "orders_transmitted",
        "credentials_used",
        "b27_authoritative_state_shared",
        "sealed_splits_reachable",
    ):
        if safety[flag]:
            raise ContractError(f"safety flag {flag} must remain false")
    return value


def canonical_bytes(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def contract_hash() -> str:
    return sha256_bytes(canonical_bytes(load_contract()))


def source_hash() -> str:
    """Hash of the executable B30 surface, so a freeze names its own code."""
    package = Path(__file__).resolve().parent
    digest = hashlib.sha256()
    for path in sorted(package.glob("*.py")):
        digest.update(path.name.encode())
        digest.update(sha256_file(path).encode())
    return digest.hexdigest()
