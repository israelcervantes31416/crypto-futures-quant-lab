"""Focal offline guard for B2.2a — historical 1m pagination/continuity core,
plus the three PR #27 LOW hardenings (exchangeInfo dedup/marginAsset and the
fail-closed minimal JSON-schema validator).

Fully offline, deterministic and fast: pure synthetic pages, no network, no
current date, no large data sets.
"""
from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from b2data import artifacts  # noqa: E402
from b2data import binance_usdm_public as pub  # noqa: E402
from b2data import cli  # noqa: E402
from b2data import history as hist  # noqa: E402

CONFIG_PATH = ROOT / "configs" / "track_b" / "b2_data_v1.0.json"
SCHEMA_PATH = ROOT / "schemas" / "track_b_b2_data.schema.json"
HISTORY_CONFIG_PATH = ROOT / "configs" / "track_b" / "b2_history_v1.0.json"
HISTORY_SCHEMA_PATH = ROOT / "schemas" / "track_b_b2_history.schema.json"

STEP = 60_000
START = 1_700_000_400_000                 # aligned to 60_000
COUNT = 10
END = START + COUNT * STEP                # exclusive


def kline_row(open_time: int, step: int = STEP, close_time: int | None = None) -> list:
    if close_time is None:
        close_time = open_time + step - 1
    return [open_time, "100.00", "101.00", "99.00", "100.50", "12.5",
            close_time, "1250.0", 7, "6.0", "600.0", "0"]


def kline_rows(first_open: int, n: int, step: int = STEP) -> list:
    return [kline_row(first_open + i * step) for i in range(n)]


def bar_dicts(first_open: int, n: int, step: int = STEP) -> list:
    return [{"open_time": first_open + i * step, "close_time": first_open + i * step + step - 1}
            for i in range(n)]


def sym(symbol="BTCUSDT", status="TRADING", contract="PERPETUAL",
        quote="USDT", margin="USDT", base=None) -> dict:
    return {"symbol": symbol, "pair": symbol, "contractType": contract, "status": status,
            "baseAsset": base or symbol[:-4], "quoteAsset": quote, "marginAsset": margin}


def exch(entries) -> dict:
    return {"timezone": "UTC", "serverTime": 1_700_000_000_000, "symbols": entries}


def window() -> hist.HistoryWindow:
    return hist.validate_window(START, END)


def history_config(*, count=COUNT, page_limit=4) -> dict:
    config = json.loads(HISTORY_CONFIG_PATH.read_text(encoding="utf-8"))
    config["start_utc"] = artifacts.iso_utc(START)
    config["end_utc_exclusive"] = artifacts.iso_utc(START + count * STEP)
    config["expected_bars_per_symbol"] = count
    config["expected_total_bars"] = count * len(config["symbols"])
    config["page_limit"] = page_limit
    return config


class FakeHistoryClient:
    """Cliente offline que entrega páginas sintéticas y registra cursores."""

    def __init__(self, *, server_time_ms=END + STEP, fail_after_pages=None, mutate=None):
        self.server_time_ms = server_time_ms
        self.fail_after_pages = fail_after_pages
        self.mutate = mutate
        self.server_calls = 0
        self.exchange_calls = 0
        self.page_calls = []

    def get_server_time(self):
        self.server_calls += 1
        body = json.dumps({"serverTime": self.server_time_ms}, separators=(",", ":")).encode()
        return pub.PublicResponse(
            "server_time", "GET", "/fapi/v1/time", {},
            "https://fapi.binance.com/fapi/v1/time", 200, body,
            {"x-mbx-used-weight-1m": "1"}, self.server_time_ms + 1, 1)

    def get_exchange_info(self):
        self.exchange_calls += 1
        body = json.dumps(exch([sym("BTCUSDT"), sym("ETHUSDT")]),
                          separators=(",", ":")).encode()
        return pub.PublicResponse(
            "exchange_info", "GET", "/fapi/v1/exchangeInfo", {},
            "https://fapi.binance.com/fapi/v1/exchangeInfo", 200, body,
            {"x-mbx-used-weight-1m": "2"}, self.server_time_ms + 2, 1)

    def get_historical_klines(self, symbol, interval, start_time_ms, end_time_ms, limit):
        if (self.fail_after_pages is not None
                and len(self.page_calls) >= self.fail_after_pages):
            raise pub.PublicRequestError("scripted partial network failure")
        call = {
            "symbol": symbol, "interval": interval, "startTime": start_time_ms,
            "endTime": end_time_ms, "limit": limit,
        }
        self.page_calls.append(call)
        rows = kline_rows(start_time_ms, limit)
        if self.mutate is not None:
            rows = self.mutate(call, rows)
        body = json.dumps(rows, separators=(",", ":")).encode()
        response = pub.PublicResponse(
            "historical_klines_1m", "GET", "/fapi/v1/klines", call,
            "https://fapi.binance.com/fapi/v1/klines", 200, body,
            {"x-mbx-used-weight-1m": str(5 + len(self.page_calls))},
            self.server_time_ms + 2 + len(self.page_calls), 1)
        return response, rows


# --------------------------------------------------------------------------- #
# 1-4: window and counts
# --------------------------------------------------------------------------- #
class WindowTests(unittest.TestCase):
    def test_valid_window(self):
        w = hist.validate_window(START, END)
        self.assertEqual((w.start_ms, w.end_ms_exclusive, w.interval_ms), (START, END, STEP))

    def test_start_not_before_end_fails(self):
        with self.assertRaises(hist.WindowError):
            hist.validate_window(END, START)
        with self.assertRaises(hist.WindowError):
            hist.validate_window(START, START)

    def test_unaligned_edges_fail(self):
        with self.assertRaises(hist.WindowError):
            hist.validate_window(START + 1, END)
        with self.assertRaises(hist.WindowError):
            hist.validate_window(START, END + 1)

    def test_expected_count(self):
        self.assertEqual(hist.expected_count(window()), COUNT)

    def test_only_1m_interval(self):
        with self.assertRaises(hist.WindowError):
            hist.validate_window(START, END, interval_ms=300_000)


# --------------------------------------------------------------------------- #
# 5-15: page validation and next start
# --------------------------------------------------------------------------- #
class PageTests(unittest.TestCase):
    def test_normal_page(self):
        bars = hist.validate_page(kline_rows(START, 5), window=window())
        self.assertEqual([b["open_time"] for b in bars],
                         [START + i * STEP for i in range(5)])

    def test_final_partial_page(self):
        bars = hist.validate_page(kline_rows(END - 3 * STEP, 3), window=window())
        self.assertEqual(len(bars), 3)
        self.assertEqual(bars[-1]["open_time"], END - STEP)

    def test_next_start_after_is_exact(self):
        self.assertEqual(hist.next_start_after(START), START + STEP)

    def test_descending_order_fails(self):
        with self.assertRaises(hist.PageError):
            hist.validate_page(list(reversed(kline_rows(START, 5))), window=window())

    def test_duplicate_open_within_page_fails(self):
        rows = kline_rows(START, 3)
        rows[2] = kline_row(START + STEP)          # repeats index 1's openTime
        with self.assertRaises(hist.PageError):
            hist.validate_page(rows, window=window())

    def test_gap_within_page_fails(self):
        rows = [kline_row(START), kline_row(START + STEP), kline_row(START + 3 * STEP)]
        with self.assertRaises(hist.PageError):
            hist.validate_page(rows, window=window())

    def test_bar_before_start_fails(self):
        with self.assertRaises(hist.PageError):
            hist.validate_page([kline_row(START - STEP)], window=window())

    def test_bar_at_end_exclusive_fails(self):
        with self.assertRaises(hist.PageError):
            hist.validate_page([kline_row(END)], window=window())

    def test_incoherent_close_time_fails(self):
        with self.assertRaises(hist.PageError):
            hist.validate_page([kline_row(START, close_time=START + 999)], window=window())

    def test_malformed_row_fails(self):
        with self.assertRaises(hist.PageError):
            hist.validate_page([[START, "1", "2"]], window=window())            # too short
        with self.assertRaises(hist.PageError):
            hist.validate_page([["x", "1", "1", "1", "1", "1", "y", "1", 1, "1", "1", "0"]],
                               window=window())                                 # non-integer times

    def test_empty_page_while_expected_fails(self):
        with self.assertRaises(hist.PageError):
            hist.validate_page([], window=window(), expected_remaining=5)
        # empty page is fine when nothing else is expected
        self.assertEqual(hist.validate_page([], window=window(), expected_remaining=0), [])


# --------------------------------------------------------------------------- #
# 16-19: page boundaries and progress
# --------------------------------------------------------------------------- #
class BoundaryTests(unittest.TestCase):
    def test_overlap_between_pages_fails(self):
        with self.assertRaises(hist.BoundaryError):
            hist.validate_boundary(START + 4 * STEP, START + 3 * STEP)

    def test_duplicate_between_pages_fails(self):
        with self.assertRaises(hist.BoundaryError):
            hist.validate_boundary(START + 4 * STEP, START + 4 * STEP)

    def test_gap_between_pages_fails(self):
        with self.assertRaises(hist.BoundaryError):
            hist.validate_boundary(START + 4 * STEP, START + 6 * STEP)

    def test_contiguous_boundary_ok(self):
        self.assertIsNone(hist.validate_boundary(START + 4 * STEP, START + 5 * STEP))

    def test_no_progress_fails(self):
        with self.assertRaises(hist.BoundaryError):
            hist.assert_progress(START + 4 * STEP, START + 4 * STEP)
        with self.assertRaises(hist.BoundaryError):
            hist.assert_progress(START + 4 * STEP, START + 3 * STEP)


# --------------------------------------------------------------------------- #
# 20-21: continuity summary
# --------------------------------------------------------------------------- #
class SummaryTests(unittest.TestCase):
    def test_complete_summary(self):
        summary = hist.summarize_continuity(window(), bar_dicts(START, COUNT))
        self.assertTrue(summary.complete)
        self.assertEqual(summary.expected_count, COUNT)
        self.assertEqual(summary.actual_count, COUNT)
        self.assertEqual(summary.first_open_ms, START)
        self.assertEqual(summary.last_open_ms, END - STEP)
        self.assertEqual((summary.gap_count, summary.duplicate_count), (0, 0))

    def test_incomplete_summary(self):
        partial = hist.summarize_continuity(window(), bar_dicts(START, COUNT - 2))
        self.assertFalse(partial.complete)
        self.assertEqual(partial.actual_count, COUNT - 2)
        # a gap inside the collected bars is reported, not silently healed
        gapped = bar_dicts(START, 3) + [{"open_time": START + 5 * STEP,
                                         "close_time": START + 5 * STEP + STEP - 1}]
        summary = hist.summarize_continuity(window(), gapped)
        self.assertFalse(summary.complete)
        self.assertEqual(summary.gap_count, 1)


# --------------------------------------------------------------------------- #
# 22-23: exchangeInfo hardening (LOW 1)
# --------------------------------------------------------------------------- #
class ExchangeInfoHardeningTests(unittest.TestCase):
    def test_duplicate_symbol_fails(self):
        with self.assertRaises(pub.SymbolNotSupportedError):
            pub.assert_symbols_supported(exch([sym("BTCUSDT"), sym("BTCUSDT")]), ["BTCUSDT"])

    def test_non_usdt_margin_fails(self):
        with self.assertRaises(pub.SymbolNotSupportedError):
            pub.assert_symbols_supported(exch([sym("BTCUSDT", margin="USDC")]), ["BTCUSDT"])

    def test_ratified_symbols_still_pass(self):
        pub.assert_symbols_supported(exch([sym("BTCUSDT"), sym("ETHUSDT")]), ["BTCUSDT", "ETHUSDT"])


# --------------------------------------------------------------------------- #
# 24-26: fail-closed minimal JSON-schema validator (LOW 3)
# --------------------------------------------------------------------------- #
class SchemaValidatorHardeningTests(unittest.TestCase):
    def setUp(self):
        self.config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        self.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))

    def test_current_schema_still_validates(self):
        self.assertEqual(artifacts.validate_json_schema(self.config, self.schema), [])

    def test_unknown_keyword_in_subschema_fails(self):
        schema = copy.deepcopy(self.schema)
        schema["properties"]["symbols"]["pattern"] = "^BTC"
        self.assertNotEqual(artifacts.validate_json_schema(self.config, schema), [])

    def test_unknown_keyword_nested_fails(self):
        schema = copy.deepcopy(self.schema)
        schema["properties"]["http"]["properties"]["timeout_seconds"]["exclusiveMinimum"] = 0
        self.assertNotEqual(artifacts.validate_json_schema(self.config, schema), [])

    def test_non_false_additional_properties_is_rejected(self):
        schema = copy.deepcopy(self.schema)
        schema["properties"]["http"]["additionalProperties"] = True
        self.assertNotEqual(artifacts.validate_json_schema(self.config, schema), [])

    def test_bool_not_accepted_as_integer(self):
        errors = artifacts.validate_json_schema(True, {"type": "integer"})
        self.assertNotEqual(errors, [])


# --------------------------------------------------------------------------- #
# B2.2b: fixed config/schema and historical HTTP contract
# --------------------------------------------------------------------------- #
class HistoricalConfigAndSchemaTests(unittest.TestCase):
    def setUp(self):
        self.config = json.loads(HISTORY_CONFIG_PATH.read_text(encoding="utf-8"))
        self.schema = json.loads(HISTORY_SCHEMA_PATH.read_text(encoding="utf-8"))

    def test_history_config_and_schema_are_valid_and_exact(self):
        self.assertEqual(artifacts.validate_json_schema(self.config, self.schema), [])
        self.assertEqual(self.schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(self.config["symbols"], ["BTCUSDT", "ETHUSDT"])
        self.assertEqual((self.config["interval"], self.config["interval_ms"]), ("1m", STEP))
        self.assertEqual(self.config["start_utc"], "2026-06-18T00:00:00Z")
        self.assertEqual(self.config["end_utc_exclusive"], "2026-07-18T00:00:00Z")
        self.assertEqual(self.config["expected_bars_per_symbol"], 43_200)
        self.assertEqual(self.config["expected_total_bars"], 86_400)
        self.assertEqual(self.config["page_limit"], 1000)
        self.assertEqual(cli.history_window_from_config(self.config).start_ms, 1_781_740_800_000)
        self.assertEqual(cli.history_window_from_config(self.config).end_ms_exclusive, 1_784_332_800_000)

    def test_schema_rejects_every_forbidden_history_override(self):
        mutations = [
            lambda c: c.update(symbols=["BTCUSDT", "XRPUSDT"]),
            lambda c: c.update(interval="5m"),
            lambda c: c.update(start_utc="2026-06-17T00:00:00Z"),
            lambda c: c.update(end_utc_exclusive="2026-07-19T00:00:00Z"),
            lambda c: c.update(expected_bars_per_symbol=43_201),
            lambda c: c.update(expected_total_bars=86_401),
            lambda c: c.update(page_limit=1500),
            lambda c: c.update(authentication_allowed=True),
            lambda c: c.update(alternate_source_allowed=True),
            lambda c: c.update(gap_filling_allowed=True),
            lambda c: c.update(overwrite_allowed=True),
            lambda c: c.update(raw_pages_required=False),
            lambda c: c.update(sha256_required=False),
            lambda c: c.update(continuity_required=False),
            lambda c: c.update(resume_allowed=False),
        ]
        for mutate in mutations:
            changed = copy.deepcopy(self.config)
            mutate(changed)
            self.assertNotEqual(artifacts.validate_json_schema(changed, self.schema), [])

    def test_all_later_authorizations_remain_false(self):
        for field in ("backtests_authorized", "signals_authorized", "trading_authorized",
                      "testnet_authorized", "shadow_authorized", "live_authorized",
                      "real_money_authorized"):
            self.assertIs(self.config[field], False, field)

    def test_expected_page_count_is_44_per_symbol(self):
        count = self.config["expected_bars_per_symbol"]
        limit = self.config["page_limit"]
        self.assertEqual((count + limit - 1) // limit, 44)


class TinyHTTPResponse:
    def __init__(self, body: bytes, url: str):
        self.status = 200
        self._body = body
        self._url = url
        self.headers = {"x-mbx-used-weight-1m": "5"}

    def read(self, _size=-1):
        return self._body

    def getcode(self):
        return self.status

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class CapturingOpener:
    def __init__(self, body: bytes):
        self.body = body
        self.calls = []

    def __call__(self, request, timeout=None):
        self.calls.append((request, timeout))
        return TinyHTTPResponse(self.body, request.full_url)


class HistoricalClientTests(unittest.TestCase):
    def test_public_history_request_has_exact_params_and_end_inclusive(self):
        body = json.dumps(kline_rows(START, 4)).encode()
        opener = CapturingOpener(body)
        client = pub.ReadOnlyPublicClient(
            base_url="https://fapi.binance.com", user_agent="b2-history-test",
            min_interval_ms=0, opener=opener, now_ms=lambda: END + 1,
            allowed_symbols=["BTCUSDT", "ETHUSDT"], historical_page_limit=4)
        response, rows = client.get_historical_klines("BTCUSDT", "1m", START, END - 1, 4)
        self.assertEqual(response.params, {
            "symbol": "BTCUSDT", "interval": "1m", "startTime": START,
            "endTime": END - 1, "limit": 4,
        })
        self.assertEqual(rows, kline_rows(START, 4))
        url = opener.calls[0][0].full_url
        for token in ("symbol=BTCUSDT", "interval=1m", f"startTime={START}",
                      f"endTime={END - 1}", "limit=4"):
            self.assertIn(token, url)
        headers = {key.lower() for key, _ in opener.calls[0][0].header_items()}
        self.assertNotIn("x-mbx-apikey", headers)

    def test_history_client_rejects_symbol_interval_limit_and_range_overrides(self):
        client = pub.ReadOnlyPublicClient(
            base_url="https://fapi.binance.com", user_agent="b2-history-test",
            opener=lambda *_a, **_k: None, allowed_symbols=["BTCUSDT"],
            historical_page_limit=4)
        with self.assertRaises(pub.SymbolNotSupportedError):
            client.get_historical_klines("ETHUSDT", "1m", START, END - 1, 4)
        with self.assertRaises(pub.IncoherentPayloadError):
            client.get_historical_klines("BTCUSDT", "5m", START, END - 1, 4)
        with self.assertRaises(pub.IncoherentPayloadError):
            client.get_historical_klines("BTCUSDT", "1m", START, END - 1, 5)
        with self.assertRaises(pub.IncoherentPayloadError):
            client.get_historical_klines("BTCUSDT", "1m", END, START, 4)


# --------------------------------------------------------------------------- #
# B2.2b: pagination, persistence, resume and COMPLETE manifest
# --------------------------------------------------------------------------- #
class HistoricalIntegrationTests(unittest.TestCase):
    def test_normal_pagination_final_partial_and_exact_cursors(self):
        config = history_config()
        client = FakeHistoryClient()
        with tempfile.TemporaryDirectory() as tmp:
            result = cli.run_history(client=client, config=config, output_root=tmp)
            self.assertEqual(result["manifest"]["state"], "COMPLETE")
            self.assertEqual(len(client.page_calls), 6)
            for symbol in config["symbols"]:
                calls = [call for call in client.page_calls if call["symbol"] == symbol]
                self.assertEqual([call["startTime"] for call in calls],
                                 [START, START + 4 * STEP, START + 8 * STEP])
                self.assertEqual([call["limit"] for call in calls], [4, 4, 2])
                self.assertTrue(all(call["endTime"] == END - 1 for call in calls))

    def test_raw_pages_are_exact_hashed_and_never_overwritten(self):
        config = history_config()
        client = FakeHistoryClient()
        with tempfile.TemporaryDirectory() as tmp:
            result = cli.run_history(client=client, config=config, output_root=tmp)
            store = artifacts.HistoryDatasetStore(Path(tmp), config)
            progress = store.load_progress()
            page = progress["symbols"]["BTCUSDT"]["pages"][0]
            path = store.dataset_dir.joinpath(*Path(page["relative_path"]).parts)
            expected = json.dumps(kline_rows(START, 4), separators=(",", ":")).encode()
            self.assertEqual(path.read_bytes(), expected)
            self.assertEqual(page["sha256"], artifacts.sha256_bytes(expected))
            with self.assertRaises(artifacts.RunConflictError):
                store.record_page(
                    progress, symbol="BTCUSDT", sequence=1, body=expected,
                    bars=hist.validate_page(kline_rows(START, 4), window=window()),
                    request=client.page_calls[0], http_status=200,
                    receipt_time_ms=END + 1, rate_weight_headers={}, window=window())
            self.assertEqual(len(result["manifest_sha256"]), 64)

    def test_progress_is_atomic_and_never_declares_complete(self):
        config = history_config()
        with tempfile.TemporaryDirectory() as tmp:
            cli.run_history(client=FakeHistoryClient(), config=config, output_root=tmp)
            store = artifacts.HistoryDatasetStore(Path(tmp), config)
            progress = json.loads(store.progress_path.read_text(encoding="utf-8"))
            self.assertEqual(progress["state"], "IN_PROGRESS")
            self.assertEqual(list(store.dataset_dir.rglob("*.part")), [])
            with self.assertRaises(artifacts.ArtifactError):
                changed = copy.deepcopy(progress)
                changed["state"] = "COMPLETE"
                store.write_progress(changed)

    def test_resume_reuses_verified_pages_and_skips_control_network(self):
        config = history_config()
        with tempfile.TemporaryDirectory() as tmp:
            first = FakeHistoryClient(fail_after_pages=2)
            with self.assertRaises(pub.PublicRequestError):
                cli.run_history(client=first, config=config, output_root=tmp)
            second = FakeHistoryClient()
            result = cli.run_history(client=second, config=config, output_root=tmp)
            self.assertEqual((second.server_calls, second.exchange_calls), (0, 0))
            btc_starts = [call["startTime"] for call in second.page_calls
                          if call["symbol"] == "BTCUSDT"]
            self.assertEqual(btc_starts, [START + 8 * STEP])
            self.assertEqual(result["manifest"]["actual_total_bars"], 20)

    def test_resume_rejects_corrupt_page_hash_before_new_page_request(self):
        config = history_config()
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(pub.PublicRequestError):
                cli.run_history(client=FakeHistoryClient(fail_after_pages=1),
                                config=config, output_root=tmp)
            store = artifacts.HistoryDatasetStore(Path(tmp), config)
            progress = store.load_progress()
            relative = progress["symbols"]["BTCUSDT"]["pages"][0]["relative_path"]
            store.dataset_dir.joinpath(*Path(relative).parts).write_bytes(b"corrupt")
            client = FakeHistoryClient()
            with self.assertRaises(artifacts.ArtifactError):
                cli.run_history(client=client, config=config, output_root=tmp)
            self.assertEqual(client.page_calls, [])

    def test_resume_rejects_incompatible_page_metadata(self):
        config = history_config()
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(pub.PublicRequestError):
                cli.run_history(client=FakeHistoryClient(fail_after_pages=1),
                                config=config, output_root=tmp)
            store = artifacts.HistoryDatasetStore(Path(tmp), config)
            progress = store.load_progress()
            progress["symbols"]["BTCUSDT"]["pages"][0]["params"]["startTime"] += STEP
            artifacts.atomic_replace_json(store.progress_path, progress)
            with self.assertRaises(artifacts.ArtifactError):
                cli.run_history(client=FakeHistoryClient(), config=config, output_root=tmp)

    def test_partial_failure_preserves_pages_and_writes_incomplete_report_only(self):
        config = history_config()
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(pub.PublicRequestError):
                cli.run_history(client=FakeHistoryClient(fail_after_pages=3),
                                config=config, output_root=tmp)
            store = artifacts.HistoryDatasetStore(Path(tmp), config)
            self.assertFalse(store.manifest_path.exists())
            report = json.loads(store.report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["state"], "INCOMPLETE")
            self.assertFalse(report["complete"])
            self.assertIn("scripted partial network failure", report["errors"][0])
            self.assertEqual(len(store.load_progress()["symbols"]["BTCUSDT"]["pages"]), 3)

    def test_empty_page_and_server_time_before_end_fail_closed(self):
        config = history_config()
        with tempfile.TemporaryDirectory() as tmp:
            empty = FakeHistoryClient(mutate=lambda _call, _rows: [])
            with self.assertRaises(hist.PageError):
                cli.run_history(client=empty, config=config, output_root=tmp)
            self.assertFalse(artifacts.HistoryDatasetStore(Path(tmp), config).manifest_path.exists())
        with tempfile.TemporaryDirectory() as tmp:
            early = FakeHistoryClient(server_time_ms=END - 1)
            with self.assertRaises(hist.WindowError):
                cli.run_history(client=early, config=config, output_root=tmp)
            self.assertEqual(early.page_calls, [])

    def test_manifest_requires_both_symbols_and_has_exact_counts_relative_paths_no_secrets(self):
        config = history_config()
        with tempfile.TemporaryDirectory() as tmp:
            result = cli.run_history(client=FakeHistoryClient(), config=config, output_root=tmp)
            manifest = result["manifest"]
            self.assertEqual(manifest["expected_total_bars"], 20)
            self.assertEqual(manifest["actual_total_bars"], 20)
            self.assertEqual((manifest["gap_count"], manifest["duplicate_count"]), (0, 0))
            for symbol in config["symbols"]:
                item = manifest["symbol_summaries"][symbol]
                self.assertEqual(item["actual_count"], 10)
                self.assertEqual(item["first_open_ms"], START)
                self.assertEqual(item["last_open_ms"], END - STEP)
                self.assertEqual(item["page_count"], 3)
                self.assertTrue(item["complete"])
            blob = json.dumps(manifest).lower()
            for forbidden in ("israe", "c:\\users", "x-mbx-apikey", "authorization",
                              "apikey", "secret", "cookie"):
                self.assertNotIn(forbidden, blob)
            for item in manifest["artifacts"]:
                self.assertFalse(Path(item["relative_path"]).is_absolute())
                self.assertEqual(len(item["sha256"]), 64)

    def test_dataset_id_is_deterministic_and_complete_is_network_idempotent(self):
        config = history_config()
        self.assertEqual(artifacts.history_dataset_id(config), artifacts.history_dataset_id(copy.deepcopy(config)))
        changed = copy.deepcopy(config)
        changed["symbols"] = list(reversed(changed["symbols"]))
        self.assertNotEqual(artifacts.history_dataset_id(config), artifacts.history_dataset_id(changed))
        with tempfile.TemporaryDirectory() as tmp:
            first = cli.run_history(client=FakeHistoryClient(), config=config, output_root=tmp)
            no_network = FakeHistoryClient(fail_after_pages=0)
            second = cli.run_history(client=no_network, config=config, output_root=tmp)
            self.assertFalse(first["idempotent"])
            self.assertTrue(second["idempotent"])
            self.assertEqual((no_network.server_calls, no_network.exchange_calls,
                              no_network.page_calls), (0, 0, []))

    def test_history_cli_rejects_parameter_overrides_and_credentials(self):
        parser = cli.build_parser()
        forbidden = (
            ["--start", "2026-06-18"], ["--end", "2026-07-18"],
            ["--symbol", "BTCUSDT"], ["--interval", "1m"], ["--limit", "1000"],
            ["--overwrite"], ["--backtest"], ["--trading"],
        )
        for extra in forbidden:
            with self.assertRaises(SystemExit):
                parser.parse_args(["history", "--output-root", "data/track_b/b2", *extra])
        with self.assertRaises(SystemExit):
            cli.reject_credential_args(["history", "--api-key", "x"])


class InjectedPageCommitFailure(RuntimeError):
    pass


class CompleteIntegrityAndJournalTests(unittest.TestCase):
    """Adversarial coverage for COMPLETE trust and raw→progress recovery."""

    def _make_complete(self, tmp: str):
        config = history_config()
        result = cli.run_history(client=FakeHistoryClient(), config=config, output_root=tmp)
        store = artifacts.HistoryDatasetStore(Path(tmp), config)
        return config, store, result

    @staticmethod
    def _read(path: Path) -> dict:
        return json.loads(path.read_text(encoding="utf-8"))

    @staticmethod
    def _write(path: Path, document: dict) -> None:
        artifacts.atomic_replace_json(path, document)

    def _refresh_manifest_artifact(self, store, manifest: dict, relative: str) -> None:
        path = store.dataset_dir.joinpath(*Path(relative).parts)
        matches = [item for item in manifest["artifacts"]
                   if item["relative_path"] == relative]
        self.assertEqual(len(matches), 1, relative)
        matches[0]["byte_size"] = path.stat().st_size
        matches[0]["sha256"] = artifacts.sha256_file(path)

    def _inject_first_page_failure(self, tmp: str, phase: str):
        config = history_config()
        client = FakeHistoryClient()

        def fail_at_phase(_store, observed):
            if observed == phase:
                raise InjectedPageCommitFailure(phase)

        with mock.patch.object(artifacts.HistoryDatasetStore, "_after_page_phase",
                               fail_at_phase):
            with self.assertRaises(InjectedPageCommitFailure):
                cli.run_history(client=client, config=config, output_root=tmp)
        return config, artifacts.HistoryDatasetStore(Path(tmp), config), client

    # 1. Empty artifact lists are not COMPLETE evidence.
    def test_complete_rejects_empty_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            config, store, _ = self._make_complete(tmp)
            manifest = self._read(store.manifest_path)
            manifest["artifacts"] = []
            self._write(store.manifest_path, manifest)
            with self.assertRaises(artifacts.ArtifactError):
                store.verified_complete_manifest(cli.history_window_from_config(config))

    # 2. Inclusion is insufficient: every page must remain listed.
    def test_complete_rejects_manifest_missing_one_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            config, store, _ = self._make_complete(tmp)
            manifest = self._read(store.manifest_path)
            page = next(item for item in manifest["artifacts"]
                        if item["relative_path"].startswith("pages/"))
            manifest["artifacts"].remove(page)
            self._write(store.manifest_path, manifest)
            with self.assertRaises(artifacts.ArtifactError):
                store.verified_complete_manifest(cli.history_window_from_config(config))

    # 3. An artifact entry cannot be repeated.
    def test_complete_rejects_duplicate_artifact_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            config, store, _ = self._make_complete(tmp)
            manifest = self._read(store.manifest_path)
            manifest["artifacts"].append(copy.deepcopy(manifest["artifacts"][0]))
            self._write(store.manifest_path, manifest)
            with self.assertRaises(artifacts.ArtifactError):
                store.verified_complete_manifest(cli.history_window_from_config(config))

    # 4. A second spelling of the same physical path is not canonical.
    def test_complete_rejects_duplicate_physical_path_alias(self):
        with tempfile.TemporaryDirectory() as tmp:
            config, store, _ = self._make_complete(tmp)
            manifest = self._read(store.manifest_path)
            progress = next(item for item in manifest["artifacts"]
                            if item["relative_path"] == "progress.json")
            alias = copy.deepcopy(progress)
            alias["relative_path"] = "./progress.json"
            manifest["artifacts"].append(alias)
            self._write(store.manifest_path, manifest)
            with self.assertRaises(artifacts.ArtifactError):
                store.verified_complete_manifest(cli.history_window_from_config(config))

    # 5. Non-page filesystem extras are forbidden too.
    def test_complete_rejects_extra_real_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            config, store, _ = self._make_complete(tmp)
            (store.dataset_dir / "unexpected.bin").write_bytes(b"unexpected")
            with self.assertRaises(artifacts.ArtifactError):
                store.verified_complete_manifest(cli.history_window_from_config(config))

    # 6. Raw pages absent from progress are orphans, never implicit evidence.
    def test_complete_rejects_extra_unregistered_raw_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            config, store, _ = self._make_complete(tmp)
            orphan = store.dataset_dir / "pages" / "BTCUSDT" / "99999_0_0.raw.json"
            orphan.write_bytes(b"[]")
            with self.assertRaises(artifacts.ArtifactError):
                store.verified_complete_manifest(cli.history_window_from_config(config))

    # 7. Progress cannot refer to a missing raw file.
    def test_complete_rejects_progress_page_with_missing_raw(self):
        with tempfile.TemporaryDirectory() as tmp:
            config, store, _ = self._make_complete(tmp)
            progress = store.load_progress()
            relative = progress["symbols"]["BTCUSDT"]["pages"][0]["relative_path"]
            store.dataset_dir.joinpath(*Path(relative).parts).unlink()
            with self.assertRaises(artifacts.ArtifactError):
                store.verified_complete_manifest(cli.history_window_from_config(config))

    # 8. A manifest page absent from progress is not consolidated.
    def test_complete_rejects_manifest_page_absent_from_progress(self):
        with tempfile.TemporaryDirectory() as tmp:
            config, store, _ = self._make_complete(tmp)
            progress = store.load_progress()
            progress["symbols"]["BTCUSDT"]["pages"].pop()
            self._write(store.progress_path, progress)
            manifest = self._read(store.manifest_path)
            self._refresh_manifest_artifact(store, manifest, "progress.json")
            self._write(store.manifest_path, manifest)
            with self.assertRaises(artifacts.ArtifactError):
                store.verified_complete_manifest(cli.history_window_from_config(config))

    # 9. Report page counts are checked against recomputed progress/raw.
    def test_complete_rejects_report_progress_page_count_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            config, store, _ = self._make_complete(tmp)
            report = self._read(store.report_path)
            report["symbols"]["BTCUSDT"]["page_count"] -= 1
            self._write(store.report_path, report)
            manifest = self._read(store.manifest_path)
            self._refresh_manifest_artifact(store, manifest, "continuity_report.json")
            self._write(store.manifest_path, manifest)
            with self.assertRaises(artifacts.ArtifactError):
                store.verified_complete_manifest(cli.history_window_from_config(config))

    # 10. Manifest hashes are recalculated, not trusted.
    def test_complete_rejects_wrong_manifest_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            config, store, _ = self._make_complete(tmp)
            manifest = self._read(store.manifest_path)
            manifest["artifacts"][0]["sha256"] = "0" * 64
            self._write(store.manifest_path, manifest)
            with self.assertRaises(artifacts.ArtifactError):
                store.verified_complete_manifest(cli.history_window_from_config(config))

    # 11. Manifest sizes are recalculated too.
    def test_complete_rejects_wrong_manifest_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            config, store, _ = self._make_complete(tmp)
            manifest = self._read(store.manifest_path)
            manifest["artifacts"][0]["byte_size"] += 1
            self._write(store.manifest_path, manifest)
            with self.assertRaises(artifacts.ArtifactError):
                store.verified_complete_manifest(cli.history_window_from_config(config))

    # 12. Page request metadata must agree with its canonical cursor.
    def test_complete_rejects_incompatible_page_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            config, store, _ = self._make_complete(tmp)
            progress = store.load_progress()
            progress["symbols"]["BTCUSDT"]["pages"][0]["params"]["startTime"] += STEP
            self._write(store.progress_path, progress)
            manifest = self._read(store.manifest_path)
            self._refresh_manifest_artifact(store, manifest, "progress.json")
            self._write(store.manifest_path, manifest)
            with self.assertRaises(artifacts.ArtifactError):
                store.verified_complete_manifest(cli.history_window_from_config(config))

    # 13. Declared continuity cannot hide a discontinuous raw payload.
    def test_complete_rejects_discontinuous_raw_even_if_declared_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            config, store, _ = self._make_complete(tmp)
            progress = store.load_progress()
            page = progress["symbols"]["BTCUSDT"]["pages"][0]
            raw_path = store.dataset_dir.joinpath(*Path(page["relative_path"]).parts)
            rows = json.loads(raw_path.read_text(encoding="utf-8"))
            rows[1][0] += STEP
            rows[1][6] = rows[1][0] + STEP - 1
            raw_path.write_bytes(json.dumps(rows, separators=(",", ":")).encode())
            page["sha256"] = artifacts.sha256_file(raw_path)
            page["byte_size"] = raw_path.stat().st_size
            self._write(store.progress_path, progress)
            manifest = self._read(store.manifest_path)
            self._refresh_manifest_artifact(store, manifest, page["relative_path"])
            self._refresh_manifest_artifact(store, manifest, "progress.json")
            manifest["symbol_summaries"]["BTCUSDT"]["page_sha256"][0] = page["sha256"]
            self._write(store.manifest_path, manifest)
            with self.assertRaises((artifacts.ArtifactError, hist.HistoryError)):
                store.verified_complete_manifest(cli.history_window_from_config(config))

    # 14. A valid COMPLETE never constructs a network client.
    def test_valid_complete_does_not_construct_or_call_client(self):
        with tempfile.TemporaryDirectory() as tmp:
            config, _store, _ = self._make_complete(tmp)
            constructed = []

            def forbidden_factory():
                constructed.append(True)
                raise AssertionError("client constructed")

            result = cli.run_history(
                config=config, output_root=tmp, client_factory=forbidden_factory)
            self.assertTrue(result["idempotent"])
            self.assertEqual(constructed, [])

    # 15. An invalid COMPLETE fails before client construction or calls.
    def test_invalid_complete_fails_before_any_client(self):
        with tempfile.TemporaryDirectory() as tmp:
            config, store, _ = self._make_complete(tmp)
            manifest = self._read(store.manifest_path)
            manifest["artifacts"] = []
            self._write(store.manifest_path, manifest)
            constructed = []
            with self.assertRaises(artifacts.ArtifactError):
                cli.run_history(
                    config=config, output_root=tmp,
                    client_factory=lambda: constructed.append(True))
            self.assertEqual(constructed, [])

    # 16. pending without raw is discarded and the page is requested again.
    def test_recovery_after_pending_before_raw(self):
        with tempfile.TemporaryDirectory() as tmp:
            config, store, _ = self._inject_first_page_failure(tmp, "after_pending")
            self.assertTrue(store.pending_path.is_file())
            self.assertEqual(list((store.dataset_dir / "pages").rglob("*.raw.json")), [])
            result = cli.run_history(client=FakeHistoryClient(), config=config, output_root=tmp)
            self.assertEqual(result["manifest"]["state"], "COMPLETE")
            self.assertFalse(store.pending_path.exists())

    # 17. pending+raw without progress is recovered atomically.
    def test_recovery_after_raw_before_progress(self):
        with tempfile.TemporaryDirectory() as tmp:
            config, store, _ = self._inject_first_page_failure(tmp, "after_raw")
            self.assertTrue(store.pending_path.is_file())
            self.assertEqual(len(store.load_progress()["symbols"]["BTCUSDT"]["pages"]), 0)
            result = cli.run_history(client=FakeHistoryClient(), config=config, output_root=tmp)
            self.assertEqual(result["manifest"]["actual_total_bars"], 20)
            self.assertFalse(store.pending_path.exists())

    # 18. pending+raw+progress verifies and only removes the journal.
    def test_recovery_after_progress_before_pending_delete(self):
        with tempfile.TemporaryDirectory() as tmp:
            config, store, _ = self._inject_first_page_failure(tmp, "after_progress")
            self.assertTrue(store.pending_path.is_file())
            self.assertEqual(len(store.load_progress()["symbols"]["BTCUSDT"]["pages"]), 1)
            result = cli.run_history(client=FakeHistoryClient(), config=config, output_root=tmp)
            self.assertEqual(result["manifest"]["actual_total_bars"], 20)
            self.assertFalse(store.pending_path.exists())

    # 19. Direct journal recovery registers raw without progress.
    def test_direct_recovery_registers_pending_raw(self):
        with tempfile.TemporaryDirectory() as tmp:
            config, store, _ = self._inject_first_page_failure(tmp, "after_raw")
            progress = store.load_progress()
            outcome = store.recover_pending_page(progress, cli.history_window_from_config(config))
            self.assertEqual(outcome, "raw_registered")
            self.assertEqual(len(store.load_progress()["symbols"]["BTCUSDT"]["pages"]), 1)
            self.assertFalse(store.pending_path.exists())

    # 20. Direct recovery recognizes an already-published progress entry.
    def test_direct_recovery_accepts_matching_progress_raw_pending(self):
        with tempfile.TemporaryDirectory() as tmp:
            config, store, _ = self._inject_first_page_failure(tmp, "after_progress")
            progress = store.load_progress()
            outcome = store.recover_pending_page(progress, cli.history_window_from_config(config))
            self.assertEqual(outcome, "already_registered")
            self.assertFalse(store.pending_path.exists())

    # 21. Raw without a journal is non-recoverable and blocks before network.
    def test_unjournaled_raw_orphan_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = history_config()
            store = artifacts.HistoryDatasetStore(Path(tmp), config)
            store.write_progress(store.load_progress())
            orphan = store.dataset_dir / "pages" / "BTCUSDT" / "99999_0_0.raw.json"
            orphan.parent.mkdir(parents=True)
            orphan.write_bytes(b"[]")
            client = FakeHistoryClient()
            with self.assertRaises(artifacts.ArtifactError):
                cli.run_history(client=client, config=config, output_root=tmp)
            self.assertEqual((client.server_calls, client.exchange_calls, client.page_calls),
                             (0, 0, []))

    # 22. A pending hash mismatch preserves evidence and blocks.
    def test_pending_wrong_hash_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            config, store, _ = self._inject_first_page_failure(tmp, "after_raw")
            pending = self._read(store.pending_path)
            pending["page"]["sha256"] = "0" * 64
            self._write(store.pending_path, pending)
            with self.assertRaises(artifacts.ArtifactError):
                store.recover_pending_page(
                    store.load_progress(), cli.history_window_from_config(config))
            self.assertTrue(store.pending_path.exists())

    # 23. A journal cannot cross dataset identities.
    def test_pending_other_dataset_id_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            config, store, _ = self._inject_first_page_failure(tmp, "after_raw")
            pending = self._read(store.pending_path)
            pending["dataset_id"] = "b2_history_00000000000000000000"
            self._write(store.pending_path, pending)
            with self.assertRaises(artifacts.ArtifactError):
                store.recover_pending_page(
                    store.load_progress(), cli.history_window_from_config(config))
            self.assertTrue(store.pending_path.exists())

    # 24. A recovered raw page is not requested a second time.
    def test_recovery_does_not_request_already_published_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            config, _store, _ = self._inject_first_page_failure(tmp, "after_raw")
            second = FakeHistoryClient()
            cli.run_history(client=second, config=config, output_root=tmp)
            btc_starts = [call["startTime"] for call in second.page_calls
                          if call["symbol"] == "BTCUSDT"]
            self.assertNotIn(START, btc_starts)
            self.assertEqual(btc_starts, [START + 4 * STEP, START + 8 * STEP])

    # 25. Recovery can finish with one exact artifact set and no journal.
    def test_recovery_finishes_complete_without_extra_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            config, store, _ = self._inject_first_page_failure(tmp, "after_raw")
            cli.run_history(client=FakeHistoryClient(), config=config, output_root=tmp)
            progress = store.load_progress()
            store.assert_exact_registered_pages(progress)
            manifest = store.verified_complete_manifest(cli.history_window_from_config(config))
            self.assertEqual(manifest["state"], "COMPLETE")
            self.assertFalse(store.pending_path.exists())


if __name__ == "__main__":
    unittest.main()
