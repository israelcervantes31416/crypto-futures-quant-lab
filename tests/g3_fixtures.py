"""Constructores deterministas de fixtures sintéticos G3 (sin mercado real).

Cada caso del catálogo (docs/gates/g3/G3_FIXTURES_CATALOG.md) se genera aquí
de forma reproducible. Los valores son artificiales y redondos a propósito.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


import json
import zipfile
import io

from g3data.schemas import SCHEMA_VERSIONS, record_id
from g3data.timeutil import HOUR_MS, DAY_MS

T0 = 1_600_000_000_000 - (1_600_000_000_000 % (4 * HOUR_MS))  # alineado a 4h
ING = T0 + 400 * DAY_MS  # ingested_at sintético fijo


def bar(symbol: str, start: int, *, o="100", h="110", l="90", c="105",
        v="10", qv="1000", interval="4h", venue="binance_usdm",
        available_lag=120_000, snapshot="snap-test") -> dict:
    step = 4 * HOUR_MS if interval == "4h" else DAY_MS
    rec = {
        "venue": venue, "product_type": "perpetual_linear",
        "instrument_id": f"{venue}:{symbol}:perp", "symbol": symbol,
        "interval": interval, "interval_start": start, "interval_end": start + step,
        "event_time": start + step, "available_time": start + step + available_lag,
        "source_close_time": start + step - 1,
        "open": o, "high": h, "low": l, "close": c,
        "base_volume": v, "quote_volume": qv, "trade_count": 5,
        "source_snapshot_id": snapshot, "source_version": "fixture://bars",
        "ingested_at": ING, "schema_version": SCHEMA_VERSIONS["bars"],
    }
    rec["record_id"] = record_id("bars", venue, rec["instrument_id"], interval, start)
    return rec


def bars_series(symbol: str, n: int, *, start: int = T0, interval="4h", **kw) -> list[dict]:
    step = 4 * HOUR_MS if interval == "4h" else DAY_MS
    return [bar(symbol, start + i * step, interval=interval, **kw) for i in range(n)]


def funding(symbol: str, ftime: int, rate: str = "0.0001", *, venue="binance_usdm",
            snapshot="snap-test") -> dict:
    rec = {
        "venue": venue, "instrument_id": f"{venue}:{symbol}:perp", "symbol": symbol,
        "funding_time": ftime, "event_time": ftime, "available_time": ftime,
        "funding_rate": rate, "mark_price": None,
        "source_snapshot_id": snapshot, "source_version": "fixture://funding",
        "ingested_at": ING, "schema_version": SCHEMA_VERSIONS["funding_settlement"],
    }
    rec["record_id"] = record_id("funding_settlement", venue, rec["instrument_id"], ftime)
    return rec


def funding_series(symbol: str, n: int, *, start: int = T0, interval_ms: int = 8 * HOUR_MS,
                   rate: str = "0.0001") -> list[dict]:
    return [funding(symbol, start + i * interval_ms, rate) for i in range(n)]


def funding_schedule_change(symbol: str, n8: int, n4: int) -> list[dict]:
    """Cambio histórico de schedule 8h→4h (caso 18)."""
    first = funding_series(symbol, n8, interval_ms=8 * HOUR_MS)
    pivot = first[-1]["funding_time"]
    second = [funding(symbol, pivot + (i + 1) * 4 * HOUR_MS) for i in range(n4)]
    return first + second


def l1_quote(event_time: int, *, bid="99.9", ask="100.1", symbol="BTCUSDT") -> dict:
    return {
        "symbol": symbol, "bidPrice": bid, "bidQty": "5",
        "askPrice": ask, "askQty": "7", "time": event_time,
    }


def spec(symbol: str, observed: int, *, tick="0.10", step="0.001", venue="binance_usdm",
         status="TRADING", min_notional="100", snapshot="snap-test") -> dict:
    rec = {
        "venue": venue, "instrument_id": f"{venue}:{symbol}:perp", "symbol": symbol,
        "event_time": observed, "observed_at": observed, "available_time": observed,
        "valid_from": observed, "valid_to": None, "status": status,
        "contract_type": "PERPETUAL", "quote_asset": "USDT", "margin_asset": "USDT",
        "tick_size": tick, "step_size": step, "min_qty": "0.001", "max_qty": "1000",
        "min_notional": min_notional, "price_precision": 2, "quantity_precision": 3,
        "onboard_date": T0, "filters_native": {"PRICE_FILTER": {"tickSize": tick}},
        "source_snapshot_id": snapshot, "source_version": "fixture://specs",
        "ingested_at": ING, "schema_version": SCHEMA_VERSIONS["instrument_specs"],
    }
    rec["record_id"] = record_id("instrument_specs", venue, rec["instrument_id"], observed)
    return rec


# ---- payloads nativos sintéticos para el adapter Binance (mock HTTP) ----

def native_kline_row(open_time: int, *, o="100", h="110", l="90", c="105", v="10",
                     interval_ms_: int = 4 * HOUR_MS) -> list[str]:
    return [str(open_time), o, h, l, c, v, str(open_time + interval_ms_ - 1),
            "1000", "5", "6", "600", "0"]


def monthly_zip_payload(symbol: str, interval: str, rows: list[list[str]]) -> bytes:
    """Zip determinista byte a byte (timestamp fijo): como los archivos oficiales,
    los mismos datos producen exactamente los mismos bytes en cualquier corrida."""
    csv_text = "\n".join(",".join(r) for r in rows) + "\n"
    buf = io.BytesIO()
    info = zipfile.ZipInfo(f"{symbol}-{interval}-fixture.csv", date_time=(2020, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(info, csv_text)
    return buf.getvalue()


def exchange_info_payload(symbols: list[str], onboard: int = T0) -> bytes:
    return json.dumps({
        "symbols": [{
            "symbol": s, "status": "TRADING", "contractType": "PERPETUAL",
            "quoteAsset": "USDT", "marginAsset": "USDT",
            "pricePrecision": 2, "quantityPrecision": 3, "onboardDate": onboard,
            "filters": [
                {"filterType": "PRICE_FILTER", "tickSize": "0.10"},
                {"filterType": "LOT_SIZE", "stepSize": "0.001", "minQty": "0.001", "maxQty": "1000"},
                {"filterType": "MIN_NOTIONAL", "notional": "100"},
            ],
        } for s in symbols]
    }).encode("ascii")
