"""REST USDⓈ-M firmado, fijado de forma irreversible al host Binance Demo."""
from __future__ import annotations

import json
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from . import config as cfg
from .demo_auth import DemoCredentials, canonical_query, sign_query


class DemoRestError(RuntimeError):
    pass


class DemoSecurityError(DemoRestError):
    """Fallo de seguridad que deja el cliente Demo cerrado a nuevas requests."""


class DemoRedirectBlocked(DemoSecurityError):
    """Redirect HTTP rechazado antes de contactar el destino."""

    def __init__(self, status_code: int, *, location_present: bool) -> None:
        self.metadata = {
            "event": "DEMO_HTTP_REDIRECT_BLOCKED",
            "status_code": int(status_code),
            "location_present": bool(location_present),
            "halted": True,
        }
        super().__init__(
            f"Demo HTTP redirect blocked (HTTP {int(status_code)}); client HALTED")


class DemoClientHalted(DemoSecurityError):
    """El cliente ya fue detenido por una infracción de seguridad anterior."""


class DemoRateLimited(DemoRestError):
    """HTTP 429 ya esperó Retry-After; el caller decide cuándo reintentar."""

    def __init__(self, retry_after_seconds: float) -> None:
        self.retry_after_seconds = float(retry_after_seconds)
        super().__init__(
            f"Demo REST rate limited; Retry-After={self.retry_after_seconds:g}s")


class DemoIpBanned(DemoSecurityError):
    """HTTP 418 detiene definitivamente este cliente."""


class UnknownExecutionState(DemoRestError):
    """El exchange pudo aceptar la orden; está prohibido reenviarla."""


DEMO_REST_PATHS = frozenset({
    "/fapi/v1/time", "/fapi/v1/exchangeInfo", "/fapi/v1/premiumIndex",
    "/fapi/v3/account", "/fapi/v1/positionSide/dual",
    "/fapi/v1/openOrders", "/fapi/v3/positionRisk", "/fapi/v1/order",
    "/fapi/v1/allOpenOrders", "/fapi/v1/leverage", "/fapi/v1/marginType",
    "/fapi/v1/listenKey",
})


class _RejectRedirectHandler(HTTPRedirectHandler):
    """Handler explícito que nunca construye una request redirigida."""

    def __init__(self, on_redirect) -> None:
        super().__init__()
        self._on_redirect = on_redirect

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self._on_redirect(code, headers.get("Location") is not None)

    def _block(self, req, fp, code, msg, headers):
        try:
            fp.close()
        finally:
            self._on_redirect(code, headers.get("Location") is not None)

    http_error_301 = _block
    http_error_302 = _block
    http_error_303 = _block
    http_error_307 = _block
    http_error_308 = _block


class BinanceDemoRest:
    base_url = cfg.DEMO_REST

    def __init__(self, credentials: DemoCredentials, *, recv_window_ms: int = 5000,
                 timeout_seconds: float = 10.0, transport=None,
                 timestamp_provider=None, sleep=None) -> None:
        if self.base_url != "https://demo-fapi.binance.com":
            raise DemoRestError("Demo host freeze violated")
        self.credentials = credentials
        self.recv_window_ms = int(recv_window_ms)
        if not 1 <= self.recv_window_ms <= 5000:
            raise DemoRestError("Demo recvWindow outside frozen bound")
        self.timeout_seconds = float(timeout_seconds)
        self.transport = transport
        self.timestamp_provider = timestamp_provider or (lambda: time.time_ns() // 1_000_000)
        self.sleep = sleep or time.sleep
        self.halted = False
        self.halt_reason: str | None = None
        self.security_events: list[dict] = []
        self.last_response_limits: dict[str, str] = {}
        self._opener = build_opener(_RejectRedirectHandler(self._halt_redirect))

    def _halt_redirect(self, status_code: int, location_present: bool) -> None:
        error = DemoRedirectBlocked(
            status_code, location_present=location_present)
        self.halted = True
        self.halt_reason = error.metadata["event"]
        self.security_events.append(dict(error.metadata))
        raise error

    def _assert_not_halted(self) -> None:
        if self.halted:
            raise DemoClientHalted("Demo REST client is HALTED by security policy")

    def _open_json(self, request: Request):
        """Ejecuta una request con redirects deshabilitados y estado fail-closed."""
        self._assert_not_halted()
        try:
            with self._opener.open(request, timeout=self.timeout_seconds) as stream:
                self._capture_limit_headers(stream.headers)
                return json.loads(stream.read().decode("utf-8"))
        except DemoSecurityError:
            raise
        except HTTPError as exc:
            if 300 <= int(exc.code) < 400:
                location_present = exc.headers.get("Location") is not None
                exc.close()
                self._halt_redirect(exc.code, location_present)
            raise

    def _capture_limit_headers(self, headers) -> None:
        if headers is None:
            return
        keep = ("Retry-After", "X-MBX-USED-WEIGHT-1M",
                "X-MBX-ORDER-COUNT-10S", "X-MBX-ORDER-COUNT-1M")
        self.last_response_limits = {
            key: str(headers.get(key)) for key in keep
            if headers.get(key) is not None
        }

    def _handle_rate_http(self, code: int, headers) -> None:
        self._capture_limit_headers(headers)
        if int(code) == 418:
            self.halted = True
            self.halt_reason = "DEMO_HTTP_418_IP_BAN"
            event = {"event": self.halt_reason, "status_code": 418,
                     "halted": True}
            self.security_events.append(event)
            raise DemoIpBanned("Demo REST HTTP 418; client HALTED")
        if int(code) == 429:
            raw = headers.get("Retry-After") if headers is not None else None
            try:
                wait = max(1.0, float(raw))
            except (TypeError, ValueError):
                wait = 1.0
            # No reenvía automáticamente: para órdenes el estado puede ser
            # sensible y el caller conserva exact-once.
            self.sleep(wait)
            raise DemoRateLimited(wait)
    def set_timestamp_provider(self, provider) -> None:
        self.timestamp_provider = provider

    def _request(self, method: str, path: str, params: dict | None = None, *,
                 signed: bool = False, api_key_only: bool = False,
                 unknown_on_transport: bool = False):
        self._assert_not_halted()
        if path not in DEMO_REST_PATHS:
            raise DemoRestError("Demo REST path is not allowlisted")
        values = dict(params or {})
        if signed:
            values["recvWindow"] = self.recv_window_ms
            values["timestamp"] = int(self.timestamp_provider())
        query = canonical_query(values)
        if signed:
            signature = sign_query(query, self.credentials.api_secret)
            query = query + "&signature=" + signature
        url = self.base_url + path + ("?" + query if query else "")
        authenticated = signed or api_key_only
        cfg.assert_endpoint(url, authenticated=authenticated)
        headers = {"User-Agent": "b8-demo/1.0"}
        if authenticated:
            headers["X-MBX-APIKEY"] = self.credentials.api_key
        try:
            if self.transport is not None:
                response = self.transport(method, url, headers, None, self.timeout_seconds)
                if isinstance(response, tuple):
                    status, response, *metadata = response
                    response_headers = metadata[0] if metadata else {}
                    self._handle_rate_http(status, response_headers)
                    if 300 <= int(status) < 400:
                        self._halt_redirect(status, False)
                    if int(status) == 503 and unknown_on_transport:
                        raise UnknownExecutionState("Demo order execution status unknown")
                    if int(status) >= 400:
                        raise DemoRestError(f"Demo REST rejected request with HTTP {int(status)}")
                return response
            request = Request(url, method=method, headers=headers, data=None)
            return self._open_json(request)
        except DemoSecurityError:
            raise
        except UnknownExecutionState:
            raise
        except HTTPError as exc:
            self._handle_rate_http(exc.code, exc.headers)
            if exc.code == 503 and unknown_on_transport:
                raise UnknownExecutionState("Demo order execution status unknown") from None
            raise DemoRestError(f"Demo REST rejected request with HTTP {exc.code}") from None
        except (URLError, TimeoutError, OSError) as exc:
            if unknown_on_transport:
                raise UnknownExecutionState("Demo order transport status unknown") from None
            raise DemoRestError(f"Demo REST transport failure: {type(exc).__name__}") from None
        except (UnicodeError, ValueError, TypeError):
            raise DemoRestError("Demo REST returned an invalid response") from None

    def server_time(self) -> int:
        return int(self._request("GET", "/fapi/v1/time")["serverTime"])

    def exchange_info(self) -> dict:
        return self._request("GET", "/fapi/v1/exchangeInfo")

    def mark_price(self, symbol: str) -> dict:
        return self._request("GET", "/fapi/v1/premiumIndex", {"symbol": symbol})

    def account_state(self) -> dict:
        return self._request("GET", "/fapi/v3/account", signed=True)

    def position_mode(self) -> dict:
        return self._request("GET", "/fapi/v1/positionSide/dual", signed=True)

    def open_orders(self, symbol: str | None = None) -> list[dict]:
        params = {"symbol": symbol} if symbol else {}
        return self._request("GET", "/fapi/v1/openOrders", params, signed=True)

    def positions(self, symbol: str | None = None) -> list[dict]:
        params = {"symbol": symbol} if symbol else {}
        return self._request("GET", "/fapi/v3/positionRisk", params, signed=True)

    def query_order(self, symbol: str, client_order_id: str) -> dict:
        return self._request("GET", "/fapi/v1/order", {
            "symbol": symbol, "origClientOrderId": client_order_id,
        }, signed=True)

    def place_market_order(self, *, symbol: str, side: str, quantity: str,
                           client_order_id: str, reduce_only: bool) -> dict:
        if symbol not in {"BTCUSDT", "ETHUSDT"} or side not in {"BUY", "SELL"}:
            raise DemoRestError("unapproved Demo order parameters")
        if not client_order_id or len(client_order_id) > 36:
            raise DemoRestError("invalid Demo client order id")
        return self._request("POST", "/fapi/v1/order", {
            "symbol": symbol, "side": side, "type": "MARKET",
            "quantity": quantity, "newClientOrderId": client_order_id,
            "reduceOnly": reduce_only,
        }, signed=True, unknown_on_transport=True)

    def cancel_order(self, symbol: str, client_order_id: str) -> dict:
        return self._request("DELETE", "/fapi/v1/order", {
            "symbol": symbol, "origClientOrderId": client_order_id,
        }, signed=True)

    def cancel_all(self, symbol: str) -> dict:
        return self._request("DELETE", "/fapi/v1/allOpenOrders", {"symbol": symbol}, signed=True)

    def set_leverage_one(self, symbol: str, leverage: int = 1) -> dict:
        if leverage != 1:
            raise DemoRestError("B8 prohibits leverage above one")
        return self._request("POST", "/fapi/v1/leverage", {
            "symbol": symbol, "leverage": 1,
        }, signed=True)

    def set_isolated(self, symbol: str, margin_type: str = "ISOLATED") -> dict:
        if margin_type != "ISOLATED":
            raise DemoRestError("B8 only permits isolated Demo margin")
        return self._request("POST", "/fapi/v1/marginType", {
            "symbol": symbol, "marginType": "ISOLATED",
        }, signed=True)

    def start_listen_key(self) -> str:
        response = self._request("POST", "/fapi/v1/listenKey", api_key_only=True)
        value = response.get("listenKey")
        if not isinstance(value, str) or not value:
            raise DemoRestError("Demo listen key response invalid")
        return value

    def keepalive_listen_key(self) -> None:
        self._request("PUT", "/fapi/v1/listenKey", api_key_only=True)

    def close_listen_key(self) -> None:
        self._request("DELETE", "/fapi/v1/listenKey", api_key_only=True)
