"""WebSocket público 15m multi-símbolo para el bot B13 (allowlist B8, sin firma)."""
from __future__ import annotations

import json
import random
import threading
import time

from b8realtime import config as b8cfg

from .events15 import Bar15, parse_ws_kline_15m


class StreamError(RuntimeError):
    pass


class MultiSymbolStream15:
    """Suscripción kline_15m para el universo activo; velas abiertas = heartbeat."""

    url = b8cfg.MAINNET_MARKET_WS
    source_name = "PUBLIC_MAINNET_WEBSOCKET_15M"

    def __init__(self, symbols, *, rotation_seconds: int = 85_800,
                 connection_factory=None, monotonic=None, wall_time=None,
                 sleep=None, jitter_source=None) -> None:
        self.symbols = tuple(sorted(symbols))
        if not (1 <= len(self.symbols) <= 16):
            raise StreamError("el stream B13 admite de 1 a 16 símbolos")
        self.rotation_seconds = int(rotation_seconds)
        self.connection_factory = connection_factory or self._default_factory
        self.monotonic = monotonic or time.monotonic
        self.wall_time = wall_time or time.time
        self.sleep = sleep or time.sleep
        self.jitter_source = jitter_source or random.SystemRandom().uniform
        self.connection = None
        self.connection_generation = 0
        self.connected_at = 0.0
        self.reconnect_count = 0
        self.last_message_monotonic = None
        self.last_heartbeat_ms = {s: None for s in self.symbols}
        self._force_reconnect = threading.Event()

    @staticmethod
    def _default_factory(url: str):
        import websocket
        return websocket.create_connection(url, timeout=30, enable_multithread=True)

    @property
    def streams(self) -> list[str]:
        return [f"{s.lower()}@kline_15m" for s in self.symbols]

    def connect(self) -> None:
        b8cfg.assert_endpoint(self.url, authenticated=False, websocket=True)
        self.connection = self.connection_factory(self.url)
        self.connection_generation += 1
        self.connected_at = self.monotonic()
        request = {"method": "SUBSCRIBE", "params": self.streams,
                   "id": f"b13-sub-{self.connection_generation}"}
        self.connection.send(json.dumps(request, sort_keys=True, separators=(",", ":")))
        self._force_reconnect.clear()

    def close(self) -> None:
        connection, self.connection = self.connection, None
        if connection is not None:
            try:
                connection.close()
            except Exception:
                pass

    def request_local_reconnect(self) -> None:
        self._force_reconnect.set()

    def rotation_due(self) -> bool:
        return self.connection is not None and (
            self._force_reconnect.is_set()
            or self.monotonic() - self.connected_at >= self.rotation_seconds)

    def receive(self) -> Bar15 | None:
        """Bar15 cerrada, o None (heartbeat/ack). Lanza StreamError si cae la conexión."""
        if self.connection is None:
            raise StreamError("stream no conectado")
        if self.rotation_due():
            raise StreamError("PROACTIVE_ROTATION")
        try:
            raw = self.connection.recv()
        except Exception as exc:
            raise StreamError(f"websocket receive failed: {type(exc).__name__}") from None
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        try:
            message = json.loads(raw)
        except (UnicodeError, ValueError, TypeError):
            raise StreamError("payload no es JSON válido") from None
        if not isinstance(message, dict):
            raise StreamError("payload no es objeto")
        if message.get("result") is None and "id" in message:
            return None
        self.last_message_monotonic = self.monotonic()
        data = message.get("data", message)
        if isinstance(data, dict) and data.get("e") == "kline":
            k = data.get("k", {})
            symbol = str(k.get("s", "")).upper()
            if symbol in self.last_heartbeat_ms:
                self.last_heartbeat_ms[symbol] = int(
                    data.get("E", self.wall_time() * 1000))
        bar = parse_ws_kline_15m(message, allowed_symbols=self.symbols,
                                 generation=self.connection_generation,
                                 now_wall_ms=int(self.wall_time() * 1000))
        return bar

    def reconnect_delay(self, attempt: int, *, initial=1.0, maximum=30.0,
                        jitter_fraction=0.20) -> float:
        base = min(float(maximum), float(initial) * (2 ** max(0, int(attempt))))
        jitter = self.jitter_source(-jitter_fraction, jitter_fraction)
        return max(0.0, base * (1.0 + jitter))

    def reconnect(self, attempt: int) -> None:
        self.close()
        self.sleep(self.reconnect_delay(attempt))
        self.connect()
        self.reconnect_count += 1
