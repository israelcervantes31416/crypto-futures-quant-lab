"""Causally valid, zero-order B27.2R prospective shadow.

The module reads only public collector files.  It has no exchange client,
credential surface, or order path.  Frozen V1/V2/V3 economics live exclusively
in ``B27_2_FROZEN_CANDIDATES.json``; this module governs causal indexing,
durability, accounting, supervision, and exactly-once promotion evaluation.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import os
import re
import statistics
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

REPO_ROOT = Path(__file__).resolve().parents[1]
FROZEN_PATH = REPO_ROOT / "docs/gates/b27/B27_2_FROZEN_CANDIDATES.json"
FROZEN_SHA256 = "12655b2bdb4da8737f6b4bf2ce66e2586bf34d64db3d7caada6b639bba01a00b"
DEFAULT_COLLECTOR_ROOT = Path.home().joinpath("TradingData", "crypto-futures-quant-lab-data", "track_b", "b26_shadow")
DEFAULT_SHADOW_ROOT = Path.home().joinpath("TradingData", "crypto-futures-quant-lab-data", "track_b", "b27_shadow")

CAMPAIGN_FAMILY = "B27.2R"
EPOCH_NAME = "b27-2-epoch.json"
JOURNAL_NAME = "b27-2-decisions.jsonl"
SNAPSHOT_NAME = "b27-2-snapshots.jsonl"
LEDGER_NAME = "b27-2-ledger.jsonl"
HEARTBEAT_NAME = "b27-2-heartbeat.json"
FINAL_DECISION_NAME = "b27-2-terminal-decision.json"
OPERATIONS_NAME = "b27-2-operations.jsonl"
LOCK_NAME = "b27-2-shadow.lock"
STOP_REQUEST_NAME = "b27-2-stop-request.json"

EPOCH_SCHEMA = "b27-2r-epoch-v1"
JOURNAL_SCHEMA = "b27-2r-decision-v2"
SNAPSHOT_SCHEMA = "b27-2r-snapshot-v2"
LEDGER_SCHEMA = "b27-2r-ledger-v2"
HEARTBEAT_SCHEMA = "b27-2r-heartbeat-v2"
FINAL_DECISION_SCHEMA = "b27-2r-terminal-decision-v1"
OPERATION_SCHEMA = "b27-2r-operation-v1"
STOP_REQUEST_SCHEMA = "b27-2r-stop-request-v1"

QUARTER = 900
QUARTER_MS = QUARTER * 1000
BPS = 1e-4
VOLATILITY_WINDOW_SECONDS = 1800
ENTRY_LOOKUP_WINDOW_MS = 30_000
# Durable collector data may arrive after a restart.  The exact frozen exit
# boundary/reference is retried for one hour; no later price is substituted.
MISSING_EXIT_RECOVERY_WINDOW_MS = 3_600_000
# Journal boundaries are exact grid points.  This tolerance documents the
# maximum scheduling discontinuity that can still form one operational run.
OPERATIONAL_GAP_TOLERANCE_MS = 30_000
MAX_COLLECTOR_INTEGRITY_ERRORS = 20

SEGMENT_STAMP = re.compile(r"microstructure-(\d{8}T\d{6}Z)")
BOOK_MARK = b'"e": "bookTicker"'
DEPTH_MARK = b'"e": "depthUpdate"'
TRADE_MARK = b'"e": "aggTrade"'
PREMIUM_MARK = b'"e": "premiumIndexRest"'
TS_KEY = b'"exchange_time_ms": '
HEX_64 = re.compile(r"[0-9a-f]{64}")
HEX_40 = re.compile(r"[0-9a-f]{40}")

TERMINAL_LEDGER_STATES = {"SETTLED", "TERMINAL_INVALID_DATA"}
LEDGER_STATES = {
    "PENDING_EXIT",
    "RETRYABLE_MISSING_EXIT",
    "TERMINAL_INVALID_DATA",
    "SETTLED",
}


class B27ShadowError(RuntimeError):
    """The shadow cannot proceed without violating its contract."""


def utc_iso(moment_ms: int) -> str:
    return datetime.fromtimestamp(moment_ms / 1000.0, tz=timezone.utc).isoformat()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def utc_day(moment_ms: int) -> str:
    return datetime.fromtimestamp(moment_ms / 1000.0, tz=timezone.utc).strftime(
        "%Y-%m-%d"
    )


def boundary_floor(moment_ms: int) -> int:
    return moment_ms // QUARTER_MS * QUARTER_MS


def canonical_json_bytes(payload: object) -> bytes:
    return (
        json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            default=float,
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")


def _json_loads_strict(raw: str):
    def reject_constant(value: str):
        raise ValueError(f"non-finite JSON constant {value}")

    return json.loads(raw, parse_constant=reject_constant)


def payload_sha256(payload: object) -> str:
    return hashlib.sha256(canonical_json_bytes(payload)).hexdigest()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def git_head() -> str | None:
    head = REPO_ROOT / ".git"
    # Worktrees use a .git text file; calling git is the reliable common path.
    import subprocess

    try:
        completed = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    value = completed.stdout.strip()
    return value if completed.returncode == 0 and HEX_40.fullmatch(value) else None


def load_frozen(path: Path | None = None) -> dict:
    target = Path(path) if path is not None else FROZEN_PATH
    raw = target.read_bytes()
    try:
        payload = _json_loads_strict(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise B27ShadowError(f"{target}: malformed frozen candidate file: {exc}") from exc
    digest = hashlib.sha256(raw).hexdigest()
    payload["_sha256"] = digest
    if not payload.get("candidates"):
        raise B27ShadowError("frozen candidate file declares no candidates")
    if path is None and digest != FROZEN_SHA256:
        raise B27ShadowError(
            f"frozen candidate digest {digest} does not match pinned "
            f"{FROZEN_SHA256}; retuning is forbidden"
        )
    return payload


def append_durable(path: Path, row: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = canonical_json_bytes(row)
    with path.open("ab") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())


def atomic_write_json(path: Path, payload: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.{time.time_ns()}.tmp")
    with temporary.open("xb") as handle:
        handle.write(canonical_json_bytes(payload))
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def exclusive_write_json(path: Path, payload: dict) -> bool:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as handle:
            handle.write(canonical_json_bytes(payload))
            handle.flush()
            os.fsync(handle.fileno())
    except FileExistsError:
        return False
    return True


def read_json_strict(path: Path, *, schema: str | None = None) -> dict:
    path = Path(path)
    try:
        raw = path.read_bytes()
    except FileNotFoundError as exc:
        raise B27ShadowError(f"{path}: required authority is missing") from exc
    try:
        payload = _json_loads_strict(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise B27ShadowError(f"{path}: malformed JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise B27ShadowError(f"{path}: authority must be a JSON object")
    if schema is not None and payload.get("schema") != schema:
        raise B27ShadowError(
            f"{path}: schema {payload.get('schema')!r} != expected {schema!r}"
        )
    return payload


def read_kernel_locked_json(path: Path) -> dict:
    """Read an object whose first byte is held by a single-writer lock."""

    path = Path(path)
    try:
        return read_json_strict(path)
    except PermissionError:
        # B26 deliberately locks byte zero for single-writer authority.  Windows
        # denies a normal whole-file read while that byte-range lock is held, so
        # read the unlocked tail and restore the known leading object delimiter.
        try:
            with path.open("rb") as handle:
                handle.seek(1)
                raw = b"{" + handle.read()
        except OSError as exc:
            raise B27ShadowError(
                f"{path}: live kernel-locked authority cannot be read: {exc}"
            ) from exc
        try:
            payload = _json_loads_strict(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            raise B27ShadowError(
                f"{path}: malformed live kernel-locked authority: {exc}"
            ) from exc
        if not isinstance(payload, dict):
            raise B27ShadowError(
                f"{path}: live kernel-locked authority must be a JSON object"
            )
        return payload


def read_jsonl(path: Path) -> list[dict]:
    """Strict JSONL reader used by all shadow authorities.

    Empty files are valid.  A malformed or truncated row reports its exact
    file and line and fails closed.
    """

    path = Path(path)
    if not path.is_file():
        return []
    rows: list[dict] = []
    with path.open("rb") as handle:
        for line_number, raw in enumerate(handle, 1):
            if not raw.endswith(b"\n"):
                raise B27ShadowError(
                    f"{path}:{line_number}: truncated authoritative JSONL row"
                )
            if not raw.strip():
                raise B27ShadowError(
                    f"{path}:{line_number}: blank authoritative JSONL row"
                )
            try:
                row = _json_loads_strict(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                raise B27ShadowError(
                    f"{path}:{line_number}: malformed authoritative JSONL: {exc}"
                ) from exc
            if not isinstance(row, dict):
                raise B27ShadowError(
                    f"{path}:{line_number}: authoritative row is not an object"
                )
            row["_authority_line"] = line_number
            rows.append(row)
    return rows


def read_jsonl_tolerant(path: Path) -> list[dict]:
    """Tolerant reader only for non-authoritative collector diagnostics."""

    path = Path(path)
    if not path.is_file():
        return []
    rows: list[dict] = []
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            try:
                value = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                rows.append(value)
    return rows


def _without_internal(row: dict) -> dict:
    return {key: value for key, value in row.items() if not key.startswith("_")}


def _require_fields(path: Path, row: dict, fields: Iterable[str]) -> None:
    missing = [field for field in fields if field not in row]
    if missing:
        raise B27ShadowError(
            f"{path}:{row.get('_authority_line', '?')}: missing fields {missing}"
        )


def _row_context(path: Path, row: dict) -> str:
    return f"{path}:{row.get('_authority_line', '?')}"


def cost_model_hash(frozen: dict) -> str:
    return payload_sha256(frozen["execution_and_costs"])


def collector_build(collector_root: Path) -> str | None:
    root = Path(collector_root)
    lock_path = root / "collector.lock"
    if lock_path.is_file():
        try:
            lock = read_kernel_locked_json(lock_path)
        except B27ShadowError:
            lock = {}
        value = lock.get("collector_commit")
        if isinstance(value, str) and HEX_40.fullmatch(value):
            return value
    quality_path = root / "quality-current.json"
    if not quality_path.is_file():
        return None
    try:
        quality = read_json_strict(quality_path)
    except B27ShadowError:
        return None
    value = quality.get("collector_commit")
    return value if isinstance(value, str) and HEX_40.fullmatch(value) else None


def create_epoch(
    shadow_root: Path,
    collector_root: Path,
    *,
    prospective_start_ms: int | None = None,
    code_commit: str | None = None,
    collector_commit: str | None = None,
    campaign_id: str | None = None,
    created_utc: str | None = None,
    frozen: dict | None = None,
) -> dict:
    """Create the one immutable repaired epoch, or verify the existing one."""

    root = Path(shadow_root)
    frozen = frozen or load_frozen()
    code_commit = code_commit or git_head()
    collector_commit = collector_commit or collector_build(collector_root)
    if code_commit is None or not HEX_40.fullmatch(code_commit):
        raise B27ShadowError("cannot create epoch without a 40-hex repaired code commit")
    if collector_commit is None or not HEX_40.fullmatch(collector_commit):
        raise B27ShadowError("cannot create epoch without a 40-hex collector build")
    if prospective_start_ms is None:
        prospective_start_ms = boundary_floor(int(time.time() * 1000)) + QUARTER_MS
    prospective_start_ms = int(prospective_start_ms)
    if prospective_start_ms % QUARTER_MS:
        raise B27ShadowError("prospective_start_ms must be a UTC quarter-hour boundary")
    campaign_id = campaign_id or (
        f"{CAMPAIGN_FAMILY}-{datetime.fromtimestamp(prospective_start_ms / 1000, tz=timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
        f"-{frozen['_sha256'][:12]}"
    )
    payload = {
        "schema": EPOCH_SCHEMA,
        "campaign_id": campaign_id,
        "frozen_candidates_sha256": frozen["_sha256"],
        "repaired_code_commit": code_commit,
        "collector_build": collector_commit,
        "prospective_start_ms": prospective_start_ms,
        "prospective_start_utc": utc_iso(prospective_start_ms),
        "universe": list(frozen["universe"]),
        "event_grid": frozen["event"]["grid"],
        "horizon_seconds": int(frozen["event"]["primary_horizon_seconds"]),
        "cost_model_sha256": cost_model_hash(frozen),
        "created_utc": created_utc or utc_now(),
    }
    path = root / EPOCH_NAME
    if not exclusive_write_json(path, payload):
        existing = load_epoch(
            root,
            frozen=frozen,
            expected_code_commit=code_commit,
            expected_collector_build=collector_commit,
        )
        return existing
    payload["_sha256"] = file_sha256(path)
    return payload


def load_epoch(
    shadow_root: Path,
    *,
    frozen: dict | None = None,
    expected_code_commit: str | None = None,
    expected_collector_build: str | None = None,
) -> dict:
    root = Path(shadow_root)
    frozen = frozen or load_frozen()
    path = root / EPOCH_NAME
    epoch = read_json_strict(path, schema=EPOCH_SCHEMA)
    required = (
        "campaign_id",
        "frozen_candidates_sha256",
        "repaired_code_commit",
        "collector_build",
        "prospective_start_ms",
        "prospective_start_utc",
        "universe",
        "event_grid",
        "horizon_seconds",
        "cost_model_sha256",
        "created_utc",
    )
    missing = [field for field in required if field not in epoch]
    if missing:
        raise B27ShadowError(f"{path}: epoch missing fields {missing}")
    if not isinstance(epoch["campaign_id"], str) or not epoch["campaign_id"].startswith(
        f"{CAMPAIGN_FAMILY}-"
    ):
        raise B27ShadowError(f"{path}: invalid campaign ID")
    if not HEX_40.fullmatch(str(epoch["repaired_code_commit"])):
        raise B27ShadowError(f"{path}: invalid repaired code commit")
    if not HEX_40.fullmatch(str(epoch["collector_build"])):
        raise B27ShadowError(f"{path}: invalid collector build")
    if epoch["frozen_candidates_sha256"] != frozen["_sha256"]:
        raise B27ShadowError(f"{path}: frozen hash mismatch")
    if epoch["universe"] != list(frozen["universe"]):
        raise B27ShadowError(f"{path}: universe mismatch")
    if epoch["event_grid"] != frozen["event"]["grid"]:
        raise B27ShadowError(f"{path}: event grid mismatch")
    if int(epoch["horizon_seconds"]) != int(
        frozen["event"]["primary_horizon_seconds"]
    ):
        raise B27ShadowError(f"{path}: horizon mismatch")
    if epoch["cost_model_sha256"] != cost_model_hash(frozen):
        raise B27ShadowError(f"{path}: cost model mismatch")
    start_ms = int(epoch["prospective_start_ms"])
    if start_ms % QUARTER_MS or epoch["prospective_start_utc"] != utc_iso(start_ms):
        raise B27ShadowError(f"{path}: invalid prospective start")
    if expected_code_commit is not None and epoch["repaired_code_commit"] != expected_code_commit:
        raise B27ShadowError(
            f"{path}: repaired code {epoch['repaired_code_commit']} != running "
            f"{expected_code_commit}"
        )
    if (
        expected_collector_build is not None
        and epoch["collector_build"] != expected_collector_build
    ):
        raise B27ShadowError(
            f"{path}: collector build {epoch['collector_build']} != running "
            f"{expected_collector_build}"
        )
    epoch["_sha256"] = file_sha256(path)
    return epoch


def horizon_fits_in_day(
    boundary_ms: int, horizon_seconds: int, forced_flat_second: int
) -> bool:
    moment = datetime.fromtimestamp(boundary_ms / 1000.0, tz=timezone.utc)
    second_of_day = moment.hour * 3600 + moment.minute * 60 + moment.second
    return second_of_day + horizon_seconds <= forced_flat_second


def segments_covering(root: Path, start_ms: int, end_ms: int) -> list[Path]:
    candidates: list[tuple[str, Path]] = []
    segment_root = Path(root) / "segments"
    if not segment_root.is_dir():
        return []
    paths = list(segment_root.glob("*.jsonl.gz")) + list(
        segment_root.glob("*.partial")
    )
    for path in paths:
        match = SEGMENT_STAMP.search(path.name)
        if not match:
            continue
        stamp = datetime.strptime(match.group(1), "%Y%m%dT%H%M%SZ").replace(
            tzinfo=timezone.utc
        )
        bucket_start_ms = int(stamp.timestamp() * 1000)
        bucket_end_ms = bucket_start_ms + 3_600_000
        if (
            bucket_end_ms < start_ms - 60_000
            or bucket_start_ms > end_ms + 60_000
        ):
            continue
        candidates.append((path.name, path))
    return [path for _name, path in sorted(candidates)]


@dataclass
class WindowData:
    """Boundary data keyed by full exchange millisecond timestamps."""

    quotes: dict[str, dict[int, tuple[float, float]]] = field(default_factory=dict)
    depth: dict[str, dict[int, tuple[float, float]]] = field(default_factory=dict)
    trades: dict[str, list[tuple[int, float, float, bool]]] = field(
        default_factory=dict
    )
    premium: dict[str, dict[int, tuple[float, int]]] = field(
        default_factory=dict
    )
    rows_scanned: int = 0
    segments: list[str] = field(default_factory=list)
    partial_read_errors: list[str] = field(default_factory=list)
    collector_integrity_errors: list[str] = field(default_factory=list)
    collector_integrity_error_count: int = 0


def collector_event_fingerprint(row: dict) -> str:
    """Hash exchange semantics while excluding restart-dependent arrival metadata."""

    return payload_sha256(
        {
            "schema": row.get("schema"),
            "stream": row.get("stream"),
            "symbol": row.get("symbol"),
            "exchange_time_ms": row.get("exchange_time_ms"),
            "sequence": row.get("sequence"),
            "payload": row.get("payload"),
        }
    )


def scan_window(
    root: Path, symbols: tuple[str, ...], start_ms: int, end_ms: int
) -> WindowData:
    """Read exchange-clock data; an actively written gzip partial is nonfatal."""

    data = WindowData()
    symbol_keys = {
        symbol: b'"symbol": "' + symbol.encode() + b'"' for symbol in symbols
    }
    for symbol in symbols:
        data.quotes[symbol] = {}
        data.depth[symbol] = {}
        data.trades[symbol] = []
        data.premium[symbol] = {}
    seen_event_keys: dict[tuple[str, int], str] = {}
    for path in segments_covering(root, start_ms, end_ms):
        data.segments.append(path.name)
        try:
            handle = gzip.open(path, "rb")
        except OSError as exc:
            data.partial_read_errors.append(f"{path}: {exc}")
            continue
        try:
            try:
                for line_number, raw in enumerate(handle, start=1):
                    data.rows_scanned += 1
                    is_book = BOOK_MARK in raw
                    is_depth = not is_book and DEPTH_MARK in raw
                    is_trade = not is_book and not is_depth and TRADE_MARK in raw
                    is_premium = (
                        not is_book
                        and not is_depth
                        and not is_trade
                        and PREMIUM_MARK in raw
                    )
                    if not (is_book or is_depth or is_trade or is_premium):
                        continue
                    position = raw.find(TS_KEY)
                    if position < 0:
                        continue
                    comma = raw.find(b",", position)
                    if comma < 0:
                        continue
                    try:
                        exchange_ms = int(raw[position + len(TS_KEY) : comma])
                    except ValueError:
                        continue
                    if exchange_ms < start_ms or exchange_ms > end_ms:
                        continue
                    symbol = next(
                        (
                            candidate
                            for candidate, needle in symbol_keys.items()
                            if needle in raw
                        ),
                        None,
                    )
                    if symbol is None:
                        continue
                    try:
                        row = json.loads(raw)
                    except json.JSONDecodeError:
                        continue
                    event_id = row.get("event_id")
                    if isinstance(event_id, str) and event_id:
                        # Some public REST rows have no native event sequence,
                        # so B26's transport event_id can recur at later
                        # exchange timestamps.  Those are distinct observations.
                        event_key = (event_id, exchange_ms)
                        fingerprint = collector_event_fingerprint(row)
                        previous = seen_event_keys.get(event_key)
                        if previous is not None:
                            if previous != fingerprint:
                                data.collector_integrity_error_count += 1
                                if (
                                    len(data.collector_integrity_errors)
                                    < MAX_COLLECTOR_INTEGRITY_ERRORS
                                ):
                                    data.collector_integrity_errors.append(
                                        f"{path}:{line_number}: conflicting "
                                        f"collector event_id {event_id} at "
                                        f"exchange_time_ms {exchange_ms}"
                                    )
                            # Semantically identical restart duplicates count
                            # once; exchange-content conflicts fail eligibility.
                            continue
                        seen_event_keys[event_key] = fingerprint
                    payload = row.get("payload") or {}
                    if is_book:
                        try:
                            bid = float(payload["b"])
                            ask = float(payload["a"])
                        except (KeyError, TypeError, ValueError):
                            continue
                        if bid <= 0 or ask < bid:
                            continue
                        mid = (bid + ask) / 2.0
                        # Durable receive order resolves equal exchange-ms rows.
                        data.quotes[symbol][exchange_ms] = (
                            mid,
                            (ask - bid) / mid,
                        )
                    elif is_depth:
                        bids = payload.get("b") or []
                        asks = payload.get("a") or []
                        try:
                            bid_notional = sum(
                                float(level[0]) * float(level[1])
                                for level in bids[:20]
                            )
                            ask_notional = sum(
                                float(level[0]) * float(level[1])
                                for level in asks[:20]
                            )
                        except (TypeError, ValueError, IndexError):
                            continue
                        if bid_notional > 0 and ask_notional > 0:
                            data.depth[symbol][exchange_ms] = (
                                bid_notional,
                                ask_notional,
                            )
                    elif is_trade:
                        try:
                            price = float(payload["p"])
                            quantity = float(payload["q"])
                        except (KeyError, TypeError, ValueError):
                            continue
                        data.trades[symbol].append(
                            (
                                exchange_ms,
                                price,
                                quantity,
                                bool(payload.get("m")),
                            )
                        )
                    else:
                        try:
                            rate = float(payload["lastFundingRate"])
                            next_funding = int(payload["nextFundingTime"])
                        except (KeyError, TypeError, ValueError):
                            continue
                        data.premium[symbol][exchange_ms] = (
                            rate,
                            next_funding,
                        )
            except (EOFError, OSError) as exc:
                # A concurrently written .partial can lack its final gzip member.
                data.partial_read_errors.append(f"{path}: {exc}")
        finally:
            handle.close()
    for symbol in symbols:
        data.trades[symbol].sort(key=lambda item: item[0])
    return data


def latest_at_ms(
    series: dict[int, tuple[float, float]], moment_ms: int, max_age_seconds: int
):
    oldest = moment_ms - int(max_age_seconds) * 1000
    candidates = [stamp for stamp in series if oldest <= stamp <= moment_ms]
    if not candidates:
        return None, None
    stamp = max(candidates)
    return series[stamp], stamp


def first_at_ms(
    series: dict[int, tuple[float, float]], earliest_ms: int, max_wait_ms: int
):
    latest = earliest_ms + int(max_wait_ms)
    candidates = [stamp for stamp in series if earliest_ms <= stamp <= latest]
    if not candidates:
        return None, None
    stamp = min(candidates)
    return series[stamp], stamp


def realized_volatility(
    quotes: dict[int, tuple[float, float]], boundary_ms: int
) -> float | None:
    mids: list[float] = []
    for minute in range(30, 0, -1):
        value, _stamp = latest_at_ms(
            quotes, boundary_ms - minute * 60_000, 120
        )
        if value is not None:
            mids.append(value[0])
    if len(mids) < 8:
        return None
    returns = [
        mids[index] / mids[index - 1] - 1.0
        for index in range(1, len(mids))
        if mids[index - 1] > 0
    ]
    if len(returns) < 6:
        return None
    mean = statistics.fmean(returns)
    variance = sum((value - mean) ** 2 for value in returns) / (
        len(returns) - 1
    )
    return math.sqrt(variance)


@dataclass(frozen=True)
class Features:
    imbalance: float
    signed_notional: float
    depth_imbalance: float
    pressure_to_capacity: float
    relative_spread: float
    volatility: float
    mid: float
    trades: int
    book_exchange_ms: int
    depth_exchange_ms: int
    entry_mid: float
    entry_spread: float
    entry_exchange_ms: int


def build_features(
    symbol: str, boundary_ms: int, data: WindowData, frozen: dict
) -> tuple[Features | None, str | None, dict]:
    rules = frozen["eligibility"]
    event = frozen["event"]
    quality: dict[str, object] = {
        "collector_partial_read_errors": list(data.partial_read_errors),
        "collector_integrity_errors": list(data.collector_integrity_errors),
        "collector_integrity_error_count": (
            data.collector_integrity_error_count
        ),
    }
    if data.collector_integrity_error_count:
        return None, "CONFLICTING_DUPLICATE_COLLECTOR_EVENT", quality
    quote, quote_ms = latest_at_ms(
        data.quotes[symbol],
        boundary_ms,
        int(rules["max_book_staleness_seconds"]),
    )
    if quote is None or quote_ms is None:
        return None, "STALE_OR_MISSING_BOOK", quality
    if quote_ms > boundary_ms:
        raise B27ShadowError("mechanical causality invariant failed for book")
    quality["book_exchange_time_ms"] = quote_ms
    quality["book_age_ms"] = boundary_ms - quote_ms
    depth_value, depth_ms = latest_at_ms(
        data.depth[symbol],
        boundary_ms,
        int(rules["max_depth_staleness_seconds"]),
    )
    if depth_value is None or depth_ms is None:
        return None, "STALE_OR_MISSING_DEPTH", quality
    if depth_ms > boundary_ms:
        raise B27ShadowError("mechanical causality invariant failed for depth")
    quality["depth_exchange_time_ms"] = depth_ms
    quality["depth_age_ms"] = boundary_ms - depth_ms
    if quote[1] > float(rules["max_relative_spread"]):
        quality["relative_spread"] = quote[1]
        return None, "SPREAD_TOO_WIDE", quality

    window_start_ms = (
        boundary_ms - int(event["observation_window_seconds"]) * 1000
    )
    buy = sell = 0.0
    count = 0
    for exchange_ms, price, quantity, maker_buyer in data.trades[symbol]:
        if exchange_ms < window_start_ms or exchange_ms > boundary_ms:
            continue
        notional = price * quantity
        count += 1
        if maker_buyer:
            sell += notional
        else:
            buy += notional
    quality["trades_in_window"] = count
    if count < int(rules["min_trades_in_window"]) or buy + sell <= 0.0:
        return None, "INSUFFICIENT_TRADES", quality

    volatility = realized_volatility(data.quotes[symbol], boundary_ms)
    if volatility is None or volatility <= 0.0:
        return None, "VOLATILITY_UNAVAILABLE", quality

    earliest_entry_ms = boundary_ms + int(event["publication_delay_ms"])
    entry, entry_ms = first_at_ms(
        data.quotes[symbol], earliest_entry_ms, ENTRY_LOOKUP_WINDOW_MS
    )
    if entry is None or entry_ms is None:
        return None, "NO_ENTRY_REFERENCE", quality
    signed = buy - sell
    capacity = depth_value[1] if signed >= 0 else depth_value[0]
    return (
        Features(
            imbalance=(buy - sell) / (buy + sell),
            signed_notional=signed,
            depth_imbalance=(depth_value[0] - depth_value[1])
            / (depth_value[0] + depth_value[1]),
            pressure_to_capacity=(signed / capacity) if capacity > 0 else 0.0,
            relative_spread=quote[1],
            volatility=volatility,
            mid=quote[0],
            trades=count,
            book_exchange_ms=quote_ms,
            depth_exchange_ms=depth_ms,
            entry_mid=entry[0],
            entry_spread=entry[1],
            entry_exchange_ms=entry_ms,
        ),
        None,
        quality,
    )


def snapshot_for(
    symbol: str, boundary_ms: int, data: WindowData, frozen: dict
) -> dict | None:
    """Return separate causal feature and delayed execution references."""

    rules = frozen["eligibility"]
    event = frozen["event"]
    quote, quote_ms = latest_at_ms(
        data.quotes[symbol],
        boundary_ms,
        int(rules["max_book_staleness_seconds"]),
    )
    if quote is None or quote_ms is None:
        return None
    earliest_entry_ms = boundary_ms + int(event["publication_delay_ms"])
    entry, entry_ms = first_at_ms(
        data.quotes[symbol], earliest_entry_ms, ENTRY_LOOKUP_WINDOW_MS
    )
    if entry is None or entry_ms is None:
        return None
    return {
        "symbol": symbol,
        "boundary_ms": boundary_ms,
        "boundary_utc": utc_iso(boundary_ms),
        "feature_reference": {
            "mid": quote[0],
            "relative_spread": quote[1],
            "exchange_time_ms": quote_ms,
        },
        "execution_reference": {
            "mid": entry[0],
            "relative_spread": entry[1],
            "exchange_time_ms": entry_ms,
        },
    }


def candidate_score(candidate_id: str, features: Features) -> float:
    """Frozen formulas: no fitted parameter, sign flip, or rescaling."""

    if candidate_id == "V1":
        return features.imbalance
    if candidate_id == "V2":
        return features.pressure_to_capacity
    if candidate_id == "V3":
        return features.imbalance * (
            features.volatility
            / (features.volatility + features.relative_spread)
        )
    raise B27ShadowError(f"unknown candidate: {candidate_id}")


def decision_id(candidate_id: str, symbol: str, boundary_ms: int) -> str:
    material = f"{candidate_id}|{symbol}|{boundary_ms}"
    return hashlib.blake2b(material.encode("utf-8"), digest_size=12).hexdigest()


def market_event_id(symbol: str, boundary_ms: int) -> str:
    return hashlib.blake2b(
        f"{symbol}|{boundary_ms}".encode("utf-8"), digest_size=12
    ).hexdigest()


def snapshot_id(symbol: str, boundary_ms: int) -> str:
    return hashlib.blake2b(
        f"snapshot|{symbol}|{boundary_ms}".encode("utf-8"), digest_size=12
    ).hexdigest()


def _validate_common_authority(
    path: Path, row: dict, schema: str, epoch: dict
) -> None:
    context = _row_context(path, row)
    if row.get("schema") != schema:
        raise B27ShadowError(
            f"{context}: schema {row.get('schema')!r} != {schema!r}"
        )
    if row.get("campaign_id") != epoch["campaign_id"]:
        raise B27ShadowError(f"{context}: campaign ID mismatch")
    if row.get("epoch_sha256") != epoch["_sha256"]:
        raise B27ShadowError(f"{context}: epoch hash mismatch")
    if row.get("frozen_sha256") != epoch["frozen_candidates_sha256"]:
        raise B27ShadowError(f"{context}: frozen hash mismatch")


def load_journal(path: Path, epoch: dict, frozen: dict) -> list[dict]:
    rows = read_jsonl(path)
    candidates = tuple(
        item["candidate_id"] for item in frozen["candidates"]
    )
    thresholds = {
        item["candidate_id"]: float(item["threshold"])
        for item in frozen["candidates"]
    }
    seen_ids: dict[str, int] = {}
    seen_keys: dict[tuple[str, str, int], int] = {}
    for row in rows:
        _validate_common_authority(path, row, JOURNAL_SCHEMA, epoch)
        _require_fields(
            path,
            row,
            (
                "decision_id",
                "market_event_id",
                "candidate_id",
                "symbol",
                "boundary_ms",
                "action",
                "score",
                "threshold",
                "abstention_reason",
                "event_valid",
                "features",
                "feature_reference",
                "entry_reference",
                "exit_reference_due_ms",
            ),
        )
        context = _row_context(path, row)
        boundary_ms = int(row["boundary_ms"])
        if boundary_ms < int(epoch["prospective_start_ms"]):
            raise B27ShadowError(f"{context}: pre-epoch decision")
        if boundary_ms % QUARTER_MS:
            raise B27ShadowError(f"{context}: off-grid decision boundary")
        candidate = str(row["candidate_id"])
        symbol = str(row["symbol"])
        if candidate not in candidates or symbol not in epoch["universe"]:
            raise B27ShadowError(f"{context}: candidate or symbol outside freeze")
        expected_id = decision_id(candidate, symbol, boundary_ms)
        if row["decision_id"] != expected_id:
            raise B27ShadowError(f"{context}: non-deterministic decision ID")
        expected_event = market_event_id(symbol, boundary_ms)
        if row["market_event_id"] != expected_event:
            raise B27ShadowError(f"{context}: invalid market event ID")
        identity = str(row["decision_id"])
        key = (candidate, symbol, boundary_ms)
        if identity in seen_ids:
            raise B27ShadowError(
                f"{context}: duplicate decision ID; first at line {seen_ids[identity]}"
            )
        if key in seen_keys:
            raise B27ShadowError(
                f"{context}: duplicate candidate-symbol-boundary; first at "
                f"line {seen_keys[key]}"
            )
        seen_ids[identity] = int(row["_authority_line"])
        seen_keys[key] = int(row["_authority_line"])
        if row["action"] not in {"LONG", "SHORT", "FLAT"}:
            raise B27ShadowError(f"{context}: invalid action")
        threshold = thresholds[candidate]
        if not _isclose(row["threshold"], threshold):
            raise B27ShadowError(f"{context}: frozen threshold mismatch")
        horizon_due = (
            boundary_ms
            + int(frozen["event"]["primary_horizon_seconds"]) * 1000
        )
        if int(row["exit_reference_due_ms"]) != horizon_due:
            raise B27ShadowError(f"{context}: frozen horizon mismatch")
        if bool(row["event_valid"]):
            reference = row.get("feature_reference") or {}
            book_ms = int(reference.get("book_exchange_time_ms", boundary_ms + 1))
            depth_ms = int(reference.get("depth_exchange_time_ms", boundary_ms + 1))
            if book_ms > boundary_ms or depth_ms > boundary_ms:
                raise B27ShadowError(f"{context}: feature timestamp leakage")
            entry = row.get("entry_reference") or {}
            entry_ms = int(entry.get("exchange_time_ms", -1))
            earliest = boundary_ms + 1000
            if not earliest <= entry_ms <= earliest + ENTRY_LOOKUP_WINDOW_MS:
                raise B27ShadowError(f"{context}: invalid delayed entry timestamp")
            features = row.get("features") or {}
            required_features = {
                "imbalance",
                "signed_notional",
                "depth_imbalance",
                "pressure_to_capacity",
                "relative_spread",
                "volatility",
                "trades_in_window",
            }
            if not required_features <= set(features):
                raise B27ShadowError(f"{context}: incomplete frozen feature payload")
            if candidate == "V1":
                expected_score = float(features["imbalance"])
            elif candidate == "V2":
                expected_score = float(features["pressure_to_capacity"])
            else:
                volatility = float(features["volatility"])
                spread = float(features["relative_spread"])
                expected_score = float(features["imbalance"]) * (
                    volatility / (volatility + spread)
                )
            if not _isclose(row["score"], expected_score):
                raise B27ShadowError(f"{context}: frozen score recomputation mismatch")
            forced_flat = not horizon_fits_in_day(
                boundary_ms,
                int(frozen["event"]["primary_horizon_seconds"]),
                int(frozen["event"]["forced_flat_second_of_day"]),
            )
            if forced_flat:
                expected_action = "FLAT"
                expected_reason = "HORIZON_CROSSES_DAY_BOUNDARY"
            elif expected_score >= threshold:
                expected_action = "LONG"
                expected_reason = None
            elif expected_score <= -threshold:
                expected_action = "SHORT"
                expected_reason = None
            else:
                expected_action = "FLAT"
                expected_reason = "SCORE_BELOW_THRESHOLD"
            if (
                row["action"] != expected_action
                or row["abstention_reason"] != expected_reason
            ):
                raise B27ShadowError(f"{context}: frozen decision semantics mismatch")
            funding_state = row.get("funding_state")
            if funding_state is not None and int(
                funding_state.get("observed_exchange_time_ms", boundary_ms + 1)
            ) > boundary_ms:
                raise B27ShadowError(f"{context}: future funding state")
        elif (
            row["score"] is not None
            or row["action"] != "FLAT"
            or row["entry_reference"] is not None
        ):
            raise B27ShadowError(f"{context}: invalid event cannot be actionable")
    return rows


def load_snapshots(path: Path, epoch: dict) -> list[dict]:
    rows = read_jsonl(path)
    seen_ids: dict[str, tuple[int, dict]] = {}
    seen_keys: dict[tuple[str, int], tuple[int, dict]] = {}
    for row in rows:
        _validate_common_authority(path, row, SNAPSHOT_SCHEMA, epoch)
        _require_fields(
            path,
            row,
            (
                "snapshot_id",
                "symbol",
                "boundary_ms",
                "feature_reference",
                "execution_reference",
            ),
        )
        context = _row_context(path, row)
        boundary_ms = int(row["boundary_ms"])
        symbol = str(row["symbol"])
        if boundary_ms < int(epoch["prospective_start_ms"]):
            raise B27ShadowError(f"{context}: pre-epoch snapshot")
        if symbol not in epoch["universe"] or boundary_ms % QUARTER_MS:
            raise B27ShadowError(f"{context}: invalid snapshot identity")
        expected = snapshot_id(symbol, boundary_ms)
        if row["snapshot_id"] != expected:
            raise B27ShadowError(f"{context}: non-deterministic snapshot ID")
        feature_ms = int(row["feature_reference"].get("exchange_time_ms", boundary_ms + 1))
        execution_ms = int(row["execution_reference"].get("exchange_time_ms", -1))
        if feature_ms > boundary_ms:
            raise B27ShadowError(f"{context}: snapshot feature timestamp leakage")
        earliest = boundary_ms + 1000
        if not earliest <= execution_ms <= earliest + ENTRY_LOOKUP_WINDOW_MS:
            raise B27ShadowError(f"{context}: invalid snapshot execution timestamp")
        clean = _without_internal(row)
        identity = str(row["snapshot_id"])
        key = (symbol, boundary_ms)
        if identity in seen_ids:
            first_line, first = seen_ids[identity]
            kind = "conflicting " if first != clean else ""
            raise B27ShadowError(
                f"{context}: {kind}duplicate snapshot ID; first at line {first_line}"
            )
        if key in seen_keys:
            first_line, first = seen_keys[key]
            kind = "conflicting " if first != clean else ""
            raise B27ShadowError(
                f"{context}: {kind}duplicate symbol-boundary snapshot; first at "
                f"line {first_line}"
            )
        seen_ids[identity] = (int(row["_authority_line"]), clean)
        seen_keys[key] = (int(row["_authority_line"]), clean)
    return rows


def load_ledger(path: Path, epoch: dict) -> list[dict]:
    rows = read_jsonl(path)
    seen_events: dict[str, int] = {}
    versions: dict[str, list[int]] = {}
    terminal: dict[str, int] = {}
    for row in rows:
        _validate_common_authority(path, row, LEDGER_SCHEMA, epoch)
        _require_fields(
            path,
            row,
            (
                "ledger_event_id",
                "decision_id",
                "state_version",
                "state",
                "candidate_id",
                "symbol",
                "boundary_ms",
                "recorded_utc",
            ),
        )
        context = _row_context(path, row)
        event_id = str(row["ledger_event_id"])
        if event_id in seen_events:
            raise B27ShadowError(
                f"{context}: duplicate ledger event ID; first at line "
                f"{seen_events[event_id]}"
            )
        seen_events[event_id] = int(row["_authority_line"])
        state = str(row["state"])
        if state not in LEDGER_STATES:
            raise B27ShadowError(f"{context}: invalid ledger state {state}")
        decision = str(row["decision_id"])
        version = int(row["state_version"])
        versions.setdefault(decision, []).append(version)
        if state in TERMINAL_LEDGER_STATES:
            if decision in terminal:
                raise B27ShadowError(
                    f"{context}: duplicate terminal settlement; first at line "
                    f"{terminal[decision]}"
                )
            terminal[decision] = int(row["_authority_line"])
    for decision, sequence in versions.items():
        if sequence != list(range(1, len(sequence) + 1)):
            raise B27ShadowError(
                f"{path}: nonconsecutive ledger state versions for {decision}: "
                f"{sequence}"
            )
    return rows


def ledger_current(rows: list[dict]) -> dict[str, dict]:
    current: dict[str, dict] = {}
    for row in rows:
        current[str(row["decision_id"])] = row
    return current


def authoritative_hash(rows: Iterable[dict]) -> dict:
    clean = [_without_internal(row) for row in rows]
    digest = hashlib.sha256()
    for row in clean:
        digest.update(canonical_json_bytes(row))
    return {"sha256": digest.hexdigest(), "rows": len(clean)}


@dataclass
class ShadowRunner:
    collector_root: Path = DEFAULT_COLLECTOR_ROOT
    shadow_root: Path = DEFAULT_SHADOW_ROOT
    frozen: dict = field(default_factory=load_frozen)
    enforce_build: bool = True

    def __post_init__(self) -> None:
        self.collector_root = Path(self.collector_root)
        self.shadow_root = Path(self.shadow_root)
        self.symbols = tuple(self.frozen["universe"])
        self.candidates = tuple(
            item["candidate_id"] for item in self.frozen["candidates"]
        )
        self.thresholds = {
            item["candidate_id"]: float(item["threshold"])
            for item in self.frozen["candidates"]
        }
        expected_code = git_head() if self.enforce_build else None
        expected_collector = (
            collector_build(self.collector_root) if self.enforce_build else None
        )
        self.epoch = load_epoch(
            self.shadow_root,
            frozen=self.frozen,
            expected_code_commit=expected_code,
            expected_collector_build=expected_collector,
        )
        self._reload_authority()

    @property
    def epoch_path(self) -> Path:
        return self.shadow_root / EPOCH_NAME

    @property
    def journal_path(self) -> Path:
        return self.shadow_root / JOURNAL_NAME

    @property
    def snapshot_path(self) -> Path:
        return self.shadow_root / SNAPSHOT_NAME

    @property
    def ledger_path(self) -> Path:
        return self.shadow_root / LEDGER_NAME

    @property
    def heartbeat_path(self) -> Path:
        return self.shadow_root / HEARTBEAT_NAME

    @property
    def final_decision_path(self) -> Path:
        return self.shadow_root / FINAL_DECISION_NAME

    @property
    def operations_path(self) -> Path:
        return self.shadow_root / OPERATIONS_NAME

    @property
    def lock_path(self) -> Path:
        return self.shadow_root / LOCK_NAME

    @property
    def stop_request_path(self) -> Path:
        return self.shadow_root / STOP_REQUEST_NAME

    def _reload_authority(self) -> None:
        self._journal = load_journal(
            self.journal_path, self.epoch, self.frozen
        )
        self._snapshots = load_snapshots(self.snapshot_path, self.epoch)
        self._ledger = load_ledger(self.ledger_path, self.epoch)
        self._journaled = {
            str(row["decision_id"]) for row in self._journal
        }
        self._snapshotted = {
            (str(row["symbol"]), int(row["boundary_ms"]))
            for row in self._snapshots
        }
        self._ledger_current = ledger_current(self._ledger)

    def snapshots(self) -> dict[tuple[str, int], dict]:
        return {
            (str(row["symbol"]), int(row["boundary_ms"])): row
            for row in self._snapshots
        }

    def _authority_fields(self) -> dict:
        return {
            "campaign_id": self.epoch["campaign_id"],
            "epoch_sha256": self.epoch["_sha256"],
            "frozen_sha256": self.frozen["_sha256"],
        }

    def _append_ledger_state(
        self,
        decision: dict,
        state: str,
        *,
        attempt_boundary_ms: int,
        extra: dict | None = None,
    ) -> dict:
        identity = str(decision["decision_id"])
        current = self._ledger_current.get(identity)
        if current and current["state"] in TERMINAL_LEDGER_STATES:
            return current
        if (
            current
            and current["state"] == state
            and int(current.get("attempt_boundary_ms", -1)) == attempt_boundary_ms
        ):
            return current
        version = int(current["state_version"]) + 1 if current else 1
        event_material = f"{identity}|{version}|{state}|{attempt_boundary_ms}"
        row = {
            "schema": LEDGER_SCHEMA,
            **self._authority_fields(),
            "ledger_event_id": hashlib.blake2b(
                event_material.encode("utf-8"), digest_size=12
            ).hexdigest(),
            "decision_id": identity,
            "state_version": version,
            "state": state,
            "candidate_id": decision["candidate_id"],
            "symbol": decision["symbol"],
            "action": decision["action"],
            "boundary_ms": int(decision["boundary_ms"]),
            "attempt_boundary_ms": int(attempt_boundary_ms),
            "recorded_utc": utc_now(),
            "orders_transmitted": 0,
            "authenticated_calls": 0,
        }
        if extra:
            row.update(extra)
        append_durable(self.ledger_path, row)
        row["_authority_line"] = len(self._ledger) + 1
        self._ledger.append(row)
        self._ledger_current[identity] = row
        return row

    def run_boundary(self, boundary_ms: int) -> dict:
        """Journal one repaired epoch boundary and settle all outcomes now due."""

        boundary_ms = int(boundary_ms)
        if boundary_ms % QUARTER_MS:
            raise B27ShadowError("boundary is not on the UTC quarter-hour grid")
        if boundary_ms < int(self.epoch["prospective_start_ms"]):
            raise B27ShadowError(
                f"boundary {boundary_ms} precedes immutable prospective start "
                f"{self.epoch['prospective_start_ms']}"
            )
        self._reload_authority()
        event = self.frozen["event"]
        horizon_ms = int(event["primary_horizon_seconds"]) * 1000
        start_ms = boundary_ms - (VOLATILITY_WINDOW_SECONDS + 120) * 1000
        end_ms = boundary_ms + int(event["publication_delay_ms"]) + ENTRY_LOOKUP_WINDOW_MS
        data = scan_window(
            self.collector_root, self.symbols, start_ms, end_ms
        )
        actionable = flat = abstentions = valid_events = 0
        for symbol in self.symbols:
            features, reason, quality = build_features(
                symbol, boundary_ms, data, self.frozen
            )
            premium_stamps = [
                stamp for stamp in data.premium[symbol] if stamp <= boundary_ms
            ]
            premium_state = None
            if premium_stamps:
                premium_ms = max(premium_stamps)
                premium_rate, next_funding_ms = data.premium[symbol][
                    premium_ms
                ]
                premium_state = {
                    "observed_exchange_time_ms": premium_ms,
                    "last_funding_rate": premium_rate,
                    "next_funding_time_ms": next_funding_ms,
                }
            valid_event = features is not None
            if valid_event:
                valid_events += 1
            snapshot = snapshot_for(symbol, boundary_ms, data, self.frozen)
            if snapshot is not None and (symbol, boundary_ms) not in self._snapshotted:
                snapshot_row = {
                    "schema": SNAPSHOT_SCHEMA,
                    **self._authority_fields(),
                    "snapshot_id": snapshot_id(symbol, boundary_ms),
                    **snapshot,
                    "recorded_utc": utc_now(),
                }
                append_durable(self.snapshot_path, snapshot_row)
                snapshot_row["_authority_line"] = len(self._snapshots) + 1
                self._snapshots.append(snapshot_row)
                self._snapshotted.add((symbol, boundary_ms))

            forced_reason = None
            if not horizon_fits_in_day(
                boundary_ms,
                int(event["primary_horizon_seconds"]),
                int(event["forced_flat_second_of_day"]),
            ):
                forced_reason = "HORIZON_CROSSES_DAY_BOUNDARY"

            for candidate_id in self.candidates:
                identity = decision_id(candidate_id, symbol, boundary_ms)
                if identity in self._journaled:
                    continue
                threshold = self.thresholds[candidate_id]
                score = (
                    candidate_score(candidate_id, features)
                    if features is not None
                    else None
                )
                if features is None or forced_reason is not None:
                    action = "FLAT"
                    abstention_reason = forced_reason or reason
                elif score is not None and score >= threshold:
                    action = "LONG"
                    abstention_reason = None
                elif score is not None and score <= -threshold:
                    action = "SHORT"
                    abstention_reason = None
                else:
                    action = "FLAT"
                    abstention_reason = "SCORE_BELOW_THRESHOLD"
                if action in {"LONG", "SHORT"}:
                    actionable += 1
                else:
                    flat += 1
                    if features is None:
                        abstentions += 1
                feature_payload = (
                    {
                        "imbalance": features.imbalance,
                        "signed_notional": features.signed_notional,
                        "depth_imbalance": features.depth_imbalance,
                        "pressure_to_capacity": features.pressure_to_capacity,
                        "relative_spread": features.relative_spread,
                        "volatility": features.volatility,
                        "trades_in_window": features.trades,
                    }
                    if features is not None
                    else {}
                )
                feature_reference = (
                    {
                        "book_exchange_time_ms": features.book_exchange_ms,
                        "depth_exchange_time_ms": features.depth_exchange_ms,
                    }
                    if features is not None
                    else {}
                )
                entry_reference = (
                    {
                        "mid": features.entry_mid,
                        "relative_spread": features.entry_spread,
                        "exchange_time_ms": features.entry_exchange_ms,
                    }
                    if features is not None
                    else None
                )
                row = {
                    "schema": JOURNAL_SCHEMA,
                    **self._authority_fields(),
                    "decision_id": identity,
                    "market_event_id": market_event_id(symbol, boundary_ms),
                    "candidate_id": candidate_id,
                    "symbol": symbol,
                    "boundary_ms": boundary_ms,
                    "boundary_utc": utc_iso(boundary_ms),
                    "decision_utc": utc_iso(
                        boundary_ms + int(event["publication_delay_ms"])
                    ),
                    "action": action,
                    "score": score,
                    "threshold": threshold,
                    "abstention_reason": abstention_reason,
                    "event_valid": valid_event,
                    "features": feature_payload,
                    "feature_reference": feature_reference,
                    "entry_reference": entry_reference,
                    "exit_reference_due_ms": boundary_ms + horizon_ms,
                    "funding_state": premium_state,
                    "data_quality": quality,
                    "recorded_utc": utc_now(),
                    "orders_transmitted": 0,
                    "authenticated_calls": 0,
                }
                append_durable(self.journal_path, row)
                row["_authority_line"] = len(self._journal) + 1
                self._journal.append(row)
                self._journaled.add(identity)
                if action in {"LONG", "SHORT"}:
                    self._append_ledger_state(
                        row,
                        "PENDING_EXIT",
                        attempt_boundary_ms=boundary_ms,
                        extra={"exit_reference_due_ms": boundary_ms + horizon_ms},
                    )
        settled, retryable, invalid = self.settle_due(boundary_ms)
        heartbeat = self.write_heartbeat(
            state="RUNNING",
            last_boundary_ms=boundary_ms,
            rows_scanned=data.rows_scanned,
            segments_read=data.segments[-3:],
            partial_read_errors=data.partial_read_errors,
            unique_valid_events=valid_events,
            candidate_evaluations=valid_events * len(self.candidates),
            actionable_decisions=actionable,
            flat_decisions=flat,
            abstentions=abstentions,
            settled_round_trips=settled,
            retryable_missing_exits=retryable,
            terminal_invalid_outcomes=invalid,
        )
        return heartbeat

    def _settlement_values(self, decision: dict, exit_snapshot: dict) -> dict:
        costs = self.frozen["execution_and_costs"]
        notional = float(costs["notional_per_decision_usdt"])
        entry = decision["entry_reference"]
        exit_reference = exit_snapshot["execution_reference"]
        entry_mid = float(entry["mid"])
        exit_mid = float(exit_reference["mid"])
        direction = 1.0 if decision["action"] == "LONG" else -1.0
        gross = direction * (exit_mid / entry_mid - 1.0) * notional
        fees = (
            2.0
            * notional
            * float(costs["taker_fee_fraction_per_side"])
        )
        half_spread = (
            notional
            * (
                float(entry["relative_spread"])
                + float(exit_reference["relative_spread"])
            )
            / 2.0
        )
        slippage = (
            2.0
            * notional
            * float(costs["slippage_bps_per_side"])
            * BPS
        )
        impact = (
            2.0
            * notional
            * float(costs["impact_bps_per_side"])
            * BPS
        )
        funding = 0.0
        state = decision.get("funding_state")
        boundary_ms = int(decision["boundary_ms"])
        due_ms = boundary_ms + int(self.frozen["event"]["primary_horizon_seconds"]) * 1000
        if state and state.get("next_funding_time_ms") is not None:
            next_funding = int(state["next_funding_time_ms"])
            if boundary_ms <= next_funding <= due_ms:
                funding = (
                    direction
                    * float(state["last_funding_rate"])
                    * notional
                )
        total_cost = fees + half_spread + slippage + impact + funding
        return {
            "utc_day": utc_day(boundary_ms),
            "entry_exchange_ms": int(entry["exchange_time_ms"]),
            "exit_exchange_ms": int(exit_reference["exchange_time_ms"]),
            "entry_mid": entry_mid,
            "exit_mid": exit_mid,
            "notional_usdt": notional,
            "gross_usdt": gross,
            "fees_usdt": fees,
            "spread_usdt": half_spread,
            "slippage_usdt": slippage,
            "impact_usdt": impact,
            "funding_usdt": funding,
            "cost_usdt": total_cost,
            "net_usdt": gross - total_cost,
            "exit_reference_due_ms": due_ms,
        }

    def settle_due(self, now_boundary_ms: int) -> tuple[int, int, int]:
        """Settle exact four-hour references or advance explicit missing states."""

        horizon_ms = int(self.frozen["event"]["primary_horizon_seconds"]) * 1000
        snapshots = self.snapshots()
        settled = retryable = invalid = 0
        for decision in self._journal:
            if decision.get("action") not in {"LONG", "SHORT"}:
                continue
            boundary_ms = int(decision["boundary_ms"])
            due_ms = boundary_ms + horizon_ms
            if due_ms > now_boundary_ms:
                continue
            identity = str(decision["decision_id"])
            current = self._ledger_current.get(identity)
            if current and current["state"] in TERMINAL_LEDGER_STATES:
                continue
            exit_snapshot = snapshots.get((str(decision["symbol"]), due_ms))
            if exit_snapshot is not None:
                self._append_ledger_state(
                    decision,
                    "SETTLED",
                    attempt_boundary_ms=now_boundary_ms,
                    extra=self._settlement_values(decision, exit_snapshot),
                )
                settled += 1
                continue
            if now_boundary_ms <= due_ms + MISSING_EXIT_RECOVERY_WINDOW_MS:
                self._append_ledger_state(
                    decision,
                    "RETRYABLE_MISSING_EXIT",
                    attempt_boundary_ms=now_boundary_ms,
                    extra={
                        "exit_reference_due_ms": due_ms,
                        "recovery_deadline_ms": due_ms
                        + MISSING_EXIT_RECOVERY_WINDOW_MS,
                        "reason": "EXACT_EXIT_REFERENCE_NOT_YET_DURABLE",
                    },
                )
                retryable += 1
            else:
                self._append_ledger_state(
                    decision,
                    "TERMINAL_INVALID_DATA",
                    attempt_boundary_ms=now_boundary_ms,
                    extra={
                        "exit_reference_due_ms": due_ms,
                        "recovery_deadline_ms": due_ms
                        + MISSING_EXIT_RECOVERY_WINDOW_MS,
                        "reason": "EXACT_EXIT_REFERENCE_MISSING_AFTER_RECOVERY_WINDOW",
                    },
                )
                invalid += 1
        return settled, retryable, invalid

    def recover_missed(self, *, now_ms: int | None = None) -> int:
        """Recover only current-epoch boundaries reconstructible from durable data."""

        now_ms = int(time.time() * 1000) if now_ms is None else int(now_ms)
        newest = boundary_floor(now_ms)
        if now_ms < newest + int(self.frozen["event"]["settle_seconds"]) * 1000:
            newest -= QUARTER_MS
        oldest = int(self.epoch["prospective_start_ms"])
        processed = 0
        boundary = oldest
        while boundary <= newest:
            missing = any(
                decision_id(candidate, symbol, boundary) not in self._journaled
                for candidate in self.candidates
                for symbol in self.symbols
            )
            if missing:
                self.run_boundary(boundary)
                processed += 1
            boundary += QUARTER_MS
        return processed

    def backfill(
        self, lookback_hours: int | None = None, *, now_ms: int | None = None
    ) -> int:
        """Compatibility entrypoint; lookback cannot cross the immutable epoch."""

        del lookback_hours
        return self.recover_missed(now_ms=now_ms)

    def _base_heartbeat(self, state: str) -> dict:
        return {
            "schema": HEARTBEAT_SCHEMA,
            **self._authority_fields(),
            "state": state,
            "pid": os.getpid(),
            "code_commit": git_head(),
            "collector_build": collector_build(self.collector_root),
            "recorded_utc": utc_now(),
            "orders_transmitted": 0,
            "authenticated_calls": 0,
        }

    def write_heartbeat(self, *, state: str, **fields) -> dict:
        payload = {**self._base_heartbeat(state), **fields}
        atomic_write_json(self.heartbeat_path, payload)
        return payload

    def _stop_requested(self) -> bool:
        if not self.stop_request_path.is_file():
            return False
        request = read_json_strict(
            self.stop_request_path, schema=STOP_REQUEST_SCHEMA
        )
        return (
            request.get("campaign_id") == self.epoch["campaign_id"]
            and request.get("epoch_sha256") == self.epoch["_sha256"]
            and int(request.get("pid", -1)) == os.getpid()
        )

    def serve(
        self, *, max_boundaries: int | None = None, sleep_fn=time.sleep
    ) -> int:
        """Acquire the kernel lock, recover this epoch, and run one writer."""

        metadata = {
            "schema": "b27-2r-shadow-lock-v1",
            **self._authority_fields(),
            "pid": os.getpid(),
            "code_commit": git_head(),
            "collector_build": collector_build(self.collector_root),
            "started_utc": utc_now(),
            "command": "python -m b27flow shadow",
        }
        processed = 0
        with ShadowWriterLock(self.lock_path, metadata):
            append_durable(
                self.operations_path,
                {
                    "schema": OPERATION_SCHEMA,
                    **self._authority_fields(),
                    "operation": "SHADOW_STARTED",
                    "pid": os.getpid(),
                    "code_commit": git_head(),
                    "collector_build": collector_build(self.collector_root),
                    "recorded_utc": utc_now(),
                },
            )
            self.write_heartbeat(state="RECOVERING", last_boundary_ms=None)
            self.recover_missed()
            self.write_heartbeat(
                state="WAITING_NEXT_BOUNDARY",
                last_boundary_ms=max(
                    (
                        int(row["boundary_ms"])
                        for row in self._journal
                    ),
                    default=None,
                ),
            )
            try:
                while max_boundaries is None or processed < max_boundaries:
                    if self._stop_requested():
                        break
                    settle_seconds = int(self.frozen["event"]["settle_seconds"])
                    now_ms = int(time.time() * 1000)
                    next_boundary = boundary_floor(now_ms) + QUARTER_MS
                    target = next_boundary / 1000.0 + settle_seconds
                    while time.time() < target:
                        if self._stop_requested():
                            break
                        delay = min(30.0, max(0.0, target - time.time()))
                        sleep_fn(delay)
                        self.write_heartbeat(
                            state="WAITING_NEXT_BOUNDARY",
                            last_boundary_ms=(
                                max(
                                    (
                                        int(row["boundary_ms"])
                                        for row in self._journal
                                    ),
                                    default=None,
                                )
                            ),
                        )
                    if self._stop_requested():
                        break
                    self.run_boundary(next_boundary)
                    processed += 1
            finally:
                append_durable(
                    self.operations_path,
                    {
                        "schema": OPERATION_SCHEMA,
                        **self._authority_fields(),
                        "operation": "SHADOW_STOPPED",
                        "pid": os.getpid(),
                        "code_commit": git_head(),
                        "recorded_utc": utc_now(),
                    },
                )
                self.write_heartbeat(
                    state="STOPPED",
                    last_boundary_ms=max(
                        (
                            int(row["boundary_ms"])
                            for row in self._journal
                        ),
                        default=None,
                    ),
                )
                if self.stop_request_path.is_file():
                    self.stop_request_path.unlink()
        return processed


class ShadowWriterLock:
    """Kernel-released single-writer lock with durable owner metadata."""

    def __init__(self, path: Path, metadata: dict):
        self.path = Path(path)
        self.metadata = metadata
        self.handle = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = self.path.open("a+b")
        self.handle.seek(0, os.SEEK_END)
        if self.handle.tell() == 0:
            self.handle.write(b"\0")
            self.handle.flush()
        self.handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(
                    self.handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB
                )
        except OSError as exc:
            self.handle.close()
            self.handle = None
            raise B27ShadowError(
                f"shadow writer lock is already held: {self.path}"
            ) from exc
        self.handle.seek(0)
        self.handle.truncate()
        self.handle.write(canonical_json_bytes(self.metadata))
        self.handle.flush()
        os.fsync(self.handle.fileno())
        return self

    def __exit__(self, exc_type, exc, traceback):
        if self.handle is None:
            return
        self.handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(self.handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.handle.fileno(), fcntl.LOCK_UN)
        finally:
            self.handle.close()
            self.handle = None


def request_stop(shadow_root: Path, pid: int) -> dict:
    epoch = load_epoch(shadow_root)
    payload = {
        "schema": STOP_REQUEST_SCHEMA,
        "campaign_id": epoch["campaign_id"],
        "epoch_sha256": epoch["_sha256"],
        "pid": int(pid),
        "requested_utc": utc_now(),
    }
    atomic_write_json(Path(shadow_root) / STOP_REQUEST_NAME, payload)
    return payload


def integrity_report(runner: ShadowRunner) -> dict:
    try:
        runner._reload_authority()
        if runner.final_decision_path.is_file():
            terminal = read_json_strict(
                runner.final_decision_path, schema=FINAL_DECISION_SCHEMA
            )
            if terminal.get("campaign_id") != runner.epoch["campaign_id"]:
                raise B27ShadowError(
                    f"{runner.final_decision_path}: campaign ID mismatch"
                )
            if terminal.get("epoch_sha256") != runner.epoch["_sha256"]:
                raise B27ShadowError(
                    f"{runner.final_decision_path}: epoch hash mismatch"
                )
            if (
                terminal.get("frozen_candidates_sha256")
                != runner.frozen["_sha256"]
            ):
                raise B27ShadowError(
                    f"{runner.final_decision_path}: frozen hash mismatch"
                )
            if (
                terminal.get("code_commit")
                != runner.epoch["repaired_code_commit"]
            ):
                raise B27ShadowError(
                    f"{runner.final_decision_path}: code commit mismatch"
                )
        return {
            "state": "PASS",
            "errors": [],
            "journal_rows": len(runner._journal),
            "snapshot_rows": len(runner._snapshots),
            "ledger_rows": len(runner._ledger),
        }
    except B27ShadowError as exc:
        return {"state": "FAIL", "errors": [str(exc)]}


def _isclose(left: object, right: object) -> bool:
    try:
        return math.isclose(
            float(left), float(right), rel_tol=1e-10, abs_tol=1e-9
        )
    except (TypeError, ValueError):
        return False


def reconcile(
    runner: ShadowRunner,
    *,
    cutoff_boundary_ms: int | None = None,
    observed_through_ms: int | None = None,
) -> dict:
    """Recompute every economic field and reconcile journal to current ledger."""

    runner._reload_authority()
    journal = [
        row
        for row in runner._journal
        if cutoff_boundary_ms is None
        or int(row["boundary_ms"]) <= cutoff_boundary_ms
    ]
    decisions = {str(row["decision_id"]): row for row in journal}
    actionable = {
        identity: row
        for identity, row in decisions.items()
        if row["action"] in {"LONG", "SHORT"}
    }
    ledger_rows = [
        row
        for row in runner._ledger
        if str(row["decision_id"]) in decisions
    ]
    current = ledger_current(ledger_rows)
    snapshots = runner.snapshots()
    errors: list[str] = []

    all_journal_ids = {str(row["decision_id"]) for row in runner._journal}
    for row in runner._ledger:
        if str(row["decision_id"]) not in all_journal_ids:
            errors.append(
                f"{runner.ledger_path}:{row['_authority_line']}: unknown ledger decision ID"
            )
    for identity, row in current.items():
        decision = decisions.get(identity)
        if decision is not None and decision["action"] == "FLAT":
            errors.append(
                f"{runner.ledger_path}:{row['_authority_line']}: ledger state for FLAT decision"
            )

    counts = {
        "actionable": len(actionable),
        "settled": 0,
        "pending": 0,
        "terminal_invalid": 0,
    }
    aggregate_observed: dict[str, dict[str, float]] = {}
    aggregate_recomputed: dict[str, dict[str, float]] = {}
    horizon_ms = int(runner.frozen["event"]["primary_horizon_seconds"]) * 1000
    publication_delay_ms = int(runner.frozen["event"]["publication_delay_ms"])
    for identity, decision in actionable.items():
        state = current.get(identity)
        if state is None:
            counts["pending"] += 1
            continue
        for field in ("candidate_id", "symbol", "action", "boundary_ms"):
            if str(state.get(field)) != str(decision.get(field)):
                errors.append(
                    f"{runner.ledger_path}:{state['_authority_line']}: "
                    f"{field} differs from journal"
                )
        if state["state"] in {"PENDING_EXIT", "RETRYABLE_MISSING_EXIT"}:
            counts["pending"] += 1
            continue
        if state["state"] == "TERMINAL_INVALID_DATA":
            counts["terminal_invalid"] += 1
            continue
        counts["settled"] += 1
        due_ms = int(decision["boundary_ms"]) + horizon_ms
        snapshot = snapshots.get((str(decision["symbol"]), due_ms))
        if snapshot is None:
            errors.append(
                f"{runner.ledger_path}:{state['_authority_line']}: SETTLED without exact exit snapshot"
            )
            continue
        expected = runner._settlement_values(decision, snapshot)
        entry_ms = int(state.get("entry_exchange_ms", -1))
        exit_ms = int(state.get("exit_exchange_ms", -1))
        earliest_entry = int(decision["boundary_ms"]) + publication_delay_ms
        earliest_exit = due_ms + publication_delay_ms
        if not earliest_entry <= entry_ms <= earliest_entry + ENTRY_LOOKUP_WINDOW_MS:
            errors.append(
                f"{runner.ledger_path}:{state['_authority_line']}: noncausal entry timestamp"
            )
        if not earliest_exit <= exit_ms <= earliest_exit + ENTRY_LOOKUP_WINDOW_MS:
            errors.append(
                f"{runner.ledger_path}:{state['_authority_line']}: noncausal exit timestamp"
            )
        numeric_fields = (
            "entry_mid",
            "exit_mid",
            "notional_usdt",
            "gross_usdt",
            "fees_usdt",
            "spread_usdt",
            "slippage_usdt",
            "impact_usdt",
            "funding_usdt",
            "cost_usdt",
            "net_usdt",
        )
        for field in numeric_fields:
            if not _isclose(state.get(field), expected[field]):
                errors.append(
                    f"{runner.ledger_path}:{state['_authority_line']}: "
                    f"{field} mismatch observed={state.get(field)!r} "
                    f"recomputed={expected[field]!r}"
                )
        candidate = str(decision["candidate_id"])
        observed = aggregate_observed.setdefault(
            candidate, {"gross_usdt": 0.0, "cost_usdt": 0.0, "net_usdt": 0.0}
        )
        recomputed = aggregate_recomputed.setdefault(
            candidate, {"gross_usdt": 0.0, "cost_usdt": 0.0, "net_usdt": 0.0}
        )
        for field in observed:
            observed[field] += float(state[field])
            recomputed[field] += float(expected[field])
    for candidate, observed in aggregate_observed.items():
        for field, value in observed.items():
            if not _isclose(value, aggregate_recomputed[candidate][field]):
                errors.append(
                    f"aggregate {candidate} {field} mismatch "
                    f"{value} != {aggregate_recomputed[candidate][field]}"
                )
    if errors or counts["terminal_invalid"]:
        state = "FAIL"
    elif counts["pending"]:
        state = "PENDING"
    else:
        state = "PASS"
    return {
        "schema": "b27-2r-reconciliation-v1",
        "state": state,
        "cutoff_boundary_ms": cutoff_boundary_ms,
        "observed_through_ms": observed_through_ms,
        "counts": counts,
        "aggregate_observed": aggregate_observed,
        "aggregate_recomputed": aggregate_recomputed,
        "errors": errors,
    }


def _operational_run(boundaries: list[int]) -> float:
    if len(boundaries) < 2:
        return 0.0
    current_start = boundaries[0]
    previous = boundaries[0]
    for boundary in boundaries[1:]:
        if boundary - previous > QUARTER_MS + OPERATIONAL_GAP_TOLERANCE_MS:
            current_start = boundary
        previous = boundary
    return (previous - current_start) / 3_600_000.0


def sample_progress(
    runner: ShadowRunner, *, cutoff_boundary_ms: int | None = None
) -> dict:
    runner._reload_authority()
    journal = [
        row
        for row in runner._journal
        if cutoff_boundary_ms is None
        or int(row["boundary_ms"]) <= cutoff_boundary_ms
    ]
    minimum = runner.frozen["minimum_prospective_sample"]
    by_event: dict[tuple[str, int], list[dict]] = {}
    for row in journal:
        key = (str(row["symbol"]), int(row["boundary_ms"]))
        by_event.setdefault(key, []).append(row)
    valid_events = {
        key
        for key, rows in by_event.items()
        if any(bool(row["event_valid"]) for row in rows)
    }
    all_boundaries = sorted({int(row["boundary_ms"]) for row in journal})
    eligible_boundaries: list[int] = []
    for boundary in all_boundaries:
        complete = True
        for symbol in runner.symbols:
            rows = by_event.get((symbol, boundary), [])
            candidates = {str(row["candidate_id"]) for row in rows}
            if (
                candidates != set(runner.candidates)
                or not rows
                or not all(bool(row["event_valid"]) for row in rows)
            ):
                complete = False
                break
        if complete:
            eligible_boundaries.append(boundary)
    current_hours = _operational_run(eligible_boundaries)
    total_span = (
        (all_boundaries[-1] - all_boundaries[0]) / 3_600_000.0
        if len(all_boundaries) > 1
        else 0.0
    )
    current = ledger_current(
        [
            row
            for row in runner._ledger
            if str(row["decision_id"])
            in {str(item["decision_id"]) for item in journal}
        ]
    )
    actionable_rows = [
        row for row in journal if row["action"] in {"LONG", "SHORT"}
    ]
    state_counts = {
        "settled": 0,
        "pending": 0,
        "invalid": 0,
    }
    for row in actionable_rows:
        state = current.get(str(row["decision_id"]))
        if state is None or state["state"] in {
            "PENDING_EXIT",
            "RETRYABLE_MISSING_EXIT",
        }:
            state_counts["pending"] += 1
        elif state["state"] == "TERMINAL_INVALID_DATA":
            state_counts["invalid"] += 1
        elif state["state"] == "SETTLED":
            state_counts["settled"] += 1
    unique_required = int(minimum["valid_quarter_hour_events"])
    hours_required = float(minimum["consecutive_operational_hours"])
    return {
        "journal_decisions": len(journal),
        "unique_valid_market_events": len(valid_events),
        # Compatibility name retained for callers while semantics are repaired.
        "valid_events": len(valid_events),
        "valid_events_required": unique_required,
        "candidate_evaluations": len(
            [row for row in journal if bool(row["event_valid"])]
        ),
        "actionable_decisions": len(actionable_rows),
        "flat_decisions": len(
            [row for row in journal if row["action"] == "FLAT"]
        ),
        "abstentions": len(
            [row for row in journal if not bool(row["event_valid"])]
        ),
        "settled_round_trips": state_counts["settled"],
        "pending_outcomes": state_counts["pending"],
        "invalid_outcomes": state_counts["invalid"],
        "current_consecutive_operational_hours": current_hours,
        "operational_hours": current_hours,
        "operational_hours_required": hours_required,
        "total_observed_span_hours": total_span,
        "boundaries_covered": len(all_boundaries),
        "eligible_boundaries": len(eligible_boundaries),
        "first_boundary_utc": utc_iso(all_boundaries[0])
        if all_boundaries
        else None,
        "last_boundary_utc": utc_iso(all_boundaries[-1])
        if all_boundaries
        else None,
        "latest_boundary_ms": all_boundaries[-1] if all_boundaries else None,
        "complete": (
            current_hours >= hours_required
            and len(valid_events) >= unique_required
        ),
    }


def candidate_metrics(
    runner: ShadowRunner, *, cutoff_boundary_ms: int | None = None
) -> dict:
    runner._reload_authority()
    journal_by_id = {
        str(row["decision_id"]): row
        for row in runner._journal
        if cutoff_boundary_ms is None
        or int(row["boundary_ms"]) <= cutoff_boundary_ms
    }
    current = ledger_current(
        [
            row
            for row in runner._ledger
            if str(row["decision_id"]) in journal_by_id
        ]
    )
    settled = [row for row in current.values() if row["state"] == "SETTLED"]
    result: dict[str, dict] = {}
    for candidate_id in runner.candidates:
        rows = [
            row
            for row in settled
            if row.get("candidate_id") == candidate_id
        ]
        if not rows:
            result[candidate_id] = {
                "trades": 0,
                "net_usdt": 0.0,
                "profit_factor": None,
                "profit_factor_infinite": False,
            }
            continue
        rows.sort(
            key=lambda row: (
                int(row["boundary_ms"]),
                str(row["symbol"]),
                str(row["decision_id"]),
            )
        )
        nets = [float(row["net_usdt"]) for row in rows]
        gains = [value for value in nets if value > 0]
        losses = [-value for value in nets if value < 0]
        equity = peak = drawdown = 0.0
        for value in nets:
            equity += value
            peak = max(peak, equity)
            drawdown = max(drawdown, peak - equity)
        by_symbol: dict[str, float] = {}
        by_day: dict[str, float] = {}
        for row in rows:
            symbol = str(row["symbol"])
            day = str(row["utc_day"])
            by_symbol[symbol] = by_symbol.get(symbol, 0.0) + float(
                row["net_usdt"]
            )
            by_day[day] = by_day.get(day, 0.0) + float(row["net_usdt"])
        net_total = sum(nets)
        best_symbol = max(by_symbol, key=by_symbol.get)
        best_day = max(by_day, key=by_day.get)
        result[candidate_id] = {
            "trades": len(rows),
            "long": len([row for row in rows if row["action"] == "LONG"]),
            "short": len([row for row in rows if row["action"] == "SHORT"]),
            "gross_usdt": sum(float(row["gross_usdt"]) for row in rows),
            "cost_usdt": sum(float(row["cost_usdt"]) for row in rows),
            "funding_usdt": sum(
                float(row.get("funding_usdt", 0.0)) for row in rows
            ),
            "net_usdt": net_total,
            "profit_factor": sum(gains) / sum(losses) if losses else None,
            "profit_factor_infinite": not losses and bool(gains),
            "expectancy_usdt": net_total / len(rows),
            "hit_rate": len(gains) / len(rows),
            "max_drawdown_usdt": drawdown,
            "net_by_symbol": by_symbol,
            "net_by_day": by_day,
            "net_without_best_symbol": net_total - by_symbol[best_symbol],
            "net_without_best_day": net_total - by_day[best_day],
            "symbols": sorted(by_symbol),
            "days": sorted(by_day),
        }
    return result


def decision_cutoff(runner: ShadowRunner) -> int | None:
    progress = sample_progress(runner)
    latest = progress.get("latest_boundary_ms")
    if latest is None:
        return None
    horizon_ms = int(runner.frozen["event"]["primary_horizon_seconds"]) * 1000
    return boundary_floor(
        int(latest) - horizon_ms - MISSING_EXIT_RECOVERY_WINDOW_MS
    )


def promotion_decision(runner: ShadowRunner) -> dict:
    """Read-only frozen promotion evaluation at a fully observable cutoff."""

    gates = runner.frozen["promotion_gates"]
    cutoff = decision_cutoff(runner)
    progress = sample_progress(runner, cutoff_boundary_ms=cutoff)
    metrics = candidate_metrics(runner, cutoff_boundary_ms=cutoff)
    integrity = integrity_report(runner)
    reconciliation = reconcile(
        runner,
        cutoff_boundary_ms=cutoff,
        observed_through_ms=sample_progress(runner).get("latest_boundary_ms"),
    )
    evaluations: dict[str, dict] = {}
    for candidate_id, values in metrics.items():
        if not values.get("trades"):
            evaluations[candidate_id] = {
                "eligible": False,
                "reason": "no closed trades",
                "checks": {
                    "integrity_pass": integrity["state"] == "PASS",
                    "reconciliation_pass": reconciliation["state"] == "PASS",
                },
            }
            continue
        checks = {
            "net_positive": values["net_usdt"] > 0.0,
            "profit_factor_above_floor": bool(
                values.get("profit_factor_infinite")
            )
            or (
                values["profit_factor"] is not None
                and values["profit_factor"]
                > float(gates["profit_factor_minimum"])
            ),
            "minimum_closed_trades": values["trades"]
            >= int(gates["minimum_closed_trades"]),
            "not_one_symbol": len(values["symbols"]) > 1
            and values["net_without_best_symbol"] > 0.0,
            "not_one_day": len(values["days"]) > 1
            and values["net_without_best_day"] > 0.0,
            "integrity_pass": integrity["state"] == "PASS",
            "reconciliation_pass": reconciliation["state"] == "PASS",
            "no_terminal_invalid_outcome": reconciliation["counts"][
                "terminal_invalid"
            ]
            == 0,
        }
        evaluations[candidate_id] = {
            "eligible": all(checks.values()),
            "checks": checks,
        }
    passing = [
        key for key, value in evaluations.items() if value.get("eligible")
    ]
    if not progress["complete"]:
        verdict = "SAMPLE_INCOMPLETE"
    elif integrity["state"] != "PASS" or reconciliation["state"] != "PASS":
        verdict = "PROMOTION_BLOCKED_INTEGRITY"
    elif not passing:
        verdict = "B27_2_ECONOMIC_NO_PASS"
    else:
        verdict = "CANDIDATE_ELIGIBLE_FOR_DEMO"
    selected = (
        max(passing, key=lambda key: metrics[key]["net_usdt"])
        if passing
        else None
    )
    return {
        "schema": "b27-2r-decision-evaluation-v1",
        "evaluated_utc": utc_now(),
        "campaign_id": runner.epoch["campaign_id"],
        "epoch_sha256": runner.epoch["_sha256"],
        "frozen_sha256": runner.frozen["_sha256"],
        "code_commit": runner.epoch["repaired_code_commit"],
        "cutoff_boundary_ms": cutoff,
        "cutoff_boundary_utc": utc_iso(cutoff) if cutoff is not None else None,
        "sample": progress,
        "metrics": metrics,
        "integrity": integrity,
        "reconciliation": reconciliation,
        "evaluations": evaluations,
        "verdict": verdict,
        "selected_candidate": selected,
        "demo_requires": [
            "explicit human authorization after this repaired campaign",
            "isolated margin, one-way mode, one position, lowest practical leverage",
            "hard stop, reduce-only exits, mandatory daily flat",
            "restart recovery, reconciliation, kill switch on stale data",
        ],
    }


def _rows_through(rows: list[dict], cutoff: int | None) -> list[dict]:
    if cutoff is None:
        return []
    return [
        row
        for row in rows
        if int(row.get("boundary_ms", cutoff + 1)) <= cutoff
    ]


def decide_once(runner: ShadowRunner) -> dict:
    """Persist the first terminal result exactly once; otherwise remain read-only."""

    if runner.final_decision_path.is_file():
        existing = read_json_strict(
            runner.final_decision_path, schema=FINAL_DECISION_SCHEMA
        )
        if (
            existing.get("campaign_id") != runner.epoch["campaign_id"]
            or existing.get("epoch_sha256") != runner.epoch["_sha256"]
        ):
            raise B27ShadowError(
                f"{runner.final_decision_path}: terminal decision campaign mismatch"
            )
        if (
            existing.get("frozen_candidates_sha256")
            != runner.frozen["_sha256"]
            or existing.get("code_commit")
            != runner.epoch["repaired_code_commit"]
        ):
            raise B27ShadowError(
                f"{runner.final_decision_path}: terminal decision build/freeze mismatch"
            )
        return existing
    evaluation = promotion_decision(runner)
    if evaluation["verdict"] == "SAMPLE_INCOMPLETE":
        return evaluation
    if evaluation["verdict"] == "PROMOTION_BLOCKED_INTEGRITY":
        return evaluation
    cutoff = evaluation["cutoff_boundary_ms"]
    runner._reload_authority()
    journal_rows = _rows_through(runner._journal, cutoff)
    snapshot_rows = _rows_through(runner._snapshots, cutoff)
    decision_ids = {str(row["decision_id"]) for row in journal_rows}
    ledger_rows = [
        row
        for row in runner._ledger
        if str(row["decision_id"]) in decision_ids
    ]
    terminal = {
        "schema": FINAL_DECISION_SCHEMA,
        "campaign_id": runner.epoch["campaign_id"],
        "epoch_sha256": runner.epoch["_sha256"],
        "frozen_candidates_sha256": runner.frozen["_sha256"],
        "code_commit": runner.epoch["repaired_code_commit"],
        "cutoff_boundary_ms": cutoff,
        "cutoff_boundary_utc": utc_iso(cutoff),
        "sample": evaluation["sample"],
        "sample_counts": {
            "unique_valid_market_events": evaluation["sample"][
                "unique_valid_market_events"
            ],
            "candidate_evaluations": evaluation["sample"][
                "candidate_evaluations"
            ],
            "actionable_decisions": evaluation["sample"][
                "actionable_decisions"
            ],
            "settled_round_trips": evaluation["sample"][
                "settled_round_trips"
            ],
            "pending_outcomes": evaluation["sample"]["pending_outcomes"],
            "invalid_outcomes": evaluation["sample"]["invalid_outcomes"],
        },
        "consecutive_operational_hours": evaluation["sample"][
            "current_consecutive_operational_hours"
        ],
        "journal_hash": {
            **authoritative_hash(journal_rows),
            "through_boundary_ms": cutoff,
        },
        "snapshot_hash": {
            **authoritative_hash(snapshot_rows),
            "through_boundary_ms": cutoff,
        },
        "ledger_hash": {
            **authoritative_hash(ledger_rows),
            "journal_decisions_through_boundary_ms": cutoff,
        },
        "reconciliation": evaluation["reconciliation"],
        "candidate_metrics": evaluation["metrics"],
        "gate_checks": evaluation["evaluations"],
        "verdict": evaluation["verdict"],
        "selected_candidate": evaluation["selected_candidate"],
        "created_utc": utc_now(),
    }
    if not exclusive_write_json(runner.final_decision_path, terminal):
        return read_json_strict(
            runner.final_decision_path, schema=FINAL_DECISION_SCHEMA
        )
    return terminal


def quarantine_shadow(
    shadow_root: Path,
    *,
    reason: str,
    build: str,
    quarantine_parent: Path | None = None,
) -> dict:
    """Move the complete contaminated directory and add a hash inventory."""

    root = Path(shadow_root).resolve()
    if not root.is_dir():
        raise B27ShadowError(f"shadow directory does not exist: {root}")
    if not HEX_40.fullmatch(build):
        raise B27ShadowError("quarantine build must be a full 40-hex commit")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    parent = (
        Path(quarantine_parent).resolve()
        if quarantine_parent is not None
        else root.parent / "b27_shadow_quarantine"
    )
    parent.mkdir(parents=True, exist_ok=True)
    target = parent / f"{stamp}_b27-2-contaminated"
    if target.exists():
        raise B27ShadowError(f"quarantine target already exists: {target}")
    inventory: list[dict] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        rows = None
        if path.suffix == ".jsonl":
            # Row count does not rewrite or normalize the preserved bytes.
            with path.open("rb") as handle:
                rows = sum(1 for _line in handle)
        inventory.append(
            {
                "path": relative,
                "bytes": path.stat().st_size,
                "sha256": file_sha256(path),
                "rows": rows,
            }
        )
    root.rename(target)
    manifest = {
        "schema": "b27-2r-quarantine-manifest-v1",
        "campaign": "B27.2 pre-repair shadow",
        "build": build,
        "reason": reason,
        "original_path": str(root),
        "quarantine_path": str(target),
        "quarantined_utc": utc_now(),
        "records_edited_in_place": False,
        "complete_directory_moved": True,
        "inventory": inventory,
    }
    atomic_write_json(target / "B27_2R_QUARANTINE_MANIFEST.json", manifest)
    manifest["_manifest_sha256"] = file_sha256(
        target / "B27_2R_QUARANTINE_MANIFEST.json"
    )
    return manifest
