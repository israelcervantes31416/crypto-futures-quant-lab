"""B2.3a: cinco feeds REST públicos, reanudables y fail-closed.

Este módulo no contiene señales, features, backtests ni ejecución. Toda la
continuidad 1m de mark/index delega en :mod:`b2data.history`; la persistencia
usa las mismas primitivas atómicas y de integridad de B2.2.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from . import artifacts
from . import binance_usdm_public as pub
from . import history as hist

CONFIG_REL = "configs/track_b/b2_public_feeds_v1.0.json"
SCHEMA_REL = "schemas/track_b_b2_public_feeds.schema.json"
SERIES_FEEDS = ("mark_price_klines", "index_price_klines", "funding_rate")
SNAPSHOT_FEEDS = ("book_ticker", "premium_index")
KLINE_FEEDS = ("mark_price_klines", "index_price_klines")

_ENDPOINTS = {
    "mark_price_klines": ("mark_price_klines", "/fapi/v1/markPriceKlines"),
    "index_price_klines": ("index_price_klines", "/fapi/v1/indexPriceKlines"),
    "funding_rate": ("funding_rate", "/fapi/v1/fundingRate"),
    "book_ticker": ("book_ticker", "/fapi/v1/ticker/bookTicker"),
    "premium_index": ("premium_index", "/fapi/v1/premiumIndex"),
}


class PublicFeedsError(RuntimeError):
    """Payload, paginación o cierre B2.3a incompatible con el contrato."""


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def load_config_and_schema(root: Path | None = None) -> tuple[dict, dict]:
    root = root or repo_root()
    config = json.loads((root / CONFIG_REL).read_text(encoding="utf-8"))
    schema = json.loads((root / SCHEMA_REL).read_text(encoding="utf-8"))
    errors = artifacts.validate_json_schema(config, schema)
    if errors:
        raise PublicFeedsError("B2 public feeds config fails schema:\n- " + "\n- ".join(errors))
    return config, schema


def utc_text_to_ms(value: str) -> int:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        raise PublicFeedsError(f"invalid UTC timestamp: {value!r}") from None
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise PublicFeedsError(f"timestamp is not UTC: {value!r}")
    return int(parsed.timestamp() * 1000)


def windows_from_config(config: dict) -> tuple[hist.HistoryWindow, tuple[int, int]]:
    kline_window = hist.validate_window(
        utc_text_to_ms(config["klines_start_utc"]),
        utc_text_to_ms(config["klines_end_utc_exclusive"]),
        config["interval_ms"],
    )
    if hist.expected_count(kline_window) != config["expected_klines_per_symbol"]:
        raise PublicFeedsError("expected_klines_per_symbol disagrees with the kline window")
    funding_start = utc_text_to_ms(config["funding_start_utc"])
    funding_end = utc_text_to_ms(config["funding_end_utc_exclusive"])
    if funding_start < 0 or funding_start >= funding_end:
        raise PublicFeedsError("funding window is invalid")
    return kline_window, (funding_start, funding_end)


def _json_value(body: bytes, label: str):
    try:
        return json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise PublicFeedsError(f"invalid {label} JSON: {exc}") from None


def _finite_decimal(value, label: str, *, minimum: Decimal | None = None) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise PublicFeedsError(f"{label} must be a finite decimal")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise PublicFeedsError(f"{label} must be a finite decimal") from None
    if not result.is_finite() or (minimum is not None and result < minimum):
        raise PublicFeedsError(f"{label} must be a finite decimal >= {minimum}")
    return result


def _decimal_text(value: Decimal) -> str:
    result = format(value, "f")
    if "." in result:
        result = result.rstrip("0").rstrip(".")
    return result or "0"


def validate_funding_page(rows, *, symbol: str, start_ms: int, end_ms_exclusive: int,
                          previous_last_ms: int | None = None) -> list[dict]:
    if not isinstance(rows, list):
        raise PublicFeedsError("funding payload must be a JSON array")
    parsed = []
    prior = previous_last_ms
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise PublicFeedsError(f"malformed funding row at index {index}")
        if row.get("symbol") != symbol:
            raise PublicFeedsError(f"funding symbol mismatch at index {index}")
        timestamp = row.get("fundingTime")
        if not isinstance(timestamp, int) or isinstance(timestamp, bool):
            raise PublicFeedsError(f"fundingTime must be an integer at index {index}")
        if not start_ms <= timestamp < end_ms_exclusive:
            raise PublicFeedsError(f"fundingTime outside the fixed window at index {index}")
        _finite_decimal(row.get("fundingRate"), f"fundingRate[{index}]")
        if prior is not None:
            if timestamp == prior:
                raise PublicFeedsError(f"duplicate fundingTime at index {index}")
            if timestamp < prior:
                raise PublicFeedsError(f"funding rows not strictly ascending at index {index}")
        prior = timestamp
        parsed.append({"timestamp": timestamp})
    return parsed


def validate_book_ticker(payload, symbol: str) -> dict:
    if not isinstance(payload, dict) or payload.get("symbol") != symbol:
        raise PublicFeedsError("bookTicker payload/symbol is invalid")
    bid = _finite_decimal(payload.get("bidPrice"), "bidPrice", minimum=Decimal("0"))
    ask = _finite_decimal(payload.get("askPrice"), "askPrice", minimum=Decimal("0"))
    bid_qty = _finite_decimal(payload.get("bidQty"), "bidQty", minimum=Decimal("0"))
    ask_qty = _finite_decimal(payload.get("askQty"), "askQty", minimum=Decimal("0"))
    if bid <= 0 or ask <= 0 or ask < bid:
        raise PublicFeedsError("bookTicker requires positive prices and askPrice >= bidPrice")
    timestamp = payload.get("time")
    if not isinstance(timestamp, int) or isinstance(timestamp, bool) or timestamp <= 0:
        raise PublicFeedsError("bookTicker time must be a positive integer")
    spread = ask - bid
    midpoint = (ask + bid) / Decimal("2")
    return {
        "timestamp": timestamp,
        "bid_price": _decimal_text(bid),
        "ask_price": _decimal_text(ask),
        "bid_qty": _decimal_text(bid_qty),
        "ask_qty": _decimal_text(ask_qty),
        "spread_absolute": _decimal_text(spread),
        "spread_relative_to_mid": _decimal_text(spread / midpoint),
    }


def validate_premium_index(payload, symbol: str) -> dict:
    if not isinstance(payload, dict) or payload.get("symbol") != symbol:
        raise PublicFeedsError("premiumIndex payload/symbol is invalid")
    mark = _finite_decimal(payload.get("markPrice"), "markPrice", minimum=Decimal("0"))
    index = _finite_decimal(payload.get("indexPrice"), "indexPrice", minimum=Decimal("0"))
    if mark <= 0 or index <= 0:
        raise PublicFeedsError("premiumIndex markPrice/indexPrice must be positive")
    timestamp = payload.get("time")
    if not isinstance(timestamp, int) or isinstance(timestamp, bool) or timestamp <= 0:
        raise PublicFeedsError("premiumIndex time must be a positive integer")
    last_rate = payload.get("lastFundingRate")
    rate_text = None
    if last_rate not in (None, ""):
        rate_text = _decimal_text(_finite_decimal(last_rate, "lastFundingRate"))
    next_time = payload.get("nextFundingTime")
    if next_time is not None and (not isinstance(next_time, int)
                                  or isinstance(next_time, bool) or next_time < 0):
        raise PublicFeedsError("premiumIndex nextFundingTime must be a non-negative integer")
    return {
        "timestamp": timestamp,
        "mark_price": _decimal_text(mark),
        "index_price": _decimal_text(index),
        "last_funding_rate": rate_text,
        "next_funding_time": next_time,
    }


def _assert_provenance(metadata: dict, *, kind: str, feed: str,
                       symbol: str | None, sequence: int, path: str,
                       params: dict) -> None:
    endpoint = feed
    if feed in ("server_time", "exchange_info"):
        endpoint = feed
    if (metadata.get("kind") != kind or metadata.get("feed") != feed
            or metadata.get("symbol") != symbol or metadata.get("sequence") != sequence
            or metadata.get("endpoint") != endpoint or metadata.get("path") != path
            or metadata.get("params") != params):
        raise artifacts.ArtifactError(
            f"public feeds request provenance mismatch for {feed}/{symbol or '-'}")


def _empty_verified(config: dict) -> dict:
    return {
        "server_time_ms": None,
        "exchange_info": None,
        "series": {
            feed: {symbol: {"pages": [], "records": []} for symbol in config["symbols"]}
            for feed in SERIES_FEEDS
        },
        "snapshots": {
            feed: {symbol: None for symbol in config["symbols"]}
            for feed in SNAPSHOT_FEEDS
        },
    }


def verify_progress(config: dict, store: artifacts.PublicFeedsDatasetStore,
                    progress: dict, kline_window: hist.HistoryWindow,
                    funding_window: tuple[int, int]) -> dict:
    """Recalcula la verdad desde raw; no confía en conteos declarados."""
    raw = store.verified_raw(progress)
    store.assert_exact_registered_raw(progress)
    verified = _empty_verified(config)
    controls = progress["controls"]
    if "server_time" in controls:
        metadata = controls["server_time"]
        _assert_provenance(metadata, kind="control", feed="server_time", symbol=None,
                           sequence=1, path="/fapi/v1/time", params={})
        server_time = pub.parse_server_time_ms(raw[metadata["relative_path"]])
        if (metadata["server_time_ms"] != server_time
                or metadata["record_count"] != 1
                or metadata["first_timestamp"] != server_time
                or metadata["last_timestamp"] != server_time):
            raise artifacts.ArtifactError("stored server time metadata disagrees with raw")
        verified["server_time_ms"] = server_time
    if "exchange_info" in controls:
        if verified["server_time_ms"] is None:
            raise artifacts.ArtifactError("exchangeInfo cannot precede server time")
        metadata = controls["exchange_info"]
        _assert_provenance(metadata, kind="control", feed="exchange_info", symbol=None,
                           sequence=1, path="/fapi/v1/exchangeInfo", params={})
        exchange = _json_value(raw[metadata["relative_path"]], "exchangeInfo")
        pub.assert_symbols_supported(exchange, config["symbols"])
        if metadata["record_count"] != len(exchange.get("symbols", [])):
            raise artifacts.ArtifactError("exchangeInfo record count disagrees with raw")
        if metadata["first_timestamp"] is not None or metadata["last_timestamp"] is not None:
            raise artifacts.ArtifactError("exchangeInfo control timestamps must be null")
        verified["exchange_info"] = exchange

    for feed in KLINE_FEEDS:
        endpoint, path = _ENDPOINTS[feed]
        param_name = "symbol" if feed == "mark_price_klines" else "pair"
        for symbol in config["symbols"]:
            pages = progress["series"][feed][symbol]["pages"]
            cursor = kline_window.start_ms
            previous_last = None
            all_bars = []
            for sequence, metadata in enumerate(pages, start=1):
                remaining = ((kline_window.end_ms_exclusive - cursor)
                             // kline_window.interval_ms)
                if remaining <= 0:
                    raise artifacts.ArtifactError(f"extra {feed} page after fixed window")
                limit = min(config["kline_page_limit"], remaining)
                params = {
                    param_name: symbol,
                    "interval": config["interval"],
                    "startTime": cursor,
                    "endTime": kline_window.end_ms_exclusive - 1,
                    "limit": limit,
                }
                _assert_provenance(metadata, kind="page", feed=endpoint, symbol=symbol,
                                   sequence=sequence, path=path, params=params)
                rows = _json_value(raw[metadata["relative_path"]], feed)
                bars = hist.validate_page(rows, window=kline_window, expected_remaining=remaining)
                if (len(bars) != limit or metadata["record_count"] != len(bars)
                        or bars[0]["open_time"] != cursor
                        or metadata["first_timestamp"] != bars[0]["open_time"]
                        or metadata["last_timestamp"] != bars[-1]["open_time"]):
                    raise artifacts.ArtifactError(f"{feed} raw/page metadata mismatch for {symbol}")
                if previous_last is not None:
                    hist.validate_boundary(previous_last, bars[0]["open_time"],
                                           kline_window.interval_ms)
                    hist.assert_progress(previous_last, bars[-1]["open_time"])
                previous_last = bars[-1]["open_time"]
                cursor = hist.next_start_after(previous_last, kline_window.interval_ms)
                all_bars.extend(bars)
            verified["series"][feed][symbol] = {"pages": list(pages), "records": all_bars}

    funding_start, funding_end = funding_window
    for symbol in config["symbols"]:
        pages = progress["series"]["funding_rate"][symbol]["pages"]
        cursor = funding_start
        previous_last = None
        all_rows = []
        for sequence, metadata in enumerate(pages, start=1):
            params = {
                "symbol": symbol,
                "startTime": cursor,
                "endTime": funding_end - 1,
                "limit": config["funding_page_limit"],
            }
            _assert_provenance(metadata, kind="page", feed="funding_rate", symbol=symbol,
                               sequence=sequence, path="/fapi/v1/fundingRate", params=params)
            rows = _json_value(raw[metadata["relative_path"]], "fundingRate")
            parsed = validate_funding_page(
                rows, symbol=symbol, start_ms=funding_start,
                end_ms_exclusive=funding_end, previous_last_ms=previous_last)
            if len(parsed) > config["funding_page_limit"]:
                raise artifacts.ArtifactError("funding page exceeds configured limit")
            if (metadata["record_count"] != len(parsed)
                    or metadata["first_timestamp"] != (parsed[0]["timestamp"] if parsed else None)
                    or metadata["last_timestamp"] != (parsed[-1]["timestamp"] if parsed else None)):
                raise artifacts.ArtifactError("funding raw/page metadata mismatch")
            if not parsed:
                if sequence == 1 or pages[sequence - 2]["record_count"] != config["funding_page_limit"]:
                    raise PublicFeedsError("empty funding page before proven exhaustion")
                if sequence != len(pages):
                    raise PublicFeedsError("funding pages exist after the exhaustion marker")
                continue
            if sequence > 1 and pages[sequence - 2]["record_count"] < config["funding_page_limit"]:
                raise PublicFeedsError("funding page exists after a short terminal page")
            previous_last = parsed[-1]["timestamp"]
            cursor = previous_last + 1
            all_rows.extend(parsed)
        verified["series"]["funding_rate"][symbol] = {
            "pages": list(pages), "records": all_rows,
        }

    for feed in SNAPSHOT_FEEDS:
        endpoint, path = _ENDPOINTS[feed]
        for symbol in config["symbols"]:
            metadata = progress["snapshots"][feed][symbol]
            if metadata is None:
                continue
            params = {"symbol": symbol}
            _assert_provenance(metadata, kind="snapshot", feed=endpoint, symbol=symbol,
                               sequence=1, path=path, params=params)
            payload = _json_value(raw[metadata["relative_path"]], feed)
            parsed = (validate_book_ticker(payload, symbol) if feed == "book_ticker"
                      else validate_premium_index(payload, symbol))
            if (metadata["record_count"] != 1
                    or metadata["first_timestamp"] != parsed["timestamp"]
                    or metadata["last_timestamp"] != parsed["timestamp"]):
                raise artifacts.ArtifactError(f"{feed} raw/snapshot metadata mismatch")
            verified["snapshots"][feed][symbol] = parsed
    if verified["server_time_ms"] is not None:
        for metadata in store.registered_metadata(progress):
            if metadata["server_time_ms"] != verified["server_time_ms"]:
                raise artifacts.ArtifactError("public feeds artifacts disagree on server time")
    non_control_count = len(store.registered_metadata(progress)) - len(controls)
    if non_control_count and set(controls) != {"server_time", "exchange_info"}:
        raise artifacts.ArtifactError("public feeds data cannot precede both controls")
    return verified


def _funding_complete(pages: list[dict], records: list[dict],
                      end_ms_exclusive: int, limit: int) -> bool:
    if not pages or not records:
        return False
    last_page = pages[-1]
    if last_page["record_count"] < limit:
        return True
    return records[-1]["timestamp"] + 1 >= end_ms_exclusive


def quality_report(config: dict, verified: dict, kline_window: hist.HistoryWindow,
                   funding_window: tuple[int, int], errors: list[str] | None = None) -> dict:
    feed_reports = {}
    for feed in KLINE_FEEDS:
        symbols = {}
        for symbol in config["symbols"]:
            entry = verified["series"][feed][symbol]
            summary = hist.summarize_continuity(kline_window, entry["records"])
            symbols[symbol] = {
                "page_count": len(entry["pages"]),
                "record_count": len(entry["records"]),
                "first_timestamp": summary.first_open_ms,
                "last_timestamp": summary.last_open_ms,
                "duplicates": summary.duplicate_count,
                "ordering_errors": 0,
                "out_of_window": 0,
                "parse_errors": 0,
                "expected_count": config["expected_klines_per_symbol"],
                "actual_count": summary.actual_count,
                "gap_count": summary.gap_count,
                "expected_first_timestamp": kline_window.start_ms,
                "expected_last_timestamp": kline_window.end_ms_exclusive - kline_window.interval_ms,
                "complete": summary.complete,
            }
        feed_reports[feed] = {
            "complete": all(item["complete"] for item in symbols.values()),
            "symbols": symbols,
        }

    funding_start, funding_end = funding_window
    funding_symbols = {}
    for symbol in config["symbols"]:
        entry = verified["series"]["funding_rate"][symbol]
        timestamps = [row["timestamp"] for row in entry["records"]]
        intervals = [current - previous for previous, current in zip(timestamps, timestamps[1:])]
        complete = _funding_complete(
            entry["pages"], entry["records"], funding_end, config["funding_page_limit"])
        funding_symbols[symbol] = {
            "page_count": len(entry["pages"]),
            "record_count": len(timestamps),
            "first_timestamp": timestamps[0] if timestamps else None,
            "last_timestamp": timestamps[-1] if timestamps else None,
            "duplicates": 0,
            "ordering_errors": 0,
            "out_of_window": 0,
            "parse_errors": 0,
            "observed_intervals_ms": sorted(set(intervals)),
            "min_interval_ms": min(intervals) if intervals else None,
            "max_interval_ms": max(intervals) if intervals else None,
            "window_start_ms": funding_start,
            "window_end_ms_exclusive": funding_end,
            "complete": complete,
        }
    feed_reports["funding_rate"] = {
        "complete": all(item["complete"] for item in funding_symbols.values()),
        "symbols": funding_symbols,
    }

    for feed in SNAPSHOT_FEEDS:
        symbols = {}
        for symbol in config["symbols"]:
            parsed = verified["snapshots"][feed][symbol]
            item = {
                "page_count": 1 if parsed else 0,
                "record_count": 1 if parsed else 0,
                "first_timestamp": parsed["timestamp"] if parsed else None,
                "last_timestamp": parsed["timestamp"] if parsed else None,
                "duplicates": 0,
                "ordering_errors": 0,
                "out_of_window": 0,
                "parse_errors": 0,
                "complete": parsed is not None,
            }
            if parsed:
                if feed == "book_ticker":
                    item.update({
                        "spread_absolute": parsed["spread_absolute"],
                        "spread_relative_to_mid": parsed["spread_relative_to_mid"],
                    })
                else:
                    item.update({
                        "mark_price": parsed["mark_price"],
                        "index_price": parsed["index_price"],
                        "last_funding_rate": parsed["last_funding_rate"],
                        "next_funding_time": parsed["next_funding_time"],
                    })
            symbols[symbol] = item
        feed_reports[feed] = {
            "complete": all(item["complete"] for item in symbols.values()),
            "symbols": symbols,
        }

    failures = list(errors or [])
    controls_complete = (verified["server_time_ms"] is not None
                         and verified["exchange_info"] is not None)
    all_complete = (controls_complete and not failures
                    and all(feed_reports[feed]["complete"]
                            for feed in (*KLINE_FEEDS, "funding_rate", *SNAPSHOT_FEEDS)))
    return {
        "schema": artifacts.PUBLIC_FEEDS_REPORT_SCHEMA,
        "schema_version": config["schema_version"],
        "dataset_id": artifacts.public_feeds_dataset_id(config),
        "state": "COMPLETE" if all_complete else "INCOMPLETE",
        "all_five_feeds_complete": all_complete,
        "agg_trades_required": False,
        "agg_trades_state": "DEFERRED_B2_3B",
        "authorization": dict(config["authorization"]),
        "feeds": feed_reports,
        "errors": failures,
    }


def manifest_header(config: dict, store: artifacts.PublicFeedsDatasetStore,
                    progress: dict, verified: dict, report: dict) -> dict:
    metadata = store.registered_metadata(progress)
    receipts = [item["receipt_time_ms"] for item in metadata]
    if not receipts or verified["server_time_ms"] is None:
        raise artifacts.ArtifactError("cannot complete public feeds without provenance times")
    counts = {}
    pages = {}
    for feed, feed_report in report["feeds"].items():
        counts[feed] = {
            symbol: item["record_count"] for symbol, item in feed_report["symbols"].items()
        }
        pages[feed] = {
            symbol: item["page_count"] for symbol, item in feed_report["symbols"].items()
        }
    return {
        "config_version": config["schema_version"],
        "schema_version": config["schema_version"],
        "venue": config["venue"],
        "symbols": config["symbols"],
        "interval": config["interval"],
        "interval_ms": config["interval_ms"],
        "klines_start_utc": config["klines_start_utc"],
        "klines_end_utc_exclusive": config["klines_end_utc_exclusive"],
        "funding_start_utc": config["funding_start_utc"],
        "funding_end_utc_exclusive": config["funding_end_utc_exclusive"],
        "feed_record_counts": counts,
        "feed_page_counts": pages,
        "server_time_ms": verified["server_time_ms"],
        "receipt_time_min_ms": min(receipts),
        "receipt_time_max_ms": max(receipts),
        "relative_path": f"public_feeds/{store.dataset_id}",
        "public_only": True,
        "authentication_allowed": False,
        "all_five_feeds_complete": True,
        "agg_trades_required": False,
        "agg_trades_state": "DEFERRED_B2_3B",
        "authorization": dict(config["authorization"]),
    }


def _assert_response(response: pub.PublicResponse, *, endpoint: str, path: str,
                     params: dict) -> None:
    if (response.endpoint != endpoint or response.method != "GET"
            or response.path != path or response.params != params
            or not 200 <= response.status < 300):
        raise artifacts.ArtifactError(f"HTTP response provenance mismatch for {endpoint}")


def _record_response(store: artifacts.PublicFeedsDatasetStore, progress: dict,
                     response: pub.PublicResponse, *, kind: str, feed: str,
                     symbol: str | None, sequence: int, record_count: int,
                     first_timestamp: int | None, last_timestamp: int | None,
                     server_time_ms: int) -> dict:
    return store.record_artifact(
        progress, kind=kind, feed=feed, symbol=symbol, sequence=sequence,
        body=response.body, record_count=record_count,
        first_timestamp=first_timestamp, last_timestamp=last_timestamp,
        endpoint=response.endpoint, path=response.path, params=response.params,
        http_status=response.status, receipt_time_ms=response.receipt_time_ms,
        server_time_ms=server_time_ms,
        rate_weight_headers=response.rate_weight_headers,
    )


def run_public_feeds(*, config: dict, output_root: str,
                     client: pub.ReadOnlyPublicClient | None = None,
                     client_factory=None) -> dict:
    """Adquiere/reanuda B2.3a; un COMPLETE válido nunca crea cliente ni usa red."""
    if client is not None and client_factory is not None:
        raise artifacts.ArtifactError("provide client or client_factory, not both")
    kline_window, funding_window = windows_from_config(config)
    store = artifacts.PublicFeedsDatasetStore(Path(output_root), config)

    if store.manifest_path.exists():
        progress = store.load_progress()
        verified = verify_progress(config, store, progress, kline_window, funding_window)
        report = quality_report(config, verified, kline_window, funding_window)
        if report["state"] != "COMPLETE":
            raise artifacts.ArtifactError("public feeds COMPLETE recomputes as INCOMPLETE")
        header = manifest_header(config, store, progress, verified, report)
        manifest = store.verified_complete_manifest(progress, report, header)
        return {
            "dataset_id": store.dataset_id,
            "manifest": manifest,
            "manifest_sha256": artifacts.sha256_file(store.manifest_path),
            "quality_report": report,
            "relative_path": f"public_feeds/{store.dataset_id}",
            "idempotent": True,
        }

    progress = store.load_progress()
    if not store.progress_path.exists():
        store.write_progress(progress)
    try:
        store.recover_pending(progress)
        verified = verify_progress(config, store, progress, kline_window, funding_window)
        if client is None:
            if client_factory is None:
                raise artifacts.ArtifactError(
                    "incomplete public feeds dataset requires a public client factory")
            client = client_factory()

        server_time_ms = verified["server_time_ms"]
        if server_time_ms is None:
            response = client.get_server_time()
            _assert_response(response, endpoint="server_time", path="/fapi/v1/time", params={})
            server_time_ms = pub.parse_server_time_ms(response.body)
            if server_time_ms < max(kline_window.end_ms_exclusive, funding_window[1]):
                raise PublicFeedsError("fixed public feeds windows are not fully in the exchange past")
            _record_response(
                store, progress, response, kind="control", feed="server_time",
                symbol=None, sequence=1, record_count=1,
                first_timestamp=server_time_ms, last_timestamp=server_time_ms,
                server_time_ms=server_time_ms)
        elif server_time_ms < max(kline_window.end_ms_exclusive, funding_window[1]):
            raise PublicFeedsError("stored server time does not place fixed windows in the past")

        if verified["exchange_info"] is None:
            response = client.get_exchange_info()
            _assert_response(
                response, endpoint="exchange_info", path="/fapi/v1/exchangeInfo", params={})
            exchange = _json_value(response.body, "exchangeInfo")
            pub.assert_symbols_supported(exchange, config["symbols"])
            _record_response(
                store, progress, response, kind="control", feed="exchange_info",
                symbol=None, sequence=1, record_count=len(exchange.get("symbols", [])),
                first_timestamp=None, last_timestamp=None, server_time_ms=server_time_ms)

        verified = verify_progress(config, store, progress, kline_window, funding_window)
        for feed in KLINE_FEEDS:
            endpoint, path = _ENDPOINTS[feed]
            param_name = "symbol" if feed == "mark_price_klines" else "pair"
            for symbol in config["symbols"]:
                entry = verified["series"][feed][symbol]
                pages = entry["pages"]
                bars = entry["records"]
                cursor = (hist.next_start_after(bars[-1]["open_time"], kline_window.interval_ms)
                          if bars else kline_window.start_ms)
                while cursor < kline_window.end_ms_exclusive:
                    remaining = ((kline_window.end_ms_exclusive - cursor)
                                 // kline_window.interval_ms)
                    limit = min(config["kline_page_limit"], remaining)
                    end_inclusive = kline_window.end_ms_exclusive - 1
                    if feed == "mark_price_klines":
                        response, rows = client.get_mark_price_klines(
                            symbol, config["interval"], cursor, end_inclusive, limit)
                    else:
                        response, rows = client.get_index_price_klines(
                            symbol, config["interval"], cursor, end_inclusive, limit)
                    params = {
                        param_name: symbol,
                        "interval": config["interval"],
                        "startTime": cursor,
                        "endTime": end_inclusive,
                        "limit": limit,
                    }
                    _assert_response(response, endpoint=endpoint, path=path, params=params)
                    if _json_value(response.body, feed) != rows:
                        raise artifacts.ArtifactError(f"{feed} parsed rows disagree with raw bytes")
                    page_bars = hist.validate_page(
                        rows, window=kline_window, expected_remaining=remaining)
                    if len(page_bars) != limit or page_bars[0]["open_time"] != cursor:
                        raise PublicFeedsError(f"unexpected {feed} page/count/cursor for {symbol}")
                    if bars:
                        hist.validate_boundary(bars[-1]["open_time"], page_bars[0]["open_time"],
                                               kline_window.interval_ms)
                        hist.assert_progress(bars[-1]["open_time"], page_bars[-1]["open_time"])
                    metadata = _record_response(
                        store, progress, response, kind="page", feed=feed, symbol=symbol,
                        sequence=len(pages) + 1, record_count=len(page_bars),
                        first_timestamp=page_bars[0]["open_time"],
                        last_timestamp=page_bars[-1]["open_time"],
                        server_time_ms=server_time_ms)
                    pages.append(metadata)
                    bars.extend(page_bars)
                    cursor = hist.next_start_after(page_bars[-1]["open_time"],
                                                   kline_window.interval_ms)

        verified = verify_progress(config, store, progress, kline_window, funding_window)
        funding_start, funding_end = funding_window
        for symbol in config["symbols"]:
            entry = verified["series"]["funding_rate"][symbol]
            pages = entry["pages"]
            records = entry["records"]
            if _funding_complete(pages, records, funding_end, config["funding_page_limit"]):
                continue
            cursor = records[-1]["timestamp"] + 1 if records else funding_start
            while cursor < funding_end:
                response, rows = client.get_funding_rate_page(
                    symbol, cursor, funding_end - 1, config["funding_page_limit"])
                params = {
                    "symbol": symbol, "startTime": cursor,
                    "endTime": funding_end - 1, "limit": config["funding_page_limit"],
                }
                _assert_response(
                    response, endpoint="funding_rate", path="/fapi/v1/fundingRate",
                    params=params)
                if _json_value(response.body, "fundingRate") != rows:
                    raise artifacts.ArtifactError("funding parsed rows disagree with raw bytes")
                parsed = validate_funding_page(
                    rows, symbol=symbol, start_ms=funding_start,
                    end_ms_exclusive=funding_end,
                    previous_last_ms=records[-1]["timestamp"] if records else None)
                if not parsed and (not pages
                                   or pages[-1]["record_count"] != config["funding_page_limit"]):
                    raise PublicFeedsError("empty funding page before proven exhaustion")
                metadata = _record_response(
                    store, progress, response, kind="page", feed="funding_rate",
                    symbol=symbol, sequence=len(pages) + 1, record_count=len(parsed),
                    first_timestamp=parsed[0]["timestamp"] if parsed else None,
                    last_timestamp=parsed[-1]["timestamp"] if parsed else None,
                    server_time_ms=server_time_ms)
                pages.append(metadata)
                if not parsed:
                    break
                records.extend(parsed)
                if len(parsed) < config["funding_page_limit"]:
                    break
                new_cursor = parsed[-1]["timestamp"] + 1
                if new_cursor <= cursor:
                    raise PublicFeedsError("funding pagination made no progress")
                cursor = new_cursor

        verified = verify_progress(config, store, progress, kline_window, funding_window)
        for feed in SNAPSHOT_FEEDS:
            endpoint, path = _ENDPOINTS[feed]
            for symbol in config["symbols"]:
                if verified["snapshots"][feed][symbol] is not None:
                    continue
                response = (client.get_book_ticker(symbol) if feed == "book_ticker"
                            else client.get_premium_index(symbol))
                params = {"symbol": symbol}
                _assert_response(response, endpoint=endpoint, path=path, params=params)
                payload = _json_value(response.body, feed)
                parsed = (validate_book_ticker(payload, symbol) if feed == "book_ticker"
                          else validate_premium_index(payload, symbol))
                _record_response(
                    store, progress, response, kind="snapshot", feed=feed,
                    symbol=symbol, sequence=1, record_count=1,
                    first_timestamp=parsed["timestamp"], last_timestamp=parsed["timestamp"],
                    server_time_ms=server_time_ms)

        verified = verify_progress(config, store, progress, kline_window, funding_window)
        report = quality_report(config, verified, kline_window, funding_window)
        if report["state"] != "COMPLETE":
            raise PublicFeedsError("B2.3a quality report is not COMPLETE")
        store.write_quality_report(report)
        header = manifest_header(config, store, progress, verified, report)
        store.write_complete_manifest(header, progress)
        manifest = store.verified_complete_manifest(progress, report, header)
        if manifest is None:  # pragma: no cover - publication invariant
            raise artifacts.ArtifactError("public feeds COMPLETE manifest disappeared")
        return {
            "dataset_id": store.dataset_id,
            "manifest": manifest,
            "manifest_sha256": artifacts.sha256_file(store.manifest_path),
            "quality_report": report,
            "relative_path": f"public_feeds/{store.dataset_id}",
            "idempotent": False,
        }
    except Exception as exc:
        try:
            current = store.load_progress()
            current_verified = verify_progress(
                config, store, current, kline_window, funding_window)
            store.write_quality_report(quality_report(
                config, current_verified, kline_window, funding_window,
                [f"{type(exc).__name__}: {exc}"]))
        except Exception:
            pass
        raise
