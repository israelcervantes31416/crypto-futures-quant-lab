"""Frozen B33 contract loading and source identity."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTRACT_PATH = REPO_ROOT / "configs/track_b/b33_flow_positioning_v1.json"
MISSION_PATH = (
    REPO_ROOT
    / "docs/missions/B33_FUTURES_FLOW_POSITIONING_MICROSTRUCTURE_ALPHA.md"
)
OFFICIAL_ARCHIVE = "https://data.binance.vision/data"
SCHEMA = "track-b-b33-flow-positioning-v1"


class B33ContractError(RuntimeError):
    pass


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _json_default(value: object) -> object:
    """Coerce numpy scalars so evidence can never fail to serialise.

    A numpy bool or float looks like a Python one everywhere except the JSON
    encoder, where it raises. Evidence that cannot be written is worse than
    evidence that is slightly verbose, so the encoder converts rather than
    refuses; callers still coerce at the source.
    """
    item = getattr(value, "item", None)
    if callable(item):
        return item()
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def canonical_json_bytes(value: object) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        default=_json_default,
    ).encode("ascii")


def load_contract() -> dict:
    value = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    if value.get("schema") != SCHEMA:
        raise B33ContractError("unexpected B33 contract schema")
    if value.get("archive_base") != OFFICIAL_ARCHIVE:
        raise B33ContractError("official archive allowlist changed")
    for flag, expected in (
        ("public_only", True),
        ("credentials_allowed", False),
        ("orders_allowed", False),
        ("spot_allowed", False),
        ("reinforcement_learning_allowed", False),
    ):
        if value.get(flag) is not expected:
            raise B33ContractError(f"contract flag {flag} must stay {expected}")
    if value["execution"].get("maker_allowed") is not False:
        raise B33ContractError("maker execution is not justifiable under B33 data")
    if value["selection_floor"].get("immutable") is not True:
        raise B33ContractError("selection floor must remain immutable")
    if value["risk"].get("leverage_allowed_before_confirmation") is not False:
        raise B33ContractError("leverage cannot precede confirmation")
    return value


def contract_hash() -> str:
    return sha256_file(CONTRACT_PATH)


def mission_hash() -> str:
    return sha256_file(MISSION_PATH)


def source_hash() -> str:
    """Deterministic hash over the delivered B33 engine source."""
    package = Path(__file__).resolve().parent
    digest = hashlib.sha256()
    for path in sorted(package.glob("*.py")):
        digest.update(path.name.encode("ascii"))
        digest.update(sha256_file(path).encode("ascii"))
    return digest.hexdigest()
