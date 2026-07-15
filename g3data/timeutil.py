"""Tiempo canónico G3: UTC int64 epoch ms, grids de intervalo y cutoff determinista.

Contrato: DATA-001/DATA-002 (`docs/specs/DATA_CONTRACT.md`). Intervalos
`[interval_start, interval_end)`; `event_time` de barra = `interval_end`.
DST no existe: todo es UTC puro.
"""
from __future__ import annotations

from datetime import datetime, timezone

MS = 1
SECOND_MS = 1000
MINUTE_MS = 60 * SECOND_MS
HOUR_MS = 60 * MINUTE_MS
DAY_MS = 24 * HOUR_MS

INTERVAL_MS = {"4h": 4 * HOUR_MS, "1d": DAY_MS}
SUPPORTED_INTERVALS = tuple(INTERVAL_MS)


def utc_now_ms(clock=None) -> int:
    """Epoch ms UTC. `clock` inyectable (callable -> datetime UTC) para pruebas."""
    dt = clock() if clock is not None else datetime.now(timezone.utc)
    if dt.tzinfo is None:
        raise ValueError("clock must return aware UTC datetime")
    return int(dt.timestamp() * 1000)


def iso_utc(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def parse_iso_utc(text: str) -> int:
    t = text.strip()
    if t.endswith("Z"):
        t = t[:-1] + "+00:00"
    dt = datetime.fromisoformat(t)
    if dt.tzinfo is None:
        raise ValueError(f"timestamp without timezone: {text!r}")
    return int(dt.astimezone(timezone.utc).timestamp() * 1000)


def interval_ms(interval: str) -> int:
    try:
        return INTERVAL_MS[interval]
    except KeyError:
        raise ValueError(f"unsupported interval {interval!r}; supported: {SUPPORTED_INTERVALS}") from None


def is_aligned(ts_ms: int, interval: str) -> bool:
    """True si ts_ms cae exactamente en la retícula UTC del intervalo (época alineada)."""
    return ts_ms % interval_ms(interval) == 0


def floor_to_interval(ts_ms: int, interval: str) -> int:
    step = interval_ms(interval)
    return (ts_ms // step) * step


def bar_bounds(interval_start: int, interval: str) -> tuple[int, int]:
    if not is_aligned(interval_start, interval):
        raise ValueError(f"interval_start {interval_start} not aligned to {interval}")
    return interval_start, interval_start + interval_ms(interval)


def expected_bar_starts(range_start: int, range_end: int, interval: str) -> list[int]:
    """Inicios de barra esperados en [range_start, range_end) alineados a la retícula."""
    step = interval_ms(interval)
    first = range_start if is_aligned(range_start, interval) else floor_to_interval(range_start, interval) + step
    return list(range(first, range_end, step))


def deterministic_cutoff(now_ms: int, interval: str, publication_latency_ms: int = 0) -> int:
    """Último `interval_end` completamente finalizado y disponible en `now_ms`.

    Determinista: mismo `now_ms` => mismo cutoff. No incluye barras parciales.
    """
    usable = now_ms - publication_latency_ms
    return floor_to_interval(usable, interval)


def month_range_utc(start_ms: int, end_ms: int) -> list[str]:
    """Meses 'YYYY-MM' que intersectan [start_ms, end_ms) — para archivos mensuales oficiales."""
    out = []
    d = datetime.fromtimestamp(start_ms / 1000, tz=timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    end = datetime.fromtimestamp(max(start_ms, end_ms - 1) / 1000, tz=timezone.utc)
    while d <= end:
        out.append(f"{d.year:04d}-{d.month:02d}")
        d = d.replace(year=d.year + 1, month=1) if d.month == 12 else d.replace(month=d.month + 1)
    return out
