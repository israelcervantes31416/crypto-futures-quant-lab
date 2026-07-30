"""Official event-level acquisition and causal five-second dataset builder."""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import math
import os
import time
import urllib.parse
import urllib.request
import zipfile
from bisect import bisect_right
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .contracts import canonical_bytes, contract_hash, load_contract, sha256_bytes
from .paths import dataset_root, raw_root

DAY_MS = 86_400_000
BUCKET_MS = 5_000
BUCKETS_PER_DAY = DAY_MS // BUCKET_MS
DIMENSIONS = ("spot_buy", "spot_sell", "perp_buy", "perp_sell")
SERIES_KINDS = ("premium_1m", "mark_1m", "index_1m")


class EventDataError(RuntimeError):
    """Fail-closed B29 public-data error."""


def _atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_bytes(
        json.dumps(value, indent=2, sort_keys=True, allow_nan=False).encode()
        + b"\n"
    )
    os.replace(temporary, path)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _download(url: str, destination: Path, *, expected_sha256: str | None) -> dict:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_file():
        actual = _sha256_file(destination)
        if expected_sha256 is None or actual == expected_sha256:
            return {
                "url": url,
                "path": str(destination),
                "sha256": actual,
                "bytes": destination.stat().st_size,
                "action": "reused",
            }
        raise EventDataError(f"existing hash mismatch: {destination}")
    temporary = destination.with_suffix(destination.suffix + ".part")
    if temporary.exists():
        temporary.unlink()
    request = urllib.request.Request(
        url, headers={"User-Agent": "b29-event-level-research/1.0"}
    )
    digest = hashlib.sha256()
    size = 0
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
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
    if expected_sha256 is not None and actual != expected_sha256:
        temporary.unlink(missing_ok=True)
        raise EventDataError(
            f"official checksum mismatch for {url}: {actual} != {expected_sha256}"
        )
    os.replace(temporary, destination)
    return {
        "url": url,
        "path": str(destination),
        "sha256": actual,
        "bytes": size,
        "action": "downloaded",
    }


def _checksum(url: str) -> str:
    with urllib.request.urlopen(url + ".CHECKSUM", timeout=45) as response:
        text = response.read().decode("utf-8").strip()
    digest = text.split()[0].lower()
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise EventDataError(f"invalid official checksum at {url}.CHECKSUM")
    return digest


def _archive_name(kind: str, symbol: str, day: str) -> str:
    if kind in SERIES_KINDS:
        return f"{symbol}-1m-{day}.zip"
    return f"{symbol}-{kind.replace('_aggtrades', '-aggTrades')}-{day}.zip"


def acquire(*, progress: bool = True) -> dict:
    """Download and checksum-verify only the predeclared complete UTC days."""
    contract = load_contract()
    root = raw_root()
    receipts: list[dict] = []
    templates = contract["sources"]
    tasks: list[tuple[str, str, str, str]] = []
    for day in contract["days"]:
        for symbol in contract["symbols"]:
            for kind in (
                "spot_aggtrades",
                "futures_aggtrades",
                "futures_metrics",
                *SERIES_KINDS,
            ):
                url = templates[kind].format(symbol=symbol, day=day)
                tasks.append((kind, symbol, day, url))
    def acquire_one(task: tuple[str, str, str, str]) -> dict:
        kind, symbol, day, url = task
        name = url.rsplit("/", 1)[-1]
        destination = root / kind / symbol / name
        official = _checksum(url)
        receipt = _download(url, destination, expected_sha256=official)
        receipt.update(
            kind=kind,
            symbol=symbol,
            day=day,
            official_sha256=official,
        )
        return receipt

    with ThreadPoolExecutor(max_workers=6) as executor:
        futures = {executor.submit(acquire_one, task): task for task in tasks}
        for number, future in enumerate(as_completed(futures), 1):
            receipts.append(future.result())
            if progress and (number % 20 == 0 or number == len(tasks)):
                print(
                    f"acquire {number}/{len(tasks)} "
                    f"bytes={sum(r['bytes'] for r in receipts)}",
                    flush=True,
                )
    funding_receipts = _acquire_funding(contract)
    receipts.extend(funding_receipts)
    manifest = {
        "schema": "b29-source-manifest-v1",
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "contract_sha256": contract_hash(),
        "provider": "BINANCE_OFFICIAL_PUBLIC",
        "credentials_used": False,
        "orders_transmitted": False,
        "days": contract["days"],
        "symbols": contract["symbols"],
        "files": sorted(
            receipts, key=lambda row: (row["kind"], row["symbol"], row.get("day", ""))
        ),
    }
    source_identity = {
        "provider": manifest["provider"],
        "days": manifest["days"],
        "symbols": manifest["symbols"],
        "files": [
            {
                key: row[key]
                for key in ("kind", "symbol", "day", "url", "sha256", "bytes")
            }
            for row in manifest["files"]
        ],
    }
    manifest["source_dataset_sha256"] = sha256_bytes(
        canonical_bytes(source_identity)
    )
    manifest["manifest_sha256"] = sha256_bytes(canonical_bytes(manifest))
    _atomic_json(root / "source_manifest.json", manifest)
    return manifest


def _acquire_funding(contract: dict) -> list[dict]:
    root = raw_root() / "funding_rest"
    root.mkdir(parents=True, exist_ok=True)
    start = int(
        dt.datetime.fromisoformat(contract["days"][0])
        .replace(tzinfo=dt.timezone.utc)
        .timestamp()
        * 1000
    ) - DAY_MS
    end = int(
        (
            dt.datetime.fromisoformat(contract["days"][-1])
            .replace(tzinfo=dt.timezone.utc)
            + dt.timedelta(days=1)
        ).timestamp()
        * 1000
    )
    receipts = []
    for symbol in contract["symbols"]:
        query = urllib.parse.urlencode(
            {"symbol": symbol, "startTime": start, "endTime": end, "limit": 1000}
        )
        url = contract["sources"]["funding_rest"] + "?" + query
        destination = root / f"{symbol}-{start}-{end}.json"
        receipt = _download(url, destination, expected_sha256=None)
        rows = json.loads(destination.read_text(encoding="utf-8"))
        if not isinstance(rows, list) or not rows:
            raise EventDataError(f"empty public funding history for {symbol}")
        previous = -1
        for row in rows:
            stamp = int(row["fundingTime"])
            float(row["fundingRate"])
            if stamp <= previous:
                raise EventDataError(f"non-monotone funding history for {symbol}")
            previous = stamp
        receipt.update(kind="funding_rest", symbol=symbol, day="")
        receipts.append(receipt)
    return receipts


def verify_sources() -> dict:
    path = raw_root() / "source_manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    expected = manifest.pop("manifest_sha256")
    actual = sha256_bytes(canonical_bytes(manifest))
    if actual != expected:
        raise EventDataError("source manifest self-hash mismatch")
    checked = 0
    for row in manifest["files"]:
        source = Path(row["path"])
        if not source.is_file() or _sha256_file(source) != row["sha256"]:
            raise EventDataError(f"source file hash mismatch: {source}")
        checked += 1
    manifest["manifest_sha256"] = expected
    return {
        "files_checked": checked,
        "manifest_sha256": expected,
        "source_dataset_sha256": manifest["source_dataset_sha256"],
    }


def _day_start_ms(day: str) -> int:
    return int(
        dt.datetime.fromisoformat(day)
        .replace(tzinfo=dt.timezone.utc)
        .timestamp()
        * 1000
    )


@dataclass
class DayArrays:
    counts: np.ndarray
    log_marks: np.ndarray
    signed_impact: np.ndarray
    price: np.ndarray
    last_event_us: np.ndarray
    age_ms: np.ndarray
    premium: np.ndarray
    mark: np.ndarray
    index: np.ndarray
    metrics: np.ndarray
    funding: np.ndarray
    funding_event: np.ndarray
    events: np.ndarray
    native_microseconds: np.ndarray


def _empty_day() -> DayArrays:
    return DayArrays(
        counts=np.zeros((BUCKETS_PER_DAY, 4), dtype=np.int32),
        log_marks=np.zeros((BUCKETS_PER_DAY, 4), dtype=np.float32),
        signed_impact=np.zeros((BUCKETS_PER_DAY, 4), dtype=np.float32),
        price=np.full((BUCKETS_PER_DAY, 2), np.nan, dtype=np.float64),
        last_event_us=np.full((BUCKETS_PER_DAY, 2), -1, dtype=np.int64),
        age_ms=np.full((BUCKETS_PER_DAY, 2), np.iinfo(np.int32).max, dtype=np.int32),
        premium=np.full(BUCKETS_PER_DAY, np.nan, dtype=np.float64),
        mark=np.full(BUCKETS_PER_DAY, np.nan, dtype=np.float64),
        index=np.full(BUCKETS_PER_DAY, np.nan, dtype=np.float64),
        metrics=np.full((BUCKETS_PER_DAY, 6), np.nan, dtype=np.float64),
        funding=np.full(BUCKETS_PER_DAY, np.nan, dtype=np.float64),
        funding_event=np.zeros(BUCKETS_PER_DAY, dtype=np.float64),
        events=np.zeros(2, dtype=np.int64),
        native_microseconds=np.zeros(2, dtype=np.int64),
    )


def _single_zip_member(path: Path):
    archive = zipfile.ZipFile(path)
    names = archive.namelist()
    if len(names) != 1 or "/" in names[0] or "\\" in names[0]:
        archive.close()
        raise EventDataError(f"unsafe or multi-member archive: {path}")
    return archive, archive.open(names[0])


def _aggregate_trades(
    path: Path, arrays: DayArrays, *, day_start: int, market: int
) -> dict:
    archive, binary = _single_zip_member(path)
    last_timestamp_us = -1
    last_agg_id = -1
    previous_price = None
    saw_microseconds = False
    saw_milliseconds = False
    last_bucket_stamp = np.full(BUCKETS_PER_DAY, -1, dtype=np.int64)
    last_bucket_id = np.full(BUCKETS_PER_DAY, -1, dtype=np.int64)
    parsed = 0
    collisions = 0
    try:
        for raw in binary:
            fields = raw.rstrip(b"\r\n").split(b",")
            if fields and fields[0] in (b"agg_trade_id", b"a"):
                continue
            expected = 8 if market == 0 else 7
            if len(fields) != expected:
                raise EventDataError(f"unexpected aggTrades schema in {path}")
            agg_id = int(fields[0])
            price = float(fields[1])
            quantity = float(fields[2])
            timestamp_raw = int(fields[5])
            native_microseconds = timestamp_raw >= 10**15
            saw_microseconds = saw_microseconds or native_microseconds
            saw_milliseconds = saw_milliseconds or not native_microseconds
            timestamp_us = timestamp_raw if native_microseconds else timestamp_raw * 1000
            timestamp_ms = timestamp_us // 1000
            maker = fields[6].lower() == b"true"
            if timestamp_us < last_timestamp_us or agg_id <= last_agg_id:
                raise EventDataError(f"non-causal aggregate trades in {path}")
            if timestamp_us == last_timestamp_us:
                collisions += 1
            last_timestamp_us, last_agg_id = timestamp_us, agg_id
            bucket = (timestamp_ms - day_start) // BUCKET_MS
            if bucket < 0 or bucket >= BUCKETS_PER_DAY:
                raise EventDataError(f"event outside declared UTC day in {path}")
            side = 1 if maker else 0
            dimension = market * 2 + side
            notional = price * quantity
            arrays.counts[bucket, dimension] += 1
            arrays.log_marks[bucket, dimension] += math.log1p(notional / 1000.0)
            if previous_price is not None and price > 0 and previous_price > 0:
                signed = -1.0 if maker else 1.0
                arrays.signed_impact[bucket, dimension] += (
                    signed
                    * abs(math.log(price / previous_price))
                    * math.log1p(notional / 1000.0)
                )
            previous_price = price
            if (
                timestamp_us > last_bucket_stamp[bucket]
                or (
                    timestamp_us == last_bucket_stamp[bucket]
                    and agg_id > last_bucket_id[bucket]
                )
            ):
                arrays.price[bucket, market] = price
                arrays.last_event_us[bucket, market] = timestamp_us
                last_bucket_stamp[bucket] = timestamp_us
                last_bucket_id[bucket] = agg_id
            parsed += 1
    finally:
        binary.close()
        archive.close()
    arrays.events[market] = parsed
    if saw_microseconds and saw_milliseconds:
        raise EventDataError(f"mixed timestamp resolutions in {path}")
    arrays.native_microseconds[market] = int(saw_microseconds)
    return {
        "events": parsed,
        "same_native_timestamp_collisions": collisions,
        "native_resolution": "microsecond" if saw_microseconds else "millisecond",
    }


def _carry_prices(arrays: DayArrays, day_start: int) -> None:
    for market in (0, 1):
        last = math.nan
        last_stamp = -1
        for bucket in range(BUCKETS_PER_DAY):
            value = arrays.price[bucket, market]
            if math.isfinite(value):
                last = value
                last_stamp = arrays.last_event_us[bucket, market] // 1000
            elif math.isfinite(last):
                arrays.price[bucket, market] = last
            if last_stamp >= 0:
                age = day_start + (bucket + 1) * BUCKET_MS - 1 - last_stamp
                arrays.age_ms[bucket, market] = min(
                    age, np.iinfo(np.int32).max
                )


def _load_kline(path: Path, day_start: int) -> tuple[np.ndarray, int]:
    values = np.full(BUCKETS_PER_DAY, np.nan, dtype=np.float64)
    archive, binary = _single_zip_member(path)
    published = 0
    try:
        text = io.TextIOWrapper(binary, encoding="utf-8", newline="")
        reader = csv.reader(text)
        for fields in reader:
            if fields and fields[0] == "open_time":
                continue
            if len(fields) != 12:
                raise EventDataError(f"unexpected kline schema in {path}")
            available_ms = int(fields[6])
            bucket = (available_ms - day_start) // BUCKET_MS
            if 0 <= bucket < BUCKETS_PER_DAY:
                values[bucket] = float(fields[4])
                published += 1
    finally:
        binary.close()
        archive.close()
    _carry(values)
    return values, published


def _load_metrics(path: Path, day_start: int) -> tuple[np.ndarray, int]:
    values = np.full((BUCKETS_PER_DAY, 6), np.nan, dtype=np.float64)
    archive, binary = _single_zip_member(path)
    published = 0
    try:
        text = io.TextIOWrapper(binary, encoding="utf-8", newline="")
        reader = csv.DictReader(text)
        expected = {
            "create_time",
            "symbol",
            "sum_open_interest",
            "sum_open_interest_value",
            "count_toptrader_long_short_ratio",
            "sum_toptrader_long_short_ratio",
            "count_long_short_ratio",
            "sum_taker_long_short_vol_ratio",
        }
        if set(reader.fieldnames or []) != expected:
            raise EventDataError(f"unexpected metrics schema in {path}")
        for row in reader:
            available = dt.datetime.strptime(
                row["create_time"], "%Y-%m-%d %H:%M:%S"
            ).replace(tzinfo=dt.timezone.utc)
            bucket = (int(available.timestamp() * 1000) - day_start) // BUCKET_MS
            if 0 <= bucket < BUCKETS_PER_DAY:
                values[bucket] = [
                    float(row["sum_open_interest"]),
                    float(row["sum_open_interest_value"]),
                    float(row["count_toptrader_long_short_ratio"]),
                    float(row["sum_toptrader_long_short_ratio"]),
                    float(row["count_long_short_ratio"]),
                    float(row["sum_taker_long_short_vol_ratio"]),
                ]
                published += 1
    finally:
        binary.close()
        archive.close()
    for column in range(values.shape[1]):
        _carry(values[:, column])
    return values, published


def _carry(values: np.ndarray) -> None:
    last = math.nan
    for index in range(len(values)):
        if math.isfinite(float(values[index])):
            last = float(values[index])
        elif math.isfinite(last):
            values[index] = last


def _funding_series(symbol: str) -> tuple[list[int], list[float]]:
    matches = list((raw_root() / "funding_rest").glob(f"{symbol}-*.json"))
    if len(matches) != 1:
        raise EventDataError(f"expected one funding history for {symbol}")
    rows = json.loads(matches[0].read_text(encoding="utf-8"))
    return (
        [int(row["fundingTime"]) for row in rows],
        [float(row["fundingRate"]) for row in rows],
    )


def _apply_funding(arrays: DayArrays, symbol: str, day_start: int) -> None:
    stamps, rates = _funding_series(symbol)
    for stamp, rate in zip(stamps, rates, strict=True):
        bucket = (stamp - day_start) // BUCKET_MS
        if 0 <= bucket < BUCKETS_PER_DAY:
            arrays.funding_event[bucket] = rate
    for bucket in range(BUCKETS_PER_DAY):
        now = day_start + (bucket + 1) * BUCKET_MS - 1
        position = bisect_right(stamps, now) - 1
        if position >= 0:
            arrays.funding[bucket] = rates[position]


def _build_group(task: tuple[int, str, int, str, dict]):
    day_index, day, symbol_index, symbol, contract = task
    day_start = _day_start_ms(day)
    arrays = _empty_day()
    row = {"day": day, "symbol": symbol}
    for market, kind in enumerate(("spot_aggtrades", "futures_aggtrades")):
        name = contract["sources"][kind].format(
            symbol=symbol, day=day
        ).rsplit("/", 1)[-1]
        row[kind] = _aggregate_trades(
            raw_root() / kind / symbol / name,
            arrays,
            day_start=day_start,
            market=market,
        )
    _carry_prices(arrays, day_start)
    for kind, attribute in (
        ("premium_1m", "premium"),
        ("mark_1m", "mark"),
        ("index_1m", "index"),
    ):
        name = contract["sources"][kind].format(
            symbol=symbol, day=day
        ).rsplit("/", 1)[-1]
        values, published = _load_kline(
            raw_root() / kind / symbol / name, day_start
        )
        setattr(arrays, attribute, values)
        row[kind + "_published"] = published
    metrics_name = contract["sources"]["futures_metrics"].format(
                symbol=symbol, day=day
            ).rsplit("/", 1)[-1]
    arrays.metrics, row["metrics_published"] = _load_metrics(
        raw_root() / "futures_metrics" / symbol / metrics_name,
        day_start,
    )
    _apply_funding(arrays, symbol, day_start)
    if not np.isfinite(arrays.price[12:, :]).all():
        raise EventDataError(f"stale/missing trade prices for {symbol} {day}")
    return day_index, symbol_index, arrays, row


def build_dataset(*, progress: bool = True) -> dict:
    """Parse every native event and persist compact causal five-second arrays."""
    source_check = verify_sources()
    contract = load_contract()
    tasks = [
        (day_index, day, symbol_index, symbol, contract)
        for day_index, day in enumerate(contract["days"])
        for symbol_index, symbol in enumerate(contract["symbols"])
    ]
    completed: dict[tuple[int, int], tuple[DayArrays, dict]] = {}
    with ProcessPoolExecutor(max_workers=4) as executor:
        futures = {executor.submit(_build_group, task): task for task in tasks}
        for number, future in enumerate(as_completed(futures), 1):
            day_index, symbol_index, arrays, row = future.result()
            completed[(day_index, symbol_index)] = (arrays, row)
            if progress:
                print(
                    f"build {number}/{len(tasks)} {row['symbol']} {row['day']} "
                    f"events={int(arrays.events.sum())}",
                    flush=True,
                )
    ordered = [completed[key] for key in sorted(completed)]
    all_arrays = [item[0] for item in ordered]
    diagnostics = [item[1] for item in ordered]
    day_codes = np.repeat(
        np.arange(len(contract["days"]), dtype=np.int16),
        len(contract["symbols"]) * BUCKETS_PER_DAY,
    )
    symbol_codes = np.tile(
        np.repeat(
            np.arange(len(contract["symbols"]), dtype=np.int8),
            BUCKETS_PER_DAY,
        ),
        len(contract["days"]),
    )
    output = dataset_root()
    output.mkdir(parents=True, exist_ok=True)
    arrays_path = output / "event_clock_5s.npz"
    np.savez_compressed(
        arrays_path,
        counts=np.concatenate([row.counts for row in all_arrays]),
        log_marks=np.concatenate([row.log_marks for row in all_arrays]),
        signed_impact=np.concatenate([row.signed_impact for row in all_arrays]),
        price=np.concatenate([row.price for row in all_arrays]),
        age_ms=np.concatenate([row.age_ms for row in all_arrays]),
        premium=np.concatenate([row.premium for row in all_arrays]),
        mark=np.concatenate([row.mark for row in all_arrays]),
        index=np.concatenate([row.index for row in all_arrays]),
        metrics=np.concatenate([row.metrics for row in all_arrays]),
        funding=np.concatenate([row.funding for row in all_arrays]),
        funding_event=np.concatenate(
            [row.funding_event for row in all_arrays]
        ),
        day_code=day_codes,
        symbol_code=symbol_codes,
    )
    manifest = {
        "schema": "b29-event-clock-manifest-v1",
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "contract_sha256": contract_hash(),
        "source_manifest_sha256": source_check["manifest_sha256"],
        "source_dataset_sha256": source_check["source_dataset_sha256"],
        "dataset_file": str(arrays_path),
        "dataset_file_sha256": _sha256_file(arrays_path),
        "dataset_file_bytes": arrays_path.stat().st_size,
        "bucket_ms": BUCKET_MS,
        "rows": len(day_codes),
        "days": contract["days"],
        "symbols": contract["symbols"],
        "dimensions": DIMENSIONS,
        "native_timestamp_preserved_in_raw": True,
        "exchange_timestamp_resolution": {
            "spot": "microsecond",
            "futures": "millisecond",
        },
        "historical_event_receive_timestamp": (
            "UNAVAILABLE_FROM_OFFICIAL_ARCHIVE_NOT_FABRICATED"
        ),
        "decision_clock_causal": True,
        "diagnostics": diagnostics,
    }
    identity = {
        "contract_sha256": manifest["contract_sha256"],
        "source_dataset_sha256": manifest["source_dataset_sha256"],
        "dataset_file_sha256": manifest["dataset_file_sha256"],
        "bucket_ms": manifest["bucket_ms"],
        "rows": manifest["rows"],
        "days": manifest["days"],
        "symbols": manifest["symbols"],
    }
    manifest["dataset_id"] = (
        "b29_event_5s_" + sha256_bytes(canonical_bytes(identity))[:16]
    )
    _atomic_json(output / "dataset_manifest.json", manifest)
    return manifest


def load_dataset(*, verify: bool = True) -> tuple[dict, dict[str, np.ndarray]]:
    manifest_path = dataset_root() / "dataset_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    arrays_path = Path(manifest["dataset_file"])
    if verify and _sha256_file(arrays_path) != manifest["dataset_file_sha256"]:
        raise EventDataError("B29 dataset hash mismatch")
    with np.load(arrays_path, allow_pickle=False) as loaded:
        arrays = {name: loaded[name] for name in loaded.files}
    expected = len(manifest["days"]) * len(manifest["symbols"]) * BUCKETS_PER_DAY
    if len(arrays["day_code"]) != expected:
        raise EventDataError("B29 dataset row count mismatch")
    return manifest, arrays


def refresh_dataset_metadata() -> dict:
    """Refresh non-economic provenance fields without touching event arrays."""
    path = dataset_root() / "dataset_manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["native_timestamp_preserved_in_raw"] = True
    manifest["exchange_timestamp_resolution"] = {
        "spot": "microsecond",
        "futures": "millisecond",
    }
    manifest["historical_event_receive_timestamp"] = (
        "UNAVAILABLE_FROM_OFFICIAL_ARCHIVE_NOT_FABRICATED"
    )
    identity = {
        "contract_sha256": manifest["contract_sha256"],
        "source_dataset_sha256": manifest["source_dataset_sha256"],
        "dataset_file_sha256": manifest["dataset_file_sha256"],
        "bucket_ms": manifest["bucket_ms"],
        "rows": manifest["rows"],
        "days": manifest["days"],
        "symbols": manifest["symbols"],
    }
    expected_id = "b29_event_5s_" + sha256_bytes(canonical_bytes(identity))[:16]
    if manifest["dataset_id"] != expected_id:
        raise EventDataError("dataset identity mismatch during metadata refresh")
    _atomic_json(path, manifest)
    return {
        "dataset_id": manifest["dataset_id"],
        "dataset_file_sha256": manifest["dataset_file_sha256"],
        "metadata_refreshed": True,
    }
