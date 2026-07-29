"""REST público mainnet para el bot B13 (sin credenciales, allowlist B8).

Extiende el alcance del cliente B8 a los símbolos del pool congelado y a los
intervalos 15m/1d, más funding liquidado y premium index. Incapaz de firmar.

Disciplina de red: clasificación transitorio/permanente, backoff exponencial
con jitter (cap 30 s), respeto de Retry-After, 418 detiene la interacción
(fail-closed), circuit breaker por fallos consecutivos y pacing mínimo entre
peticiones para no saturar el exchange. Sin busy-loops.
"""
from __future__ import annotations

import json
import random
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from b8realtime import config as b8cfg

M15_MS = 900_000
DAY_MS = 86_400_000
ALLOWED_INTERVALS = {"15m": M15_MS, "1d": DAY_MS}
MAX_BACKOFF_SECONDS = 30.0
TRANSIENT_MAX_ATTEMPTS = 5
CIRCUIT_BREAKER_THRESHOLD = 8


class PublicRestError(RuntimeError):
    pass


class RestBannedError(PublicRestError):
    """HTTP 418: el exchange exige detener la interacción. Fail-closed."""


class RestCircuitOpenError(PublicRestError):
    """Demasiados fallos consecutivos: se corta la interacción REST."""


class B13PublicRest:
    base_url = b8cfg.MAINNET_PUBLIC_REST

    def __init__(self, allowed_symbols, *, timeout_seconds: float = 10.0,
                 transport=None, sleep=None, min_interval_seconds: float = 0.12,
                 jitter_source=None) -> None:
        self.allowed_symbols = frozenset(allowed_symbols)
        self.timeout_seconds = float(timeout_seconds)
        self.transport = transport
        self.sleep = sleep or time.sleep
        self.min_interval_seconds = float(min_interval_seconds)
        self.jitter_source = jitter_source or random.SystemRandom().uniform
        self.request_count = 0
        self.consecutive_failures = 0
        self.banned = False
        self._last_request_monotonic = 0.0

    def _backoff(self, attempt: int) -> float:
        base = min(MAX_BACKOFF_SECONDS, 0.5 * (2 ** attempt))
        return max(0.05, base * (1.0 + self.jitter_source(-0.2, 0.2)))

    def _pace(self) -> None:
        now = time.monotonic()
        wait = self.min_interval_seconds - (now - self._last_request_monotonic)
        if wait > 0:
            self.sleep(wait)
        self._last_request_monotonic = time.monotonic()

    def _raw_get(self, url: str):
        if self.transport is not None:
            return self.transport("GET", url, {}, None, self.timeout_seconds)
        request = Request(url, method="GET", headers={"User-Agent": "b13-shadow/1.0"})
        with urlopen(request, timeout=self.timeout_seconds) as response:
            return json.loads(response.read().decode("utf-8"))

    def _get(self, path: str, params: dict | None = None):
        if self.banned:
            raise RestBannedError("interacción detenida por 418 previo")
        if self.consecutive_failures >= CIRCUIT_BREAKER_THRESHOLD:
            raise RestCircuitOpenError(
                f"{self.consecutive_failures} fallos REST consecutivos")
        query = urlencode(params or {})
        url = self.base_url + path + ("?" + query if query else "")
        b8cfg.assert_endpoint(url, authenticated=False)
        last_error = "UNKNOWN"
        for attempt in range(TRANSIENT_MAX_ATTEMPTS):
            self._pace()
            self.request_count += 1
            try:
                result = self._raw_get(url)
                self.consecutive_failures = 0
                return result
            except HTTPError as exc:
                if exc.code == 418:
                    self.banned = True
                    self.consecutive_failures += 1
                    raise RestBannedError("HTTP 418: IP ban del exchange") from None
                if exc.code == 429:
                    retry_after = exc.headers.get("Retry-After") if exc.headers else None
                    try:
                        delay = min(MAX_BACKOFF_SECONDS, float(retry_after))
                    except (TypeError, ValueError):
                        delay = self._backoff(attempt)
                    last_error = "HTTP_429"
                    self.consecutive_failures += 1
                    self.sleep(delay)
                    continue
                if 500 <= exc.code < 600:
                    last_error = f"HTTP_{exc.code}"
                    self.consecutive_failures += 1
                    self.sleep(self._backoff(attempt))
                    continue
                # 4xx distinto de 429/418: permanente, no se reintenta
                self.consecutive_failures += 1
                raise PublicRestError(f"public REST HTTP {exc.code}") from None
            except (URLError, TimeoutError, OSError, ValueError) as exc:
                last_error = type(exc).__name__
                self.consecutive_failures += 1
                self.sleep(self._backoff(attempt))
                continue
        raise PublicRestError(f"public REST agotó reintentos: {last_error}")

    def server_time(self) -> int:
        return int(self._get("/fapi/v1/time")["serverTime"])

    def exchange_info(self) -> dict:
        return self._get("/fapi/v1/exchangeInfo")

    def klines(self, symbol: str, *, interval: str, start_time: int,
               end_time: int, limit: int = 1000) -> list:
        if symbol not in self.allowed_symbols:
            raise PublicRestError(f"symbol fuera del pool congelado: {symbol}")
        if interval not in ALLOWED_INTERVALS:
            raise PublicRestError(f"interval no permitido: {interval}")
        if limit < 1 or limit > 1000:
            raise PublicRestError("limit fuera de rango")
        return self._get("/fapi/v1/klines", {
            "symbol": symbol, "interval": interval, "startTime": int(start_time),
            "endTime": int(end_time), "limit": int(limit)})

    def klines_range(self, symbol: str, *, interval: str, start_time: int,
                     end_time: int) -> list:
        """Paginación secuencial completa de [start_time, end_time)."""
        step = ALLOWED_INTERVALS[interval]
        rows: list = []
        cursor = int(start_time)
        while cursor < end_time:
            page = self.klines(symbol, interval=interval, start_time=cursor,
                               end_time=int(end_time) - 1, limit=1000)
            if not page:
                break
            rows.extend(page)
            last_open = int(page[-1][0])
            nxt = last_open + step
            if nxt <= cursor:
                raise PublicRestError("paginación sin avance")
            cursor = nxt
            if len(page) < 1000:
                break
        return [r for r in rows if int(r[0]) < end_time]

    def funding_rate(self, symbol: str, *, start_time: int, end_time: int,
                     limit: int = 100) -> list:
        if symbol not in self.allowed_symbols:
            raise PublicRestError(f"symbol fuera del pool congelado: {symbol}")
        return self._get("/fapi/v1/fundingRate", {
            "symbol": symbol, "startTime": int(start_time),
            "endTime": int(end_time), "limit": int(limit)})

    def premium_index(self, symbol: str) -> dict:
        if symbol not in self.allowed_symbols:
            raise PublicRestError(f"symbol fuera del pool congelado: {symbol}")
        return self._get("/fapi/v1/premiumIndex", {"symbol": symbol})
