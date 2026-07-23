"""Carga fail-closed del freeze B8 y allowlist de endpoints.

No se aceptan overrides de host. Mainnet autenticado siempre se rechaza antes
de construir una request; Demo autenticado solo puede usar el host congelado.
"""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlsplit

from b2data import artifacts as art

SYSTEM_ID = "B8-REALTIME-SHADOW-DEMO-V1"
CONFIG_RELATIVE = "configs/track_b/b8_realtime_shadow_demo_v1.0.json"
SCHEMA_RELATIVE = "schemas/track_b_b8_realtime_shadow_demo.schema.json"
# Refreeze B8.4 (2026-07-23, autorización humana): demo.symbol BTCUSDT->ETHUSDT.
# El MIN_NOTIONAL de BTCUSDT en el venue Demo (50 USDT) excede el hard cap
# congelado (25 USDT), haciendo el canary matemáticamente inviable; ETHUSDT
# (minNotional 20) cabe bajo el cap. El cap, leverage 1 y guards no cambian.
FROZEN_CONFIG_SHA256 = "2e98846d01f92d8a563ea04df65b8f90dad06e69c3a9631d21092c043e57d357"

MAINNET_PUBLIC_REST = "https://fapi.binance.com"
MAINNET_MARKET_WS = "wss://fstream.binance.com/market/stream"
DEMO_REST = "https://demo-fapi.binance.com"
DEMO_WS_BASE = "wss://demo-fstream.binance.com"

MODE_ALIASES = {
    "replay": "REPLAY",
    "shadow-public": "SHADOW_PUBLIC_REALTIME",
    "demo-readonly": "DEMO_READONLY",
    "demo-canary": "DEMO_CANARY",
}
FORBIDDEN_MODE_TOKENS = frozenset({
    "live", "mainnet-trading", "real-money", "production-orders",
    "mainnet-api-key",
})

PUBLIC_MAINNET_PATHS = frozenset({
    "/fapi/v1/time", "/fapi/v1/exchangeInfo", "/fapi/v1/klines",
    "/fapi/v1/premiumIndex", "/fapi/v1/fundingRate", "/fapi/v1/ticker/price",
})


class ConfigError(RuntimeError):
    pass


class EndpointViolation(ConfigError):
    pass


def _has_exact_authority(parsed, *, scheme: str, hostname: str) -> bool:
    if parsed.scheme != scheme or parsed.hostname != hostname:
        return False
    if parsed.username is not None or parsed.password is not None:
        return False
    try:
        port = parsed.port
    except ValueError:
        return False
    if port not in {None, 443}:
        return False
    return parsed.netloc in {hostname, f"{hostname}:443"}


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def canonical_config_sha256(document: dict) -> str:
    return art.sha256_bytes(art.canonical_json_bytes(document))


def _load_json(path: Path, label: str) -> dict:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        raise ConfigError(f"invalid {label}: {exc}") from None
    if not isinstance(document, dict):
        raise ConfigError(f"invalid {label}: expected object")
    return document


def load_config(root: Path | None = None, *, verify_hash: bool = True) -> dict:
    base = (root or repo_root()).resolve()
    document = _load_json(base / CONFIG_RELATIVE, "B8 config")
    schema = _load_json(base / SCHEMA_RELATIVE, "B8 schema")
    errors = art.validate_json_schema(document, schema)
    if errors:
        raise ConfigError(f"B8 config fails schema: {errors[:5]}")
    digest = canonical_config_sha256(document)
    if verify_hash and digest != FROZEN_CONFIG_SHA256:
        raise ConfigError(f"B8 config SHA-256 drift: {digest}")
    assert_safety(document)
    return document


def assert_safety(document: dict) -> None:
    if document.get("system_id") != SYSTEM_ID:
        raise ConfigError("unexpected B8 system identity")
    auth = document["authorizations"]
    for field in (
        "mainnet_authenticated_requests_allowed", "mainnet_orders_allowed",
        "real_money_allowed", "economic_strategy_allowed",
        "validation_consumption_allowed", "test_consumption_allowed",
        "oos_consumption_allowed",
    ):
        if auth.get(field) is not False:
            raise ConfigError(f"safety flag must remain false: {field}")
    endpoints = document["endpoints"]
    expected = {
        "mainnet_public_rest": MAINNET_PUBLIC_REST,
        "mainnet_market_websocket": MAINNET_MARKET_WS,
        "demo_rest": DEMO_REST,
        "demo_websocket_base": DEMO_WS_BASE,
    }
    for key, value in expected.items():
        if endpoints.get(key) != value:
            raise ConfigError(f"endpoint drift: {key}")


def normalize_mode(value: str) -> str:
    try:
        return MODE_ALIASES[value]
    except KeyError:
        raise ConfigError(f"forbidden or unknown mode: {value!r}") from None


def assert_endpoint(url: str, *, authenticated: bool, websocket: bool = False) -> None:
    parsed = urlsplit(url)
    if parsed.fragment:
        raise EndpointViolation("endpoint fragments are prohibited")
    if websocket:
        if url == MAINNET_MARKET_WS and not authenticated:
            return
        if _has_exact_authority(
                parsed, scheme="wss", hostname="demo-fstream.binance.com"):
            return
        raise EndpointViolation("websocket endpoint is not allowlisted")
    if _has_exact_authority(
            parsed, scheme="https", hostname="fapi.binance.com"):
        if authenticated:
            raise EndpointViolation("authenticated mainnet requests are prohibited")
        if parsed.path not in PUBLIC_MAINNET_PATHS:
            raise EndpointViolation("mainnet path is not public-allowlisted")
        return
    if _has_exact_authority(
            parsed, scheme="https", hostname="demo-fapi.binance.com"):
        return
    raise EndpointViolation("REST endpoint is not allowlisted")
