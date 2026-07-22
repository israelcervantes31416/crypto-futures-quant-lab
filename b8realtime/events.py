"""Eventos realtime inmutables y validación causal de klines cerradas."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import hashlib
import json
import time

ONE_MINUTE_MS = 60_000
FIFTEEN_MINUTES_MS = 900_000


class EventRejected(ValueError):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _decimal(value, label: str, *, positive: bool = False,
             nonnegative: bool = False) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise EventRejected(f"INVALID_{label.upper()}") from None
    if not result.is_finite():
        raise EventRejected(f"NONFINITE_{label.upper()}")
    if positive and result <= 0:
        raise EventRejected(f"NONPOSITIVE_{label.upper()}")
    if nonnegative and result < 0:
        raise EventRejected(f"NEGATIVE_{label.upper()}")
    return result


def decimal_text(value: Decimal) -> str:
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def payload_sha256(payload: dict) -> str:
    data = json.dumps(payload, sort_keys=True, ensure_ascii=True,
                      separators=(",", ":"), allow_nan=False).encode("ascii")
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class MarketEvent:
    exchange_event_time_ms: int
    bar_open_time_ms: int
    bar_close_time_ms: int
    receive_monotonic_ns: int
    symbol: str
    interval: str
    closed: bool
    source: str
    connection_generation: int
    local_sequence: int
    payload_hash: str
    open: str
    high: str
    low: str
    close: str
    volume: str

    def to_record(self) -> dict:
        return {
            "exchange_event_time_ms": self.exchange_event_time_ms,
            "bar_open_time_ms": self.bar_open_time_ms,
            "bar_close_time_ms": self.bar_close_time_ms,
            "receive_monotonic_ns": self.receive_monotonic_ns,
            "symbol": self.symbol,
            "interval": self.interval,
            "closed": self.closed,
            "source": self.source,
            "connection_generation": self.connection_generation,
            "local_sequence": self.local_sequence,
            "payload_hash": self.payload_hash,
            "open": self.open, "high": self.high, "low": self.low,
            "close": self.close, "volume": self.volume,
        }


def parse_kline_message(message: dict, *, allowed_symbols: tuple[str, ...] | list[str],
                        generation: int, sequence: int, source: str,
                        receive_monotonic_ns: int | None = None,
                        now_wall_ms: int | None = None,
                        max_age_ms: int = 180_000,
                        require_closed: bool = True) -> MarketEvent | None:
    raw = message.get("data", message)
    if not isinstance(raw, dict) or raw.get("e") != "kline":
        raise EventRejected("NOT_KLINE")
    kline = raw.get("k")
    if not isinstance(kline, dict):
        raise EventRejected("MISSING_KLINE")
    symbol = str(kline.get("s", raw.get("s", ""))).upper()
    if symbol not in allowed_symbols:
        raise EventRejected("UNAUTHORIZED_SYMBOL")
    interval = kline.get("i")
    if interval != "1m":
        raise EventRejected("UNAUTHORIZED_INTERVAL")
    closed = kline.get("x") is True
    if require_closed and not closed:
        return None
    try:
        event_ms = int(raw["E"])
        open_ms = int(kline["t"])
        close_ms = int(kline["T"])
    except (KeyError, TypeError, ValueError):
        raise EventRejected("INVALID_TIMESTAMP") from None
    if open_ms % ONE_MINUTE_MS != 0 or close_ms != open_ms + ONE_MINUTE_MS - 1:
        raise EventRejected("MISALIGNED_TIMESTAMP")
    current_ms = int(time.time() * 1000) if now_wall_ms is None else int(now_wall_ms)
    if current_ms - close_ms > max_age_ms:
        raise EventRejected("STALE_EVENT")
    if event_ms < open_ms:
        raise EventRejected("EVENT_TIME_REGRESSION")
    o = _decimal(kline.get("o"), "open", positive=True)
    h = _decimal(kline.get("h"), "high", positive=True)
    low = _decimal(kline.get("l"), "low", positive=True)
    c = _decimal(kline.get("c"), "close", positive=True)
    v = _decimal(kline.get("v"), "volume", nonnegative=True)
    if h < max(o, c, low) or low > min(o, c, h):
        raise EventRejected("INVALID_OHLC_RELATION")
    return MarketEvent(
        exchange_event_time_ms=event_ms,
        bar_open_time_ms=open_ms,
        bar_close_time_ms=close_ms,
        receive_monotonic_ns=(time.monotonic_ns() if receive_monotonic_ns is None
                              else int(receive_monotonic_ns)),
        symbol=symbol, interval="1m", closed=closed, source=source,
        connection_generation=int(generation), local_sequence=int(sequence),
        payload_hash=payload_sha256(raw),
        open=decimal_text(o), high=decimal_text(h), low=decimal_text(low),
        close=decimal_text(c), volume=decimal_text(v),
    )


class EventSequenceGuard:
    """Deduplica y rechaza regresiones o eventos de generaciones obsoletas."""
    def __init__(self, symbols: list[str] | tuple[str, ...]) -> None:
        self.last_open = {symbol: None for symbol in symbols}
        self.current_generation = 0
        self.seen: set[tuple[str, int]] = set()

    def start_generation(self, generation: int) -> None:
        if generation <= self.current_generation:
            raise EventRejected("CONNECTION_GENERATION_REGRESSION")
        self.current_generation = generation

    def accept(self, event: MarketEvent, *, allow_gap: bool = False) -> int:
        if event.connection_generation != self.current_generation:
            raise EventRejected("STALE_CONNECTION_EVENT")
        identity = (event.symbol, event.bar_open_time_ms)
        if identity in self.seen:
            raise EventRejected("DUPLICATE_EVENT")
        previous = self.last_open[event.symbol]
        if previous is not None and event.bar_open_time_ms <= previous:
            raise EventRejected("OUT_OF_ORDER_EVENT")
        missing = 0 if previous is None else (
            (event.bar_open_time_ms - previous) // ONE_MINUTE_MS - 1)
        if missing and not allow_gap:
            raise EventRejected("GAP_DETECTED")
        self.seen.add(identity)
        self.last_open[event.symbol] = event.bar_open_time_ms
        return max(0, missing)
