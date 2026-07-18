"""Núcleo puro y offline de continuidad histórica de klines 1m (B2.2a).

Solo lógica pura y determinista: **no** importa urllib, **no** abre archivos,
**no** duerme, **no** lee el entorno y **no** consulta la red. Permite que una
integración posterior (paginación/resume real) se construya encima sin
reescribir la lógica de continuidad.

Reglas duras: no se deduplica, no se rellenan gaps, no se ordena en silencio y
no se recortan barras fuera de ventana; todo defecto falla con una excepción
específica. Acepta páginas sintéticas, no depende de una fecha fija y **no** fija
aquí la ventana de 30 días (eso corresponde a la integración posterior).
"""
from __future__ import annotations

from dataclasses import dataclass

INTERVAL_MS_1M = 60_000


class HistoryError(RuntimeError):
    """Error base de continuidad histórica."""


class WindowError(HistoryError):
    """Ventana histórica inválida."""


class PageError(HistoryError):
    """Página de klines inválida o incoherente."""


class BoundaryError(HistoryError):
    """Frontera entre páginas inválida (overlap, duplicado, gap o sin progreso)."""


@dataclass(frozen=True)
class HistoryWindow:
    start_ms: int
    end_ms_exclusive: int
    interval_ms: int


@dataclass(frozen=True)
class ContinuitySummary:
    expected_count: int
    actual_count: int
    first_open_ms: int | None
    last_open_ms: int | None
    gap_count: int
    duplicate_count: int
    complete: bool


def _require_int(value, name: str, error=HistoryError) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise error(f"{name} must be an int, got {type(value).__name__}")
    return value


# --------------------------------------------------------------------------- #
# 1. Ventana histórica
# --------------------------------------------------------------------------- #
def validate_window(start_ms, end_ms_exclusive, interval_ms: int = INTERVAL_MS_1M) -> HistoryWindow:
    """Valida y devuelve la ventana `[start_ms, end_ms_exclusive)` para 1m."""
    if interval_ms != INTERVAL_MS_1M:
        raise WindowError(f"only interval {INTERVAL_MS_1M} ms (1m) is supported in B2; got {interval_ms}")
    _require_int(start_ms, "start_ms", WindowError)
    _require_int(end_ms_exclusive, "end_ms_exclusive", WindowError)
    if start_ms < 0:
        raise WindowError("start_ms must be >= 0")
    if start_ms >= end_ms_exclusive:
        raise WindowError(f"start_ms ({start_ms}) must be < end_ms_exclusive ({end_ms_exclusive})")
    if start_ms % interval_ms != 0:
        raise WindowError(f"start_ms ({start_ms}) not aligned to {interval_ms} ms")
    if end_ms_exclusive % interval_ms != 0:
        raise WindowError(f"end_ms_exclusive ({end_ms_exclusive}) not aligned to {interval_ms} ms")
    return HistoryWindow(start_ms, end_ms_exclusive, interval_ms)


# --------------------------------------------------------------------------- #
# 2. Conteos y avance de paginación
# --------------------------------------------------------------------------- #
def expected_count(window: HistoryWindow) -> int:
    """Número de barras 1m esperadas en la ventana."""
    return (window.end_ms_exclusive - window.start_ms) // window.interval_ms


def next_start_after(last_open_ms: int, interval_ms: int = INTERVAL_MS_1M) -> int:
    """`startTime` exacto de la siguiente página tras `last_open_ms`."""
    _require_int(last_open_ms, "last_open_ms", HistoryError)
    return last_open_ms + interval_ms


# --------------------------------------------------------------------------- #
# 3. Validación de una página de klines
# --------------------------------------------------------------------------- #
def _parse_row(row, index: int) -> tuple[int, int]:
    if not isinstance(row, (list, tuple)) or len(row) < 7:
        raise PageError(f"malformed kline row at index {index}")
    open_time, close_time = row[0], row[6]
    for label, value in (("openTime", open_time), ("closeTime", close_time)):
        if not isinstance(value, int) or isinstance(value, bool):
            raise PageError(f"non-integer {label} at index {index}")
    return open_time, close_time


def validate_page(rows, *, window: HistoryWindow, expected_remaining: int | None = None) -> list[dict]:
    """Valida una página de klines dentro de `window`.

    No ordena, no deduplica, no rellena ni recorta. Devuelve las barras parseadas
    `[{"open_time", "close_time"}]` en el orden recibido. Una página parcial final
    (menos barras) no vacía es válida; una página vacía con barras aún esperadas
    falla.
    """
    if not isinstance(rows, list):
        raise PageError("page must be a list of kline rows")
    interval_ms = window.interval_ms
    if expected_remaining is not None and expected_remaining > 0 and len(rows) == 0:
        raise PageError("empty page while bars are still expected")
    bars: list[dict] = []
    previous_open: int | None = None
    for index, row in enumerate(rows):
        open_time, close_time = _parse_row(row, index)
        if open_time % interval_ms != 0:
            raise PageError(f"openTime not aligned to interval at index {index}")
        if close_time != open_time + interval_ms - 1:
            raise PageError(f"closeTime incoherent with interval at index {index}")
        if open_time < window.start_ms:
            raise PageError(f"bar before window start at index {index}")
        if open_time >= window.end_ms_exclusive:
            raise PageError(f"bar at or after window end_exclusive at index {index}")
        if previous_open is not None:
            if open_time == previous_open:
                raise PageError(f"duplicate openTime within page at index {index}")
            if open_time < previous_open:
                raise PageError(f"page not strictly ascending at index {index}")
            if open_time != previous_open + interval_ms:
                raise PageError(f"gap within page at index {index}")
        previous_open = open_time
        bars.append({"open_time": open_time, "close_time": close_time})
    return bars


# --------------------------------------------------------------------------- #
# 4. Frontera entre páginas y progreso
# --------------------------------------------------------------------------- #
def validate_boundary(previous_last_open_ms: int, next_first_open_ms: int,
                      interval_ms: int = INTERVAL_MS_1M) -> None:
    """Valida que la siguiente página empiece exactamente en
    `previous_last_open_ms + interval_ms`. Overlap, duplicado y gap fallan."""
    _require_int(previous_last_open_ms, "previous_last_open_ms", BoundaryError)
    _require_int(next_first_open_ms, "next_first_open_ms", BoundaryError)
    if next_first_open_ms < previous_last_open_ms:
        raise BoundaryError("overlap between pages: next page starts before previous ended")
    if next_first_open_ms == previous_last_open_ms:
        raise BoundaryError("duplicate boundary bar: next page repeats previous last bar")
    if next_first_open_ms != previous_last_open_ms + interval_ms:
        raise BoundaryError("gap between pages: next page does not start at previous_last + interval")


def assert_progress(previous_last_open_ms: int, new_last_open_ms: int) -> None:
    """Falla si la acumulación no avanza (el frente no crece estrictamente)."""
    _require_int(previous_last_open_ms, "previous_last_open_ms", BoundaryError)
    _require_int(new_last_open_ms, "new_last_open_ms", BoundaryError)
    if new_last_open_ms <= previous_last_open_ms:
        raise BoundaryError(
            f"no progress: last open did not advance ({new_last_open_ms} <= {previous_last_open_ms})")


# --------------------------------------------------------------------------- #
# 5. Resumen puro de continuidad
# --------------------------------------------------------------------------- #
def summarize_continuity(window: HistoryWindow, bars, interval_ms: int = INTERVAL_MS_1M) -> ContinuitySummary:
    """Resumen puro de continuidad. No muta, no ordena, no deduplica: solo reporta.

    `bars` es una lista de dicts con clave `open_time` (p. ej. la salida acumulada
    de `validate_page`) en el orden en que fueron recolectadas.
    """
    opens = [_require_int(bar["open_time"], "open_time", HistoryError) for bar in bars]
    expected = expected_count(window)
    actual = len(opens)
    gap_count = 0
    duplicate_count = 0
    for previous, current in zip(opens, opens[1:]):
        if current == previous:
            duplicate_count += 1
        elif current > previous + interval_ms:
            gap_count += 1
    first_open = opens[0] if opens else None
    last_open = opens[-1] if opens else None
    complete = (
        actual == expected
        and gap_count == 0
        and duplicate_count == 0
        and first_open == window.start_ms
        and last_open == window.end_ms_exclusive - interval_ms
    )
    return ContinuitySummary(expected, actual, first_open, last_open,
                             gap_count, duplicate_count, complete)
