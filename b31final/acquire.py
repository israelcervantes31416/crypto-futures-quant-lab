"""Consecutive one-minute perpetual history from official public monthly archives.

The B24 fifteen-minute panel already on disk carries the statistical power; what it cannot
give is a realistic fill.  One-minute open/high/low/close for the same span supplies the
execution layer: the first executable price after the decision, intrabar barrier ordering,
and a data-driven worst-case slippage bound.

GET only, no credentials, no order endpoints.  Every file is verified against the archive's
own published CHECKSUM before it is used.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import os
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np

from .paths import panel_root, raw_root

MONTHLY_KLINES = (
    "https://data.binance.vision/data/futures/um/monthly/klines/"
    "{symbol}/1m/{symbol}-1m-{month}.zip"
)
FUNDING_REST = "https://fapi.binance.com/fapi/v1/fundingRate"
USER_AGENT = "b31-final-synthesis-research/1.0"
MINUTE_MS = 60_000


class AcquireError(RuntimeError):
    """Fail-closed public-data acquisition error."""


def _atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_bytes(
        json.dumps(value, indent=2, sort_keys=True, allow_nan=False).encode() + b"\n"
    )
    os.replace(temporary, path)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _official_checksum(url: str) -> str:
    request = urllib.request.Request(url + ".CHECKSUM", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        text = response.read().decode("utf-8").strip()
    digest = text.split()[0].lower()
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise AcquireError(f"invalid official checksum at {url}.CHECKSUM")
    return digest


def _download(url: str, destination: Path, *, expected: str | None) -> dict:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_file():
        actual = _sha256_file(destination)
        if expected is None or actual == expected:
            return {"url": url, "path": str(destination), "sha256": actual,
                    "bytes": destination.stat().st_size, "action": "reused"}
        raise AcquireError(f"existing file hash mismatch: {destination}")
    temporary = destination.with_suffix(destination.suffix + ".part")
    temporary.unlink(missing_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    digest, size = hashlib.sha256(), 0
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            with temporary.open("wb") as output:
                while True:
                    block = response.read(1 << 20)
                    if not block:
                        break
                    output.write(block)
                    digest.update(block)
                    size += len(block)
                output.flush()
                os.fsync(output.fileno())
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    actual = digest.hexdigest()
    if expected is not None and actual != expected:
        temporary.unlink(missing_ok=True)
        raise AcquireError(f"official checksum mismatch for {url}")
    os.replace(temporary, destination)
    return {"url": url, "path": str(destination), "sha256": actual,
            "bytes": size, "action": "downloaded"}


def months_between(first: str, last: str) -> list[str]:
    start = dt.date.fromisoformat(first + "-01")
    end = dt.date.fromisoformat(last + "-01")
    out, cursor = [], start
    while cursor <= end:
        out.append(f"{cursor.year:04d}-{cursor.month:02d}")
        cursor = dt.date(cursor.year + cursor.month // 12, cursor.month % 12 + 1, 1)
    return out


def acquire_minutes(symbols: tuple[str, ...], first_month: str, last_month: str,
                    *, workers: int = 6, progress: bool = True) -> dict:
    """Download and checksum-verify every monthly one-minute archive in the span."""
    root = raw_root() / "klines_1m"
    tasks = [
        (symbol, month, MONTHLY_KLINES.format(symbol=symbol, month=month))
        for symbol in symbols
        for month in months_between(first_month, last_month)
    ]
    receipts: list[dict] = []
    missing: list[dict] = []

    def one(task):
        symbol, month, url = task
        destination = root / symbol / url.rsplit("/", 1)[-1]
        try:
            expected = _official_checksum(url)
        except Exception as error:
            return {"symbol": symbol, "month": month, "url": url,
                    "missing": f"{type(error).__name__}: {error}"}
        receipt = _download(url, destination, expected=expected)
        receipt.update(symbol=symbol, month=month, official_sha256=expected)
        return receipt

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(one, task): task for task in tasks}
        for number, future in enumerate(as_completed(futures), 1):
            row = future.result()
            (missing if "missing" in row else receipts).append(row)
            if progress and (number % 10 == 0 or number == len(tasks)):
                print(f"acquire {number}/{len(tasks)} "
                      f"ok={len(receipts)} missing={len(missing)} "
                      f"bytes={sum(r.get('bytes', 0) for r in receipts)}", flush=True)
    manifest = {
        "schema": "b31-minute-source-manifest-v1",
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "provider": "BINANCE_OFFICIAL_PUBLIC_DATA_VISION",
        "market": "USD-M perpetual",
        "resolution": "1m",
        "credentials_used": False,
        "orders_transmitted": False,
        "symbols": list(symbols),
        "first_month": first_month,
        "last_month": last_month,
        "files": sorted(receipts, key=lambda r: (r["symbol"], r["month"])),
        "unavailable": sorted(missing, key=lambda r: (r["symbol"], r["month"])),
    }
    identity = [
        {k: row[k] for k in ("symbol", "month", "sha256", "bytes")}
        for row in manifest["files"]
    ]
    manifest["source_dataset_sha256"] = hashlib.sha256(
        json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    _atomic_json(root / "source_manifest.json", manifest)
    return manifest


def _parse_month(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """Return (open_time_ms, ohlcv) for one monthly archive, validated and ordered."""
    archive = zipfile.ZipFile(path)
    names = archive.namelist()
    if len(names) != 1 or "/" in names[0] or "\\" in names[0]:
        archive.close()
        raise AcquireError(f"unsafe or multi-member archive: {path}")
    stamps: list[int] = []
    values: list[tuple[float, float, float, float, float, float]] = []
    with archive.open(names[0]) as binary:
        text = io.TextIOWrapper(binary, encoding="utf-8", newline="")
        for fields in csv.reader(text):
            if not fields or fields[0].startswith("open_time"):
                continue
            if len(fields) < 11:
                raise AcquireError(f"unexpected kline schema in {path}")
            stamp = int(float(fields[0]))
            if stamp > 10 ** 14:            # some archives publish microseconds
                stamp //= 1000
            stamps.append(stamp)
            values.append((
                float(fields[1]), float(fields[2]), float(fields[3]),
                float(fields[4]), float(fields[5]), float(fields[7]),
            ))
    archive.close()
    stamp_array = np.asarray(stamps, dtype=np.int64)
    value_array = np.asarray(values, dtype=np.float64)
    order = np.argsort(stamp_array, kind="stable")
    stamp_array, value_array = stamp_array[order], value_array[order]
    keep = np.concatenate([[True], np.diff(stamp_array) > 0])
    return stamp_array[keep], value_array[keep]


def build_minute_panel(symbols: tuple[str, ...], first_month: str, last_month: str,
                       *, progress: bool = True) -> dict:
    """Assemble one regular minute grid shared by every symbol; gaps stay NaN."""
    root = raw_root() / "klines_1m"
    manifest_path = root / "source_manifest.json"
    if not manifest_path.is_file():
        raise AcquireError("run acquire-minutes first")
    source = json.loads(manifest_path.read_text(encoding="utf-8"))
    start = int(dt.datetime.fromisoformat(first_month + "-01").replace(
        tzinfo=dt.timezone.utc).timestamp() * 1000)
    last = dt.date.fromisoformat(last_month + "-01")
    end_date = dt.date(last.year + last.month // 12, last.month % 12 + 1, 1)
    end = int(dt.datetime(end_date.year, end_date.month, 1,
                          tzinfo=dt.timezone.utc).timestamp() * 1000)
    grid = np.arange(start, end, MINUTE_MS, dtype=np.int64)
    index = {stamp: i for i, stamp in enumerate(grid.tolist())}
    fields = ("open", "high", "low", "close", "volume", "quote_volume")
    arrays = {f: np.full((grid.size, len(symbols)), np.nan) for f in fields}
    diagnostics = []
    for column, symbol in enumerate(symbols):
        filled = 0
        for month in months_between(first_month, last_month):
            path = root / symbol / f"{symbol}-1m-{month}.zip"
            if not path.is_file():
                continue
            stamps, values = _parse_month(path)
            rows = np.array([index.get(int(s), -1) for s in stamps], dtype=np.int64)
            keep = rows >= 0
            rows, values = rows[keep], values[keep]
            for k, name in enumerate(fields):
                arrays[name][rows, column] = values[:, k]
            filled += int(rows.size)
            if progress:
                print(f"panel {symbol} {month} rows={rows.size}", flush=True)
        observed = np.isfinite(arrays["close"][:, column])
        diagnostics.append({
            "symbol": symbol, "minutes_loaded": filled,
            "coverage": float(observed.mean()),
            "longest_gap_minutes": int(_longest_gap(observed)),
        })
    output = panel_root()
    output.mkdir(parents=True, exist_ok=True)
    array_path = output / "minute_panel.npz"
    np.savez_compressed(array_path, opens=grid, symbols=np.array(list(symbols)),
                        **arrays)
    manifest = {
        "schema": "b31-minute-panel-manifest-v1",
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "source_dataset_sha256": source["source_dataset_sha256"],
        "panel_file": str(array_path),
        "panel_file_sha256": _sha256_file(array_path),
        "panel_bytes": array_path.stat().st_size,
        "resolution_ms": MINUTE_MS,
        "minutes": int(grid.size),
        "symbols": list(symbols),
        "first_month": first_month,
        "last_month": last_month,
        "fields": list(fields),
        "causal_semantics": (
            "open_time is the bar start; a decision taken at the close of minute m may "
            "only be filled at the open of minute m+1 or later"
        ),
        "diagnostics": diagnostics,
    }
    manifest["dataset_id"] = "b31_minute_" + hashlib.sha256(
        json.dumps({k: manifest[k] for k in
                    ("source_dataset_sha256", "panel_file_sha256", "minutes", "symbols")},
                   sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()[:16]
    _atomic_json(output / "minute_panel_manifest.json", manifest)
    return manifest


def _longest_gap(observed: np.ndarray) -> int:
    worst = run = 0
    for value in observed:
        run = 0 if value else run + 1
        worst = max(worst, run)
    return worst


def acquire_funding(symbols: tuple[str, ...], first_month: str, last_month: str) -> dict:
    """Public funding-rate history, paged, monotone-checked."""
    root = raw_root() / "funding"
    root.mkdir(parents=True, exist_ok=True)
    start = int(dt.datetime.fromisoformat(first_month + "-01").replace(
        tzinfo=dt.timezone.utc).timestamp() * 1000)
    last = dt.date.fromisoformat(last_month + "-01")
    end_date = dt.date(last.year + last.month // 12, last.month % 12 + 1, 1)
    end = int(dt.datetime(end_date.year, end_date.month, 1,
                          tzinfo=dt.timezone.utc).timestamp() * 1000)
    receipts = []
    for symbol in symbols:
        rows: list[dict] = []
        cursor = start
        while cursor < end:
            query = urllib.parse.urlencode(
                {"symbol": symbol, "startTime": cursor, "endTime": end, "limit": 1000}
            )
            request = urllib.request.Request(
                FUNDING_REST + "?" + query, headers={"User-Agent": USER_AGENT}
            )
            with urllib.request.urlopen(request, timeout=60) as response:
                page = json.loads(response.read().decode("utf-8"))
            if not page:
                break
            rows.extend(page)
            nxt = int(page[-1]["fundingTime"]) + 1
            if nxt <= cursor:
                break
            cursor = nxt
            if len(page) < 1000:
                break
        stamps = [int(row["fundingTime"]) for row in rows]
        if stamps != sorted(set(stamps)):
            raise AcquireError(f"non-monotone funding history for {symbol}")
        destination = root / f"{symbol}.json"
        _atomic_json(destination, rows)
        receipts.append({"symbol": symbol, "rows": len(rows),
                         "path": str(destination),
                         "sha256": _sha256_file(destination)})
        print(f"funding {symbol}: {len(rows)} rows", flush=True)
    manifest = {
        "schema": "b31-funding-manifest-v1",
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "source": FUNDING_REST,
        "credentials_used": False,
        "files": receipts,
    }
    _atomic_json(root / "funding_manifest.json", manifest)
    return manifest
