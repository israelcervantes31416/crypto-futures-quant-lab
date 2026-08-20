"""Checksum-verified acquisition of official public Binance futures archives.

Only objects under the allow-listed public archive base are fetched.  Every ZIP
is verified against its adjacent official SHA-256 file before it is committed to
the external data root.  A key that the archive does not publish is evidence and
is journaled as missing; it is never synthesised, interpolated or replaced.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .contracts import (
    OFFICIAL_ARCHIVE,
    B33ContractError,
    canonical_json_bytes,
    load_contract,
    sha256_bytes,
    sha256_file,
)
from .paths import raw_root

USER_AGENT = "crypto-futures-quant-lab-b33/1.0 (public archive reader)"
MAX_WORKERS = 8
MAX_ATTEMPTS = 4


class B33AcquisitionError(RuntimeError):
    pass


@dataclass(frozen=True)
class ArchiveJob:
    product: str
    symbol: str
    period: str
    template: str

    @property
    def relative(self) -> str:
        suffix = self.template.format(symbol=self.symbol, period=self.period)
        if ".." in suffix or suffix.startswith("/"):
            raise B33AcquisitionError(f"unsafe archive path {suffix}")
        return suffix

    @property
    def url(self) -> str:
        url = f"{OFFICIAL_ARCHIVE}/{self.relative}"
        if not url.startswith(OFFICIAL_ARCHIVE + "/"):
            raise B33AcquisitionError("archive URL escaped the allowlist")
        return url

    @property
    def key(self) -> str:
        return f"{self.product}:{self.symbol}:{self.period}"

    def local(self, root: Path) -> Path:
        return root / self.product / self.symbol / Path(self.relative).name


def _months(first: str, last_exclusive: str) -> list[str]:
    start = date.fromisoformat(first)
    stop = date.fromisoformat(last_exclusive)
    out: list[str] = []
    year, month = start.year, start.month
    while date(year, month, 1) < stop:
        out.append(f"{year:04d}-{month:02d}")
        month += 1
        if month == 13:
            year, month = year + 1, 1
    return out


def _days(first: str, last_exclusive: str) -> list[str]:
    current = date.fromisoformat(first)
    stop = date.fromisoformat(last_exclusive)
    out: list[str] = []
    while current < stop:
        out.append(current.isoformat())
        current += timedelta(days=1)
    return out


def plan_jobs(contract: dict | None = None) -> list[ArchiveJob]:
    contract = contract or load_contract()
    panel = contract["panel"]
    jobs: list[ArchiveJob] = []
    for symbol in contract["universe"]["symbols"]:
        for product, spec in sorted(contract["products"].items()):
            if spec["cadence"] == "monthly":
                periods = _months(panel["first"], panel["last_exclusive"])
            elif spec["cadence"] == "daily":
                periods = _days(panel["first"], panel["last_exclusive"])
            else:
                raise B33ContractError(f"unknown cadence for {product}")
            for period in periods:
                jobs.append(
                    ArchiveJob(
                        product=product,
                        symbol=symbol,
                        period=period,
                        template=spec["path"],
                    )
                )
    return jobs


def _get(url: str, timeout: float = 120.0) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def _official_digest(url: str) -> str:
    payload = _get(url + ".CHECKSUM", timeout=60.0).decode("ascii", "replace")
    token = payload.strip().split()
    if not token:
        raise B33AcquisitionError(f"empty official checksum for {url}")
    digest = token[0].strip().lower()
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise B33AcquisitionError(f"malformed official checksum for {url}")
    return digest


def _fetch_one(job: ArchiveJob, root: Path) -> dict:
    target = job.local(root)
    if target.exists():
        return {
            "key": job.key,
            "status": "CACHED",
            "sha256": sha256_file(target),
            "bytes": target.stat().st_size,
        }
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(target.suffix + ".part")
    last_error = ""
    for attempt in range(MAX_ATTEMPTS):
        try:
            expected = _official_digest(job.url)
            payload = _get(job.url)
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 404):
                return {"key": job.key, "status": "MISSING", "http": exc.code}
            last_error = f"HTTP {exc.code}"
        except Exception as exc:  # noqa: BLE001
            last_error = f"{type(exc).__name__}: {exc}"
        else:
            observed = sha256_bytes(payload)
            if observed != expected:
                last_error = "checksum mismatch"
            else:
                part.write_bytes(payload)
                part.replace(target)
                return {
                    "key": job.key,
                    "status": "FETCHED",
                    "sha256": observed,
                    "bytes": len(payload),
                }
        time.sleep(min(2.0 * (2**attempt), 16.0))
    if part.exists():
        part.unlink()
    return {"key": job.key, "status": "FAILED", "error": last_error}


def acquire(
    contract: dict | None = None,
    *,
    products: tuple[str, ...] | None = None,
    progress_every: int = 500,
) -> dict:
    contract = contract or load_contract()
    root = raw_root()
    root.mkdir(parents=True, exist_ok=True)
    jobs = [j for j in plan_jobs(contract) if products is None or j.product in products]
    results: list[dict] = []
    lock = threading.Lock()
    done = 0
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {pool.submit(_fetch_one, job, root): job for job in jobs}
        for future in as_completed(futures):
            record = future.result()
            with lock:
                results.append(record)
                done += 1
                if progress_every and done % progress_every == 0:
                    print(f"  acquired {done}/{len(jobs)}", flush=True)
    counts: dict[str, int] = {}
    for record in results:
        counts[record["status"]] = counts.get(record["status"], 0) + 1
    missing = sorted(r["key"] for r in results if r["status"] == "MISSING")
    failed = sorted(r["key"] for r in results if r["status"] == "FAILED")
    journal = {
        "schema": "b33-acquisition-journal-v1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "archive_base": OFFICIAL_ARCHIVE,
        "planned": len(jobs),
        "counts": counts,
        "missing_keys": missing,
        "failed_keys": failed,
        "total_bytes": sum(int(r.get("bytes", 0)) for r in results),
    }
    path = root / "acquisition_journal.json"
    if path.exists():
        previous = json.loads(path.read_text(encoding="utf-8"))
        history = previous.get("history", [])
        history.append({k: v for k, v in previous.items() if k != "history"})
        journal["history"] = history[-20:]
    path.write_bytes(canonical_json_bytes(journal))
    return journal
