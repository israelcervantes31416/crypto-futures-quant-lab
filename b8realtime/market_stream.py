"""WebSocket público con resuscripción, generaciones y rotación preventiva."""
from __future__ import annotations

import json
import random
import threading
import time

from . import config as cfg
from .events import EventRejected, EventSequenceGuard, MarketEvent, parse_kline_message


class MarketStreamError(RuntimeError):
    pass


class PublicMainnetMarketData:
    """Única implementación mainnet: market data público sin credenciales."""
    url = cfg.MAINNET_MARKET_WS
    source_name = "PUBLIC_MAINNET_WEBSOCKET"

    def __init__(self, *, symbols=("BTCUSDT", "ETHUSDT"), max_age_ms=180_000,
                 rotation_seconds=85_800, connection_factory=None,
                 monotonic=None, wall_time=None, sleep=None, jitter_source=None) -> None:
        self.symbols = tuple(symbols)
        if self.symbols != ("BTCUSDT", "ETHUSDT"):
            raise MarketStreamError("B8 v1 symbols are frozen to BTCUSDT/ETHUSDT")
        self.max_age_ms = int(max_age_ms)
        self.rotation_seconds = int(rotation_seconds)
        self.connection_factory = connection_factory or self._default_factory
        self.monotonic = monotonic or time.monotonic
        self.wall_time = wall_time or time.time
        self.sleep = sleep or time.sleep
        self.jitter_source = jitter_source or random.SystemRandom().uniform
        self.connection = None
        self.connection_generation = 0
        self.local_sequence = 0
        self.connected_at = 0.0
        self.reconnect_count = 0
        self.subscription_count = 0
        self.last_closed_receive_monotonic = None
        self._force_reconnect = threading.Event()
        self.guard = EventSequenceGuard(list(self.symbols))

    @staticmethod
    def _default_factory(url: str):
        import websocket
        return websocket.create_connection(url, timeout=30, enable_multithread=True)

    @property
    def streams(self) -> list[str]:
        return [f"{symbol.lower()}@kline_1m" for symbol in self.symbols]

    def connect(self) -> None:
        cfg.assert_endpoint(self.url, authenticated=False, websocket=True)
        self.connection = self.connection_factory(self.url)
        self.connection_generation += 1
        self.guard.start_generation(self.connection_generation)
        self.connected_at = self.monotonic()
        request = {"method": "SUBSCRIBE", "params": self.streams,
                   "id": f"b8-sub-{self.connection_generation}"}
        self.connection.send(json.dumps(request, sort_keys=True, separators=(",", ":")))
        self.subscription_count += 1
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

    def _decode(self, raw) -> dict:
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        try:
            message = json.loads(raw)
        except (UnicodeError, ValueError, TypeError):
            raise MarketStreamError("websocket payload is not valid JSON") from None
        if not isinstance(message, dict):
            raise MarketStreamError("websocket payload is not an object")
        return message

    def receive(self) -> MarketEvent | None:
        if self.connection is None:
            raise MarketStreamError("market stream is not connected")
        if self.rotation_due():
            raise MarketStreamError("PROACTIVE_ROTATION")
        try:
            raw = self.connection.recv()
        except Exception as exc:
            raise MarketStreamError(f"websocket receive failed: {type(exc).__name__}") from None
        message = self._decode(raw)
        if message.get("result") is None and "id" in message:
            return None
        self.local_sequence += 1
        event = parse_kline_message(
            message, allowed_symbols=self.symbols,
            generation=self.connection_generation, sequence=self.local_sequence,
            source=self.source_name, max_age_ms=self.max_age_ms,
            now_wall_ms=int(self.wall_time() * 1000))
        if event is not None:
            self.last_closed_receive_monotonic = self.monotonic()
        return event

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


class DemoMarketData(PublicMainnetMarketData):
    """Market data público de Demo; nunca usa API key ni firma."""
    url = cfg.DEMO_WS_BASE + "/market/stream"
    source_name = "DEMO_MARKET_WEBSOCKET"
