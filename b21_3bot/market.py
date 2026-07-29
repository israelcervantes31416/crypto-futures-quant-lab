"""Direct Binance public REST/WebSocket ingestion and causal market state."""
from __future__ import annotations

import hashlib
import json
import math
import random
import time
from collections import defaultdict, deque
from dataclasses import asdict, dataclass
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .config import (
    PUBLIC_REST, PUBLIC_WS, assert_public_url, assert_public_websocket,
    canonical_json_bytes)

PUBLIC_WS_ENDPOINT = PUBLIC_WS + "/ws"


class MarketError(RuntimeError):
    pass


class RateLimited(MarketError):
    def __init__(self, retry_after: float) -> None:
        self.retry_after = float(retry_after)
        super().__init__(f"public REST rate limited; retry after {self.retry_after}")


class IpBanned(MarketError):
    pass


@dataclass(frozen=True)
class Kline:
    symbol: str
    interval: str
    open_time_ms: int
    close_time_ms: int
    open: float
    high: float
    low: float
    close: float
    volume: float
    quote_volume: float
    taker_buy_base: float
    closed: bool = True


@dataclass(frozen=True)
class PublicEvent:
    event_id: str
    symbol: str
    kind: str
    event_time_ms: int
    received_time_ms: int
    sequence: int
    payload: dict


def _finite(value, default=0.0) -> float:
    try:
        result = float(value)
        return result if math.isfinite(result) else float(default)
    except (TypeError, ValueError):
        return float(default)


def _event_id(kind: str, symbol: str, event_time: int,
              sequence: int, payload: dict) -> str:
    digest = hashlib.sha256(canonical_json_bytes({
        "kind": kind, "symbol": symbol, "event_time": event_time,
        "sequence": sequence, "payload": payload,
    })).hexdigest()
    return f"b211evt-{digest[:26]}"


class EventParser:
    def __init__(self, allowed_symbols) -> None:
        self.allowed_symbols = frozenset(allowed_symbols)
        self.local_sequence = 0

    def parse(self, message: dict, received_time_ms: int) -> PublicEvent | None:
        if not isinstance(message, dict):
            raise MarketError("websocket message must be an object")
        data = message.get("data", message)
        if not isinstance(data, dict):
            raise MarketError("websocket data must be an object")
        if data.get("result") is None and "id" in data:
            return None
        event_type = str(data.get("e", ""))
        symbol = str(data.get("s", "")).upper()
        if not symbol or symbol not in self.allowed_symbols:
            return None
        self.local_sequence += 1
        event_time = int(data.get("E") or data.get("T") or received_time_ms)
        sequence = self.local_sequence
        kind = ""
        payload: dict = {}
        if event_type == "aggTrade":
            sequence = int(data.get("a", sequence))
            kind = "agg_trade"
            payload = {
                "price": _finite(data.get("p")),
                "quantity": _finite(data.get("q")),
                "buyer_maker": bool(data.get("m")),
                "trade_time_ms": int(data.get("T", event_time)),
            }
        elif event_type == "bookTicker":
            sequence = int(data.get("u", sequence))
            kind = "book_ticker"
            payload = {
                "bid_price": _finite(data.get("b")),
                "bid_quantity": _finite(data.get("B")),
                "ask_price": _finite(data.get("a")),
                "ask_quantity": _finite(data.get("A")),
            }
        elif event_type == "markPriceUpdate":
            kind = "mark_price"
            payload = {
                "mark_price": _finite(data.get("p")),
                "index_price": _finite(data.get("i")),
                "funding_rate": _finite(data.get("r")),
                "next_funding_time_ms": int(data.get("T", 0)),
            }
        elif event_type == "kline":
            row = data.get("k") or {}
            interval = str(row.get("i", ""))
            if interval not in {"1m", "15m"}:
                return None
            sequence = int(row.get("t", sequence))
            kind = f"kline_{interval}"
            payload = {
                "open_time_ms": int(row.get("t", 0)),
                "close_time_ms": int(row.get("T", 0)),
                "open": _finite(row.get("o")),
                "high": _finite(row.get("h")),
                "low": _finite(row.get("l")),
                "close": _finite(row.get("c")),
                "volume": _finite(row.get("v")),
                "quote_volume": _finite(row.get("q")),
                "taker_buy_base": _finite(row.get("V")),
                "closed": bool(row.get("x")),
            }
        else:
            return None
        return PublicEvent(
            event_id=_event_id(
                kind, symbol, event_time, sequence, payload),
            symbol=symbol, kind=kind, event_time_ms=event_time,
            received_time_ms=int(received_time_ms), sequence=sequence,
            payload=payload)


class PublicRest:
    def __init__(self, allowed_symbols, *, transport=None, sleep=None,
                 timeout_seconds=15.0, minimum_interval=0.06) -> None:
        self.allowed_symbols = frozenset(allowed_symbols)
        self.transport = transport
        self.sleep = sleep or time.sleep
        self.timeout_seconds = float(timeout_seconds)
        self.minimum_interval = float(minimum_interval)
        self.last_request = 0.0
        self.halted = False

    def _pace(self) -> None:
        wait = self.minimum_interval - (time.monotonic() - self.last_request)
        if wait > 0:
            self.sleep(wait)
        self.last_request = time.monotonic()

    def get(self, path: str, params: dict | None = None):
        if self.halted:
            raise IpBanned("public client halted")
        query = urlencode(params or {})
        url = PUBLIC_REST + path + ("?" + query if query else "")
        assert_public_url(url)
        self._pace()
        try:
            if self.transport is not None:
                response = self.transport(
                    "GET", url, {}, None, self.timeout_seconds)
                if isinstance(response, tuple):
                    status, payload, headers = response
                    if int(status) == 418:
                        self.halted = True
                        raise IpBanned("public REST HTTP 418")
                    if int(status) == 429:
                        raise RateLimited(
                            _finite((headers or {}).get("Retry-After"), 1))
                    if int(status) >= 400:
                        raise MarketError(f"public REST HTTP {status}")
                    return payload
                return response
            request = Request(
                url, method="GET",
                headers={"User-Agent": "b21-3-public/1.0"})
            with urlopen(request, timeout=self.timeout_seconds) as stream:
                return json.loads(stream.read().decode("utf-8"))
        except HTTPError as exc:
            if exc.code == 418:
                self.halted = True
                raise IpBanned("public REST HTTP 418") from None
            if exc.code == 429:
                retry = exc.headers.get("Retry-After") if exc.headers else 1
                raise RateLimited(_finite(retry, 1)) from None
            raise MarketError(f"public REST HTTP {exc.code}") from None
        except (URLError, TimeoutError, OSError, ValueError) as exc:
            raise MarketError(
                f"public REST failure: {type(exc).__name__}") from None

    def _symbol(self, symbol: str) -> None:
        if symbol not in self.allowed_symbols:
            raise MarketError("symbol outside frozen B21.3 universe")

    def server_time(self) -> int:
        return int(self.get("/fapi/v1/time")["serverTime"])

    def exchange_info(self) -> dict:
        return self.get("/fapi/v1/exchangeInfo")

    def ticker_24h(self) -> list[dict]:
        return self.get("/fapi/v1/ticker/24hr")

    def book_ticker(self, symbol: str) -> dict:
        self._symbol(symbol)
        return self.get("/fapi/v1/ticker/bookTicker", {"symbol": symbol})

    def open_interest(self, symbol: str) -> dict:
        self._symbol(symbol)
        return self.get("/fapi/v1/openInterest", {"symbol": symbol})

    def premium_index(self, symbol: str) -> dict:
        self._symbol(symbol)
        return self.get("/fapi/v1/premiumIndex", {"symbol": symbol})

    def premium_indexes(self) -> list[dict]:
        payload = self.get("/fapi/v1/premiumIndex")
        if not isinstance(payload, list):
            raise MarketError("all-symbol premium index must be an array")
        return [
            row for row in payload
            if isinstance(row, dict)
            and str(row.get("symbol")) in self.allowed_symbols
        ]

    def klines(self, symbol: str, interval: str, *, limit=500,
               start_time_ms: int | None = None,
               end_time_ms: int | None = None) -> list:
        self._symbol(symbol)
        if interval not in {"1m", "15m"} or not 1 <= int(limit) <= 1500:
            raise MarketError("unapproved kline request")
        params = {"symbol": symbol, "interval": interval, "limit": int(limit)}
        if start_time_ms is not None:
            params["startTime"] = int(start_time_ms)
        if end_time_ms is not None:
            params["endTime"] = int(end_time_ms)
        return self.get("/fapi/v1/klines", params)

    def causal_backfill(self, symbol: str, interval: str,
                        decision_time_ms: int, *, bars=500) -> list[Kline]:
        raw = self.klines(
            symbol, interval, limit=min(int(bars), 1500),
            end_time_ms=int(decision_time_ms) - 1)
        output = [
            parsed for parsed in (
                parse_rest_kline(symbol, interval, row) for row in raw)
            if parsed.close_time_ms < decision_time_ms]
        return output

    def historical_15m(self, symbol: str, decision_time_ms: int,
                       *, bars=3072) -> list[Kline]:
        self._symbol(symbol)
        remaining = int(bars)
        end = int(decision_time_ms) - 1
        rows: dict[int, Kline] = {}
        while remaining > 0:
            page = self.klines(
                symbol, "15m", limit=min(1500, remaining), end_time_ms=end)
            if not page:
                break
            parsed = [parse_rest_kline(symbol, "15m", row) for row in page]
            for item in parsed:
                if item.close_time_ms < decision_time_ms:
                    rows[item.open_time_ms] = item
            end = min(item.open_time_ms for item in parsed) - 1
            remaining = int(bars) - len(rows)
            if len(page) < min(1500, remaining + len(page)):
                break
        return [rows[key] for key in sorted(rows)][-int(bars):]


def parse_rest_kline(symbol: str, interval: str, row) -> Kline:
    if not isinstance(row, (list, tuple)) or len(row) < 11:
        raise MarketError("invalid REST kline")
    return Kline(
        symbol=symbol, interval=interval,
        open_time_ms=int(row[0]), close_time_ms=int(row[6]),
        open=_finite(row[1]), high=_finite(row[2]),
        low=_finite(row[3]), close=_finite(row[4]),
        volume=_finite(row[5]), quote_volume=_finite(row[7]),
        taker_buy_base=_finite(row[9]), closed=True)


class PublicWebSocket:
    def __init__(self, symbols, *, connection_factory=None,
                 wall_time=None, monotonic=None, sleep=None,
                 jitter=None) -> None:
        self.symbols = tuple(dict.fromkeys(symbols))
        self.connection_factory = connection_factory or self._factory
        self.wall_time = wall_time or time.time
        self.monotonic = monotonic or time.monotonic
        self.sleep = sleep or time.sleep
        self.jitter = jitter or random.SystemRandom().uniform
        self.parser = EventParser(self.symbols)
        self.connection = None
        self.connected_at = 0.0
        self.reconnects = 0
        self.generation = 0

    @staticmethod
    def _factory(url: str):
        import websocket
        return websocket.create_connection(
            url, timeout=30, enable_multithread=True)

    @property
    def streams(self) -> list[str]:
        values: list[str] = []
        for symbol in self.symbols:
            low = symbol.lower()
            values.extend((
                f"{low}@bookTicker",
                f"{low}@markPrice@1s",
                f"{low}@kline_1m",
                f"{low}@kline_15m",
            ))
        for symbol in ("BTCUSDT", "ETHUSDT"):
            if symbol in self.symbols:
                values.append(f"{symbol.lower()}@aggTrade")
        return list(dict.fromkeys(values))

    def connect(self) -> None:
        assert_public_websocket(PUBLIC_WS_ENDPOINT)
        self.connection = self.connection_factory(PUBLIC_WS_ENDPOINT)
        self.generation += 1
        self.connected_at = self.monotonic()
        self.connection.send(json.dumps({
            "method": "SUBSCRIBE",
            "params": self.streams,
            "id": f"b21-3-sub-{self.generation}",
        }, sort_keys=True, separators=(",", ":")))

    def receive(self) -> PublicEvent | None:
        if self.connection is None:
            raise MarketError("public websocket is not connected")
        if self.monotonic() - self.connected_at >= 23 * 3600:
            raise MarketError("PROACTIVE_RECONNECT")
        try:
            raw = self.connection.recv()
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8")
            message = json.loads(raw)
        except Exception as exc:
            raise MarketError(
                f"websocket receive failure: {type(exc).__name__}") from None
        return self.parser.parse(message, int(self.wall_time() * 1000))

    def close(self) -> None:
        current, self.connection = self.connection, None
        if current is not None:
            try:
                current.close()
            except Exception:
                pass

    def reconnect(self, attempt: int) -> None:
        self.close()
        delay = min(30.0, 2 ** max(0, int(attempt)))
        delay *= 1 + self.jitter(-0.2, 0.2)
        self.sleep(max(0.05, delay))
        self.connect()
        self.reconnects += 1


class MarketState:
    def __init__(self, symbols, *, stale_after_ms=45_000) -> None:
        self.symbols = tuple(symbols)
        self.stale_after_ms = int(stale_after_ms)
        self.klines_15m: dict[str, deque[Kline]] = {
            symbol: deque(maxlen=3200) for symbol in self.symbols}
        self.latest: dict[str, dict] = defaultdict(dict)
        self.seen_event_ids: set[str] = set()
        self.seen_event_order: deque[str] = deque()
        self.seen_event_maximum = 100_000
        self.last_sequence: dict[tuple[str, str], int] = {}
        self.last_feed_ms: dict[tuple[str, str], int] = {}
        self.last_event_ms = 0
        self.duplicates = 0
        self.gaps = 0

    def seed(self, symbol: str, rows: list[Kline]) -> None:
        if symbol not in self.klines_15m:
            raise MarketError("seed symbol outside universe")
        ordered = sorted(
            {row.open_time_ms: row for row in rows}.values(),
            key=lambda row: row.open_time_ms)
        series = self.klines_15m[symbol]
        series.clear()
        series.extend(ordered[-3200:])

    def apply(self, event: PublicEvent) -> bool:
        if event.event_id in self.seen_event_ids:
            self.duplicates += 1
            return False
        key = (event.symbol, event.kind)
        previous = self.last_sequence.get(key)
        if (
            previous is not None
            and event.kind == "agg_trade"
            and event.sequence > previous + 1
        ):
            self.gaps += 1
        if previous is not None and event.sequence < previous:
            return False
        self.last_sequence[key] = event.sequence
        self.seen_event_ids.add(event.event_id)
        self.seen_event_order.append(event.event_id)
        while len(self.seen_event_order) > self.seen_event_maximum:
            self.seen_event_ids.discard(self.seen_event_order.popleft())
        self.last_event_ms = max(
            self.last_event_ms, event.received_time_ms)
        self.last_feed_ms[key] = int(event.received_time_ms)
        self.latest[event.symbol].update(event.payload)
        if event.kind == "kline_15m" and event.payload.get("closed"):
            row = Kline(
                symbol=event.symbol, interval="15m",
                open_time_ms=int(event.payload["open_time_ms"]),
                close_time_ms=int(event.payload["close_time_ms"]),
                open=float(event.payload["open"]),
                high=float(event.payload["high"]),
                low=float(event.payload["low"]),
                close=float(event.payload["close"]),
                volume=float(event.payload["volume"]),
                quote_volume=float(event.payload["quote_volume"]),
                taker_buy_base=float(event.payload["taker_buy_base"]),
                closed=True)
            series = self.klines_15m[event.symbol]
            if series and series[-1].open_time_ms == row.open_time_ms:
                series[-1] = row
            elif not series or row.open_time_ms > series[-1].open_time_ms:
                series.append(row)
        return True

    def fresh(self, now_ms: int) -> bool:
        return (
            self.last_event_ms > 0
            and int(now_ms) - self.last_event_ms <= self.stale_after_ms)

    def eligible_symbols(self, slot_ms: int, now_ms: int) -> set[str]:
        """Point-in-time active mask with exact-slot and feed freshness."""
        output = set()
        for symbol, rows in self.klines_15m.items():
            if (
                len(rows) < 2977
                or rows[-1].open_time_ms + 900_000 != int(slot_ms)
            ):
                continue
            recent = list(rows)[-97:]
            if any(
                right.open_time_ms - left.open_time_ms != 900_000
                for left, right in zip(recent, recent[1:])
            ):
                continue
            book_at = self.last_feed_ms.get((symbol, "book_ticker"), 0)
            mark_at = self.last_feed_ms.get((symbol, "mark_price"), 0)
            if (
                int(now_ms) - book_at > self.stale_after_ms
                or int(now_ms) - mark_at > self.stale_after_ms
            ):
                continue
            latest = self.latest.get(symbol, {})
            bid = float(latest.get("bid_price", 0) or 0)
            ask = float(latest.get("ask_price", 0) or 0)
            if (
                bid <= 0 or ask <= bid
                or recent[-1].quote_volume <= 0
                or (ask - bid) / bid > 0.01
            ):
                continue
            output.add(symbol)
        return output

    def snapshot(self) -> dict:
        return {
            "symbols": len(self.symbols),
            "last_event_ms": self.last_event_ms,
            "duplicates": self.duplicates,
            "gaps": self.gaps,
            "seen_event_ids": len(self.seen_event_ids),
            "bars": {
                symbol: len(rows)
                for symbol, rows in self.klines_15m.items()},
        }
