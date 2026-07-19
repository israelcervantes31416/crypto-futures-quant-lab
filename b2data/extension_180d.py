"""Exact, resumable B2 public-data extension from 30 to 180 days.

Only the missing TRAIN prefix is requested.  The frozen 30-day raw suffix is
verified and copied byte-for-byte into the new immutable datasets.  This
module contains no signals, strategies, backtests, credentials or OOS reads.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

from . import artifacts
from . import binance_usdm_public as pub
from . import cli as b2cli
from . import history as hist
from . import public_feeds as feeds


HISTORY_CONFIG_REL = "configs/track_b/b2_history_180d_v1.0.json"
HISTORY_SCHEMA_REL = "schemas/track_b_b2_history_180d.schema.json"
FEEDS_CONFIG_REL = "configs/track_b/b2_public_feeds_180d_v1.0.json"
FEEDS_SCHEMA_REL = "schemas/track_b_b2_public_feeds_180d.schema.json"
OLD_HISTORY_CONFIG_REL = "configs/track_b/b2_history_v1.0.json"
OLD_FEEDS_CONFIG_REL = "configs/track_b/b2_public_feeds_v1.0.json"
DEFAULT_OUTPUT_REL = "data/track_b/b2"
SHA40 = re.compile(r"^[0-9a-f]{40}$")


class ExtensionError(RuntimeError):
    """The 180-day extension or its frozen lineage is invalid."""


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _load(path: Path, label: str) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise ExtensionError(f"invalid {label}: {exc}") from None
    if not isinstance(value, dict):
        raise ExtensionError(f"invalid {label}: expected object")
    return value


def load_configs(root: Path | None = None) -> tuple[dict, dict, dict, dict]:
    base = (root or repo_root()).resolve()
    hc = _load(base / HISTORY_CONFIG_REL, "180d history config")
    hs = _load(base / HISTORY_SCHEMA_REL, "180d history schema")
    fc = _load(base / FEEDS_CONFIG_REL, "180d feeds config")
    fs = _load(base / FEEDS_SCHEMA_REL, "180d feeds schema")
    for label, config, schema in (("history", hc, hs), ("feeds", fc, fs)):
        errors = artifacts.validate_json_schema(config, schema)
        if errors:
            raise ExtensionError(f"180d {label} config/schema mismatch: {'; '.join(errors)}")
    return hc, hs, fc, fs


def _git_head(base: Path) -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=base, text=True,
        encoding="utf-8", capture_output=True, check=True)
    value = result.stdout.strip()
    if not SHA40.fullmatch(value):
        raise ExtensionError("execution commit is not a full lowercase Git SHA")
    return value


def _json_rows(body: bytes, label: str) -> list:
    try:
        value = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise ExtensionError(f"invalid {label} JSON: {exc}") from None
    if not isinstance(value, list):
        raise ExtensionError(f"{label} must be a JSON array")
    return value


def _sha(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def _old_history(base: Path, output_root: Path, config: dict):
    old_config = _load(base / OLD_HISTORY_CONFIG_REL, "frozen history config")
    old_window = b2cli.history_window_from_config(old_config)
    old_store = artifacts.HistoryDatasetStore(output_root, old_config)
    if old_store.dataset_id != config["extension"]["prior_dataset_id"]:
        raise ExtensionError("frozen history dataset ID differs from extension lineage")
    manifest = old_store.verified_complete_manifest(old_window)
    if manifest is None:
        raise ExtensionError("frozen history COMPLETE manifest is missing")
    digest = artifacts.sha256_file(old_store.manifest_path)
    if digest != config["extension"]["prior_manifest_sha256"]:
        raise ExtensionError("frozen history manifest SHA-256 differs from lineage")
    progress = old_store.load_progress()
    old_store.assert_exact_registered_pages(progress)
    return old_config, old_window, old_store, progress


def _old_feeds(base: Path, output_root: Path, config: dict):
    old_config = _load(base / OLD_FEEDS_CONFIG_REL, "frozen public feeds config")
    old_window, old_funding = feeds.windows_from_config(old_config)
    old_store = artifacts.PublicFeedsDatasetStore(output_root, old_config)
    if old_store.dataset_id != config["extension"]["prior_dataset_id"]:
        raise ExtensionError("frozen public-feeds dataset ID differs from extension lineage")
    progress = old_store.load_progress()
    verified = feeds.verify_progress(old_config, old_store, progress, old_window, old_funding)
    report = feeds.quality_report(old_config, verified, old_window, old_funding)
    header = feeds.manifest_header(old_config, old_store, progress, verified, report)
    manifest = old_store.verified_complete_manifest(progress, report, header)
    if manifest is None:
        raise ExtensionError("frozen public-feeds COMPLETE manifest is missing")
    digest = artifacts.sha256_file(old_store.manifest_path)
    if digest != config["extension"]["prior_manifest_sha256"]:
        raise ExtensionError("frozen public-feeds manifest SHA-256 differs from lineage")
    return old_config, old_window, old_store, progress, verified


def _history_report(config: dict, window: hist.HistoryWindow,
                    pages: dict[str, list[dict]], bars: dict[str, list[dict]]) -> dict:
    symbols = {}
    for symbol in config["symbols"]:
        summary = hist.summarize_continuity(window, bars[symbol])
        symbols[symbol] = {
            "expected_count": summary.expected_count,
            "actual_count": summary.actual_count,
            "first_open_ms": summary.first_open_ms,
            "last_open_ms": summary.last_open_ms,
            "expected_first_open_ms": window.start_ms,
            "expected_last_open_ms": window.end_ms_exclusive - window.interval_ms,
            "gap_count": summary.gap_count,
            "duplicate_count": summary.duplicate_count,
            "page_count": len(pages[symbol]),
            "complete": summary.complete,
            "errors": [],
        }
    total = sum(item["actual_count"] for item in symbols.values())
    return {
        "schema": artifacts.HISTORY_REPORT_SCHEMA,
        "schema_version": config["schema_version"],
        "dataset_id": artifacts.history_dataset_id(config),
        "state": "COMPLETE",
        "expected_total_bars": config["expected_total_bars"],
        "actual_total_bars": total,
        "complete": total == config["expected_total_bars"] and all(
            item["complete"] for item in symbols.values()),
        "symbols": symbols,
        "errors": [],
    }


def _history_header(config: dict, window: hist.HistoryWindow, store,
                    progress: dict, report: dict, execution_commit: str) -> dict:
    receipts = [item["receipt_time_ms"] for item in progress["controls"].values()]
    summaries = {}
    for symbol in config["symbols"]:
        pages = progress["symbols"][symbol]["pages"]
        receipts.extend(item["receipt_time_ms"] for item in pages)
        summaries[symbol] = dict(report["symbols"][symbol])
        summaries[symbol]["page_sha256"] = [item["sha256"] for item in pages]
    return {
        "config_version": config["schema_version"],
        "schema_version": config["schema_version"],
        "venue": config["venue"], "symbols": config["symbols"],
        "interval": config["interval"], "interval_ms": config["interval_ms"],
        "start_utc": config["start_utc"],
        "end_utc_exclusive": config["end_utc_exclusive"],
        "start_ms": window.start_ms, "end_ms_exclusive": window.end_ms_exclusive,
        "expected_total_bars": config["expected_total_bars"],
        "actual_total_bars": report["actual_total_bars"],
        "gap_count": 0, "duplicate_count": 0,
        "symbol_summaries": summaries,
        "receipt_time_min_ms": min(receipts), "receipt_time_max_ms": max(receipts),
        "relative_path": f"history/{store.dataset_id}",
        "public_only": True, "authentication_allowed": False,
        "execution_commit": execution_commit,
        "extension_lineage": dict(config["extension"]),
    }


def verify_history(*, output_root: Path, root: Path | None = None) -> dict:
    base = (root or repo_root()).resolve()
    config, _, _, _ = load_configs(base)
    window = b2cli.history_window_from_config(config)
    _, old_window, old_store, old_progress = _old_history(base, Path(output_root), config)
    overlap = b2cli.utc_text_to_ms(config["extension"]["overlap_start_utc"])
    if old_window.start_ms != overlap or old_window.end_ms_exclusive != window.end_ms_exclusive:
        raise ExtensionError("history overlap window differs from frozen lineage")
    store = artifacts.HistoryDatasetStore(Path(output_root), config)
    if not store.manifest_path.is_file():
        raise ExtensionError("180d history COMPLETE manifest is missing")
    progress = store.load_progress()
    store._verify_controls(progress)
    pages, bars = {}, {}
    for symbol in config["symbols"]:
        pages[symbol], bars[symbol] = store.verified_symbol_pages(progress, symbol, window)
        if len(bars[symbol]) != config["expected_bars_per_symbol"]:
            raise ExtensionError(f"180d history count mismatch for {symbol}")
        old_pages = old_progress["symbols"][symbol]["pages"]
        reused = [item for item in pages[symbol] if item["first_open_ms"] >= overlap]
        if len(reused) != len(old_pages):
            raise ExtensionError(f"history reused page count mismatch for {symbol}")
        for new, old in zip(reused, old_pages):
            if new["sha256"] != old["sha256"]:
                raise ExtensionError(f"history overlap raw bytes changed for {symbol}")
    store.assert_exact_registered_pages(progress)
    report = _history_report(config, window, pages, bars)
    if not report["complete"] or _load(store.report_path, "180d history report") != report:
        raise ExtensionError("180d history continuity report is not exact/COMPLETE")
    manifest = _load(store.manifest_path, "180d history manifest")
    expected_head = manifest.get("execution_commit")
    if not isinstance(expected_head, str) or not SHA40.fullmatch(expected_head):
        raise ExtensionError("180d history execution commit is invalid")
    expected = _history_header(config, window, store, progress, report, expected_head)
    artifacts_list = manifest.get("artifacts")
    if {k: v for k, v in manifest.items() if k not in {"schema", "state", "dataset_id", "artifacts"}} != expected:
        raise ExtensionError("180d history manifest header differs from verified raw")
    if manifest.get("schema") != artifacts.HISTORY_MANIFEST_SCHEMA or manifest.get("state") != "COMPLETE" or manifest.get("dataset_id") != store.dataset_id:
        raise ExtensionError("180d history manifest identity/state invalid")
    _verify_manifest_files(store.dataset_dir, store.manifest_path, artifacts_list)
    return {"dataset_id": store.dataset_id, "manifest": manifest,
            "manifest_sha256": artifacts.sha256_file(store.manifest_path),
            "progress": progress, "bars": bars, "store": store}


def _verify_manifest_files(dataset_dir: Path, manifest_path: Path, listed) -> None:
    if not isinstance(listed, list) or not listed:
        raise ExtensionError("COMPLETE manifest artifact list is invalid")
    expected = set()
    for item in listed:
        if not isinstance(item, dict) or set(item) != {"relative_path", "byte_size", "sha256"}:
            raise ExtensionError("COMPLETE manifest artifact metadata invalid")
        relative = item["relative_path"]
        target = dataset_dir / Path(relative)
        if Path(relative).is_absolute() or ".." in Path(relative).parts or relative in expected:
            raise ExtensionError("unsafe/duplicate manifest artifact path")
        expected.add(relative)
        if (not target.is_file() or target.stat().st_size != item["byte_size"]
                or artifacts.sha256_file(target) != item["sha256"]):
            raise ExtensionError(f"manifest artifact hash/size mismatch: {relative}")
    actual = {p.relative_to(dataset_dir).as_posix() for p in dataset_dir.rglob("*")
              if p.is_file() and p != manifest_path}
    if actual != expected:
        raise ExtensionError("manifest and filesystem artifact sets differ")


def acquire_history(*, output_root: Path, root: Path | None = None,
                    client=None, client_factory=None) -> dict:
    base = (root or repo_root()).resolve()
    config, _, _, _ = load_configs(base)
    window = b2cli.history_window_from_config(config)
    _, _, old_store, old_progress = _old_history(base, Path(output_root), config)
    store = artifacts.HistoryDatasetStore(Path(output_root), config)
    if store.manifest_path.exists():
        return verify_history(output_root=Path(output_root), root=base)
    progress = store.load_progress()
    if not store.progress_path.exists():
        store.write_progress(progress)
    store.recover_pending_page(progress, window)
    for name in ("server_time.raw.json", "exchange_info.raw.json"):
        if name not in progress["controls"]:
            old = old_progress["controls"][name]
            store.record_control(
                progress, name=name, body=(old_store.dataset_dir / name).read_bytes(),
                endpoint=old["endpoint"], path=old["path"], params=old["params"],
                http_status=old["http_status"], receipt_time_ms=old["receipt_time_ms"],
                rate_weight_headers=old["rate_weight_headers"],
                record_count=old.get("record_count"))
    overlap = b2cli.utc_text_to_ms(config["extension"]["overlap_start_utc"])
    active_client = client
    for symbol in config["symbols"]:
        current_pages, bars = store.verified_symbol_pages(progress, symbol, window)
        cursor = hist.next_start_after(bars[-1]["open_time"]) if bars else window.start_ms
        while cursor < overlap:
            if active_client is None:
                active_client = client_factory() if client_factory else b2cli.build_history_client(
                    _load(base / "configs/track_b/b2_data_v1.0.json", "B2 base config"), config)
            remaining = (window.end_ms_exclusive - cursor) // window.interval_ms
            limit = min(config["page_limit"], remaining)
            response, rows = active_client.get_historical_klines(
                symbol, config["interval"], cursor, window.end_ms_exclusive - 1, limit)
            parsed = hist.validate_page(rows, window=window, expected_remaining=remaining)
            if len(parsed) != limit or parsed[0]["open_time"] != cursor or parsed[-1]["open_time"] >= overlap:
                raise ExtensionError(f"history request crossed/missed prefix boundary for {symbol}")
            expected_params = {"symbol": symbol, "interval": config["interval"],
                               "startTime": cursor, "endTime": window.end_ms_exclusive - 1,
                               "limit": limit}
            if (response.endpoint != "historical_klines_1m"
                    or response.method != "GET" or response.path != "/fapi/v1/klines"
                    or not 200 <= response.status < 300
                    or response.params != expected_params
                    or _json_rows(response.body, "history") != rows):
                raise ExtensionError("history HTTP provenance/raw mismatch")
            store.record_page(
                progress, symbol=symbol, sequence=len(current_pages) + 1,
                body=response.body, bars=parsed, request=expected_params,
                http_status=response.status, receipt_time_ms=response.receipt_time_ms,
                rate_weight_headers=response.rate_weight_headers, window=window)
            current_pages.append(progress["symbols"][symbol]["pages"][-1])
            bars.extend(parsed)
            cursor = hist.next_start_after(parsed[-1]["open_time"])
        old_pages = old_progress["symbols"][symbol]["pages"]
        old_by_first = {item["first_open_ms"]: item for item in old_pages}
        while cursor < window.end_ms_exclusive:
            old = old_by_first.get(cursor)
            if old is None:
                raise ExtensionError(f"frozen history has no overlap page at {cursor}")
            body = (old_store.dataset_dir / old["relative_path"]).read_bytes()
            parsed = hist.validate_page(_json_rows(body, "frozen history"), window=window)
            store.record_page(
                progress, symbol=symbol, sequence=len(current_pages) + 1,
                body=body, bars=parsed, request=old["params"],
                http_status=old["http_status"], receipt_time_ms=old["receipt_time_ms"],
                rate_weight_headers=old["rate_weight_headers"], window=window)
            current_pages.append(progress["symbols"][symbol]["pages"][-1])
            bars.extend(parsed)
            cursor = hist.next_start_after(parsed[-1]["open_time"])
    pages, bars_by_symbol = {}, {}
    for symbol in config["symbols"]:
        pages[symbol], bars_by_symbol[symbol] = store.verified_symbol_pages(progress, symbol, window)
    report = _history_report(config, window, pages, bars_by_symbol)
    if not report["complete"]:
        raise ExtensionError("180d history cannot close with incomplete continuity")
    store.write_continuity_report(report)
    store.write_complete_manifest(
        _history_header(config, window, store, progress, report, _git_head(base)), progress)
    return verify_history(output_root=Path(output_root), root=base)


def _public_verified(config: dict, store, progress: dict, old_store, old_progress) -> dict:
    raw = store.verified_raw(progress)
    store.assert_exact_registered_raw(progress)
    kline_window, funding_window = feeds.windows_from_config(config)
    overlap = feeds.utc_text_to_ms(config["extension"]["overlap_start_utc"])
    verified = {"server_time_ms": None, "exchange_info": None, "series": {
        name: {symbol: {"pages": [], "records": []} for symbol in config["symbols"]}
        for name in feeds.SERIES_FEEDS}, "snapshots": {
        name: {symbol: None for symbol in config["symbols"]} for name in feeds.SNAPSHOT_FEEDS}}
    controls = progress["controls"]
    if set(controls) != {"server_time", "exchange_info"}:
        raise ExtensionError("180d feeds require the two frozen public controls")
    server_meta = controls["server_time"]
    server_time = pub.parse_server_time_ms(raw[server_meta["relative_path"]])
    exchange_meta = controls["exchange_info"]
    exchange = json.loads(raw[exchange_meta["relative_path"]].decode("utf-8"))
    pub.assert_symbols_supported(exchange, config["symbols"])
    for meta in controls.values():
        old = old_progress["controls"][meta["feed"]]
        if meta["sha256"] != old["sha256"]:
            raise ExtensionError("public control raw bytes differ from frozen lineage")
    verified["server_time_ms"], verified["exchange_info"] = server_time, exchange
    old_raw = old_store.verified_raw(old_progress)
    for feed in feeds.KLINE_FEEDS:
        param_name = "symbol" if feed == "mark_price_klines" else "pair"
        path = config["feeds"][feed]["path"]
        for symbol in config["symbols"]:
            cursor, records = kline_window.start_ms, []
            pages = progress["series"][feed][symbol]["pages"]
            prefix_page_count = ((overlap - kline_window.start_ms)
                                 // kline_window.interval_ms
                                 // config["kline_page_limit"])
            for sequence, meta in enumerate(pages, 1):
                segment_end = overlap if cursor < overlap else kline_window.end_ms_exclusive
                remaining = (segment_end - cursor) // kline_window.interval_ms
                limit = min(config["kline_page_limit"], remaining)
                params = {param_name: symbol, "interval": config["interval"],
                          "startTime": cursor, "endTime": segment_end - 1, "limit": limit}
                if (meta["sequence"] != sequence or meta["feed"] != feed
                        or meta["endpoint"] != feed or meta["path"] != path
                        or meta["params"] != params):
                    raise ExtensionError(f"{feed} provenance mismatch for {symbol}")
                rows = _json_rows(raw[meta["relative_path"]], feed)
                parsed = hist.validate_page(rows, window=kline_window)
                if (len(parsed) != limit or parsed[0]["open_time"] != cursor
                        or meta["record_count"] != len(parsed)
                        or meta["first_timestamp"] != parsed[0]["open_time"]
                        or meta["last_timestamp"] != parsed[-1]["open_time"]):
                    raise ExtensionError(f"{feed} count/cursor mismatch for {symbol}")
                if cursor >= overlap:
                    old_index = sequence - 1 - prefix_page_count
                    old_pages = old_progress["series"][feed][symbol]["pages"]
                    if old_index < 0 or old_index >= len(old_pages) or meta["sha256"] != old_pages[old_index]["sha256"]:
                        raise ExtensionError(f"{feed} overlap raw bytes changed for {symbol}")
                records.extend(parsed)
                cursor = hist.next_start_after(parsed[-1]["open_time"])
            verified["series"][feed][symbol] = {"pages": pages, "records": records}
    funding_start, funding_end = funding_window
    for symbol in config["symbols"]:
        pages = progress["series"]["funding_rate"][symbol]["pages"]
        records, prior = [], None
        if len(pages) != 2:
            raise ExtensionError(f"funding must contain exact prefix+frozen segments for {symbol}")
        segments = ((funding_start, overlap), (overlap, funding_end))
        old_page = old_progress["series"]["funding_rate"][symbol]["pages"]
        if len(old_page) != 1:
            raise ExtensionError("frozen funding lineage no longer has one verified page")
        for sequence, (meta, (start, end)) in enumerate(zip(pages, segments), 1):
            params = {"symbol": symbol, "startTime": start, "endTime": end - 1,
                      "limit": config["funding_page_limit"]}
            if (meta["sequence"] != sequence or meta["feed"] != "funding_rate"
                    or meta["params"] != params or meta["path"] != "/fapi/v1/fundingRate"):
                raise ExtensionError(f"funding segment provenance mismatch for {symbol}")
            rows = _json_rows(raw[meta["relative_path"]], "funding")
            parsed = feeds.validate_funding_page(
                rows, symbol=symbol, start_ms=start, end_ms_exclusive=end,
                previous_last_ms=prior)
            if (not parsed or len(parsed) >= config["funding_page_limit"]
                    or meta["record_count"] != len(parsed)
                    or meta["first_timestamp"] != parsed[0]["timestamp"]
                    or meta["last_timestamp"] != parsed[-1]["timestamp"]):
                raise ExtensionError("funding segment exhaustion is not proven")
            if sequence == 2 and meta["sha256"] != old_page[0]["sha256"]:
                raise ExtensionError(f"funding overlap raw bytes changed for {symbol}")
            if parsed:
                prior = parsed[-1]["timestamp"]
            records.extend(parsed)
        verified["series"]["funding_rate"][symbol] = {"pages": pages, "records": records}
    for feed in feeds.SNAPSHOT_FEEDS:
        for symbol in config["symbols"]:
            meta = progress["snapshots"][feed][symbol]
            old = old_progress["snapshots"][feed][symbol]
            if meta is None or meta["sha256"] != old["sha256"]:
                raise ExtensionError(f"{feed} snapshot differs from frozen lineage")
            payload = json.loads(raw[meta["relative_path"]].decode("utf-8"))
            verified["snapshots"][feed][symbol] = (
                feeds.validate_book_ticker(payload, symbol) if feed == "book_ticker"
                else feeds.validate_premium_index(payload, symbol))
    if any(meta["server_time_ms"] != server_time
           for meta in store.registered_metadata(progress)):
        raise ExtensionError("public-feed artifacts disagree on frozen server time")
    return verified


def _feeds_report(config: dict, store, verified: dict) -> dict:
    kline_window, funding_window = feeds.windows_from_config(config)
    report = feeds.quality_report(config, verified, kline_window, funding_window)
    report["schema"] = "track_b.b2_public_feeds_180d_quality.v1"
    report["extension_lineage"] = dict(config["extension"])
    report["overlap_raw_identity"] = True
    report["funding_count_is_observed_not_fixed"] = True
    return report


def _feeds_header(config: dict, store, progress: dict, verified: dict,
                  report: dict, execution_commit: str) -> dict:
    header = feeds.manifest_header(config, store, progress, verified, report)
    header.update({"execution_commit": execution_commit,
                   "extension_lineage": dict(config["extension"]),
                   "overlap_raw_identity": True,
                   "funding_count_is_observed_not_fixed": True})
    return header


def verify_public_feeds(*, output_root: Path, root: Path | None = None) -> dict:
    base = (root or repo_root()).resolve()
    _, _, config, _ = load_configs(base)
    _, _, old_store, old_progress, _ = _old_feeds(base, Path(output_root), config)
    store = artifacts.PublicFeedsDatasetStore(Path(output_root), config)
    if not store.manifest_path.is_file():
        raise ExtensionError("180d public-feeds COMPLETE manifest is missing")
    progress = store.load_progress()
    verified = _public_verified(config, store, progress, old_store, old_progress)
    report = _feeds_report(config, store, verified)
    if report["state"] != "COMPLETE" or _load(store.report_path, "180d feeds report") != report:
        raise ExtensionError("180d public-feeds quality report is not exact/COMPLETE")
    manifest = _load(store.manifest_path, "180d feeds manifest")
    execution = manifest.get("execution_commit")
    if not isinstance(execution, str) or not SHA40.fullmatch(execution):
        raise ExtensionError("180d public-feeds execution commit is invalid")
    expected = _feeds_header(config, store, progress, verified, report, execution)
    header = {k: v for k, v in manifest.items() if k not in {"schema", "state", "dataset_id", "artifacts"}}
    if header != expected or manifest.get("state") != "COMPLETE" or manifest.get("dataset_id") != store.dataset_id:
        raise ExtensionError("180d public-feeds manifest header differs from raw")
    _verify_manifest_files(store.dataset_dir, store.manifest_path, manifest.get("artifacts"))
    return {"dataset_id": store.dataset_id, "manifest": manifest,
            "manifest_sha256": artifacts.sha256_file(store.manifest_path),
            "quality_report": report, "verified": verified,
            "progress": progress, "store": store}


def _copy_public(store, progress, old_store, meta, *, sequence: int | None = None,
                 params: dict | None = None):
    body = (old_store.dataset_dir / meta["relative_path"]).read_bytes()
    return store.record_artifact(
        progress, kind=meta["kind"], feed=meta["feed"], symbol=meta["symbol"],
        sequence=sequence or meta["sequence"], body=body,
        record_count=meta["record_count"], first_timestamp=meta["first_timestamp"],
        last_timestamp=meta["last_timestamp"], endpoint=meta["endpoint"],
        path=meta["path"], params=params if params is not None else meta["params"],
        http_status=meta["http_status"], receipt_time_ms=meta["receipt_time_ms"],
        server_time_ms=meta["server_time_ms"], rate_weight_headers=meta["rate_weight_headers"])


def acquire_public_feeds(*, output_root: Path, root: Path | None = None,
                         client=None, client_factory=None) -> dict:
    base = (root or repo_root()).resolve()
    _, _, config, _ = load_configs(base)
    _, _, old_store, old_progress, _ = _old_feeds(base, Path(output_root), config)
    store = artifacts.PublicFeedsDatasetStore(Path(output_root), config)
    if store.manifest_path.exists():
        return verify_public_feeds(output_root=Path(output_root), root=base)
    progress = store.load_progress()
    if not store.progress_path.exists():
        store.write_progress(progress)
    store.recover_pending(progress)
    for feed in ("server_time", "exchange_info"):
        if feed not in progress["controls"]:
            _copy_public(store, progress, old_store, old_progress["controls"][feed])
    server_time = pub.parse_server_time_ms(
        (store.dataset_dir / progress["controls"]["server_time"]["relative_path"]).read_bytes())
    overlap = feeds.utc_text_to_ms(config["extension"]["overlap_start_utc"])
    window, funding_window = feeds.windows_from_config(config)
    active_client = client
    def get_client():
        nonlocal active_client
        if active_client is None:
            active_client = client_factory() if client_factory else b2cli.build_feeds_client(config)
        return active_client
    for feed in feeds.KLINE_FEEDS:
        param_name = "symbol" if feed == "mark_price_klines" else "pair"
        for symbol in config["symbols"]:
            pages = progress["series"][feed][symbol]["pages"]
            cursor = pages[-1]["last_timestamp"] + window.interval_ms if pages else window.start_ms
            while cursor < overlap:
                limit = min(config["kline_page_limit"], (overlap - cursor) // window.interval_ms)
                if feed == "mark_price_klines":
                    response, rows = get_client().get_mark_price_klines(
                        symbol, config["interval"], cursor, overlap - 1, limit)
                else:
                    response, rows = get_client().get_index_price_klines(
                        symbol, config["interval"], cursor, overlap - 1, limit)
                params = {param_name: symbol, "interval": config["interval"],
                          "startTime": cursor, "endTime": overlap - 1, "limit": limit}
                parsed = hist.validate_page(rows, window=window)
                if (response.endpoint != feed or response.method != "GET"
                        or response.path != config["feeds"][feed]["path"]
                        or not 200 <= response.status < 300
                        or response.params != params or len(parsed) != limit
                        or parsed[0]["open_time"] != cursor
                        or _json_rows(response.body, feed) != rows):
                    raise ExtensionError(f"{feed} prefix response mismatch for {symbol}")
                store.record_artifact(
                    progress, kind="page", feed=feed, symbol=symbol,
                    sequence=len(pages) + 1, body=response.body, record_count=len(parsed),
                    first_timestamp=parsed[0]["open_time"], last_timestamp=parsed[-1]["open_time"],
                    endpoint=response.endpoint, path=response.path, params=params,
                    http_status=response.status, receipt_time_ms=response.receipt_time_ms,
                    server_time_ms=server_time, rate_weight_headers=response.rate_weight_headers)
                pages = progress["series"][feed][symbol]["pages"]
                cursor = parsed[-1]["open_time"] + window.interval_ms
            old_pages = old_progress["series"][feed][symbol]["pages"]
            old_by_first = {item["first_timestamp"]: item for item in old_pages}
            while cursor < window.end_ms_exclusive:
                old = old_by_first.get(cursor)
                if old is None:
                    raise ExtensionError(f"frozen {feed} has no page at {cursor}")
                _copy_public(store, progress, old_store, old, sequence=len(pages) + 1)
                pages = progress["series"][feed][symbol]["pages"]
                cursor = old["last_timestamp"] + window.interval_ms
    funding_start, funding_end = funding_window
    for symbol in config["symbols"]:
        pages = progress["series"]["funding_rate"][symbol]["pages"]
        if not pages:
            response, rows = get_client().get_funding_rate_page(
                symbol, funding_start, overlap - 1, config["funding_page_limit"])
            params = {"symbol": symbol, "startTime": funding_start,
                      "endTime": overlap - 1, "limit": config["funding_page_limit"]}
            parsed = feeds.validate_funding_page(
                rows, symbol=symbol, start_ms=funding_start, end_ms_exclusive=overlap)
            if (response.endpoint != "funding_rate" or response.method != "GET"
                    or response.path != "/fapi/v1/fundingRate"
                    or not 200 <= response.status < 300
                    or response.params != params or not parsed
                    or len(parsed) >= config["funding_page_limit"]
                    or _json_rows(response.body, "funding") != rows):
                raise ExtensionError(f"funding prefix is not a proven short terminal page for {symbol}")
            store.record_artifact(
                progress, kind="page", feed="funding_rate", symbol=symbol, sequence=1,
                body=response.body, record_count=len(parsed),
                first_timestamp=parsed[0]["timestamp"] if parsed else None,
                last_timestamp=parsed[-1]["timestamp"] if parsed else None,
                endpoint=response.endpoint, path=response.path, params=params,
                http_status=response.status, receipt_time_ms=response.receipt_time_ms,
                server_time_ms=server_time, rate_weight_headers=response.rate_weight_headers)
            pages = progress["series"]["funding_rate"][symbol]["pages"]
        if len(pages) == 1:
            old = old_progress["series"]["funding_rate"][symbol]["pages"][0]
            params = {"symbol": symbol, "startTime": overlap,
                      "endTime": funding_end - 1, "limit": config["funding_page_limit"]}
            _copy_public(store, progress, old_store, old, sequence=2, params=params)
    for feed in feeds.SNAPSHOT_FEEDS:
        for symbol in config["symbols"]:
            if progress["snapshots"][feed][symbol] is None:
                _copy_public(store, progress, old_store, old_progress["snapshots"][feed][symbol])
    verified = _public_verified(config, store, progress, old_store, old_progress)
    report = _feeds_report(config, store, verified)
    if report["state"] != "COMPLETE":
        raise ExtensionError("180d public feeds cannot close INCOMPLETE")
    store.write_quality_report(report)
    store.write_complete_manifest(
        _feeds_header(config, store, progress, verified, report, _git_head(base)), progress)
    return verify_public_feeds(output_root=Path(output_root), root=base)


def acquire_all(*, output_root: Path, root: Path | None = None,
                history_client=None, feeds_client=None) -> dict:
    base = (root or repo_root()).resolve()
    history_result = acquire_history(
        output_root=output_root, root=base, client=history_client)
    feeds_result = acquire_public_feeds(
        output_root=output_root, root=base, client=feeds_client)
    return {"history": history_result, "public_feeds": feeds_result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="B2 180-day public extension")
    parser.add_argument("action", choices=("acquire", "verify"))
    parser.add_argument("--output-root", default=str(repo_root() / DEFAULT_OUTPUT_REL))
    args = parser.parse_args(argv)
    try:
        if args.action == "acquire":
            result = acquire_all(output_root=Path(args.output_root))
        else:
            result = {"history": verify_history(output_root=Path(args.output_root)),
                      "public_feeds": verify_public_feeds(output_root=Path(args.output_root))}
        for key in ("history", "public_feeds"):
            print(f"{key}_dataset_id={result[key]['dataset_id']}")
            print(f"{key}_manifest_sha256={result[key]['manifest_sha256']}")
        return 0
    except Exception as exc:
        print(f"B2 180D FAIL: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
