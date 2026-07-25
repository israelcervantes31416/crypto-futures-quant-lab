from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from b8realtime import config as b8cfg

from b20bot.config import (
    B20ConfigError, assert_authenticated_url, load_config)
from b20bot.market import (
    BinanceEventParser, IpBanned, MarketState, MultiplexedMarketStream,
    PublicRest, RateLimited, UniverseManager)
from b20bot.storage import B20Store, CriticalEvidence
from b20bot.types import DataQuality, MarketEvent


class FakeConnection:
    def __init__(self):
        self.sent = []
        self.messages = []
        self.closed = False

    def send(self, value):
        self.sent.append(json.loads(value))

    def recv(self):
        return json.dumps(self.messages.pop(0))

    def close(self):
        self.closed = True


class TestB20Config(unittest.TestCase):
    def test_freeze_and_exact_eight_engines(self):
        config = load_config()
        self.assertEqual(len(config["alpha_engines"]), 8)
        self.assertEqual(
            len({row["id"] for row in config["alpha_engines"]}), 8)
        self.assertFalse(
            config["safety"]["profitable_strategy_demonstrated"])
        self.assertEqual(
            config["universe"]["always_present"],
            ["BTCUSDT", "ETHUSDT"])

    def test_authenticated_guard_is_exact_demo_only(self):
        assert_authenticated_url("https://demo-fapi.binance.com/fapi/v1/time")
        for url in (
            b8cfg.MAINNET_PUBLIC_REST + "/fapi/v1/time",
            "https://demo-fapi.binance.com.evil.test/fapi/v1/time",
            "http://demo-fapi.binance.com/fapi/v1/time",
            "https://user:pass@demo-fapi.binance.com/fapi/v1/time",
        ):
            with self.assertRaises(B20ConfigError):
                assert_authenticated_url(url)


class TestEventNormalization(unittest.TestCase):
    def setUp(self):
        self.parser = BinanceEventParser({"BTCUSDT"})
        self.now = 1_800_000_000_000

    def test_normalizes_all_realtime_families(self):
        messages = [
            {"e": "aggTrade", "E": self.now, "s": "BTCUSDT",
             "a": 1, "p": "100", "q": "2", "m": False, "T": self.now},
            {"e": "bookTicker", "E": self.now, "s": "BTCUSDT",
             "u": 2, "b": "99", "B": "3", "a": "101", "A": "4"},
            {"e": "depthUpdate", "E": self.now, "s": "BTCUSDT",
             "U": 3, "u": 3, "pu": 0,
             "b": [["99", "3"]], "a": [["101", "4"]]},
            {"e": "markPriceUpdate", "E": self.now, "s": "BTCUSDT",
             "p": "100", "i": "99.5", "r": "0.0001", "T": self.now + 1},
            {"e": "forceOrder", "E": self.now,
             "o": {"s": "BTCUSDT", "S": "SELL", "ap": "98",
                   "z": "5", "X": "FILLED"}},
            {"e": "kline", "E": self.now, "s": "BTCUSDT",
             "k": {"i": "1m", "t": self.now - 60_000,
                   "T": self.now, "o": "99", "h": "101", "l": "98",
                   "c": "100", "v": "10", "q": "1000", "n": 5,
                   "x": True, "V": "6"}},
        ]
        events = [self.parser.parse(row, self.now) for row in messages]
        self.assertEqual(
            [event.kind for event in events],
            ["agg_trade", "book_ticker", "depth", "mark_price",
             "liquidation", "kline_1m"])
        self.assertEqual(len({event.event_id for event in events}), 6)
        self.assertTrue(all(event.symbol == "BTCUSDT" for event in events))

    def test_subscription_has_scout_and_core_depth(self):
        connection = FakeConnection()
        stream = MultiplexedMarketStream(
            ("BTCUSDT", "ETHUSDT"), ("BTCUSDT",),
            connection_factory=lambda _: connection)
        stream.connect()
        params = connection.sent[0]["params"]
        self.assertIn("btcusdt@aggTrade", params)
        self.assertIn("btcusdt@depth20@100ms", params)
        self.assertIn("ethusdt@kline_4h", params)
        self.assertEqual(params.count("!forceOrder@arr"), 1)

    def test_dynamic_universe_updates_streams_and_parser_allowlist(self):
        stream = MultiplexedMarketStream(
            ("BTCUSDT", "ETHUSDT"), ("BTCUSDT",))
        changed = stream.update_universe(
            ("BTCUSDT", "SOLUSDT"), ("SOLUSDT",))
        self.assertTrue(changed)
        self.assertIn("solusdt@aggTrade", stream.streams)
        self.assertNotIn("ethusdt@kline_1m", stream.streams)
        self.assertEqual(
            stream.parser.allowed_symbols,
            {"BTCUSDT", "SOLUSDT"})
        self.assertFalse(stream.update_universe(
            ("BTCUSDT", "SOLUSDT"), ("SOLUSDT",)))


class TestMarketStateAndUniverse(unittest.TestCase):
    @staticmethod
    def event(event_id, symbol, kind, t, sequence, payload):
        return MarketEvent(
            event_id=event_id, symbol=symbol, kind=kind,
            event_time_ms=t, received_time_ms=t, sequence=sequence,
            source="TEST", payload=payload)

    def test_features_quality_duplicates_and_gap_fail_closed(self):
        now = 1_800_000_000_000
        state = MarketState(("BTCUSDT", "ETHUSDT"))
        for index in range(80):
            t = now - (79 - index) * 60_000
            payload = {
                "open_time_ms": t, "close_time_ms": t + 59_999,
                "open": 100 + index, "high": 101 + index,
                "low": 99 + index, "close": 100.5 + index,
                "volume": 10 + index, "quote_volume": 1000 + index,
                "trades": 10, "closed": True, "taker_buy_base": 6}
            self.assertTrue(state.ingest(self.event(
                f"k{index}", "BTCUSDT", "kline_1m", t, index, payload)))
        book = self.event(
            "book", "BTCUSDT", "book_ticker", now, 90,
            {"bid_price": 179, "bid_quantity": 4,
             "ask_price": 181, "ask_quantity": 2})
        self.assertTrue(state.ingest(book))
        self.assertFalse(state.ingest(book))
        snapshot = state.snapshot("BTCUSDT", now)
        self.assertIn("return_60m", snapshot.values)
        self.assertIn("microprice", snapshot.values)
        self.assertNotEqual(snapshot.quality, DataQuality.STALE)
        self.assertEqual(state.duplicates, 1)
        state.ingest(self.event(
            "d1", "BTCUSDT", "depth", now, 100,
            {"previous_update_id": 0, "final_update_id": 100,
             "bids": [[179, 4]], "asks": [[181, 2]]}))
        state.ingest(self.event(
            "d2", "BTCUSDT", "depth", now + 1, 102,
            {"previous_update_id": 99, "final_update_id": 102,
             "bids": [[179, 4]], "asks": [[181, 2]]}))
        self.assertEqual(
            state.snapshot("BTCUSDT", now + 1).quality, DataQuality.GAP)

    def test_universe_bounds_and_btc_eth_always(self):
        config = load_config()
        manager = UniverseManager(
            config["universe"]["seed"],
            scout_min=config["universe"]["scout_size_min"],
            scout_max=config["universe"]["scout_size_max"],
            core_min=config["universe"]["core_size_min"],
            core_max=config["universe"]["core_size_max"],
            promotion_cycles=1, degradation_cycles=1)
        now = 1_800_000_000_000
        state = MarketState(config["universe"]["seed"])
        snapshots = state.snapshots(now)
        scout, core = manager.update(snapshots)
        self.assertGreaterEqual(len(scout), 30)
        self.assertLessEqual(len(scout), 50)
        self.assertGreaterEqual(len(core), 12)
        self.assertLessEqual(len(core), 20)
        self.assertIn("BTCUSDT", core)
        self.assertIn("ETHUSDT", core)


class TestStorageAndRest(unittest.TestCase):
    def test_sqlite_exact_once_and_hash_checkpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = B20Store(root / "state.sqlite3")
            event = MarketEvent(
                event_id="one", symbol="BTCUSDT", kind="book_ticker",
                event_time_ms=1, received_time_ms=1, sequence=1,
                source="TEST", payload={"bid": 1})
            self.assertTrue(store.insert_event(event))
            self.assertFalse(store.insert_event(event))
            self.assertEqual(store.health()["sqlite"], "ok")
            evidence = CriticalEvidence(root)
            evidence.append("PREFLIGHT", {"status": "PASS"})
            evidence.write_checkpoint({"run_id": "b20-test"})
            evidence.append("LATER_EVENT", {"status": "PASS"})
            self.assertEqual(
                evidence.recover()["run_id"], "b20-test")
            store.record_metrics(1, {"latency_ms": 3.5})
            store.set_runtime_state(
                "engine", 1, {"state": "RUNNING"})
            self.assertEqual(
                store.runtime_state("engine")["state"], "RUNNING")
            health = store.health()["counts"]
            self.assertEqual(health["metrics"], 1)
            self.assertEqual(health["runtime_state"], 1)
            store.close()

    def test_429_and_418_are_fail_closed(self):
        calls = {"n": 0}

        def rate_transport(*_):
            calls["n"] += 1
            return 429, {}, {"Retry-After": "7"}

        rest = PublicRest(
            {"BTCUSDT"}, transport=rate_transport, sleep=lambda _: None,
            minimum_interval=0)
        with self.assertRaises(RateLimited) as raised:
            rest.open_interest("BTCUSDT")
        self.assertEqual(raised.exception.retry_after, 7)
        self.assertEqual(calls["n"], 1)

        def banned_transport(*_):
            return 418, {}, {}

        rest = PublicRest(
            {"BTCUSDT"}, transport=banned_transport, sleep=lambda _: None,
            minimum_interval=0)
        with self.assertRaises(IpBanned):
            rest.open_interest("BTCUSDT")
        with self.assertRaises(IpBanned):
            rest.open_interest("BTCUSDT")


if __name__ == "__main__":
    unittest.main()
