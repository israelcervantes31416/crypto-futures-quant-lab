"""Cliente REST público mainnet, incapaz de firmar o adjuntar credenciales."""
from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from . import config as cfg


class PublicRestError(RuntimeError):
    pass


class PublicRestClient:
    base_url = cfg.MAINNET_PUBLIC_REST

    def __init__(self, *, timeout_seconds: float = 10.0, transport=None) -> None:
        self.timeout_seconds = float(timeout_seconds)
        self.transport = transport

    def _get(self, path: str, params: dict | None = None):
        query = urlencode(params or {})
        url = self.base_url + path + ("?" + query if query else "")
        cfg.assert_endpoint(url, authenticated=False)
        if self.transport is not None:
            return self.transport("GET", url, {}, None, self.timeout_seconds)
        request = Request(url, method="GET", headers={"User-Agent": "b8-shadow/1.0"})
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                return json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
            raise PublicRestError(f"public REST request failed: {type(exc).__name__}") from None

    def server_time(self) -> int:
        return int(self._get("/fapi/v1/time")["serverTime"])

    def exchange_info(self) -> dict:
        return self._get("/fapi/v1/exchangeInfo")

    def klines(self, symbol: str, *, interval: str = "1m", start_time: int,
               end_time: int, limit: int = 1000) -> list:
        if symbol not in {"BTCUSDT", "ETHUSDT"} or interval != "1m":
            raise PublicRestError("unapproved public kline request")
        if limit < 1 or limit > 1000:
            raise PublicRestError("public kline limit outside frozen range")
        return self._get("/fapi/v1/klines", {
            "symbol": symbol, "interval": interval, "startTime": int(start_time),
            "endTime": int(end_time), "limit": int(limit),
        })


PublicMainnetRest = PublicRestClient
