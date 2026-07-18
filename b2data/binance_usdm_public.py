"""Cliente HTTP GET público read-only para Binance USDⓈ-M Futures (B2.1/B2.3a).

Endpoints públicos verificados (documentación oficial, consulta 2026-07-18,
`docs/gates/b2/evidence/B2_PUBLIC_REST_SOURCES_2026-07-18.md`):

- GET `/fapi/v1/time`          — server time (security NONE)
- GET `/fapi/v1/exchangeInfo`  — exchange information (security NONE)
- GET `/fapi/v1/klines`        — klines/candlesticks (security NONE)
- GET `/fapi/v1/markPriceKlines`, `/fapi/v1/indexPriceKlines`
- GET `/fapi/v1/fundingRate`, `/fapi/v1/ticker/bookTicker`, `/fapi/v1/premiumIndex`

Propiedades: solo GET; host tomado del config (no disperso); sin cabeceras de
autenticación; nunca envía X-MBX-APIKEY; sin leer credenciales del entorno;
timeout finito; User-Agent identificable; captura de status/headers/bytes y
receipt time UTC inmediato; 418 detiene de inmediato; 429 respeta Retry-After
sin spam; 5xx con reintentos acotados; otros 4xx fail-closed; sin bucles
infinitos; sin concurrencia; sin proxy. Solo biblioteca estándar.

La ventana de klines se deriva del server time del exchange (no del reloj
local) y excluye la barra aún abierta.
"""
from __future__ import annotations

import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

# Tokens y cabeceras que implican autenticación, órdenes o flujo privado.
FORBIDDEN_URL_TOKENS = (
    "apikey", "api_key", "signature", "recvwindow", "listenkey",
    "token=", "timestamp=", "x-mbx-apikey",
    "/order", "/account", "/balance", "/positionrisk", "/leverage",
    "/withdraw", "/userdatastream", "/private/", "batchorders",
)
FORBIDDEN_HEADERS = ("x-mbx-apikey", "authorization", "cookie", "ok-access-key")

# Solo se soporta 1m en B2 (el resto de resoluciones es trabajo posterior).
INTERVAL_MS = {"1m": 60_000}
MAX_BARS_PER_REQUEST = 5
MAX_DOCUMENTED_KLINE_LIMIT = 1500
RETRY_AFTER_CAP_S = 120


class PublicRequestError(RuntimeError):
    """Fallo genérico fail-closed de una petición pública."""


class ForbiddenRequestError(PublicRequestError):
    """La URL o cabecera implica autenticación/flujo privado."""


class RateLimitBanError(PublicRequestError):
    """HTTP 418: señal de baneo de IP; detener de inmediato, sin reintentar."""


class RateLimitedError(PublicRequestError):
    """HTTP 429 agotó los reintentos respetuosos."""


class ServerError(PublicRequestError):
    """HTTP 5xx agotó los reintentos acotados."""


class IncoherentPayloadError(PublicRequestError):
    """Payload incompleto, incoherente o fuera de contrato."""


class SymbolNotSupportedError(PublicRequestError):
    """Un símbolo no corresponde al instrumento ratificado en exchangeInfo."""


@dataclass
class PublicResponse:
    endpoint: str
    method: str
    path: str
    params: dict
    url: str
    status: int
    body: bytes
    rate_weight_headers: dict = field(default_factory=dict)
    receipt_time_ms: int = 0
    attempts: int = 1


def interval_to_ms(interval: str) -> int:
    ms = INTERVAL_MS.get(interval)
    if ms is None:
        raise IncoherentPayloadError(f"unsupported interval {interval!r}; only 1m in B2.1")
    return ms


def validate_public_url(base_url: str, url: str) -> None:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https":
        raise ForbiddenRequestError(f"only https allowed: {url}")
    base_host = urllib.parse.urlparse(base_url).hostname
    if parsed.hostname != base_host:
        raise ForbiddenRequestError(f"host not allowed: {parsed.hostname}")
    lowered = urllib.parse.unquote(url).lower()
    for token in FORBIDDEN_URL_TOKENS:
        if token in lowered:
            raise ForbiddenRequestError(f"forbidden token {token!r} in url")


def contains_forbidden_header(headers: dict) -> bool:
    return any(key.lower() in FORBIDDEN_HEADERS for key in headers)


def _lower_headers(headers) -> dict:
    if not headers:
        return {}
    try:
        items = headers.items()
    except AttributeError:
        return {}
    return {str(key).lower(): str(value) for key, value in items}


def _weight_headers(lowered: dict) -> dict:
    keep = {}
    for key, value in lowered.items():
        if key.startswith("x-mbx-used-weight") or key == "retry-after":
            keep[key] = value
    return keep


def _retry_after_seconds(headers: dict) -> int | None:
    value = headers.get("retry-after")
    if value is None:
        return None
    try:
        return max(0, int(str(value).strip()))
    except (TypeError, ValueError):
        return None


def _default_opener():
    # Sin proxy: conexión directa determinista.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return opener.open


def _now_ms() -> int:
    return int(time.time() * 1000)


class ReadOnlyPublicClient:
    """Cliente GET público. No acepta ni envía credenciales de ningún tipo."""

    def __init__(self, *, base_url: str, user_agent: str, timeout_s: int = 10,
                 max_retries: int = 3, min_interval_ms: int = 0,
                 max_response_bytes: int = 8 * 1024 * 1024,
                 opener=None, sleep=time.sleep, now_ms=_now_ms,
                 allowed_symbols: tuple[str, ...] | list[str] | None = None,
                 historical_page_limit: int = MAX_BARS_PER_REQUEST):
        if not base_url.startswith("https://"):
            raise ForbiddenRequestError("base_url must be https")
        self._base = base_url.rstrip("/")
        self._user_agent = user_agent
        self.timeout_s = timeout_s
        self.max_retries = max(1, int(max_retries))
        self.min_interval_ms = max(0, int(min_interval_ms))
        self.max_response_bytes = int(max_response_bytes)
        self._opener = opener or _default_opener()
        self._sleep = sleep
        self._now_ms = now_ms
        self._last_request_ms = 0
        self.allowed_symbols = tuple(allowed_symbols or ())
        if (not isinstance(historical_page_limit, int)
                or isinstance(historical_page_limit, bool)
                or not 1 <= historical_page_limit <= MAX_DOCUMENTED_KLINE_LIMIT):
            raise IncoherentPayloadError(
                f"historical_page_limit must be within 1..{MAX_DOCUMENTED_KLINE_LIMIT}")
        self.historical_page_limit = historical_page_limit

    # -- transporte -------------------------------------------------------- #
    def _throttle(self) -> None:
        if self.min_interval_ms <= 0:
            return
        elapsed = self._now_ms() - self._last_request_ms
        wait_ms = self.min_interval_ms - elapsed
        if wait_ms > 0:
            self._sleep(wait_ms / 1000)

    def _build_url(self, path: str, params: dict) -> str:
        query = urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
        return self._base + path + (("?" + query) if query else "")

    def request(self, path: str, params: dict, endpoint: str) -> PublicResponse:
        url = self._build_url(path, params)
        validate_public_url(self._base, url)
        headers = {"User-Agent": self._user_agent, "Accept-Encoding": "identity"}
        if contains_forbidden_header(headers):  # invariante de construcción
            raise ForbiddenRequestError("client attempted to send a credential header")
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            self._throttle()
            self._last_request_ms = self._now_ms()
            req = urllib.request.Request(url, headers=headers, method="GET")
            try:
                with self._opener(req, timeout=self.timeout_s) as resp:
                    status = int(getattr(resp, "status", None) or resp.getcode())
                    final_url = resp.geturl() if hasattr(resp, "geturl") else url
                    validate_public_url(self._base, final_url)
                    body = resp.read(self.max_response_bytes + 1)
                    receipt = self._now_ms()
                    if len(body) > self.max_response_bytes:
                        raise IncoherentPayloadError(f"response exceeds max_response_bytes: {endpoint}")
                    lowered = _lower_headers(getattr(resp, "headers", None))
                    declared = lowered.get("content-length")
                    if declared is not None and declared.isdigit() and int(declared) != len(body):
                        raise IncoherentPayloadError(f"truncated response: {endpoint}")
                    if not 200 <= status < 300:
                        raise urllib.error.HTTPError(final_url, status, "non-success", None, None)
                    return PublicResponse(
                        endpoint=endpoint, method="GET", path=path, params=dict(params),
                        url=final_url, status=status, body=body,
                        rate_weight_headers=_weight_headers(lowered),
                        receipt_time_ms=receipt, attempts=attempt)
            except urllib.error.HTTPError as exc:
                code = int(exc.code)
                lowered = _lower_headers(getattr(exc, "headers", None))
                try:
                    exc.close()
                except Exception:
                    pass
                if code == 418:
                    raise RateLimitBanError(f"HTTP 418 IP-ban signal on {endpoint}; stopping") from None
                if code == 429:
                    last_error = RateLimitedError(f"HTTP 429 on {endpoint}")
                    if attempt >= self.max_retries:
                        raise last_error from None
                    retry_after = _retry_after_seconds(lowered)
                    self._sleep(min(retry_after if retry_after is not None else _backoff(attempt),
                                    RETRY_AFTER_CAP_S))
                    continue
                if 500 <= code < 600:
                    last_error = ServerError(f"HTTP {code} on {endpoint}")
                    if attempt >= self.max_retries:
                        raise last_error from None
                    self._sleep(_backoff(attempt))
                    continue
                raise PublicRequestError(f"HTTP {code} on {endpoint} (fail-closed)") from None
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as exc:
                last_error = exc
                if attempt >= self.max_retries:
                    raise PublicRequestError(f"network error on {endpoint}: {exc}") from None
                self._sleep(_backoff(attempt))
        raise PublicRequestError(f"request failed after {self.max_retries} attempts: {endpoint}: {last_error}")

    # -- endpoints públicos ------------------------------------------------ #
    def get_server_time(self) -> PublicResponse:
        return self.request("/fapi/v1/time", {}, "server_time")

    def get_exchange_info(self) -> PublicResponse:
        return self.request("/fapi/v1/exchangeInfo", {}, "exchange_info")

    def get_klines(self, symbol: str, interval: str, start_time_ms: int,
                   end_time_ms: int, limit: int) -> PublicResponse:
        interval_to_ms(interval)
        if limit > MAX_BARS_PER_REQUEST:
            raise IncoherentPayloadError(f"limit {limit} exceeds max {MAX_BARS_PER_REQUEST} per symbol")
        params = {
            "symbol": symbol,
            "interval": interval,
            "startTime": int(start_time_ms),
            "endTime": int(end_time_ms),
            "limit": int(limit),
        }
        return self.request("/fapi/v1/klines", params, "klines_1m")

    def get_historical_klines(self, symbol: str, interval: str, start_time_ms: int,
                              end_time_ms: int, limit: int) -> tuple[PublicResponse, list]:
        """Obtiene una página histórica pública sin ordenar, recortar ni deduplicar.

        `end_time_ms` es inclusivo para la petición Binance. La capa histórica
        convierte su contrato local exclusivo antes de invocar este método.
        """
        step = interval_to_ms(interval)
        if self.allowed_symbols and symbol not in self.allowed_symbols:
            raise SymbolNotSupportedError(f"symbol not authorized by B2 history config: {symbol!r}")
        for name, value in (("start_time_ms", start_time_ms),
                            ("end_time_ms", end_time_ms), ("limit", limit)):
            if not isinstance(value, int) or isinstance(value, bool):
                raise IncoherentPayloadError(f"{name} must be an integer")
        if start_time_ms < 0 or end_time_ms < start_time_ms:
            raise IncoherentPayloadError("historical kline request has an invalid time range")
        if start_time_ms % step != 0:
            raise IncoherentPayloadError("historical start_time_ms is not interval-aligned")
        if not 1 <= limit <= self.historical_page_limit:
            raise IncoherentPayloadError(
                f"limit {limit} exceeds authorized history page_limit {self.historical_page_limit}")
        params = {
            "symbol": symbol,
            "interval": interval,
            "startTime": start_time_ms,
            "endTime": end_time_ms,
            "limit": limit,
        }
        response = self.request("/fapi/v1/klines", params, "historical_klines_1m")
        rows = parse_klines(response.body)
        if len(rows) > limit:
            raise IncoherentPayloadError(
                f"historical page returned {len(rows)} rows above requested limit {limit}")
        for index, row in enumerate(rows):
            if not isinstance(row, list) or len(row) < 7:
                raise IncoherentPayloadError(f"malformed historical kline row at index {index}")
            if (not isinstance(row[0], int) or isinstance(row[0], bool)
                    or not isinstance(row[6], int) or isinstance(row[6], bool)):
                raise IncoherentPayloadError(
                    f"non-integer historical kline timestamps at index {index}")
        return response, rows

    def _price_kline_page(self, *, path: str, endpoint: str, symbol_param: str,
                          value: str, interval: str, start_time_ms: int,
                          end_time_ms: int, limit: int) -> tuple[PublicResponse, list]:
        """Página histórica de mark/index klines (arrays de 12, openTime[0]/closeTime[6])."""
        step = interval_to_ms(interval)
        if self.allowed_symbols and value not in self.allowed_symbols:
            raise SymbolNotSupportedError(f"symbol/pair not authorized by B2 feeds config: {value!r}")
        for name, candidate in (("start_time_ms", start_time_ms),
                                ("end_time_ms", end_time_ms), ("limit", limit)):
            if not isinstance(candidate, int) or isinstance(candidate, bool):
                raise IncoherentPayloadError(f"{name} must be an integer")
        if start_time_ms < 0 or end_time_ms < start_time_ms:
            raise IncoherentPayloadError("price-kline request has an invalid time range")
        if start_time_ms % step != 0:
            raise IncoherentPayloadError("price-kline start_time_ms is not interval-aligned")
        if not 1 <= limit <= self.historical_page_limit:
            raise IncoherentPayloadError(
                f"limit {limit} exceeds authorized page_limit {self.historical_page_limit}")
        params = {symbol_param: value, "interval": interval,
                  "startTime": start_time_ms, "endTime": end_time_ms, "limit": limit}
        response = self.request(path, params, endpoint)
        rows = parse_klines(response.body)
        if len(rows) > limit:
            raise IncoherentPayloadError(f"price-kline page returned {len(rows)} rows above limit {limit}")
        for index, row in enumerate(rows):
            if not isinstance(row, list) or len(row) < 7:
                raise IncoherentPayloadError(f"malformed price-kline row at index {index}")
            if (not isinstance(row[0], int) or isinstance(row[0], bool)
                    or not isinstance(row[6], int) or isinstance(row[6], bool)):
                raise IncoherentPayloadError(f"non-integer price-kline timestamps at index {index}")
        return response, rows

    def get_mark_price_klines(self, symbol: str, interval: str, start_time_ms: int,
                              end_time_ms: int, limit: int) -> tuple[PublicResponse, list]:
        return self._price_kline_page(
            path="/fapi/v1/markPriceKlines", endpoint="mark_price_klines", symbol_param="symbol",
            value=symbol, interval=interval, start_time_ms=start_time_ms,
            end_time_ms=end_time_ms, limit=limit)

    def get_index_price_klines(self, pair: str, interval: str, start_time_ms: int,
                               end_time_ms: int, limit: int) -> tuple[PublicResponse, list]:
        return self._price_kline_page(
            path="/fapi/v1/indexPriceKlines", endpoint="index_price_klines", symbol_param="pair",
            value=pair, interval=interval, start_time_ms=start_time_ms,
            end_time_ms=end_time_ms, limit=limit)

    def get_funding_rate_page(self, symbol: str, start_time_ms: int,
                              end_time_ms: int, limit: int) -> tuple[PublicResponse, list]:
        if self.allowed_symbols and symbol not in self.allowed_symbols:
            raise SymbolNotSupportedError(f"symbol not authorized by B2 feeds config: {symbol!r}")
        for name, candidate in (("start_time_ms", start_time_ms),
                                ("end_time_ms", end_time_ms), ("limit", limit)):
            if not isinstance(candidate, int) or isinstance(candidate, bool):
                raise IncoherentPayloadError(f"{name} must be an integer")
        if start_time_ms < 0 or end_time_ms < start_time_ms or not 1 <= limit <= 1000:
            raise IncoherentPayloadError("funding request parameters invalid")
        params = {"symbol": symbol, "startTime": start_time_ms,
                  "endTime": end_time_ms, "limit": limit}
        response = self.request("/fapi/v1/fundingRate", params, "funding_rate")
        rows = _load_json(response.body)
        if not isinstance(rows, list):
            raise IncoherentPayloadError("funding payload must be a JSON array")
        if len(rows) > limit:
            raise IncoherentPayloadError(
                f"funding page returned {len(rows)} rows above limit {limit}")
        return response, rows

    def get_book_ticker(self, symbol: str) -> PublicResponse:
        if self.allowed_symbols and symbol not in self.allowed_symbols:
            raise SymbolNotSupportedError(f"symbol not authorized by B2 feeds config: {symbol!r}")
        return self.request("/fapi/v1/ticker/bookTicker", {"symbol": symbol}, "book_ticker")

    def get_premium_index(self, symbol: str) -> PublicResponse:
        if self.allowed_symbols and symbol not in self.allowed_symbols:
            raise SymbolNotSupportedError(f"symbol not authorized by B2 feeds config: {symbol!r}")
        return self.request("/fapi/v1/premiumIndex", {"symbol": symbol}, "premium_index")

    def get_closed_klines(self, symbol: str, interval: str, limit: int,
                          server_time_ms: int) -> tuple[PublicResponse, list[dict]]:
        start, end, _, _ = closed_kline_window(server_time_ms, interval, limit)
        response = self.get_klines(symbol, interval, start, end, limit)
        bars = validate_closed_klines(parse_klines(response.body), interval=interval,
                                      limit=limit, server_time_ms=server_time_ms)
        return response, bars


def _backoff(attempt: int) -> int:
    return min(2 ** (attempt - 1), 30)


# --------------------------------------------------------------------------- #
# Autoridad de ventana y validación de barras (server time, no reloj local)
# --------------------------------------------------------------------------- #
def parse_server_time_ms(body: bytes) -> int:
    payload = _load_json(body)
    if not isinstance(payload, dict) or "serverTime" not in payload:
        raise IncoherentPayloadError("server time payload missing serverTime")
    server_time = payload["serverTime"]
    if not isinstance(server_time, int) or isinstance(server_time, bool) or server_time <= 0:
        raise IncoherentPayloadError("serverTime must be a positive integer (ms)")
    return server_time


def closed_kline_window(server_time_ms: int, interval: str, n: int) -> tuple[int, int, int, int]:
    """Deriva [start, end] para las `n` últimas barras CERRADAS según server time.

    Excluye la barra en curso: `end = current_open_start - 1`.
    """
    if not isinstance(server_time_ms, int) or isinstance(server_time_ms, bool) or server_time_ms <= 0:
        raise IncoherentPayloadError("server_time_ms must be a positive integer (ms)")
    if not 1 <= n <= MAX_BARS_PER_REQUEST:
        raise IncoherentPayloadError(f"bars per symbol must be within 1..{MAX_BARS_PER_REQUEST}")
    step = interval_to_ms(interval)
    current_open_start = (server_time_ms // step) * step
    last_closed_open = current_open_start - step
    first_closed_open = last_closed_open - (n - 1) * step
    if first_closed_open < 0:
        raise IncoherentPayloadError("server_time_ms too small to derive a closed window")
    return first_closed_open, current_open_start - 1, first_closed_open, last_closed_open


def parse_klines(body) -> list:
    rows = body if isinstance(body, list) else _load_json(body)
    if not isinstance(rows, list):
        raise IncoherentPayloadError("klines payload must be a JSON array")
    return rows


def validate_closed_klines(rows: list, *, interval: str, limit: int, server_time_ms: int) -> list[dict]:
    """Fail-closed: exactamente `limit` barras cerradas, ascendentes, alineadas."""
    step = interval_to_ms(interval)
    if limit > MAX_BARS_PER_REQUEST:
        raise IncoherentPayloadError(f"limit {limit} exceeds max {MAX_BARS_PER_REQUEST}")
    if not isinstance(rows, list):
        raise IncoherentPayloadError("klines payload must be a JSON array")
    if len(rows) != limit:
        raise IncoherentPayloadError(f"expected exactly {limit} closed bars, got {len(rows)}")
    first_open, _, _, last_open = closed_kline_window(server_time_ms, interval, limit)
    bars: list[dict] = []
    previous_open = None
    for index, row in enumerate(rows):
        if not isinstance(row, list) or len(row) < 7:
            raise IncoherentPayloadError(f"malformed kline row at index {index}")
        try:
            open_time = int(row[0])
            close_time = int(row[6])
        except (TypeError, ValueError):
            raise IncoherentPayloadError(f"non-integer kline timestamps at index {index}") from None
        for ohlcv_index in (1, 2, 3, 4, 5):
            try:
                float(row[ohlcv_index])
            except (TypeError, ValueError):
                raise IncoherentPayloadError(f"non-numeric OHLCV at index {index}") from None
        expected_open = first_open + index * step
        if open_time != expected_open:
            raise IncoherentPayloadError(f"unexpected open time at index {index}: {open_time} != {expected_open}")
        if open_time % step != 0:
            raise IncoherentPayloadError(f"open time not aligned to interval at index {index}")
        if close_time != open_time + step - 1:
            raise IncoherentPayloadError(f"close time inconsistent with interval at index {index}")
        if close_time >= server_time_ms:
            raise IncoherentPayloadError(f"bar at index {index} is not closed at server time")
        if previous_open is not None and open_time <= previous_open:
            raise IncoherentPayloadError(f"klines not strictly ascending at index {index}")
        previous_open = open_time
        bars.append({"open_time": open_time, "close_time": close_time})
    if bars[-1]["open_time"] != last_open:
        raise IncoherentPayloadError("last bar is not the last closed bar of the window")
    return bars


def assert_symbols_supported(exchange_info, symbols) -> None:
    """Valida contra exchangeInfo oficial: TRADING, PERPETUAL, USDT-margined y
    sin símbolos duplicados/ambiguos (no se deduplica: un símbolo repetido falla)."""
    if not isinstance(exchange_info, dict) or not isinstance(exchange_info.get("symbols"), list):
        raise IncoherentPayloadError("exchangeInfo payload missing symbols array")
    entries = [entry for entry in exchange_info["symbols"] if isinstance(entry, dict)]
    for symbol in symbols:
        matching = [entry for entry in entries if entry.get("symbol") == symbol]
        if not matching:
            raise SymbolNotSupportedError(f"{symbol} not present in exchangeInfo")
        if len(matching) > 1:
            raise SymbolNotSupportedError(
                f"{symbol} appears {len(matching)} times in exchangeInfo (ambiguous/duplicate)")
        entry = matching[0]
        if entry.get("status") != "TRADING":
            raise SymbolNotSupportedError(f"{symbol} status is not TRADING: {entry.get('status')!r}")
        if entry.get("contractType") != "PERPETUAL":
            raise SymbolNotSupportedError(f"{symbol} contractType is not PERPETUAL")
        if entry.get("quoteAsset") != "USDT":
            raise SymbolNotSupportedError(f"{symbol} quoteAsset is not USDT")
        if entry.get("marginAsset") != "USDT":
            raise SymbolNotSupportedError(f"{symbol} marginAsset is not USDT")
        if not symbol.endswith("USDT") or entry.get("baseAsset") != symbol[:-4]:
            raise SymbolNotSupportedError(f"{symbol} baseAsset does not match the ratified instrument")


def _load_json(body: bytes):
    import json
    try:
        return json.loads(body.decode("utf-8") if isinstance(body, (bytes, bytearray)) else body)
    except (ValueError, UnicodeDecodeError) as exc:
        raise IncoherentPayloadError(f"invalid JSON payload: {exc}") from None
