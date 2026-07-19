"""Causal 15-minute analytic dataset built only from verified B2 artifacts."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

from b2data import artifacts as b2art
from b2data import cli as b2cli
from b2data import public_feeds as feeds


CONFIG_RELATIVE = "configs/track_b/b34_backtester_v1.0.json"
SCHEMA_RELATIVE = "schemas/track_b_b34_backtester.schema.json"
HISTORY_CONFIG_RELATIVE = "configs/track_b/b2_history_v1.0.json"
FEEDS_CONFIG_RELATIVE = "configs/track_b/b2_public_feeds_v1.0.json"

ANALYTIC_COLUMNS = [
    "symbol", "bar_open_ms", "bar_close_ms", "decision_time_ms",
    "open", "high", "low", "close", "volume", "quote_volume", "trade_count",
    "mark_open", "mark_high", "mark_low", "mark_close",
    "index_open", "index_high", "index_low", "index_close", "basis_close",
    "funding_rate_applied", "funding_event_count", "funding_events",
    "source_bar_count", "is_complete", "split_label",
]


class B34Error(RuntimeError):
    """Base error for fail-closed B34 operations."""


class ConfigError(B34Error):
    pass


class SourceIntegrityError(B34Error):
    pass


class AnalyticIntegrityError(B34Error):
    pass


class OutputConflictError(B34Error):
    pass


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _load_object(path: Path, label: str) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise ConfigError(f"invalid {label}: {exc}") from None
    if not isinstance(value, dict):
        raise ConfigError(f"invalid {label}: expected object")
    return value


def load_config_and_schema(root: Path | None = None) -> tuple[dict, dict]:
    base = (root or repo_root()).resolve()
    config = _load_object(base / CONFIG_RELATIVE, "B34 config")
    schema = _load_object(base / SCHEMA_RELATIVE, "B34 schema")
    errors = b2art.validate_json_schema(config, schema)
    if errors:
        raise ConfigError("B34 config/schema mismatch: " + "; ".join(errors))
    return config, schema


def _decimal(value, label: str, *, positive: bool = False,
             nonnegative: bool = False) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise AnalyticIntegrityError(f"{label} is not decimal") from None
    if not result.is_finite():
        raise AnalyticIntegrityError(f"{label} is not finite")
    if positive and result <= 0:
        raise AnalyticIntegrityError(f"{label} must be positive")
    if nonnegative and result < 0:
        raise AnalyticIntegrityError(f"{label} must be nonnegative")
    return result


def decimal_text(value: Decimal) -> str:
    if not value.is_finite():
        raise AnalyticIntegrityError("cannot serialize non-finite decimal")
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if text in {"", "-0"}:
        return "0"
    return text


def _safe_relative(base: Path, relative: str) -> Path:
    candidate = Path(relative)
    if (not relative or candidate.is_absolute() or ".." in candidate.parts
            or "\\" in relative):
        raise SourceIntegrityError(f"unsafe relative artifact path: {relative!r}")
    resolved = (base / candidate).resolve()
    try:
        resolved.relative_to(base.resolve())
    except ValueError:
        raise SourceIntegrityError(f"artifact path escapes dataset: {relative!r}") from None
    return resolved


def verify_manifest_artifacts(manifest_path: Path, expected_dataset_id: str) -> dict:
    """Small reusable manifest verifier used by tests and defense in depth."""
    manifest = _load_object(manifest_path, "dataset manifest")
    if manifest.get("dataset_id") != expected_dataset_id or manifest.get("state") != "COMPLETE":
        raise SourceIntegrityError("dataset manifest ID/state incompatible")
    listed = manifest.get("artifacts")
    if not isinstance(listed, list) or not listed:
        raise SourceIntegrityError("dataset manifest artifact list invalid")
    base = manifest_path.parent
    seen: set[str] = set()
    for item in listed:
        if not isinstance(item, dict):
            raise SourceIntegrityError("dataset manifest artifact entry invalid")
        relative = item.get("relative_path")
        if not isinstance(relative, str) or relative in seen:
            raise SourceIntegrityError("dataset manifest path invalid or duplicated")
        seen.add(relative)
        target = _safe_relative(base, relative)
        if not target.is_file():
            raise SourceIntegrityError(f"dataset artifact missing: {relative}")
        if target.stat().st_size != item.get("byte_size"):
            raise SourceIntegrityError(f"dataset artifact size mismatch: {relative}")
        if b2art.sha256_file(target) != item.get("sha256"):
            raise SourceIntegrityError(f"dataset artifact hash mismatch: {relative}")
    actual = {
        path.relative_to(base).as_posix() for path in base.rglob("*")
        if path.is_file() and path != manifest_path
    }
    if actual != seen:
        raise SourceIntegrityError("dataset manifest/filesystem artifact sets differ")
    return manifest


def _load_page_rows(dataset_dir: Path, pages: list[dict], raw: dict[str, bytes] | None = None) -> list:
    result: list = []
    for metadata in pages:
        relative = metadata["relative_path"]
        try:
            body = raw[relative] if raw is not None else _safe_relative(dataset_dir, relative).read_bytes()
            rows = json.loads(body.decode("utf-8"))
        except (KeyError, OSError, UnicodeDecodeError, ValueError) as exc:
            raise SourceIntegrityError(f"cannot read verified raw page {relative}: {exc}") from None
        if not isinstance(rows, list):
            raise SourceIntegrityError(f"verified raw page is not a list: {relative}")
        result.extend(rows)
    return result


def parse_kline_rows(rows: list, *, source: str, with_volume: bool) -> list[dict]:
    parsed: list[dict] = []
    for index, row in enumerate(rows):
        if not isinstance(row, list) or len(row) < (9 if with_volume else 7):
            raise AnalyticIntegrityError(f"{source} malformed row {index}")
        open_ms = row[0]
        close_ms = row[6]
        if (not isinstance(open_ms, int) or isinstance(open_ms, bool)
                or not isinstance(close_ms, int) or isinstance(close_ms, bool)):
            raise AnalyticIntegrityError(f"{source} timestamp is not integer at row {index}")
        item = {
            "open_time": open_ms,
            "close_time": close_ms,
            "open": _decimal(row[1], f"{source}.open[{index}]", positive=True),
            "high": _decimal(row[2], f"{source}.high[{index}]", positive=True),
            "low": _decimal(row[3], f"{source}.low[{index}]", positive=True),
            "close": _decimal(row[4], f"{source}.close[{index}]", positive=True),
        }
        if item["high"] < max(item["open"], item["close"], item["low"]):
            raise AnalyticIntegrityError(f"{source} high incoherent at row {index}")
        if item["low"] > min(item["open"], item["close"], item["high"]):
            raise AnalyticIntegrityError(f"{source} low incoherent at row {index}")
        if with_volume:
            item.update({
                "volume": _decimal(row[5], f"{source}.volume[{index}]", nonnegative=True),
                "quote_volume": _decimal(row[7], f"{source}.quote_volume[{index}]", nonnegative=True),
                "trade_count": row[8],
            })
            if not isinstance(item["trade_count"], int) or isinstance(item["trade_count"], bool) or item["trade_count"] < 0:
                raise AnalyticIntegrityError(f"{source} trade_count invalid at row {index}")
        parsed.append(item)
    return parsed


def parse_funding_rows(rows: list, *, symbol: str, start_ms: int,
                       end_ms_exclusive: int) -> list[dict]:
    parsed: list[dict] = []
    previous: int | None = None
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or row.get("symbol") != symbol:
            raise AnalyticIntegrityError(f"funding row/symbol invalid at {index}")
        timestamp = row.get("fundingTime")
        if (not isinstance(timestamp, int) or isinstance(timestamp, bool)
                or not start_ms <= timestamp < end_ms_exclusive):
            raise AnalyticIntegrityError(f"funding timestamp invalid at {index}")
        if previous is not None and timestamp <= previous:
            kind = "duplicate" if timestamp == previous else "ordering"
            raise AnalyticIntegrityError(f"funding {kind} error at {index}")
        previous = timestamp
        parsed.append({
            "timestamp": timestamp,
            "rate": _decimal(row.get("fundingRate"), f"funding.rate[{index}]"),
        })
    return parsed


def _verify_sequence(rows: list[dict], *, source: str, start_ms: int,
                     end_ms_exclusive: int, interval_ms: int) -> None:
    expected_count = (end_ms_exclusive - start_ms) // interval_ms
    if len(rows) != expected_count:
        raise AnalyticIntegrityError(
            f"{source} count mismatch: {len(rows)} != {expected_count}")
    expected = start_ms
    previous: int | None = None
    for index, row in enumerate(rows):
        current = row["open_time"]
        if previous is not None and current == previous:
            raise AnalyticIntegrityError(f"{source} duplicate at row {index}")
        if previous is not None and current < previous:
            raise AnalyticIntegrityError(f"{source} ordering error at row {index}")
        if current != expected:
            raise AnalyticIntegrityError(f"{source} gap/extra at row {index}: {current} != {expected}")
        if row["close_time"] != current + interval_ms - 1:
            raise AnalyticIntegrityError(f"{source} close timestamp invalid at row {index}")
        previous = current
        expected += interval_ms


def split_label(config: dict, timestamp: int) -> str:
    matches = [entry["label"] for entry in config["splits"]
               if entry["start_ms"] <= timestamp < entry["end_ms_exclusive"]]
    if len(matches) != 1:
        raise AnalyticIntegrityError(f"timestamp belongs to {len(matches)} splits: {timestamp}")
    return matches[0]


def aggregate_symbol(symbol: str, trade: list[dict], mark: list[dict],
                     index: list[dict], funding: list[dict], config: dict) -> list[dict]:
    window = config["window"]
    start_ms = window["start_ms"]
    end_ms = window["end_ms_exclusive"]
    source_ms = config["source_interval_ms"]
    interval_ms = config["interval_ms"]
    source_count = config["aggregation"]["source_bars_per_decision_bar"]
    for name, rows in (("trade_ohlcv", trade), ("mark_price", mark), ("index_price", index)):
        _verify_sequence(rows, source=f"{symbol}.{name}", start_ms=start_ms,
                         end_ms_exclusive=end_ms, interval_ms=source_ms)
    if interval_ms != source_ms * source_count:
        raise ConfigError("aggregation interval/source count mismatch")
    funding_index = 0
    output: list[dict] = []
    for offset in range(0, len(trade), source_count):
        trade_group = trade[offset:offset + source_count]
        mark_group = mark[offset:offset + source_count]
        index_group = index[offset:offset + source_count]
        if len(trade_group) != source_count or len(mark_group) != source_count or len(index_group) != source_count:
            raise AnalyticIntegrityError(f"{symbol} incomplete 15m block")
        bar_open = trade_group[0]["open_time"]
        decision_time = bar_open + interval_ms
        events: list[dict] = []
        while funding_index < len(funding) and funding[funding_index]["timestamp"] < bar_open:
            raise AnalyticIntegrityError(f"{symbol} funding event precedes current bar")
        while funding_index < len(funding) and funding[funding_index]["timestamp"] < decision_time:
            event = funding[funding_index]
            events.append(event)
            funding_index += 1
        mark_close = mark_group[-1]["close"]
        index_close = index_group[-1]["close"]
        serialized_events = [[event["timestamp"], decimal_text(event["rate"])] for event in events]
        output.append({
            "symbol": symbol,
            "bar_open_ms": bar_open,
            "bar_close_ms": decision_time - 1,
            "decision_time_ms": decision_time,
            "open": decimal_text(trade_group[0]["open"]),
            "high": decimal_text(max(row["high"] for row in trade_group)),
            "low": decimal_text(min(row["low"] for row in trade_group)),
            "close": decimal_text(trade_group[-1]["close"]),
            "volume": decimal_text(sum((row["volume"] for row in trade_group), Decimal("0"))),
            "quote_volume": decimal_text(sum((row["quote_volume"] for row in trade_group), Decimal("0"))),
            "trade_count": sum(row["trade_count"] for row in trade_group),
            "mark_open": decimal_text(mark_group[0]["open"]),
            "mark_high": decimal_text(max(row["high"] for row in mark_group)),
            "mark_low": decimal_text(min(row["low"] for row in mark_group)),
            "mark_close": decimal_text(mark_close),
            "index_open": decimal_text(index_group[0]["open"]),
            "index_high": decimal_text(max(row["high"] for row in index_group)),
            "index_low": decimal_text(min(row["low"] for row in index_group)),
            "index_close": decimal_text(index_close),
            "basis_close": decimal_text(mark_close / index_close - Decimal("1")),
            "funding_rate_applied": decimal_text(sum((event["rate"] for event in events), Decimal("0"))),
            "funding_event_count": len(events),
            "funding_events": json.dumps(serialized_events, ensure_ascii=True, separators=(",", ":")),
            "source_bar_count": source_count,
            "is_complete": "true",
            "split_label": split_label(config, bar_open),
        })
    if funding_index != len(funding):
        raise AnalyticIntegrityError(f"{symbol} funding events remain outside analytic window")
    expected = window["expected_analytic_bars_per_symbol"]
    if len(output) != expected:
        raise AnalyticIntegrityError(f"{symbol} analytic count mismatch: {len(output)} != {expected}")
    return output


def _schema_sha256(schema: dict) -> str:
    return hashlib.sha256(b2art.canonical_json_bytes(schema)).hexdigest()


def analytic_dataset_id(config: dict, schema: dict) -> str:
    identity = {
        "source_dataset_ids": [
            config["source_datasets"]["history_dataset_id"],
            config["source_datasets"]["public_feeds_dataset_id"],
        ],
        "symbols": config["symbols"],
        "window": config["window"],
        "source_interval": config["source_interval"],
        "decision_interval": config["decision_interval"],
        "config_schema_version": config["schema_version"],
        "schema_sha256": _schema_sha256(schema),
        "aggregation": config["aggregation"],
        "split_boundaries": config["splits"],
    }
    digest = hashlib.sha256(b2art.canonical_json_bytes(identity)).hexdigest()[:20]
    return f"b34_analytic_{digest}"


def verify_b2_sources(config: dict, root: Path | None = None) -> dict:
    """Invoke both existing integral B2 verifiers, then parse their verified raw."""
    base = (root or repo_root()).resolve()
    b2_root = base / config["source_datasets"]["root_relative"]
    history_config = _load_object(base / HISTORY_CONFIG_RELATIVE, "B2 history config")
    history_window = b2cli.history_window_from_config(history_config)
    history_store = b2art.HistoryDatasetStore(b2_root, history_config)
    expected_history_id = config["source_datasets"]["history_dataset_id"]
    if history_store.dataset_id != expected_history_id:
        raise SourceIntegrityError("B2.2 dataset ID differs from B34 config")
    history_manifest = history_store.verified_complete_manifest(history_window)
    if history_manifest is None:
        raise SourceIntegrityError("B2.2 COMPLETE manifest missing")
    history_progress = history_store.load_progress()
    history_store.assert_exact_registered_pages(history_progress)

    feeds_config = _load_object(base / FEEDS_CONFIG_RELATIVE, "B2 public feeds config")
    kline_window, funding_window = feeds.windows_from_config(feeds_config)
    feeds_store = b2art.PublicFeedsDatasetStore(b2_root, feeds_config)
    expected_feeds_id = config["source_datasets"]["public_feeds_dataset_id"]
    if feeds_store.dataset_id != expected_feeds_id:
        raise SourceIntegrityError("B2.3a dataset ID differs from B34 config")
    feeds_progress = feeds_store.load_progress()
    verified_feeds = feeds.verify_progress(
        feeds_config, feeds_store, feeds_progress, kline_window, funding_window)
    feeds_report = feeds.quality_report(
        feeds_config, verified_feeds, kline_window, funding_window)
    feeds_header = feeds.manifest_header(
        feeds_config, feeds_store, feeds_progress, verified_feeds, feeds_report)
    feeds_manifest = feeds_store.verified_complete_manifest(
        feeds_progress, feeds_report, feeds_header)
    if feeds_manifest is None:
        raise SourceIntegrityError("B2.3a COMPLETE manifest missing")

    expected_symbols = config["symbols"]
    window = config["window"]
    if (history_config["symbols"] != expected_symbols
            or feeds_config["symbols"] != expected_symbols
            or history_window.start_ms != window["start_ms"]
            or history_window.end_ms_exclusive != window["end_ms_exclusive"]
            or kline_window.start_ms != window["start_ms"]
            or kline_window.end_ms_exclusive != window["end_ms_exclusive"]
            or funding_window != (window["start_ms"], window["end_ms_exclusive"])):
        raise SourceIntegrityError("B2 source symbols/window incompatible with B34")

    feeds_raw = feeds_store.verified_raw(feeds_progress)
    trade: dict[str, list[dict]] = {}
    mark: dict[str, list[dict]] = {}
    index: dict[str, list[dict]] = {}
    funding: dict[str, list[dict]] = {}
    for symbol in expected_symbols:
        trade_rows = _load_page_rows(
            history_store.dataset_dir, history_progress["symbols"][symbol]["pages"])
        mark_rows = _load_page_rows(
            feeds_store.dataset_dir,
            feeds_progress["series"]["mark_price_klines"][symbol]["pages"], feeds_raw)
        index_rows = _load_page_rows(
            feeds_store.dataset_dir,
            feeds_progress["series"]["index_price_klines"][symbol]["pages"], feeds_raw)
        funding_rows = _load_page_rows(
            feeds_store.dataset_dir,
            feeds_progress["series"]["funding_rate"][symbol]["pages"], feeds_raw)
        trade[symbol] = parse_kline_rows(trade_rows, source=f"{symbol}.trade", with_volume=True)
        mark[symbol] = parse_kline_rows(mark_rows, source=f"{symbol}.mark", with_volume=False)
        index[symbol] = parse_kline_rows(index_rows, source=f"{symbol}.index", with_volume=False)
        funding[symbol] = parse_funding_rows(
            funding_rows, symbol=symbol, start_ms=window["start_ms"],
            end_ms_exclusive=window["end_ms_exclusive"])
        expected_source = window["expected_source_bars_per_symbol"]
        if not all(len(series[symbol]) == expected_source for series in (trade, mark, index)):
            raise SourceIntegrityError(f"B2 source count mismatch for {symbol}")
    return {
        "trade": trade,
        "mark": mark,
        "index": index,
        "funding": funding,
        "history_manifest": history_manifest,
        "history_manifest_sha256": b2art.sha256_file(history_store.manifest_path),
        "feeds_manifest": feeds_manifest,
        "feeds_manifest_sha256": b2art.sha256_file(feeds_store.manifest_path),
    }


def csv_bytes(rows: list[dict], columns: list[str]) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n", extrasaction="raise")
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return stream.getvalue().encode("utf-8")


def _split_manifest(config: dict, rows_by_symbol: dict[str, list[dict]]) -> dict:
    result = []
    for split in config["splits"]:
        label = split["label"]
        selected = [row for symbol in config["symbols"] for row in rows_by_symbol[symbol]
                    if row["split_label"] == label]
        per_symbol = {symbol: sum(row["split_label"] == label for row in rows_by_symbol[symbol])
                      for symbol in config["symbols"]}
        expected_each = split["expected_bars_per_symbol"]
        if set(per_symbol.values()) != {expected_each}:
            raise AnalyticIntegrityError(f"split {label} count mismatch: {per_symbol}")
        result.append({
            "label": label,
            "start_ms": split["start_ms"],
            "end_ms_exclusive": split["end_ms_exclusive"],
            "first_bar_open_ms": min(int(row["bar_open_ms"]) for row in selected),
            "last_bar_open_ms": max(int(row["bar_open_ms"]) for row in selected),
            "bars_per_symbol": per_symbol,
            "total_bars": len(selected),
            "economic_consumption_allowed": split["economic_consumption_allowed"],
        })
    return {"schema": "track-b-b34-splits-v1", "state": "COMPLETE", "splits": result}


def _quality_report(config: dict, rows_by_symbol: dict[str, list[dict]], sources: dict) -> dict:
    symbols = {}
    total = 0
    split_counts: Counter[str] = Counter()
    for symbol in config["symbols"]:
        rows = rows_by_symbol[symbol]
        total += len(rows)
        split_counts.update(row["split_label"] for row in rows)
        symbols[symbol] = {
            "bar_count": len(rows),
            "first_bar_open_ms": rows[0]["bar_open_ms"],
            "last_bar_open_ms": rows[-1]["bar_open_ms"],
            "funding_event_count": sum(int(row["funding_event_count"]) for row in rows),
            "source_bars_per_bar": 15,
            "gaps": 0,
            "duplicates": 0,
            "ordering_errors": 0,
            "incomplete_bars": 0,
        }
    return {
        "schema": "track-b-b34-quality-v1",
        "state": "COMPLETE",
        "input_dataset_ids": {
            "history": config["source_datasets"]["history_dataset_id"],
            "public_feeds": config["source_datasets"]["public_feeds_dataset_id"],
        },
        "input_manifest_sha256": {
            "history": sources["history_manifest_sha256"],
            "public_feeds": sources["feeds_manifest_sha256"],
        },
        "symbols": symbols,
        "total_bars": total,
        "split_counts": dict(sorted(split_counts.items())),
        "gaps": 0,
        "duplicates": 0,
        "ordering_errors": 0,
        "incomplete_bars": 0,
    }


def build_analytic_dataset(*, output_root: Path, root: Path | None = None,
                           source_bundle: dict | None = None) -> dict:
    base = (root or repo_root()).resolve()
    config, schema = load_config_and_schema(base)
    sources = source_bundle if source_bundle is not None else verify_b2_sources(config, base)
    rows_by_symbol = {
        symbol: aggregate_symbol(symbol, sources["trade"][symbol], sources["mark"][symbol],
                                 sources["index"][symbol], sources["funding"][symbol], config)
        for symbol in config["symbols"]
    }
    dataset_id = analytic_dataset_id(config, schema)
    dataset_dir = Path(output_root).resolve() / "analytic" / dataset_id
    if dataset_dir.exists():
        raise OutputConflictError(f"analytic dataset exists; overwrite forbidden: {dataset_id}")
    dataset_dir.mkdir(parents=True, exist_ok=False)
    artifacts: list[dict] = []

    def publish(relative: str, body: bytes) -> None:
        target = _safe_relative(dataset_dir, relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        b2art.atomic_create_bytes(target, body)
        artifacts.append({
            "relative_path": relative,
            "byte_size": len(body),
            "sha256": hashlib.sha256(body).hexdigest(),
        })

    for symbol in config["symbols"]:
        publish(f"bars/{symbol}_15m.csv", csv_bytes(rows_by_symbol[symbol], ANALYTIC_COLUMNS))
    split_manifest = _split_manifest(config, rows_by_symbol)
    quality = _quality_report(config, rows_by_symbol, sources)
    publish("quality_report.json", b2art.canonical_json_bytes(quality))
    publish("split_manifest.json", b2art.canonical_json_bytes(split_manifest))
    manifest = {
        "schema": "track-b-b34-analytic-manifest-v1",
        "state": "COMPLETE",
        "analytic_dataset_id": dataset_id,
        "config_sha256": hashlib.sha256(b2art.canonical_json_bytes(config)).hexdigest(),
        "schema_sha256": _schema_sha256(schema),
        "source_dataset_ids": config["source_datasets"],
        "symbols": config["symbols"],
        "window": config["window"],
        "decision_interval": config["decision_interval"],
        "artifacts": sorted(artifacts, key=lambda item: item["relative_path"]),
    }
    b2art.atomic_create_bytes(dataset_dir / "analytic_manifest.json", b2art.canonical_json_bytes(manifest))
    verified = verify_analytic_dataset(output_root=output_root, root=base)
    return {
        "analytic_dataset_id": dataset_id,
        "dataset_dir": dataset_dir,
        "quality_report": quality,
        "split_manifest": split_manifest,
        "manifest": verified["manifest"],
        "manifest_sha256": verified["manifest_sha256"],
        "rows_by_symbol": rows_by_symbol,
    }


def verify_analytic_dataset(*, output_root: Path, root: Path | None = None) -> dict:
    base = (root or repo_root()).resolve()
    config, schema = load_config_and_schema(base)
    dataset_id = analytic_dataset_id(config, schema)
    dataset_dir = Path(output_root).resolve() / "analytic" / dataset_id
    manifest_path = dataset_dir / "analytic_manifest.json"
    manifest = _load_object(manifest_path, "analytic manifest")
    if (manifest.get("schema") != "track-b-b34-analytic-manifest-v1"
            or manifest.get("state") != "COMPLETE"
            or manifest.get("analytic_dataset_id") != dataset_id
            or manifest.get("config_sha256") != hashlib.sha256(b2art.canonical_json_bytes(config)).hexdigest()
            or manifest.get("schema_sha256") != _schema_sha256(schema)):
        raise AnalyticIntegrityError("analytic manifest metadata incompatible")
    listed = manifest.get("artifacts")
    if not isinstance(listed, list):
        raise AnalyticIntegrityError("analytic manifest artifacts invalid")
    expected_paths: set[str] = set()
    for item in listed:
        if not isinstance(item, dict) or set(item) != {"relative_path", "byte_size", "sha256"}:
            raise AnalyticIntegrityError("analytic manifest artifact entry invalid")
        relative = item["relative_path"]
        target = _safe_relative(dataset_dir, relative)
        if relative in expected_paths or not target.is_file():
            raise AnalyticIntegrityError(f"analytic artifact missing/duplicate: {relative}")
        expected_paths.add(relative)
        if target.stat().st_size != item["byte_size"] or b2art.sha256_file(target) != item["sha256"]:
            raise AnalyticIntegrityError(f"analytic artifact hash/size mismatch: {relative}")
    required = {"quality_report.json", "split_manifest.json"} | {
        f"bars/{symbol}_15m.csv" for symbol in config["symbols"]}
    if expected_paths != required:
        raise AnalyticIntegrityError("analytic artifact set incompatible")
    actual = {path.relative_to(dataset_dir).as_posix() for path in dataset_dir.rglob("*") if path.is_file()}
    if actual != expected_paths | {"analytic_manifest.json"}:
        raise AnalyticIntegrityError("analytic filesystem contains missing or extra files")

    rows_by_symbol: dict[str, list[dict]] = {}
    for symbol in config["symbols"]:
        path = dataset_dir / f"bars/{symbol}_15m.csv"
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames != ANALYTIC_COLUMNS:
                raise AnalyticIntegrityError(f"analytic CSV columns incompatible for {symbol}")
            rows = list(reader)
        if len(rows) != config["window"]["expected_analytic_bars_per_symbol"]:
            raise AnalyticIntegrityError(f"analytic CSV count mismatch for {symbol}")
        expected_open = config["window"]["start_ms"]
        counts: Counter[str] = Counter()
        for row in rows:
            open_ms = int(row["bar_open_ms"])
            if (row["symbol"] != symbol or open_ms != expected_open
                    or int(row["bar_close_ms"]) != open_ms + config["interval_ms"] - 1
                    or int(row["decision_time_ms"]) != open_ms + config["interval_ms"]
                    or int(row["source_bar_count"]) != 15 or row["is_complete"] != "true"):
                raise AnalyticIntegrityError(f"analytic CSV structural mismatch for {symbol}")
            if row["split_label"] != split_label(config, open_ms):
                raise AnalyticIntegrityError(f"analytic split mismatch for {symbol}")
            events = json.loads(row["funding_events"])
            if not isinstance(events, list) or len(events) != int(row["funding_event_count"]):
                raise AnalyticIntegrityError(f"analytic funding metadata mismatch for {symbol}")
            if decimal_text(sum((_decimal(event[1], "funding event") for event in events), Decimal("0"))) != row["funding_rate_applied"]:
                raise AnalyticIntegrityError(f"analytic funding sum mismatch for {symbol}")
            basis = _decimal(row["mark_close"], "mark_close", positive=True) / _decimal(
                row["index_close"], "index_close", positive=True) - Decimal("1")
            if decimal_text(basis) != row["basis_close"]:
                raise AnalyticIntegrityError(f"analytic basis mismatch for {symbol}")
            counts[row["split_label"]] += 1
            expected_open += config["interval_ms"]
        expected_counts = {entry["label"]: entry["expected_bars_per_symbol"] for entry in config["splits"]}
        if dict(counts) != expected_counts:
            raise AnalyticIntegrityError(f"analytic split counts mismatch for {symbol}")
        rows_by_symbol[symbol] = rows
    quality = _load_object(dataset_dir / "quality_report.json", "quality report")
    split_manifest = _load_object(dataset_dir / "split_manifest.json", "split manifest")
    if quality.get("state") != "COMPLETE" or quality.get("total_bars") != 5760:
        raise AnalyticIntegrityError("quality report is not COMPLETE/exact")
    if split_manifest.get("state") != "COMPLETE":
        raise AnalyticIntegrityError("split manifest is not COMPLETE")
    return {
        "analytic_dataset_id": dataset_id,
        "dataset_dir": dataset_dir,
        "manifest": manifest,
        "manifest_sha256": b2art.sha256_file(manifest_path),
        "quality_report": quality,
        "split_manifest": split_manifest,
        "rows_by_symbol": rows_by_symbol,
    }
