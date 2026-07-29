"""Verified Binance public-archive acquisition for B24.

Only the official public Data Vision archive and public ``exchangeInfo`` are
allowlisted.  No execution host, API key, signed request, order endpoint or
credential is accepted.

Lineage: the append-only page journal and read-only inventory pattern were
reviewed from B23 commit da5bc108, paths ``b23lab/inventory.py`` and the
inherited ``b10alpha/download.py``.  B24 changes the transport to official
monthly archives, verifies the archive-provided SHA-256, preserves observed
404s, and never opens a sealed split during acquisition.
"""
from __future__ import annotations

import calendar
import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

from .paths import B24_RESEARCH_ROOT

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = REPO_ROOT / "configs/track_b/b24_data_v1.0.json"
OFFICIAL_ARCHIVE = "https://data.binance.vision/data/futures/um/monthly"
OFFICIAL_EXCHANGE_INFO = "https://fapi.binance.com/fapi/v1/exchangeInfo"
ALLOWED_FEEDS = frozenset({
    "klines",
    "markPriceKlines",
    "indexPriceKlines",
    "premiumIndexKlines",
    "fundingRate",
})


class B24ArchiveError(RuntimeError):
    """Acquisition or integrity failure."""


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
    if value.get("schema") != "track-b-b24-data-v1":
        raise B24ArchiveError("unexpected B24 data config schema")
    if value["source"] != {
        "archive_base": OFFICIAL_ARCHIVE,
        "exchange_info_url": OFFICIAL_EXCHANGE_INFO,
        "public_only": True,
        "credentials_allowed": False,
        "mainnet_authenticated": False,
    }:
        raise B24ArchiveError("public source contract changed")
    if Path(value["root"]) != B24_RESEARCH_ROOT:
        raise B24ArchiveError("B24 research root mismatch")
    feeds = value.get("feeds", [])
    if set(feeds) - ALLOWED_FEEDS:
        raise B24ArchiveError("non-allowlisted feed in config")
    symbols = value.get("symbols", [])
    if not symbols or len(symbols) != len(set(symbols)):
        raise B24ArchiveError("configured symbols must be unique and nonempty")
    if any(
        not symbol.endswith("USDT") or not symbol.replace("USDT", "").isalnum()
        for symbol in symbols
    ):
        raise B24ArchiveError("invalid symbol in config")
    return value


def _months(start: str, end_inclusive: str) -> list[str]:
    year, month = map(int, start.split("-"))
    end_year, end_month = map(int, end_inclusive.split("-"))
    out = []
    while (year, month) <= (end_year, end_month):
        out.append(f"{year:04d}-{month:02d}")
        if month == 12:
            year, month = year + 1, 1
        else:
            month += 1
    return out


def archive_filename(feed: str, symbol: str, month: str, interval: str) -> str:
    if feed not in ALLOWED_FEEDS:
        raise B24ArchiveError(f"feed not allowlisted: {feed}")
    if feed == "fundingRate":
        return f"{symbol}-fundingRate-{month}.zip"
    return f"{symbol}-{interval}-{month}.zip"


def archive_url(feed: str, symbol: str, month: str, interval: str) -> str:
    filename = archive_filename(feed, symbol, month, interval)
    if feed == "fundingRate":
        suffix = f"{feed}/{symbol}/{filename}"
    else:
        suffix = f"{feed}/{symbol}/{interval}/{filename}"
    url = f"{OFFICIAL_ARCHIVE}/{suffix}"
    if not url.startswith(OFFICIAL_ARCHIVE + "/"):
        raise B24ArchiveError("archive URL escaped allowlist")
    return url


def _http_get(url: str, *, retries: int = 5) -> tuple[int, bytes]:
    allowed = (
        url == OFFICIAL_EXCHANGE_INFO
        or url.startswith(OFFICIAL_ARCHIVE + "/")
    )
    if not allowed:
        raise B24ArchiveError(f"URL not allowlisted: {url}")
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "b24-public-research/1.0",
            "Accept": "application/json,application/zip,text/plain,*/*",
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
                time.sleep(min(2 ** attempt, 20))
                continue
            raise B24ArchiveError(f"HTTP {exc.code} for allowlisted URL") from exc
        except (TimeoutError, urllib.error.URLError, OSError) as exc:
            last = exc
            time.sleep(min(2 ** attempt, 20))
    raise B24ArchiveError(
        f"public GET failed after {retries} attempts: {type(last).__name__}"
    )


class ArchiveLedger:
    """Thread-safe append-only ledger for verified and unavailable archives."""

    def __init__(self, root: Path):
        self.root = root
        self.journal_path = root / "acquisition/journal.jsonl"
        self.missing_path = root / "acquisition/missing.jsonl"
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

    def verified(self, key: str) -> bool:
        row = self.entries.get(key)
        if row is None:
            return False
        path = self.root / row["relative_path"]
        return (
            path.is_file()
            and path.stat().st_size == row["bytes"]
            and sha256_file(path) == row["sha256"]
            and row["sha256"] == row["official_sha256"]
        )

    def unavailable(self, key: str) -> bool:
        return key in self.missing

    def append_verified(self, row: dict, body: bytes) -> None:
        target = self.root / row["relative_path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(
            f".{target.name}.{os.getpid()}.{threading.get_ident()}.tmp"
        )
        temporary.write_bytes(body)
        os.replace(temporary, target)
        with self._lock:
            if row["key"] in self.entries:
                return
            self.journal_path.parent.mkdir(parents=True, exist_ok=True)
            with self.journal_path.open("a", encoding="utf-8", newline="\n") as out:
                out.write(json.dumps(row, sort_keys=True) + "\n")
                out.flush()
                os.fsync(out.fileno())
            self.entries[row["key"]] = row

    def append_missing(self, row: dict) -> None:
        with self._lock:
            if row["key"] in self.missing:
                return
            self.missing_path.parent.mkdir(parents=True, exist_ok=True)
            with self.missing_path.open(
                "a", encoding="utf-8", newline="\n"
            ) as out:
                out.write(json.dumps(row, sort_keys=True) + "\n")
                out.flush()
                os.fsync(out.fileno())
            self.missing[row["key"]] = row


def _official_checksum(body: bytes, filename: str) -> str:
    text = body.decode("ascii", errors="strict").strip()
    parts = text.split()
    if len(parts) < 2 or parts[-1].lstrip("*") != filename:
        raise B24ArchiveError(f"malformed official checksum for {filename}")
    digest = parts[0].lower()
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise B24ArchiveError(f"invalid official SHA-256 for {filename}")
    return digest


def download_one(
    ledger: ArchiveLedger,
    *,
    feed: str,
    symbol: str,
    month: str,
    interval: str,
) -> str:
    key = f"{feed}:{symbol}:{interval if feed != 'fundingRate' else '-'}:{month}"
    if ledger.verified(key):
        return "CACHED"
    if ledger.unavailable(key):
        return "MISSING_CACHED"
    url = archive_url(feed, symbol, month, interval)
    status, body = _http_get(url)
    observed = datetime.now(timezone.utc).isoformat()
    if status == 404:
        ledger.append_missing({
            "key": key,
            "feed": feed,
            "symbol": symbol,
            "month": month,
            "url": url,
            "http_status": 404,
            "observed_utc": observed,
            "synthetic_fill": False,
        })
        return "MISSING"
    checksum_status, checksum_body = _http_get(url + ".CHECKSUM")
    if checksum_status != 200:
        raise B24ArchiveError(f"official checksum unavailable for {url}")
    filename = archive_filename(feed, symbol, month, interval)
    official = _official_checksum(checksum_body, filename)
    actual = sha256_bytes(body)
    if actual != official:
        raise B24ArchiveError(f"archive checksum mismatch for {filename}")
    relative = (
        Path("raw/archive") / feed / symbol / filename
    ).as_posix()
    row = {
        "key": key,
        "feed": feed,
        "symbol": symbol,
        "month": month,
        "url": url,
        "relative_path": relative,
        "bytes": len(body),
        "sha256": actual,
        "official_sha256": official,
        "checksum_verified": True,
        "observed_utc": observed,
        "public_only": True,
        "credentials_used": False,
    }
    ledger.append_verified(row, body)
    return "DOWNLOADED"


def snapshot_exchange_info(root: Path) -> dict:
    target = root / "raw/reference/exchangeInfo.json"
    meta = root / "raw/reference/exchangeInfo.meta.json"
    if target.is_file() and meta.is_file():
        record = json.loads(meta.read_text(encoding="utf-8"))
        if sha256_file(target) != record["sha256"]:
            raise B24ArchiveError("exchangeInfo snapshot hash mismatch")
        return record
    status, body = _http_get(OFFICIAL_EXCHANGE_INFO)
    if status != 200:
        raise B24ArchiveError("public exchangeInfo unavailable")
    value = json.loads(body.decode("utf-8"))
    if not isinstance(value.get("symbols"), list):
        raise B24ArchiveError("malformed exchangeInfo response")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(body)
    record = {
        "schema": "b24-exchange-info-snapshot-v1",
        "source": OFFICIAL_EXCHANGE_INFO,
        "public_only": True,
        "credentials_used": False,
        "captured_utc": datetime.now(timezone.utc).isoformat(),
        "server_time": value.get("serverTime"),
        "sha256": sha256_bytes(body),
        "bytes": len(body),
    }
    meta.write_text(
        json.dumps(record, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return record


def _run_jobs(jobs: list[dict], ledger: ArchiveLedger, workers: int) -> dict:
    counts: dict[str, int] = {}
    failures: list[str] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(download_one, ledger, **job): job
            for job in jobs
        }
        for sequence, future in enumerate(as_completed(futures), 1):
            job = futures[future]
            try:
                state = future.result()
                counts[state] = counts.get(state, 0) + 1
            except Exception as exc:
                failures.append(
                    f"{job['feed']}:{job['symbol']}:{job['month']}:"
                    f"{type(exc).__name__}:{exc}"
                )
            if sequence % 250 == 0:
                print(
                    f"archive progress {sequence}/{len(jobs)} {counts}",
                    flush=True,
                )
    if failures:
        preview = "\n".join(failures[:20])
        raise B24ArchiveError(
            f"{len(failures)} archive jobs failed; first failures:\n{preview}"
        )
    return counts


def acquire(*, phase: str, workers: int = 16) -> dict:
    config = load_config()
    root = B24_RESEARCH_ROOT
    root.mkdir(parents=True, exist_ok=True)
    snapshot = snapshot_exchange_info(root)
    ledger = ArchiveLedger(root)
    months = _months(
        config["archive_start_month"],
        config["archive_end_month_inclusive"],
    )
    interval = config["interval"]
    if phase == "discover":
        feeds = ["klines"]
        eligible = {(symbol, month) for symbol in config["symbols"] for month in months}
    elif phase == "core":
        feeds = [feed for feed in config["feeds"] if feed != "klines"]
        eligible = {
            (row["symbol"], row["month"])
            for row in ledger.entries.values()
            if row["feed"] == "klines"
        }
        if not eligible:
            raise B24ArchiveError("run discover before core acquisition")
    else:
        raise B24ArchiveError("phase must be discover or core")
    jobs = [
        {
            "feed": feed,
            "symbol": symbol,
            "month": month,
            "interval": interval,
        }
        for feed in feeds
        for symbol, month in sorted(eligible)
    ]
    counts = _run_jobs(jobs, ledger, workers)
    result = {
        "schema": "b24-acquisition-run-v1",
        "phase": phase,
        "jobs": len(jobs),
        "counts": counts,
        "exchange_info": snapshot,
        "journal_entries": len(ledger.entries),
        "missing_entries": len(ledger.missing),
        "config_sha256": sha256_file(CONFIG_PATH),
        "completed_utc": datetime.now(timezone.utc).isoformat(),
        "public_only": True,
        "credentials_used": False,
        "mainnet_authenticated": False,
        "real_money": False,
    }
    print(json.dumps(result, indent=2, sort_keys=True), flush=True)
    return result
