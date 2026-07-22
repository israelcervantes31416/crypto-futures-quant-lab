"""Reloj determinista dirigido por eventos replay (nunca wall-clock).

El reloj solo avanza cuando el replay entrega una barra; su tiempo es el
``bar_open_ms`` (UTC ms). No consulta el reloj del sistema: dos corridas con el
mismo input producen exactamente la misma secuencia temporal.
"""
from __future__ import annotations


class ClockError(RuntimeError):
    pass


class DeterministicClock:
    def __init__(self) -> None:
        self._now_ms: int | None = None

    @property
    def now_ms(self) -> int | None:
        return self._now_ms

    def advance_to(self, timestamp_ms: int) -> int:
        """Avanza el reloj de forma monótona no decreciente a ``timestamp_ms`` UTC."""
        if not isinstance(timestamp_ms, int) or isinstance(timestamp_ms, bool):
            raise ClockError("clock timestamp must be an int (UTC ms)")
        if self._now_ms is not None and timestamp_ms < self._now_ms:
            raise ClockError(
                f"deterministic clock cannot move backwards: {timestamp_ms} < {self._now_ms}")
        self._now_ms = timestamp_ms
        return self._now_ms
