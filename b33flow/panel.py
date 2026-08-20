"""Causal five-minute futures panel assembled from verified public archives.

Every series keeps its own validity mask.  A boundary that the archive does not
cover stays missing; it is never forward filled, interpolated or treated as a
zero-activity boundary.  Nothing in this module reads spot data.
"""
from __future__ import annotations

import csv
import io
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from .contracts import canonical_json_bytes, load_contract, sha256_file
from .paths import panel_root, raw_root

BAR_MS = 5 * 60 * 1000

KLINE_FIELDS = (
    "open",
    "high",
    "low",
    "close",
    "volume",
    "quote_volume",
    "trades",
    "taker_buy_base",
    "taker_buy_quote",
)
METRIC_FIELDS = (
    "open_interest",
    "open_interest_value",
    "toptrader_account_ratio",
    "toptrader_position_ratio",
    "global_account_ratio",
    "taker_volume_ratio",
)
DERIVED_FIELDS = ("premium", "mark")

ALL_FIELDS = KLINE_FIELDS + METRIC_FIELDS + DERIVED_FIELDS


class B33PanelError(RuntimeError):
    pass


def _epoch_ms(value: str) -> int:
    return int(
        datetime.fromisoformat(value).replace(tzinfo=timezone.utc).timestamp() * 1000
    )


def grid_bounds(contract: dict) -> tuple[int, int]:
    panel = contract["panel"]
    return _epoch_ms(panel["first"]), _epoch_ms(panel["last_exclusive"])


def build_grid(contract: dict) -> np.ndarray:
    first, last = grid_bounds(contract)
    return np.arange(first, last, BAR_MS, dtype=np.int64)


def _rows(path: Path) -> list[list[str]]:
    with zipfile.ZipFile(path) as archive:
        names = [n for n in archive.namelist() if n.lower().endswith(".csv")]
        if len(names) != 1:
            raise B33PanelError(f"unexpected archive layout in {path}")
        with archive.open(names[0]) as handle:
            text = io.TextIOWrapper(handle, encoding="utf-8", newline="")
            return [row for row in csv.reader(text) if row]


def _strip_header(rows: list[list[str]], first_numeric: bool = True) -> list[list[str]]:
    if not rows:
        return rows
    head = rows[0][0].strip()
    if first_numeric:
        try:
            int(head)
        except ValueError:
            return rows[1:]
        return rows
    return rows[1:] if not head[:1].isdigit() else rows


def _to_float(value: str) -> float:
    text = value.strip()
    if not text:
        return float("nan")
    try:
        return float(text)
    except ValueError:
        return float("nan")


@dataclass
class SymbolPanel:
    symbol: str
    grid: np.ndarray
    values: dict[str, np.ndarray]
    funding_time: np.ndarray
    funding_rate: np.ndarray
    funding_interval: np.ndarray
    sources: list[dict]

    def valid(self, field: str) -> np.ndarray:
        return np.isfinite(self.values[field])


def _index_of(grid_first: int, timestamps: np.ndarray, size: int) -> np.ndarray:
    idx = (timestamps - grid_first) // BAR_MS
    ok = (idx >= 0) & (idx < size) & ((timestamps - grid_first) % BAR_MS == 0)
    return np.where(ok, idx, -1)


def _load_kline_like(
    paths: list[Path], grid: np.ndarray, columns: dict[str, int]
) -> tuple[dict[str, np.ndarray], list[dict]]:
    size = grid.size
    out = {name: np.full(size, np.nan) for name in columns}
    sources: list[dict] = []
    for path in sorted(paths):
        rows = _strip_header(_rows(path))
        if not rows:
            sources.append({"file": path.name, "rows": 0, "sha256": sha256_file(path)})
            continue
        stamps = np.array([int(r[0]) for r in rows], dtype=np.int64)
        idx = _index_of(int(grid[0]), stamps, size)
        keep = idx >= 0
        for name, column in columns.items():
            values = np.array([_to_float(r[column]) for r in rows])
            out[name][idx[keep]] = values[keep]
        sources.append(
            {
                "file": path.name,
                "rows": len(rows),
                "in_grid": int(keep.sum()),
                "sha256": sha256_file(path),
            }
        )
    return out, sources


def _load_metrics(
    paths: list[Path], grid: np.ndarray
) -> tuple[dict[str, np.ndarray], list[dict]]:
    size = grid.size
    out = {name: np.full(size, np.nan) for name in METRIC_FIELDS}
    order = (
        "sum_open_interest",
        "sum_open_interest_value",
        "count_toptrader_long_short_ratio",
        "sum_toptrader_long_short_ratio",
        "count_long_short_ratio",
        "sum_taker_long_short_vol_ratio",
    )
    sources: list[dict] = []
    for path in sorted(paths):
        rows = _rows(path)
        if not rows:
            continue
        header = [c.strip() for c in rows[0]]
        if header[0] != "create_time":
            raise B33PanelError(f"unexpected metrics header in {path}")
        body = rows[1:]
        if not body:
            sources.append({"file": path.name, "rows": 0, "sha256": sha256_file(path)})
            continue
        position = {name: header.index(name) for name in order if name in header}
        stamps = np.array([_epoch_ms(r[0].strip()) for r in body], dtype=np.int64)
        idx = _index_of(int(grid[0]), stamps, size)
        keep = idx >= 0
        for field, name in zip(METRIC_FIELDS, order):
            if name not in position:
                continue
            column = position[name]
            values = np.array(
                [_to_float(r[column]) if column < len(r) else float("nan") for r in body]
            )
            out[field][idx[keep]] = values[keep]
        sources.append(
            {
                "file": path.name,
                "rows": len(body),
                "in_grid": int(keep.sum()),
                "sha256": sha256_file(path),
            }
        )
    return out, sources


def _load_funding(paths: list[Path]) -> tuple[np.ndarray, np.ndarray, np.ndarray, list[dict]]:
    times: list[int] = []
    rates: list[float] = []
    intervals: list[float] = []
    sources: list[dict] = []
    for path in sorted(paths):
        rows = _strip_header(_rows(path))
        for row in rows:
            times.append(int(row[0]))
            intervals.append(_to_float(row[1]))
            rates.append(_to_float(row[2]))
        sources.append(
            {"file": path.name, "rows": len(rows), "sha256": sha256_file(path)}
        )
    if not times:
        return (
            np.zeros(0, dtype=np.int64),
            np.zeros(0),
            np.zeros(0),
            sources,
        )
    order = np.argsort(np.asarray(times, dtype=np.int64), kind="stable")
    return (
        np.asarray(times, dtype=np.int64)[order],
        np.asarray(rates)[order],
        np.asarray(intervals)[order],
        sources,
    )


def load_symbol(symbol: str, contract: dict) -> SymbolPanel:
    grid = build_grid(contract)
    root = raw_root()
    klines, kline_sources = _load_kline_like(
        list((root / "FUTURES_UM_KLINES_5M" / symbol).glob("*.zip")),
        grid,
        {
            "open": 1,
            "high": 2,
            "low": 3,
            "close": 4,
            "volume": 5,
            "quote_volume": 7,
            "trades": 8,
            "taker_buy_base": 9,
            "taker_buy_quote": 10,
        },
    )
    premium, premium_sources = _load_kline_like(
        list((root / "FUTURES_UM_PREMIUM_5M" / symbol).glob("*.zip")),
        grid,
        {"premium": 4},
    )
    mark, mark_sources = _load_kline_like(
        list((root / "FUTURES_UM_MARK_5M" / symbol).glob("*.zip")),
        grid,
        {"mark": 4},
    )
    metrics, metric_sources = _load_metrics(
        list((root / "FUTURES_UM_METRICS" / symbol).glob("*.zip")), grid
    )
    funding_time, funding_rate, funding_interval, funding_sources = _load_funding(
        list((root / "FUTURES_UM_FUNDING" / symbol).glob("*.zip"))
    )
    values: dict[str, np.ndarray] = {}
    values.update(klines)
    values.update(metrics)
    values.update(premium)
    values.update(mark)
    sources = (
        [{"product": "FUTURES_UM_KLINES_5M", "files": kline_sources}]
        + [{"product": "FUTURES_UM_METRICS", "files": metric_sources}]
        + [{"product": "FUTURES_UM_PREMIUM_5M", "files": premium_sources}]
        + [{"product": "FUTURES_UM_MARK_5M", "files": mark_sources}]
        + [{"product": "FUTURES_UM_FUNDING", "files": funding_sources}]
    )
    return SymbolPanel(
        symbol=symbol,
        grid=grid,
        values=values,
        funding_time=funding_time,
        funding_rate=funding_rate,
        funding_interval=funding_interval,
        sources=sources,
    )


def panel_path(symbol: str) -> Path:
    return panel_root() / f"{symbol}_5m.npz"


def load_cached(symbol: str, contract: dict) -> SymbolPanel:
    """Load the serialised panel instead of re-parsing every archive.

    ``build_panel`` writes a byte-exact serialisation of the parsed panel and
    records its hash, so every later stage reads that rather than re-decoding
    around nineteen hundred ZIPs per symbol.  The grid is re-derived from the
    contract and checked against the stored one, so a panel built for a
    different window cannot be silently reused.
    """
    path = panel_path(symbol)
    if not path.exists():
        return load_symbol(symbol, contract)
    grid = build_grid(contract)
    with np.load(path) as stored:
        cached_grid = stored["grid_ms"]
        if cached_grid.size != grid.size or int(cached_grid[0]) != int(grid[0]):
            raise B33PanelError(
                f"cached panel for {symbol} does not match the contract window"
            )
        values = {field: stored[field] for field in ALL_FIELDS}
        funding_time = stored["funding_time_ms"]
        funding_rate = stored["funding_rate"]
        funding_interval = stored["funding_interval_hours"]
    return SymbolPanel(
        symbol=symbol,
        grid=cached_grid,
        values=values,
        funding_time=funding_time,
        funding_rate=funding_rate,
        funding_interval=funding_interval,
        sources=[{"cached_panel": str(path)}],
    )


def build_panel(contract: dict | None = None) -> dict:
    contract = contract or load_contract()
    root = panel_root()
    root.mkdir(parents=True, exist_ok=True)
    report: dict[str, object] = {
        "schema": "b33-panel-report-v1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "resolution_minutes": contract["panel"]["resolution_minutes"],
        "first": contract["panel"]["first"],
        "last_exclusive": contract["panel"]["last_exclusive"],
        "symbols": {},
    }
    for symbol in contract["universe"]["symbols"]:
        panel = load_symbol(symbol, contract)
        payload = {"grid_ms": panel.grid}
        for field in ALL_FIELDS:
            payload[field] = panel.values[field]
        payload["funding_time_ms"] = panel.funding_time
        payload["funding_rate"] = panel.funding_rate
        payload["funding_interval_hours"] = panel.funding_interval
        np.savez_compressed(panel_path(symbol), **payload)
        coverage = {
            field: float(np.isfinite(panel.values[field]).mean()) for field in ALL_FIELDS
        }
        report["symbols"][symbol] = {  # type: ignore[index]
            "bars": int(panel.grid.size),
            "coverage": coverage,
            "funding_events": int(panel.funding_time.size),
            "panel_sha256": sha256_file(panel_path(symbol)),
            "sources": panel.sources,
        }
        print(
            f"  {symbol}: close={coverage['close']:.4f} "
            f"oi={coverage['open_interest']:.4f} "
            f"prem={coverage['premium']:.4f} funding={panel.funding_time.size}",
            flush=True,
        )
    path = root / "panel_report.json"
    path.write_bytes(canonical_json_bytes(report))
    return {
        "panel_report": str(path),
        "symbols": {
            symbol: {
                "bars": value["bars"],  # type: ignore[index]
                "coverage_close": value["coverage"]["close"],  # type: ignore[index]
                "coverage_open_interest": value["coverage"]["open_interest"],  # type: ignore[index]
                "funding_events": value["funding_events"],  # type: ignore[index]
            }
            for symbol, value in report["symbols"].items()  # type: ignore[union-attr]
        },
    }
