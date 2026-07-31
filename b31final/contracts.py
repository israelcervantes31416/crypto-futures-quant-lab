"""Frozen contract for the B31 final candidate."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = REPO_ROOT / "configs" / "track_b" / "b31_final_candidate_v1.json"
SCHEMA = "track_b.b31_final_candidate.v1"

TERMINAL_STATES = (
    "B31_FINAL_CANDIDATE_CONFIRMED_AND_SHADOW_RUNNING",
    "B31_FINAL_CANDIDATE_CONFIRMED_SHADOW_BLOCKED",
    "B31_DEMO_ELIGIBLE_AWAITING_AUTHORIZATION",
    "B31_ECONOMIC_NO_PASS_AFTER_AUTONOMOUS_SYNTHESIS",
    "B31_BLOCKED_BY_REQUIRED_DATA_OR_COMPUTE",
)


class ContractError(RuntimeError):
    """Fail-closed contract violation."""


def load_contract() -> dict:
    value = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    if value.get("schema") != SCHEMA:
        raise ContractError("unexpected B31 contract schema")
    if not value.get("declared_before_selection_and_confirmation"):
        raise ContractError("the B31 contract was not declared before selection")
    if value["universe"]["symbols"] != ["BTCUSDT", "ETHUSDT"]:
        raise ContractError("B31 universe changed")
    data = value["data"]
    if data["screening_panel"]["access"] != "READ_ONLY":
        raise ContractError("the screening panel must stay read-only")
    if data["screening_panel"]["sealed_splits_reachable"]:
        raise ContractError("sealed splits must remain unreachable")
    chronology = value["chronology"]
    blocks = [chronology[name] for name in ("development", "selection", "confirmation")]
    for earlier, later in zip(blocks, blocks[1:]):
        if earlier["last"] >= later["first"]:
            raise ContractError("chronological blocks overlap or are misordered")
    if not chronology["confirmation_single_use"]:
        raise ContractError("confirmation must be single use")
    if not chronology["random_cross_validation_forbidden"]:
        raise ContractError("random cross-validation must remain forbidden")
    state = value["state"]
    if not state["direction_is_not_fitted"]:
        raise ContractError("the directional core must stay unfitted")
    if state["free_parameters_in_the_core_signal"] != 0:
        raise ContractError("the core signal must remain parameter-free")
    candidates = value["candidates"]
    if not candidates["selection_is_bounded"]:
        raise ContractError("the candidate set must be bounded")
    if not 1 <= len(candidates["set"]) <= 8:
        raise ContractError("the candidate set is not a bounded competition")
    ids = [row["id"] for row in candidates["set"]]
    if len(set(ids)) != len(ids):
        raise ContractError("duplicate candidate identifiers")
    if not candidates["tuning_after_confirmation_forbidden"]:
        raise ContractError("post-confirmation tuning must stay forbidden")
    economics = value["economics"]
    if economics["leverage"] or economics["maximum_positions"] != 1:
        raise ContractError("B31 stays unlevered with one position")
    if economics["notional_per_trade_usdt"] > economics["starting_capital_usdt"]:
        raise ContractError("notional exceeds reference capital")
    if economics["variable_cost_bps_at_median_volatility"] <= 0:
        raise ContractError("variable cost must be positive")
    if economics["adverse_variable_cost_multiplier"] < 2.0:
        raise ContractError("the adverse scenario must at least double variable cost")
    risk = value["risk"]
    for flag in ("hard_stop_is_mandatory", "no_leverage_rescue", "no_overnight",
                 "mandatory_daily_flat", "one_position_only"):
        if not risk[flag]:
            raise ContractError(f"risk control {flag} must remain enabled")
    acceptance = value["acceptance_on_confirmation"]
    if not acceptance["declared_before_confirmation"]:
        raise ContractError("acceptance floors were not declared before confirmation")
    if acceptance["promotion_when_close_forbidden"] is not True:
        raise ContractError("close-but-failing promotion must stay forbidden")
    safety = value["safety"]
    for flag in ("mainnet_authenticated", "real_money", "orders_transmitted",
                 "credentials_used", "b27_state_shared"):
        if safety[flag]:
            raise ContractError(f"safety flag {flag} must remain false")
    if safety["sealed_splits_opened"]:
        raise ContractError("a sealed split is recorded as opened")
    if tuple(value["terminal_states"]) != TERMINAL_STATES:
        raise ContractError("terminal states drifted from the mission")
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
    """Hash of the executable B31 surface so a freeze names its own code."""
    package = Path(__file__).resolve().parent
    digest = hashlib.sha256()
    for path in sorted(package.glob("*.py")):
        digest.update(path.name.encode())
        digest.update(sha256_file(path).encode())
    return digest.hexdigest()
