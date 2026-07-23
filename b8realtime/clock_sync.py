"""Sincronización de reloj por punto medio y medición de latencia."""
from __future__ import annotations

from dataclasses import dataclass
import time


class ClockSyncError(RuntimeError):
    pass


@dataclass(frozen=True)
class ClockStatus:
    server_time_ms: int
    local_midpoint_ms: int
    offset_ms: int
    round_trip_ms: int
    synchronized: bool


class ClockSynchronizer:
    def __init__(self, rest_client, *, max_abs_offset_ms: int = 1000,
                 max_round_trip_ms: int = 5000, wall_clock=None) -> None:
        self.rest_client = rest_client
        self.max_abs_offset_ms = int(max_abs_offset_ms)
        self.max_round_trip_ms = int(max_round_trip_ms)
        self.wall_clock = wall_clock or (lambda: time.time_ns() // 1_000_000)
        self.status: ClockStatus | None = None

    def sync(self) -> ClockStatus:
        before = int(self.wall_clock())
        server = int(self.rest_client.server_time())
        after = int(self.wall_clock())
        midpoint = (before + after) // 2
        rtt = max(0, after - before)
        offset = server - midpoint
        synchronized = abs(offset) <= self.max_abs_offset_ms and rtt <= self.max_round_trip_ms
        self.status = ClockStatus(server, midpoint, offset, rtt, synchronized)
        if not synchronized:
            raise ClockSyncError("clock synchronization outside frozen bounds")
        return self.status

    def adjusted_timestamp_ms(self) -> int:
        if self.status is None or not self.status.synchronized:
            raise ClockSyncError("clock has not been synchronized")
        return int(self.wall_clock()) + self.status.offset_ms
