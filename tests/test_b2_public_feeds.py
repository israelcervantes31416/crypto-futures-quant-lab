from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from b2data import artifacts
from b2data import binance_usdm_public as pub
from b2data import cli
from b2data import history as hist
from b2data import public_feeds as feeds


ROOT = Path(__file__).resolve().parents[1]
STEP = 60_000


def kline(open_time: int, close_time: int | None = None) -> list:
    return [
        open_time, "1", "2", "0.5", "1.5", "0",
        open_time + STEP - 1 if close_time is None else close_time,
        "0", 0, "0", "0", "0",
    ]


def response(endpoint: str, path: str, params: dict, payload,
             receipt: int = 1_800_000_000_000) -> pub.PublicResponse:
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return pub.PublicResponse(
        endpoint=endpoint, method="GET", path=path, params=dict(params),
        url="https://fapi.binance.com" + path, status=200, body=body,
        rate_weight_headers={"x-mbx-used-weight-1m": "1"},
        receipt_time_ms=receipt,
    )


def tiny_config() -> dict:
    config, _ = feeds.load_config_and_schema(ROOT)
    config = copy.deepcopy(config)
    config.update({
        "klines_start_utc": "2026-01-01T00:00:00Z",
        "klines_end_utc_exclusive": "2026-01-01T00:05:00Z",
        "expected_klines_per_symbol": 5,
        "funding_start_utc": "2026-01-01T00:00:00Z",
        "funding_end_utc_exclusive": "2026-01-01T12:00:00Z",
        "kline_page_limit": 2,
        "funding_page_limit": 2,
    })
    return config


def exchange_info(symbols=("BTCUSDT", "ETHUSDT")) -> dict:
    return {"symbols": [{
        "symbol": symbol, "status": "TRADING", "contractType": "PERPETUAL",
        "quoteAsset": "USDT", "marginAsset": "USDT", "baseAsset": symbol[:-4],
    } for symbol in symbols]}


class FakeFeedsClient:
    def __init__(self, config: dict, *, fail_after: int | None = None,
                 mutator=None):
        self.config = config
        self.calls: list[tuple[str, dict]] = []
        self.fail_after = fail_after
        self.mutator = mutator
        self.receipt = 1_800_000_000_000
        self.kline_start = feeds.utc_text_to_ms(config["klines_start_utc"])
        self.kline_end = feeds.utc_text_to_ms(config["klines_end_utc_exclusive"])
        self.funding_start = feeds.utc_text_to_ms(config["funding_start_utc"])
        self.funding_end = feeds.utc_text_to_ms(config["funding_end_utc_exclusive"])
        self.funding = {
            symbol: [
                {"symbol": symbol, "fundingTime": self.funding_start + 1_000,
                 "fundingRate": "0.0001", "markPrice": "100"},
                {"symbol": symbol, "fundingTime": self.funding_start + 3_601_000,
                 "fundingRate": "-0.0002", "markPrice": "101"},
                {"symbol": symbol, "fundingTime": self.funding_start + 10_801_000,
                 "fundingRate": "0.0003", "markPrice": "102"},
            ] for symbol in config["symbols"]
        }

    def _track(self, name: str, params: dict) -> None:
        self.calls.append((name, dict(params)))
        if self.fail_after is not None and len(self.calls) > self.fail_after:
            raise pub.PublicRequestError("synthetic interruption")

    def _finish(self, name: str, path: str, params: dict, payload):
        self._track(name, params)
        if self.mutator is not None:
            payload = self.mutator(name, params, copy.deepcopy(payload))
        self.receipt += 1
        return response(name, path, params, payload, self.receipt)

    def get_server_time(self):
        server_time = max(self.kline_end, self.funding_end) + STEP
        return self._finish("server_time", "/fapi/v1/time", {}, {"serverTime": server_time})

    def get_exchange_info(self):
        return self._finish("exchange_info", "/fapi/v1/exchangeInfo", {}, exchange_info())

    def _kline_page(self, name: str, path: str, key: str, symbol: str,
                    interval: str, start: int, end: int, limit: int):
        params = {key: symbol, "interval": interval, "startTime": start,
                  "endTime": end, "limit": limit}
        rows = [kline(value) for value in range(start, min(self.kline_end, start + limit * STEP), STEP)]
        resp = self._finish(name, path, params, rows)
        return resp, json.loads(resp.body)

    def get_mark_price_klines(self, symbol, interval, start, end, limit):
        return self._kline_page("mark_price_klines", "/fapi/v1/markPriceKlines",
                                "symbol", symbol, interval, start, end, limit)

    def get_index_price_klines(self, symbol, interval, start, end, limit):
        return self._kline_page("index_price_klines", "/fapi/v1/indexPriceKlines",
                                "pair", symbol, interval, start, end, limit)

    def get_funding_rate_page(self, symbol, start, end, limit):
        params = {"symbol": symbol, "startTime": start, "endTime": end, "limit": limit}
        rows = [row for row in self.funding[symbol]
                if start <= row["fundingTime"] <= end][:limit]
        resp = self._finish("funding_rate", "/fapi/v1/fundingRate", params, rows)
        return resp, json.loads(resp.body)

    def get_book_ticker(self, symbol):
        payload = {"symbol": symbol, "bidPrice": "100", "bidQty": "2",
                   "askPrice": "101", "askQty": "3", "time": self.funding_end + 10,
                   "lastUpdateId": 1}
        return self._finish("book_ticker", "/fapi/v1/ticker/bookTicker",
                            {"symbol": symbol}, payload)

    def get_premium_index(self, symbol):
        payload = {"symbol": symbol, "markPrice": "100.5", "indexPrice": "100",
                   "lastFundingRate": "0.0001", "nextFundingTime": self.funding_end + 1,
                   "time": self.funding_end + 10}
        return self._finish("premium_index", "/fapi/v1/premiumIndex",
                            {"symbol": symbol}, payload)


class ConfigSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config, cls.schema = feeds.load_config_and_schema(ROOT)

    def test_config_schema_valid(self):
        self.assertEqual(artifacts.validate_json_schema(self.config, self.schema), [])

    def test_symbols_window_and_interval_are_exact(self):
        self.assertEqual(self.config["symbols"], ["BTCUSDT", "ETHUSDT"])
        self.assertEqual(self.config["interval"], "1m")
        self.assertEqual(self.config["expected_klines_per_symbol"], 43_200)
        self.assertEqual(self.config["klines_start_utc"], "2026-06-18T00:00:00Z")
        self.assertEqual(self.config["klines_end_utc_exclusive"], "2026-07-18T00:00:00Z")

    def test_all_later_authorizations_are_false(self):
        authorization = self.config["authorization"]
        self.assertTrue(authorization["data_acquisition_authorized"])
        self.assertTrue(all(value is False for key, value in authorization.items()
                            if key != "data_acquisition_authorized"))

    def test_public_only_and_no_authentication(self):
        self.assertTrue(self.config["public_only"])
        self.assertFalse(self.config["authentication_allowed"])

    def test_agg_trades_is_deferred(self):
        self.assertEqual(self.config["feeds"]["agg_trades"]["status"], "DEFERRED_TO_B2_3B")

    def test_schema_rejects_forbidden_override(self):
        candidate = copy.deepcopy(self.config)
        candidate["websocket_allowed"] = True
        self.assertTrue(artifacts.validate_json_schema(candidate, self.schema))

    def test_dataset_id_is_deterministic_and_path_independent(self):
        self.assertEqual(artifacts.public_feeds_dataset_id(self.config),
                         artifacts.public_feeds_dataset_id(copy.deepcopy(self.config)))
        changed = copy.deepcopy(self.config)
        changed["symbols"] = list(reversed(changed["symbols"]))
        self.assertNotEqual(artifacts.public_feeds_dataset_id(self.config),
                            artifacts.public_feeds_dataset_id(changed))


class ClientMethodTests(unittest.TestCase):
    def setUp(self):
        self.client = pub.ReadOnlyPublicClient(
            base_url="https://fapi.binance.com", user_agent="test-agent",
            allowed_symbols=["BTCUSDT", "ETHUSDT"], historical_page_limit=1000)

    def _stub(self, payload):
        def request_stub(path, params, endpoint):
            return response(endpoint, path, params, payload)
        return request_stub

    def test_mark_endpoint_and_params(self):
        self.client.request = mock.Mock(side_effect=self._stub([kline(0)]))
        result, _ = self.client.get_mark_price_klines("BTCUSDT", "1m", 0, 59_999, 1)
        self.assertEqual(result.path, "/fapi/v1/markPriceKlines")
        self.assertEqual(result.params["symbol"], "BTCUSDT")

    def test_index_uses_pair_parameter(self):
        self.client.request = mock.Mock(side_effect=self._stub([kline(0)]))
        result, _ = self.client.get_index_price_klines("ETHUSDT", "1m", 0, 59_999, 1)
        self.assertEqual(result.path, "/fapi/v1/indexPriceKlines")
        self.assertEqual(set(result.params), {"pair", "interval", "startTime", "endTime", "limit"})

    def test_funding_endpoint_and_params(self):
        self.client.request = mock.Mock(side_effect=self._stub([]))
        result, _ = self.client.get_funding_rate_page("BTCUSDT", 0, 99, 1000)
        self.assertEqual(result.path, "/fapi/v1/fundingRate")
        self.assertEqual(result.params["limit"], 1000)

    def test_book_ticker_endpoint(self):
        self.client.request = mock.Mock(side_effect=self._stub({}))
        result = self.client.get_book_ticker("BTCUSDT")
        self.assertEqual(result.path, "/fapi/v1/ticker/bookTicker")

    def test_premium_index_endpoint(self):
        self.client.request = mock.Mock(side_effect=self._stub({}))
        result = self.client.get_premium_index("ETHUSDT")
        self.assertEqual(result.path, "/fapi/v1/premiumIndex")

    def test_unauthorized_symbol_fails_before_request(self):
        self.client.request = mock.Mock()
        with self.assertRaises(pub.SymbolNotSupportedError):
            self.client.get_book_ticker("BNBUSDT")
        self.client.request.assert_not_called()


class KlineValidationTests(unittest.TestCase):
    def setUp(self):
        self.window = hist.validate_window(0, 3 * STEP)

    def test_normal_page(self):
        self.assertEqual(len(hist.validate_page([kline(0), kline(STEP)], window=self.window)), 2)

    def test_gap_blocks(self):
        with self.assertRaises(hist.PageError):
            hist.validate_page([kline(0), kline(2 * STEP)], window=self.window)

    def test_duplicate_blocks(self):
        with self.assertRaises(hist.PageError):
            hist.validate_page([kline(0), kline(0)], window=self.window)

    def test_overlap_blocks(self):
        with self.assertRaises(hist.BoundaryError):
            hist.validate_boundary(STEP, 0)

    def test_descending_blocks(self):
        with self.assertRaises(hist.PageError):
            hist.validate_page([kline(STEP), kline(0)], window=self.window)

    def test_out_of_window_blocks(self):
        with self.assertRaises(hist.PageError):
            hist.validate_page([kline(3 * STEP)], window=self.window)

    def test_wrong_close_time_blocks(self):
        with self.assertRaises(hist.PageError):
            hist.validate_page([kline(0, STEP)], window=self.window)

    def test_next_cursor_and_exclusive_end(self):
        self.assertEqual(hist.next_start_after(STEP), 2 * STEP)
        self.assertEqual(self.window.end_ms_exclusive - 1, 3 * STEP - 1)


class FundingValidationTests(unittest.TestCase):
    def row(self, timestamp, rate="0.0001", symbol="BTCUSDT"):
        return {"symbol": symbol, "fundingTime": timestamp, "fundingRate": rate}

    def test_ascending_unique_is_valid(self):
        rows = [self.row(1), self.row(10), self.row(100)]
        self.assertEqual(len(feeds.validate_funding_page(
            rows, symbol="BTCUSDT", start_ms=0, end_ms_exclusive=101)), 3)

    def test_duplicate_blocks(self):
        with self.assertRaises(feeds.PublicFeedsError):
            feeds.validate_funding_page([self.row(1), self.row(1)],
                                        symbol="BTCUSDT", start_ms=0, end_ms_exclusive=10)

    def test_descending_blocks(self):
        with self.assertRaises(feeds.PublicFeedsError):
            feeds.validate_funding_page([self.row(2), self.row(1)],
                                        symbol="BTCUSDT", start_ms=0, end_ms_exclusive=10)

    def test_previous_page_no_progress_blocks(self):
        with self.assertRaises(feeds.PublicFeedsError):
            feeds.validate_funding_page([self.row(5)], symbol="BTCUSDT",
                                        start_ms=0, end_ms_exclusive=10, previous_last_ms=5)

    def test_invalid_decimal_blocks(self):
        with self.assertRaises(feeds.PublicFeedsError):
            feeds.validate_funding_page([self.row(1, "NaN")],
                                        symbol="BTCUSDT", start_ms=0, end_ms_exclusive=10)

    def test_variable_cadence_is_reported_not_rejected(self):
        config = tiny_config()
        verified = feeds._empty_verified(config)
        start = feeds.utc_text_to_ms(config["funding_start_utc"])
        end = feeds.utc_text_to_ms(config["funding_end_utc_exclusive"])
        verified["series"]["funding_rate"]["BTCUSDT"] = {
            "pages": [{"record_count": 3}],
            "records": [{"timestamp": start + 1}, {"timestamp": start + 11},
                        {"timestamp": start + 101}],
        }
        report = feeds.quality_report(
            config, verified, hist.validate_window(
                feeds.utc_text_to_ms(config["klines_start_utc"]),
                feeds.utc_text_to_ms(config["klines_end_utc_exclusive"])),
            (start, end))
        item = report["feeds"]["funding_rate"]["symbols"]["BTCUSDT"]
        self.assertEqual(item["observed_intervals_ms"], [10, 90])


class SnapshotValidationTests(unittest.TestCase):
    def test_book_ticker_spread(self):
        item = feeds.validate_book_ticker(
            {"symbol": "BTCUSDT", "bidPrice": "99", "askPrice": "101",
             "bidQty": "0", "askQty": "2", "time": 1}, "BTCUSDT")
        self.assertEqual(item["spread_absolute"], "2")
        self.assertEqual(item["spread_relative_to_mid"], "0.02")

    def test_book_ticker_crossed_market_blocks(self):
        with self.assertRaises(feeds.PublicFeedsError):
            feeds.validate_book_ticker(
                {"symbol": "BTCUSDT", "bidPrice": "102", "askPrice": "101",
                 "bidQty": "1", "askQty": "1", "time": 1}, "BTCUSDT")

    def test_premium_index_optional_fields(self):
        item = feeds.validate_premium_index(
            {"symbol": "BTCUSDT", "markPrice": "100", "indexPrice": "99",
             "time": 1}, "BTCUSDT")
        self.assertIsNone(item["last_funding_rate"])
        self.assertIsNone(item["next_funding_time"])

    def test_premium_index_nonfinite_blocks(self):
        with self.assertRaises(feeds.PublicFeedsError):
            feeds.validate_premium_index(
                {"symbol": "BTCUSDT", "markPrice": "Infinity", "indexPrice": "99",
                 "time": 1}, "BTCUSDT")


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.config = tiny_config()

    def tearDown(self):
        self.temp.cleanup()

    def run_complete(self, client=None):
        client = client or FakeFeedsClient(self.config)
        result = feeds.run_public_feeds(
            config=self.config, output_root=str(self.root), client=client)
        return result, client

    def test_normal_pagination_final_partial_and_complete(self):
        result, client = self.run_complete()
        self.assertEqual(result["quality_report"]["state"], "COMPLETE")
        for feed in feeds.KLINE_FEEDS:
            for symbol in self.config["symbols"]:
                item = result["quality_report"]["feeds"][feed]["symbols"][symbol]
                self.assertEqual((item["page_count"], item["record_count"]), (3, 5))
        mark_calls = [params for name, params in client.calls if name == "mark_price_klines"]
        self.assertEqual([item["limit"] for item in mark_calls[:3]], [2, 2, 1])

    def test_mark_and_index_cursors_are_exact(self):
        _, client = self.run_complete()
        start = feeds.utc_text_to_ms(self.config["klines_start_utc"])
        for name in feeds.KLINE_FEEDS:
            calls = [params for call, params in client.calls if call == name][:3]
            self.assertEqual([item["startTime"] for item in calls],
                             [start, start + 2 * STEP, start + 4 * STEP])
            self.assertTrue(all(item["endTime"] == start + 5 * STEP - 1 for item in calls))

    def test_funding_variable_counts_and_intervals(self):
        result, _ = self.run_complete()
        for symbol in self.config["symbols"]:
            item = result["quality_report"]["feeds"]["funding_rate"]["symbols"][symbol]
            self.assertEqual(item["record_count"], 3)
            self.assertEqual(item["page_count"], 2)
            self.assertEqual(item["observed_intervals_ms"], [3_600_000, 7_200_000])

    def test_funding_empty_terminal_page_is_persisted_after_full_page(self):
        client = FakeFeedsClient(self.config)
        for symbol in self.config["symbols"]:
            client.funding[symbol] = client.funding[symbol][:2]
        result, _ = self.run_complete(client)
        for symbol in self.config["symbols"]:
            item = result["quality_report"]["feeds"]["funding_rate"]["symbols"][symbol]
            self.assertEqual((item["page_count"], item["record_count"]), (2, 2))

    def test_funding_empty_initial_page_blocks(self):
        client = FakeFeedsClient(self.config)
        client.funding = {symbol: [] for symbol in self.config["symbols"]}
        with self.assertRaises(feeds.PublicFeedsError):
            self.run_complete(client)
        self.assertFalse(artifacts.PublicFeedsDatasetStore(self.root, self.config).manifest_path.exists())

    def test_four_snapshots_are_complete(self):
        result, _ = self.run_complete()
        self.assertEqual(sum(item["record_count"] for feed in feeds.SNAPSHOT_FEEDS
                             for item in result["quality_report"]["feeds"][feed]["symbols"].values()), 4)

    def test_raw_bytes_hashes_and_sizes_are_exact(self):
        result, _ = self.run_complete()
        dataset = self.root / result["relative_path"]
        manifest = result["manifest"]
        for item in manifest["artifacts"]:
            target = dataset / item["relative_path"]
            self.assertEqual(target.stat().st_size, item["byte_size"])
            self.assertEqual(artifacts.sha256_file(target), item["sha256"])

    def test_manifest_paths_are_relative_and_contain_no_secret(self):
        result, _ = self.run_complete()
        text = json.dumps(result["manifest"]).lower()
        self.assertNotIn("c:\\users", text)
        self.assertNotIn("api_key", text)
        self.assertNotIn("secret", text)
        for item in result["manifest"]["artifacts"]:
            self.assertFalse(Path(item["relative_path"]).is_absolute())
            self.assertNotIn("..", Path(item["relative_path"]).parts)

    def test_valid_complete_does_not_create_client(self):
        result, _ = self.run_complete()
        calls = []
        again = feeds.run_public_feeds(
            config=self.config, output_root=str(self.root),
            client_factory=lambda: calls.append(True))
        self.assertTrue(again["idempotent"])
        self.assertEqual(again["manifest_sha256"], result["manifest_sha256"])
        self.assertEqual(calls, [])

    def test_invalid_complete_fails_before_client(self):
        result, _ = self.run_complete()
        dataset = self.root / result["relative_path"]
        page = next((dataset / "mark_price_klines" / "BTCUSDT").glob("*.raw.json"))
        page.write_bytes(b"[]")
        calls = []
        with self.assertRaises(artifacts.ArtifactError):
            feeds.run_public_feeds(
                config=self.config, output_root=str(self.root),
                client_factory=lambda: calls.append(True))
        self.assertEqual(calls, [])

    def test_complete_with_empty_artifact_list_blocks(self):
        result, _ = self.run_complete()
        dataset = self.root / result["relative_path"]
        manifest_path = dataset / artifacts.PUBLIC_FEEDS_MANIFEST_NAME
        document = json.loads(manifest_path.read_text(encoding="utf-8"))
        document["artifacts"] = []
        manifest_path.write_bytes(artifacts.canonical_json_bytes(document))
        with self.assertRaises(artifacts.ArtifactError):
            feeds.run_public_feeds(
                config=self.config, output_root=str(self.root),
                client_factory=lambda: self.fail("client must not be created"))

    def test_agg_trades_not_required_for_complete(self):
        result, _ = self.run_complete()
        self.assertFalse(result["quality_report"]["agg_trades_required"])
        self.assertEqual(result["quality_report"]["agg_trades_state"], "DEFERRED_B2_3B")

    def test_gap_in_mark_page_blocks_without_manifest(self):
        start = feeds.utc_text_to_ms(self.config["klines_start_utc"])
        def mutate(name, params, payload):
            if name == "mark_price_klines" and params["startTime"] == start and len(payload) > 1:
                payload[1] = kline(start + 2 * STEP)
            return payload
        with self.assertRaises(hist.PageError):
            self.run_complete(FakeFeedsClient(self.config, mutator=mutate))
        store = artifacts.PublicFeedsDatasetStore(self.root, self.config)
        self.assertFalse(store.manifest_path.exists())

    def test_invalid_snapshot_blocks_without_manifest(self):
        def mutate(name, _params, payload):
            if name == "book_ticker":
                payload["askPrice"] = "0"
            return payload
        with self.assertRaises(feeds.PublicFeedsError):
            self.run_complete(FakeFeedsClient(self.config, mutator=mutate))
        self.assertFalse(artifacts.PublicFeedsDatasetStore(self.root, self.config).manifest_path.exists())


class PersistenceRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.config = tiny_config()

    def tearDown(self):
        self.temp.cleanup()

    def _record_args(self, config=None):
        config = config or self.config
        start = feeds.utc_text_to_ms(config["klines_start_utc"])
        body = json.dumps([kline(start)]).encode("utf-8")
        return dict(
            kind="page", feed="mark_price_klines", symbol="BTCUSDT", sequence=1,
            body=body, record_count=1, first_timestamp=start, last_timestamp=start,
            endpoint="mark_price_klines", path="/fapi/v1/markPriceKlines",
            params={"symbol": "BTCUSDT", "interval": "1m", "startTime": start,
                    "endTime": feeds.utc_text_to_ms(config["klines_end_utc_exclusive"]) - 1,
                    "limit": 1},
            http_status=200, receipt_time_ms=1_800_000_000_001,
            server_time_ms=1_800_000_000_000,
            rate_weight_headers={"x-mbx-used-weight-1m": "1"},
        )

    def test_no_overwrite(self):
        store = artifacts.PublicFeedsDatasetStore(self.root, self.config)
        progress = store.load_progress()
        store.write_progress(progress)
        store.record_artifact(progress, **self._record_args())
        with self.assertRaises(artifacts.RunConflictError):
            store.record_artifact(progress, **self._record_args())

    def test_journal_after_raw_recovers_into_progress(self):
        class CrashStore(artifacts.PublicFeedsDatasetStore):
            def _after_artifact_phase(self, phase):
                if phase == "after_raw":
                    raise RuntimeError("crash")
        store = CrashStore(self.root, self.config)
        progress = store.load_progress()
        store.write_progress(progress)
        with self.assertRaises(RuntimeError):
            store.record_artifact(progress, **self._record_args())
        recovered = artifacts.PublicFeedsDatasetStore(self.root, self.config)
        current = recovered.load_progress()
        self.assertEqual(recovered.recover_pending(current), "raw_registered")
        self.assertEqual(len(current["series"]["mark_price_klines"]["BTCUSDT"]["pages"]), 1)

    def test_journal_without_raw_retries(self):
        class CrashStore(artifacts.PublicFeedsDatasetStore):
            def _after_artifact_phase(self, phase):
                if phase == "after_pending":
                    raise RuntimeError("crash")
        store = CrashStore(self.root, self.config)
        progress = store.load_progress()
        store.write_progress(progress)
        with self.assertRaises(RuntimeError):
            store.record_artifact(progress, **self._record_args())
        recovered = artifacts.PublicFeedsDatasetStore(self.root, self.config)
        self.assertEqual(recovered.recover_pending(recovered.load_progress()), "retry_required")

    def test_journal_after_progress_reconciles_exactly(self):
        class CrashStore(artifacts.PublicFeedsDatasetStore):
            def _after_artifact_phase(self, phase):
                if phase == "after_progress":
                    raise RuntimeError("crash")
        store = CrashStore(self.root, self.config)
        progress = store.load_progress()
        store.write_progress(progress)
        with self.assertRaises(RuntimeError):
            store.record_artifact(progress, **self._record_args())
        recovered = artifacts.PublicFeedsDatasetStore(self.root, self.config)
        self.assertEqual(recovered.recover_pending(recovered.load_progress()), "already_registered")

    def test_orphan_raw_blocks(self):
        store = artifacts.PublicFeedsDatasetStore(self.root, self.config)
        progress = store.load_progress()
        store.write_progress(progress)
        orphan = store.dataset_dir / "funding_rate" / "BTCUSDT" / "00001.raw.json"
        orphan.parent.mkdir(parents=True)
        orphan.write_text("[]", encoding="utf-8")
        with self.assertRaises(artifacts.ArtifactError):
            store.assert_exact_registered_raw(progress)

    def test_resume_skips_verified_pages(self):
        first = FakeFeedsClient(self.config, fail_after=5)
        with self.assertRaises(pub.PublicRequestError):
            feeds.run_public_feeds(config=self.config, output_root=str(self.root), client=first)
        second = FakeFeedsClient(self.config)
        feeds.run_public_feeds(config=self.config, output_root=str(self.root), client=second)
        resumed_btc = [params for name, params in second.calls
                       if name == "mark_price_klines" and params["symbol"] == "BTCUSDT"]
        self.assertEqual(resumed_btc, [])

    def test_corrupt_partial_page_blocks_before_client(self):
        first = FakeFeedsClient(self.config, fail_after=4)
        with self.assertRaises(pub.PublicRequestError):
            feeds.run_public_feeds(config=self.config, output_root=str(self.root), client=first)
        store = artifacts.PublicFeedsDatasetStore(self.root, self.config)
        page = next((store.dataset_dir / "mark_price_klines" / "BTCUSDT").glob("*.raw.json"))
        page.write_text("[]", encoding="utf-8")
        calls = []
        with self.assertRaises(artifacts.ArtifactError):
            feeds.run_public_feeds(
                config=self.config, output_root=str(self.root),
                client_factory=lambda: calls.append(True))
        self.assertEqual(calls, [])

    def test_progress_never_declares_complete(self):
        result = feeds.run_public_feeds(
            config=self.config, output_root=str(self.root), client=FakeFeedsClient(self.config))
        progress = json.loads((self.root / result["relative_path"] / "progress.json").read_text())
        self.assertEqual(progress["state"], "IN_PROGRESS")


class CLISurfaceTests(unittest.TestCase):
    def test_feeds_parser_accepts_only_output_root(self):
        args = cli.build_parser().parse_args(["feeds", "--output-root", "data/track_b/b2"])
        self.assertEqual((args.command, args.output_root), ("feeds", "data/track_b/b2"))

    def test_cli_rejects_symbol_override(self):
        with self.assertRaises(SystemExit):
            cli.build_parser().parse_args(
                ["feeds", "--output-root", "x", "--symbol", "BNBUSDT"])

    def test_cli_rejects_credentials(self):
        with self.assertRaises(SystemExit):
            cli.reject_credential_args(["feeds", "--api-key", "value"])

    def test_client_does_not_send_auth_headers(self):
        self.assertFalse(pub.contains_forbidden_header(
            {"User-Agent": "test", "Accept-Encoding": "identity"}))


if __name__ == "__main__":
    unittest.main()
