"""Frozen research and economic contracts for B29."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = REPO_ROOT / "configs" / "track_b" / "b29_event_level_v1.json"

FINAL_STATES = {
    "B29_SHADOW_RUNNING_NET_POSITIVE_HISTORICALLY",
    "B29_CANDIDATE_POSITIVE_SHADOW_BLOCKED",
    "B29_DEMO_ELIGIBLE_AWAITING_AUTHORIZATION",
    "B29_ECONOMIC_NO_PASS",
    "B29_BLOCKED_BY_EVENT_DATA",
}


def load_contract() -> dict:
    value = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    if value.get("schema") != "track_b.b29_event_level.v1":
        raise ValueError("unexpected B29 contract schema")
    if value.get("symbols") != ["BTCUSDT", "ETHUSDT"]:
        raise ValueError("B29 primary universe changed")
    days = value.get("days", [])
    if len(days) != 42 or days != sorted(set(days)):
        raise ValueError("B29 requires 42 unique chronological regime days")
    if value["event_clock"]["bucket_ms"] != 5000:
        raise ValueError("B29 event clock must remain five seconds")
    if not value["sampling_contract"]["declared_before_model_fit"]:
        raise ValueError("sampling contract was not declared before fitting")
    if value["sampling_contract"]["profitability_used"]:
        raise ValueError("profitability-selected days are forbidden")
    return value


def canonical_bytes(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def contract_hash() -> str:
    return sha256_bytes(canonical_bytes(load_contract()))
