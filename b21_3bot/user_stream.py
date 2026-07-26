"""Authenticated Binance Futures Demo user stream and exact-once events."""
from __future__ import annotations

import hashlib
import json
import queue
import random
import threading
import time
from collections import deque
from decimal import Decimal

from .config import (
    DEMO_WS, assert_authenticated_websocket, canonical_json_bytes)
from .state import Journal


class UserStreamError(RuntimeError):
    pass


class UserStreamStale(UserStreamError):
    pass


class ListenKeyExpired(UserStreamError):
    pass


def _dec(value, default="0") -> Decimal:
    try:
        return Decimal(str(value if value not in (None, "") else default))
    except Exception as exc:
        raise UserStreamError("invalid numeric user-stream field") from exc


def _text(value) -> str:
    return format(_dec(value), "f")


def _event_id(message: dict) -> str:
    event_type = str(message.get("e", "UNKNOWN"))
    payload = dict(message)
    payload.pop("listenKey", None)
    digest = hashlib.sha256(canonical_json_bytes(payload)).hexdigest()
    return f"auth-{event_type.lower()}-{digest[:28]}"


class BoundedDeduper:
    def __init__(self, maximum=100_000) -> None:
        self.maximum = int(maximum)
        self.order: deque[str] = deque()
        self.values: set[str] = set()

    def add(self, event_id: str) -> bool:
        if event_id in self.values:
            return False
        self.values.add(event_id)
        self.order.append(event_id)
        while len(self.order) > self.maximum:
            self.values.discard(self.order.popleft())
        return True

    def __len__(self) -> int:
        return len(self.order)


class UserEventProcessor:
    """Convert Binance events to durable, idempotent economic deltas."""

    def __init__(self, journal: Journal, *, now_ms=None,
                 dedupe_maximum=100_000) -> None:
        self.journal = journal
        self.now_ms = now_ms or (lambda: time.time_ns() // 1_000_000)
        self.deduper = BoundedDeduper(dedupe_maximum)
        self.order_cumulative: dict[str, dict[str, Decimal]] = {}
        self.last_event_time: dict[str, int] = {}
        self.processed = 0
        self.duplicates = 0
        self.out_of_order = 0
        self.last_event_id: str | None = None

    def process(self, message: dict) -> list[dict]:
        if not isinstance(message, dict):
            raise UserStreamError("user-stream message must be an object")
        kind = str(message.get("e", ""))
        if kind not in {
            "ORDER_TRADE_UPDATE",
            "ACCOUNT_UPDATE",
            "ALGO_UPDATE",
            "ACCOUNT_CONFIG_UPDATE",
            "listenKeyExpired",
            "CONDITIONAL_ORDER_TRIGGER_REJECT",
        }:
            return []
        event_id = _event_id(message)
        if (
            event_id in self.journal.event_ids
            or not self.deduper.add(event_id)
        ):
            self.duplicates += 1
            return []
        event_time = int(message.get("E") or message.get("T") or self.now_ms())
        prior = self.last_event_time.get(kind, -1)
        if event_time < prior:
            self.out_of_order += 1
        else:
            self.last_event_time[kind] = event_time
        events = self._convert(kind, message, event_id)
        self.journal.append(
            "AUTHENTICATED", event_id, event_time, {
                "event_type": kind,
                "transaction_time_ms": int(message.get("T") or 0),
                "normalized_events": events,
            })
        self.processed += 1
        self.last_event_id = event_id
        return events

    def _convert(self, kind: str, message: dict,
                 event_id: str) -> list[dict]:
        if kind == "ORDER_TRADE_UPDATE":
            return self._order_update(message.get("o") or {}, event_id)
        if kind == "ACCOUNT_UPDATE":
            return self._account_update(message.get("a") or {}, event_id)
        if kind == "ALGO_UPDATE":
            return self._algo_update(message.get("o") or {}, event_id)
        if kind == "ACCOUNT_CONFIG_UPDATE":
            return [{
                "kind": "ACCOUNT_CONFIG_CHANGED",
                "event_id": event_id,
                "account_config": message.get("ac"),
                "account_info": message.get("ai"),
            }]
        if kind == "CONDITIONAL_ORDER_TRIGGER_REJECT":
            return [{
                "kind": "REJECTED",
                "event_id": event_id,
                "domain": "ALGO",
                "details": dict(message.get("or") or {}),
            }]
        return [{
            "kind": "LISTEN_KEY_EXPIRED",
            "event_id": event_id,
        }]

    def _order_update(self, order: dict, event_id: str) -> list[dict]:
        client_id = str(order.get("c") or order.get("clientOrderId") or "")
        order_id = str(order.get("i") or order.get("orderId") or "")
        key = order_id or client_id
        if not key:
            raise UserStreamError("order update lacks identity")
        status = str(order.get("X") or order.get("status") or "")
        execution = str(order.get("x") or order.get("executionType") or "")
        cumulative_quantity = _dec(
            order.get("z", order.get("executedQty", "0")))
        cumulative_quote = _dec(
            order.get("Z", order.get("cumQuote", "0")))
        commission_delta = abs(_dec(order.get("n", "0")))
        realized_delta = _dec(order.get("rp", "0"))
        previous = self.order_cumulative.setdefault(key, {
            "quantity": Decimal("0"),
            "quote": Decimal("0"),
            "commission": Decimal("0"),
            "realized": Decimal("0"),
        })
        if (
            cumulative_quantity < previous["quantity"]
            or cumulative_quote < previous["quote"]
        ):
            return [{
                "kind": "STALE_ORDER_EVENT",
                "event_id": event_id,
                "domain": "NORMAL",
                "client_order_id": client_id,
                "order_id": order_id,
                "observed_cumulative_quantity": _text(
                    cumulative_quantity),
                "accepted_cumulative_quantity": _text(
                    previous["quantity"]),
            }]
        delta_quantity = cumulative_quantity - previous["quantity"]
        delta_quote = cumulative_quote - previous["quote"]
        previous["quantity"] = cumulative_quantity
        previous["quote"] = cumulative_quote
        previous["commission"] += commission_delta
        previous["realized"] += realized_delta
        if status == "FILLED":
            normalized = "FILLED"
        elif status == "PARTIALLY_FILLED" or (
            execution == "TRADE" and delta_quantity > 0
        ):
            normalized = "PARTIAL_FILL"
        elif status == "CANCELED":
            normalized = "CANCELED"
        elif status in {"EXPIRED", "EXPIRED_IN_MATCH"}:
            normalized = "EXPIRED"
        elif status == "REJECTED":
            normalized = "REJECTED"
        else:
            normalized = "ACK"
        values = [{
            "kind": normalized,
            "event_id": event_id,
            "domain": "NORMAL",
            "symbol": str(order.get("s") or order.get("symbol") or ""),
            "side": str(order.get("S") or order.get("side") or ""),
            "client_order_id": client_id,
            "order_id": order_id,
            "status": status,
            "execution_type": execution,
            "delta_quantity": _text(delta_quantity),
            "delta_quote": _text(delta_quote),
            "cumulative_quantity": _text(cumulative_quantity),
            "cumulative_quote": _text(cumulative_quote),
            "last_fill_price": _text(order.get("L", "0")),
            "average_price": _text(order.get("ap", "0")),
            "commission_delta": _text(commission_delta),
            "commission_cumulative": _text(previous["commission"]),
            "realized_pnl_delta": _text(realized_delta),
            "realized_pnl_cumulative": _text(previous["realized"]),
            "commission_asset": order.get("N"),
            "reduce_only": bool(order.get("R", order.get("reduceOnly", False))),
        }]
        if commission_delta:
            values.append({
                "kind": "COMMISSION",
                "event_id": event_id,
                "order_id": order_id,
                "asset": order.get("N"),
                "amount": _text(commission_delta),
            })
        if realized_delta:
            values.append({
                "kind": "REALIZED_PNL",
                "event_id": event_id,
                "order_id": order_id,
                "amount": _text(realized_delta),
            })
        return values

    @staticmethod
    def _account_update(account: dict, event_id: str) -> list[dict]:
        reason = str(account.get("m", ""))
        values = []
        for position in account.get("P") or []:
            values.append({
                "kind": "POSITION_CHANGED",
                "event_id": event_id,
                "reason": reason,
                "symbol": str(position.get("s", "")),
                "position_side": str(position.get("ps", "BOTH")),
                "quantity": _text(position.get("pa", "0")),
                "entry_price": _text(position.get("ep", "0")),
                "break_even_price": _text(position.get("bep", "0")),
                "realized_pnl": _text(position.get("cr", "0")),
                "unrealized_pnl": _text(position.get("up", "0")),
                "margin_type": str(position.get("mt", "")),
            })
        if reason == "FUNDING_FEE":
            symbols = [
                str(position.get("s", ""))
                for position in account.get("P") or []
                if str(position.get("s", ""))
            ]
            for balance in account.get("B") or []:
                change = _dec(balance.get("bc", "0"))
                if change:
                    values.append({
                        "kind": "FUNDING",
                        "event_id": event_id,
                        "asset": str(balance.get("a", "")),
                        "amount": _text(change),
                        "symbols": symbols,
                    })
        if not values:
            values.append({
                "kind": "ACCOUNT_CHANGED",
                "event_id": event_id,
                "reason": reason,
            })
        return values

    @staticmethod
    def _algo_update(order: dict, event_id: str) -> list[dict]:
        status = str(
            order.get("X")
            or order.get("algoStatus")
            or order.get("status")
            or "")
        mapping = {
            "NEW": "ACK",
            "WORKING": "ACK",
            "TRIGGERING": "ALGO_TRIGGERED",
            "TRIGGERED": "ALGO_TRIGGERED",
            "FINISHED": "ALGO_FINISHED",
            "CANCELED": "CANCELED",
            "CANCELLED": "CANCELED",
            "EXPIRED": "EXPIRED",
            "REJECTED": "REJECTED",
        }
        return [{
            "kind": mapping.get(status, "ACK"),
            "event_id": event_id,
            "domain": "ALGO",
            "symbol": str(order.get("s") or order.get("symbol") or ""),
            "side": str(order.get("S") or order.get("side") or ""),
            "client_algo_id": str(
                order.get("caid")
                or order.get("c")
                or order.get("clientAlgoId")
                or ""),
            "algo_id": str(
                order.get("aid")
                or order.get("i")
                or order.get("algoId")
                or ""),
            "actual_order_id": str(
                order.get("ai") or order.get("actualOrderId") or ""),
            "status": status,
            "order_type": str(
                order.get("o") or order.get("orderType") or ""),
            "quantity": _text(
                order.get("q", order.get("quantity", "0"))),
            "reduce_only": bool(
                order.get("R", order.get("reduceOnly", False))),
            "reject_reason": str(
                order.get("rm") or order.get("rejectReason") or ""),
        }]

    def snapshot(self) -> dict:
        return {
            "order_cumulative": {
                key: {name: _text(value) for name, value in row.items()}
                for key, row in self.order_cumulative.items()
            },
            "last_event_time": dict(self.last_event_time),
            "processed": self.processed,
            "duplicates": self.duplicates,
            "out_of_order": self.out_of_order,
            "last_event_id": self.last_event_id,
            "dedupe_size": len(self.deduper),
        }

    def restore(self, value: dict) -> None:
        self.order_cumulative = {
            key: {name: _dec(amount) for name, amount in row.items()}
            for key, row in (value.get("order_cumulative") or {}).items()
        }
        self.last_event_time = {
            str(key): int(timestamp)
            for key, timestamp in (
                value.get("last_event_time") or {}).items()
        }
        self.processed = int(value.get("processed", 0))
        self.duplicates = int(value.get("duplicates", 0))
        self.out_of_order = int(value.get("out_of_order", 0))
        self.last_event_id = value.get("last_event_id")


class AuthenticatedStream:
    """Background listen-key stream with keepalive and REST reconciliation."""

    def __init__(self, rest, processor: UserEventProcessor, *,
                 connection_factory=None, reconcile_callback=None,
                 wall_time=None, monotonic=None, sleep=None,
                 keepalive_seconds=45 * 60,
                 stale_seconds=90,
                 queue_maximum=10_000) -> None:
        self.rest = rest
        self.processor = processor
        self.connection_factory = connection_factory or self._factory
        self.reconcile_callback = reconcile_callback
        self.wall_time = wall_time or time.time
        self.monotonic = monotonic or time.monotonic
        self.sleep = sleep or time.sleep
        self.keepalive_seconds = float(keepalive_seconds)
        self.stale_seconds = float(stale_seconds)
        self.queue: queue.Queue[dict] = queue.Queue(maxsize=queue_maximum)
        self.connection = None
        self.listen_key: str | None = None
        self.generation = 0
        self.connected_at = 0.0
        self.last_io_at = 0.0
        self.last_keepalive_at = 0.0
        self.reconnects = 0
        self.reconciliations = 0
        self.dropped_events = 0
        self.last_error: str | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @staticmethod
    def _factory(url: str):
        import websocket
        connection = websocket.create_connection(
            url, timeout=5, enable_multithread=True)
        connection.settimeout(1)
        return connection

    def connect(self, *, recovery=False) -> None:
        self.listen_key = str(self.rest.create_listen_key())
        if len(self.listen_key) < 8:
            raise UserStreamError("invalid listen key response")
        url = f"{DEMO_WS}/private/ws/{self.listen_key}"
        assert_authenticated_websocket(url)
        self.connection = self.connection_factory(url)
        self.generation += 1
        self.connected_at = self.monotonic()
        self.last_io_at = self.connected_at
        self.last_keepalive_at = self.connected_at
        if recovery and self.reconcile_callback:
            self.reconcile_callback()
            self.reconciliations += 1

    def _keepalive(self) -> None:
        if (
            self.monotonic() - self.last_keepalive_at
            >= self.keepalive_seconds
        ):
            self.rest.keepalive_listen_key()
            self.last_keepalive_at = self.monotonic()
            self.last_io_at = self.last_keepalive_at

    def _ping(self) -> None:
        if self.connection is not None and hasattr(self.connection, "ping"):
            self.connection.ping("b21-3")
            self.last_io_at = self.monotonic()

    def poll_once(self) -> list[dict]:
        if self.connection is None:
            self.connect(recovery=self.generation > 0)
        self._keepalive()
        if self.monotonic() - self.connected_at >= 23 * 3600:
            raise UserStreamError("PROACTIVE_AUTH_RECONNECT")
        try:
            raw = self.connection.recv()
        except Exception as exc:
            is_timeout = isinstance(exc, (TimeoutError, OSError)) or (
                type(exc).__name__ in {
                    "WebSocketTimeoutException", "TimeoutError",
                    "socket.timeout",
                }
            )
            if not is_timeout:
                raise
            self._ping()
            if self.monotonic() - self.last_io_at > self.stale_seconds:
                raise UserStreamStale(
                    "authenticated stream stale") from exc
            return []
        if raw in (None, ""):
            self._ping()
            return []
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        message = json.loads(raw)
        self.last_io_at = self.monotonic()
        events = self.processor.process(message)
        if any(row["kind"] == "LISTEN_KEY_EXPIRED" for row in events):
            raise ListenKeyExpired("listen key expired")
        return events

    def reconnect(self, attempt: int) -> None:
        self.close_connection(close_key=False)
        delay = min(30.0, 2 ** max(0, int(attempt)))
        delay *= 1 + random.SystemRandom().uniform(-0.2, 0.2)
        self.sleep(max(0.05, delay))
        self.connect(recovery=True)
        self.reconnects += 1

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run, name="b21-3-user-stream", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        attempt = 0
        while not self._stop.is_set():
            try:
                events = self.poll_once()
                attempt = 0
                for event in events:
                    try:
                        self.queue.put(event, timeout=0.1)
                    except queue.Full:
                        self.dropped_events += 1
                        raise UserStreamError(
                            "authenticated event queue overflow")
            except Exception as exc:
                self.last_error = type(exc).__name__
                attempt += 1
                if self._stop.is_set():
                    break
                try:
                    self.reconnect(attempt)
                except Exception as reconnect_exc:
                    self.last_error = type(reconnect_exc).__name__

    def drain(self, maximum=1000) -> list[dict]:
        values = []
        for _ in range(int(maximum)):
            try:
                values.append(self.queue.get_nowait())
            except queue.Empty:
                break
        return values

    def close_connection(self, *, close_key=True) -> None:
        connection, self.connection = self.connection, None
        if connection is not None:
            try:
                connection.close()
            except Exception:
                pass
        if close_key and self.listen_key:
            try:
                self.rest.close_listen_key()
            except Exception:
                pass
        self.listen_key = None

    def stop(self, timeout=10) -> None:
        self._stop.set()
        self.close_connection()
        if self._thread:
            self._thread.join(timeout=float(timeout))

    def health(self) -> dict:
        now = self.monotonic()
        return {
            "connected": self.connection is not None,
            "generation": self.generation,
            "listen_key_present": bool(self.listen_key),
            "listen_key_redacted": True,
            "last_io_age_seconds": (
                max(0.0, now - self.last_io_at)
                if self.last_io_at else None),
            "last_keepalive_age_seconds": (
                max(0.0, now - self.last_keepalive_at)
                if self.last_keepalive_at else None),
            "reconnects": self.reconnects,
            "reconciliations": self.reconciliations,
            "queue_size": self.queue.qsize(),
            "dropped_events": self.dropped_events,
            "last_error": self.last_error,
            "last_authenticated_event_id":
                self.processor.last_event_id,
        }
