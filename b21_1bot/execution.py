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
    CLIENT_ORDER_PREFIX, DEMO_PATHS, DEMO_REST,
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


class ExecutionError(RuntimeError):
    pass


class DemoSecurityError(ExecutionError):
    pass


class UnknownExecutionState(ExecutionError):
    pass


class DemoRateLimited(ExecutionError):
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
        self.timestamp_provider = timestamp_provider or (
            lambda: time.time_ns() // 1_000_000)
        self.timeout_seconds = float(timeout_seconds)
        self.halted = False
        self._opener = build_opener(_NoRedirect())

    def set_timestamp_provider(self, value) -> None:
        self.timestamp_provider = value

    def request(self, method: str, path: str, params=None, *,
                signed=False, unknown_on_transport=False):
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
        headers = {"User-Agent": "b21-1-demo/1.0"}
        if signed:
            headers["X-MBX-APIKEY"] = self.credentials.key
        try:
            if self.transport is not None:
                response = self.transport(
                    method, url, headers, None, self.timeout_seconds)
                if isinstance(response, tuple):
                    status, payload, _response_headers = response
                    if int(status) == 418:
                        self.halted = True
                        raise DemoSecurityError(
                            "Demo HTTP 418; client halted")
                    if int(status) == 429:
                        raise DemoRateLimited("Demo HTTP 429")
                    if int(status) == 503 and unknown_on_transport:
                        raise UnknownExecutionState(
                            "Demo order status unknown")
                    if int(status) >= 400:
                        raise ExecutionError(f"Demo HTTP {status}")
                    return payload
                return response
            request = Request(url, method=method, headers=headers, data=None)
            with self._opener.open(
                    request, timeout=self.timeout_seconds) as stream:
                return json.loads(stream.read().decode("utf-8"))
        except (UnknownExecutionState, DemoSecurityError):
            raise
        except HTTPError as exc:
            if exc.code == 418:
                self.halted = True
                raise DemoSecurityError(
                    "Demo HTTP 418; client halted") from None
            if exc.code == 429:
                raise DemoRateLimited("Demo HTTP 429") from None
            if exc.code == 503 and unknown_on_transport:
                raise UnknownExecutionState(
                    "Demo order status unknown") from None
            raise ExecutionError(f"Demo HTTP {exc.code}") from None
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

    def positions(self) -> list[dict]:
        return self.request("GET", "/fapi/v3/positionRisk", signed=True)

    def open_orders(self) -> list[dict]:
        return self.request("GET", "/fapi/v1/openOrders", signed=True)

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
            raise DemoSecurityError("invalid B21.1 clientOrderId")
        if params.get("side") not in {"BUY", "SELL"}:
            raise ExecutionError("invalid order side")
        return self.request(
            "POST", "/fapi/v1/order", params,
            signed=True, unknown_on_transport=True)

    def cancel_order(self, symbol: str, client_id: str) -> dict:
        if not client_id.startswith(CLIENT_ORDER_PREFIX):
            raise DemoSecurityError("refusing to cancel unknown order")
        return self.request("DELETE", "/fapi/v1/order", {
            "symbol": symbol, "origClientOrderId": client_id,
        }, signed=True, unknown_on_transport=True)

    def set_leverage(self, symbol: str, leverage: int) -> dict:
        if not 1 <= int(leverage) <= 10:
            raise ExecutionError("leverage outside B21.1 bound")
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
        rest.set_timestamp_provider(lambda: self.now_ms() + offset)
        account = rest.account()
        mode = rest.position_mode()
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
        checks = {
            "host_exact_demo": rest.base_url == DEMO_REST,
            "clock": abs(offset) <= 2500,
            "one_way": mode.get("dualSidePosition") in (False, "false"),
            "equity": float(account.get("totalMarginBalance", 0)) > 0,
            "symbols": len(eligible) >= 2,
            "reconciliation": reconciliation["status"] == "PASS",
        }
        return {
            "status": "PASS" if all(checks.values()) else "FAIL",
            "checks": checks,
            "host": rest.base_url,
            "clock_offset_ms": offset,
            "equity_demo": str(account.get("totalMarginBalance")),
            "eligible_symbols": eligible,
            "reconciliation": reconciliation,
            "mainnet_authenticated_blocked": True,
        }

    def quantize(self, symbol: str, quantity: float,
                 price: float | None = None, *,
                 round_price_up=False) -> tuple[str, str | None]:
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
            notional_filter = (
                filters.get("NOTIONAL") or filters.get("MIN_NOTIONAL") or {})
            minimum = Decimal(str(
                notional_filter.get("minNotional", "0")))
            if qty * value < minimum:
                raise ExecutionError("order below minimum notional")
        return format(qty, "f"), price_text

    def send(self, lease: AccountLease, *, intent_id: str,
             symbol: str, side: str, quantity: float,
             style: str, price: float | None = None,
             reduce_only=False, sequence=0,
             phase: str | None = None) -> dict:
        lease.assert_valid(self.now_ms())
        if symbol not in self.symbols:
            raise ExecutionError("symbol outside B21.1 universe")
        if self.entries_blocked_reason and not reduce_only:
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
            "reduce_only": bool(reduce_only)})
        try:
            response = self.rest.place_order(params)
        except UnknownExecutionState:
            self.entries_blocked_reason = "UNKNOWN_EXECUTION_STATE"
            raise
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
            raise ExecutionError("symbol outside B21.1 universe")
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
        response = self.rest.cancel_order(symbol, client_id)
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
            round_price_up=side == "SHORT")
        stop_id = client_order_id(intent_id, "STOP", sequence)
        result = {"stop": self.rest.place_order({
            "symbol": symbol, "side": exit_side,
            "type": "STOP_MARKET", "quantity": qty,
            "stopPrice": stop, "reduceOnly": True,
            "newClientOrderId": stop_id,
            "workingType": "MARK_PRICE",
        })}
        if take_profit_price is not None:
            _, target = self.quantize(
                symbol, quantity, take_profit_price,
                round_price_up=side == "LONG")
            target_id = client_order_id(
                intent_id, "TAKE_PROFIT", sequence)
            result["take_profit"] = self.rest.place_order({
                "symbol": symbol, "side": exit_side,
                "type": "TAKE_PROFIT_MARKET", "quantity": qty,
                "stopPrice": target, "reduceOnly": True,
                "newClientOrderId": target_id,
                "workingType": "MARK_PRICE",
            })
        return result

    def protect_or_flatten(self, lease: AccountLease, *, intent_id: str,
                           symbol: str, side: str, quantity: float,
                           stop_price: float,
                           take_profit_price: float | None = None) -> dict:
        try:
            return self.ensure_protection(
                lease, intent_id=intent_id, symbol=symbol, side=side,
                quantity=quantity, stop_price=stop_price,
                take_profit_price=take_profit_price)
        except Exception:
            for phase in ("STOP", "TAKE_PROFIT"):
                client_id = client_order_id(intent_id, phase)
                try:
                    order = self.rest.query_order(symbol, client_id)
                    if str(order.get("status")) in {
                        "NEW", "PARTIALLY_FILLED", "PENDING_CANCEL"}:
                        self.cancel_owned(
                            lease, symbol=symbol, client_id=client_id)
                except Exception:
                    pass
            self.safe_flatten(
                lease, intent_id=f"{intent_id}-protection-fail",
                symbol=symbol, side=side, quantity=quantity)
            self.entries_blocked_reason = "PROTECTION_FAILURE"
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
