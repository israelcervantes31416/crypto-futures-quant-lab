"""Offline fail-closed guards for the B2.3b public aggTrades 180d archive.

No network, no real archives, no economic metrics: small synthetic fixtures
exercise the download/resume, ZIP safety, seven-column schema, buyer-maker
mapping, one-minute aggregation, window filter, reconciliation and the
read-only verifier, and assert C06/VALIDATION/TEST remain unconsumed.
"""
from __future__ import annotations

import copy
import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from b2data import aggtrades_archive as agg
from b2data import artifacts


ROOT = Path(__file__).resolve().parents[1]
JAN1 = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
JAN_END = int(datetime(2026, 2, 1, tzinfo=timezone.utc).timestamp() * 1000)


# --------------------------------------------------------------------------- #
# Fixture builders
# --------------------------------------------------------------------------- #
def events_to_csv(rows, *, header=True):
    lines = [agg.AGGTRADES_HEADER] if header else []
    for row in rows:
        lines.append(",".join([
            str(row["agg_trade_id"]), agg.dec_str(row["price"]), agg.dec_str(row["quantity"]),
            str(row["first_trade_id"]), str(row["last_trade_id"]),
            str(row["transact_time"]), "true" if row["is_buyer_maker"] else "false"]))
    return ("\n".join(lines) + "\n").encode("utf-8")


def raw_event(agg_id, price, qty, first, last, transact, maker):
    """Validated-shape event: price/quantity are Decimal (as parse_events yields)."""
    return {"agg_trade_id": agg_id, "price": Decimal(price), "quantity": Decimal(qty),
            "first_trade_id": first, "last_trade_id": last,
            "transact_time": transact, "is_buyer_maker": maker}


def make_zip(member_name, body):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(member_name, body)
    return buffer.getvalue()


def checksum_body(zip_bytes, zip_name):
    return f"{hashlib.sha256(zip_bytes).hexdigest()}  {zip_name}\n".encode("ascii")


class FakeResponse:
    def __init__(self, body, status=200):
        self._stream = io.BytesIO(body)
        self.status = status
        self.headers = {"Content-Length": str(len(body))}

    def read(self, size=-1):
        return self._stream.read(size)

    def getcode(self):
        return self.status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeHTTP:
    """Serve a url->bytes map; count requests to prove resume/no-refetch."""

    def __init__(self, payloads):
        self.payloads = dict(payloads)
        self.gets: list[str] = []

    def __call__(self, request, timeout=None):
        url = request.get_full_url()
        method = request.get_method()
        if url not in self.payloads:
            raise OSError(f"404 {url}")
        body = self.payloads[url]
        if method == "HEAD":
            return FakeResponse(b"", status=200)
        self.gets.append(url)
        return FakeResponse(body)


def synthetic_config(symbols=("AAAUSDT",)):
    """A coherent one-month, three-minute config for full roundtrips."""
    start = JAN1
    end = JAN1 + 3 * agg.MINUTE_MS
    return {
        "schema_version": "1.0-aggtrades-180d",
        "aggregator_version": "1.0",
        "venue": "BINANCE_USDM",
        "symbols": list(symbols),
        "source": {
            "provider": "BINANCE_DATA_VISION",
            "base_url": "https://data.binance.vision/data/futures/um/",
            "monthly_path_template": "monthly/aggTrades/{symbol}/{symbol}-aggTrades-{period}.zip",
            "daily_path_template": "daily/aggTrades/{symbol}/{symbol}-aggTrades-{period}.zip",
            "checksum_suffix": ".CHECKSUM",
            "rest_aggtrades_used_for_history": False,
        },
        "window": {"start_ms": start, "end_ms_exclusive": end, "minute_ms": 60000,
                   "expected_minutes_per_symbol": 3},
        "monthly_periods": ["2026-01"],
        "daily_periods": [],
        "expected_archives_per_symbol": 1,
        "expected_archives_total": 1 * len(symbols),
        "reconciliation": {
            "mode": "internal_gate_kline_diagnostic",
            "history_dataset_id": "b2_history_synth",
            "internal_identity_relative_tolerance": "1e-8",
            "kline_cross_check_blocks_complete": False,
            "coverage_status_tolerance": "1e-5",
            "coverage_status_values": ["EXACT_OR_NEAR", "COVERAGE_GAP"],
            "trade_count_is_diagnostic": True,
            "c06_requires_coverage_gap_policy": True,
            "market_coverage_is_complete": False,
        },
        "disk_precheck": {"compressed_multiplier": "2.2", "free_margin_gib": 5},
        "download": {"user_agent": "test-agent"},
    }


def three_minute_events():
    """Twelve events across three minutes with known aggregates."""
    rows = []
    agg_id = 1
    for m in range(3):
        base_t = JAN1 + m * agg.MINUTE_MS + 100
        specs = [("100", "2", False), ("101", "1", False), ("100", "3", True), ("99", "1", False)]
        first_trade = agg_id * 10
        for i, (price, qty, maker) in enumerate(specs):
            rows.append(raw_event(agg_id, price, qty, first_trade, first_trade + 1,
                                  base_t + i, maker))
            agg_id += 1
            first_trade = first_trade + 2
    return rows


def reference_from_events(symbol, rows, window):
    """Independent per-minute OHLCV authority derived from the same events."""
    minutes: dict[int, dict] = {}
    for row in rows:
        minute = (row["transact_time"] // agg.MINUTE_MS) * agg.MINUTE_MS
        if not window["start_ms"] <= minute < window["end_ms_exclusive"]:
            continue
        price = Decimal(row["price"])
        qty = Decimal(row["quantity"])
        bar = minutes.setdefault(minute, {
            "open": price, "high": price, "low": price, "close": price,
            "volume": Decimal(0), "quote_volume": Decimal(0), "trade_count": 0})
        bar["high"] = max(bar["high"], price)
        bar["low"] = min(bar["low"], price)
        bar["close"] = price
        bar["volume"] += qty
        bar["quote_volume"] += price * qty
        bar["trade_count"] += row["last_trade_id"] - row["first_trade_id"] + 1
    return {symbol: minutes}


def build_synth_dataset(tmp, config, rows, *, reference=None, execution="a" * 40):
    store = agg.AggTradesStore(Path(tmp), config)
    symbol = config["symbols"][0]
    zip_name = f"{symbol}-aggTrades-2026-01.zip"
    csv_name = f"{symbol}-aggTrades-2026-01.csv"
    zip_bytes = make_zip(csv_name, events_to_csv(rows))
    base = config["source"]["base_url"]
    rel = f"monthly/aggTrades/{symbol}/{zip_name}"
    payloads = {base + rel: zip_bytes, base + rel + ".CHECKSUM": checksum_body(zip_bytes, zip_name)}
    client = agg.DataVisionClient(base_url=base, user_agent="t", opener=FakeHTTP(payloads),
                                  sleep=lambda *_: None)
    checksums = agg.download_all(config, store, client)
    per_symbol, records = agg.aggregate_from_archives(config, store, checksums)
    if reference is None:
        reference = reference_from_events(symbol, rows, config["window"])
    schema = {"synthetic": True}
    result = agg.build_dataset(
        config=config, schema=schema, store=store, per_symbol=per_symbol,
        records=records, reference=reference, checksums=checksums,
        execution_commit_sha=execution, history_manifest_sha256="b" * 64)
    return store, schema, checksums, reference, result


# --------------------------------------------------------------------------- #
# Inventory / identity / config
# --------------------------------------------------------------------------- #
class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.config, self.schema = agg.load_config_and_schema(ROOT)

    def test_inventory_is_exactly_46_and_split_23_23(self):
        inventory = agg.expected_inventory(self.config)
        self.assertEqual(len(inventory), 46)
        for symbol in ("BTCUSDT", "ETHUSDT"):
            monthly = [e for e in inventory if e.symbol == symbol and e.kind == "monthly"]
            daily = [e for e in inventory if e.symbol == symbol and e.kind == "daily"]
            self.assertEqual((len(monthly), len(daily)), (6, 17))

    def test_monthly_and_daily_urls_match_official_layout(self):
        inventory = agg.expected_inventory(self.config)
        monthly = next(e for e in inventory if e.symbol == "BTCUSDT" and e.kind == "monthly")
        daily = next(e for e in inventory if e.symbol == "ETHUSDT" and e.kind == "daily")
        self.assertEqual(monthly.zip_rel_url,
                         "monthly/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2026-01.zip")
        self.assertEqual(monthly.checksum_rel_url, monthly.zip_rel_url + ".CHECKSUM")
        self.assertTrue(daily.zip_rel_url.startswith("daily/aggTrades/ETHUSDT/ETHUSDT-aggTrades-2026-07-"))

    def test_config_pins_public_read_only_and_blocked_authorizations(self):
        self.assertFalse(self.config["authentication_allowed"])
        self.assertFalse(self.config["source"]["rest_aggtrades_used_for_history"])
        blocked = {k: v for k, v in self.config["authorizations"].items()
                   if k != "data_acquisition_authorized"}
        self.assertTrue(all(value is False for value in blocked.values()), blocked)
        self.assertTrue(self.config["authorizations"]["data_acquisition_authorized"])

    def test_schema_rejects_mutated_safety_fields(self):
        for path, value in (
                (("authentication_allowed",), True),
                (("authorizations", "out_of_sample_consumption_allowed"), True),
                (("authorizations", "c06_authorized"), True),
                (("reconciliation", "quote_relative_error_max"), "1e-2")):
            mutated = copy.deepcopy(self.config)
            target = mutated
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
            self.assertTrue(artifacts.validate_json_schema(mutated, self.schema), path)

    def test_dataset_id_is_deterministic_and_binds_checksums(self):
        inv1 = {s: {"z": "0" * 64} for s in self.config["symbols"]}
        inv2 = {s: {"z": "1" * 64} for s in self.config["symbols"]}
        first = agg.dataset_id(self.config, self.schema, inv1)
        self.assertEqual(first, agg.dataset_id(self.config, self.schema, inv1))
        self.assertNotEqual(first, agg.dataset_id(self.config, self.schema, inv2))
        self.assertTrue(first.startswith("b2_aggtrades_180d_"))


# --------------------------------------------------------------------------- #
# Checksum / ZIP safety
# --------------------------------------------------------------------------- #
class ChecksumAndZipTests(unittest.TestCase):
    def test_checksum_parses_and_rejects_wrong_name_or_digest(self):
        good = b"%s  X-aggTrades-2026-01.zip\n" % (b"a" * 64)
        self.assertEqual(agg.parse_checksum_file(good.decode(), "X-aggTrades-2026-01.zip"), "a" * 64)
        with self.assertRaises(agg.SourceError):
            agg.parse_checksum_file(good.decode(), "OTHER.zip")
        with self.assertRaises(agg.SourceError):
            agg.parse_checksum_file("nothex  X.zip", "X.zip")

    def test_single_csv_is_returned(self):
        body = events_to_csv([raw_event(1, "100", "1", 0, 0, JAN1, False)])
        zip_bytes = make_zip("S-aggTrades-2026-01.csv", body)
        self.assertEqual(agg.read_single_csv(zip_bytes, "S-aggTrades-2026-01.csv"), body)

    def test_zip_traversal_member_is_rejected(self):
        zip_bytes = make_zip("../evil.csv", b"x")
        with self.assertRaises(agg.SourceError):
            agg.read_single_csv(zip_bytes, "S.csv")

    def test_zip_with_more_than_one_csv_is_rejected(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("a.csv", b"x")
            archive.writestr("b.csv", b"y")
        with self.assertRaises(agg.SourceError):
            agg.read_single_csv(buffer.getvalue(), "a.csv")


# --------------------------------------------------------------------------- #
# CSV schema + row validation
# --------------------------------------------------------------------------- #
class SchemaAndRowTests(unittest.TestCase):
    def test_header_and_headerless_are_accepted_equally(self):
        rows = [raw_event(1, "100", "2", 0, 1, JAN1, False),
                raw_event(2, "101", "1", 2, 2, JAN1 + 1, True)]
        headered = agg.parse_events(events_to_csv(rows, header=True),
                                    period_start_ms=JAN1, period_end_ms_exclusive=JAN_END)
        headerless = agg.parse_events(events_to_csv(rows, header=False),
                                      period_start_ms=JAN1, period_end_ms_exclusive=JAN_END)
        self.assertEqual(headered, headerless)
        self.assertEqual(headered[0]["is_buyer_maker"], False)
        self.assertEqual(headered[1]["is_buyer_maker"], True)

    def test_wrong_schema_is_rejected(self):
        with self.assertRaises(agg.SchemaError):
            agg.parse_events(b"a,b,c,d,e,f\n1,2,3,4,5,6\n",
                             period_start_ms=JAN1, period_end_ms_exclusive=JAN_END)
        with self.assertRaises(agg.SchemaError):  # eight fields is not the schema
            agg.parse_events(b"1,2,3,4,5,6,7,8\n",
                             period_start_ms=JAN1, period_end_ms_exclusive=JAN_END)

    def test_row_contract_violations_fail_closed(self):
        base = dict(period_start_ms=JAN1, period_end_ms_exclusive=JAN_END)
        with self.assertRaises(agg.RowError):  # non-monotone agg id
            agg.parse_events(events_to_csv([raw_event(2, "1", "1", 0, 0, JAN1, False),
                                            raw_event(1, "1", "1", 1, 1, JAN1 + 1, False)]), **base)
        with self.assertRaises(agg.RowError):  # transact regression
            agg.parse_events(events_to_csv([raw_event(1, "1", "1", 0, 0, JAN1 + 5, False),
                                            raw_event(2, "1", "1", 1, 1, JAN1 + 1, False)]), **base)
        with self.assertRaises(agg.RowError):  # first>last trade id
            agg.parse_events(events_to_csv([raw_event(1, "1", "1", 9, 0, JAN1, False)]), **base)
        with self.assertRaises(agg.RowError):  # non-positive price
            agg.parse_events(events_to_csv([raw_event(1, "0", "1", 0, 0, JAN1, False)]), **base)
        with self.assertRaises(agg.RowError):  # timestamp outside file period
            agg.parse_events(events_to_csv([raw_event(1, "1", "1", 0, 0, JAN_END + 1, False)]), **base)
        with self.assertRaises(agg.RowError):  # ambiguous boolean
            agg.parse_events(b"1,1,1,0,0,%d,TRUE\n" % JAN1, **base)


# --------------------------------------------------------------------------- #
# Aggregation
# --------------------------------------------------------------------------- #
class AggregationTests(unittest.TestCase):
    def _one_minute(self, rows):
        window = {"start_ms": JAN1, "end_ms_exclusive": JAN1 + agg.MINUTE_MS}
        aggregator = agg.MinuteAggregator("S", window)
        aggregator.add_events(rows)
        return aggregator.finalize()[0]

    def test_ohlc_vwap_imbalance_side_switch_and_taker_mapping(self):
        rows = [raw_event(1, "100", "2", 0, 1, JAN1 + 1, False),
                raw_event(2, "101", "1", 2, 2, JAN1 + 2, False),
                raw_event(3, "100", "3", 3, 5, JAN1 + 3, True),
                raw_event(4, "99", "1", 6, 6, JAN1 + 4, False)]
        row = self._one_minute(rows)
        self.assertEqual((row["open"], row["high"], row["low"], row["close"]),
                         ("100", "101", "99", "99"))
        self.assertEqual(row["total_base_qty"], "7")
        self.assertEqual(row["total_quote_qty"], "700")
        self.assertEqual(row["vwap"], "100")
        self.assertEqual(row["taker_buy_base_qty"], "4")
        self.assertEqual(row["taker_sell_base_qty"], "3")
        self.assertEqual(row["signed_quote_qty"], "100")
        self.assertEqual(row["quote_imbalance"], "0.142857142857")
        self.assertEqual(row["side_switch_count"], "2")
        self.assertEqual(row["constituent_trade_span_count"], "7")
        self.assertEqual(row["max_event_base_qty"], "3")
        self.assertEqual(row["agg_event_count"], "4")

    def test_window_filter_excludes_out_of_range_minutes(self):
        window = {"start_ms": JAN1 + agg.MINUTE_MS, "end_ms_exclusive": JAN1 + 2 * agg.MINUTE_MS}
        aggregator = agg.MinuteAggregator("S", window)
        aggregator.add_events([
            raw_event(1, "100", "1", 0, 0, JAN1 + 5, False),                    # before window
            raw_event(2, "100", "1", 1, 1, JAN1 + agg.MINUTE_MS + 5, False),    # in window
            raw_event(3, "100", "1", 2, 2, JAN1 + 2 * agg.MINUTE_MS + 5, False)])  # after window
        rows = aggregator.finalize()
        self.assertEqual(len(rows), 1)
        self.assertEqual(aggregator.rows_raw, 3)
        self.assertEqual(aggregator.rows_in_window, 1)

    def test_empty_minute_fails_closed(self):
        window = {"start_ms": JAN1, "end_ms_exclusive": JAN1 + 2 * agg.MINUTE_MS}
        aggregator = agg.MinuteAggregator("S", window)
        aggregator.add_events([raw_event(1, "100", "1", 0, 0, JAN1 + 5, False)])
        with self.assertRaises(agg.WindowError):
            aggregator.finalize()

    def test_duplicate_agg_id_across_files_fails_closed(self):
        window = {"start_ms": JAN1, "end_ms_exclusive": JAN1 + agg.MINUTE_MS}
        aggregator = agg.MinuteAggregator("S", window)
        aggregator.add_events([raw_event(1, "100", "1", 0, 0, JAN1 + 1, False)])
        with self.assertRaises(agg.RowError):
            aggregator.add_events([raw_event(1, "100", "1", 1, 1, JAN1 + 2, False)])
        self.assertEqual(aggregator.duplicate_count, 1)


# --------------------------------------------------------------------------- #
# Reconciliation
# --------------------------------------------------------------------------- #
class ReconciliationTests(unittest.TestCase):
    """B2.3b v3: kline cross-check is DIAGNOSTIC ONLY; it never gates COMPLETE."""

    def setUp(self):
        self.config = synthetic_config()
        self.events = three_minute_events()  # 3 minutes, base=7 quote=700 each; one UTC day
        aggregator = agg.MinuteAggregator("AAAUSDT", self.config["window"])
        aggregator.add_events(self.events)
        self.rows = aggregator.finalize()
        self.reference = reference_from_events("AAAUSDT", self.events, self.config["window"])
        self.minutes = sorted(self.reference["AAAUSDT"])

    def test_reconcile_never_blocks_and_reports_coverage(self):
        r = agg.reconcile("AAAUSDT", self.rows, self.reference, self.config)
        self.assertFalse(r["kline_cross_check_blocks_complete"])
        self.assertEqual(r["coverage_status_counts"], {"EXACT_OR_NEAR": 1, "COVERAGE_GAP": 0})
        self.assertEqual(r["daily"][0]["coverage_status"], "EXACT_OR_NEAR")
        self.assertEqual(r["window"]["coverage_base_ratio"], "1")

    def test_boundary_transfer_conserving_the_day_is_exact_or_near(self):
        # move base+quote between adjacent minutes: per-minute differs, day total conserved
        ref = copy.deepcopy(self.reference)
        m0, m1 = self.minutes[0], self.minutes[1]
        ref["AAAUSDT"][m0]["volume"] -= Decimal("1"); ref["AAAUSDT"][m1]["volume"] += Decimal("1")
        ref["AAAUSDT"][m0]["quote_volume"] -= Decimal("100"); ref["AAAUSDT"][m1]["quote_volume"] += Decimal("100")
        r = agg.reconcile("AAAUSDT", self.rows, ref, self.config)
        self.assertEqual(r["coverage_status_counts"], {"EXACT_OR_NEAR": 1, "COVERAGE_GAP": 0})
        self.assertGreaterEqual(r["mismatch"]["minute_mismatch_count"], 2)  # recorded only

    def test_coverage_gap_is_recorded_not_blocking(self):
        ref = copy.deepcopy(self.reference)
        ref["AAAUSDT"][self.minutes[0]]["volume"] += Decimal("1")        # kline > agg, uncompensated
        ref["AAAUSDT"][self.minutes[0]]["quote_volume"] += Decimal("100")
        r = agg.reconcile("AAAUSDT", self.rows, ref, self.config)        # must NOT raise
        self.assertEqual(r["coverage_status_counts"], {"EXACT_OR_NEAR": 0, "COVERAGE_GAP": 1})
        self.assertEqual(r["daily"][0]["coverage_status"], "COVERAGE_GAP")
        self.assertEqual(r["daily"][0]["residual_sign"], 1)             # aggTrades below kline
        self.assertEqual(r["coverage_stats"]["residual_sign_days"]["agg_below_kline"], 1)

    def test_tiny_gap_within_tolerance_is_exact_or_near(self):
        ref = copy.deepcopy(self.reference)
        ref["AAAUSDT"][self.minutes[0]]["quote_volume"] += Decimal("0.0001")  # ~4.8e-8 of the day
        r = agg.reconcile("AAAUSDT", self.rows, ref, self.config)
        self.assertEqual(r["daily"][0]["coverage_status"], "EXACT_OR_NEAR")


class InternalIdentityAndBoundaryTests(unittest.TestCase):
    def test_internal_taker_split_violation_fails_closed(self):
        window = {"start_ms": JAN1, "end_ms_exclusive": JAN1 + agg.MINUTE_MS}
        aggregator = agg.MinuteAggregator("S", window)
        aggregator.add_events([raw_event(1, "100", "2", 0, 0, JAN1 + 1, False)])
        aggregator.minutes[JAN1]["taker_buy_base_qty"] = Decimal("999")  # corrupt split identity
        with self.assertRaises(agg.WindowError):
            aggregator.finalize()

    def test_vwap_identity_holds_within_internal_tolerance(self):
        window = {"start_ms": JAN1, "end_ms_exclusive": JAN1 + agg.MINUTE_MS}
        aggregator = agg.MinuteAggregator("S", window)
        aggregator.add_events([raw_event(1, "100", "3", 0, 0, JAN1 + 1, False),
                               raw_event(2, "101", "7", 1, 1, JAN1 + 2, True)])
        row = aggregator.finalize(Decimal("1e-8"))[0]
        v, b, q = (Decimal(row["vwap"]), Decimal(row["total_base_qty"]),
                   Decimal(row["total_quote_qty"]))
        self.assertLessEqual(abs(v * b - q) / q, Decimal("1e-8"))

    def test_boundary_event_at_59_998ms_floors_into_its_minute(self):
        window = {"start_ms": JAN1, "end_ms_exclusive": JAN1 + 2 * agg.MINUTE_MS}
        aggregator = agg.MinuteAggregator("S", window)
        aggregator.add_events([
            raw_event(1, "100", "1", 0, 0, JAN1 + 59998, False),           # 00:00:59.998 -> minute0
            raw_event(2, "100", "1", 1, 1, JAN1 + agg.MINUTE_MS, False)])  # 00:01:00.000 -> minute1
        rows = aggregator.finalize()
        self.assertEqual(rows[0]["last_event_ms"], str(JAN1 + 59998))
        self.assertEqual(rows[1]["first_event_ms"], str(JAN1 + agg.MINUTE_MS))

    def test_wide_span_aggtrade_is_not_split_across_minutes(self):
        # An aggTrade whose constituent trade ids span 101 trades, stamped just before the
        # boundary, stays WHOLE in its floor-minute (we never split to mimic klines).
        window = {"start_ms": JAN1, "end_ms_exclusive": JAN1 + 2 * agg.MINUTE_MS}
        aggregator = agg.MinuteAggregator("S", window)
        aggregator.add_events([
            raw_event(1, "100", "5", 0, 100, JAN1 + 59999, False),
            raw_event(2, "100", "1", 101, 101, JAN1 + agg.MINUTE_MS + 1, False)])
        rows = aggregator.finalize()
        self.assertEqual(rows[0]["total_base_qty"], "5")
        self.assertEqual(rows[0]["constituent_trade_span_count"], "101")
        self.assertEqual(rows[1]["total_base_qty"], "1")


# --------------------------------------------------------------------------- #
# Download / resume
# --------------------------------------------------------------------------- #
class DownloadResumeTests(unittest.TestCase):
    def test_checksum_mismatch_fails_and_no_zip_is_kept(self):
        config = synthetic_config()
        with tempfile.TemporaryDirectory() as tmp:
            store = agg.AggTradesStore(Path(tmp), config)
            symbol = "AAAUSDT"
            zip_name = f"{symbol}-aggTrades-2026-01.zip"
            good = make_zip(f"{symbol}-aggTrades-2026-01.csv",
                            events_to_csv([raw_event(1, "1", "1", 0, 0, JAN1, False)]))
            base = config["source"]["base_url"]
            rel = f"monthly/aggTrades/{symbol}/{zip_name}"
            # checksum advertises `good` but the served zip is corrupted.
            payloads = {base + rel: good + b"CORRUPT",
                        base + rel + ".CHECKSUM": checksum_body(good, zip_name)}
            client = agg.DataVisionClient(base_url=base, user_agent="t",
                                          opener=FakeHTTP(payloads), sleep=lambda *_: None)
            with self.assertRaises(agg.SourceError):
                agg.download_all(config, store, client)
            self.assertFalse(store.zip_path_exists(symbol, zip_name))

    def test_resume_reuses_verified_zip_without_refetch(self):
        config = synthetic_config()
        with tempfile.TemporaryDirectory() as tmp:
            _store, _schema, _checksums, _ref, _result = build_synth_dataset(
                tmp, config, three_minute_events())
            # Second acquisition must not GET the archive again (already verified).
            store = agg.AggTradesStore(Path(tmp), config)
            symbol = "AAAUSDT"
            zip_name = f"{symbol}-aggTrades-2026-01.zip"
            zip_bytes = store.zip_path(agg.expected_inventory(config)[0]).read_bytes()
            base = config["source"]["base_url"]
            rel = f"monthly/aggTrades/{symbol}/{zip_name}"
            http = FakeHTTP({base + rel: zip_bytes, base + rel + ".CHECKSUM": checksum_body(zip_bytes, zip_name)})
            client = agg.DataVisionClient(base_url=base, user_agent="t", opener=http, sleep=lambda *_: None)
            agg.download_all(config, store, client)
            self.assertEqual(http.gets, [])

    def test_stale_part_file_is_discarded_on_resume(self):
        config = synthetic_config()
        with tempfile.TemporaryDirectory() as tmp:
            store = agg.AggTradesStore(Path(tmp), config)
            entry = agg.expected_inventory(config)[0]
            part = store.zip_path(entry).with_name(store.zip_path(entry).name + ".part")
            part.parent.mkdir(parents=True, exist_ok=True)
            part.write_bytes(b"garbage-partial")
            zip_bytes = make_zip("AAAUSDT-aggTrades-2026-01.csv",
                                 events_to_csv([raw_event(1, "1", "1", 0, 0, JAN1, False)]))
            base = config["source"]["base_url"]
            rel = entry.zip_rel_url
            client = agg.DataVisionClient(
                base_url=base, user_agent="t", sleep=lambda *_: None,
                opener=FakeHTTP({base + rel: zip_bytes,
                                 base + rel + ".CHECKSUM": checksum_body(zip_bytes, entry.zip_name)}))
            agg.download_all(config, store, client)
            self.assertFalse(part.exists())
            self.assertTrue(store.zip_path(entry).is_file())


# --------------------------------------------------------------------------- #
# Full build + read-only verifier
# --------------------------------------------------------------------------- #
class BuildAndVerifyTests(unittest.TestCase):
    def _snapshot(self, dataset_dir):
        return {p.relative_to(dataset_dir).as_posix(): artifacts.sha256_file(p)
                for p in dataset_dir.rglob("*") if p.is_file()}

    def test_build_then_verify_roundtrip_and_sealed_flags(self):
        config = synthetic_config()
        with tempfile.TemporaryDirectory() as tmp:
            store, schema, checksums, reference, result = build_synth_dataset(
                tmp, config, three_minute_events())
            manifest = result["manifest"]
            self.assertEqual(manifest["state"], "COMPLETE")
            for flag in ("economic_metrics_computed", "candidate_executed",
                         "c06_consumed", "validation_consumed", "test_consumed",
                         "market_coverage_is_complete"):
                self.assertIs(manifest[flag], False, flag)
            self.assertFalse(manifest["reconciliation"]["kline_cross_check_blocks_complete"])
            verified = agg.verify_dataset(config=config, schema=schema, store=store,
                                          reference=reference, checksums=checksums)
            self.assertEqual(verified["dataset_id"], result["dataset_id"])
            # exact synthetic -> no coverage gap recorded; kline check is diagnostic-only
            self.assertFalse(verified["reconciliation_report"]["any_coverage_gap_days"])
            # Manifest never lists itself.
            listed = {item["relative_path"] for item in manifest["artifacts"]}
            self.assertNotIn("aggtrades_manifest.json", listed)

    def test_verifier_makes_no_writes(self):
        config = synthetic_config()
        with tempfile.TemporaryDirectory() as tmp:
            store, schema, checksums, reference, result = build_synth_dataset(
                tmp, config, three_minute_events())
            dataset_dir = result["dataset_dir"]
            before = self._snapshot(dataset_dir)
            archives_before = self._snapshot(store.archives_dir)
            agg.verify_dataset(config=config, schema=schema, store=store,
                               reference=reference, checksums=checksums)
            self.assertEqual(before, self._snapshot(dataset_dir))
            self.assertEqual(archives_before, self._snapshot(store.archives_dir))

    def test_corrupted_microstructure_csv_is_rejected(self):
        config = synthetic_config()
        with tempfile.TemporaryDirectory() as tmp:
            store, schema, checksums, reference, result = build_synth_dataset(
                tmp, config, three_minute_events())
            target = result["dataset_dir"] / "microstructure/AAAUSDT_1m.csv"
            body = target.read_bytes().replace(b"100", b"999", 1)
            target.write_bytes(body)
            with self.assertRaises(agg.AggTradesError):
                agg.verify_dataset(config=config, schema=schema, store=store,
                                   reference=reference, checksums=checksums)

    def test_corrupted_report_is_rejected(self):
        config = synthetic_config()
        with tempfile.TemporaryDirectory() as tmp:
            store, schema, checksums, reference, result = build_synth_dataset(
                tmp, config, three_minute_events())
            target = result["dataset_dir"] / "quality_report.json"
            payload = json.loads(target.read_text(encoding="utf-8"))
            payload["symbols"]["AAAUSDT"]["duplicate_count"] = 99
            target.write_bytes(artifacts.canonical_json_bytes(payload))
            with self.assertRaises(agg.AggTradesError):
                agg.verify_dataset(config=config, schema=schema, store=store,
                                   reference=reference, checksums=checksums)

    def test_build_succeeds_with_coverage_gap_recorded(self):
        # v3: a kline coverage gap does NOT block COMPLETE (it is recorded as diagnostic).
        config = synthetic_config()
        rows = three_minute_events()
        gap_reference = reference_from_events("AAAUSDT", rows, config["window"])
        first = min(gap_reference["AAAUSDT"])
        gap_reference["AAAUSDT"][first]["volume"] += Decimal("5")      # kline > aggTrades
        gap_reference["AAAUSDT"][first]["quote_volume"] += Decimal("500")
        with tempfile.TemporaryDirectory() as tmp:
            store, schema, checksums, reference, result = build_synth_dataset(
                tmp, config, rows, reference=gap_reference)
            self.assertEqual(result["manifest"]["state"], "COMPLETE")   # published despite gap
            recon = result["reconciliation_report"]["symbols"]["AAAUSDT"]
            self.assertEqual(recon["coverage_status_counts"]["COVERAGE_GAP"], 1)
            self.assertTrue(result["reconciliation_report"]["any_coverage_gap_days"])
            # and it re-verifies read-only without error
            agg.verify_dataset(config=config, schema=schema, store=store,
                               reference=reference, checksums=checksums)


# --------------------------------------------------------------------------- #
# Disk precheck arithmetic
# --------------------------------------------------------------------------- #
class DiskPrecheckTests(unittest.TestCase):
    def test_precheck_requires_headroom(self):
        config = synthetic_config()
        gib = agg.GIB
        ok = agg.disk_precheck(config, 9 * gib, 40 * gib)
        self.assertTrue(ok["sufficient"])
        self.assertEqual(ok["deficit_bytes"], 0)
        short = agg.disk_precheck(config, 20 * gib, 30 * gib)
        self.assertFalse(short["sufficient"])
        self.assertGreater(short["deficit_bytes"], 0)


class StreamingTests(unittest.TestCase):
    def test_open_single_csv_lines_streams_events_bounded(self):
        rows = [raw_event(1, "100", "2", 0, 1, JAN1, False),
                raw_event(2, "101", "1", 2, 2, JAN1 + 1, True)]
        zip_bytes = make_zip("S-aggTrades-2026-01.csv", events_to_csv(rows))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "S-aggTrades-2026-01.zip"
            path.write_bytes(zip_bytes)
            with agg.open_single_csv_lines(path, "S-aggTrades-2026-01.csv") as lines:
                events = list(agg.iter_events(
                    lines, period_start_ms=JAN1, period_end_ms_exclusive=JAN_END))
        self.assertEqual([e["agg_trade_id"] for e in events], [1, 2])
        self.assertEqual(events[0]["price"], Decimal("100"))
        self.assertEqual(events[1]["is_buyer_maker"], True)


class CanonAndPythonAllowlistTests(unittest.TestCase):
    def test_new_python_files_are_allowlisted(self):
        import sys
        sys.path.insert(0, str(ROOT / "bibliografia"))
        import validate_research as validator  # noqa: E402
        for rel in ("b2data/aggtrades_archive.py", "tests/test_b2_aggtrades_archive.py"):
            self.assertIn(rel, validator.EXPECTED_PYTHON_FILES, rel)


if __name__ == "__main__":
    unittest.main()
