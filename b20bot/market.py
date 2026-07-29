"""Realtime public-market perception, feature state and dynamic universes."""
from __future__ import annotations

import hashlib
import json
import math
import random
import statistics
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from b8realtime import config as b8cfg

from .config import PUBLIC_REST, PUBLIC_WS, assert_public_url
from .types import DataQuality, FeatureSnapshot, MarketEvent

KLINE_INTERVALS = ("1m", "5m", "15m", "1h", "4h")
HORIZON_MS = {
    1: 60_000, 5: 300_000, 15: 900_000, 30: 1_800_000,
    60: 3_600_000, 120: 7_200_000, 240: 14_400_000, 480: 28_800_000,
}


class MarketDataError(RuntimeError):
    pass


class RateLimited(MarketDataError):
    def __init__(self, retry_after: float) -> None:
        super().__init__(f"HTTP 429 retry after {retry_after}")
        self.retry_after = float(retry_after)


class IpBanned(MarketDataError):
    pass


def _float(value, default=0.0) -> float:
    try:
        number = float(value)
        return number if math.isfinite(number) else float(default)
    except (TypeError, ValueError):
        return float(default)


def _event_id(kind: str, symbol: str, event_time: int, sequence: int,
              payload: dict) -> str:
    stable = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(
        f"{kind}|{symbol}|{event_time}|{sequence}|{stable}".encode()).hexdigest()
    return f"b20evt-{digest[:28]}"


class BinanceEventParser:
    """Normalize documented Binance stream payloads without inventing fields."""
    def __init__(self, allowed_symbols: set[str] | None = None) -> None:
        self.allowed_symbols = allowed_symbols
        self.local_sequence = 0

    def parse(self, message: dict, received_time_ms: int) -> MarketEvent | None:
        if not isinstance(message, dict):
            raise MarketDataError("websocket message must be an object")
        data = message.get("data", message)
        if not isinstance(data, dict):
            raise MarketDataError("websocket data must be an object")
        if data.get("result") is None and "id" in data:
            return None
        event_type = str(data.get("e", ""))
        symbol = str(data.get("s", "")).upper()
        if event_type == "forceOrder":
            order = data.get("o") or {}
            symbol = str(order.get("s", "")).upper()
        if not symbol:
            return None
        if self.allowed_symbols is not None and symbol not in self.allowed_symbols:
            return None
        self.local_sequence += 1
        event_time = int(data.get("E") or data.get("T") or received_time_ms)
        kind, sequence, payload = self._normalize(
            event_type, data, self.local_sequence)
        if kind is None:
            return None
        return MarketEvent(
            event_id=_event_id(kind, symbol, event_time, sequence, payload),
            symbol=symbol, kind=kind, event_time_ms=event_time,
            received_time_ms=int(received_time_ms), sequence=sequence,
            source="BINANCE_PUBLIC_WEBSOCKET", payload=payload)

    @staticmethod
    def _normalize(event_type: str, data: dict, local_sequence: int):
        if event_type == "aggTrade":
            sequence = int(data.get("a", local_sequence))
            return "agg_trade", sequence, {
                "price": _float(data.get("p")),
                "quantity": _float(data.get("q")),
                "buyer_maker": bool(data.get("m")),
                "trade_time_ms": int(data.get("T", data.get("E", 0))),
            }
        if event_type == "bookTicker":
            sequence = int(data.get("u", local_sequence))
            return "book_ticker", sequence, {
                "bid_price": _float(data.get("b")),
                "bid_quantity": _float(data.get("B")),
                "ask_price": _float(data.get("a")),
                "ask_quantity": _float(data.get("A")),
            }
        if event_type == "depthUpdate":
            sequence = int(data.get("u", local_sequence))
            return "depth", sequence, {
                "first_update_id": int(data.get("U", sequence)),
                "final_update_id": sequence,
                "previous_update_id": int(data.get("pu", 0)),
                "bids": [[_float(p), _float(q)] for p, q in data.get("b", [])],
                "asks": [[_float(p), _float(q)] for p, q in data.get("a", [])],
            }
        if event_type == "markPriceUpdate":
            return "mark_price", local_sequence, {
                "mark_price": _float(data.get("p")),
                "index_price": _float(data.get("i")),
                "funding_rate": _float(data.get("r")),
                "next_funding_time_ms": int(data.get("T", 0)),
            }
        if event_type == "forceOrder":
            order = data.get("o") or {}
            return "liquidation", local_sequence, {
                "side": str(order.get("S", "")),
                "price": _float(order.get("ap") or order.get("p")),
                "quantity": _float(order.get("z") or order.get("q")),
                "status": str(order.get("X", "")),
            }
        if event_type == "kline":
            kline = data.get("k") or {}
            interval = str(kline.get("i", ""))
            if interval not in KLINE_INTERVALS:
                return None, local_sequence, {}
            sequence = int(kline.get("t", local_sequence))
            return f"kline_{interval}", sequence, {
                "open_time_ms": int(kline.get("t", 0)),
                "close_time_ms": int(kline.get("T", 0)),
                "open": _float(kline.get("o")),
                "high": _float(kline.get("h")),
                "low": _float(kline.get("l")),
                "close": _float(kline.get("c")),
                "volume": _float(kline.get("v")),
                "quote_volume": _float(kline.get("q")),
                "trades": int(kline.get("n", 0)),
                "closed": bool(kline.get("x")),
                "taker_buy_base": _float(kline.get("V")),
            }
        return None, local_sequence, {}


class PublicRest:
    """B20 public-only GET client with strict path/symbol allowlists."""
    def __init__(self, allowed_symbols, *, transport=None, sleep=None,
                 timeout_seconds=10.0, minimum_interval=0.12) -> None:
        self.allowed_symbols = frozenset(allowed_symbols)
        self.transport = transport
        self.sleep = sleep or time.sleep
        self.timeout_seconds = float(timeout_seconds)
        self.minimum_interval = float(minimum_interval)
        self.last_request = 0.0
        self.banned = False
        self.last_headers: dict[str, str] = {}

    def _pace(self) -> None:
        wait = self.minimum_interval - (time.monotonic() - self.last_request)
        if wait > 0:
            self.sleep(wait)
        self.last_request = time.monotonic()

    def get(self, path: str, params: dict | None = None):
        if self.banned:
            raise IpBanned("public REST halted by prior HTTP 418")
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
                    self.last_headers = dict(headers or {})
                    if status == 418:
                        self.banned = True
                        raise IpBanned("public REST HTTP 418")
                    if status == 429:
                        raise RateLimited(
                            _float(self.last_headers.get("Retry-After"), 1.0))
                    if int(status) >= 400:
                        raise MarketDataError(f"public REST HTTP {status}")
                    return payload
                return response
            request = Request(
                url, method="GET", headers={"User-Agent": "b20-public/1.0"})
            with urlopen(request, timeout=self.timeout_seconds) as stream:
                self.last_headers = {
                    key: str(stream.headers.get(key))
                    for key in ("Retry-After", "X-MBX-USED-WEIGHT-1M")
                    if stream.headers.get(key) is not None}
                return json.loads(stream.read().decode("utf-8"))
        except HTTPError as exc:
            if exc.code == 418:
                self.banned = True
                raise IpBanned("public REST HTTP 418") from None
            if exc.code == 429:
                retry = exc.headers.get("Retry-After") if exc.headers else None
                raise RateLimited(_float(retry, 1.0)) from None
            raise MarketDataError(f"public REST HTTP {exc.code}") from None
        except (URLError, TimeoutError, OSError, ValueError) as exc:
            raise MarketDataError(
                f"public REST failure: {type(exc).__name__}") from None

    def exchange_info(self) -> dict:
        return self.get("/fapi/v1/exchangeInfo")

    def ticker_24h(self) -> list[dict]:
        return self.get("/fapi/v1/ticker/24hr")

    def open_interest(self, symbol: str) -> dict:
        self._assert_symbol(symbol)
        return self.get("/fapi/v1/openInterest", {"symbol": symbol})

    def premium_index(self, symbol: str) -> dict:
        self._assert_symbol(symbol)
        return self.get("/fapi/v1/premiumIndex", {"symbol": symbol})

    def klines(self, symbol: str, interval: str, *, limit=500) -> list:
        self._assert_symbol(symbol)
        if interval not in KLINE_INTERVALS or not 1 <= int(limit) <= 1000:
            raise MarketDataError("unapproved kline request")
        return self.get("/fapi/v1/klines", {
            "symbol": symbol, "interval": interval, "limit": int(limit)})

    def _assert_symbol(self, symbol: str) -> None:
        if symbol not in self.allowed_symbols:
            raise MarketDataError(f"symbol outside B20 universe: {symbol}")


class MultiplexedMarketStream:
    """One public WebSocket subscription; no credentials and no busy-loop."""
    def __init__(self, scout, core, *, connection_factory=None,
                 wall_time=None, monotonic=None, sleep=None,
                 jitter_source=None) -> None:
        self.scout = tuple(dict.fromkeys(scout))
        self.core = tuple(dict.fromkeys(core))
        self.allowed = set(self.scout) | set(self.core)
        self.connection_factory = connection_factory or self._factory
        self.wall_time = wall_time or time.time
        self.monotonic = monotonic or time.monotonic
        self.sleep = sleep or time.sleep
        self.jitter_source = jitter_source or random.SystemRandom().uniform
        self.connection = None
        self.connected_at = 0.0
        self.generation = 0
        self.parser = BinanceEventParser(self.allowed)
        self.reconnects = 0

    @staticmethod
    def _factory(url: str):
        import websocket
        return websocket.create_connection(
            url, timeout=30, enable_multithread=True)

    @property
    def streams(self) -> list[str]:
        streams = []
        for symbol in self.scout:
            low = symbol.lower()
            streams.extend((
                f"{low}@bookTicker", f"{low}@markPrice@1s",
                f"{low}@kline_1m", f"{low}@kline_5m",
                f"{low}@kline_15m", f"{low}@kline_1h",
                f"{low}@kline_4h",
            ))
        for symbol in self.core:
            low = symbol.lower()
            streams.extend((f"{low}@aggTrade", f"{low}@depth20@100ms"))
        streams.append("!forceOrder@arr")
        return list(dict.fromkeys(streams))

    def connect(self) -> None:
        b8cfg.assert_endpoint(PUBLIC_WS, authenticated=False, websocket=True)
        self.connection = self.connection_factory(PUBLIC_WS)
        self.generation += 1
        self.connected_at = self.monotonic()
        request = {
            "method": "SUBSCRIBE", "params": self.streams,
            "id": f"b20-sub-{self.generation}"}
        self.connection.send(json.dumps(
            request, sort_keys=True, separators=(",", ":")))

    def close(self) -> None:
        connection, self.connection = self.connection, None
        if connection is not None:
            try:
                connection.close()
            except Exception:
                pass

    def update_universe(self, scout, core) -> bool:
        """Update dynamic subscriptions; caller reconnects when this changes."""
        next_scout = tuple(dict.fromkeys(scout))
        next_core = tuple(dict.fromkeys(core))
        changed = (
            next_scout != self.scout or next_core != self.core)
        self.scout = next_scout
        self.core = next_core
        self.allowed = set(next_scout) | set(next_core)
        self.parser.allowed_symbols = self.allowed
        return changed

    def receive(self) -> MarketEvent | None:
        if self.connection is None:
            raise MarketDataError("market stream not connected")
        if self.monotonic() - self.connected_at > 85_800:
            raise MarketDataError("PROACTIVE_ROTATION")
        try:
            raw = self.connection.recv()
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8")
            message = json.loads(raw)
        except Exception as exc:
            raise MarketDataError(
                f"websocket receive failure: {type(exc).__name__}") from None
        return self.parser.parse(
            message, int(self.wall_time() * 1000))

    def reconnect(self, attempt: int) -> None:
        self.close()
        base = min(30.0, 2 ** max(0, int(attempt)))
        delay = max(0.1, base * (1 + self.jitter_source(-0.2, 0.2)))
        self.sleep(delay)
        self.connect()
        self.reconnects += 1


@dataclass
class SymbolState:
    symbol: str
    prices: deque = field(default_factory=lambda: deque(maxlen=20_000))
    trades: deque = field(default_factory=lambda: deque(maxlen=50_000))
    klines: dict[str, deque] = field(default_factory=lambda: {
        interval: deque(maxlen=5_000) for interval in KLINE_INTERVALS})
    bid: float = 0.0
    ask: float = 0.0
    bid_quantity: float = 0.0
    ask_quantity: float = 0.0
    bids: list[list[float]] = field(default_factory=list)
    asks: list[list[float]] = field(default_factory=list)
    mark_price: float = 0.0
    index_price: float = 0.0
    funding_rate: float = 0.0
    open_interest: float = 0.0
    prior_open_interest: float = 0.0
    liquidation_notional: deque = field(
        default_factory=lambda: deque(maxlen=5_000))
    last_event_ms: int = 0
    last_depth_update: int = 0
    gap: bool = False
    sources: set[str] = field(default_factory=set)


class MarketState:
    def __init__(self, symbols) -> None:
        self.symbols = {symbol: SymbolState(symbol) for symbol in symbols}
        self.duplicates = 0
        self.out_of_order = 0
        self.gaps = 0
        self._seen = set()
        self._lock = threading.RLock()

    def ingest(self, event: MarketEvent) -> bool:
        with self._lock:
            if event.event_id in self._seen:
                self.duplicates += 1
                return False
            self._seen.add(event.event_id)
            state = self.symbols.setdefault(
                event.symbol, SymbolState(event.symbol))
            if event.event_time_ms < state.last_event_ms:
                self.out_of_order += 1
            state.last_event_ms = max(
                state.last_event_ms, event.event_time_ms)
            state.sources.add(event.source)
            payload = event.payload
            if event.kind == "agg_trade":
                price = _float(payload["price"])
                quantity = _float(payload["quantity"])
                sign = -1.0 if payload["buyer_maker"] else 1.0
                state.trades.append((
                    event.event_time_ms, price, quantity, sign))
                if price > 0:
                    state.prices.append((event.event_time_ms, price))
            elif event.kind == "book_ticker":
                state.bid = _float(payload["bid_price"])
                state.ask = _float(payload["ask_price"])
                state.bid_quantity = _float(payload["bid_quantity"])
                state.ask_quantity = _float(payload["ask_quantity"])
                mid = (state.bid + state.ask) / 2
                if mid > 0:
                    state.prices.append((event.event_time_ms, mid))
            elif event.kind == "depth":
                previous = int(payload.get("previous_update_id", 0))
                if (state.last_depth_update and previous
                        and previous != state.last_depth_update):
                    state.gap = True
                    self.gaps += 1
                state.last_depth_update = int(
                    payload.get("final_update_id", event.sequence))
                state.bids = payload["bids"]
                state.asks = payload["asks"]
            elif event.kind == "mark_price":
                state.mark_price = _float(payload["mark_price"])
                state.index_price = _float(payload["index_price"])
                state.funding_rate = _float(payload["funding_rate"])
                if state.mark_price > 0:
                    state.prices.append(
                        (event.event_time_ms, state.mark_price))
            elif event.kind == "open_interest":
                state.prior_open_interest = state.open_interest
                state.open_interest = _float(payload["open_interest"])
            elif event.kind == "liquidation":
                notional = _float(payload["price"]) * _float(
                    payload["quantity"])
                side = -1 if payload.get("side") == "SELL" else 1
                state.liquidation_notional.append(
                    (event.event_time_ms, side * notional))
            elif event.kind.startswith("kline_"):
                if payload.get("closed"):
                    interval = event.kind.removeprefix("kline_")
                    state.klines[interval].append(dict(payload))
                    close = _float(payload["close"])
                    if close > 0:
                        state.prices.append((event.event_time_ms, close))
            return True

    def set_open_interest(self, symbol: str, value: float,
                          event_time_ms: int) -> MarketEvent:
        payload = {"open_interest": float(value)}
        event = MarketEvent(
            event_id=_event_id(
                "open_interest", symbol, event_time_ms,
                event_time_ms, payload),
            symbol=symbol, kind="open_interest",
            event_time_ms=event_time_ms, received_time_ms=event_time_ms,
            sequence=event_time_ms, source="BINANCE_PUBLIC_REST",
            payload=payload)
        self.ingest(event)
        return event

    def snapshot(self, symbol: str, now_ms: int,
                 *, stale_after_ms=10_000) -> FeatureSnapshot:
        with self._lock:
            state = self.symbols[symbol]
            values, missing = self._features(state, now_ms)
            freshness = max(0, now_ms - state.last_event_ms)
            if state.gap:
                quality = DataQuality.GAP
            elif freshness > stale_after_ms:
                quality = DataQuality.STALE
            elif len(state.prices) < 10:
                quality = DataQuality.INSUFFICIENT_HISTORY
            elif missing:
                quality = DataQuality.DEGRADED
            else:
                quality = DataQuality.GOOD
            return FeatureSnapshot(
                symbol=symbol, decision_time_ms=now_ms, values=values,
                quality=quality, freshness_ms=freshness,
                sources=tuple(sorted(state.sources)),
                missing=tuple(sorted(missing)))

    def snapshots(self, now_ms: int, *, stale_after_ms=10_000):
        result = {
            symbol: self.snapshot(
                symbol, now_ms, stale_after_ms=stale_after_ms)
            for symbol in self.symbols}
        self._cross_asset_features(result)
        return result

    @staticmethod
    def _features(state: SymbolState, now_ms: int):
        values: dict[str, float] = {}
        missing: set[str] = set()
        prices = list(state.prices)
        current = prices[-1][1] if prices else 0.0
        values["last_price"] = current
        values["bid_price"] = state.bid
        values["ask_price"] = state.ask
        for minutes, delta in HORIZON_MS.items():
            prior = next((
                price for timestamp, price in reversed(prices)
                if timestamp <= now_ms - delta), 0.0)
            key = f"return_{minutes}m"
            if current > 0 and prior > 0:
                values[key] = current / prior - 1.0
            else:
                values[key] = 0.0
                missing.add(key)
        minute_returns = []
        minute_bars = list(state.klines["1m"])
        for left, right in zip(minute_bars, minute_bars[1:]):
            if _float(left["close"]) > 0:
                minute_returns.append(
                    _float(right["close"]) / _float(left["close"]) - 1)
        values["realized_volatility"] = (
            statistics.pstdev(minute_returns[-60:]) * math.sqrt(60)
            if len(minute_returns) >= 2 else 0.0)
        if len(minute_bars) >= 2:
            trs = []
            for left, right in zip(minute_bars[-61:-1], minute_bars[-60:]):
                prior_close = _float(left["close"])
                high, low = _float(right["high"]), _float(right["low"])
                trs.append(max(
                    high - low, abs(high - prior_close),
                    abs(low - prior_close)))
            values["atr"] = statistics.fmean(trs) if trs else 0.0
            last = minute_bars[-1]
            values["range"] = (
                (_float(last["high"]) - _float(last["low"]))
                / max(_float(last["open"]), 1e-12))
            values["volume"] = sum(
                _float(bar["volume"]) for bar in minute_bars[-15:])
            historical = [
                _float(bar["volume"]) for bar in minute_bars[-75:-15]]
            values["relative_volume"] = (
                values["volume"] / max(
                    statistics.fmean(historical) * 15, 1e-12)
                if historical else 0.0)
        else:
            for key in ("atr", "range", "volume", "relative_volume"):
                values[key] = 0.0
                missing.add(key)
        cutoff = now_ms - HORIZON_MS[60]
        trades = [row for row in state.trades if row[0] >= cutoff]
        total_quantity = sum(row[2] for row in trades)
        total_notional = sum(row[1] * row[2] for row in trades)
        vwap = total_notional / total_quantity if total_quantity else 0.0
        values["vwap"] = vwap
        values["distance_to_vwap"] = (
            current / vwap - 1 if current > 0 and vwap > 0 else 0.0)
        values["buyer_seller_delta"] = sum(
            row[2] * row[3] for row in trades)
        values["order_flow_imbalance"] = (
            values["buyer_seller_delta"] / max(total_quantity, 1e-12))
        mid = (state.bid + state.ask) / 2
        values["spread"] = (
            (state.ask - state.bid) / mid
            if state.ask > state.bid > 0 else 0.0)
        bid_depth = sum(q for _, q in state.bids)
        ask_depth = sum(q for _, q in state.asks)
        values["depth"] = bid_depth + ask_depth
        denominator = state.bid_quantity + state.ask_quantity
        values["microprice"] = (
            (state.ask * state.bid_quantity
             + state.bid * state.ask_quantity) / denominator
            if denominator > 0 else mid)
        values["open_interest"] = state.open_interest
        values["open_interest_change"] = (
            state.open_interest / state.prior_open_interest - 1
            if state.prior_open_interest > 0 else 0.0)
        values["funding"] = state.funding_rate
        values["basis_premium"] = (
            state.mark_price / state.index_price - 1
            if state.mark_price > 0 and state.index_price > 0 else 0.0)
        values["liquidations"] = sum(
            value for timestamp, value in state.liquidation_notional
            if timestamp >= cutoff)
        values["liquidity"] = (
            math.log1p(max(total_notional, 0))
            / max(values["spread"] * 10_000, 1.0))
        values["freshness"] = max(0.0, 1 - (
            max(0, now_ms - state.last_event_ms) / 10_000))
        values["data_integrity"] = 0.0 if state.gap else 1.0
        values["data_quality"] = (
            len(values) - len(missing)) / max(len(values), 1)
        return values, missing

    def _cross_asset_features(self, snapshots: dict[str, FeatureSnapshot]):
        for symbol, snapshot in list(snapshots.items()):
            values = dict(snapshot.values)
            own = values.get("return_60m", 0.0)
            btc = snapshots.get("BTCUSDT")
            eth = snapshots.get("ETHUSDT")
            btc_return = btc.values.get("return_60m", 0.0) if btc else 0.0
            eth_return = eth.values.get("return_60m", 0.0) if eth else 0.0
            values["btc_correlation"] = (
                1.0 if own * btc_return > 0 else
                -1.0 if own * btc_return < 0 else 0.0)
            values["eth_correlation"] = (
                1.0 if own * eth_return > 0 else
                -1.0 if own * eth_return < 0 else 0.0)
            values["dynamic_beta"] = (
                own / btc_return if abs(btc_return) > 1e-9 else 0.0)
            snapshots[symbol] = FeatureSnapshot(
                symbol=snapshot.symbol,
                decision_time_ms=snapshot.decision_time_ms,
                values=values, quality=snapshot.quality,
                freshness_ms=snapshot.freshness_ms,
                sources=snapshot.sources, missing=snapshot.missing,
                evidence_label=snapshot.evidence_label)


class UniverseManager:
    """Dynamic scout/core selection with hysteresis and permanent BTC/ETH."""
    def __init__(self, seed, *, scout_min=30, scout_max=50,
                 core_min=12, core_max=20, always=("BTCUSDT", "ETHUSDT"),
                 promotion_cycles=3, degradation_cycles=3) -> None:
        unique = tuple(dict.fromkeys(seed))
        if not scout_min <= len(unique) <= scout_max:
            raise MarketDataError("seed universe must satisfy scout bounds")
        self.seed = unique
        self.scout_min, self.scout_max = scout_min, scout_max
        self.core_min, self.core_max = core_min, core_max
        self.always = tuple(always)
        if any(symbol not in unique for symbol in self.always):
            raise MarketDataError("BTC and ETH must be in scout universe")
        self.promotion_cycles = int(promotion_cycles)
        self.degradation_cycles = int(degradation_cycles)
        self.promotions = defaultdict(int)
        self.degradations = defaultdict(int)
        self.scout = list(unique)
        self.core = list(self.always)

    @staticmethod
    def score(snapshot: FeatureSnapshot) -> float:
        values = snapshot.values
        if snapshot.quality in {DataQuality.STALE, DataQuality.GAP}:
            return -math.inf
        volume = math.log1p(max(values.get("volume", 0.0), 0.0))
        spread = max(values.get("spread", 0.0), 0.0) * 10_000
        volatility = max(values.get("realized_volatility", 0.0), 0.0)
        oi = math.log1p(max(values.get("open_interest", 0.0), 0.0))
        continuity = values.get("data_integrity", 0.0)
        return volume + 0.25 * oi + 2 * volatility + continuity - spread

    def update(self, snapshots: dict[str, FeatureSnapshot]) -> tuple[list[str], list[str]]:
        ranked = sorted(
            self.scout,
            key=lambda symbol: (-self.score(snapshots[symbol]), symbol))
        target = list(dict.fromkeys(
            list(self.always) + ranked[:self.core_max]))
        target = target[:self.core_max]
        target_set = set(target)
        for symbol in self.scout:
            if symbol in target_set:
                self.promotions[symbol] += 1
                self.degradations[symbol] = 0
            else:
                self.degradations[symbol] += 1
                self.promotions[symbol] = 0
        keep = [
            symbol for symbol in self.core
            if symbol in self.always
            or self.degradations[symbol] < self.degradation_cycles]
        eligible = [
            symbol for symbol in target
            if symbol in keep
            or self.promotions[symbol] >= self.promotion_cycles]
        combined = list(dict.fromkeys(
            list(self.always) + keep + eligible))
        if len(combined) < self.core_min:
            combined.extend(
                symbol for symbol in ranked if symbol not in combined)
        self.core = combined[:self.core_max]
        return list(self.scout), list(self.core)
