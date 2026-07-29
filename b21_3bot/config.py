"""Frozen configuration, paths and executable endpoint guards for B21.3."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = (
    ROOT / "configs/track_b/"
    "b21_3_aggressive_live_decision_runtime_v1.0.json")
SCHEMA_PATH = (
    ROOT / "schemas/"
    "track_b_b21_3_aggressive_live_decision_runtime.schema.json")
CONFIG_SHA256 = (
    "0fbdfad70e23c6a61204652fb5a7409ce69364687346181f0b8c6478b98208aa")
SYSTEM_ID = "B21-3-AGGRESSIVE-LIVE-DECISION-RUNTIME-V1"
# Operational (not economic) contract version for B21.3.4.  The economic
# config, champion and intent model below remain frozen; this identity covers
# single-writer ownership and recovery semantics only.
RUNTIME_CONTRACT_VERSION = "b21-3-4-single-writer-recovery-v1"
RUNTIME_CONTRACT = {
    "version": RUNTIME_CONTRACT_VERSION,
    "intent_model": "b21-3-2-intent-v2",
    # Duration is decided by evidence, not by a fixed clock.  The minimum is
    # about one hour so a position is not churned by noise; everything beyond
    # that is driven by remaining edge, risk and cost.
    "minimum_hold_hours": 1,
    "central_review_hours": 4,
    "ordinary_maximum_hold_hours": 8,
    "hard_cap_hours": 23,
    "daily_forced_flat": True,
    "midnight_crossing_allowed": False,
    "resize_up_authorized": False,
    "resize_down_implemented": True,
    "economic_freeze_unchanged_from_b21_3": True,
    # The single authority that may open a position.  No alternative path.
    "entry_authority": "intent.new_entries",
    "aggregate_beta_hard_gate": True,
    "correlation_hard_gate": True,
    "maximum_correlated_factor_fraction": 0.45,
    # Exit policy, stated explicitly so no claim outruns the evidence.
    #
    # A protective stop is MANDATORY: an entry is not complete until it is
    # protected.  There is deliberately NO strategic take-profit level,
    # because no replay in this project has evaluated one; inventing a fixed
    # target would be unbacked tuning that silently changes the economics the
    # champion was selected on.  Profit is realised by the intent machine
    # (explicit edge invalidation, ordinary maximum horizon, daily forced
    # flat, hard cap), which is the researched policy.
    #
    # The technical probe may still install a take-profit: it is an execution
    # test, explicitly excluded from strategy P&L, not a strategy claim.
    "exit_policy": "MANDATORY_STOP_PLUS_INTENT_EXITS",
    "strategic_take_profit": False,
    "strategic_take_profit_reason": (
        "no replay has evaluated a take-profit level; a fixed target would "
        "change the economics the champion was selected on"),
    "protection_repair_is_durable": True,
    # Loss-state de-risk.  B21.3.1 declared de_risk_symbols and RESIZE_DOWN but
    # nothing ever populated the set, so the behaviour was dormant: wiring it
    # activates a real reduction of exposure during a losing state.  The
    # trigger is expressed as a FRACTION OF THE FROZEN KILL THRESHOLDS rather
    # than as new absolute numbers, so the frozen risk config remains the only
    # source for how much loss is lethal, and this contract only says how early
    # the book is trimmed before it is frozen.
    #
    # Stated honestly: no replay has evaluated this trigger.  It is justified
    # as risk reduction, not as an economic improvement, and it can only ever
    # REDUCE exposure -- never add, never re-lever, never average down.
    "de_risk_threshold_fraction_of_kill": 0.5,
    "de_risk_reduce_fraction": 0.5,
    "de_risk_evaluated_by_replay": False,
    # DESACTIVADO en la campana natural, y declarado en lugar de disimulado.
    #
    # Hay dos preguntas distintas y el claim de arriba solo responde a una. El
    # MECANISMO tiene paridad entre replay y runtime: la misma aritmetica de
    # cantidad reducida, precio, reparto de comisiones, P&L realizado y riesgo
    # remanente (fijado en tests/test_b21_3_3_de_risk_decision.py). La UTILIDAD
    # ECONOMICA no la ha medido nadie, y medirla exige evaluaciones nuevas sobre
    # datos historicos, es decir presupuesto que esta mision no tiene mandato
    # para consumir.
    #
    # Con el borde muriendo entre x2 y x3 de costos -- hallazgo de B21.3.2 --,
    # una politica que paga una comision taker por cada reduccion y cuya
    # utilidad nadie ha demostrado no se sostiene en una campana que busca
    # rentabilidad neta. Se desactiva la accion, no la contabilidad: la
    # maquinaria de realizacion parcial se conserva entera y probada, porque el
    # exchange puede reducir una posicion por reparacion de cobertura y porque
    # el dia que el de-risk se evalue, la contabilidad ya estara correcta.
    "de_risk_enabled": False,
    "de_risk_disabled_reason": (
        "utilidad economica no evaluada; el stop instalado y los kill switches "
        "de drawdown y perdida diaria siguen siendo la proteccion, y el "
        "de-risk solo recortaba antes, a la mitad del umbral letal"),
    "de_risk_reason": (
        "reduce exposure before the loss becomes lethal; reduction only, "
        "never an addition, and never a leverage increase"),
}
PUBLIC_REST = "https://fapi.binance.com"
PUBLIC_WS = "wss://fstream.binance.com"
DEMO_REST = "https://demo-fapi.binance.com"
DEMO_WS = "wss://demo-fstream.binance.com"
CLIENT_ORDER_PREFIX = "b21-3-"
CLIENT_ALGO_PREFIX = "b21-3-"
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
        raise ConfigError(f"invalid B21.3 JSON {path.name}") from exc
    if not isinstance(value, dict):
        raise ConfigError(f"B21.3 JSON must be an object: {path.name}")
    return value


def load_config(*, verify_hash: bool = True) -> dict:
    document = _read_json(CONFIG_PATH)
    digest = hashlib.sha256(canonical_config_bytes(document)).hexdigest()
    if verify_hash and digest != CONFIG_SHA256:
        raise ConfigError(f"B21.3 config drift: {digest}")
    assert_safety(document)
    return document


def assert_safety(document: dict) -> None:
    if document.get("system_id") != SYSTEM_ID:
        raise ConfigError("unexpected B21.3 system identity")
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
        raise ConfigError("B21.3 endpoint freeze violated")
    champion = document.get("champion", {})
    if (
        champion.get("id") != "B21_3_OPERATIONAL_CHAMPION"
        or champion.get("source_config_canonical_sha256")
        != "be70e0f0548be8553688a29f4fe194704ce484cc979d28f4a562102ad7095b87"
        or champion.get("frozen") is not True
        or champion.get("automatic_retuning") is not False
    ):
        raise ConfigError("B21.3 champion freeze violated")
    risk = document.get("risk", {})
    if (
        int(risk.get("maximum_positions", -1)) != 3
        or float(risk.get("maximum_symbol_exposure_fraction", 2)) != 0.30
        or float(risk.get("maximum_open_risk_fraction", 2)) != 0.04
        or int(risk.get("maximum_level_5_positions", -1)) != 1
        or [
            (
                int(row.get("level", -1)),
                int(row.get("leverage", -1)),
                float(row.get("risk_fraction", -1)),
                float(row.get("maximum_notional_fraction", -1)),
            )
            for row in risk.get("adaptive_levels", [])
        ] != [
            (0, 1, 0.0, 0.0),
            (1, 2, 0.0035, 0.125),
            (2, 3, 0.0065, 0.175),
            (3, 4, 0.01, 0.225),
            (4, 5, 0.0125, 0.275),
            (5, 6, 0.015, 0.30),
        ]
    ):
        raise ConfigError("B21.3 risk freeze violated")
    horizon = document.get("horizon", {})
    if float(horizon.get("hard_cap_hours_from_first_fill", 24)) >= 24:
        raise ConfigError("B21.3 position TTL must be below 24h")
    if document.get("profitable_strategy_demonstrated") is not False:
        raise ConfigError("profitability claim must remain false")
    if document.get("learning", {}).get("automatic_promotion") is not False:
        raise ConfigError("automatic challenger promotion is prohibited")
    policy = document.get("operational_policy", {})
    if (
        policy.get("id") != "B21_3_OPERATIONAL_CHAMPION"
        or policy.get("selected_candidate")
        != "C2_LARGER_TOP_K"
        or int(policy.get("maximum_holding_bars_15m", 0)) != 92
        or policy.get("frozen") is not True
        or policy.get("automatic_retuning") is not False
    ):
        raise ConfigError("B21.3 operational policy freeze violated")
    operations = document.get("operations", {})
    if (
        operations.get("demo_transmission_enabled") is not True
        or operations.get("natural_signals_only") is not True
        or operations.get("forced_activity") is not False
        or operations.get("running_requires_natural_decision") is not True
    ):
        raise ConfigError("B21.3 campaign authority freeze violated")


def runtime_root(*, create: bool = True) -> Path:
    """B21.3.4 runs in its own root; predecessor roots stay untouched.

    The frozen economic config and SYSTEM_ID are deliberately unchanged: the
    champion, candidate, leverage table and universe are byte-identical to
    B21.3, so any economic difference would come from the runtime, not from a
    quietly retuned policy.  What B21.3.1 versions is the *operational*
    contract (holding horizons and the intention model), carried by
    RUNTIME_CONTRACT_VERSION and journalled per action.
    """
    root = Path(
        r"C:\Users\israe\TradingData\crypto-futures-quant-lab-data"
        r"\track_b\b21_3_4")
    if ROOT.resolve() in root.resolve().parents or root.resolve() == ROOT.resolve():
        raise ConfigError("runtime root must stay outside repository")
    if create:
        root.mkdir(parents=True, exist_ok=True)
    return root


def legacy_b21_3_runtime_root() -> Path:
    """The preserved B21.3 root; read-only for provenance, never written."""
    return Path(
        r"C:\Users\israe\TradingData\crypto-futures-quant-lab-data"
        r"\track_b\b21_3")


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
        raise ConfigError("endpoint is outside B21.3 allowlist")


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
        raise ConfigError("public websocket is outside B21.3 allowlist")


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
            "authenticated websocket is outside B21.3 Demo allowlist")
