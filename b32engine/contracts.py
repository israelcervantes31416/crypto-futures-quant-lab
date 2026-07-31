"""B32 preregistration and freeze guards."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = REPO_ROOT / "configs" / "track_b" / "b32_continuous_v1.json"
SCHEMA = "track_b.b32_continuous.v1"
TERMINAL_STATES = (
    "B32_CONFIRMED_AND_SHADOW_RUNNING",
    "B32_CONFIRMED_SHADOW_BLOCKED",
    "B32_DEMO_ELIGIBLE_AWAITING_AUTHORIZATION",
    "B32_ECONOMIC_NO_PASS_AFTER_HORIZON_AGNOSTIC_SEARCH",
    "B32_BLOCKED_BY_REQUIRED_DATA_OR_COMPUTE",
)


class ContractError(RuntimeError):
    """Fail-closed B32 contract violation."""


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


def load_contract() -> dict:
    value = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    if value.get("schema") != SCHEMA:
        raise ContractError("unexpected B32 schema")
    if not value.get("declared_before_development_search"):
        raise ContractError("B32 was not preregistered before search")
    chronology = value["chronology"]
    stages = [chronology[name] for name in ("development", "selection", "confirmation")]
    for earlier, later in zip(stages, stages[1:]):
        if earlier["last_exclusive"] > later["first"]:
            raise ContractError("chronological blocks overlap")
    if not chronology["confirmation_single_use"]:
        raise ContractError("confirmation must be single-use")
    if value["data"]["development_selection"]["sealed_splits_reachable"]:
        raise ContractError("sealed B24 splits must remain unreachable")
    if not value["data"]["confirmation"]["must_not_be_loaded_before_selection_pass"]:
        raise ContractError("confirmation access guard is disabled")
    economics = value["economics"]
    if economics["leverage"] or value["universe"]["maximum_gross_exposure"] > 1.0:
        raise ContractError("base alpha must remain unlevered")
    if not economics["spread_counted_once"]:
        raise ContractError("spread double-count protection is disabled")
    if value["decision_policy"]["fixed_holding_horizon"]:
        raise ContractError("B32 may not impose a fixed holding horizon")
    if value["decision_policy"]["catastrophic_stop_fraction"] <= 0:
        raise ContractError("catastrophic stop missing")
    for floor_name in ("selection_floor", "confirmation_floor"):
        floor = value[floor_name]
        if floor["adverse_cost_net_pnl_gt"] < 0 or floor["profit_factor_gt"] < 1:
            raise ContractError(f"{floor_name} permits a losing candidate")
    safety = value["safety"]
    for flag in (
        "mainnet_authenticated",
        "real_money",
        "orders_transmitted",
        "credentials_used",
        "demo_authorized",
        "b27_state_shared",
    ):
        if safety[flag]:
            raise ContractError(f"unsafe B32 flag: {flag}")
    if safety["sealed_splits_opened"]:
        raise ContractError("sealed split access recorded")
    if tuple(value["terminal_states"]) != TERMINAL_STATES:
        raise ContractError("terminal state vocabulary drifted")
    return value


def contract_hash() -> str:
    return sha256_bytes(canonical_bytes(load_contract()))


def source_hash() -> str:
    digest = hashlib.sha256()
    for path in sorted(Path(__file__).resolve().parent.glob("*.py")):
        digest.update(path.name.encode())
        digest.update(sha256_file(path).encode())
    return digest.hexdigest()
