"""Fuente de barras por replay determinista (solo datos locales).

- Consume únicamente barras locales (lista en memoria o CSV local).
- Orden estricto por timestamp (global y por símbolo).
- Soporta BTCUSDT y ETHUSDT en intervalos de 15m.
- Valida OHLC finito y positivo y coherente.
- Rechaza timestamps fuera de alineación de intervalo.
- Identifica duplicados y rechaza regresiones temporales y gaps.
- NUNCA lee particiones VALIDATION/TEST ni realiza lecturas de red.
- Permite fixtures sintéticos pequeños.

La clasificación se entrega al motor, que emite el evento correspondiente y
decide continuar (duplicado) o detenerse fail-closed (rechazo).
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Optional

from b2data import artifacts as art

from .events import MarketBar, to_decimal, EVENT_SCHEMA_VERSION

ACCEPTED = "ACCEPTED"
DUPLICATE = "DUPLICATE"
REJECTED = "REJECTED"

FORBIDDEN_SPLITS = {"VALIDATION", "TEST", "OOS"}
FORBIDDEN_PATH_TOKENS = {"validation", "test", "oos"}
CSV_COLUMNS = ("symbol", "bar_open_ms", "open", "high", "low", "close")


class ReplayError(RuntimeError):
    pass


@dataclass(frozen=True)
class Classified:
    kind: str
    reason_code: str
    bar: Optional[MarketBar]
    raw: dict


class ReplayBarSource:
    def __init__(self, records: list[dict], *, symbols: list[str], interval_ms: int,
                 gap_tolerance_intervals: int = 0) -> None:
        if interval_ms <= 0:
            raise ReplayError("interval_ms must be positive")
        self.symbols = list(symbols)
        self.interval_ms = int(interval_ms)
        self.gap_tolerance_intervals = int(gap_tolerance_intervals)
        self._records = [dict(record) for record in records]
        for record in self._records:
            if str(record.get("split_label", "TRAIN")).upper() in FORBIDDEN_SPLITS:
                raise ReplayError("replay source must not read VALIDATION/TEST splits")

    @classmethod
    def from_csv(cls, path: Path, *, symbols: list[str], interval_ms: int,
                 gap_tolerance_intervals: int = 0) -> "ReplayBarSource":
        source_path = Path(path).resolve()
        path_tokens = {
            token
            for part in source_path.parts
            for token in re.split(r"[^a-z0-9]+", Path(part).stem.casefold())
            if token
        }
        if path_tokens & FORBIDDEN_PATH_TOKENS:
            raise ReplayError(
                "replay path contains a forbidden VALIDATION/TEST/OOS component")
        rows: list[dict] = []
        with source_path.open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream)
            for row in reader:
                rows.append({
                    "symbol": row["symbol"],
                    "bar_open_ms": int(row["bar_open_ms"]),
                    "open": row["open"], "high": row["high"],
                    "low": row["low"], "close": row["close"],
                    "split_label": row.get("split_label", "TRAIN"),
                })
        return cls(rows, symbols=symbols, interval_ms=interval_ms,
                   gap_tolerance_intervals=gap_tolerance_intervals)

    def content_sha256(self) -> str:
        canonical = [
            {"symbol": r["symbol"], "bar_open_ms": int(r["bar_open_ms"]),
             "open": str(r["open"]), "high": str(r["high"]),
             "low": str(r["low"]), "close": str(r["close"])}
            for r in self._records
        ]
        return art.sha256_bytes(art.canonical_json_bytes(canonical))

    def _structural_reason(self, record: dict) -> Optional[str]:
        if record.get("symbol") not in self.symbols:
            return "UNKNOWN_SYMBOL"
        bar_open = record.get("bar_open_ms")
        if not isinstance(bar_open, int) or isinstance(bar_open, bool) or bar_open < 0:
            return "INVALID_TIMESTAMP"
        if bar_open % self.interval_ms != 0:
            return "MISALIGNED_TIMESTAMP"
        try:
            o = to_decimal(record["open"], "open", positive=True)
            h = to_decimal(record["high"], "high", positive=True)
            low = to_decimal(record["low"], "low", positive=True)
            c = to_decimal(record["close"], "close", positive=True)
        except Exception:  # noqa: BLE001 - any parse/finite/positive failure rejects
            return "NONFINITE_OR_NONPOSITIVE_OHLC"
        if not (h >= o and h >= c and low <= o and low <= c and h >= low):
            return "INCONSISTENT_OHLC"
        return None

    def _to_bar(self, record: dict) -> MarketBar:
        return MarketBar(
            schema_version=EVENT_SCHEMA_VERSION,
            symbol=record["symbol"], bar_open_ms=int(record["bar_open_ms"]),
            interval_ms=self.interval_ms,
            open=str(record["open"]), high=str(record["high"]),
            low=str(record["low"]), close=str(record["close"]),
        )

    def __iter__(self) -> Iterator[Classified]:
        seen: set[tuple[str, int]] = set()
        last_by_symbol: dict[str, int] = {}
        last_global: Optional[int] = None
        for record in self._records:
            reason = self._structural_reason(record)
            if reason is not None:
                yield Classified(REJECTED, reason, None, record)
                return
            symbol = record["symbol"]
            bar_open = int(record["bar_open_ms"])
            key = (symbol, bar_open)
            if key in seen:
                yield Classified(DUPLICATE, "DUPLICATE_BAR", self._to_bar(record), record)
                continue
            if last_global is not None and bar_open < last_global:
                yield Classified(REJECTED, "OUT_OF_ORDER", None, record)
                return
            last_symbol = last_by_symbol.get(symbol)
            if last_symbol is not None:
                if bar_open < last_symbol:
                    yield Classified(REJECTED, "OUT_OF_ORDER", None, record)
                    return
                gap = bar_open - last_symbol
                allowed_gap = self.interval_ms * (1 + self.gap_tolerance_intervals)
                if gap > allowed_gap:
                    yield Classified(REJECTED, "GAP", None, record)
                    return
                if gap % self.interval_ms != 0:
                    yield Classified(REJECTED, "MISALIGNED_STEP", None, record)
                    return
            seen.add(key)
            last_by_symbol[symbol] = bar_open
            last_global = bar_open
            yield Classified(ACCEPTED, "OK", self._to_bar(record), record)
