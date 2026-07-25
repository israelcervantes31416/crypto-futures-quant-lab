"""Freeze, paths and endpoint guards for B20."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

from b2data.artifacts import canonical_json_bytes, validate_json_schema
from b8realtime import config as b8cfg

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "configs/track_b/b20_autonomous_market_intelligence_v1.0.json"
SCHEMA_PATH = ROOT / "schemas/track_b_b20_autonomous_market_intelligence.schema.json"
FROZEN_CONFIG_SHA256 = "cfdc9ca0974f6f80b753c5fa1f633722fcf33c16a42c45f20e1d68e3409ba631"
SYSTEM_ID = "B20-AUTONOMOUS-MARKET-INTELLIGENCE-V1"
DEMO_HOST = b8cfg.DEMO_REST
PUBLIC_REST = b8cfg.MAINNET_PUBLIC_REST
PUBLIC_WS = b8cfg.MAINNET_MARKET_WS

PUBLIC_PATHS = frozenset({
    "/fapi/v1/time",
    "/fapi/v1/exchangeInfo",
    "/fapi/v1/klines",
    "/fapi/v1/premiumIndex",
    "/fapi/v1/fundingRate",
    "/fapi/v1/openInterest",
    "/fapi/v1/ticker/24hr",
    "/fapi/v1/ticker/bookTicker",
})


class B20ConfigError(RuntimeError):
    pass


def _read_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        raise B20ConfigError(f"invalid B20 JSON {path.name}: {exc}") from None
    if not isinstance(value, dict):
        raise B20ConfigError(f"invalid B20 JSON object: {path.name}")
    return value


def load_config(*, verify_hash: bool = True) -> dict:
    document = _read_json(CONFIG_PATH)
    schema = _read_json(SCHEMA_PATH)
    errors = validate_json_schema(document, schema)
    if errors:
        raise B20ConfigError(f"B20 config/schema mismatch: {errors[:5]}")
    digest = hashlib.sha256(canonical_json_bytes(document)).hexdigest()
    if verify_hash and digest != FROZEN_CONFIG_SHA256:
        raise B20ConfigError(f"B20 config drift: {digest}")
    assert_safety(document)
    return document


def assert_safety(document: dict) -> None:
    if document.get("system_id") != SYSTEM_ID:
        raise B20ConfigError("unexpected B20 system identity")
    market = document["market"]
    if (market.get("authenticated_rest") != DEMO_HOST
            or market.get("mainnet_authenticated_blocked") is not True
            or market.get("demo_only") is not True
            or market.get("client_order_id_prefix") != "b20-"):
        raise B20ConfigError("B20 authenticated endpoint freeze violated")
    engines = [item.get("id") for item in document["alpha_engines"]]
    if len(engines) != 8 or len(set(engines)) != 8:
        raise B20ConfigError("B20 requires exactly eight distinct alpha engines")
    if document["safety"].get("profitable_strategy_demonstrated") is not False:
        raise B20ConfigError("profitability claim must remain false")
    if document["champion_challenger"].get("automatic_promotion") is not False:
        raise B20ConfigError("automatic challenger promotion is prohibited")


def runtime_root() -> Path:
    """Reuse the approved external Track-B data root; never write under Git."""
    from b10alpha.download import data_root, load_config as load_b10_config
    root = data_root(load_b10_config()) / "b20"
    root.mkdir(parents=True, exist_ok=True)
    return root


def assert_public_url(url: str) -> None:
    parsed = urlsplit(url)
    base = urlsplit(PUBLIC_REST)
    if (parsed.scheme != "https" or parsed.hostname != base.hostname
            or parsed.username is not None or parsed.password is not None
            or parsed.port not in (None, 443)
            or parsed.path not in PUBLIC_PATHS):
        raise B20ConfigError("public endpoint is not B20 allowlisted")


def assert_authenticated_url(url: str) -> None:
    """Executable pre-transmission guard: only exact Demo authority is valid."""
    parsed = urlsplit(url)
    demo = urlsplit(DEMO_HOST)
    if (parsed.scheme != "https" or parsed.hostname != demo.hostname
            or parsed.username is not None or parsed.password is not None
            or parsed.port not in (None, 443)
            or parsed.netloc not in {demo.hostname, f"{demo.hostname}:443"}):
        raise B20ConfigError("authenticated host is not Binance Futures Demo")
