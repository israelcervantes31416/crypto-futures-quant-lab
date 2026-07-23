"""Detección y backfill REST público de minutos faltantes."""
from __future__ import annotations

import time

from .events import EventRejected, MarketEvent, ONE_MINUTE_MS, payload_sha256


class GapRecoveryError(RuntimeError):
    pass


def event_from_rest_kline(row: list, *, symbol: str, generation: int,
                          sequence: int, receive_monotonic_ns: int | None = None) -> MarketEvent:
    if not isinstance(row, list) or len(row) < 6:
        raise GapRecoveryError("invalid REST kline row")
    open_ms = int(row[0])
    close_ms = int(row[6]) if len(row) > 6 else open_ms + ONE_MINUTE_MS - 1
    if open_ms % ONE_MINUTE_MS or close_ms != open_ms + ONE_MINUTE_MS - 1:
        raise GapRecoveryError("misaligned REST kline")
    payload = {"symbol": symbol, "row": row[:12], "source": "PUBLIC_MAINNET_REST_BACKFILL"}
    return MarketEvent(
        exchange_event_time_ms=close_ms, bar_open_time_ms=open_ms,
        bar_close_time_ms=close_ms,
        receive_monotonic_ns=(time.monotonic_ns() if receive_monotonic_ns is None
                              else int(receive_monotonic_ns)),
        symbol=symbol, interval="1m", closed=True, source="PUBLIC_MAINNET_REST_BACKFILL",
        connection_generation=generation, local_sequence=sequence,
        payload_hash=payload_sha256(payload), open=str(row[1]), high=str(row[2]),
        low=str(row[3]), close=str(row[4]), volume=str(row[5]),
    )


class GapRecovery:
    def __init__(self, rest_client, *, limit: int = 1000) -> None:
        self.rest_client = rest_client
        self.limit = int(limit)

    def recover(self, *, symbol: str, previous_open_ms: int, current_open_ms: int,
                generation: int, sequence_start: int) -> list[MarketEvent]:
        start = previous_open_ms + ONE_MINUTE_MS
        end = current_open_ms - 1
        expected_count = (current_open_ms - start) // ONE_MINUTE_MS
        if expected_count <= 0:
            return []
        if expected_count > self.limit:
            raise GapRecoveryError("gap exceeds frozen REST backfill limit")
        rows = self.rest_client.klines(
            symbol, interval="1m", start_time=start, end_time=end, limit=self.limit)
        events = [event_from_rest_kline(
            row, symbol=symbol, generation=generation,
            sequence=sequence_start + index) for index, row in enumerate(rows)]
        observed = [event.bar_open_time_ms for event in events]
        expected = [start + index * ONE_MINUTE_MS for index in range(expected_count)]
        if observed != expected:
            raise GapRecoveryError("REST backfill did not close the exact gap")
        return events
