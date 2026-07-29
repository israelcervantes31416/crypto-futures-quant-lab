from __future__ import annotations

import json
import os
from decimal import Decimal
import base64
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit
from urllib.request import Request

from b2data import artifacts as b2_artifacts
from b8realtime import config as cfg
from b8realtime.artifacts import B8ArtifactError, B8RunWriter, REQUIRED_FILES
from b8realtime.bar_builder import FifteenMinuteBarBuilder
from b8realtime.checkpoint import CheckpointError, CheckpointStore
from b8realtime.clock_sync import ClockSynchronizer, ClockSyncError
from b8realtime.demo_auth import (DemoCredentials, EnvFileCredentialProvider,
                                  canonical_query, sign_query)
from b8realtime.demo_orders import (BinanceDemoExecution, DemoOrderRecord,
                                    deterministic_client_order_id)
from b8realtime.demo_reconcile import DemoPositionReconciler, ReconciliationResult
from b8realtime.demo_rest import (BinanceDemoRest, DemoClientHalted,
                                  DemoIpBanned, DemoRateLimited,
                                  DemoRedirectBlocked, DemoRestError,
                                  UnknownExecutionState, _RejectRedirectHandler)
from b8realtime.demo_user_stream import DemoUserDataStream
from b8realtime.events import EventRejected, EventSequenceGuard, ONE_MINUTE_MS, parse_kline_message
from b8realtime.gap_recovery import GapRecovery, event_from_rest_kline
from b8realtime.journal import JsonlJournal, redact, sanitize_exception
from b8realtime.market_stream import PublicMainnetMarketData
from b8realtime.rest_client import PublicRestClient
from b8realtime.risk import RiskEngine, RiskError, minimum_demo_quantity
from b8realtime.state import KillSwitch, OrderState
from b8realtime.supervisor import LocalRuntimeSupervisor, SupervisorError


BASE_OPEN = 1_800_000_000_000
ROOT = Path(__file__).resolve().parents[1]
RESULT_PATH = ROOT / "docs/gates/b8/evidence/B8_REALTIME_SHADOW_DEMO_RESULT_2026-07-22.json"
RESULT_SCHEMA_PATH = ROOT / "schemas/track_b_b8_realtime_shadow_demo_result.schema.json"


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


class RedirectServerHarness:
    """Dos servidores HTTP reales; sólo conserva metadatos no sensibles."""

    def __init__(self) -> None:
        self.origin_requests: list[dict] = []
        self.sink_requests: list[dict] = []
        sink_records = self.sink_requests

        class SinkHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                length = int(self.headers.get("Content-Length", "0"))
                if length:
                    self.rfile.read(length)
                parsed = urlsplit(self.path)
                sink_records.append({
                    "api_key_present": "X-MBX-APIKEY" in self.headers,
                    "signature_present": "signature" in parsed.query,
                    "timestamp_present": "timestamp" in parsed.query,
                    "recv_window_present": "recvWindow" in parsed.query,
                    "body_present": length > 0,
                })
                self.send_response(204)
                self.end_headers()

            def log_message(self, _format, *_args):
                pass

        self.sink = ThreadingHTTPServer(("127.0.0.1", 0), SinkHandler)
        sink_url = f"http://127.0.0.1:{self.sink.server_port}/sink"
        origin_records = self.origin_requests

        class OriginHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                parsed = urlsplit(self.path)
                origin_records.append({"path": parsed.path})
                if parsed.path == "/relative-target":
                    self.send_response(204)
                    self.end_headers()
                    return
                _, location_kind, status_text = parsed.path.split("/", 2)
                location = sink_url if location_kind == "absolute" else "/relative-target"
                self.send_response(int(status_text))
                self.send_header("Location", location)
                self.end_headers()

            def log_message(self, _format, *_args):
                pass

        self.origin = ThreadingHTTPServer(("127.0.0.1", 0), OriginHandler)
        self.origin_url = f"http://127.0.0.1:{self.origin.server_port}"
        self.sink_url = sink_url
        self.threads = [
            threading.Thread(target=self.sink.serve_forever, daemon=True),
            threading.Thread(target=self.origin.serve_forever, daemon=True),
        ]

    def __enter__(self):
        for thread in self.threads:
            thread.start()
        return self

    def __exit__(self, _type, _value, _traceback):
        self.origin.shutdown()
        self.sink.shutdown()
        self.origin.server_close()
        self.sink.server_close()
        for thread in self.threads:
            thread.join(timeout=3)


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

    def test_demo_allowlist_requires_exact_https_authority(self):
        cfg.assert_endpoint(
            "https://demo-fapi.binance.com:443/fapi/v1/time", authenticated=False)
        for url in (
            "http://demo-fapi.binance.com/fapi/v1/time",
            "https://demo-fapi.binance.com:444/fapi/v1/time",
            "https://user@demo-fapi.binance.com/fapi/v1/time",
            "https://demo-fapi.binance.com.example/fapi/v1/time",
            "https://DEMO-FAPI.BINANCE.COM/fapi/v1/time",
            "https://fapi.binance.com/fapi/v1/time",
        ):
            with self.subTest(url=url), self.assertRaises(cfg.EndpointViolation):
                cfg.assert_endpoint(url, authenticated=True)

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

    def test_local_websocket_ping_receives_automatic_pong(self):
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port = listener.getsockname()[1]
        observed = []

        def receive_exact(connection, size):
            data = b""
            while len(data) < size:
                data += connection.recv(size - len(data))
            return data

        def server():
            connection, _ = listener.accept()
            with connection:
                request = b""
                while b"\r\n\r\n" not in request:
                    request += connection.recv(4096)
                key_line = next(line for line in request.decode("ascii").split("\r\n")
                                if line.lower().startswith("sec-websocket-key:"))
                key = key_line.split(":", 1)[1].strip()
                accept = base64.b64encode(hashlib.sha1(
                    (key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")).digest()).decode("ascii")
                connection.sendall((
                    "HTTP/1.1 101 Switching Protocols\r\n"
                    "Upgrade: websocket\r\nConnection: Upgrade\r\n"
                    f"Sec-WebSocket-Accept: {accept}\r\n\r\n").encode("ascii"))
                connection.sendall(b"\x89\x04ping")
                connection.sendall(b"\x81\x02ok")
                header = receive_exact(connection, 2)
                length = header[1] & 0x7F
                mask = receive_exact(connection, 4)
                payload = receive_exact(connection, length)
                observed.append((header[0] & 0x0F,
                                 bytes(value ^ mask[index % 4]
                                       for index, value in enumerate(payload))))

        thread = threading.Thread(target=server, daemon=True)
        thread.start()
        import websocket
        connection = websocket.create_connection(
            f"ws://127.0.0.1:{port}", timeout=3, http_proxy_host=None)
        try:
            self.assertEqual(connection.recv(), "ok")
        finally:
            connection.close()
            thread.join(timeout=3)
            listener.close()
        self.assertEqual(observed, [(0xA, b"ping")])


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
            writer.prepare(config={"safe": True, "credential_names": ["BINANCE_DEMO_API_KEY"]},
                           endpoint_allowlist={"auth": False},
                           input_reference={"source": "fixture"})
            writer.publish({"state": "COMPLETE"})
            self.assertEqual(set(REQUIRED_FILES), {item.name for item in writer.run_dir.iterdir()
                                                   if item.name in REQUIRED_FILES})
            with self.assertRaises(B8ArtifactError):
                writer.write_json("forbidden.json", {"api_key": "secret"})

    def test_canonical_result_matches_schema_and_preserves_safety_boundary(self):
        result = json.loads(RESULT_PATH.read_text(encoding="utf-8"))
        schema = json.loads(RESULT_SCHEMA_PATH.read_text(encoding="utf-8"))
        self.assertEqual(b2_artifacts.validate_json_schema(result, schema), [])
        self.assertEqual(result["state"], "SHADOW_COMPLETE_DEMO_READY")
        self.assertEqual(result["demo"]["readonly_stage"], "NOT_EXECUTED")
        self.assertEqual(result["demo"]["canary_stage"], "NOT_EXECUTED")
        self.assertTrue(all(value is False for value in result["security"].values()))

    def test_b8_canonical_artifacts_are_registered_once(self):
        expected = {
            "configs/track_b/b8_realtime_shadow_demo_v1.0.json",
            "schemas/track_b_b8_realtime_shadow_demo.schema.json",
            "schemas/track_b_b8_realtime_shadow_demo_result.schema.json",
            "docs/specs/INTRADAY_B8_REALTIME_DEMO_CONTRACT.md",
            "docs/gates/b8/evidence/B8_REALTIME_SHADOW_DEMO_RESULT_2026-07-22.json",
            "docs/gates/b8/decisions/B8_REALTIME_SHADOW_DEMO_CLOSEOUT_2026-07-22.md",
            "docs/runbooks/BINANCE_FUTURES_DEMO_SETUP.md",
            "docs/runbooks/B8_REALTIME_OPERATIONS.md",
            "tests/test_b8_realtime_shadow_demo.py",
        }
        manifest = json.loads((ROOT / "docs/CANONICAL_DOCS.json").read_text(encoding="utf-8"))
        paths = [item["path"] for item in manifest["documents"]]
        index = (ROOT / "docs/DOCS_INDEX.md").read_text(encoding="utf-8")
        for relative in expected:
            self.assertEqual(paths.count(relative), 1, relative)
            routed = relative.removeprefix("docs/") if relative.startswith("docs/") else f"../{relative}"
            self.assertIn(f"`{routed}`", index)

    def test_order_state_machine_is_exact(self):
        self.assertEqual([item.value for item in OrderState], [
            "PLANNED", "SUBMITTING", "ACKNOWLEDGED", "UNKNOWN",
            "PARTIALLY_FILLED", "FILLED", "CANCEL_PENDING", "CANCELED",
            "REJECTED", "CLOSE_PENDING", "CLOSED",
        ])


class B8DemoAuthenticationTests(unittest.TestCase):
    def test_canonical_query_and_hmac_synthetic_vector(self):
        self.assertEqual(
            canonical_query({"symbol": "BTCUSDT", "reduceOnly": True,
                             "timestamp": 123, "ignored": None}),
            "reduceOnly=true&symbol=BTCUSDT&timestamp=123")
        self.assertEqual(
            sign_query("The quick brown fox jumps over the lazy dog", "key"),
            "f7bc83f430538424b13298e6aa6fb143ef4d59a14946175997479dbc2d1a3cd8")

    def test_credential_provider_allows_only_explicit_demo_names_outside_repo(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "binance-demo.env"
            path.write_text("BINANCE_DEMO_API_KEY=unit-key\nBINANCE_DEMO_API_SECRET=unit-sec\n",
                            encoding="utf-8")
            credentials = EnvFileCredentialProvider(path).load()
            self.assertNotIn("unit", repr(credentials))
            path.write_text("BINANCE_API_KEY=prohibited\nBINANCE_DEMO_API_SECRET=x\n",
                            encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "ambiguous"):
                EnvFileCredentialProvider(path).load()

    def test_demo_rest_signs_only_fixed_demo_host(self):
        calls = []
        def transport(method, url, headers, body, timeout):
            calls.append((method, url, headers, body, timeout))
            return {"assets": [], "positions": []}
        rest = BinanceDemoRest(
            DemoCredentials("synthetic-key", "synthetic-secret"),
            transport=transport, timestamp_provider=lambda: 123456789)
        rest.account_state()
        method, url, headers, body, _ = calls[0]
        self.assertEqual(method, "GET")
        self.assertTrue(url.startswith("https://demo-fapi.binance.com/fapi/v3/account?"))
        self.assertIn("recvWindow=5000", url)
        self.assertIn("timestamp=123456789", url)
        self.assertIn("signature=", url)
        self.assertEqual(headers["X-MBX-APIKEY"], "synthetic-key")
        self.assertIsNone(body)
        with self.assertRaisesRegex(DemoRestError, "not allowlisted"):
            rest._request("POST", "/sapi/v1/capital/withdraw/apply", signed=True)

    def test_demo_429_waits_retry_after_without_automatic_resend(self):
        waits = []
        calls = []

        def transport(*args):
            calls.append(args)
            return (429, {}, {"Retry-After": "2"})

        rest = BinanceDemoRest(
            DemoCredentials("synthetic-key", "synthetic-secret"),
            transport=transport, sleep=waits.append)
        with self.assertRaises(DemoRateLimited) as raised:
            rest.server_time()
        self.assertEqual(raised.exception.retry_after_seconds, 2.0)
        self.assertEqual(waits, [2.0])
        self.assertEqual(len(calls), 1)
        self.assertFalse(rest.halted)

    def test_demo_418_halts_client(self):
        rest = BinanceDemoRest(
            DemoCredentials("synthetic-key", "synthetic-secret"),
            transport=lambda *args: (418, {}, {}), sleep=lambda _: None)
        with self.assertRaises(DemoIpBanned):
            rest.server_time()
        self.assertTrue(rest.halted)
        with self.assertRaises(DemoClientHalted):
            rest.server_time()

    def test_clock_skew_fails_closed(self):
        class Rest:
            def server_time(self):
                return 10_000
        times = iter((1_000, 1_010))
        with self.assertRaises(ClockSyncError):
            ClockSynchronizer(Rest(), wall_clock=lambda: next(times)).sync()


class B8DemoRedirectSecurityTests(unittest.TestCase):
    SYNTHETIC_HEADER_VALUE = "synthetic-demo-key"
    SYNTHETIC_SIGNING_VALUE = "synthetic-demo-secret"
    SIGNED_QUERY = "signature=synthetic-signature&timestamp=123456789&recvWindow=5000"

    def signed_request(self, url: str) -> Request:
        separator = "&" if "?" in url else "?"
        return Request(
            url + separator + self.SIGNED_QUERY,
            headers={"X-MBX-APIKEY": self.SYNTHETIC_HEADER_VALUE}, method="GET")

    def assert_blocked_once(self, harness: RedirectServerHarness, url: str,
                            expected_status: int) -> None:
        rest = BinanceDemoRest(DemoCredentials(
            self.SYNTHETIC_HEADER_VALUE, self.SYNTHETIC_SIGNING_VALUE))
        before = len(harness.origin_requests)
        with self.assertRaises(DemoRedirectBlocked) as raised:
            rest._open_json(self.signed_request(url))
        self.assertEqual(len(harness.origin_requests), before + 1)
        self.assertTrue(rest.halted)
        self.assertEqual(rest.halt_reason, "DEMO_HTTP_REDIRECT_BLOCKED")
        self.assertEqual(raised.exception.metadata, {
            "event": "DEMO_HTTP_REDIRECT_BLOCKED",
            "status_code": expected_status,
            "location_present": True,
            "halted": True,
        })
        serialized = json.dumps({
            "message": str(raised.exception),
            "events": rest.security_events,
        })
        for forbidden in (
                self.SYNTHETIC_HEADER_VALUE, self.SYNTHETIC_SIGNING_VALUE,
                "synthetic-signature",
                "timestamp=", "recvWindow=", url):
            self.assertNotIn(forbidden, serialized)
        with self.assertRaises(DemoClientHalted):
            rest._open_json(self.signed_request(url))
        self.assertEqual(len(harness.origin_requests), before + 1)

    def test_real_http_redirects_never_reach_sink_and_client_halts(self):
        with RedirectServerHarness() as harness:
            for status in (301, 302, 303, 307, 308, 399):
                with self.subTest(status=status):
                    self.assert_blocked_once(
                        harness, f"{harness.origin_url}/absolute/{status}", status)
            self.assertEqual(harness.sink_requests, [])
            self.assertFalse(any(
                record[field]
                for record in harness.sink_requests
                for field in (
                    "api_key_present", "signature_present", "timestamp_present",
                    "recv_window_present", "body_present")))

    def test_real_http_relative_redirect_is_not_followed(self):
        with RedirectServerHarness() as harness:
            self.assert_blocked_once(
                harness, f"{harness.origin_url}/relative/302", 302)
            self.assertEqual(
                [record["path"] for record in harness.origin_requests],
                ["/relative/302"])
            self.assertEqual(harness.sink_requests, [])

    def test_https_to_http_downgrade_is_rejected_by_handler_contract(self):
        rest = BinanceDemoRest(DemoCredentials(
            self.SYNTHETIC_HEADER_VALUE, self.SYNTHETIC_SIGNING_VALUE))
        handler = _RejectRedirectHandler(rest._halt_redirect)
        with self.assertRaises(DemoRedirectBlocked) as raised:
            handler.redirect_request(
                self.signed_request(
                    "https://demo-fapi.binance.com/fapi/v3/account"),
                None, 302, "Found", {"Location": "http://127.0.0.1/sink"},
                "http://127.0.0.1/sink")
        self.assertEqual(raised.exception.metadata["status_code"], 302)
        self.assertTrue(rest.halted)


class FakeKillSwitch:
    def __init__(self):
        self.active = False
        self.reason = None

    def activate(self, reason):
        self.active = True
        self.reason = reason


class FakeUserStream:
    healthy = True

    def __init__(self, updates=None):
        self.updates = dict(updates or {})

    def order_update(self, client_order_id):
        return self.updates.get(client_order_id)

    def wait_for_order(self, client_order_id, **_kwargs):
        return self.updates.get(client_order_id)


class FlatReconciler:
    def reconcile(self, *, require_flat=False):
        return ReconciliationResult("PASS", {"BTCUSDT": "0", "ETHUSDT": "0"}, (), True,
                                    "REST_RECONCILED")


class B8DemoExecutionTests(unittest.TestCase):
    def execution(self, rest, *, stream=None):
        kill = FakeKillSwitch()
        return (BinanceDemoExecution(rest, stream or FakeUserStream(), FlatReconciler(),
                                     RiskEngine(kill), kill), kill)

    def test_unknown_execution_queries_once_and_never_blind_retries(self):
        class Rest:
            def __init__(self):
                self.place_calls = 0
                self.query_calls = 0
            def place_market_order(self, **_kwargs):
                self.place_calls += 1
                raise UnknownExecutionState("synthetic unknown")
            def query_order(self, _symbol, _client_id):
                self.query_calls += 1
                return {"status": "FILLED", "executedQty": "0.001", "orderId": 1}
        rest = Rest()
        execution, _ = self.execution(rest)
        order = DemoOrderRecord("b8-op-123", "BTCUSDT", "BUY", "0.001", False)
        resolved = execution.submit(order)
        self.assertEqual(resolved.state, OrderState.FILLED)
        self.assertEqual((rest.place_calls, rest.query_calls), (1, 1))
        self.assertIs(execution.submit(order), resolved)
        self.assertEqual(rest.place_calls, 1)

    def test_unknown_execution_ambiguity_arms_kill_switch(self):
        class Rest:
            def place_market_order(self, **_kwargs):
                raise UnknownExecutionState("synthetic unknown")
            def query_order(self, _symbol, _client_id):
                raise DemoRestError("synthetic not found")
        execution, kill = self.execution(Rest())
        with self.assertRaisesRegex(RuntimeError, "ambiguous"):
            execution.submit(DemoOrderRecord("b8-op-404", "BTCUSDT", "BUY", "0.001", False))
        self.assertTrue(kill.active)

    def test_partial_fill_is_canceled_before_reduce_only_close(self):
        class Rest:
            def __init__(self):
                self.requests = []
            def place_market_order(self, **kwargs):
                self.requests.append(kwargs)
                if kwargs["reduce_only"]:
                    return {"status": "FILLED", "executedQty": kwargs["quantity"], "orderId": 2}
                return {"status": "PARTIALLY_FILLED", "executedQty": "0.001", "orderId": 1}
            def cancel_order(self, _symbol, _client_id):
                return {"status": "CANCELED"}
        rest = Rest()
        execution, _ = self.execution(rest)
        opening = execution.submit(DemoOrderRecord("b8-op-partial", "BTCUSDT", "BUY", "0.002", False))
        self.assertEqual(opening.state, OrderState.PARTIALLY_FILLED)
        execution.cancel_partial(opening)
        closing = execution.submit(
            DemoOrderRecord("b8-cl-partial", "BTCUSDT", "SELL", "0.001", True), closing=True)
        self.assertEqual(closing.state, OrderState.CLOSED)
        self.assertTrue(rest.requests[-1]["reduce_only"])

    def test_quantity_uses_exchange_filters_and_hard_cap(self):
        info = {"symbols": [{"symbol": "BTCUSDT", "filters": [
            {"filterType": "LOT_SIZE", "minQty": "0.001", "stepSize": "0.001"},
            {"filterType": "MIN_NOTIONAL", "notional": "5"},
        ]}]}
        self.assertEqual(BinanceDemoExecution.minimum_quantity(
            info, {"markPrice": "10000"}), Decimal("0.001"))
        with self.assertRaises(RiskError):
            BinanceDemoExecution.minimum_quantity(info, {"markPrice": "100000"})

    def test_client_order_id_is_deterministic_and_bounded(self):
        first = deterministic_client_order_id("run-1", "BTCUSDT", "open")
        self.assertEqual(first, deterministic_client_order_id("run-1", "BTCUSDT", "open"))
        self.assertLessEqual(len(first), 36)

    def test_single_canary_mock_opens_then_closes_reduce_only(self):
        class Rest:
            def __init__(self): self.requests = []
            def position_mode(self): return {"dualSidePosition": False}
            def set_leverage_one(self, _symbol): return {"leverage": 1}
            def set_isolated(self, _symbol): return {"code": 200}
            def exchange_info(self):
                return {"symbols": [{"symbol": "BTCUSDT", "filters": [
                    {"filterType": "LOT_SIZE", "minQty": "0.001", "stepSize": "0.001"},
                    {"filterType": "MIN_NOTIONAL", "notional": "5"},
                ]}]}
            def mark_price(self, _symbol): return {"markPrice": "10000"}
            def place_market_order(self, **kwargs):
                self.requests.append(kwargs)
                return {"status": "FILLED", "executedQty": kwargs["quantity"],
                        "avgPrice": "10000", "orderId": len(self.requests)}
        rest = Rest()
        execution, kill = self.execution(rest)
        with patch.dict(os.environ, {"DEMO_ORDER_CONFIRMATION": "TESTNET_ONLY_NO_REAL_MONEY"}):
            result = execution.run_canary(run_id="mock-canary", armed=True)
        self.assertEqual(result["state"], "COMPLETE")
        self.assertEqual(len(rest.requests), 2)
        self.assertFalse(rest.requests[0]["reduce_only"])
        self.assertTrue(rest.requests[1]["reduce_only"])
        self.assertFalse(kill.active)


class B8DemoStreamAndReconciliationTests(unittest.TestCase):
    def test_reconciliation_detects_nonflat_or_open_orders(self):
        class Rest:
            def positions(self):
                return [{"symbol": "BTCUSDT", "positionAmt": "0.001"}]
            def open_orders(self):
                return [{"symbol": "ETHUSDT", "clientOrderId": "synthetic-order"}]
        result = DemoPositionReconciler(Rest()).reconcile(require_flat=True)
        self.assertEqual(result.status, "FAIL")
        self.assertFalse(result.flat)

    def test_user_stream_deduplicates_and_never_exposes_listen_key_in_event(self):
        payload = json.dumps({"e": "ORDER_TRADE_UPDATE", "E": 1,
                              "o": {"i": 2, "t": 3, "X": "FILLED", "c": "b8-id"}})
        connection = FakeConnection((payload, payload))
        class Rest:
            keepalives = 0
            closed = 0
            def start_listen_key(self): return "synthetic-listen-key"
            def keepalive_listen_key(self): self.keepalives += 1
            def close_listen_key(self): self.closed += 1
        rest = Rest()
        stream = DemoUserDataStream(
            rest, FlatReconciler(), connection_factory=lambda _url: connection)
        stream.connect()
        first = stream.receive()
        second = stream.receive()
        self.assertEqual(first["e"], "ORDER_TRADE_UPDATE")
        self.assertIsNone(second)
        self.assertNotIn("listen", json.dumps(first).lower())
        stream.keepalive()
        stream.close()
        self.assertEqual((rest.keepalives, rest.closed), (1, 1))

    def test_user_stream_reconnects_and_reconciles_rest(self):
        connections = [FakeConnection(), FakeConnection()]
        class Rest:
            def start_listen_key(self): return "synthetic-listen-key"
            def keepalive_listen_key(self): pass
            def close_listen_key(self): pass
        class Reconciler(FlatReconciler):
            calls = 0
            def reconcile(self, *, require_flat=False):
                self.calls += 1
                return super().reconcile(require_flat=require_flat)
        reconciler = Reconciler()
        stream = DemoUserDataStream(
            Rest(), reconciler, connection_factory=lambda _url: connections.pop(0))
        stream.connect()
        first = stream.connection
        result = stream.reconnect()
        self.assertTrue(first.closed)
        self.assertTrue(stream.healthy)
        self.assertEqual(stream.generation, 2)
        self.assertEqual(reconciler.calls, 1)
        self.assertEqual(result.status, "PASS")
        stream.close()


class B8OperationalGuardTests(unittest.TestCase):
    def test_rotation_before_twenty_four_hours(self):
        now = [0.0]
        feed = PublicMainnetMarketData(connection_factory=lambda _url: FakeConnection(),
                                       monotonic=lambda: now[0])
        feed.connect()
        now[0] = 85_800.0
        self.assertTrue(feed.rotation_due())

    def test_stale_and_kill_switch_block_risk_increase(self):
        with tempfile.TemporaryDirectory() as temp:
            kill = KillSwitch(Path(temp) / "kill.json")
            risk = RiskEngine(kill)
            with self.assertRaisesRegex(RiskError, "STALE_DATA"):
                risk.authorize(symbol="BTCUSDT", notional=Decimal("1"),
                               risk_increasing=True, stale=True, gap_open=False)
            kill.activate("TEST")
            with self.assertRaisesRegex(RiskError, "KILL_SWITCH_ACTIVE"):
                risk.authorize(symbol="BTCUSDT", notional=Decimal("1"),
                               risk_increasing=True, stale=False, gap_open=False)

    def test_single_instance_lock(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first = LocalRuntimeSupervisor(root / "runtime.lock", root / "one.json")
            second = LocalRuntimeSupervisor(root / "runtime.lock", root / "two.json")
            first.acquire()
            try:
                with self.assertRaises(SupervisorError):
                    second.acquire()
            finally:
                first.close()

    def test_no_mainnet_execution_adapter_exists_and_gate_budgets_remain_sealed(self):
        package = Path(__file__).resolve().parents[1] / "b8realtime"
        names = {item.name for item in package.glob("*.py")}
        self.assertNotIn("mainnet_orders.py", names)
        document = cfg.load_config()
        for field in ("validation_consumption_allowed", "test_consumption_allowed",
                      "oos_consumption_allowed"):
            self.assertFalse(document["authorizations"][field])

    def test_cli_explicitly_rejects_prohibited_modes_and_flags(self):
        from b8realtime.cli import main
        for arguments in (["--mode", "live"], ["--mode", "mainnet-trading"],
                          ["--real-money"], ["--production-orders"],
                          ["--mainnet-api-key"]):
            with self.assertRaises(SystemExit):
                main(arguments)


if __name__ == "__main__":
    unittest.main()
