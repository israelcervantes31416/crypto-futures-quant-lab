"""Focal offline guard for B2.1 — public REST foundation (Track B).

Fully offline: no network, no real clock authority, no live Binance content.
The HTTP layer is exercised through scripted/capturing test doubles; the window
and payload logic are exercised as pure functions; storage is exercised in a
temporary directory. Covers the 22 required B2.1 checks.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from b2data import artifacts  # noqa: E402
from b2data import binance_usdm_public as pub  # noqa: E402
from b2data import cli  # noqa: E402

CONFIG_PATH = ROOT / "configs" / "track_b" / "b2_data_v1.0.json"
SCHEMA_PATH = ROOT / "schemas" / "track_b_b2_data.schema.json"

STEP = 60_000
FIRST_OPEN = 1_700_000_400_000                 # aligned to 60_000
LIMIT = 5
CURRENT_OPEN = FIRST_OPEN + LIMIT * STEP       # start of the in-progress bar
SERVER_TIME = CURRENT_OPEN + 15_000            # 15 s into the open minute


def load_config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def load_schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def kline_row(open_time: int, step: int = STEP) -> list:
    close_time = open_time + step - 1
    return [open_time, "100.00", "101.00", "99.00", "100.50", "12.5",
            close_time, "1250.0", 7, "6.0", "600.0", "0"]


def kline_rows(first_open: int, n: int, step: int = STEP) -> list:
    return [kline_row(first_open + i * step, step) for i in range(n)]


def exchange_info(symbols=("BTCUSDT", "ETHUSDT"), status="TRADING",
                  contract="PERPETUAL", quote="USDT") -> dict:
    return {
        "timezone": "UTC",
        "serverTime": SERVER_TIME,
        "symbols": [
            {"symbol": s, "pair": s, "contractType": contract, "status": status,
             "baseAsset": s[:-4], "quoteAsset": quote, "marginAsset": "USDT"}
            for s in symbols
        ],
    }


class FakeResp:
    def __init__(self, status, body, headers, url):
        self.status = status
        self._body = body
        self.headers = dict(headers or {})
        self._url = url

    def read(self, _n=-1):
        return self._body

    def getcode(self):
        return self.status

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False


class ScriptedOpener:
    """Returns/raises scripted HTTP behaviors and records each request."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def __call__(self, req, timeout=None):
        self.calls.append(req)
        entry = self.script.pop(0)
        kind = entry[0]
        if kind == "ok":
            _, status, body, headers = entry
            return FakeResp(status, body, headers, req.full_url)
        _, code, headers = entry
        raise urllib.error.HTTPError(req.full_url, code, "scripted", headers or {}, None)


class RecordingSleep:
    def __init__(self):
        self.calls = []

    def __call__(self, seconds):
        self.calls.append(seconds)


def make_client(opener, *, sleep=None, now=None, max_retries=3):
    return pub.ReadOnlyPublicClient(
        base_url="https://fapi.binance.com",
        user_agent="track-b-b2data-test/0.1",
        timeout_s=5, max_retries=max_retries, min_interval_ms=0,
        opener=opener, sleep=sleep or (lambda _s: None), now_ms=now or (lambda: SERVER_TIME))


# --------------------------------------------------------------------------- #
# 1-3, 19-22: config and schema coherence
# --------------------------------------------------------------------------- #
class ConfigAndSchemaTests(unittest.TestCase):
    def setUp(self):
        self.config = load_config()
        self.schema = load_schema()

    def test_config_and_schema_exist_and_are_coherent(self):
        self.assertTrue(CONFIG_PATH.is_file())
        self.assertTrue(SCHEMA_PATH.is_file())
        self.assertEqual(self.schema.get("$schema"),
                         "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(artifacts.validate_json_schema(self.config, self.schema), [])

    def test_exact_symbols(self):
        self.assertEqual(self.config["symbols"], ["BTCUSDT", "ETHUSDT"])
        self.assertEqual(self.config["discovery_symbol"], "BTCUSDT")
        self.assertEqual(self.config["replication_symbol"], "ETHUSDT")

    def test_only_1m_interval(self):
        self.assertEqual(self.config["interval"], "1m")

    def test_probe_bar_limits(self):
        self.assertEqual(self.config["probe_closed_bars_per_symbol"], 5)
        self.assertEqual(self.config["max_probe_total_bars"], 10)

    def test_later_feeds_remain_pending(self):
        endpoints = self.config["endpoints"]
        for name in ("server_time", "exchange_info", "klines_1m"):
            self.assertEqual(endpoints[name]["status"], "IMPLEMENTED_B2_1")
        for name in ("agg_trades", "book_ticker_l1", "mark_price", "index_price",
                     "funding", "websocket_receipt_stream"):
            self.assertEqual(endpoints[name]["status"], "PENDING")
        self.assertEqual(endpoints["l2_depth"]["status"], "DEFERRED")

    def test_backtests_and_execution_remain_blocked(self):
        auth = self.config["authorization"]
        self.assertIs(auth["data_acquisition_authorized"], True)
        for blocked in ("backtests_authorized", "signals_authorized",
                        "strategy_selection_authorized", "trading_authorized",
                        "testnet_authorized", "shadow_authorized",
                        "live_authorized", "real_money_authorized"):
            self.assertIs(auth[blocked], False)

    def test_public_only_and_no_authentication(self):
        self.assertIs(self.config["public_only"], True)
        self.assertIs(self.config["authentication_allowed"], False)
        self.assertIs(self.config["bulk_backfill_authorized"], False)
        self.assertIs(self.config["websocket_authorized"], False)
        self.assertIs(self.config["sha256_required"], True)
        self.assertIs(self.config["atomic_write"], True)
        self.assertIs(self.config["overwrite_allowed"], False)


class SchemaRejectionTests(unittest.TestCase):
    def setUp(self):
        self.schema = load_schema()

    def assert_rejected(self, mutate):
        config = load_config()
        mutate(config)
        self.assertNotEqual(artifacts.validate_json_schema(config, self.schema), [])

    def test_rejects_additional_symbol(self):
        self.assert_rejected(lambda c: c["symbols"].append("XRPUSDT"))

    def test_rejects_other_interval(self):
        self.assert_rejected(lambda c: c.update(interval="5m"))

    def test_rejects_more_than_five_bars(self):
        self.assert_rejected(lambda c: c.update(probe_closed_bars_per_symbol=6))

    def test_rejects_authentication(self):
        self.assert_rejected(lambda c: c.update(authentication_allowed=True))

    def test_rejects_api_key_field(self):
        self.assert_rejected(lambda c: c.update(api_key="x"))

    def test_rejects_bulk_backfill(self):
        self.assert_rejected(lambda c: c.update(bulk_backfill_authorized=True))

    def test_rejects_websocket(self):
        self.assert_rejected(lambda c: c.update(websocket_authorized=True))

    def test_rejects_write_without_hash(self):
        self.assert_rejected(lambda c: c.update(sha256_required=False))

    def test_rejects_silent_overwrite(self):
        self.assert_rejected(lambda c: c.update(overwrite_allowed=True))

    def test_rejects_enabled_backtests_or_trading(self):
        self.assert_rejected(lambda c: c["authorization"].update(backtests_authorized=True))
        self.assert_rejected(lambda c: c["authorization"].update(trading_authorized=True))
        self.assert_rejected(lambda c: c["authorization"].update(real_money_authorized=True))
        self.assert_rejected(lambda c: c["authorization"].update(signals_authorized=True))


# --------------------------------------------------------------------------- #
# 4, 5: no credentials; correct query params
# --------------------------------------------------------------------------- #
class CredentialsAndUrlTests(unittest.TestCase):
    def test_client_sends_only_public_headers(self):
        opener = ScriptedOpener([("ok", 200, b'{"serverTime":1}', {})])
        make_client(opener).get_server_time()
        header_keys = {k.lower() for k in dict(opener.calls[0].header_items())}
        self.assertIn("user-agent", header_keys)
        self.assertFalse(header_keys & {"x-mbx-apikey", "authorization", "cookie", "ok-access-key"})

    def test_forbidden_header_is_detected(self):
        self.assertTrue(pub.contains_forbidden_header({"X-MBX-APIKEY": "x"}))
        self.assertTrue(pub.contains_forbidden_header({"Authorization": "x"}))
        self.assertFalse(pub.contains_forbidden_header({"User-Agent": "x", "Accept-Encoding": "identity"}))

    def test_forbidden_url_tokens_and_scheme_and_host(self):
        base = "https://fapi.binance.com"
        with self.assertRaises(pub.ForbiddenRequestError):
            pub.validate_public_url(base, base + "/fapi/v1/klines?symbol=BTCUSDT&signature=abcd")
        with self.assertRaises(pub.ForbiddenRequestError):
            pub.validate_public_url(base, base + "/fapi/v1/order")
        with self.assertRaises(pub.ForbiddenRequestError):
            pub.validate_public_url(base, "http://fapi.binance.com/fapi/v1/time")
        with self.assertRaises(pub.ForbiddenRequestError):
            pub.validate_public_url(base, "https://evil.example.com/fapi/v1/time")

    def test_cli_rejects_credential_arguments(self):
        with self.assertRaises(SystemExit):
            cli.reject_credential_args(["probe", "--api-key", "x"])
        with self.assertRaises(SystemExit):
            cli.reject_credential_args(["probe", "--secret", "x"])
        cli.reject_credential_args(["probe", "--output-root", "data/track_b/b2"])  # no raise

    def test_klines_query_params_are_correct(self):
        opener = ScriptedOpener([("ok", 200, json.dumps(kline_rows(FIRST_OPEN, 5)).encode(), {})])
        client = make_client(opener)
        client.get_klines("BTCUSDT", "1m", FIRST_OPEN, CURRENT_OPEN - 1, 5)
        url = opener.calls[0].full_url
        self.assertIn("symbol=BTCUSDT", url)
        self.assertIn("interval=1m", url)
        self.assertIn("limit=5", url)
        self.assertIn(f"startTime={FIRST_OPEN}", url)
        self.assertIn(f"endTime={CURRENT_OPEN - 1}", url)


# --------------------------------------------------------------------------- #
# 6, 7, 8, 9, 10, 19: window authority and closed-bar validation
# --------------------------------------------------------------------------- #
class WindowAndKlineValidationTests(unittest.TestCase):
    def test_window_is_derived_from_server_time_and_excludes_open_bar(self):
        start, end, first_open, last_open = pub.closed_kline_window(SERVER_TIME, "1m", 5)
        self.assertEqual(first_open, FIRST_OPEN)
        self.assertEqual(last_open, CURRENT_OPEN - STEP)
        self.assertEqual(start, FIRST_OPEN)
        self.assertEqual(end, CURRENT_OPEN - 1)          # excludes the in-progress bar
        self.assertLess(end, CURRENT_OPEN)

    def test_client_window_uses_server_time_not_local_clock(self):
        start, end, first_open, _ = pub.closed_kline_window(SERVER_TIME, "1m", 5)
        opener = ScriptedOpener([("ok", 200, json.dumps(kline_rows(first_open, 5)).encode(), {})])
        client = make_client(opener, now=lambda: 999)    # local clock deliberately wrong
        _, bars = client.get_closed_klines("BTCUSDT", "1m", 5, SERVER_TIME)
        self.assertEqual(len(bars), 5)
        url = opener.calls[0].full_url
        self.assertIn(f"startTime={start}", url)
        self.assertIn(f"endTime={end}", url)

    def test_valid_closed_bars_accepted_ascending(self):
        bars = pub.validate_closed_klines(kline_rows(FIRST_OPEN, 5), interval="1m",
                                          limit=5, server_time_ms=SERVER_TIME)
        opens = [b["open_time"] for b in bars]
        self.assertEqual(opens, sorted(opens))
        self.assertEqual(len(bars), 5)

    def test_open_bar_returned_is_rejected(self):
        rows = kline_rows(FIRST_OPEN, 4) + [kline_row(CURRENT_OPEN)]  # last is the open bar
        with self.assertRaises(pub.IncoherentPayloadError):
            pub.validate_closed_klines(rows, interval="1m", limit=5, server_time_ms=SERVER_TIME)

    def test_extra_bar_beyond_window_is_rejected(self):
        rows = kline_rows(FIRST_OPEN, 6)                 # six bars for a five-bar window
        with self.assertRaises(pub.IncoherentPayloadError):
            pub.validate_closed_klines(rows, interval="1m", limit=5, server_time_ms=SERVER_TIME)

    def test_not_strictly_ascending_is_rejected(self):
        rows = kline_rows(FIRST_OPEN, 5)
        rows[2], rows[3] = rows[3], rows[2]
        with self.assertRaises(pub.IncoherentPayloadError):
            pub.validate_closed_klines(rows, interval="1m", limit=5, server_time_ms=SERVER_TIME)

    def test_malformed_payload_is_rejected(self):
        with self.assertRaises(pub.IncoherentPayloadError):
            pub.validate_closed_klines("not-a-list", interval="1m", limit=5, server_time_ms=SERVER_TIME)
        short = [[FIRST_OPEN, "1", "1"]]
        with self.assertRaises(pub.IncoherentPayloadError):
            pub.validate_closed_klines(short, interval="1m", limit=1, server_time_ms=FIRST_OPEN + STEP + 1)

    def test_more_than_five_bars_rejected_everywhere(self):
        with self.assertRaises(pub.IncoherentPayloadError):
            pub.closed_kline_window(SERVER_TIME, "1m", 6)
        with self.assertRaises(pub.IncoherentPayloadError):
            pub.validate_closed_klines(kline_rows(FIRST_OPEN, 6), interval="1m", limit=6,
                                       server_time_ms=SERVER_TIME)
        opener = ScriptedOpener([("ok", 200, b"[]", {})])
        with self.assertRaises(pub.IncoherentPayloadError):
            make_client(opener).get_klines("BTCUSDT", "1m", FIRST_OPEN, CURRENT_OPEN - 1, 6)

    def test_only_1m_interval_supported(self):
        with self.assertRaises(pub.IncoherentPayloadError):
            pub.interval_to_ms("5m")


# --------------------------------------------------------------------------- #
# 11: symbol compatibility against exchangeInfo
# --------------------------------------------------------------------------- #
class SymbolValidationTests(unittest.TestCase):
    def test_ratified_symbols_pass(self):
        pub.assert_symbols_supported(exchange_info(), ["BTCUSDT", "ETHUSDT"])

    def test_missing_symbol_is_rejected(self):
        with self.assertRaises(pub.SymbolNotSupportedError):
            pub.assert_symbols_supported(exchange_info(symbols=("BTCUSDT",)), ["BTCUSDT", "ETHUSDT"])

    def test_non_trading_or_non_perpetual_or_non_usdt_rejected(self):
        with self.assertRaises(pub.SymbolNotSupportedError):
            pub.assert_symbols_supported(exchange_info(status="BREAK"), ["BTCUSDT"])
        with self.assertRaises(pub.SymbolNotSupportedError):
            pub.assert_symbols_supported(exchange_info(contract="CURRENT_QUARTER"), ["BTCUSDT"])
        with self.assertRaises(pub.SymbolNotSupportedError):
            pub.assert_symbols_supported(exchange_info(quote="BUSD"), ["BTCUSDT"])


# --------------------------------------------------------------------------- #
# 12, 13, 14: HTTP error handling (418 / 429 / 5xx / other 4xx)
# --------------------------------------------------------------------------- #
class HttpErrorHandlingTests(unittest.TestCase):
    def test_418_stops_immediately_without_retry(self):
        sleep = RecordingSleep()
        opener = ScriptedOpener([("http", 418, {})])
        with self.assertRaises(pub.RateLimitBanError):
            make_client(opener, sleep=sleep).get_server_time()
        self.assertEqual(sleep.calls, [])
        self.assertEqual(len(opener.calls), 1)

    def test_429_respects_retry_after_and_does_not_spam(self):
        sleep = RecordingSleep()
        opener = ScriptedOpener([
            ("http", 429, {"Retry-After": "2"}),
            ("ok", 200, b'{"serverTime":1}', {}),
        ])
        make_client(opener, sleep=sleep).get_server_time()
        self.assertEqual(sleep.calls, [2])               # respected Retry-After, single retry

    def test_429_exhaustion_is_bounded(self):
        sleep = RecordingSleep()
        opener = ScriptedOpener([("http", 429, {"Retry-After": "1"})] * 3)
        with self.assertRaises(pub.RateLimitedError):
            make_client(opener, sleep=sleep, max_retries=3).get_server_time()
        self.assertEqual(sleep.calls, [1, 1])            # 3 attempts => 2 bounded waits
        self.assertEqual(len(opener.calls), 3)

    def test_5xx_retries_are_bounded_then_fail_closed(self):
        sleep = RecordingSleep()
        opener = ScriptedOpener([("http", 503, {})] * 3)
        with self.assertRaises(pub.ServerError):
            make_client(opener, sleep=sleep, max_retries=3).get_server_time()
        self.assertEqual(len(opener.calls), 3)
        self.assertEqual(len(sleep.calls), 2)

    def test_5xx_then_success(self):
        opener = ScriptedOpener([("http", 500, {}), ("ok", 200, b'{"serverTime":1}', {})])
        resp = make_client(opener).get_server_time()
        self.assertEqual(resp.status, 200)

    def test_other_4xx_fails_closed_without_retry(self):
        sleep = RecordingSleep()
        opener = ScriptedOpener([("http", 404, {})])
        with self.assertRaises(pub.PublicRequestError):
            make_client(opener, sleep=sleep).get_server_time()
        self.assertEqual(sleep.calls, [])
        self.assertEqual(len(opener.calls), 1)

    def test_rate_weight_headers_captured_but_no_sensitive_headers(self):
        opener = ScriptedOpener([("ok", 200, b'{"serverTime":1}',
                                  {"x-mbx-used-weight-1m": "1", "set-cookie": "s=1", "authorization": "a"})])
        resp = make_client(opener).get_server_time()
        self.assertEqual(resp.rate_weight_headers, {"x-mbx-used-weight-1m": "1"})


# --------------------------------------------------------------------------- #
# 15, 16, 17, 18: atomic storage, no overwrite, hash, clean manifest
# --------------------------------------------------------------------------- #
def sample_records():
    server_body = json.dumps({"serverTime": SERVER_TIME}).encode()
    klines_body = json.dumps(kline_rows(FIRST_OPEN, 5)).encode()
    return [
        artifacts.ArtifactRecord(
            name="server_time.raw.json", body=server_body, endpoint="server_time",
            method="GET", path="/fapi/v1/time", params={}, http_status=200,
            receipt_time_ms=SERVER_TIME + 5, rate_weight_headers={"x-mbx-used-weight-1m": "1"}),
        artifacts.ArtifactRecord(
            name="klines/BTCUSDT_1m.raw.json", body=klines_body, endpoint="klines_1m",
            method="GET", path="/fapi/v1/klines",
            params={"symbol": "BTCUSDT", "interval": "1m", "limit": 5}, http_status=200,
            receipt_time_ms=SERVER_TIME + 7, record_count=5,
            first_open_time_ms=FIRST_OPEN, last_open_time_ms=CURRENT_OPEN - STEP),
    ]


def sample_header():
    return {"track": "B", "gate": "B2", "slice": "B2.1", "venue": "BINANCE_USDM",
            "public_only": True, "symbols": ["BTCUSDT", "ETHUSDT"], "interval": "1m",
            "exchange_server_time_ms": SERVER_TIME, "total_bars": 5}


class AtomicStorageTests(unittest.TestCase):
    def test_atomic_write_leaves_no_temp_and_hash_matches_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            writer = artifacts.ProbeRunWriter(Path(tmp))
            records = sample_records()
            manifest = writer.write("b2_1_run", records, sample_header())
            run_dir = Path(tmp) / "b2_1_run"
            self.assertEqual(sorted(p.name for p in run_dir.rglob("*.part")), [])
            by_name = {a["name"]: a for a in manifest["artifacts"]}
            for record in records:
                stored = run_dir.joinpath(*record.name.split("/"))
                self.assertTrue(stored.is_file())
                self.assertEqual(artifacts.sha256_file(stored), by_name[record.name]["sha256"])
                self.assertEqual(artifacts.sha256_bytes(record.body), by_name[record.name]["sha256"])

    def test_existing_run_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            writer = artifacts.ProbeRunWriter(Path(tmp))
            writer.write("b2_1_run", sample_records(), sample_header())
            with self.assertRaises(artifacts.RunConflictError):
                writer.write("b2_1_run", sample_records(), sample_header())

    def test_manifest_has_no_personal_paths_or_secrets(self):
        with tempfile.TemporaryDirectory() as tmp:
            writer = artifacts.ProbeRunWriter(Path(tmp))
            manifest = writer.write("b2_1_run", sample_records(), sample_header())
            blob = json.dumps(manifest).lower()
            for forbidden in ("israe", "c:\\", "/users/", "x-mbx-apikey",
                              "authorization", "apikey", "set-cookie"):
                self.assertNotIn(forbidden, blob)
            for art in manifest["artifacts"]:
                self.assertEqual(len(art["sha256"]), 64)
                self.assertFalse(Path(art["name"]).is_absolute())


# --------------------------------------------------------------------------- #
# 20: end-to-end offline probe (fake client), total bars and closed semantics
# --------------------------------------------------------------------------- #
class FakeClient:
    def get_server_time(self):
        return pub.PublicResponse("server_time", "GET", "/fapi/v1/time", {},
                                  "https://fapi.binance.com/fapi/v1/time", 200,
                                  json.dumps({"serverTime": SERVER_TIME}).encode(),
                                  {"x-mbx-used-weight-1m": "1"}, SERVER_TIME + 5, 1)

    def get_exchange_info(self):
        return pub.PublicResponse("exchange_info", "GET", "/fapi/v1/exchangeInfo", {},
                                  "https://fapi.binance.com/fapi/v1/exchangeInfo", 200,
                                  json.dumps(exchange_info()).encode(),
                                  {"x-mbx-used-weight-1m": "2"}, SERVER_TIME + 6, 1)

    def get_closed_klines(self, symbol, interval, limit, server_time_ms):
        start, end, first_open, _ = pub.closed_kline_window(server_time_ms, interval, limit)
        rows = kline_rows(first_open, limit)
        bars = pub.validate_closed_klines(rows, interval=interval, limit=limit,
                                          server_time_ms=server_time_ms)
        resp = pub.PublicResponse("klines_1m", "GET", "/fapi/v1/klines",
                                  {"symbol": symbol, "interval": interval,
                                   "startTime": start, "endTime": end, "limit": limit},
                                  "https://fapi.binance.com/fapi/v1/klines", 200,
                                  json.dumps(rows).encode(), {"x-mbx-used-weight-1m": "2"},
                                  SERVER_TIME + 7, 1)
        return resp, bars


class OfflineProbeTests(unittest.TestCase):
    def test_probe_produces_four_raw_files_a_manifest_and_ten_bars(self):
        config = load_config()
        with tempfile.TemporaryDirectory() as tmp:
            result = cli.run_probe(client=FakeClient(), config=config, output_root=tmp)
            run_dir = Path(tmp) / result["run_id"]
            for name in ("server_time.raw.json", "exchange_info.raw.json",
                         "klines/BTCUSDT_1m.raw.json", "klines/ETHUSDT_1m.raw.json",
                         "manifest.json"):
                self.assertTrue(run_dir.joinpath(*name.split("/")).is_file(), name)
            self.assertEqual(result["total_bars"], 10)
            manifest = result["manifest"]
            self.assertTrue(manifest["closed_only"])
            self.assertEqual(len(manifest["artifacts"]), 4)
            for art in manifest["artifacts"]:
                self.assertEqual(len(art["sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
