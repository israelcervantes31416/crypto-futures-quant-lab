"""B24 multiyear causal panel, point-in-time universe and sealed splits.

Lineage: the panel/sealed-loader pattern was reviewed from B23 commit
da5bc108 through ``b22lab/data.py`` and inherited ``b10alpha/dataset.py`` /
``b10alpha/universe.py``.  B24 removes dependence on the rejected B22/B23
signals, derives availability exclusively from observed archives, retains
delisted configured contracts, and never fills missing history synthetically.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from .archive import (
    ArchiveLedger,
    CONFIG_PATH,
    B24ArchiveError,
    load_config,
    sha256_file,
)
from .paths import B24_RESEARCH_ROOT

M15_MS = 900_000
DAY_MS = 86_400_000
FIELDS = (
    "open",
    "high",
    "low",
    "close",
    "volume",
    "quote_volume",
    "trade_count",
    "taker_buy_base",
    "taker_buy_quote",
    "mark_close",
    "index_close",
    "premium_close",
    "funding_applied",
)
TRADE_FIELDS = FIELDS[:9]
PRICE_FEEDS = {
    "markPriceKlines": "mark_close",
    "indexPriceKlines": "index_close",
    "premiumIndexKlines": "premium_close",
}


class B24PanelError(RuntimeError):
    """Dataset integrity, sealing or causal-access failure."""


class SealedSplitAccessError(B24PanelError):
    """Research code attempted to open a sealed B24 split."""


def _utc_ms(text: str) -> int:
    value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return int(value.timestamp() * 1000)


def _utc(timestamp_ms: int | None) -> str | None:
    if timestamp_ms is None:
        return None
    return datetime.fromtimestamp(
        timestamp_ms / 1000, tz=timezone.utc
    ).isoformat()


def _grid(config: dict) -> np.ndarray:
    start = _utc_ms(config["splits"]["warmup"]["start_utc"])
    end = _utc_ms(config["splits"]["test"]["end_utc_exclusive"])
    return np.arange(start, end, M15_MS, dtype=np.int64)


def _split_masks(config: dict, opens: np.ndarray) -> dict[str, np.ndarray]:
    result = {}
    for name in ("warmup", "train", "validation", "test"):
        spec = config["splits"][name]
        result[name.upper()] = (
            (opens >= _utc_ms(spec["start_utc"]))
            & (opens < _utc_ms(spec["end_utc_exclusive"]))
        )
    return result


def _zip_rows(path: Path) -> list[list[str]]:
    with zipfile.ZipFile(path) as archive:
        bad = archive.testzip()
        if bad is not None:
            raise B24PanelError(f"ZIP CRC failure {path}: {bad}")
        names = [
            name for name in archive.namelist()
            if not name.endswith("/") and name.lower().endswith(".csv")
        ]
        if len(names) != 1:
            raise B24PanelError(f"expected one CSV in {path}, found {len(names)}")
        body = archive.read(names[0]).decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(body)))
    if rows and rows[0] and not rows[0][0].lstrip("-").isdigit():
        rows = rows[1:]
    return rows


def _empty_panel(bars: int) -> dict[str, np.ndarray]:
    result = {
        field: np.full(bars, np.nan, dtype=np.float64)
        for field in FIELDS
    }
    result["funding_applied"][:] = 0.0
    return result


def _assign(
    target: np.ndarray,
    *,
    index: int,
    value: float,
    duplicate_counter: list[int],
) -> None:
    if not math.isfinite(value):
        return
    previous = target[index]
    if math.isfinite(previous):
        duplicate_counter[0] += 1
        if not math.isclose(previous, value, rel_tol=1e-12, abs_tol=1e-12):
            raise B24PanelError("conflicting duplicate archive observation")
        return
    target[index] = value


def build_symbol_arrays(
    root: Path,
    ledger: ArchiveLedger,
    symbol: str,
    opens: np.ndarray,
) -> tuple[dict[str, np.ndarray], dict]:
    arrays = _empty_panel(opens.size)
    start = int(opens[0])
    off_grid = 0
    malformed = 0
    duplicates = [0]
    rows_by_feed = {feed: 0 for feed in (
        "klines", *PRICE_FEEDS, "fundingRate"
    )}
    entries = sorted(
        (
            row for row in ledger.entries.values()
            if row["symbol"] == symbol
        ),
        key=lambda row: (row["feed"], row["month"]),
    )
    for entry in entries:
        path = root / entry["relative_path"]
        if sha256_file(path) != entry["official_sha256"]:
            raise B24PanelError(f"archive hash mismatch: {path}")
        feed = entry["feed"]
        for row in _zip_rows(path):
            try:
                if feed == "fundingRate":
                    timestamp = int(float(row[0]))
                    rounded = int(round(timestamp / M15_MS) * M15_MS)
                    index = (rounded - start) // M15_MS - 1
                    if 0 <= index < opens.size:
                        arrays["funding_applied"][index] += float(row[2])
                        rows_by_feed[feed] += 1
                    continue
                timestamp = int(float(row[0]))
                delta = timestamp - start
                if delta % M15_MS:
                    off_grid += 1
                    continue
                index = delta // M15_MS
                if not 0 <= index < opens.size:
                    continue
                if feed == "klines":
                    values = (
                        float(row[1]),
                        float(row[2]),
                        float(row[3]),
                        float(row[4]),
                        float(row[5]),
                        float(row[7]),
                        float(row[8]),
                        float(row[9]),
                        float(row[10]),
                    )
                    for field, value in zip(TRADE_FIELDS, values):
                        _assign(
                            arrays[field],
                            index=index,
                            value=value,
                            duplicate_counter=duplicates,
                        )
                elif feed in PRICE_FEEDS:
                    _assign(
                        arrays[PRICE_FEEDS[feed]],
                        index=index,
                        value=float(row[4]),
                        duplicate_counter=duplicates,
                    )
                else:
                    raise B24PanelError(f"unexpected feed in ledger: {feed}")
                rows_by_feed[feed] += 1
            except (IndexError, TypeError, ValueError):
                malformed += 1
    close_ok = np.isfinite(arrays["close"])
    if np.any(close_ok & (
        ~np.isfinite(arrays["open"])
        | ~np.isfinite(arrays["high"])
        | ~np.isfinite(arrays["low"])
    )):
        raise B24PanelError(f"incomplete OHLC tuple for {symbol}")
    available_indices = np.flatnonzero(close_ok)
    quality = {
        "symbol": symbol,
        "rows_by_feed": rows_by_feed,
        "bars_available": int(close_ok.sum()),
        "bars_total": int(opens.size),
        "first_available_ms": (
            int(opens[available_indices[0]]) if available_indices.size else None
        ),
        "first_available_utc": (
            _utc(int(opens[available_indices[0]]))
            if available_indices.size else None
        ),
        "last_available_ms": (
            int(opens[available_indices[-1]]) if available_indices.size else None
        ),
        "last_available_utc": (
            _utc(int(opens[available_indices[-1]]))
            if available_indices.size else None
        ),
        "off_grid_rows": off_grid,
        "malformed_rows": malformed,
        "duplicate_field_observations": duplicates[0],
        "synthetic_rows": 0,
        "coverage": {
            field: float(np.isfinite(values).mean())
            for field, values in arrays.items()
            if field != "funding_applied"
        },
        "funding_events": int(np.count_nonzero(arrays["funding_applied"])),
    }
    return arrays, quality


def _month_starts(start_ms: int, end_ms: int) -> list[int]:
    current = datetime.fromtimestamp(start_ms / 1000, tz=timezone.utc)
    current = current.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    out = []
    while int(current.timestamp() * 1000) < end_ms:
        timestamp = int(current.timestamp() * 1000)
        if timestamp >= start_ms:
            out.append(timestamp)
        if current.month == 12:
            current = current.replace(year=current.year + 1, month=1)
        else:
            current = current.replace(month=current.month + 1)
    return out


def build_point_in_time_universe(
    opens: np.ndarray,
    panels: dict[str, dict[str, np.ndarray]],
    *,
    minimum_days_since_first_bar: int = 90,
    trailing_days: int = 30,
    maximum_active_symbols: int = 20,
    minimum_active_symbols: int = 4,
) -> dict[str, list[str]]:
    """Monthly selection from information strictly before each month.

    A contract becomes eligible only after 90 observed days.  It must have at
    least 90% close coverage and observations in the final seven days of the
    trailing window, so delisted contracts leave naturally without consulting
    a future exchange-status snapshot.  Ranking uses only trailing quote volume.
    """
    months = _month_starts(int(opens[0]), int(opens[-1]) + M15_MS)
    result: dict[str, list[str]] = {}
    minimum_bars = int(trailing_days * DAY_MS / M15_MS * 0.90)
    recent_bars = int(7 * DAY_MS / M15_MS * 0.90)
    for month in months:
        start = month - trailing_days * DAY_MS
        window = (opens >= start) & (opens < month)
        recent = (opens >= month - 7 * DAY_MS) & (opens < month)
        scored = []
        for symbol, arrays in panels.items():
            finite = np.isfinite(arrays["close"])
            first = np.flatnonzero(finite)
            if not first.size:
                continue
            first_ms = int(opens[first[0]])
            if first_ms > month - minimum_days_since_first_bar * DAY_MS:
                continue
            if int((finite & window).sum()) < minimum_bars:
                continue
            if int((finite & recent).sum()) < recent_bars:
                continue
            quote = arrays["quote_volume"][window & finite]
            if quote.size < minimum_bars or not np.all(np.isfinite(quote)):
                continue
            score = float(np.median(quote))
            if score <= 0:
                continue
            scored.append((symbol, score))
        scored.sort(key=lambda item: (-item[1], item[0]))
        selected = [symbol for symbol, _ in scored[:maximum_active_symbols]]
        if len(selected) < minimum_active_symbols:
            selected = []
        result[str(month)] = selected
    return result


def _artifact_entry(
    root: Path, path: Path, *, split: str, symbol: str
) -> dict:
    return {
        "relative_path": path.relative_to(root).as_posix(),
        "sha256": sha256_file(path),
        "bytes": path.stat().st_size,
        "split": split,
        "symbol": symbol,
    }


def build_dataset() -> dict:
    config = load_config()
    root = B24_RESEARCH_ROOT
    ledger = ArchiveLedger(root)
    expected_feeds = set(config["feeds"])
    available_feeds = {row["feed"] for row in ledger.entries.values()}
    if expected_feeds - available_feeds:
        raise B24PanelError(
            f"core acquisition incomplete: {sorted(expected_feeds - available_feeds)}"
        )
    out_root = root / "dataset"
    manifest_path = out_root / "manifest.json"
    if manifest_path.exists():
        raise B24PanelError("B24 dataset already exists; silent rebuild forbidden")
    opens = _grid(config)
    masks = _split_masks(config, opens)
    panels: dict[str, dict[str, np.ndarray]] = {}
    quality: dict[str, dict] = {}
    for symbol in config["symbols"]:
        arrays, row = build_symbol_arrays(root, ledger, symbol, opens)
        panels[symbol] = arrays
        quality[symbol] = row
        print(
            f"panel {symbol} {row['bars_available']}/{row['bars_total']}",
            flush=True,
        )
    universe = build_point_in_time_universe(opens, panels)
    artifacts = []
    for symbol in config["symbols"]:
        arrays = panels[symbol]
        for split in ("WARMUP", "TRAIN", "VALIDATION", "TEST"):
            mask = masks[split]
            folder = (
                "research"
                if split in {"WARMUP", "TRAIN"}
                else "sealed"
            )
            path = out_root / folder / f"{split}_{symbol}.npz"
            path.parent.mkdir(parents=True, exist_ok=True)
            np.savez_compressed(
                path,
                opens=opens[mask],
                **{field: values[mask] for field, values in arrays.items()},
            )
            artifacts.append(
                _artifact_entry(root, path, split=split, symbol=symbol)
            )
    universe_path = out_root / "universe_monthly.json"
    universe_path.write_text(
        json.dumps(universe, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    exchange_meta = json.loads(
        (root / "raw/reference/exchangeInfo.meta.json").read_text(
            encoding="utf-8"
        )
    )
    lineage = {
        "system_id": "B24-MULTIYEAR-ROBUST-ALPHA",
        "source": "BINANCE_DATA_VISION_PUBLIC_MONTHLY_ARCHIVES",
        "config_sha256": sha256_file(CONFIG_PATH),
        "archive_journal_sha256": sha256_file(ledger.journal_path),
        "archive_missing_sha256": sha256_file(ledger.missing_path),
        "exchange_info_snapshot_sha256": exchange_meta["sha256"],
        "exchange_info_historical_causality": False,
        "exchange_info_use": "current execution-reference only; not alpha/universe",
        "symbols": config["symbols"],
        "known_delisted_retained": config["known_delisted_in_configured_universe"],
        "splits": config["splits"],
        "universe_rule": {
            "frequency": "MONTHLY",
            "minimum_days_since_first_observed_bar": 90,
            "trailing_liquidity_days": 30,
            "minimum_trailing_coverage": 0.90,
            "recent_activity_days": 7,
            "maximum_active_symbols": 20,
            "minimum_active_symbols": 4,
            "future_status_used": False,
        },
        "synthetic_history": False,
    }
    dataset_id = "b24_multiyear_" + hashlib.sha256(
        json.dumps(lineage, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()[:20]
    manifest = {
        "schema": "track-b-b24-dataset-manifest-v1",
        "state": "COMPLETE",
        "dataset_id": dataset_id,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "lineage": lineage,
        "quality": quality,
        "universe_monthly_sha256": sha256_file(universe_path),
        "sealed_splits": ["VALIDATION", "TEST"],
        "sealed_splits_opened": [],
        "artifacts": sorted(
            artifacts, key=lambda row: row["relative_path"]
        ),
        "mainnet_authenticated": False,
        "real_money": False,
    }
    out_root.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(
        f"DATASET_COMPLETE {dataset_id} symbols={len(config['symbols'])} "
        f"bars={opens.size}",
        flush=True,
    )
    return manifest


@dataclass(frozen=True)
class Panel:
    dataset_id: str
    manifest_sha256: str
    symbols: tuple[str, ...]
    opens: np.ndarray
    arrays: dict[str, np.ndarray]
    universe_monthly: dict[int, tuple[str, ...]]
    split: str

    @property
    def bars(self) -> int:
        return int(self.opens.size)

    def field(self, name: str) -> np.ndarray:
        return self.arrays[name]

    def universe_mask(self) -> np.ndarray:
        mask = np.zeros((self.bars, len(self.symbols)), dtype=bool)
        symbol_index = {symbol: i for i, symbol in enumerate(self.symbols)}
        months = sorted(self.universe_monthly)
        for i, month in enumerate(months):
            end = months[i + 1] if i + 1 < len(months) else 2**63 - 1
            rows = (self.opens >= month) & (self.opens < end)
            for symbol in self.universe_monthly[month]:
                column = symbol_index.get(symbol)
                if column is not None:
                    mask[rows, column] = True
        mask &= np.isfinite(self.field("close"))
        return mask


def assert_research_split(split: str) -> None:
    value = split.upper()
    if value in {"VALIDATION", "TEST"}:
        raise SealedSplitAccessError(
            f"B24 split {value} is sealed and unavailable to research code"
        )
    if value not in {"WARMUP", "TRAIN"}:
        raise B24PanelError(f"unknown research split: {split}")


def _load_split(split: str, *, verify_hashes: bool = True) -> Panel:
    assert_research_split(split)
    split = split.upper()
    root = B24_RESEARCH_ROOT
    manifest_path = root / "dataset/manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    symbols = tuple(manifest["lineage"]["symbols"])
    matrices = {field: [] for field in FIELDS}
    opens = None
    entries = {
        row["relative_path"]: row for row in manifest["artifacts"]
    }
    for symbol in symbols:
        relative = f"dataset/research/{split}_{symbol}.npz"
        path = root / relative
        if verify_hashes:
            row = entries.get(relative)
            if row is None or sha256_file(path) != row["sha256"]:
                raise B24PanelError(f"artifact hash mismatch: {relative}")
        with np.load(path) as data:
            local_opens = data["opens"].copy()
            if opens is None:
                opens = local_opens
            elif not np.array_equal(opens, local_opens):
                raise B24PanelError("symbol grids are not identical")
            for field in FIELDS:
                matrices[field].append(data[field].copy())
    arrays = {
        field: np.column_stack(values)
        for field, values in matrices.items()
    }
    universe_raw = json.loads(
        (root / "dataset/universe_monthly.json").read_text(encoding="utf-8")
    )
    universe = {
        int(month): tuple(symbols_)
        for month, symbols_ in universe_raw.items()
        if int(month) <= int(opens[-1])
    }
    return Panel(
        dataset_id=manifest["dataset_id"],
        manifest_sha256=sha256_file(manifest_path),
        symbols=symbols,
        opens=opens,
        arrays=arrays,
        universe_monthly=universe,
        split=split,
    )


def load_train_panel(*, verify_hashes: bool = True) -> Panel:
    warmup = _load_split("WARMUP", verify_hashes=verify_hashes)
    train = _load_split("TRAIN", verify_hashes=verify_hashes)
    if warmup.symbols != train.symbols:
        raise B24PanelError("warmup/train symbol mismatch")
    arrays = {
        field: np.vstack([warmup.field(field), train.field(field)])
        for field in FIELDS
    }
    return Panel(
        dataset_id=train.dataset_id,
        manifest_sha256=train.manifest_sha256,
        symbols=train.symbols,
        opens=np.concatenate([warmup.opens, train.opens]),
        arrays=arrays,
        universe_monthly={
            **warmup.universe_monthly,
            **train.universe_monthly,
        },
        split="WARMUP+TRAIN",
    )


def build_inventory(*, verify_archives: bool = True) -> dict:
    """Inventory verified local external data without opening sealed panels."""
    config = load_config()
    root = B24_RESEARCH_ROOT
    ledger = ArchiveLedger(root)
    duplicate_keys = 0
    lines = []
    if ledger.journal_path.is_file():
        for line in ledger.journal_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                lines.append(json.loads(line))
        duplicate_keys = len(lines) - len({row["key"] for row in lines})
    records = []
    for feed in config["feeds"]:
        for symbol in config["symbols"]:
            rows = [
                row for row in ledger.entries.values()
                if row["feed"] == feed and row["symbol"] == symbol
            ]
            months = sorted(row["month"] for row in rows)
            invalid = []
            if verify_archives:
                for row in rows:
                    path = root / row["relative_path"]
                    if (
                        not path.is_file()
                        or sha256_file(path) != row["official_sha256"]
                    ):
                        invalid.append(row["month"])
            records.append({
                "feed": feed,
                "symbol": symbol,
                "first_month": months[0] if months else None,
                "last_month": months[-1] if months else None,
                "months_observed": len(months),
                "bytes": sum(row["bytes"] for row in rows),
                "invalid_hash_months": invalid,
                "synthetic_observations": 0,
                "causal_availability": (
                    "bar close at or after archive row close; funding only "
                    "after settlement timestamp"
                ),
                "location": (
                    str(root / "raw/archive" / feed / symbol)
                ),
            })
    value = {
        "schema": "b24-external-data-inventory-v1",
        "scope": "LOCAL_EXTERNAL_READ_ONLY",
        "root": str(root),
        "config_sha256": sha256_file(CONFIG_PATH),
        "journal_sha256": (
            sha256_file(ledger.journal_path)
            if ledger.journal_path.is_file() else None
        ),
        "missing_sha256": (
            sha256_file(ledger.missing_path)
            if ledger.missing_path.is_file() else None
        ),
        "journal_rows": len(lines),
        "journal_unique_keys": len(ledger.entries),
        "journal_duplicate_keys": duplicate_keys,
        "missing_keys": len(ledger.missing),
        "feeds": records,
        "archive_hashes_valid": not any(
            row["invalid_hash_months"] for row in records
        ),
        "sealed_splits_opened": [],
        "enhanced": {
            "acquired": False,
            "used_by_primary_strategy": False,
            "reason": (
                "CORE is sufficient for the registered primary strategy; "
                "high-volume ENHANCED archives were not needed for TRAIN."
            ),
        },
        "mainnet_authenticated": False,
        "real_money": False,
    }
    target = root / "inventory/inventory.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(value, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return value
