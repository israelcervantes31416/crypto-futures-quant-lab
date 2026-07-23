"""Agregación causal de quince klines 1m cerradas a una barra 15m."""
from __future__ import annotations

from decimal import Decimal
import hashlib

from .events import FIFTEEN_MINUTES_MS, ONE_MINUTE_MS, MarketEvent, decimal_text


class BarBuildError(RuntimeError):
    pass


class FifteenMinuteBarBuilder:
    def __init__(self, symbols: list[str] | tuple[str, ...]) -> None:
        self.symbols = tuple(symbols)
        self._buckets: dict[tuple[str, int], list[MarketEvent]] = {}

    def add(self, event: MarketEvent) -> MarketEvent | None:
        if event.symbol not in self.symbols or event.interval != "1m" or not event.closed:
            raise BarBuildError("only approved closed 1m events can be aggregated")
        bucket_open = event.bar_open_time_ms - event.bar_open_time_ms % FIFTEEN_MINUTES_MS
        key = (event.symbol, bucket_open)
        bucket = self._buckets.setdefault(key, [])
        if any(item.bar_open_time_ms == event.bar_open_time_ms for item in bucket):
            raise BarBuildError("duplicate minute in 15m bucket")
        bucket.append(event)
        bucket.sort(key=lambda item: item.bar_open_time_ms)
        if len(bucket) < 15:
            return None
        if len(bucket) > 15:
            raise BarBuildError("too many minutes in 15m bucket")
        expected = [bucket_open + index * ONE_MINUTE_MS for index in range(15)]
        observed = [item.bar_open_time_ms for item in bucket]
        if observed != expected:
            raise BarBuildError("15m bucket is not consecutive")
        high = max(Decimal(item.high) for item in bucket)
        low = min(Decimal(item.low) for item in bucket)
        volume = sum((Decimal(item.volume) for item in bucket), Decimal("0"))
        digest = hashlib.sha256("".join(item.payload_hash for item in bucket).encode("ascii")).hexdigest()
        result = MarketEvent(
            exchange_event_time_ms=bucket[-1].exchange_event_time_ms,
            bar_open_time_ms=bucket_open,
            bar_close_time_ms=bucket_open + FIFTEEN_MINUTES_MS - 1,
            receive_monotonic_ns=bucket[-1].receive_monotonic_ns,
            symbol=event.symbol, interval="15m", closed=True,
            source="AGGREGATED_1M", connection_generation=event.connection_generation,
            local_sequence=event.local_sequence, payload_hash=digest,
            open=bucket[0].open, high=decimal_text(high), low=decimal_text(low),
            close=bucket[-1].close, volume=decimal_text(volume),
        )
        del self._buckets[key]
        return result

    def pending_counts(self) -> dict[str, int]:
        counts = {symbol: 0 for symbol in self.symbols}
        for (symbol, _), bucket in self._buckets.items():
            counts[symbol] += len(bucket)
        return counts
