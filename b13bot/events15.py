"""Eventos 15m del bot B13: parse causal de klines cerradas y guard exact-once.

El bot consume el stream público kline_15m directamente (la estrategia decide
al cierre de barras 15m). Las actualizaciones de velas abiertas sólo alimentan
el heartbeat de frescura; nunca se procesan económicamente.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import time

M15_MS = 900_000
DAY_MS = 86_400_000


class Bar15Rejected(ValueError):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _num(value, label: str, *, positive=False, nonnegative=False) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError):
        raise Bar15Rejected(f"INVALID_{label.upper()}") from None
    if out != out or out in (float("inf"), float("-inf")):
        raise Bar15Rejected(f"NONFINITE_{label.upper()}")
    if positive and out <= 0:
        raise Bar15Rejected(f"NONPOSITIVE_{label.upper()}")
    if nonnegative and out < 0:
        raise Bar15Rejected(f"NEGATIVE_{label.upper()}")
    return out


@dataclass(frozen=True)
class Bar15:
    symbol: str
    open_ms: int
    open: float
    high: float
    low: float
    close: float
    volume: float
    quote: float
    source: str
    generation: int
    payload_sha256: str

    def to_record(self) -> dict:
        return {"symbol": self.symbol, "open_ms": self.open_ms, "open": self.open,
                "high": self.high, "low": self.low, "close": self.close,
                "volume": self.volume, "quote": self.quote, "source": self.source,
                "generation": self.generation, "payload_sha256": self.payload_sha256}


def _payload_hash(raw: dict) -> str:
    data = json.dumps(raw, sort_keys=True, ensure_ascii=True, separators=(",", ":"),
                      default=str).encode("ascii")
    return hashlib.sha256(data).hexdigest()


def parse_ws_kline_15m(message: dict, *, allowed_symbols, generation: int,
                       now_wall_ms: int | None = None,
                       max_age_ms: int = 900_000) -> Bar15 | None:
    """Devuelve Bar15 si es una kline 15m CERRADA válida; None si es update
    de vela abierta (heartbeat); excepción si el payload es inválido."""
    raw = message.get("data", message)
    if not isinstance(raw, dict) or raw.get("e") != "kline":
        raise Bar15Rejected("NOT_KLINE")
    k = raw.get("k")
    if not isinstance(k, dict):
        raise Bar15Rejected("MISSING_KLINE")
    symbol = str(k.get("s", raw.get("s", ""))).upper()
    if symbol not in allowed_symbols:
        raise Bar15Rejected("UNAUTHORIZED_SYMBOL")
    if k.get("i") != "15m":
        raise Bar15Rejected("UNAUTHORIZED_INTERVAL")
    if k.get("x") is not True:
        return None
    try:
        open_ms = int(k["t"])
        close_ms = int(k["T"])
    except (KeyError, TypeError, ValueError):
        raise Bar15Rejected("INVALID_TIMESTAMP") from None
    if open_ms % M15_MS != 0 or close_ms != open_ms + M15_MS - 1:
        raise Bar15Rejected("MISALIGNED_TIMESTAMP")
    now_ms = int(time.time() * 1000) if now_wall_ms is None else int(now_wall_ms)
    if now_ms - close_ms > max_age_ms:
        raise Bar15Rejected("STALE_EVENT")
    o = _num(k.get("o"), "open", positive=True)
    h = _num(k.get("h"), "high", positive=True)
    lo = _num(k.get("l"), "low", positive=True)
    c = _num(k.get("c"), "close", positive=True)
    v = _num(k.get("v"), "volume", nonnegative=True)
    q = _num(k.get("q"), "quote", nonnegative=True)
    if h < max(o, c, lo) or lo > min(o, c, h):
        raise Bar15Rejected("INVALID_OHLC_RELATION")
    return Bar15(symbol=symbol, open_ms=open_ms, open=o, high=h, low=lo, close=c,
                 volume=v, quote=q, source="PUBLIC_MAINNET_WS_15M",
                 generation=int(generation), payload_sha256=_payload_hash(raw))


def bar_from_rest_kline(row: list, *, symbol: str, generation: int,
                        source: str = "PUBLIC_MAINNET_REST_15M") -> Bar15:
    if not isinstance(row, (list, tuple)) or len(row) < 8:
        raise Bar15Rejected("INVALID_REST_ROW")
    open_ms = int(row[0])
    if open_ms % M15_MS != 0:
        raise Bar15Rejected("MISALIGNED_TIMESTAMP")
    o = _num(row[1], "open", positive=True)
    h = _num(row[2], "high", positive=True)
    lo = _num(row[3], "low", positive=True)
    c = _num(row[4], "close", positive=True)
    v = _num(row[5], "volume", nonnegative=True)
    q = _num(row[7], "quote", nonnegative=True)
    if h < max(o, c, lo) or lo > min(o, c, h):
        raise Bar15Rejected("INVALID_OHLC_RELATION")
    return Bar15(symbol=symbol, open_ms=open_ms, open=o, high=h, low=lo, close=c,
                 volume=v, quote=q, source=source, generation=int(generation),
                 payload_sha256=_payload_hash({"rest": row[:8], "s": symbol}))


class BarGuard15:
    """Deduplicación y detección de gaps sobre la grilla 15m, por símbolo."""

    def __init__(self, symbols) -> None:
        self.last_open: dict[str, int | None] = {s: None for s in symbols}

    def add_symbol(self, symbol: str) -> None:
        self.last_open.setdefault(symbol, None)

    def classify(self, bar: Bar15) -> tuple[str, int]:
        """→ ('DUPLICATE'|'OK'|'GAP', barras_faltantes)."""
        previous = self.last_open.get(bar.symbol)
        if previous is None:
            return "OK", 0
        if bar.open_ms <= previous:
            return "DUPLICATE", 0
        missing = (bar.open_ms - previous) // M15_MS - 1
        return ("GAP", int(missing)) if missing > 0 else ("OK", 0)

    def commit(self, bar: Bar15) -> None:
        previous = self.last_open.get(bar.symbol)
        if previous is not None and bar.open_ms <= previous:
            raise Bar15Rejected("COMMIT_REGRESSION")
        self.last_open[bar.symbol] = bar.open_ms
