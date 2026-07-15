"""Adapter OKX (fallback D-21). Endpoints públicos read-only exclusivamente.

En G3, OKX materializa specs y una muestra determinista pequeña para verificar
el mapping de fallback. No se descarga histórico completo salvo fallback real,
que crearía un dataset lógico separado (jamás mezclado con Binance).
"""
from __future__ import annotations

import json

from ..httpclient import ReadOnlyHttpClient

ADAPTER_VERSION = "okx_swap/1.0.0"
VENUE = "okx_swap"
REST_BASE = "https://www.okx.com"

SYMBOL_MAPPING = {"BTCUSDT": "BTC-USDT-SWAP", "ETHUSDT": "ETH-USDT-SWAP"}
BAR_MAPPING = {"4h": "4H", "1d": "1Dutc"}  # 1Dutc: día UTC, coherente con contrato


def _check_okx_envelope(data: dict) -> list:
    if not isinstance(data, dict) or data.get("code") != "0":
        raise ValueError(f"okx error envelope: {data.get('code')} {data.get('msg')}")
    return data["data"]


class OkxSwapAdapter:
    def __init__(self, http: ReadOnlyHttpClient):
        self.http = http

    def fetch_instruments(self, inst_id: str | None = None):
        url = f"{REST_BASE}/api/v5/public/instruments?instType=SWAP"
        if inst_id:
            url += f"&instId={inst_id}"
        resp = self.http.get(url)
        return resp, _check_okx_envelope(json.loads(resp.body))

    def fetch_candles_sample(self, inst_id: str, bar: str, limit: int = 100):
        url = f"{REST_BASE}/api/v5/market/candles?instId={inst_id}&bar={bar}&limit={int(limit)}"
        resp = self.http.get(url)
        return resp, _check_okx_envelope(json.loads(resp.body))

    def fetch_funding_history_sample(self, inst_id: str, limit: int = 100):
        url = f"{REST_BASE}/api/v5/public/funding-rate-history?instId={inst_id}&limit={int(limit)}"
        resp = self.http.get(url)
        return resp, _check_okx_envelope(json.loads(resp.body))
