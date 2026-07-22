from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from b8realtime import config as cfg
from b8realtime.artifacts import B8ArtifactError, B8RunWriter, REQUIRED_FILES
from b8realtime.bar_builder import FifteenMinuteBarBuilder
from b8realtime.checkpoint import CheckpointError, CheckpointStore
from b8realtime.events import EventRejected, EventSequenceGuard, ONE_MINUTE_MS, parse_kline_message
from b8realtime.gap_recovery import GapRecovery, event_from_rest_kline
from b8realtime.journal import JsonlJournal, redact, sanitize_exception
from b8realtime.market_stream import PublicMainnetMarketData
from b8realtime.rest_client import PublicRestClient


BASE_OPEN = 1_800_000_000_000


def message(open_ms: int, *, symbol="BTCUSDT", closed=True, close="101") -> dict:
    return {"stream": f"{symbol.lower()}@kline_1m", "data": {
        "e": "kline", "E": open_ms + 60_010, "s": symbol,
        "k": {"t": open_ms, "T": open_ms + 59_999, "s": symbol, "i": "1m",
              "o": "100", "h": "102", "l": "99", "c": close, "v": "3", "x": closed},
    }}


def event(open_ms: int, *, symbol="BTCUSDT", generation=1, sequence=1):
    return parse_kline_message(
        message(open_ms, symbol=symbol), allowed_symbols=("BTCUSDT", "ETHUSDT"),
        generation=generation, sequence=sequence, source="TEST",
        now_wall_ms=open_ms + 60_100,
    )


def rest_row(open_ms: int) -> list:
    return [open_ms, "100", "102", "99", "101", "3", open_ms + 59_999,
            "0", 1, "0", "0", "0"]


class FakeConnection:
    def __init__(self, payloads=()):
        self.payloads = list(payloads)
        self.sent = []
        self.closed = False

    def send(self, value):
        self.sent.append(value)

    def recv(self):
        return self.payloads.pop(0)

    def close(self):
        self.closed = True


class B8ConfigSafetyTests(unittest.TestCase):
    def test_frozen_config_hash_and_safety(self):
        document = cfg.load_config()
        self.assertEqual(document["system_id"], cfg.SYSTEM_ID)
        self.assertFalse(document["authorizations"]["real_money_allowed"])
        self.assertEqual(cfg.canonical_config_sha256(document), cfg.FROZEN_CONFIG_SHA256)

    def test_authenticated_mainnet_and_host_override_rejected(self):
        with self.assertRaises(cfg.EndpointViolation):
            cfg.assert_endpoint(cfg.MAINNET_PUBLIC_REST + "/fapi/v1/time", authenticated=True)
        with self.assertRaises(cfg.EndpointViolation):
            cfg.assert_endpoint("https://example.invalid/fapi/v1/time", authenticated=False)
        with self.assertRaises(cfg.EndpointViolation):
            cfg.assert_endpoint("wss://fstream.binance.com/ws", authenticated=False, websocket=True)

    def test_only_explicit_modes_normalize(self):
        self.assertEqual(cfg.normalize_mode("shadow-public"), "SHADOW_PUBLIC_REALTIME")
        for forbidden in cfg.FORBIDDEN_MODE_TOKENS:
            with self.assertRaises(cfg.ConfigError):
                cfg.normalize_mode(forbidden)


class B8MarketEventTests(unittest.TestCase):
    def test_open_kline_is_ignored_and_closed_is_accepted(self):
        self.assertIsNone(parse_kline_message(
            message(BASE_OPEN, closed=False), allowed_symbols=("BTCUSDT",),
            generation=1, sequence=1, source="TEST", now_wall_ms=BASE_OPEN + 60_100))
        parsed = event(BASE_OPEN)
        self.assertTrue(parsed.closed)
        self.assertEqual(parsed.interval, "1m")

    def test_stale_unapproved_and_misaligned_events_rejected(self):
        with self.assertRaisesRegex(EventRejected, "STALE_EVENT"):
            parse_kline_message(message(BASE_OPEN), allowed_symbols=("BTCUSDT",),
                                generation=1, sequence=1, source="TEST",
                                now_wall_ms=BASE_OPEN + 300_000)
        with self.assertRaisesRegex(EventRejected, "UNAUTHORIZED_SYMBOL"):
            parse_kline_message(message(BASE_OPEN, symbol="BNBUSDT"),
                                allowed_symbols=("BTCUSDT",), generation=1,
                                sequence=1, source="TEST", now_wall_ms=BASE_OPEN + 60_100)
        broken = message(BASE_OPEN)
        broken["data"]["k"]["T"] += 1
        with self.assertRaisesRegex(EventRejected, "MISALIGNED_TIMESTAMP"):
            parse_kline_message(broken, allowed_symbols=("BTCUSDT",), generation=1,
                                sequence=1, source="TEST", now_wall_ms=BASE_OPEN + 60_100)

    def test_generation_dedup_order_and_gap_guards(self):
        guard = EventSequenceGuard(("BTCUSDT", "ETHUSDT"))
        guard.start_generation(1)
        first = event(BASE_OPEN)
        guard.accept(first)
        with self.assertRaisesRegex(EventRejected, "DUPLICATE_EVENT"):
            guard.accept(first)
        with self.assertRaisesRegex(EventRejected, "GAP_DETECTED"):
            guard.accept(event(BASE_OPEN + 2 * ONE_MINUTE_MS, sequence=2))
        guard.start_generation(2)
        with self.assertRaisesRegex(EventRejected, "STALE_CONNECTION_EVENT"):
            guard.accept(event(BASE_OPEN + ONE_MINUTE_MS, generation=1, sequence=3))

    def test_fifteen_consecutive_minutes_make_one_closed_bar(self):
        builder = FifteenMinuteBarBuilder(("BTCUSDT",))
        result = None
        for index in range(15):
            result = builder.add(event(BASE_OPEN + index * ONE_MINUTE_MS, sequence=index + 1))
        self.assertIsNotNone(result)
        self.assertEqual(result.interval, "15m")
        self.assertEqual(result.open, "100")
        self.assertEqual(result.close, "101")
        self.assertEqual(result.volume, "45")


class B8TransportAndRecoveryTests(unittest.TestCase):
    def test_public_rest_never_adds_authentication(self):
        observed = []
        def transport(method, url, headers, body, timeout):
            observed.append((method, url, headers, body, timeout))
            return {"serverTime": BASE_OPEN}
        client = PublicRestClient(transport=transport)
        self.assertEqual(client.server_time(), BASE_OPEN)
        self.assertEqual(observed[0][2], {})
        self.assertNotIn("signature", observed[0][1])

    def test_websocket_subscribes_fixed_streams_and_reconnects_generation(self):
        connections = [FakeConnection(), FakeConnection()]
        feed = PublicMainnetMarketData(
            connection_factory=lambda _url: connections.pop(0),
            sleep=lambda _seconds: None, jitter_source=lambda _a, _b: 0,
        )
        feed.connect()
        first = feed.connection
        request = json.loads(first.sent[0])
        self.assertEqual(request["params"], ["btcusdt@kline_1m", "ethusdt@kline_1m"])
        self.assertEqual(feed.connection_generation, 1)
        feed.reconnect(0)
        self.assertTrue(first.closed)
        self.assertEqual(feed.connection_generation, 2)
        self.assertEqual(feed.subscription_count, 2)

    def test_gap_recovery_requires_exact_public_rows(self):
        class Rest:
            def klines(self, _symbol, **_kwargs):
                return [rest_row(BASE_OPEN + ONE_MINUTE_MS), rest_row(BASE_OPEN + 2 * ONE_MINUTE_MS)]
        recovered = GapRecovery(Rest()).recover(
            symbol="BTCUSDT", previous_open_ms=BASE_OPEN,
            current_open_ms=BASE_OPEN + 3 * ONE_MINUTE_MS,
            generation=1, sequence_start=10)
        self.assertEqual([item.bar_open_time_ms for item in recovered],
                         [BASE_OPEN + ONE_MINUTE_MS, BASE_OPEN + 2 * ONE_MINUTE_MS])


class B8ArtifactTests(unittest.TestCase):
    def test_redaction_covers_demo_secrets_and_listen_key(self):
        safe = redact({"BINANCE_DEMO_API_KEY": "abc", "nested": "signature=secret"})
        self.assertEqual(safe["BINANCE_DEMO_API_KEY"], "[REDACTED]")
        self.assertNotIn("secret", safe["nested"])
        self.assertNotIn("abc", sanitize_exception(RuntimeError("X-MBX-APIKEY=abc")))

    def test_checkpoint_rejects_sensitive_state_and_detects_corruption(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "checkpoint.json"
            store = CheckpointStore(path)
            with self.assertRaises(CheckpointError):
                store.write({"api_secret": "x"})
            path.write_text("{}", encoding="utf-8")
            with self.assertRaises(CheckpointError):
                store.read()

    def test_run_writer_publishes_all_required_artifacts_without_secret(self):
        with tempfile.TemporaryDirectory() as temp:
            writer = B8RunWriter(Path(temp), "offline-test")
            writer.prepare(config={"safe": True}, endpoint_allowlist={"auth": False},
                           input_reference={"source": "fixture"})
            writer.publish({"state": "COMPLETE"})
            self.assertEqual(set(REQUIRED_FILES), {item.name for item in writer.run_dir.iterdir()
                                                   if item.name in REQUIRED_FILES})
            with self.assertRaises(B8ArtifactError):
                writer.write_json("forbidden.json", {"api_key": "secret"})


if __name__ == "__main__":
    unittest.main()
