"""Adapter Binance USD-M (venue primario condicionado por D-21).

Fuentes oficiales exclusivamente:
- Archivos históricos: https://data.binance.vision (klines mensuales + CHECKSUM).
- REST público read-only: https://fapi.binance.com (klines de borde, fundingRate,
  exchangeInfo, bookTicker, aggTrades). Sin autenticación, sin endpoints privados.
- Página oficial de tarifas (HTML snapshot como evidencia documental).
"""
from __future__ import annotations

import csv
import io
import json
import zipfile

from ..canonical import sha256_bytes
from ..httpclient import ReadOnlyHttpClient
from ..timeutil import interval_ms, month_range_utc

ADAPTER_VERSION = "binance_usdm/1.0.0"
VENUE = "binance_usdm"

ARCHIVE_BASE = "https://data.binance.vision/data/futures/um/monthly/klines"
REST_BASE = "https://fapi.binance.com"
FEE_PAGE_URL = "https://www.binance.com/en/support/faq/detail/360033544231"

KLINE_COLUMNS = ("open_time", "open", "high", "low", "close", "volume", "close_time",
                 "quote_volume", "count", "taker_buy_volume", "taker_buy_quote_volume", "ignore")


class ChecksumMismatchError(RuntimeError):
    pass


def monthly_kline_url(symbol: str, interval: str, month: str) -> str:
    return f"{ARCHIVE_BASE}/{symbol}/{interval}/{symbol}-{interval}-{month}.zip"


def parse_checksum_file(body: bytes) -> str:
    token = body.decode("ascii", errors="strict").strip().split()[0].lower()
    if len(token) != 64 or any(c not in "0123456789abcdef" for c in token):
        raise ValueError("invalid CHECKSUM payload")
    return token


def parse_kline_zip(payload: bytes) -> list[list[str]]:
    """Extrae filas CSV nativas del zip mensual; tolera presencia/ausencia de header."""
    with zipfile.ZipFile(io.BytesIO(payload)) as zf:
        names = zf.namelist()
        if len(names) != 1:
            raise ValueError(f"unexpected zip members: {names}")
        text = zf.read(names[0]).decode("ascii")
    rows = [r for r in csv.reader(io.StringIO(text)) if r]
    if rows and not rows[0][0].strip().isdigit():
        rows = rows[1:]  # header presente en archivos recientes
    for r in rows:
        if len(r) < 11:
            raise ValueError(f"kline row with {len(r)} columns")
    return rows


def parse_rest_klines(body: bytes) -> list[list[str]]:
    data = json.loads(body)
    if not isinstance(data, list):
        raise ValueError(f"unexpected klines payload: {type(data)}")
    return [[str(x) for x in row] for row in data]


class BinanceUsdmAdapter:
    def __init__(self, http: ReadOnlyHttpClient):
        self.http = http

    # ---- klines: archivo mensual oficial con CHECKSUM verificado ----
    def fetch_monthly_klines(self, symbol: str, interval: str, month: str):
        url = monthly_kline_url(symbol, interval, month)
        resp = self.http.get(url)
        checksum = parse_checksum_file(self.http.get(url + ".CHECKSUM").body)
        actual = sha256_bytes(resp.body)
        if actual != checksum:
            raise ChecksumMismatchError(f"{url}: official CHECKSUM {checksum} != {actual}")
        rows = parse_kline_zip(resp.body)
        return resp, rows, checksum

    def months_for_range(self, start_ms: int, end_ms: int) -> list[str]:
        return month_range_utc(start_ms, end_ms)

    # ---- klines: REST para bordes (paginado, limit oficial 1500) ----
    def fetch_rest_klines(self, symbol: str, interval: str, start_ms: int, end_ms: int):
        pages = []
        cursor = start_ms
        step = interval_ms(interval)
        while cursor < end_ms:
            url = (f"{REST_BASE}/fapi/v1/klines?symbol={symbol}&interval={interval}"
                   f"&startTime={cursor}&endTime={end_ms - 1}&limit=1500")
            resp = self.http.get(url)
            rows = parse_rest_klines(resp.body)
            pages.append((resp, rows))
            if not rows:
                break
            last_open = int(rows[-1][0])
            next_cursor = last_open + step
            if next_cursor <= cursor:
                raise RuntimeError("pagination did not advance")
            cursor = next_cursor
            if len(rows) < 1500:
                break
        return pages

    # ---- funding settlements (histórico completo paginado, limit oficial 1000) ----
    def fetch_funding_history(self, symbol: str, start_ms: int, end_ms: int):
        pages = []
        cursor = start_ms
        while cursor < end_ms:
            url = (f"{REST_BASE}/fapi/v1/fundingRate?symbol={symbol}"
                   f"&startTime={cursor}&endTime={end_ms - 1}&limit=1000")
            resp = self.http.get(url)
            data = json.loads(resp.body)
            if not isinstance(data, list):
                raise ValueError("unexpected fundingRate payload")
            pages.append((resp, data))
            if not data:
                break
            last_time = int(data[-1]["fundingTime"])
            if last_time + 1 <= cursor:
                raise RuntimeError("funding pagination did not advance")
            cursor = last_time + 1
            if len(data) < 1000:
                break
        return pages

    # ---- specs / listing ----
    def fetch_exchange_info(self):
        resp = self.http.get(f"{REST_BASE}/fapi/v1/exchangeInfo")
        return resp, json.loads(resp.body)

    # ---- muestra L1 / trades (pública, limitada, política reproducible) ----
    def fetch_book_ticker(self, symbol: str):
        resp = self.http.get(f"{REST_BASE}/fapi/v1/ticker/bookTicker?symbol={symbol}")
        return resp, json.loads(resp.body)

    def fetch_agg_trades(self, symbol: str, limit: int):
        resp = self.http.get(f"{REST_BASE}/fapi/v1/aggTrades?symbol={symbol}&limit={int(limit)}")
        return resp, json.loads(resp.body)

    # ---- tarifas: evidencia documental oficial (HTML) ----
    def fetch_fee_page(self):
        return self.http.get(FEE_PAGE_URL)

    # ---- listing probe: primer mes con archivo oficial (inferencia declarada) ----
    def _month_exists(self, symbol: str, interval: str, month: str, evidence: list) -> bool:
        import urllib.error
        url = monthly_kline_url(symbol, interval, month) + ".CHECKSUM"
        try:
            resp = self.http.get(url)
            evidence.append({"month": month, "status": resp.status, "exists": True})
            return True
        except urllib.error.HTTPError as exc:
            evidence.append({"month": month, "status": exc.code, "exists": False})
            if exc.code != 404:
                raise
            return False

    def probe_first_monthly_archive(self, symbol: str, interval: str, candidate_months: list[str]):
        """Búsqueda binaria del primer mes archivado (existencia monótona una vez listado).
        La fecha hallada es INFERENCIA de disponibilidad de archivo, no listing oficial."""
        evidence: list[dict] = []
        if not candidate_months:
            return None, evidence
        if not self._month_exists(symbol, interval, candidate_months[-1], evidence):
            return None, evidence
        lo, hi = 0, len(candidate_months) - 1  # hi existe
        while lo < hi:
            mid = (lo + hi) // 2
            if self._month_exists(symbol, interval, candidate_months[mid], evidence):
                hi = mid
            else:
                lo = mid + 1
        return candidate_months[hi], evidence
