"""Independent signed Binance Futures Demo adapter and protected execution."""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN, ROUND_UP
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .config import (
    CLIENT_ALGO_PREFIX, CLIENT_ORDER_PREFIX, CONDITIONAL_ORDER_TYPES,
    DEMO_PATHS, DEMO_REST,
    assert_authenticated_url)
from .safety import AccountLease, reconcile_account
from .state import Journal

DEMO_ENV_PATH = Path(
    r"C:\Users\israe\TradingSecrets\crypto-futures-quant-lab"
    r"\binance-demo.env")
KEY_NAME = "BINANCE_DEMO_API_KEY"
SECRET_NAME = "BINANCE_DEMO_API_SECRET"
CONFIRM_NAME = "DEMO_ORDER_CONFIRMATION"
CONFIRM_VALUE = "TESTNET_ONLY_NO_REAL_MONEY"
AMBIGUOUS_NAMES = frozenset({"BINANCE_API_KEY", "BINANCE_API_SECRET"})

#: Order transmission is blocked until a natural decision cycle has happened,
#: and the ONLY exception is a dedicated technical probe.  The exception stays
#: as narrow as it was -- explicit flag, recognised prefix, BTCUSDT, taker
#: market, never reduceOnly -- and is widened only by adding a prefix here, so
#: no strategy path can reach it by accident.  B21.3.2's hold probe needed its
#: own prefix because the list was a single hardcoded string.
TECHNICAL_PROBE_INTENT_PREFIXES = (
    "B21-3-PROBE-",
    "B21-3-2-HOLDPROBE-",
)


class ExecutionError(RuntimeError):
    pass


class DemoSecurityError(ExecutionError):
    pass


class UnknownExecutionState(ExecutionError):
    pass


class DemoRateLimited(ExecutionError):
    pass


class DemoUnavailable(ExecutionError):
    pass


class ExchangeAPIError(ExecutionError):
    def __init__(self, message: str, *, code=None, status=None) -> None:
        super().__init__(message)
        self.code = code
        self.status = status


class ConditionalEndpointContractError(ExchangeAPIError):
    pass


@dataclass(frozen=True, repr=False)
class Credentials:
    key: str
    secret: str

    def __repr__(self) -> str:
        return "Credentials(key=[REDACTED], secret=[REDACTED])"

    __str__ = __repr__


class CredentialProvider:
    def __init__(self, path: Path = DEMO_ENV_PATH) -> None:
        self.path = Path(path)

    def available(self) -> bool:
        return self.path.is_file()

    def load(self) -> Credentials:
        resolved = self.path.resolve()
        if "onedrive" in str(resolved).casefold():
            raise DemoSecurityError("Demo secrets must stay outside OneDrive")
        if not resolved.is_file():
            raise DemoSecurityError("dedicated Demo secret file unavailable")
        values: dict[str, str] = {}
        confirmation = False
        try:
            lines = resolved.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeError) as exc:
            raise DemoSecurityError("Demo secret file unreadable") from exc
        for raw in lines:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                raise DemoSecurityError("invalid Demo secret file line")
            name, value = (part.strip() for part in line.split("=", 1))
            if name in AMBIGUOUS_NAMES:
                raise DemoSecurityError(
                    "ambiguous credential variable prohibited")
            if name == CONFIRM_NAME:
                if value != CONFIRM_VALUE or confirmation:
                    raise DemoSecurityError("invalid Demo confirmation")
                confirmation = True
                continue
            if (
                name not in {KEY_NAME, SECRET_NAME}
                or name in values or not value
            ):
                raise DemoSecurityError(
                    "unexpected or duplicate Demo variable")
            values[name] = value
        if set(values) != {KEY_NAME, SECRET_NAME} or not confirmation:
            raise DemoSecurityError(
                "explicit Demo credentials/confirmation required")
        return Credentials(values[KEY_NAME], values[SECRET_NAME])


def _query(params: dict) -> str:
    values = []
    for key, value in sorted(params.items()):
        if value is None:
            continue
        if isinstance(value, bool):
            value = "true" if value else "false"
        values.append((str(key), str(value)))
    return urlencode(values, safe="")


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_):
        raise DemoSecurityError("Demo REST redirect blocked")


class DemoRest:
    base_url = DEMO_REST

    def __init__(self, credentials: Credentials, *, transport=None,
                 timestamp_provider=None, timeout_seconds=12.0) -> None:
        if self.base_url != "https://demo-fapi.binance.com":
            raise DemoSecurityError("Demo host freeze violated")
        self.credentials = credentials
        self.transport = transport
        self.local_timestamp_provider = timestamp_provider or (
            lambda: time.time_ns() // 1_000_000)
        self.clock_offset_ms = 0
        self.last_clock_sync_ms = 0
        self.clock_sync_count = 0
        self.timeout_seconds = float(timeout_seconds)
        self.halted = False
        self._opener = build_opener(_NoRedirect())

    def set_timestamp_provider(self, value) -> None:
        self.local_timestamp_provider = value
        self.clock_offset_ms = 0

    def timestamp_provider(self) -> int:
        return int(self.local_timestamp_provider()) + int(
            self.clock_offset_ms)

    def sync_clock(self) -> dict:
        before = int(self.local_timestamp_provider())
        payload = self.request("GET", "/fapi/v1/time")
        after = int(self.local_timestamp_provider())
        server = int(payload["serverTime"])
        midpoint = (before + after) // 2
        self.clock_offset_ms = server - midpoint
        self.last_clock_sync_ms = after
        self.clock_sync_count += 1
        return {
            "offset_ms": self.clock_offset_ms,
            "round_trip_ms": max(0, after - before),
            "last_sync_ms": self.last_clock_sync_ms,
            "sync_count": self.clock_sync_count,
        }

    @staticmethod
    def _error_payload(payload) -> tuple[int | None, str]:
        if isinstance(payload, bytes):
            try:
                payload = json.loads(payload.decode("utf-8"))
            except (UnicodeError, ValueError):
                payload = {}
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except ValueError:
                payload = {}
        if not isinstance(payload, dict):
            return None, ""
        try:
            code = int(payload["code"]) if payload.get("code") is not None else None
        except (TypeError, ValueError):
            code = None
        return code, str(payload.get("msg") or "")

    @staticmethod
    def _unknown_503(message: str) -> bool:
        return "unknown error" in message.casefold() and (
            "execution status unknown" in message.casefold()
            or "please check your request" in message.casefold()
        )

    def _raise_status(self, status: int, payload, *,
                      unknown_on_transport: bool) -> None:
        code, message = self._error_payload(payload)
        if status == 418:
            self.halted = True
            raise DemoSecurityError("Demo HTTP 418; client halted")
        if status == 429:
            raise DemoRateLimited("Demo HTTP 429")
        if code == -4120:
            raise ConditionalEndpointContractError(
                "conditional order rejected on normal order endpoint",
                code=code, status=status)
        if status == 503:
            if unknown_on_transport and self._unknown_503(message):
                raise UnknownExecutionState("Demo order status unknown")
            raise DemoUnavailable("Demo HTTP 503; service unavailable")
        if status >= 400:
            safe_message = message[:160] if message else "exchange error"
            raise ExchangeAPIError(
                f"Demo HTTP {status}: {safe_message}",
                code=code, status=status)

    def request(self, method: str, path: str, params=None, *,
                signed=False, api_key=False, unknown_on_transport=False,
                _attempt=0):
        if self.halted:
            raise DemoSecurityError("Demo client halted")
        if path not in DEMO_PATHS:
            raise DemoSecurityError("Demo REST path outside allowlist")
        values = dict(params or {})
        if signed:
            values["recvWindow"] = 5000
            values["timestamp"] = int(self.timestamp_provider())
        query = _query(values)
        if signed:
            signature = hmac.new(
                self.credentials.secret.encode(),
                query.encode(), hashlib.sha256).hexdigest()
            query += "&signature=" + signature
        url = self.base_url + path + ("?" + query if query else "")
        assert_authenticated_url(url)
        headers = {"User-Agent": "b21-3-demo/1.0"}
        if signed or api_key:
            headers["X-MBX-APIKEY"] = self.credentials.key
        try:
            if self.transport is not None:
                response = self.transport(
                    method, url, headers, None, self.timeout_seconds)
                if isinstance(response, tuple):
                    status, payload, _response_headers = response
                    self._raise_status(
                        int(status), payload,
                        unknown_on_transport=unknown_on_transport)
                    return payload
                return response
            request = Request(url, method=method, headers=headers, data=None)
            with self._opener.open(
                    request, timeout=self.timeout_seconds) as stream:
                return json.loads(stream.read().decode("utf-8"))
        except DemoUnavailable:
            if self.transport is None and int(_attempt) < 2:
                time.sleep(2 ** int(_attempt))
                return self.request(
                    method, path, params, signed=signed,
                    api_key=api_key,
                    unknown_on_transport=unknown_on_transport,
                    _attempt=int(_attempt) + 1)
            raise
        except ExchangeAPIError as exc:
            if (
                signed
                and exc.code == -1021
                and int(_attempt) == 0
            ):
                self.sync_clock()
                return self.request(
                    method, path, params, signed=signed,
                    api_key=api_key,
                    unknown_on_transport=unknown_on_transport,
                    _attempt=1)
            raise
        except (
            UnknownExecutionState, DemoSecurityError, DemoRateLimited,
        ):
            raise
        except HTTPError as exc:
            try:
                payload = exc.read()
            except OSError:
                payload = b""
            try:
                self._raise_status(
                    int(exc.code), payload,
                    unknown_on_transport=unknown_on_transport)
            except ExchangeAPIError as api_exc:
                if (
                    signed
                    and api_exc.code == -1021
                    and int(_attempt) == 0
                ):
                    self.sync_clock()
                    return self.request(
                        method, path, params, signed=signed,
                        api_key=api_key,
                        unknown_on_transport=unknown_on_transport,
                        _attempt=1)
                raise
            except DemoUnavailable:
                if int(_attempt) < 2:
                    time.sleep(2 ** int(_attempt))
                    return self.request(
                        method, path, params, signed=signed,
                        api_key=api_key,
                        unknown_on_transport=unknown_on_transport,
                        _attempt=int(_attempt) + 1)
                raise
            raise AssertionError("unreachable")
        except (URLError, TimeoutError, OSError) as exc:
            if unknown_on_transport:
                raise UnknownExecutionState(
                    "Demo order transport state unknown") from None
            raise ExecutionError(
                f"Demo transport failure: {type(exc).__name__}") from None

    def server_time(self) -> int:
        return int(self.request("GET", "/fapi/v1/time")["serverTime"])

    def exchange_info(self) -> dict:
        return self.request("GET", "/fapi/v1/exchangeInfo")

    def account(self) -> dict:
        return self.request("GET", "/fapi/v3/account", signed=True)

    def position_mode(self) -> dict:
        return self.request(
            "GET", "/fapi/v1/positionSide/dual", signed=True)

    def multi_assets_mode(self) -> dict:
        return self.request(
            "GET", "/fapi/v1/multiAssetsMargin", signed=True)

    def symbol_config(self, symbol: str | None = None) -> list[dict]:
        params = {"symbol": symbol} if symbol else None
        return self.request(
            "GET", "/fapi/v1/symbolConfig", params, signed=True)

    def leverage_brackets(self, symbol: str | None = None) -> list[dict]:
        params = {"symbol": symbol} if symbol else None
        return self.request(
            "GET", "/fapi/v1/leverageBracket", params, signed=True)

    def positions(self) -> list[dict]:
        return self.request("GET", "/fapi/v3/positionRisk", signed=True)

    def open_orders(self, symbol: str | None = None) -> list[dict]:
        params = {"symbol": symbol} if symbol else None
        return self.request(
            "GET", "/fapi/v1/openOrders", params, signed=True)

    def open_algo_orders(self, symbol: str | None = None) -> list[dict]:
        params = {"symbol": symbol} if symbol else None
        return self.request(
            "GET", "/fapi/v1/openAlgoOrders", params, signed=True)

    def all_algo_orders(self, symbol: str, *, start_time_ms: int | None = None,
                        end_time_ms: int | None = None,
                        limit: int = 100) -> list[dict]:
        return self.request("GET", "/fapi/v1/allAlgoOrders", {
            "symbol": symbol,
            "startTime": start_time_ms,
            "endTime": end_time_ms,
            "limit": min(1000, max(1, int(limit))),
        }, signed=True)

    def user_trades(self, symbol: str, start_time_ms: int) -> list[dict]:
        return self.request("GET", "/fapi/v1/userTrades", {
            "symbol": symbol,
            "startTime": max(0, int(start_time_ms)),
            "limit": 1000,
        }, signed=True)

    def income(self, symbol: str, start_time_ms: int,
               end_time_ms: int) -> list[dict]:
        return self.request("GET", "/fapi/v1/income", {
            "symbol": symbol,
            "incomeType": "FUNDING_FEE",
            "startTime": max(0, int(start_time_ms)),
            "endTime": max(0, int(end_time_ms)),
            "limit": 1000,
        }, signed=True)

    def query_order(self, symbol: str, client_id: str) -> dict:
        return self.request("GET", "/fapi/v1/order", {
            "symbol": symbol, "origClientOrderId": client_id,
        }, signed=True)

    def place_order(self, params: dict) -> dict:
        client_id = str(params.get("newClientOrderId", ""))
        if (
            not client_id.startswith(CLIENT_ORDER_PREFIX)
            or len(client_id) > 36
        ):
            raise DemoSecurityError("invalid B21.3 clientOrderId")
        if params.get("side") not in {"BUY", "SELL"}:
            raise ExecutionError("invalid order side")
        if str(params.get("type", "")).upper() in CONDITIONAL_ORDER_TYPES:
            raise ConditionalEndpointContractError(
                "conditional orders must use the Algo endpoint")
        return self.request(
            "POST", "/fapi/v1/order", params,
            signed=True, unknown_on_transport=True)

    def cancel_order(self, symbol: str, client_id: str) -> dict:
        if not client_id.startswith(CLIENT_ORDER_PREFIX):
            raise DemoSecurityError("refusing to cancel unknown order")
        return self.request("DELETE", "/fapi/v1/order", {
            "symbol": symbol, "origClientOrderId": client_id,
        }, signed=True, unknown_on_transport=True)

    def query_algo(self, *, client_algo_id: str | None = None,
                   algo_id: str | None = None) -> dict:
        if bool(client_algo_id) == bool(algo_id):
            raise ExecutionError("exactly one Algo identity is required")
        if client_algo_id and not str(client_algo_id).startswith(
                CLIENT_ALGO_PREFIX):
            raise DemoSecurityError("refusing to query unknown Algo order")
        return self.request("GET", "/fapi/v1/algoOrder", {
            "clientAlgoId": client_algo_id,
            "algoId": algo_id,
        }, signed=True)

    def place_algo(self, params: dict) -> dict:
        client_id = str(params.get("clientAlgoId", ""))
        if (
            not client_id.startswith(CLIENT_ALGO_PREFIX)
            or len(client_id) > 36
        ):
            raise DemoSecurityError("invalid B21.3 clientAlgoId")
        if params.get("side") not in {"BUY", "SELL"}:
            raise ExecutionError("invalid Algo side")
        if params.get("algoType") != "CONDITIONAL":
            raise ConditionalEndpointContractError(
                "B21.3 supports CONDITIONAL Algo orders only")
        if str(params.get("type", "")).upper() not in CONDITIONAL_ORDER_TYPES:
            raise ConditionalEndpointContractError(
                "normal orders cannot use the Algo endpoint")
        if params.get("reduceOnly") not in (True, "true"):
            raise DemoSecurityError("protective Algo order must be reduce-only")
        return self.request(
            "POST", "/fapi/v1/algoOrder", params,
            signed=True, unknown_on_transport=True)

    def cancel_algo(self, *, client_algo_id: str | None = None,
                    algo_id: str | None = None) -> dict:
        if bool(client_algo_id) == bool(algo_id):
            raise ExecutionError("exactly one Algo identity is required")
        if client_algo_id and not str(client_algo_id).startswith(
                CLIENT_ALGO_PREFIX):
            raise DemoSecurityError("refusing to cancel unknown Algo order")
        if algo_id and not str(algo_id).isdigit():
            raise DemoSecurityError("invalid Algo order identity")
        return self.request("DELETE", "/fapi/v1/algoOrder", {
            "clientAlgoId": client_algo_id,
            "algoId": algo_id,
        }, signed=True, unknown_on_transport=True)

    def cancel_all_algo(self, symbol: str) -> dict:
        open_orders = self.open_algo_orders(symbol)
        if any(
            not str(row.get("clientAlgoId", "")).startswith(
                CLIENT_ALGO_PREFIX)
            for row in open_orders
        ):
            raise DemoSecurityError(
                "refusing bulk Algo cancel with unknown orders")
        return self.request(
            "DELETE", "/fapi/v1/algoOpenOrders",
            {"symbol": symbol}, signed=True,
            unknown_on_transport=True)

    def create_listen_key(self) -> str:
        payload = self.request(
            "POST", "/fapi/v1/listenKey", api_key=True)
        value = str(payload.get("listenKey", ""))
        if not value:
            raise ExecutionError("Demo listenKey response is empty")
        return value

    def keepalive_listen_key(self) -> dict:
        return self.request(
            "PUT", "/fapi/v1/listenKey", api_key=True)

    def close_listen_key(self) -> dict:
        return self.request(
            "DELETE", "/fapi/v1/listenKey", api_key=True)

    def set_leverage(self, symbol: str, leverage: int) -> dict:
        if not 2 <= int(leverage) <= 6:
            raise ExecutionError("leverage outside B21.3 bound")
        return self.request("POST", "/fapi/v1/leverage", {
            "symbol": symbol, "leverage": int(leverage),
        }, signed=True)

    def set_isolated(self, symbol: str) -> dict:
        return self.request("POST", "/fapi/v1/marginType", {
            "symbol": symbol, "marginType": "ISOLATED",
        }, signed=True)


def client_order_id(intent_id: str, phase: str, sequence=0) -> str:
    phase_token = {
        "ENTRY": "e", "STOP": "s", "TAKE_PROFIT": "t",
        "EXIT": "x", "REPLACE": "r",
    }.get(phase)
    if phase_token is None:
        raise ExecutionError("unsupported order phase")
    digest = hashlib.sha256(
        f"{intent_id}|{phase}|{int(sequence)}".encode()).hexdigest()[:24]
    value = f"{CLIENT_ORDER_PREFIX}{phase_token}-{digest}"
    if len(value) > 36:
        raise ExecutionError("clientOrderId too long")
    return value


def client_algo_id(intent_id: str, phase: str, sequence=0) -> str:
    phase_token = {
        "STOP": "as", "TAKE_PROFIT": "at",
    }.get(phase)
    if phase_token is None:
        raise ExecutionError("unsupported Algo phase")
    digest = hashlib.sha256(
        f"{intent_id}|ALGO|{phase}|{int(sequence)}".encode()
    ).hexdigest()[:22]
    value = f"{CLIENT_ALGO_PREFIX}{phase_token}-{digest}"
    if len(value) > 36:
        raise ExecutionError("clientAlgoId too long")
    return value


@dataclass
class FillTracker:
    cumulative_quantity: Decimal = Decimal("0")
    cumulative_quote: Decimal = Decimal("0")

    def apply(self, order: dict) -> dict:
        current_qty = Decimal(str(order.get("executedQty", "0")))
        current_quote = Decimal(str(order.get("cumQuote", "0")))
        if current_qty < self.cumulative_quantity:
            raise ExecutionError("cumulative fill quantity regressed")
        delta_qty = current_qty - self.cumulative_quantity
        delta_quote = current_quote - self.cumulative_quote
        self.cumulative_quantity = current_qty
        self.cumulative_quote = current_quote
        return {
            "delta_quantity": str(delta_qty),
            "delta_quote": str(delta_quote),
            "cumulative_quantity": str(current_qty),
            "duplicate": delta_qty == 0,
        }


class DemoAdapter:
    def __init__(self, symbols, journal: Journal, *, rest=None,
                 provider=None, now_ms=None) -> None:
        self.symbols = tuple(sorted(set(symbols)))
        self.journal = journal
        self.rest = rest
        self.provider = provider or CredentialProvider()
        self.now_ms = now_ms or (lambda: time.time_ns() // 1_000_000)
        self.filters: dict[str, dict] = {}
        self.sent: dict[str, dict] = {}
        self.fill_trackers: dict[str, FillTracker] = {}
        self.entries_blocked_reason: str | None = None

    def connect(self):
        if self.rest is None:
            self.rest = DemoRest(self.provider.load())
        if self.rest.base_url != DEMO_REST:
            raise DemoSecurityError("authenticated host is not exact Demo")
        return self.rest

    def preflight(self, local_positions: dict[str, dict]) -> dict:
        rest = self.connect()
        server = rest.server_time()
        offset = int(server - self.now_ms())
        rest.set_timestamp_provider(self.now_ms)
        rest.clock_offset_ms = offset
        account = rest.account()
        mode = rest.position_mode()
        multi_assets_mode = rest.multi_assets_mode()
        symbol_configuration = rest.symbol_config()
        leverage_brackets = rest.leverage_brackets()
        exchange = rest.exchange_info()
        by_symbol = {
            row.get("symbol"): row
            for row in exchange.get("symbols", [])}
        eligible = []
        for symbol in self.symbols:
            row = by_symbol.get(symbol) or {}
            filters = {
                item.get("filterType"): item
                for item in row.get("filters", [])}
            if (
                row.get("status") == "TRADING"
                and {"LOT_SIZE", "PRICE_FILTER"}.issubset(filters)
                and (
                    "MIN_NOTIONAL" in filters
                    or "NOTIONAL" in filters)
            ):
                eligible.append(symbol)
                self.filters[symbol] = filters
        reconciliation = reconcile_account(rest, local_positions)
        configuration_actions = []
        if (
            reconciliation["status"] == "PASS"
            and reconciliation["exchange_positions"] == 0
            and mode.get("dualSidePosition") in (False, "false")
            and multi_assets_mode.get("multiAssetsMargin")
            in (False, "false")
        ):
            for symbol in eligible:
                current = next(
                    (row for row in symbol_configuration
                     if row.get("symbol") == symbol), {})
                if (
                    str(current.get("marginType", "")) != "ISOLATED"
                    or int(current.get("leverage", 0) or 0) != 2
                ):
                    configuration_actions.append(
                        self.ensure_symbol_configuration(
                            symbol, leverage=2))
            if configuration_actions:
                symbol_configuration = rest.symbol_config()
        configuration_by_symbol = {
            row.get("symbol"): row for row in symbol_configuration}
        leverage_by_symbol = {
            row.get("symbol"): row for row in leverage_brackets}
        effective_configuration = {}
        for symbol in eligible:
            row = configuration_by_symbol.get(symbol) or {}
            leverage_row = leverage_by_symbol.get(symbol) or {}
            brackets = leverage_row.get("brackets") or []
            current_leverage = int(row.get("leverage", 0) or 0)
            applicable = next((
                bracket for bracket in brackets
                if int(bracket.get("initialLeverage", 0) or 0)
                >= current_leverage
            ), None)
            effective_configuration[symbol] = {
                "margin_type": str(row.get("marginType", "")),
                "leverage": current_leverage,
                "leverage_bracket_available": symbol in leverage_by_symbol,
                "max_notional": (
                    str(applicable.get("notionalCap"))
                    if applicable else None),
            }
        checks = {
            "host_exact_demo": rest.base_url == DEMO_REST,
            "clock": abs(
                int(rest.server_time())
                - int(rest.timestamp_provider())) <= 2500,
            "one_way": mode.get("dualSidePosition") in (False, "false"),
            "single_asset": multi_assets_mode.get(
                "multiAssetsMargin") in (False, "false"),
            "equity": float(account.get("totalMarginBalance", 0)) > 0,
            "symbols": len(eligible) >= 2,
            "symbol_configuration": all(
                row["margin_type"] == "ISOLATED"
                and 2 <= row["leverage"] <= 6
                and row["leverage_bracket_available"]
                and row["max_notional"] is not None
                for row in effective_configuration.values()
            ),
            "reconciliation": reconciliation["status"] == "PASS",
        }
        return {
            "status": "PASS" if all(checks.values()) else "FAIL",
            "checks": checks,
            "host": rest.base_url,
            "clock_offset_ms": offset,
            "equity_demo": str(account.get("totalMarginBalance")),
            "eligible_symbols": eligible,
            "effective_symbol_configuration": effective_configuration,
            "configuration_actions": configuration_actions,
            "reconciliation": reconciliation,
            "mainnet_authenticated_blocked": True,
        }

    def ensure_symbol_configuration(self, symbol: str, *,
                                    leverage: int) -> dict:
        if symbol not in self.symbols:
            raise ExecutionError("symbol outside B21.3 universe")
        leverage = int(leverage)
        if not 2 <= leverage <= 6:
            raise ExecutionError("leverage outside B21.3 bound")
        rows = self.rest.symbol_config(symbol)
        current = next(
            (row for row in rows if row.get("symbol") == symbol), {})
        margin_changed = False
        leverage_changed = False
        if str(current.get("marginType", "")) != "ISOLATED":
            self.rest.set_isolated(symbol)
            margin_changed = True
        if int(current.get("leverage", 0) or 0) != leverage:
            self.rest.set_leverage(symbol, leverage)
            leverage_changed = True
        verified_rows = self.rest.symbol_config(symbol)
        verified = next(
            (row for row in verified_rows if row.get("symbol") == symbol), {})
        brackets = self.rest.leverage_brackets(symbol)
        leverage_row = next(
            (row for row in brackets if row.get("symbol") == symbol), {})
        applicable = next((
            row for row in leverage_row.get("brackets", [])
            if int(row.get("initialLeverage", 0) or 0) >= leverage
        ), None)
        maximum_notional = (
            Decimal(str(applicable.get("notionalCap")))
            if applicable
            and applicable.get("notionalCap") not in (None, "")
            else None)
        passed = (
            str(verified.get("marginType", "")) == "ISOLATED"
            and int(verified.get("leverage", 0) or 0) == leverage
            and maximum_notional is not None
            and maximum_notional > 0
        )
        if not passed:
            self.entries_blocked_reason = "SYMBOL_CONFIGURATION_UNVERIFIED"
            raise ExecutionError("effective symbol configuration unverified")
        return {
            "status": "PASS",
            "symbol": symbol,
            "margin_type": "ISOLATED",
            "leverage": leverage,
            "maximum_notional": str(maximum_notional),
            "margin_changed": margin_changed,
            "leverage_changed": leverage_changed,
        }

    def quantize(self, symbol: str, quantity: float,
                 price: float | None = None, *,
                 round_price_up=False,
                 enforce_min_notional=True) -> tuple[str, str | None]:
        filters = self.filters[symbol]
        step = Decimal(filters["LOT_SIZE"]["stepSize"])
        qty = (
            Decimal(str(quantity)) / step
        ).to_integral_value(rounding=ROUND_DOWN) * step
        if qty <= 0:
            raise ExecutionError("quantity rounds to zero")
        price_text = None
        if price is not None:
            tick = Decimal(filters["PRICE_FILTER"]["tickSize"])
            rounding = ROUND_UP if round_price_up else ROUND_DOWN
            value = (
                Decimal(str(price)) / tick
            ).to_integral_value(rounding=rounding) * tick
            if value <= 0:
                raise ExecutionError("price rounds to zero")
            price_text = format(value, "f")
            minimum = self.minimum_notional(symbol)
            if enforce_min_notional and qty * value < minimum:
                raise ExecutionError("order below minimum notional")
        return format(qty, "f"), price_text

    def minimum_notional(self, symbol: str) -> Decimal:
        filters = self.filters[symbol]
        notional_filter = (
            filters.get("NOTIONAL") or filters.get("MIN_NOTIONAL") or {})
        value = notional_filter.get(
            "minNotional", notional_filter.get("notional", "0"))
        minimum = Decimal(str(value))
        if minimum <= 0:
            raise ExecutionError("minimum notional is unavailable")
        return minimum

    def send(self, lease: AccountLease, *, intent_id: str,
             symbol: str, side: str, quantity: float,
             style: str, price: float | None = None,
             reduce_only=False, sequence=0,
             phase: str | None = None,
             technical_probe=False) -> dict:
        lease.assert_valid(self.now_ms())
        if symbol not in self.symbols:
            raise ExecutionError("symbol outside B21.3 universe")
        probe_exception = (
            technical_probe is True
            and self.entries_blocked_reason
            == "DEGRADED_NO_LIVE_DECISION_CYCLE"
            and any(
                intent_id.startswith(prefix)
                for prefix in TECHNICAL_PROBE_INTENT_PREFIXES)
            and symbol == "BTCUSDT"
            and style == "TAKER_MARKET"
            and not reduce_only
        )
        if (
            self.entries_blocked_reason
            and not reduce_only
            and not probe_exception
        ):
            raise ExecutionError(
                f"new entries blocked: {self.entries_blocked_reason}")
        order_phase = phase or ("EXIT" if reduce_only else "ENTRY")
        if order_phase not in {"ENTRY", "EXIT", "REPLACE"}:
            raise ExecutionError("unsupported send phase")
        if order_phase == "REPLACE" and reduce_only:
            raise ExecutionError("entry replacement cannot be reduce-only")
        client_id = client_order_id(intent_id, order_phase, sequence)
        if client_id in self.sent:
            return self.sent[client_id]
        if client_id in self.journal.event_ids:
            return self.rest.query_order(symbol, client_id)
        qty, price_text = self.quantize(symbol, quantity, price)
        params = {
            "symbol": symbol, "side": side,
            "quantity": qty, "newClientOrderId": client_id,
            "reduceOnly": bool(reduce_only),
        }
        if style == "TAKER_MARKET":
            params["type"] = "MARKET"
        elif style in {"MARKETABLE_LIMIT", "MAKER_LIMIT"}:
            if price_text is None:
                raise ExecutionError("limit order requires price")
            params.update({
                "type": "LIMIT", "price": price_text,
                "timeInForce": "GTX" if style == "MAKER_LIMIT" else "GTC",
            })
        else:
            raise ExecutionError("unsupported execution style")
        now = self.now_ms()
        self.journal.append("ORDER_INTENT", client_id, now, {
            "intent_id": intent_id, "symbol": symbol, "side": side,
            "style": style, "quantity": qty, "price": price_text,
            "reduce_only": bool(reduce_only),
            "technical_probe": bool(technical_probe)})
        try:
            response = self.rest.place_order(params)
        except UnknownExecutionState:
            self.entries_blocked_reason = "UNKNOWN_EXECUTION_STATE"
            resolution = self.resolve_unknown(
                symbol=symbol, normal_client_id=client_id)
            if (
                resolution["status"] != "RESOLVED"
                or resolution["query_result"] is None
            ):
                raise
            response = resolution["query_result"]
        self.sent[client_id] = response
        self.journal.append(
            "ORDER_ACK", f"ack-{client_id}", self.now_ms(), {
                "client_order_id": client_id,
                "symbol": symbol,
                "status": response.get("status"),
                "order_id": response.get("orderId"),
            })
        return response

    def cancel_owned(self, lease: AccountLease, *, symbol: str,
                     client_id: str) -> dict:
        lease.assert_valid(self.now_ms())
        if symbol not in self.symbols:
            raise ExecutionError("symbol outside B21.3 universe")
        if not str(client_id).startswith(CLIENT_ORDER_PREFIX):
            raise DemoSecurityError("refusing to cancel unknown order")
        event_id = f"cancel-{client_id}"
        if event_id in self.journal.event_ids:
            return self.rest.query_order(symbol, client_id)
        self.journal.append(
            "ORDER_INTENT", event_id, self.now_ms(), {
                "action": "CANCEL_OWNED",
                "symbol": symbol,
                "client_order_id": client_id,
            })
        try:
            response = self.rest.cancel_order(symbol, client_id)
        except UnknownExecutionState:
            resolution = self.resolve_unknown(
                symbol=symbol, normal_client_id=client_id)
            response = resolution.get("query_result")
            if (
                resolution["status"] != "RESOLVED"
                or not response
                or str(response.get("status")) not in {
                    "CANCELED", "EXPIRED", "FILLED", "REJECTED",
                }
            ):
                self.entries_blocked_reason = (
                    "UNKNOWN_CANCEL_UNRESOLVED")
                raise
        self.journal.append(
            "ORDER_ACK", f"ack-{event_id}", self.now_ms(), {
                "action": "CANCEL_OWNED",
                "symbol": symbol,
                "client_order_id": client_id,
                "status": response.get("status"),
                "order_id": response.get("orderId"),
            })
        return response

    def cancel_replace(self, lease: AccountLease, *, intent_id: str,
                       symbol: str, side: str, quantity: float,
                       price: float, original_client_id: str,
                       sequence: int) -> dict:
        if int(sequence) not in (1, 2):
            raise ExecutionError("cancel/replace sequence outside bound")
        self.cancel_owned(
            lease, symbol=symbol, client_id=original_client_id)
        return self.send(
            lease, intent_id=intent_id, symbol=symbol, side=side,
            quantity=quantity, style="MARKETABLE_LIMIT", price=price,
            sequence=int(sequence), phase="REPLACE")

    def ensure_protection(self, lease: AccountLease, *, intent_id: str,
                          symbol: str, side: str, quantity: float,
                          stop_price: float,
                          take_profit_price: float | None = None,
                          sequence=0) -> dict:
        lease.assert_valid(self.now_ms())
        exit_side = "SELL" if side == "LONG" else "BUY"
        qty, _ = self.quantize(symbol, quantity)
        _, stop = self.quantize(
            symbol, quantity, stop_price,
            round_price_up=side == "SHORT",
            enforce_min_notional=False)
        stop_id = client_algo_id(intent_id, "STOP", sequence)
        if stop_id in self.journal.event_ids:
            stop_response = self.rest.query_algo(
                client_algo_id=stop_id)
        else:
            stop_response = None
        stop_params = {
            "symbol": symbol, "side": exit_side,
            "algoType": "CONDITIONAL",
            "type": "STOP_MARKET", "quantity": qty,
            "triggerPrice": stop, "reduceOnly": True,
            "clientAlgoId": stop_id,
            "workingType": "MARK_PRICE",
        }
        if stop_response is None:
            self.journal.append("ORDER_INTENT", stop_id, self.now_ms(), {
                "domain": "ALGO", "intent_id": intent_id,
                "phase": "STOP", "symbol": symbol, "side": exit_side,
                "quantity": qty, "trigger_price": stop,
                "reduce_only": True,
            })
            try:
                stop_response = self.rest.place_algo(stop_params)
            except UnknownExecutionState:
                resolution = self.resolve_unknown(
                    symbol=symbol,
                    client_algo_id_value=stop_id)
                stop_response = resolution.get("query_result")
                if (
                    resolution["status"] != "RESOLVED"
                    or not stop_response
                ):
                    raise
            self.journal.append(
                "ORDER_ACK", f"ack-{stop_id}", self.now_ms(), {
                    "domain": "ALGO", "client_algo_id": stop_id,
                    "algo_id": stop_response.get("algoId"),
                    "status": stop_response.get("algoStatus")
                    or stop_response.get("status"),
                })
        result = {"stop": stop_response}
        if take_profit_price is not None:
            _, target = self.quantize(
                symbol, quantity, take_profit_price,
                round_price_up=side == "LONG",
                enforce_min_notional=False)
            target_id = client_algo_id(
                intent_id, "TAKE_PROFIT", sequence)
            if target_id in self.journal.event_ids:
                target_response = self.rest.query_algo(
                    client_algo_id=target_id)
            else:
                target_response = None
            target_params = {
                "symbol": symbol, "side": exit_side,
                "algoType": "CONDITIONAL",
                "type": "TAKE_PROFIT_MARKET", "quantity": qty,
                "triggerPrice": target, "reduceOnly": True,
                "clientAlgoId": target_id,
                "workingType": "MARK_PRICE",
            }
            if target_response is None:
                self.journal.append(
                    "ORDER_INTENT", target_id, self.now_ms(), {
                        "domain": "ALGO", "intent_id": intent_id,
                        "phase": "TAKE_PROFIT", "symbol": symbol,
                        "side": exit_side, "quantity": qty,
                        "trigger_price": target, "reduce_only": True,
                    })
                try:
                    target_response = self.rest.place_algo(target_params)
                except UnknownExecutionState:
                    resolution = self.resolve_unknown(
                        symbol=symbol,
                        client_algo_id_value=target_id)
                    target_response = resolution.get("query_result")
                    if (
                        resolution["status"] != "RESOLVED"
                        or not target_response
                    ):
                        raise
                self.journal.append(
                    "ORDER_ACK", f"ack-{target_id}", self.now_ms(), {
                        "domain": "ALGO", "client_algo_id": target_id,
                        "algo_id": target_response.get("algoId"),
                        "status": target_response.get("algoStatus")
                        or target_response.get("status"),
                    })
            result["take_profit"] = target_response
        open_algo = list(self.rest.open_algo_orders(symbol))
        active_ids = {
            str(row.get("clientAlgoId", "")) for row in open_algo}
        required_ids = {stop_id}
        if take_profit_price is not None:
            required_ids.add(target_id)
        if not required_ids.issubset(active_ids):
            raise ExecutionError(
                "protective Algo coverage not verified at exchange")
        result["coverage_verified"] = True
        return result

    def cancel_owned_algo(self, lease: AccountLease, *,
                          client_algo_id_value: str) -> dict:
        lease.assert_valid(self.now_ms())
        if not str(client_algo_id_value).startswith(CLIENT_ALGO_PREFIX):
            raise DemoSecurityError("refusing to cancel unknown Algo order")
        event_id = f"cancel-algo-{client_algo_id_value}"
        if event_id in self.journal.event_ids:
            return self.rest.query_algo(
                client_algo_id=client_algo_id_value)
        current = self.rest.query_algo(
            client_algo_id=client_algo_id_value)
        symbol = str(current.get("symbol", ""))
        if symbol not in self.symbols:
            raise DemoSecurityError(
                "Algo order symbol outside B21.3 universe")
        self.journal.append("ORDER_INTENT", event_id, self.now_ms(), {
            "domain": "ALGO", "action": "CANCEL_OWNED",
            "client_algo_id": client_algo_id_value,
            "symbol": symbol,
        })
        try:
            response = self.rest.cancel_algo(
                client_algo_id=client_algo_id_value)
        except UnknownExecutionState:
            resolution = self.resolve_unknown(
                symbol=symbol,
                client_algo_id_value=client_algo_id_value)
            response = resolution.get("query_result")
            if (
                resolution["status"] != "RESOLVED"
                or not response
                or str(
                    response.get("algoStatus")
                    or response.get("status")
                ) not in {
                    "CANCELED", "CANCELLED", "EXPIRED",
                    "FINISHED", "TRIGGERED", "REJECTED",
                }
            ):
                self.entries_blocked_reason = (
                    "UNKNOWN_ALGO_CANCEL_UNRESOLVED")
                raise
        self.journal.append(
            "ORDER_ACK", f"ack-{event_id}", self.now_ms(), {
                "domain": "ALGO", "action": "CANCEL_OWNED",
                "client_algo_id": client_algo_id_value,
                "status": response.get("algoStatus")
                or response.get("status"),
            })
        return response

    def protect_or_flatten(self, lease: AccountLease, *, intent_id: str,
                           symbol: str, side: str, quantity: float,
                           stop_price: float,
                           take_profit_price: float | None = None,
                           sequence=0) -> dict:
        # `sequence` viaja hasta ensure_protection porque el identificador del
        # algo se deriva de (intent_id, fase, sequence). Sin propagarla, una
        # reproteccion tras un resize encontraba el stop ANTERIOR y lo conservaba
        # a la cantidad previa, de modo que la evidencia afirmaba haberlo
        # reinstalado para el remanente y no era cierto.
        try:
            return self.ensure_protection(
                lease, intent_id=intent_id, symbol=symbol, side=side,
                quantity=quantity, stop_price=stop_price,
                take_profit_price=take_profit_price, sequence=sequence)
        except Exception:
            try:
                self.safe_flatten(
                    lease, intent_id=f"{intent_id}-protection-fail",
                    symbol=symbol, side=side, quantity=quantity)
            finally:
                self.entries_blocked_reason = "PROTECTION_FAILURE"
            for phase in ("STOP", "TAKE_PROFIT"):
                client_id = client_algo_id(intent_id, phase)
                try:
                    order = self.rest.query_algo(
                        client_algo_id=client_id)
                    if str(
                        order.get("algoStatus")
                        or order.get("status")
                    ) in {"NEW", "WORKING", "PENDING_CANCEL"}:
                        self.cancel_owned_algo(
                            lease, client_algo_id_value=client_id)
                except Exception:
                    pass
            raise

    def safe_flatten(self, lease: AccountLease, *, intent_id: str,
                     symbol: str, side: str, quantity: float) -> dict:
        self.entries_blocked_reason = "SAFE_FLATTEN_ACTIVE"
        return self.close_position(
            lease, intent_id=intent_id, symbol=symbol,
            side=side, quantity=quantity)

    def close_position(self, lease: AccountLease, *, intent_id: str,
                       symbol: str, side: str, quantity: float) -> dict:
        exit_side = "SELL" if side == "LONG" else "BUY"
        return self.send(
            lease, intent_id=intent_id, symbol=symbol,
            side=exit_side, quantity=quantity,
            style="TAKER_MARKET", reduce_only=True)

    def resolve_unknown(self, *, symbol: str,
                        normal_client_id: str | None = None,
                        client_algo_id_value: str | None = None) -> dict:
        """Resolve an ambiguous mutation before any retry."""
        if bool(normal_client_id) == bool(client_algo_id_value):
            raise ExecutionError("exactly one unknown identity is required")
        normal_orders = list(self.rest.open_orders(symbol))
        algo_orders = list(self.rest.open_algo_orders(symbol))
        positions = [
            row for row in self.rest.positions()
            if row.get("symbol") == symbol
        ]
        queried = None
        domain = "NORMAL" if normal_client_id else "ALGO"
        try:
            if normal_client_id:
                queried = self.rest.query_order(
                    symbol, normal_client_id)
            else:
                queried = self.rest.query_algo(
                    client_algo_id=client_algo_id_value)
        except ExchangeAPIError as exc:
            if exc.code != -2013:
                raise
        open_match = any(
            str(row.get("clientOrderId", "")) == normal_client_id
            for row in normal_orders
        ) if normal_client_id else any(
            str(row.get("clientAlgoId", "")) == client_algo_id_value
            for row in algo_orders
        )
        resolved = queried is not None or open_match
        if not resolved:
            self.entries_blocked_reason = "UNKNOWN_EXECUTION_UNRESOLVED"
        return {
            "status": "RESOLVED" if resolved else "UNRESOLVED",
            "domain": domain,
            "query_result": queried,
            "open_normal_orders": len(normal_orders),
            "open_algo_orders": len(algo_orders),
            "positions": positions,
            "retry_allowed": False,
        }

    def fill_delta(self, client_id: str, order: dict) -> dict:
        tracker = self.fill_trackers.setdefault(client_id, FillTracker())
        return tracker.apply(order)

    def order_fees(self, symbol: str, order: dict,
                   start_time_ms: int) -> float:
        if not hasattr(self.rest, "user_trades"):
            return 0.0
        order_id = str(order.get("orderId", ""))
        if not order_id:
            return 0.0
        rows = self.rest.user_trades(symbol, start_time_ms)
        return sum(
            abs(float(row.get("commission", 0)))
            for row in rows
            if str(row.get("orderId", "")) == order_id)

    def funding_cost(self, symbol: str, start_time_ms: int,
                     end_time_ms: int) -> float:
        if not hasattr(self.rest, "income"):
            return 0.0
        rows = self.rest.income(symbol, start_time_ms, end_time_ms)
        return -sum(float(row.get("income", 0)) for row in rows)
