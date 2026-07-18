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
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from b2data import artifacts  # noqa: E402
from b2data import binance_usdm_public as pub  # noqa: E402
from b2data import history as hist  # noqa: E402

CONFIG_PATH = ROOT / "configs" / "track_b" / "b2_data_v1.0.json"
SCHEMA_PATH = ROOT / "schemas" / "track_b_b2_data.schema.json"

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


if __name__ == "__main__":
    unittest.main()
