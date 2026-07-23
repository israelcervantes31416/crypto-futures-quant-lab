"""REST público mainnet para el bot B13 (sin credenciales, allowlist B8).

Extiende el alcance del cliente B8 a los símbolos del pool congelado y a los
intervalos 15m/1d, más funding liquidado y premium index. Incapaz de firmar.
"""
from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from b8realtime import config as b8cfg

M15_MS = 900_000
DAY_MS = 86_400_000
ALLOWED_INTERVALS = {"15m": M15_MS, "1d": DAY_MS}


class PublicRestError(RuntimeError):
    pass


class B13PublicRest:
    base_url = b8cfg.MAINNET_PUBLIC_REST

    def __init__(self, allowed_symbols, *, timeout_seconds: float = 10.0,
                 transport=None) -> None:
        self.allowed_symbols = frozenset(allowed_symbols)
        self.timeout_seconds = float(timeout_seconds)
        self.transport = transport
        self.request_count = 0

    def _get(self, path: str, params: dict | None = None):
        query = urlencode(params or {})
        url = self.base_url + path + ("?" + query if query else "")
        b8cfg.assert_endpoint(url, authenticated=False)
        self.request_count += 1
        if self.transport is not None:
            return self.transport("GET", url, {}, None, self.timeout_seconds)
        request = Request(url, method="GET", headers={"User-Agent": "b13-shadow/1.0"})
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                return json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
            raise PublicRestError(f"public REST failed: {type(exc).__name__}") from None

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
