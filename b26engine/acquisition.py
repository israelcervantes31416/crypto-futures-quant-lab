"""Verified public archive acquisition and causal 15-minute normalization.

Only official Binance public archive objects are accepted.  Every observed ZIP
is checked against its adjacent official SHA-256 file before it is committed to
the external data root.  Missing keys are evidence: they are appended to a
separate journal and never filled synthetically.
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import os
import threading
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from .paths import B26_DATA_ROOT, B26_RESEARCH_ROOT

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = REPO_ROOT / "configs/track_b/b26_orthogonal_data_v1.0.json"
OFFICIAL_ARCHIVE = "https://data.binance.vision/data"
ALLOWED_PRODUCTS = frozenset({"FUTURES_UM_METRICS", "OPTION_BVOL"})


class B26AcquisitionError(RuntimeError):
    pass


def canonical_json_bytes(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("ascii")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_config() -> dict:
    value = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    if value.get("schema") != "track-b-b26-orthogonal-data-v1":
        raise B26AcquisitionError("unexpected B26 data config schema")
    if value.get("archive_base") != OFFICIAL_ARCHIVE:
        raise B26AcquisitionError("official archive allowlist changed")
    if value.get("public_only") is not True:
        raise B26AcquisitionError("B26 acquisition must remain public-only")
    if value.get("credentials_allowed") is not False:
        raise B26AcquisitionError("B26 acquisition cannot use credentials")
    products = value.get("products", {})
    if set(products) != ALLOWED_PRODUCTS:
        raise B26AcquisitionError("B26 product allowlist changed")
    return value


def _dates(start: str, end: str) -> list[str]:
    current = date.fromisoformat(start)
    stop = date.fromisoformat(end)
    if current > stop:
        raise B26AcquisitionError("invalid acquisition date range")
    values = []
    while current <= stop:
        values.append(current.isoformat())
        current += timedelta(days=1)
    return values


@dataclass(frozen=True)
class ArchiveJob:
    product: str
    symbol: str
    day: str

    @property
    def key(self) -> str:
        return f"{self.product}:{self.symbol}:{self.day}"

    @property
    def filename(self) -> str:
        if self.product == "FUTURES_UM_METRICS":
            return f"{self.symbol}-metrics-{self.day}.zip"
        if self.product == "OPTION_BVOL":
            return f"{self.symbol}-BVOLIndex-{self.day}.zip"
        raise B26AcquisitionError(f"non-allowlisted product {self.product}")

    @property
    def url(self) -> str:
        if self.product == "FUTURES_UM_METRICS":
            suffix = (
                f"futures/um/daily/metrics/{self.symbol}/{self.filename}"
            )
        elif self.product == "OPTION_BVOL":
            suffix = (
                f"option/daily/BVOLIndex/{self.symbol}/{self.filename}"
            )
        else:
            raise B26AcquisitionError(f"non-allowlisted product {self.product}")
        url = f"{OFFICIAL_ARCHIVE}/{suffix}"
        if not url.startswith(OFFICIAL_ARCHIVE + "/"):
            raise B26AcquisitionError("archive URL escaped allowlist")
        return url

    @property
    def relative_path(self) -> Path:
        return Path("raw") / self.product.lower() / self.symbol / self.filename


def build_jobs(config: dict | None = None) -> list[ArchiveJob]:
    config = config or load_config()
    jobs = []
    for product, spec in config["products"].items():
        for symbol in spec["symbols"]:
            for day in _dates(spec["start"], spec["end"]):
                jobs.append(ArchiveJob(product=product, symbol=symbol, day=day))
    return jobs


def _http_get(url: str, *, retries: int = 5) -> tuple[int, bytes]:
    if not url.startswith(OFFICIAL_ARCHIVE + "/"):
        raise B26AcquisitionError(f"URL not allowlisted: {url}")
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "b26-public-research/1.0",
            "Accept": "application/zip,text/plain,*/*",
        },
        method="GET",
    )
    last: Exception | None = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                return int(response.status), response.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return 404, b""
            if exc.code in {418, 429, 500, 502, 503, 504}:
                last = exc
                time.sleep(min(2**attempt, 20))
                continue
            raise B26AcquisitionError(
                f"HTTP {exc.code} for allowlisted public archive"
            ) from exc
        except (TimeoutError, urllib.error.URLError, OSError) as exc:
            last = exc
            time.sleep(min(2**attempt, 20))
    raise B26AcquisitionError(
        f"public GET failed after {retries} attempts: {type(last).__name__}"
    )


def _official_checksum(body: bytes, filename: str) -> str:
    text = body.decode("ascii", errors="strict").strip()
    parts = text.split()
    if len(parts) < 2 or parts[-1].lstrip("*") != filename:
        raise B26AcquisitionError(f"malformed checksum for {filename}")
    digest = parts[0].lower()
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise B26AcquisitionError(f"invalid official SHA-256 for {filename}")
    return digest


class ArchiveLedger:
    """Thread-safe, restartable, append-only archive journal."""

    def __init__(self, root: Path = B26_DATA_ROOT) -> None:
        self.root = Path(root)
        self.journal_path = self.root / "acquisition/journal.jsonl"
        self.missing_path = self.root / "acquisition/missing.jsonl"
        self.entries: dict[str, dict] = {}
        self.missing: dict[str, dict] = {}
        self._lock = threading.Lock()
        for path, target in (
            (self.journal_path, self.entries),
            (self.missing_path, self.missing),
        ):
            if path.is_file():
                for line in path.read_text(encoding="utf-8").splitlines():
                    if line.strip():
                        row = json.loads(line)
                        target[row["key"]] = row

    def verified(self, job: ArchiveJob) -> bool:
        row = self.entries.get(job.key)
        if row is None:
            return False
        path = self.root / row["relative_path"]
        return (
            path.is_file()
            and path.stat().st_size == row["bytes"]
            and sha256_file(path) == row["sha256"] == row["official_sha256"]
        )

    def unavailable(self, job: ArchiveJob) -> bool:
        return job.key in self.missing

    def _append(self, path: Path, row: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8", newline="\n") as output:
            output.write(json.dumps(row, sort_keys=True) + "\n")
            output.flush()
            os.fsync(output.fileno())

    def append_verified(self, job: ArchiveJob, row: dict, body: bytes) -> None:
        target = self.root / job.relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(
            f".{target.name}.{os.getpid()}.{threading.get_ident()}.tmp"
        )
        temporary.write_bytes(body)
        os.replace(temporary, target)
        with self._lock:
            if job.key not in self.entries:
                self._append(self.journal_path, row)
                self.entries[job.key] = row

    def append_missing(self, job: ArchiveJob, row: dict) -> None:
        with self._lock:
            if job.key not in self.missing:
                self._append(self.missing_path, row)
                self.missing[job.key] = row


def download_one(ledger: ArchiveLedger, job: ArchiveJob) -> str:
    if ledger.verified(job):
        return "CACHED"
    if ledger.unavailable(job):
        return "MISSING_CACHED"
    status, body = _http_get(job.url)
    observed = datetime.now(timezone.utc).isoformat()
    if status == 404:
        ledger.append_missing(
            job,
            {
                "key": job.key,
                "product": job.product,
                "symbol": job.symbol,
                "day": job.day,
                "url": job.url,
                "http_status": 404,
                "observed_utc": observed,
                "synthetic_fill": False,
            },
        )
        return "MISSING"
    checksum_status, checksum_body = _http_get(job.url + ".CHECKSUM")
    if checksum_status != 200:
        raise B26AcquisitionError(
            f"official checksum unavailable for {job.filename}"
        )
    official = _official_checksum(checksum_body, job.filename)
    actual = sha256_bytes(body)
    if actual != official:
        raise B26AcquisitionError(f"checksum mismatch for {job.filename}")
    row = {
        "key": job.key,
        "product": job.product,
        "symbol": job.symbol,
        "day": job.day,
        "url": job.url,
        "relative_path": job.relative_path.as_posix(),
        "bytes": len(body),
        "sha256": actual,
        "official_sha256": official,
        "checksum_verified": True,
        "observed_utc": observed,
        "public_only": True,
        "credentials_used": False,
        "synthetic_fill": False,
    }
    ledger.append_verified(job, row, body)
    return "DOWNLOADED"


def acquire(*, workers: int = 24) -> dict:
    config = load_config()
    B26_DATA_ROOT.mkdir(parents=True, exist_ok=True)
    ledger = ArchiveLedger()
    jobs = build_jobs(config)
    counts: dict[str, int] = {}
    failures: list[str] = []
    with ThreadPoolExecutor(max_workers=max(1, int(workers))) as pool:
        futures = {pool.submit(download_one, ledger, job): job for job in jobs}
        for sequence, future in enumerate(as_completed(futures), 1):
            job = futures[future]
            try:
                state = future.result()
                counts[state] = counts.get(state, 0) + 1
            except Exception as exc:
                failures.append(
                    f"{job.key}:{type(exc).__name__}:{str(exc)[:160]}"
                )
            if sequence % 500 == 0:
                print(
                    f"B26 archive {sequence}/{len(jobs)} {counts} "
                    f"failures={len(failures)}",
                    flush=True,
                )
    if failures:
        failure_path = B26_DATA_ROOT / "acquisition/failures.json"
        failure_path.write_text(
            json.dumps(failures, indent=2) + "\n", encoding="utf-8"
        )
        raise B26AcquisitionError(
            f"{len(failures)} archive jobs failed; see {failure_path}"
        )
    report = {
        "schema": "b26-public-archive-acquisition-v1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "jobs": len(jobs),
        "counts": counts,
        "verified_entries": len(ledger.entries),
        "missing_entries": len(ledger.missing),
        "bytes": int(sum(row["bytes"] for row in ledger.entries.values())),
        "products": sorted(config["products"]),
        "public_only": True,
        "credentials_used": False,
        "synthetic_observations": 0,
    }
    target = B26_DATA_ROOT / "acquisition/report.json"
    target.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return report


def _zip_rows(path: Path) -> tuple[list[str], list[list[str]]]:
    with zipfile.ZipFile(path) as archive:
        members = [
            name
            for name in archive.namelist()
            if not name.endswith("/") and name.lower().endswith(".csv")
        ]
        if len(members) != 1:
            raise B26AcquisitionError(f"unexpected ZIP members in {path.name}")
        with archive.open(members[0]) as raw:
            text = io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")
            reader = csv.reader(text)
            header = next(reader)
            return header, list(reader)


def _floor_15m(timestamp_ms: int) -> int:
    return int(timestamp_ms // 900_000 * 900_000)


def _parse_metrics_time(value: str) -> int:
    parsed = datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(
        tzinfo=timezone.utc
    )
    return int(parsed.timestamp() * 1000)


def _optional_float(value: str) -> float | None:
    """Preserve an official missing field as missing; never impute it."""
    text = value.strip()
    if not text:
        return None
    return float(text)


def normalize() -> dict:
    """Aggregate verified orthogonal archives to causal 15-minute rows.

    Metrics are 5-minute snapshots.  Duplicate timestamps are collapsed by
    last-observation semantics and each 15-minute bar receives only the last
    snapshot whose publication time is within that bar.  BVOL is event-like at
    one-second frequency; the output contains open/high/low/close for each
    15-minute bucket, again using only events observed by its close.
    """
    ledger = ArchiveLedger()
    outputs = []
    by_stream: dict[tuple[str, str], list[dict]] = {}
    for row in ledger.entries.values():
        by_stream.setdefault((row["product"], row["symbol"]), []).append(row)
    B26_RESEARCH_ROOT.mkdir(parents=True, exist_ok=True)
    for (product, symbol), entries in sorted(by_stream.items()):
        buckets: dict[int, dict] = {}
        duplicate_timestamps = 0
        raw_rows = 0
        seen: set[int] = set()
        for entry in sorted(entries, key=lambda value: value["day"]):
            path = B26_DATA_ROOT / entry["relative_path"]
            if sha256_file(path) != entry["official_sha256"]:
                raise B26AcquisitionError(f"raw hash drift: {path.name}")
            header, rows = _zip_rows(path)
            raw_rows += len(rows)
            index = {name: position for position, name in enumerate(header)}
            if product == "FUTURES_UM_METRICS":
                required = {
                    "create_time",
                    "sum_open_interest",
                    "sum_open_interest_value",
                    "count_toptrader_long_short_ratio",
                    "sum_toptrader_long_short_ratio",
                    "count_long_short_ratio",
                    "sum_taker_long_short_vol_ratio",
                }
                if not required.issubset(index):
                    raise B26AcquisitionError("metrics schema changed")
                for values in rows:
                    timestamp = _parse_metrics_time(values[index["create_time"]])
                    if timestamp in seen:
                        duplicate_timestamps += 1
                    seen.add(timestamp)
                    bucket = _floor_15m(timestamp)
                    buckets[bucket] = {
                        "timestamp_ms": bucket,
                        "publication_time_ms": timestamp,
                        "sum_open_interest": _optional_float(
                            values[index["sum_open_interest"]]
                        ),
                        "sum_open_interest_value": _optional_float(
                            values[index["sum_open_interest_value"]]
                        ),
                        "top_account_ratio": _optional_float(
                            values[index["count_toptrader_long_short_ratio"]]
                        ),
                        "top_position_ratio": _optional_float(
                            values[index["sum_toptrader_long_short_ratio"]]
                        ),
                        "global_account_ratio": _optional_float(
                            values[index["count_long_short_ratio"]]
                        ),
                        "taker_long_short_ratio": _optional_float(
                            values[index["sum_taker_long_short_vol_ratio"]]
                        ),
                    }
            elif product == "OPTION_BVOL":
                required = {"calc_time", "index_value"}
                if not required.issubset(index):
                    raise B26AcquisitionError("BVOL schema changed")
                for values in rows:
                    timestamp = int(values[index["calc_time"]])
                    value = float(values[index["index_value"]])
                    bucket = _floor_15m(timestamp)
                    current = buckets.get(bucket)
                    if current is None:
                        buckets[bucket] = {
                            "timestamp_ms": bucket,
                            "publication_time_ms": timestamp,
                            "open": value,
                            "high": value,
                            "low": value,
                            "close": value,
                            "events": 1,
                        }
                    else:
                        current["publication_time_ms"] = timestamp
                        current["high"] = max(current["high"], value)
                        current["low"] = min(current["low"], value)
                        current["close"] = value
                        current["events"] += 1
            else:
                raise B26AcquisitionError(f"unknown product {product}")
        ordered = [buckets[key] for key in sorted(buckets)]
        relative = Path("normalized") / product.lower() / f"{symbol}_15m.jsonl.gz"
        target = B26_RESEARCH_ROOT / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(target.suffix + ".tmp")
        with gzip.open(temporary, "wt", encoding="utf-8", newline="\n") as output:
            for record in ordered:
                output.write(json.dumps(record, sort_keys=True) + "\n")
        os.replace(temporary, target)
        output = {
            "product": product,
            "symbol": symbol,
            "relative_path": relative.as_posix(),
            "raw_archives": len(entries),
            "raw_rows": raw_rows,
            "normalized_rows": len(ordered),
            "duplicate_timestamps": duplicate_timestamps,
            "first_timestamp_ms": ordered[0]["timestamp_ms"] if ordered else None,
            "last_timestamp_ms": ordered[-1]["timestamp_ms"] if ordered else None,
            "bytes": target.stat().st_size,
            "sha256": sha256_file(target),
            "synthetic_observations": 0,
            "causal_publication_guard": all(
                record["publication_time_ms"] < record["timestamp_ms"] + 900_000
                for record in ordered
            ),
        }
        outputs.append(output)
    inventory = {
        "schema": "b26-orthogonal-normalized-inventory-v1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "streams": outputs,
        "stream_count": len(outputs),
        "normalized_rows": int(sum(row["normalized_rows"] for row in outputs)),
        "synthetic_observations": 0,
        "sealed_splits_opened": [],
    }
    target = B26_RESEARCH_ROOT / "normalized/inventory.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(inventory, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return inventory
