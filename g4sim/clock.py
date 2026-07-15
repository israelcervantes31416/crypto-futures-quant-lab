"""Injected logical clock; no wall-clock dependency."""
from __future__ import annotations

from dataclasses import dataclass

from .types import DataInvalid


@dataclass
class SimulationClock:
    _now: int

    def __post_init__(self) -> None:
        if isinstance(self._now, bool) or not isinstance(self._now, int) or self._now < 0:
            raise DataInvalid("logical time must be non-negative int64 epoch ms")
        if self._now > 9_223_372_036_854_775_807:
            raise DataInvalid("logical time exceeds int64")

    @property
    def now(self) -> int:
        return self._now

    def advance_to(self, timestamp: int) -> int:
        if isinstance(timestamp, bool) or not isinstance(timestamp, int):
            raise DataInvalid("logical time must be int")
        if timestamp > 9_223_372_036_854_775_807:
            raise DataInvalid("logical time exceeds int64")
        if timestamp < self._now:
            raise DataInvalid("time travel is prohibited")
        self._now = timestamp
        return self._now

    def assert_available(self, available_time: int) -> None:
        if available_time > self._now:
            raise DataInvalid("future information is not available")
