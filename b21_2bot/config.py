"""Frozen configuration, paths and executable endpoint guards for B21.2."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = (
    ROOT / "configs/track_b/"
    "b21_2_self_contained_demo_runtime_v1.0.json")
SCHEMA_PATH = (
    ROOT / "schemas/"
    "track_b_b21_2_self_contained_demo_runtime.schema.json")
CONFIG_SHA256 = (
    "7581f773ab2133e09e069a03c6f291e9af31be41c91eee0be0d4da4ba57829be")
SYSTEM_ID = "B21-2-SELF-CONTAINED-INTRADAY-DEMO-RUNTIME-V1"
PUBLIC_REST = "https://fapi.binance.com"
PUBLIC_WS = "wss://fstream.binance.com"
DEMO_REST = "https://demo-fapi.binance.com"
DEMO_WS = "wss://demo-fstream.binance.com"
CLIENT_ORDER_PREFIX = "b21-2-"
CLIENT_ALGO_PREFIX = "b21-2-"
CONDITIONAL_ORDER_TYPES = frozenset({
    "STOP_MARKET",
    "TAKE_PROFIT_MARKET",
    "STOP",
    "TAKE_PROFIT",
    "TRAILING_STOP_MARKET",
})
PUBLIC_PATHS = frozenset({
    "/fapi/v1/time",
    "/fapi/v1/exchangeInfo",
    "/fapi/v1/klines",
    "/fapi/v1/aggTrades",
    "/fapi/v1/depth",
    "/fapi/v1/premiumIndex",
    "/fapi/v1/fundingRate",
    "/fapi/v1/openInterest",
    "/fapi/v1/ticker/24hr",
    "/fapi/v1/ticker/bookTicker",
})
DEMO_PATHS = frozenset({
    "/fapi/v1/time",
    "/fapi/v1/exchangeInfo",
    "/fapi/v3/account",
    "/fapi/v3/positionRisk",
    "/fapi/v1/positionSide/dual",
    "/fapi/v1/multiAssetsMargin",
    "/fapi/v1/symbolConfig",
    "/fapi/v1/leverageBracket",
    "/fapi/v1/openOrders",
    "/fapi/v1/order",
    "/fapi/v1/algoOrder",
    "/fapi/v1/openAlgoOrders",
    "/fapi/v1/allAlgoOrders",
    "/fapi/v1/algoOpenOrders",
    "/fapi/v1/listenKey",
    "/fapi/v1/userTrades",
    "/fapi/v1/allOpenOrders",
    "/fapi/v1/leverage",
    "/fapi/v1/marginType",
    "/fapi/v1/income",
})


class ConfigError(RuntimeError):
    pass


def canonical_json_bytes(value) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, allow_nan=False).encode("utf-8")


def canonical_config_bytes(value) -> bytes:
    """Repository-wide frozen-config representation (B2 canonical form)."""
    return (
        json.dumps(value, sort_keys=True, indent=2, ensure_ascii=True) + "\n"
    ).encode("ascii")


def _read_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        raise ConfigError(f"invalid B21.2 JSON {path.name}") from exc
    if not isinstance(value, dict):
        raise ConfigError(f"B21.2 JSON must be an object: {path.name}")
    return value


def load_config(*, verify_hash: bool = True) -> dict:
    document = _read_json(CONFIG_PATH)
    digest = hashlib.sha256(canonical_config_bytes(document)).hexdigest()
    if verify_hash and digest != CONFIG_SHA256:
        raise ConfigError(f"B21.2 config drift: {digest}")
    assert_safety(document)
    return document


def assert_safety(document: dict) -> None:
    if document.get("system_id") != SYSTEM_ID:
        raise ConfigError("unexpected B21.2 system identity")
    market = document.get("market", {})
    if (
        market.get("public_rest") != PUBLIC_REST
        or market.get("public_ws") != PUBLIC_WS
        or market.get("authenticated_rest") != DEMO_REST
        or market.get("authenticated_ws") != DEMO_WS
        or market.get("client_order_id_prefix") != CLIENT_ORDER_PREFIX
        or market.get("client_algo_id_prefix") != CLIENT_ALGO_PREFIX
        or market.get("demo_only") is not True
        or market.get("mainnet_authenticated_blocked") is not True
    ):
        raise ConfigError("B21.2 endpoint freeze violated")
    champion = document.get("champion", {})
    if (
        champion.get("id") != "R1-V02-RANKED-B13-ENSEMBLE"
        or champion.get("source_config_canonical_sha256")
        != "be70e0f0548be8553688a29f4fe194704ce484cc979d28f4a562102ad7095b87"
        or champion.get("frozen") is not True
        or champion.get("automatic_retuning") is not False
    ):
        raise ConfigError("B21.2 champion freeze violated")
    risk = document.get("risk", {})
    if (
        int(risk.get("maximum_positions", -1)) != 3
        or float(risk.get("maximum_symbol_exposure_fraction", 2)) != 0.125
        or float(risk.get("maximum_open_risk_fraction", 2)) != 0.025
    ):
        raise ConfigError("B21.2 risk freeze violated")
    horizon = document.get("horizon", {})
    if float(horizon.get("hard_cap_hours_from_first_fill", 24)) >= 24:
        raise ConfigError("B21.2 position TTL must be below 24h")
    if document.get("profitable_strategy_demonstrated") is not False:
        raise ConfigError("profitability claim must remain false")
    if document.get("learning", {}).get("automatic_promotion") is not False:
        raise ConfigError("automatic challenger promotion is prohibited")
    policy = document.get("operational_policy", {})
    if (
        policy.get("id") != "B21_2_OPERATIONAL_CHAMPION"
        or policy.get("selected_candidate")
        != "A_HISTORICAL_B21_ADAPTED_23H_CAP"
        or int(policy.get("maximum_holding_bars_15m", 0)) != 92
        or policy.get("frozen") is not True
        or policy.get("automatic_retuning") is not False
    ):
        raise ConfigError("B21.2 operational policy freeze violated")
    operations = document.get("operations", {})
    if (
        operations.get("demo_transmission_enabled") is not True
        or operations.get("natural_signals_only") is not True
        or operations.get("forced_activity") is not False
    ):
        raise ConfigError("B21.2 campaign authority freeze violated")


def runtime_root(*, create: bool = True) -> Path:
    root = Path(
        r"C:\Users\israe\TradingData\crypto-futures-quant-lab-data"
        r"\track_b\b21_2")
    if ROOT.resolve() in root.resolve().parents or root.resolve() == ROOT.resolve():
        raise ConfigError("runtime root must stay outside repository")
    if create:
        root.mkdir(parents=True, exist_ok=True)
    return root


def _assert_authority(url: str, expected: str, paths: frozenset[str]) -> None:
    parsed = urlsplit(url)
    base = urlsplit(expected)
    if (
        parsed.scheme != base.scheme
        or parsed.hostname != base.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port not in (None, 443)
        or parsed.netloc not in {base.hostname, f"{base.hostname}:443"}
        or parsed.path not in paths
    ):
        raise ConfigError("endpoint is outside B21.2 allowlist")


def assert_public_url(url: str) -> None:
    _assert_authority(url, PUBLIC_REST, PUBLIC_PATHS)


def assert_authenticated_url(url: str) -> None:
    _assert_authority(url, DEMO_REST, DEMO_PATHS)


def assert_public_websocket(url: str) -> None:
    parsed = urlsplit(url)
    expected = urlsplit(PUBLIC_WS)
    if (
        parsed.scheme != "wss"
        or parsed.hostname != expected.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port not in (None, 443)
        or parsed.path not in ("", "/ws")
    ):
        raise ConfigError("public websocket is outside B21.2 allowlist")


def assert_authenticated_websocket(url: str) -> None:
    parsed = urlsplit(url)
    expected = urlsplit(DEMO_WS)
    listen_key = parsed.path.removeprefix("/private/ws/")
    if (
        parsed.scheme != "wss"
        or parsed.hostname != expected.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port not in (None, 443)
        or not parsed.path.startswith("/private/ws/")
        or len(listen_key) < 8
        or "/" in listen_key
        or parsed.query
        or parsed.fragment
    ):
        raise ConfigError(
            "authenticated websocket is outside B21.2 Demo allowlist")
