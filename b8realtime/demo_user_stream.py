"""User data stream Binance Demo con renovación, dedup y reconciliación REST."""
from __future__ import annotations

import json
import time

from . import config as cfg
from .journal import redact


class DemoUserStreamError(RuntimeError):
    pass


ALLOWED_EVENTS = frozenset({
    "ORDER_TRADE_UPDATE", "ACCOUNT_UPDATE", "listenKeyExpired", "MARGIN_CALL",
})
TERMINAL_ORDER_STATUSES = frozenset({"FILLED", "CANCELED", "EXPIRED", "REJECTED"})


def event_identity(event: dict) -> tuple:
    kind = event.get("e")
    if kind == "ORDER_TRADE_UPDATE":
        order = event.get("o", {})
        return (kind, event.get("E"), order.get("i"), order.get("t"), order.get("X"))
    if kind == "ACCOUNT_UPDATE":
        return (kind, event.get("E"), event.get("T"), event.get("a", {}).get("m"))
    return (kind, event.get("E"))


class DemoUserDataStream:
    keepalive_interval_seconds = 45 * 60

    def __init__(self, rest_client, reconciler, *, writer=None,
                 connection_factory=None, monotonic=None) -> None:
        self.rest = rest_client
        self.reconciler = reconciler
        self.writer = writer
        self.connection_factory = connection_factory or self._default_factory
        self.monotonic = monotonic or time.monotonic
        self._listen_key = None
        self.connection = None
        self.generation = 0
        self.healthy = False
        self.expired = False
        self._last_keepalive = 0.0
        self._seen = set()
        self._orders = {}

    @staticmethod
    def _default_factory(url: str):
        import websocket
        return websocket.create_connection(url, timeout=30, enable_multithread=True)

    def connect(self) -> None:
        if self._listen_key is None or self.expired:
            self._listen_key = self.rest.start_listen_key()
            self.expired = False
        url = cfg.DEMO_WS_BASE + "/ws/" + self._listen_key
        cfg.assert_endpoint(url, authenticated=True, websocket=True)
        self.connection = self.connection_factory(url)
        self.generation += 1
        self.healthy = True
        self._last_keepalive = self.monotonic()

    def keepalive_due(self) -> bool:
        return self.monotonic() - self._last_keepalive >= self.keepalive_interval_seconds

    def keepalive(self) -> None:
        self.rest.keepalive_listen_key()
        self._last_keepalive = self.monotonic()

    def receive(self) -> dict | None:
        if not self.healthy or self.connection is None:
            raise DemoUserStreamError("Demo user stream is not healthy")
        if self.keepalive_due():
            self.keepalive()
        try:
            raw = self.connection.recv()
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8")
            event = json.loads(raw)
        except Exception as exc:
            self.healthy = False
            raise DemoUserStreamError(f"Demo user stream receive failed: {type(exc).__name__}") from None
        if not isinstance(event, dict) or event.get("e") not in ALLOWED_EVENTS:
            raise DemoUserStreamError("unexpected Demo user data event")
        identity = event_identity(event)
        if identity in self._seen:
            return None
        self._seen.add(identity)
        kind = event["e"]
        if kind == "listenKeyExpired":
            self.expired = True
            self.healthy = False
        elif kind == "ORDER_TRADE_UPDATE":
            order = event.get("o", {})
            client_id = order.get("c")
            if isinstance(client_id, str):
                self._orders[client_id] = redact(order)
        if self.writer is not None:
            target = "account_snapshots.jsonl" if kind == "ACCOUNT_UPDATE" else "reconciliation.jsonl"
            self.writer.append_jsonl(target, {"source": "DEMO_USER_STREAM", "event": redact(event)})
        return redact(event)

    def order_update(self, client_order_id: str) -> dict | None:
        value = self._orders.get(client_order_id)
        return dict(value) if value is not None else None

    def wait_for_order(self, client_order_id: str, *, timeout_seconds: float = 30.0) -> dict | None:
        deadline = self.monotonic() + float(timeout_seconds)
        while self.monotonic() < deadline:
            cached = self.order_update(client_order_id)
            if cached is not None and cached.get("X") in TERMINAL_ORDER_STATUSES:
                return cached
            self.receive()
        return self.order_update(client_order_id)

    def reconnect(self):
        self._close_socket()
        self.connect()
        result = self.reconciler.reconcile(require_flat=False)
        if self.writer is not None:
            self.writer.append_jsonl("reconciliation.jsonl", {
                "source": "REST_AFTER_USER_STREAM_RECONNECT", **result.to_record(),
            })
        return result

    def _close_socket(self) -> None:
        connection, self.connection = self.connection, None
        if connection is not None:
            try:
                connection.close()
            except Exception:
                pass
        self.healthy = False

    def close(self) -> None:
        self._close_socket()
        if self._listen_key is not None:
            try:
                self.rest.close_listen_key()
            finally:
                self._listen_key = None
                self.expired = False
