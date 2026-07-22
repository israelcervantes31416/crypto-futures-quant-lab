"""B2.3b resumable public aggTrades archive (Binance Data Vision).

Structural, data-only Track B increment. Downloads, checksum-verifies and
aggregates the *official public* aggTrades archives published on Binance Data
Vision into canonical one-minute microstructure CSVs, and reconciles those
CSVs against the already-verified B2 1m history as an independent authority.

This module contains no signals, strategy, backtest, screen, economic metric,
P&L, drawdown, Sharpe, OOS consumption, credential, private endpoint or order
flow. The historical public REST aggTrades path is deliberately NOT used for
the history; only the Data Vision archive is authoritative (frozen source).

Only the Python standard library is used. Network transport is injected so the
whole contract is exercised offline; a real acquisition streams to a temporary
``.part`` file, verifies the official SHA-256 checksum and renames atomically.
"""
from __future__ import annotations

import contextlib
import io
import itertools
import json
import re
import time
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

from . import artifacts

CONFIG_REL = "configs/track_b/b2_aggtrades_180d_v1.0.json"
SCHEMA_REL = "schemas/track_b_b2_aggtrades_180d.schema.json"
DEFAULT_OUTPUT_REL = "data/track_b/b2/aggtrades"

MINUTE_MS = 60_000
GIB = 1 << 30

# Canonical aggTrades CSV schema (exactly seven columns, in this order).
AGGTRADES_COLUMNS = [
    "agg_trade_id", "price", "quantity", "first_trade_id",
    "last_trade_id", "transact_time", "is_buyer_maker",
]
AGGTRADES_HEADER = ",".join(AGGTRADES_COLUMNS)

# Canonical one-minute microstructure columns (exactly twenty-five, in order).
MICRO_COLUMNS = [
    "symbol", "minute_open_ms", "first_event_ms", "last_event_ms",
    "first_agg_trade_id", "last_agg_trade_id", "agg_event_count",
    "constituent_trade_span_count", "open", "high", "low", "close", "vwap",
    "total_base_qty", "total_quote_qty", "taker_buy_base_qty",
    "taker_sell_base_qty", "taker_buy_quote_qty", "taker_sell_quote_qty",
    "signed_base_qty", "signed_quote_qty", "quote_imbalance",
    "side_switch_count", "max_event_base_qty", "max_event_quote_qty",
]

# Deterministic quantization for the two derived ratios (frozen in the config).
_QUANTIZE = Decimal("0.000000000001")  # 1e-12
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_SHA40 = re.compile(r"^[0-9a-f]{40}$")
_DATA_VISION_HOST = "data.binance.vision"


class AggTradesError(RuntimeError):
    """Fail-closed error for the aggTrades archive contract."""


class ConfigError(AggTradesError):
    pass


class SourceError(AggTradesError):
    """Download, checksum, ZIP or transport integrity failure."""


class SchemaError(AggTradesError):
    """A CSV does not match the accepted seven-column aggTrades schema."""


class RowError(AggTradesError):
    """A single aggTrades row violates the fail-closed row contract."""


class WindowError(AggTradesError):
    """Minute coverage or window filtering is inconsistent."""


class ReconciliationError(AggTradesError):
    """OHLC / base-volume / quote-volume reconciliation failed (DATA_MISMATCH)."""


# --------------------------------------------------------------------------- #
# Canonical serialization
# --------------------------------------------------------------------------- #
def dec(value, label: str, *, positive: bool = False, nonnegative: bool = False) -> Decimal:
    """Parse a finite Decimal from a raw CSV field, fail-closed."""
    if isinstance(value, Decimal):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = Decimal(value)
        except InvalidOperation:
            raise RowError(f"{label}: not a finite decimal: {value!r}") from None
    else:
        raise RowError(f"{label}: decimal must come from text, got {type(value).__name__}")
    if not parsed.is_finite():
        raise RowError(f"{label}: non-finite decimal")
    if positive and parsed <= 0:
        raise RowError(f"{label}: must be strictly positive")
    if nonnegative and parsed < 0:
        raise RowError(f"{label}: must be non-negative")
    return parsed


def dec_str(value: Decimal) -> str:
    """Canonical fixed-point string depending only on the numeric value."""
    if value == 0:
        return "0"
    return format(value.normalize(), "f")


def _int(value: str, label: str) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"\d+", value):
        raise RowError(f"{label}: not a non-negative integer: {value!r}")
    return int(value)


# --------------------------------------------------------------------------- #
# Config / schema
# --------------------------------------------------------------------------- #
def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _load_json(path: Path, label: str) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise ConfigError(f"invalid {label}: {exc}") from None
    if not isinstance(value, dict):
        raise ConfigError(f"invalid {label}: expected an object")
    return value


def load_config_and_schema(root: Path | None = None) -> tuple[dict, dict]:
    base = (root or repo_root()).resolve()
    config = _load_json(base / CONFIG_REL, "aggTrades 180d config")
    schema = _load_json(base / SCHEMA_REL, "aggTrades 180d schema")
    errors = artifacts.validate_json_schema(config, schema)
    if errors:
        raise ConfigError("aggTrades config/schema mismatch: " + "; ".join(errors))
    _assert_window_coherent(config)
    return config, schema


def _assert_window_coherent(config: dict) -> None:
    window = config["window"]
    start, end = window["start_ms"], window["end_ms_exclusive"]
    if window["minute_ms"] != MINUTE_MS or start % MINUTE_MS or end % MINUTE_MS:
        raise ConfigError("aggTrades window must be minute-aligned")
    if end <= start:
        raise ConfigError("aggTrades window is empty")
    minutes = (end - start) // MINUTE_MS
    if minutes != window["expected_minutes_per_symbol"]:
        raise ConfigError("aggTrades window minute count is inconsistent")
    monthly = config["monthly_periods"]
    daily = config["daily_periods"]
    per_symbol = len(monthly) + len(daily)
    if per_symbol != config["expected_archives_per_symbol"]:
        raise ConfigError("aggTrades archive count per symbol is inconsistent")
    if per_symbol * len(config["symbols"]) != config["expected_archives_total"]:
        raise ConfigError("aggTrades total archive count is inconsistent")


# --------------------------------------------------------------------------- #
# Expected inventory
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class ArchiveEntry:
    symbol: str
    kind: str          # "monthly" | "daily"
    period: str        # "YYYY-MM" | "YYYY-MM-DD"
    zip_rel_url: str
    checksum_rel_url: str
    zip_name: str
    checksum_name: str
    period_start_ms: int
    period_end_ms_exclusive: int


def _period_bounds(kind: str, period: str) -> tuple[int, int]:
    from datetime import datetime, timedelta, timezone
    if kind == "monthly":
        year, month = (int(part) for part in period.split("-"))
        start = datetime(year, month, 1, tzinfo=timezone.utc)
        end = (datetime(year + 1, 1, 1, tzinfo=timezone.utc) if month == 12
               else datetime(year, month + 1, 1, tzinfo=timezone.utc))
    else:
        start = datetime.strptime(period, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        end = start + timedelta(days=1)
    return int(start.timestamp() * 1000), int(end.timestamp() * 1000)


def expected_inventory(config: dict) -> list[ArchiveEntry]:
    source = config["source"]
    monthly_tpl = source["monthly_path_template"]
    daily_tpl = source["daily_path_template"]
    checksum_suffix = source["checksum_suffix"]
    entries: list[ArchiveEntry] = []
    for symbol in config["symbols"]:
        for kind, periods, tpl in (
                ("monthly", config["monthly_periods"], monthly_tpl),
                ("daily", config["daily_periods"], daily_tpl)):
            for period in periods:
                rel = tpl.format(symbol=symbol, period=period)
                if rel.startswith("/") or ".." in rel.split("/"):
                    raise ConfigError(f"unsafe archive path template result: {rel}")
                zip_name = rel.rsplit("/", 1)[-1]
                start, end = _period_bounds(kind, period)
                entries.append(ArchiveEntry(
                    symbol=symbol, kind=kind, period=period, zip_rel_url=rel,
                    checksum_rel_url=rel + checksum_suffix, zip_name=zip_name,
                    checksum_name=zip_name + checksum_suffix,
                    period_start_ms=start, period_end_ms_exclusive=end))
    if len(entries) != config["expected_archives_total"]:
        raise ConfigError("expected inventory size mismatch")
    return entries


def parse_checksum_file(text: str, expected_zip_name: str) -> str:
    """Parse a Binance ``*.CHECKSUM`` (``<sha256>  <filename>``), fail-closed."""
    stripped = text.strip()
    if not stripped:
        raise SourceError("empty checksum file")
    parts = stripped.split()
    if len(parts) < 1:
        raise SourceError("malformed checksum file")
    digest = parts[0].lower()
    if not _SHA256.fullmatch(digest):
        raise SourceError(f"checksum file has no valid SHA-256: {parts[0]!r}")
    if len(parts) >= 2:
        name = parts[-1].rsplit("/", 1)[-1]
        if name != expected_zip_name:
            raise SourceError(f"checksum filename mismatch: {name!r} != {expected_zip_name!r}")
    return digest


# --------------------------------------------------------------------------- #
# Deterministic dataset identity
# --------------------------------------------------------------------------- #
def _config_identity(config: dict, schema: dict) -> dict:
    window = config["window"]
    return {
        "config_contract": "track_b_b2_aggtrades",
        "schema_version": config["schema_version"],
        "aggregator_version": config["aggregator_version"],
        "venue": config["venue"],
        "symbols": list(config["symbols"]),
        "window": {"start_ms": window["start_ms"],
                   "end_ms_exclusive": window["end_ms_exclusive"],
                   "minute_ms": window["minute_ms"]},
        "columns": list(MICRO_COLUMNS),
        "aggtrades_columns": list(AGGTRADES_COLUMNS),
        "config_sha256": artifacts.sha256_bytes(artifacts.canonical_json_bytes(config)),
        "schema_sha256": artifacts.sha256_bytes(artifacts.canonical_json_bytes(schema)),
    }


def dataset_id(config: dict, schema: dict, checksum_inventory: dict) -> str:
    """Identity binds the frozen contract *and* the official checksum inventory."""
    identity = _config_identity(config, schema)
    identity["checksum_inventory"] = checksum_inventory
    return "b2_aggtrades_180d_" + artifacts.sha256_bytes(
        artifacts.canonical_json_bytes(identity))[:16]


# --------------------------------------------------------------------------- #
# CSV schema detection and row validation
# --------------------------------------------------------------------------- #
def _decode_csv(raw: bytes) -> list[str]:
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SchemaError(f"aggTrades CSV is not valid UTF-8: {exc}") from None
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    if not lines:
        raise SchemaError("aggTrades CSV is empty")
    return lines


def _is_data_line(line: str) -> bool:
    return len(line.split(",")) == 7


def iter_events(lines, *, period_start_ms: int, period_end_ms_exclusive: int):
    """Stream-validate aggTrades rows from an iterable of raw CSV lines.

    Bounded memory: never materializes the file. Accepts the official header or
    a bare seven-field body; rejects any other schema. Enforces per-row types,
    ``first<=last`` trade ids, strictly increasing ``agg_trade_id``,
    non-decreasing ``transact_time``, exact ``true``/``false`` booleans and
    file-period containment.
    """
    iterator = iter(lines)
    try:
        first = next(iterator)
    except StopIteration:
        raise SchemaError("aggTrades CSV is empty") from None
    if first == AGGTRADES_HEADER:
        body = iterator
    elif _is_data_line(first):
        body = itertools.chain([first], iterator)
    else:
        raise SchemaError(f"unrecognized aggTrades schema header: {first!r}")
    previous_id: int | None = None
    previous_time: int | None = None
    for index, line in enumerate(body):
        fields = line.split(",")
        if len(fields) != 7:
            raise SchemaError(f"row {index}: expected 7 fields, got {len(fields)}")
        agg_id = _int(fields[0], f"row {index}.agg_trade_id")
        price = dec(fields[1], f"row {index}.price", positive=True)
        quantity = dec(fields[2], f"row {index}.quantity", positive=True)
        first_trade = _int(fields[3], f"row {index}.first_trade_id")
        last_trade = _int(fields[4], f"row {index}.last_trade_id")
        transact = _int(fields[5], f"row {index}.transact_time")
        maker_raw = fields[6]
        if maker_raw not in ("true", "false"):
            raise RowError(f"row {index}: is_buyer_maker must be exactly true/false")
        if first_trade > last_trade:
            raise RowError(f"row {index}: first_trade_id > last_trade_id")
        if previous_id is not None and agg_id <= previous_id:
            raise RowError(f"row {index}: agg_trade_id not strictly increasing")
        if previous_time is not None and transact < previous_time:
            raise RowError(f"row {index}: transact_time regressed")
        if not period_start_ms <= transact < period_end_ms_exclusive:
            raise RowError(f"row {index}: transact_time outside declared file period")
        previous_id, previous_time = agg_id, transact
        yield {
            "agg_trade_id": agg_id, "price": price, "quantity": quantity,
            "first_trade_id": first_trade, "last_trade_id": last_trade,
            "transact_time": transact, "is_buyer_maker": maker_raw == "true",
        }


def parse_events(raw: bytes, *, period_start_ms: int,
                 period_end_ms_exclusive: int) -> list[dict]:
    """Materializing wrapper over ``iter_events`` for small in-memory CSVs/tests."""
    return list(iter_events(_decode_csv(raw), period_start_ms=period_start_ms,
                            period_end_ms_exclusive=period_end_ms_exclusive))


# --------------------------------------------------------------------------- #
# One-minute aggregation
# --------------------------------------------------------------------------- #
class MinuteAggregator:
    """Streaming per-symbol minute accumulator with cross-file invariants."""

    def __init__(self, symbol: str, window: dict):
        self.symbol = symbol
        self.start_ms = window["start_ms"]
        self.end_ms = window["end_ms_exclusive"]
        self.minutes: dict[int, dict] = {}
        self._last_id: int | None = None
        self._last_time: int | None = None
        self.rows_raw = 0
        self.rows_in_window = 0
        self.duplicate_count = 0
        self.timestamp_regression_count = 0
        self.agg_id_gap_count = 0

    def add_events(self, events) -> None:
        for event in events:
            self.add_event(event)

    def add_event(self, event: dict) -> None:
        """Fold one validated event; bounded memory (only minute buckets grow)."""
        self.rows_raw += 1
        agg_id = event["agg_trade_id"]
        transact = event["transact_time"]
        if self._last_id is not None:
            if agg_id == self._last_id:
                self.duplicate_count += 1
                raise RowError(f"{self.symbol}: duplicate agg_trade_id {agg_id}")
            if agg_id <= self._last_id:
                raise RowError(f"{self.symbol}: agg_trade_id not strictly increasing across files")
            if agg_id != self._last_id + 1:
                self.agg_id_gap_count += 1
        if self._last_time is not None and transact < self._last_time:
            self.timestamp_regression_count += 1
            raise RowError(f"{self.symbol}: transact_time regressed across files")
        self._last_id, self._last_time = agg_id, transact
        minute = (transact // MINUTE_MS) * MINUTE_MS
        if not self.start_ms <= minute < self.end_ms:
            return
        self.rows_in_window += 1
        self._accumulate(minute, event)

    def _accumulate(self, minute: int, event: dict) -> None:
        price = event["price"]
        quantity = event["quantity"]
        quote = price * quantity
        maker = event["is_buyer_maker"]
        span = event["last_trade_id"] - event["first_trade_id"] + 1
        bucket = self.minutes.get(minute)
        if bucket is None:
            self.minutes[minute] = {
                "first_event_ms": event["transact_time"],
                "last_event_ms": event["transact_time"],
                "first_agg_trade_id": event["agg_trade_id"],
                "last_agg_trade_id": event["agg_trade_id"],
                "agg_event_count": 1,
                "constituent_trade_span_count": span,
                "open": price, "high": price, "low": price, "close": price,
                "total_base_qty": quantity, "total_quote_qty": quote,
                "taker_buy_base_qty": quantity if not maker else Decimal(0),
                "taker_sell_base_qty": quantity if maker else Decimal(0),
                "taker_buy_quote_qty": quote if not maker else Decimal(0),
                "taker_sell_quote_qty": quote if maker else Decimal(0),
                "side_switch_count": 0,
                "max_event_base_qty": quantity,
                "max_event_quote_qty": quote,
                "_last_maker": maker,
            }
            return
        bucket["last_event_ms"] = event["transact_time"]
        bucket["last_agg_trade_id"] = event["agg_trade_id"]
        bucket["agg_event_count"] += 1
        bucket["constituent_trade_span_count"] += span
        if price > bucket["high"]:
            bucket["high"] = price
        if price < bucket["low"]:
            bucket["low"] = price
        bucket["close"] = price
        bucket["total_base_qty"] += quantity
        bucket["total_quote_qty"] += quote
        if maker:
            bucket["taker_sell_base_qty"] += quantity
            bucket["taker_sell_quote_qty"] += quote
        else:
            bucket["taker_buy_base_qty"] += quantity
            bucket["taker_buy_quote_qty"] += quote
        if maker != bucket["_last_maker"]:
            bucket["side_switch_count"] += 1
            bucket["_last_maker"] = maker
        if quantity > bucket["max_event_base_qty"]:
            bucket["max_event_base_qty"] = quantity
        if quote > bucket["max_event_quote_qty"]:
            bucket["max_event_quote_qty"] = quote

    def finalize(self, internal_tol: Decimal = Decimal("1e-8")) -> list[dict]:
        self._internal_tol = internal_tol
        expected = (self.end_ms - self.start_ms) // MINUTE_MS
        rows: list[dict] = []
        empty = 0
        for minute in range(self.start_ms, self.end_ms, MINUTE_MS):
            bucket = self.minutes.get(minute)
            if bucket is None:
                empty += 1
                raise WindowError(
                    f"{self.symbol}: empty minute at {minute} (fail-closed)")
            rows.append(self._row(minute, bucket))
        if len(rows) != expected:
            raise WindowError(f"{self.symbol}: minute count {len(rows)} != {expected}")
        self.empty_minute_count = empty
        return rows

    def _row(self, minute: int, bucket: dict) -> dict:
        total_base = bucket["total_base_qty"]
        total_quote = bucket["total_quote_qty"]
        signed_base = bucket["taker_buy_base_qty"] - bucket["taker_sell_base_qty"]
        signed_quote = bucket["taker_buy_quote_qty"] - bucket["taker_sell_quote_qty"]
        if total_base <= 0 or total_quote <= 0:
            raise WindowError(f"{self.symbol}: non-positive totals at minute {minute}")
        # HARD internal identities (fail-closed; 1e-8 lives here, never widened)
        if (bucket["taker_buy_base_qty"] + bucket["taker_sell_base_qty"] != total_base
                or bucket["taker_buy_quote_qty"] + bucket["taker_sell_quote_qty"] != total_quote):
            raise WindowError(f"{self.symbol}: taker split != total at minute {minute}")
        vwap = (total_quote / total_base).quantize(_QUANTIZE)
        imbalance = (signed_quote / total_quote).quantize(_QUANTIZE)
        tol = getattr(self, "_internal_tol", Decimal("1e-8"))
        if abs(vwap * total_base - total_quote) / total_quote > tol:
            raise WindowError(f"{self.symbol}: vwap*base != quote beyond {tol} at minute {minute}")
        return {
            "symbol": self.symbol,
            "minute_open_ms": str(minute),
            "first_event_ms": str(bucket["first_event_ms"]),
            "last_event_ms": str(bucket["last_event_ms"]),
            "first_agg_trade_id": str(bucket["first_agg_trade_id"]),
            "last_agg_trade_id": str(bucket["last_agg_trade_id"]),
            "agg_event_count": str(bucket["agg_event_count"]),
            "constituent_trade_span_count": str(bucket["constituent_trade_span_count"]),
            "open": dec_str(bucket["open"]),
            "high": dec_str(bucket["high"]),
            "low": dec_str(bucket["low"]),
            "close": dec_str(bucket["close"]),
            "vwap": dec_str(vwap),
            "total_base_qty": dec_str(total_base),
            "total_quote_qty": dec_str(total_quote),
            "taker_buy_base_qty": dec_str(bucket["taker_buy_base_qty"]),
            "taker_sell_base_qty": dec_str(bucket["taker_sell_base_qty"]),
            "taker_buy_quote_qty": dec_str(bucket["taker_buy_quote_qty"]),
            "taker_sell_quote_qty": dec_str(bucket["taker_sell_quote_qty"]),
            "signed_base_qty": dec_str(signed_base),
            "signed_quote_qty": dec_str(signed_quote),
            "quote_imbalance": dec_str(imbalance),
            "side_switch_count": str(bucket["side_switch_count"]),
            "max_event_base_qty": dec_str(bucket["max_event_base_qty"]),
            "max_event_quote_qty": dec_str(bucket["max_event_quote_qty"]),
        }


def micro_csv_bytes(rows: list[dict]) -> bytes:
    import csv
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=MICRO_COLUMNS,
                            lineterminator="\n", extrasaction="raise")
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return stream.getvalue().encode("utf-8")


# --------------------------------------------------------------------------- #
# Reconciliation against the verified B2 1m history (independent authority)
# --------------------------------------------------------------------------- #
DAY_MS = 86_400_000


def _rel(agg: Decimal, kline: Decimal) -> Decimal:
    return abs(agg - kline) / max(Decimal(1), abs(kline))


def _conservation_bins(rows: list[dict], ref: dict) -> dict:
    """DIAGNOSTIC: non-overlapping W-minute base-volume conservation vs klines.

    B2.3b v2 authority: aggTrades keep their floor(t/60000) minute; these bins
    only show how boundary construction differences vanish as granularity grows.
    """
    if not rows:
        return {}
    start = int(rows[0]["minute_open_ms"])
    result = {}
    for W in (5, 15, 60, 1440):
        width = W * MINUTE_MS
        mismatched = 0
        total = 0
        cur = None
        agg_sum = Decimal(0)
        kln_sum = Decimal(0)
        for row in rows:
            minute = int(row["minute_open_ms"])
            b = (minute - start) // width
            if cur is None:
                cur = b
            if b != cur:
                total += 1
                if agg_sum != kln_sum:
                    mismatched += 1
                agg_sum = Decimal(0)
                kln_sum = Decimal(0)
                cur = b
            agg_sum += dec(row["total_base_qty"], "base")
            kln_sum += ref[minute]["volume"]
        total += 1
        if agg_sum != kln_sum:
            mismatched += 1
        result["daily" if W == 1440 else f"{W}m"] = {
            "mismatched_bins": mismatched, "total_bins": total}
    return result


def _nearest_rank(ordered: list, p: int) -> Decimal:
    if not ordered:
        return Decimal(0)
    k = max(1, (p * len(ordered) + 99) // 100)  # ceil(p*n/100)
    return ordered[min(k, len(ordered)) - 1]


def reconcile(symbol: str, rows: list[dict], reference: dict, config: dict) -> dict:
    """B2.3b v3 reconciliation: the kline cross-check is DIAGNOSTIC ONLY and never
    gates COMPLETE (COMPLETE is gated on the aggTrades internal identities). It
    records, per UTC day, coverage_base/quote_ratio and _gap, a coverage_status
    flag, and per-minute/day/window mismatch — a mandatory reproducible diagnostic.
    aggTrades are never moved, split, imputed or reassigned; klines/raw trades
    stay as independent audit authorities (research/live parity is preserved).
    """
    rc = config["reconciliation"]
    cov_tol = Decimal(rc["coverage_status_tolerance"])
    ref = reference.get(symbol, {})
    if len(ref) < len(rows):
        raise ReconciliationError(f"{symbol}: reference has fewer minutes than aggTrades")
    day_ab: dict[int, Decimal] = {}
    day_aq: dict[int, Decimal] = {}
    day_kb: dict[int, Decimal] = {}
    day_kq: dict[int, Decimal] = {}
    day_span: dict[int, int] = {}
    day_kc: dict[int, int] = {}
    win_ab = win_aq = win_kb = win_kq = Decimal(0)
    minute_mm = tcnt_mm = 0
    for row in rows:
        minute = int(row["minute_open_ms"])
        bar = ref.get(minute)
        if bar is None:
            raise ReconciliationError(f"{symbol}: no reference kline for minute {minute}")
        day = (minute // DAY_MS) * DAY_MS
        ab = dec(row["total_base_qty"], "base"); aq = dec(row["total_quote_qty"], "quote")
        kb, kq = bar["volume"], bar["quote_volume"]
        span = int(row["constituent_trade_span_count"])
        day_ab[day] = day_ab.get(day, Decimal(0)) + ab
        day_aq[day] = day_aq.get(day, Decimal(0)) + aq
        day_kb[day] = day_kb.get(day, Decimal(0)) + kb
        day_kq[day] = day_kq.get(day, Decimal(0)) + kq
        day_span[day] = day_span.get(day, 0) + span
        day_kc[day] = day_kc.get(day, 0) + bar["trade_count"]
        win_ab += ab; win_aq += aq; win_kb += kb; win_kq += kq
        if ab != kb or aq != kq:
            minute_mm += 1
        if span != bar["trade_count"]:
            tcnt_mm += 1

    days = sorted(day_ab)
    daily = []
    exact = gap = day_mm = sign_below = sign_above = sign_equal = 0
    base_gaps: list[Decimal] = []
    months_gap: dict[str, int] = {}
    for d in days:
        cbr = (day_ab[d] / day_kb[d]) if day_kb[d] else Decimal(1)
        cqr = (day_aq[d] / day_kq[d]) if day_kq[d] else Decimal(1)
        cbg = Decimal(1) - cbr
        cqg = Decimal(1) - cqr
        status = ("EXACT_OR_NEAR" if (abs(cbg) <= cov_tol and abs(cqg) <= cov_tol)
                  else "COVERAGE_GAP")
        date = artifacts.iso_utc(d)[:10]
        if day_ab[d] != day_kb[d]:
            day_mm += 1
        if cbg > 0:
            sign_below += 1        # aggTrades below kline (coverage gap)
        elif cbg < 0:
            sign_above += 1
        else:
            sign_equal += 1
        if status == "EXACT_OR_NEAR":
            exact += 1
        else:
            gap += 1
            months_gap[date[:7]] = months_gap.get(date[:7], 0) + 1
        base_gaps.append(abs(cbg))
        daily.append({
            "day_open_ms": d, "date": date,
            "source": "daily" if date >= "2026-07-01" else "monthly",
            "coverage_base_ratio": dec_str(cbr.quantize(_QUANTIZE)),
            "coverage_quote_ratio": dec_str(cqr.quantize(_QUANTIZE)),
            "coverage_base_gap": dec_str(cbg.quantize(_QUANTIZE)),
            "coverage_quote_gap": dec_str(cqg.quantize(_QUANTIZE)),
            "coverage_status": status,
            "trade_count_difference": day_span[d] - day_kc[d],
            "residual_sign": (1 if cbg > 0 else (-1 if cbg < 0 else 0)),
        })
    ordered = sorted(base_gaps)
    win_cbg = (Decimal(1) - win_ab / win_kb) if win_kb else Decimal(0)
    win_cqg = (Decimal(1) - win_aq / win_kq) if win_kq else Decimal(0)
    return {
        "symbol": symbol,
        "kline_cross_check_blocks_complete": False,
        "note": ("kline cross-check is DIAGNOSTIC ONLY; COMPLETE is gated on aggTrades "
                 "internal identities. aggTrades are the canonical microstructure product "
                 "(research/live parity); klines and raw trades are independent audit authorities. "
                 "No aggTrade is moved, split, imputed or reassigned."),
        "window": {
            "coverage_base_ratio": dec_str((win_ab / win_kb).quantize(_QUANTIZE)) if win_kb else "1",
            "coverage_quote_ratio": dec_str((win_aq / win_kq).quantize(_QUANTIZE)) if win_kq else "1",
            "coverage_base_gap": dec_str(win_cbg.quantize(_QUANTIZE)),
            "coverage_quote_gap": dec_str(win_cqg.quantize(_QUANTIZE)),
            "base_mismatch": win_ab != win_kb,
        },
        "coverage_status_counts": {"EXACT_OR_NEAR": exact, "COVERAGE_GAP": gap},
        "coverage_stats": {
            "days_compared": len(days),
            "days_affected": gap,
            "worst_base_gap": dec_str(ordered[-1] if ordered else Decimal(0)),
            "median_base_gap": dec_str(_nearest_rank(ordered, 50)),
            "p95_base_gap": dec_str(_nearest_rank(ordered, 95)),
            "p99_base_gap": dec_str(_nearest_rank(ordered, 99)),
            "months_affected": dict(sorted(months_gap.items())),
            "residual_sign_days": {"agg_below_kline": sign_below,
                                   "agg_above_kline": sign_above, "equal": sign_equal},
        },
        "mismatch": {
            "minute_mismatch_count": minute_mm,
            "day_mismatch_count": day_mm,
            "trade_count_diagnostic_mismatch_count": tcnt_mm,
            "conservation_bin_mismatches": _conservation_bins(rows, ref),
        },
        "daily": daily,
    }


# --------------------------------------------------------------------------- #
# Reports
# --------------------------------------------------------------------------- #
def build_quality_report(config: dict, per_symbol: dict) -> dict:
    symbols = {}
    for symbol in config["symbols"]:
        agg = per_symbol[symbol]["aggregator"]
        rows = per_symbol[symbol]["rows"]
        recon = per_symbol[symbol]["reconciliation"]
        symbols[symbol] = {
            "expected_archives": config["expected_archives_per_symbol"],
            "verified_archives": per_symbol[symbol]["verified_archives"],
            "rows_raw": agg.rows_raw,
            "rows_in_window": agg.rows_in_window,
            "minutes": len(rows),
            "duplicate_count": agg.duplicate_count,
            "invalid_row_count": 0,
            "agg_trade_id_gap_count": agg.agg_id_gap_count,
            "timestamp_regression_count": agg.timestamp_regression_count,
            "empty_minute_count": agg.empty_minute_count,
            "taker_buy_base_qty": dec_str(sum(
                (dec(r["taker_buy_base_qty"], "x") for r in rows), Decimal(0))),
            "taker_sell_base_qty": dec_str(sum(
                (dec(r["taker_sell_base_qty"], "x") for r in rows), Decimal(0))),
            "total_quote_qty": dec_str(sum(
                (dec(r["total_quote_qty"], "x") for r in rows), Decimal(0))),
            # v3 coverage summary (DIAGNOSTIC; does not gate COMPLETE)
            "coverage_status_counts": recon["coverage_status_counts"],
            "coverage_stats": recon["coverage_stats"],
            "window_coverage": recon["window"],
            "state": "COMPLETE" if len(rows) == config["window"]["expected_minutes_per_symbol"] else "INCOMPLETE",
        }
    return {
        "schema": "track_b.b2_aggtrades_180d_quality.v2",
        # COMPLETE means internal/structural completeness (259,200 minutes/symbol);
        # coverage vs klines is a non-blocking diagnostic recorded above.
        "state": "COMPLETE" if all(item["state"] == "COMPLETE" for item in symbols.values()) else "INCOMPLETE",
        "market_coverage_is_complete": False,
        "window": {"start_ms": config["window"]["start_ms"],
                   "end_ms_exclusive": config["window"]["end_ms_exclusive"]},
        "symbols": symbols,
    }


def build_reconciliation_report(config: dict, per_symbol: dict) -> dict:
    rc = config["reconciliation"]
    symbols = {symbol: per_symbol[symbol]["reconciliation"] for symbol in config["symbols"]}
    any_gap = any(s["coverage_status_counts"]["COVERAGE_GAP"] > 0 for s in symbols.values())
    return {
        "schema": "track_b.b2_aggtrades_180d_reconciliation.v3",
        "mode": rc["mode"],
        "kline_cross_check_blocks_complete": False,
        "blocking_rule": ("kline cross-check is DIAGNOSTIC ONLY and never gates COMPLETE; "
                          "COMPLETE is gated on aggTrades internal identities. Coverage gaps are "
                          "recorded, never corrected; the dataset is NOT complete market coverage."),
        "history_dataset_id": rc["history_dataset_id"],
        "coverage_status_tolerance": rc["coverage_status_tolerance"],
        "internal_identity_relative_tolerance": rc["internal_identity_relative_tolerance"],
        "any_coverage_gap_days": any_gap,
        "symbols": symbols,
    }


def build_source_inventory(config: dict, records: list[dict]) -> dict:
    return {
        "schema": "track_b.b2_aggtrades_180d_source_inventory.v1",
        "provider": config["source"]["provider"],
        "base_url": config["source"]["base_url"],
        "expected_archives_total": config["expected_archives_total"],
        "verified_archives_total": len(records),
        "archives": sorted(records, key=lambda item: (item["symbol"], item["kind"], item["period"])),
    }


# --------------------------------------------------------------------------- #
# Disk / source precheck (Phase 2 gate — no download when space is short)
# --------------------------------------------------------------------------- #
def disk_precheck(config: dict, compressed_bytes: int, free_bytes: int) -> dict:
    multiplier = Decimal(config["disk_precheck"]["compressed_multiplier"])
    margin = int(config["disk_precheck"]["free_margin_gib"]) * GIB
    required = int((Decimal(compressed_bytes) * multiplier)) + margin
    sufficient = free_bytes >= required
    return {
        "compressed_bytes": compressed_bytes,
        "free_bytes": free_bytes,
        "required_bytes": required,
        "multiplier": config["disk_precheck"]["compressed_multiplier"],
        "free_margin_gib": config["disk_precheck"]["free_margin_gib"],
        "sufficient": sufficient,
        "deficit_bytes": max(0, required - free_bytes),
    }


# --------------------------------------------------------------------------- #
# Network transport (injected; only Data Vision GET, no credentials)
# --------------------------------------------------------------------------- #
def _default_opener():
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return opener.open


def _lower_get(headers, key: str):
    if not headers:
        return None
    try:
        items = headers.items()
    except AttributeError:
        return None
    for name, value in items:
        if str(name).lower() == key:
            return value
    return None


class DataVisionClient:
    """Resumable read-only downloader for the official Data Vision archive."""

    def __init__(self, *, base_url: str, user_agent: str, timeout_s: int = 120,
                 max_retries: int = 5, backoff_base_s: int = 2,
                 backoff_cap_s: int = 60, opener=None, sleep=time.sleep,
                 now_ms=lambda: int(time.time() * 1000),
                 max_checksum_bytes: int = 4096):
        if not base_url.startswith("https://"):
            raise SourceError("base_url must be https")
        if urllib.parse.urlparse(base_url).hostname != _DATA_VISION_HOST:
            raise SourceError(f"aggTrades source host must be {_DATA_VISION_HOST}")
        self._base = base_url
        self._user_agent = user_agent
        self.timeout_s = timeout_s
        self.max_retries = max(1, int(max_retries))
        self.backoff_base_s = backoff_base_s
        self.backoff_cap_s = backoff_cap_s
        self._opener = opener or _default_opener()
        self._sleep = sleep
        self._now_ms = now_ms
        self.max_checksum_bytes = max_checksum_bytes

    def _url(self, rel: str) -> str:
        url = self._base + rel
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != "https" or parsed.hostname != _DATA_VISION_HOST:
            raise SourceError(f"refusing non-Data-Vision URL: {url}")
        return url

    def _backoff(self, attempt: int) -> int:
        return min(self.backoff_base_s * (2 ** (attempt - 1)), self.backoff_cap_s)

    def _request(self, rel: str):
        url = self._url(rel)
        headers = {"User-Agent": self._user_agent, "Accept-Encoding": "identity"}
        return urllib.request.Request(url, headers=headers, method="GET")

    def fetch_checksum(self, rel: str) -> tuple[bytes, int]:
        last: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                with self._opener(self._request(rel), timeout=self.timeout_s) as resp:
                    status = int(getattr(resp, "status", None) or resp.getcode())
                    body = resp.read(self.max_checksum_bytes + 1)
                    if len(body) > self.max_checksum_bytes:
                        raise SourceError(f"checksum file too large: {rel}")
                    if not 200 <= status < 300:
                        raise SourceError(f"HTTP {status} for {rel}")
                    return body, self._now_ms()
            except SourceError:
                raise
            except Exception as exc:  # noqa: BLE001 - bounded retry then fail-closed
                last = exc
                if attempt >= self.max_retries:
                    raise SourceError(f"checksum fetch failed for {rel}: {exc}") from None
                self._sleep(self._backoff(attempt))
        raise SourceError(f"checksum fetch exhausted for {rel}: {last}")

    def head_size(self, rel: str) -> int | None:
        """Return the archive Content-Length for the disk precheck, or None."""
        request = urllib.request.Request(
            self._url(rel), headers={"User-Agent": self._user_agent}, method="HEAD")
        last: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                with self._opener(request, timeout=self.timeout_s) as resp:
                    status = int(getattr(resp, "status", None) or resp.getcode())
                    if not 200 <= status < 300:
                        raise SourceError(f"HTTP {status} for HEAD {rel}")
                    length = _lower_get(getattr(resp, "headers", None), "content-length")
                    return int(length) if length is not None and str(length).isdigit() else None
            except SourceError:
                raise
            except Exception as exc:  # noqa: BLE001 - bounded retry then fail-closed
                last = exc
                if attempt >= self.max_retries:
                    raise SourceError(f"HEAD failed for {rel}: {exc}") from None
                self._sleep(self._backoff(attempt))
        raise SourceError(f"HEAD exhausted for {rel}: {last}")

    def stream_zip(self, rel: str, part_path: Path) -> tuple[str, int, int]:
        """Stream one archive to ``part_path``; return (sha256, bytes, receipt_ms)."""
        import hashlib
        last: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            hasher = hashlib.sha256()
            total = 0
            try:
                part_path.parent.mkdir(parents=True, exist_ok=True)
                with self._opener(self._request(rel), timeout=self.timeout_s) as resp:
                    status = int(getattr(resp, "status", None) or resp.getcode())
                    if not 200 <= status < 300:
                        raise SourceError(f"HTTP {status} for {rel}")
                    with open(part_path, "wb") as handle:
                        while True:
                            chunk = resp.read(1 << 20)
                            if not chunk:
                                break
                            handle.write(chunk)
                            hasher.update(chunk)
                            total += len(chunk)
                        handle.flush()
                        import os
                        os.fsync(handle.fileno())
                return hasher.hexdigest(), total, self._now_ms()
            except SourceError:
                if part_path.exists():
                    part_path.unlink()
                raise
            except Exception as exc:  # noqa: BLE001 - bounded retry then fail-closed
                last = exc
                if part_path.exists():
                    part_path.unlink()
                if attempt >= self.max_retries:
                    raise SourceError(f"archive fetch failed for {rel}: {exc}") from None
                self._sleep(self._backoff(attempt))
        raise SourceError(f"archive fetch exhausted for {rel}: {last}")


# --------------------------------------------------------------------------- #
# ZIP safety
# --------------------------------------------------------------------------- #
def _validate_single_member(archive: zipfile.ZipFile, expected_csv_name: str) -> str:
    names = archive.namelist()
    csv_names = [name for name in names if name.lower().endswith(".csv")]
    if len(names) != 1 or len(csv_names) != 1:
        raise SourceError(f"archive must contain exactly one CSV, found {names}")
    name = names[0]
    posix = name.replace("\\", "/")
    if (posix != name or posix.startswith("/") or ".." in posix.split("/")
            or ":" in name or name != expected_csv_name):
        raise SourceError(f"unsafe or unexpected ZIP member: {name!r}")
    return name


def read_single_csv(zip_bytes: bytes, expected_csv_name: str) -> bytes:
    """Open a Data Vision archive and return its single safe CSV member (in memory)."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as exc:
        raise SourceError(f"corrupt ZIP: {exc}") from None
    with archive:
        return archive.read(_validate_single_member(archive, expected_csv_name))


@contextlib.contextmanager
def open_single_csv_lines(zip_path: Path, expected_csv_name: str):
    """Yield a bounded-memory line iterator over the archive's single CSV member."""
    try:
        archive = zipfile.ZipFile(zip_path)
    except zipfile.BadZipFile as exc:
        raise SourceError(f"corrupt ZIP: {exc}") from None
    with archive:
        name = _validate_single_member(archive, expected_csv_name)
        with archive.open(name) as binary:
            text = io.TextIOWrapper(binary, encoding="utf-8", newline="")
            yield (raw.rstrip("\r\n") for raw in text)


# --------------------------------------------------------------------------- #
# Store layout (local, not versioned)
# --------------------------------------------------------------------------- #
class AggTradesStore:
    def __init__(self, output_root: Path, config: dict):
        self.output_root = Path(output_root).resolve()
        self.config = config
        self.archives_dir = self.output_root / "archives"
        self.datasets_dir = self.output_root / "datasets"
        self.journal_dir = self.output_root / "journal"

    def zip_path(self, entry: ArchiveEntry) -> Path:
        return self.archives_dir / entry.symbol / entry.zip_name

    def checksum_path(self, entry: ArchiveEntry) -> Path:
        return self.archives_dir / entry.symbol / entry.checksum_name

    def zip_path_exists(self, symbol: str, zip_name: str) -> bool:
        return (self.archives_dir / symbol / zip_name).is_file()

    def dataset_dir(self, dataset_id_value: str) -> Path:
        return self.datasets_dir / artifacts.safe_segment(dataset_id_value)


# --------------------------------------------------------------------------- #
# Resumable acquisition
# --------------------------------------------------------------------------- #
def download_all(config: dict, store: AggTradesStore, client: DataVisionClient) -> dict:
    """Download and checksum-verify every archive; resume verified files.

    A file is reused only when it already exists and its SHA-256 matches the
    official checksum; ``.part`` files and hash mismatches force a redownload.
    """
    entries = expected_inventory(config)
    checksums: dict[str, dict[str, str]] = {symbol: {} for symbol in config["symbols"]}
    journal: list[dict] = []
    for entry in entries:
        checksum_path = store.checksum_path(entry)
        zip_path = store.zip_path(entry)
        part_path = zip_path.with_name(zip_path.name + ".part")
        if part_path.exists():
            part_path.unlink()
        if checksum_path.exists():
            official = parse_checksum_file(
                checksum_path.read_text(encoding="utf-8"), entry.zip_name)
        else:
            body, _ = client.fetch_checksum(entry.checksum_rel_url)
            official = parse_checksum_file(body.decode("utf-8"), entry.zip_name)
            artifacts.atomic_write_bytes(checksum_path, body)
        if zip_path.exists() and artifacts.sha256_file(zip_path) == official:
            checksums[entry.symbol][entry.zip_name] = official
            journal.append({"archive": entry.zip_name, "action": "reused", "sha256": official})
            continue
        if zip_path.exists():
            zip_path.unlink()
        observed, size, receipt = client.stream_zip(entry.zip_rel_url, part_path)
        if observed != official:
            part_path.unlink()
            raise SourceError(f"{entry.zip_name}: SHA-256 {observed} != official {official}")
        part_path.replace(zip_path)
        checksums[entry.symbol][entry.zip_name] = official
        journal.append({"archive": entry.zip_name, "action": "downloaded",
                        "sha256": official, "byte_size": size, "receipt_time_ms": receipt})
    _write_journal(store, {"schema": "track_b.b2_aggtrades_180d_journal.v1",
                           "state": "ARCHIVES_VERIFIED", "entries": journal})
    return checksums


def _write_journal(store: AggTradesStore, payload: dict) -> None:
    store.journal_dir.mkdir(parents=True, exist_ok=True)
    artifacts.atomic_write_bytes(
        store.journal_dir / "download_journal.json",
        artifacts.canonical_json_bytes(payload))


def _minute_in_window(transact: int, window: dict) -> bool:
    minute = (transact // MINUTE_MS) * MINUTE_MS
    return window["start_ms"] <= minute < window["end_ms_exclusive"]


def aggregate_from_archives(config: dict, store: AggTradesStore,
                            checksums: dict) -> tuple[dict, list[dict]]:
    """Verify local ZIPs against official checksums and rebuild every minute."""
    window = config["window"]
    entries = expected_inventory(config)
    per_symbol: dict[str, dict] = {}
    records: list[dict] = []
    for symbol in config["symbols"]:
        aggregator = MinuteAggregator(symbol, window)
        verified = 0
        for entry in (item for item in entries if item.symbol == symbol):
            zip_path = store.zip_path(entry)
            official = checksums[symbol].get(entry.zip_name)
            if official is None:
                raise SourceError(f"missing official checksum for {entry.zip_name}")
            if not zip_path.is_file():
                raise SourceError(f"missing verified archive: {entry.zip_name}")
            observed = artifacts.sha256_file(zip_path)
            if observed != official:
                raise SourceError(f"{entry.zip_name}: ZIP SHA-256 != official checksum")
            expected_csv = entry.zip_name[:-4] + ".csv"
            rows_total = 0
            rows_in_window = 0
            first_event: dict | None = None
            last_event: dict | None = None
            with open_single_csv_lines(zip_path, expected_csv) as lines:
                for event in iter_events(
                        lines, period_start_ms=entry.period_start_ms,
                        period_end_ms_exclusive=entry.period_end_ms_exclusive):
                    rows_total += 1
                    if first_event is None:
                        first_event = event
                    last_event = event
                    if _minute_in_window(event["transact_time"], window):
                        rows_in_window += 1
                    aggregator.add_event(event)
            records.append({
                "symbol": symbol, "kind": entry.kind, "period": entry.period,
                "relative_url": entry.zip_rel_url, "byte_size": zip_path.stat().st_size,
                "official_checksum": official, "observed_sha256": observed,
                "rows_total": rows_total, "rows_in_window": rows_in_window,
                "first_transact_time_ms": first_event["transact_time"] if first_event else None,
                "last_transact_time_ms": last_event["transact_time"] if last_event else None,
                "first_agg_trade_id": first_event["agg_trade_id"] if first_event else None,
                "last_agg_trade_id": last_event["agg_trade_id"] if last_event else None,
            })
            verified += 1
        per_symbol[symbol] = {
            "aggregator": aggregator,
            "rows": aggregator.finalize(
                Decimal(config["reconciliation"]["internal_identity_relative_tolerance"])),
            "verified_archives": verified,
        }
    return per_symbol, records


def checksum_inventory_from(config: dict, checksums: dict) -> dict:
    return {symbol: dict(sorted(checksums[symbol].items()))
            for symbol in config["symbols"]}


def checksums_from_disk(config: dict, store: AggTradesStore) -> dict:
    """Read the official ``*.CHECKSUM`` values already stored locally (no net)."""
    checksums: dict[str, dict[str, str]] = {symbol: {} for symbol in config["symbols"]}
    for entry in expected_inventory(config):
        path = store.checksum_path(entry)
        if not path.is_file():
            raise SourceError(f"missing local checksum file: {entry.checksum_name}")
        checksums[entry.symbol][entry.zip_name] = parse_checksum_file(
            path.read_text(encoding="utf-8"), entry.zip_name)
    return checksums


def source_precheck(config: dict, client: DataVisionClient, free_bytes: int) -> dict:
    """HEAD every archive to size the download, then gate on free disk."""
    entries = expected_inventory(config)
    compressed = 0
    for entry in entries:
        size = client.head_size(entry.zip_rel_url)
        if size is None:
            raise SourceError(f"no Content-Length for {entry.zip_name}; cannot size precheck")
        compressed += size
    result = disk_precheck(config, compressed, free_bytes)
    result["archives_probed"] = len(entries)
    return result


# --------------------------------------------------------------------------- #
# Dataset build and manifest
# --------------------------------------------------------------------------- #
def _publish(dataset_dir: Path, relative: str, body: bytes, listed: list[dict]) -> None:
    target = dataset_dir / Path(relative)
    if Path(relative).is_absolute() or ".." in Path(relative).parts:
        raise AggTradesError(f"unsafe artifact path: {relative}")
    target.parent.mkdir(parents=True, exist_ok=True)
    artifacts.atomic_create_bytes(target, body)
    listed.append({"relative_path": relative, "byte_size": len(body),
                   "sha256": artifacts.sha256_bytes(body)})


def build_dataset(*, config: dict, schema: dict, store: AggTradesStore,
                  per_symbol: dict, records: list[dict], reference: dict,
                  checksums: dict, execution_commit_sha: str,
                  history_manifest_sha256: str) -> dict:
    if not _SHA40.fullmatch(str(execution_commit_sha)):
        raise AggTradesError("execution_commit_sha must be a full lowercase Git SHA")
    inventory = checksum_inventory_from(config, checksums)
    identifier = dataset_id(config, schema, inventory)
    dataset_dir = store.dataset_dir(identifier)
    manifest_path = dataset_dir / "aggtrades_manifest.json"
    if manifest_path.exists():
        return verify_dataset(config=config, schema=schema, store=store,
                              reference=reference, checksums=checksums)
    if dataset_dir.exists():
        raise AggTradesError(f"incomplete dataset output exists; overwrite forbidden: {identifier}")
    for symbol in config["symbols"]:
        per_symbol[symbol]["reconciliation"] = reconcile(
            symbol, per_symbol[symbol]["rows"], reference, config)
    # v3: the kline cross-check is DIAGNOSTIC ONLY and never gates COMPLETE.
    # COMPLETE is gated on the aggTrades internal identities (enforced during
    # aggregation/finalize) plus structural completeness (259,200 minutes/symbol).
    reconciliation = build_reconciliation_report(config, per_symbol)
    quality = build_quality_report(config, per_symbol)
    if quality["state"] != "COMPLETE":
        raise WindowError("aggTrades quality report is not COMPLETE (internal/structural gate)")
    inventory_report = build_source_inventory(config, records)
    dataset_dir.mkdir(parents=True, exist_ok=False)
    listed: list[dict] = []
    for symbol in config["symbols"]:
        _publish(dataset_dir, f"microstructure/{symbol}_1m.csv",
                 micro_csv_bytes(per_symbol[symbol]["rows"]), listed)
    _publish(dataset_dir, "source_inventory.json",
             artifacts.canonical_json_bytes(inventory_report), listed)
    _publish(dataset_dir, "quality_report.json",
             artifacts.canonical_json_bytes(quality), listed)
    _publish(dataset_dir, "reconciliation_report.json",
             artifacts.canonical_json_bytes(reconciliation), listed)
    manifest = _manifest_header(config, schema, identifier, inventory,
                                execution_commit_sha, history_manifest_sha256)
    manifest["artifacts"] = sorted(listed, key=lambda item: item["relative_path"])
    artifacts.atomic_create_bytes(
        manifest_path, artifacts.canonical_json_bytes(manifest))
    return verify_dataset(config=config, schema=schema, store=store,
                          reference=reference, checksums=checksums)


def _manifest_header(config: dict, schema: dict, identifier: str, inventory: dict,
                     execution_commit_sha: str, history_manifest_sha256: str) -> dict:
    window = config["window"]
    return {
        "schema": "track_b.b2_aggtrades_180d_manifest.v1",
        "state": "COMPLETE",
        "dataset_id": identifier,
        "execution_commit_sha": execution_commit_sha,
        "config_sha256": artifacts.sha256_bytes(artifacts.canonical_json_bytes(config)),
        "schema_sha256": artifacts.sha256_bytes(artifacts.canonical_json_bytes(schema)),
        "aggregator_version": config["aggregator_version"],
        "venue": config["venue"],
        "symbols": list(config["symbols"]),
        "window": {"start_ms": window["start_ms"],
                   "end_ms_exclusive": window["end_ms_exclusive"],
                   "minute_ms": window["minute_ms"],
                   "expected_minutes_per_symbol": window["expected_minutes_per_symbol"]},
        "source": {"provider": config["source"]["provider"],
                   "base_url": config["source"]["base_url"],
                   "expected_archives_total": config["expected_archives_total"],
                   "checksum_inventory": inventory},
        "reconciliation": {
            "mode": config["reconciliation"]["mode"],
            "history_dataset_id": config["reconciliation"]["history_dataset_id"],
            "history_manifest_sha256": history_manifest_sha256,
            "kline_cross_check_blocks_complete": False,
            "coverage_status_tolerance": config["reconciliation"]["coverage_status_tolerance"],
            "internal_identity_relative_tolerance": config["reconciliation"]["internal_identity_relative_tolerance"]},
        "market_coverage_is_complete": False,
        "c06_requires_coverage_gap_policy": True,
        "public_only": True,
        "authentication_allowed": False,
        "economic_metrics_computed": False,
        "candidate_executed": False,
        "c06_consumed": False,
        "validation_consumed": False,
        "test_consumed": False,
    }


def _verify_manifest_files(dataset_dir: Path, manifest_path: Path, listed) -> None:
    if not isinstance(listed, list) or not listed:
        raise AggTradesError("COMPLETE manifest artifact list is invalid")
    expected = set()
    for item in listed:
        if not isinstance(item, dict) or set(item) != {"relative_path", "byte_size", "sha256"}:
            raise AggTradesError("manifest artifact metadata invalid")
        relative = item["relative_path"]
        candidate = Path(relative)
        if candidate.is_absolute() or ".." in candidate.parts or relative in expected:
            raise AggTradesError(f"unsafe/duplicate manifest artifact path: {relative}")
        expected.add(relative)
        target = dataset_dir / candidate
        if (not target.is_file() or target.stat().st_size != item["byte_size"]
                or artifacts.sha256_file(target) != item["sha256"]):
            raise AggTradesError(f"manifest artifact hash/size mismatch: {relative}")
    actual = {path.relative_to(dataset_dir).as_posix()
              for path in dataset_dir.rglob("*") if path.is_file() and path != manifest_path}
    if actual != expected:
        raise AggTradesError(
            f"manifest/filesystem artifact sets differ: "
            f"fs_only={sorted(actual - expected)}, manifest_only={sorted(expected - actual)}")


def verify_dataset(*, config: dict, schema: dict, store: AggTradesStore,
                   reference: dict, checksums: dict) -> dict:
    """Read-only: rebuild everything from local ZIPs and compare bytes."""
    inventory = checksum_inventory_from(config, checksums)
    identifier = dataset_id(config, schema, inventory)
    dataset_dir = store.dataset_dir(identifier)
    manifest_path = dataset_dir / "aggtrades_manifest.json"
    manifest = _load_json(manifest_path, "aggtrades manifest")
    if (manifest.get("schema") != "track_b.b2_aggtrades_180d_manifest.v1"
            or manifest.get("state") != "COMPLETE"
            or manifest.get("dataset_id") != identifier
            or not _SHA40.fullmatch(str(manifest.get("execution_commit_sha")))
            or manifest.get("economic_metrics_computed") is not False
            or manifest.get("candidate_executed") is not False
            or manifest.get("c06_consumed") is not False
            or manifest.get("validation_consumed") is not False
            or manifest.get("test_consumed") is not False
            or manifest.get("market_coverage_is_complete") is not False):
        raise AggTradesError("aggTrades manifest metadata/state/flags invalid")
    if (manifest.get("config_sha256") != artifacts.sha256_bytes(artifacts.canonical_json_bytes(config))
            or manifest.get("schema_sha256") != artifacts.sha256_bytes(artifacts.canonical_json_bytes(schema))
            or manifest.get("source", {}).get("checksum_inventory") != inventory):
        raise AggTradesError("aggTrades manifest identity differs from frozen config/schema/inventory")

    per_symbol, records = aggregate_from_archives(config, store, checksums)
    for symbol in config["symbols"]:
        per_symbol[symbol]["reconciliation"] = reconcile(
            symbol, per_symbol[symbol]["rows"], reference, config)
    reconciliation = build_reconciliation_report(config, per_symbol)  # DIAGNOSTIC, non-blocking
    quality = build_quality_report(config, per_symbol)
    inventory_report = build_source_inventory(config, records)

    for symbol in config["symbols"]:
        published = (dataset_dir / f"microstructure/{symbol}_1m.csv").read_bytes()
        if published != micro_csv_bytes(per_symbol[symbol]["rows"]):
            raise AggTradesError(f"published microstructure CSV differs for {symbol}")
    for name, expected_obj in (("source_inventory.json", inventory_report),
                               ("quality_report.json", quality),
                               ("reconciliation_report.json", reconciliation)):
        body = (dataset_dir / name).read_bytes()
        if body != artifacts.canonical_json_bytes(expected_obj):
            raise AggTradesError(f"published report differs from regenerated {name}")
    _verify_manifest_files(dataset_dir, manifest_path, manifest.get("artifacts"))
    return {
        "dataset_id": identifier,
        "dataset_dir": dataset_dir,
        "manifest": manifest,
        "manifest_sha256": artifacts.sha256_file(manifest_path),
        "quality_report": quality,
        "reconciliation_report": reconciliation,
        "source_inventory": inventory_report,
    }


# --------------------------------------------------------------------------- #
# FASE 2 wrappers: reference from the verified B2 1m history
# --------------------------------------------------------------------------- #
def load_history_reference(config: dict, *, b2_output_root: Path,
                           root: Path | None = None) -> tuple[dict, str]:
    """Build the reconciliation authority from the verified B2 1m history."""
    from b2data import extension_180d as b2ext  # lazy: avoid import cycle
    from b34 import analytic

    base = (root or repo_root()).resolve()
    history = b2ext.verify_history(output_root=Path(b2_output_root), root=base)
    if history["dataset_id"] != config["reconciliation"]["history_dataset_id"]:
        raise ReconciliationError("verified history dataset id differs from frozen reconciliation lineage")
    window = config["window"]
    reference: dict[str, dict] = {}
    for symbol in config["symbols"]:
        rows: list = []
        for meta in history["progress"]["symbols"][symbol]["pages"]:
            page = json.loads((history["store"].dataset_dir / meta["relative_path"]).read_text(encoding="utf-8"))
            rows.extend(page)
        bars = analytic.parse_kline_rows(rows, source=f"{symbol}.history", with_volume=True)
        reference[symbol] = {
            bar["open_time"]: {"open": bar["open"], "high": bar["high"], "low": bar["low"],
                               "close": bar["close"], "volume": bar["volume"],
                               "quote_volume": bar["quote_volume"], "trade_count": bar["trade_count"]}
            for bar in bars
            if window["start_ms"] <= bar["open_time"] < window["end_ms_exclusive"]}
    return reference, history["manifest_sha256"]
