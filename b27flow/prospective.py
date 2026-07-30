"""Continuous prospective shadow for the three frozen order-flow candidates.

The runner reads only what the public collector already persisted, decides at every
UTC quarter-hour boundary, and attributes the four-hour outcome when the boundary
sixteen slots later arrives.  Four hours is an exact multiple of the quarter-hour
grid, so the exit reference of one boundary is the entry reference of a later one:
no separate scan, no interpolation, no assumed fill.

Everything it writes is append-only JSONL and keyed by a deterministic decision id,
so a restart re-reads what exists and never double counts.  It transmits nothing:
there is no client, no credential and no order path in this module.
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
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
FROZEN_PATH = REPO_ROOT / "docs/gates/b27/B27_2_FROZEN_CANDIDATES.json"
#: SHA-256 of the frozen candidate file; a silent edit must fail loudly.
FROZEN_SHA256 = "12655b2bdb4da8737f6b4bf2ce66e2586bf34d64db3d7caada6b639bba01a00b"
DEFAULT_COLLECTOR_ROOT = Path.home().joinpath("TradingData", "crypto-futures-quant-lab-data", "track_b", "b26_shadow")
DEFAULT_SHADOW_ROOT = Path.home().joinpath("TradingData", "crypto-futures-quant-lab-data", "track_b", "b27_shadow")
JOURNAL_NAME = "b27-2-decisions.jsonl"
SNAPSHOT_NAME = "b27-2-snapshots.jsonl"
LEDGER_NAME = "b27-2-ledger.jsonl"
HEARTBEAT_NAME = "b27-2-heartbeat.json"
QUARTER = 900
BPS = 1e-4
VOLATILITY_WINDOW_SECONDS = 1800
SEGMENT_STAMP = re.compile(r"microstructure-(\d{8}T\d{6}Z)")
#: Byte prefilters: the durable rows are json.dumps with default separators.
BOOK_MARK = b'"e": "bookTicker"'
DEPTH_MARK = b'"e": "depthUpdate"'
TRADE_MARK = b'"e": "aggTrade"'
PREMIUM_MARK = b'"e": "premiumIndexRest"'
TS_KEY = b'"exchange_time_ms": '


class B27ShadowError(RuntimeError):
    """The shadow cannot run without violating its own contract."""


def load_frozen(path: Path | None = None) -> dict:
    target = Path(path) if path is not None else FROZEN_PATH
    raw = target.read_bytes()
    payload = json.loads(raw.decode("utf-8"))
    digest = hashlib.sha256(raw).hexdigest()
    payload["_sha256"] = digest
    if not payload.get("candidates"):
        raise B27ShadowError("frozen candidate file declares no candidates")
    if path is None and digest != FROZEN_SHA256:
        raise B27ShadowError(
            f"frozen candidate digest {digest} does not match the pinned "
            f"{FROZEN_SHA256}: the prospective window forbids retuning"
        )
    return payload


def append_durable(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(row, sort_keys=True, separators=(",", ":"), default=float) + "\n"
    with path.open("a", encoding="utf-8") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())


def read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    rows: list[dict] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return rows


def boundary_floor(moment_ms: int) -> int:
    return moment_ms // (QUARTER * 1000) * (QUARTER * 1000)


def utc_iso(moment_ms: int) -> str:
    return datetime.fromtimestamp(moment_ms / 1000.0, tz=timezone.utc).isoformat()


def utc_day(moment_ms: int) -> str:
    return datetime.fromtimestamp(moment_ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d")


def horizon_fits_in_day(boundary_ms: int, horizon_seconds: int, forced_flat_second: int) -> bool:
    moment = datetime.fromtimestamp(boundary_ms / 1000.0, tz=timezone.utc)
    second_of_day = moment.hour * 3600 + moment.minute * 60 + moment.second
    return second_of_day + horizon_seconds <= forced_flat_second


def segments_covering(root: Path, start_ms: int, end_ms: int) -> list[Path]:
    """Segments whose receive-time bucket can hold rows in the window."""
    candidates: list[tuple[str, Path]] = []
    segment_root = root / "segments"
    if not segment_root.is_dir():
        return []
    for path in list(segment_root.glob("*.jsonl.gz")) + list(segment_root.glob("*.partial")):
        match = SEGMENT_STAMP.search(path.name)
        if not match:
            continue
        stamp = datetime.strptime(match.group(1), "%Y%m%dT%H%M%SZ").replace(
            tzinfo=timezone.utc
        )
        bucket_start_ms = int(stamp.timestamp() * 1000)
        bucket_end_ms = bucket_start_ms + 3_600_000
        if bucket_end_ms < start_ms - 60_000 or bucket_start_ms > end_ms + 60_000:
            continue
        candidates.append((path.name, path))
    return [path for _name, path in sorted(candidates)]


@dataclass
class WindowData:
    """Everything one boundary needs, per symbol, from the durable record."""

    quotes: dict[str, dict[int, tuple[float, float]]] = field(default_factory=dict)
    depth: dict[str, dict[int, tuple[float, float]]] = field(default_factory=dict)
    trades: dict[str, list[tuple[int, float, float, bool]]] = field(default_factory=dict)
    premium: dict[str, tuple[int, float, int]] = field(default_factory=dict)
    rows_scanned: int = 0
    segments: list[str] = field(default_factory=list)


def scan_window(
    root: Path, symbols: tuple[str, ...], start_ms: int, end_ms: int
) -> WindowData:
    """One pass over the covering segments; exchange clock only."""
    data = WindowData()
    symbol_keys = {symbol: b'"symbol": "' + symbol.encode() + b'"' for symbol in symbols}
    for symbol in symbols:
        data.quotes[symbol] = {}
        data.depth[symbol] = {}
        data.trades[symbol] = []
    for path in segments_covering(root, start_ms, end_ms):
        data.segments.append(path.name)
        try:
            handle = gzip.open(path, "rb")
        except OSError:
            continue
        try:
            for raw in handle:
                data.rows_scanned += 1
                is_book = BOOK_MARK in raw
                is_depth = is_trade = is_premium = False
                if not is_book:
                    is_depth = DEPTH_MARK in raw
                    if not is_depth:
                        is_trade = TRADE_MARK in raw
                        if not is_trade:
                            is_premium = PREMIUM_MARK in raw
                if not (is_book or is_depth or is_trade or is_premium):
                    continue
                position = raw.find(TS_KEY)
                if position < 0:
                    continue
                comma = raw.find(b",", position)
                try:
                    exchange_ms = int(raw[position + len(TS_KEY) : comma])
                except ValueError:
                    continue
                if exchange_ms < start_ms or exchange_ms > end_ms:
                    continue
                symbol = None
                for candidate, needle in symbol_keys.items():
                    if needle in raw:
                        symbol = candidate
                        break
                if symbol is None:
                    continue
                second = exchange_ms // 1000
                if is_book and second in data.quotes[symbol]:
                    continue
                try:
                    row = json.loads(raw)
                except json.JSONDecodeError:
                    continue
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
                    data.quotes[symbol][second] = (mid, (ask - bid) / mid)
                elif is_depth:
                    bids = payload.get("b") or []
                    asks = payload.get("a") or []
                    try:
                        bid_notional = sum(float(l[0]) * float(l[1]) for l in bids[:20])
                        ask_notional = sum(float(l[0]) * float(l[1]) for l in asks[:20])
                    except (TypeError, ValueError, IndexError):
                        continue
                    if bid_notional > 0 and ask_notional > 0:
                        data.depth[symbol][second] = (bid_notional, ask_notional)
                elif is_trade:
                    try:
                        price = float(payload["p"])
                        quantity = float(payload["q"])
                    except (KeyError, TypeError, ValueError):
                        continue
                    data.trades[symbol].append(
                        (exchange_ms, price, quantity, bool(payload.get("m")))
                    )
                else:
                    try:
                        rate = float(payload["lastFundingRate"])
                        next_funding = int(payload["nextFundingTime"])
                    except (KeyError, TypeError, ValueError):
                        continue
                    previous = data.premium.get(symbol)
                    if previous is None or exchange_ms > previous[0]:
                        data.premium[symbol] = (exchange_ms, rate, next_funding)
        finally:
            handle.close()
    return data


def latest_at(series: dict[int, tuple[float, float]], second: int, max_age: int):
    for candidate in range(second, second - max_age - 1, -1):
        value = series.get(candidate)
        if value is not None:
            return value, candidate
    return None, None


def first_at(series: dict[int, tuple[float, float]], second: int, max_age: int):
    for candidate in range(second, second + max_age + 1):
        value = series.get(candidate)
        if value is not None:
            return value, candidate
    return None, None


def realized_volatility(quotes: dict[int, tuple[float, float]], boundary_second: int) -> float | None:
    mids: list[float] = []
    for minute in range(30, 0, -1):
        value, _ = latest_at(quotes, boundary_second - minute * 60, 120)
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
    variance = sum((value - mean) ** 2 for value in returns) / (len(returns) - 1)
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
    entry_mid: float
    entry_spread: float
    entry_exchange_ms: int


def build_features(
    symbol: str, boundary_ms: int, data: WindowData, frozen: dict
) -> tuple[Features | None, str | None, dict]:
    """Causal features at the boundary, or an abstention reason."""
    rules = frozen["eligibility"]
    event = frozen["event"]
    second = boundary_ms // 1000
    quality: dict[str, object] = {}
    quote, quote_second = latest_at(
        data.quotes[symbol], second, int(rules["max_book_staleness_seconds"])
    )
    if quote is None:
        return None, "STALE_OR_MISSING_BOOK", quality
    quality["book_age_s"] = second - (quote_second or second)
    depth_value, depth_second = latest_at(
        data.depth[symbol], second, int(rules["max_depth_staleness_seconds"])
    )
    if depth_value is None:
        return None, "STALE_OR_MISSING_DEPTH", quality
    quality["depth_age_s"] = second - (depth_second or second)
    if quote[1] > float(rules["max_relative_spread"]):
        quality["relative_spread"] = quote[1]
        return None, "SPREAD_TOO_WIDE", quality

    window_start_ms = boundary_ms - int(event["observation_window_seconds"]) * 1000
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

    volatility = realized_volatility(data.quotes[symbol], second)
    if volatility is None or volatility <= 0.0:
        return None, "VOLATILITY_UNAVAILABLE", quality

    entry_delay_s = int(event["publication_delay_ms"]) // 1000
    entry, entry_second = first_at(data.quotes[symbol], second + max(1, entry_delay_s), 30)
    if entry is None:
        return None, "NO_ENTRY_REFERENCE", quality

    signed = buy - sell
    capacity = depth_value[1] if signed >= 0 else depth_value[0]
    return (
        Features(
            imbalance=(buy - sell) / (buy + sell),
            signed_notional=signed,
            depth_imbalance=(depth_value[0] - depth_value[1]) / (depth_value[0] + depth_value[1]),
            pressure_to_capacity=(signed / capacity) if capacity > 0 else 0.0,
            relative_spread=quote[1],
            volatility=volatility,
            mid=quote[0],
            trades=count,
            entry_mid=entry[0],
            entry_spread=entry[1],
            entry_exchange_ms=(entry_second or second) * 1000,
        ),
        None,
        quality,
    )


def snapshot_for(
    symbol: str, boundary_ms: int, data: WindowData, frozen: dict
) -> dict | None:
    """The execution reference at a boundary, independent of decision eligibility.

    An outcome must be attributable whenever the market data exists.  Tying the
    snapshot to the full feature gate would silently drop exits because of an
    unrelated condition, such as a flat volatility window.
    """
    rules = frozen["eligibility"]
    event = frozen["event"]
    second = boundary_ms // 1000
    quote, _quote_second = latest_at(
        data.quotes[symbol], second, int(rules["max_book_staleness_seconds"])
    )
    if quote is None:
        return None
    entry_delay_s = max(1, int(event["publication_delay_ms"]) // 1000)
    entry, entry_second = first_at(data.quotes[symbol], second + entry_delay_s, 30)
    if entry is None:
        return None
    return {
        "symbol": symbol,
        "boundary_ms": boundary_ms,
        "boundary_utc": utc_iso(boundary_ms),
        "mid": quote[0],
        "relative_spread": quote[1],
        "entry_mid": entry[0],
        "entry_spread": entry[1],
        "entry_exchange_ms": (entry_second or second) * 1000,
    }


def candidate_score(candidate_id: str, features: Features) -> float:
    """Frozen formulas.  No fitted parameter, no sign flip, no rescaling."""
    if candidate_id == "V1":
        return features.imbalance
    if candidate_id == "V2":
        return features.pressure_to_capacity
    if candidate_id == "V3":
        return features.imbalance * (
            features.volatility / (features.volatility + features.relative_spread)
        )
    raise B27ShadowError(f"unknown candidate: {candidate_id}")


def decision_id(candidate_id: str, symbol: str, boundary_ms: int) -> str:
    material = f"{candidate_id}|{symbol}|{boundary_ms}"
    return hashlib.blake2b(material.encode("utf-8"), digest_size=12).hexdigest()


@dataclass
class ShadowRunner:
    collector_root: Path = DEFAULT_COLLECTOR_ROOT
    shadow_root: Path = DEFAULT_SHADOW_ROOT
    frozen: dict = field(default_factory=load_frozen)

    def __post_init__(self) -> None:
        self.collector_root = Path(self.collector_root)
        self.shadow_root = Path(self.shadow_root)
        self.shadow_root.mkdir(parents=True, exist_ok=True)
        self.symbols = tuple(self.frozen["universe"])
        self.candidates = tuple(item["candidate_id"] for item in self.frozen["candidates"])
        self.thresholds = {
            item["candidate_id"]: float(item["threshold"])
            for item in self.frozen["candidates"]
        }
        self._journaled = {
            str(row.get("decision_id")) for row in read_jsonl(self.journal_path)
        }
        self._settled = {
            str(row.get("decision_id")) for row in read_jsonl(self.ledger_path)
        }
        self._snapshotted = {
            (str(row.get("symbol")), int(row.get("boundary_ms", -1)))
            for row in read_jsonl(self.snapshot_path)
        }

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

    def snapshots(self) -> dict[tuple[str, int], dict]:
        return {
            (str(row["symbol"]), int(row["boundary_ms"])): row
            for row in read_jsonl(self.snapshot_path)
        }

    def run_boundary(self, boundary_ms: int) -> dict:
        """Decide for one boundary and settle the one four hours older."""
        event = self.frozen["event"]
        horizon_ms = int(event["primary_horizon_seconds"]) * 1000
        start_ms = boundary_ms - (VOLATILITY_WINDOW_SECONDS + 120) * 1000
        end_ms = boundary_ms + 60_000
        data = scan_window(self.collector_root, self.symbols, start_ms, end_ms)
        decided = 0
        abstained = 0
        for symbol in self.symbols:
            features, reason, quality = build_features(
                symbol, boundary_ms, data, self.frozen
            )
            snapshot = snapshot_for(symbol, boundary_ms, data, self.frozen)
            if snapshot is not None and (symbol, boundary_ms) not in self._snapshotted:
                append_durable(self.snapshot_path, snapshot)
                self._snapshotted.add((symbol, boundary_ms))
            if not horizon_fits_in_day(
                boundary_ms,
                int(event["primary_horizon_seconds"]),
                int(event["forced_flat_second_of_day"]),
            ):
                reason = reason or "HORIZON_CROSSES_DAY_BOUNDARY"
                features = None
            for candidate_id in self.candidates:
                identity = decision_id(candidate_id, symbol, boundary_ms)
                if identity in self._journaled:
                    continue
                threshold = self.thresholds[candidate_id]
                if features is None:
                    row = {
                        "schema": "b27-2-decision-v1",
                        "decision_id": identity,
                        "candidate_id": candidate_id,
                        "symbol": symbol,
                        "boundary_ms": boundary_ms,
                        "boundary_utc": utc_iso(boundary_ms),
                        "decision_utc": utc_iso(boundary_ms + int(event["publication_delay_ms"])),
                        "action": "FLAT",
                        "score": None,
                        "threshold": threshold,
                        "abstention_reason": reason,
                        "features": {},
                        "data_quality": quality,
                        "frozen_sha256": self.frozen["_sha256"],
                        "orders_transmitted": 0,
                        "authenticated_calls": 0,
                    }
                    abstained += 1
                else:
                    score = candidate_score(candidate_id, features)
                    if score >= threshold:
                        action = "LONG"
                    elif score <= -threshold:
                        action = "SHORT"
                    else:
                        action = "FLAT"
                    if action == "FLAT":
                        abstained += 1
                    else:
                        decided += 1
                    row = {
                        "schema": "b27-2-decision-v1",
                        "decision_id": identity,
                        "candidate_id": candidate_id,
                        "symbol": symbol,
                        "boundary_ms": boundary_ms,
                        "boundary_utc": utc_iso(boundary_ms),
                        "decision_utc": utc_iso(boundary_ms + int(event["publication_delay_ms"])),
                        "action": action,
                        "score": score,
                        "threshold": threshold,
                        "abstention_reason": None if action != "FLAT" else "SCORE_BELOW_THRESHOLD",
                        "features": {
                            "imbalance": features.imbalance,
                            "signed_notional": features.signed_notional,
                            "depth_imbalance": features.depth_imbalance,
                            "pressure_to_capacity": features.pressure_to_capacity,
                            "relative_spread": features.relative_spread,
                            "volatility": features.volatility,
                            "trades_in_window": features.trades,
                        },
                        "entry_reference": {
                            "mid": features.entry_mid,
                            "relative_spread": features.entry_spread,
                            "exchange_time_ms": features.entry_exchange_ms,
                        },
                        "exit_reference_due_ms": boundary_ms + horizon_ms,
                        "funding_state": (
                            {
                                "last_funding_rate": data.premium[symbol][1],
                                "next_funding_time_ms": data.premium[symbol][2],
                            }
                            if symbol in data.premium
                            else None
                        ),
                        "data_quality": quality,
                        "frozen_sha256": self.frozen["_sha256"],
                        "orders_transmitted": 0,
                        "authenticated_calls": 0,
                    }
                append_durable(self.journal_path, row)
                self._journaled.add(identity)
        settled = self.settle_due(boundary_ms)
        heartbeat = {
            "schema": "b27-2-heartbeat-v1",
            "recorded_utc": datetime.now(timezone.utc).isoformat(),
            "last_boundary_ms": boundary_ms,
            "last_boundary_utc": utc_iso(boundary_ms),
            "rows_scanned": data.rows_scanned,
            "segments_read": data.segments[-3:],
            "actionable_decisions": decided,
            "abstentions": abstained,
            "settled_round_trips": settled,
            "frozen_sha256": self.frozen["_sha256"],
            "orders_transmitted": 0,
            "authenticated_calls": 0,
        }
        self.heartbeat_path.write_text(
            json.dumps(heartbeat, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        return heartbeat

    def settle_due(self, now_boundary_ms: int) -> int:
        """Attribute outcomes whose four-hour horizon closed at this boundary."""
        horizon_ms = int(self.frozen["event"]["primary_horizon_seconds"]) * 1000
        entry_boundary_ms = now_boundary_ms - horizon_ms
        snapshots = self.snapshots()
        costs = self.frozen["execution_and_costs"]
        notional = float(costs["notional_per_decision_usdt"])
        settled = 0
        for row in read_jsonl(self.journal_path):
            if int(row.get("boundary_ms", -1)) != entry_boundary_ms:
                continue
            if row.get("action") not in ("LONG", "SHORT"):
                continue
            identity = str(row["decision_id"])
            if identity in self._settled:
                continue
            symbol = str(row["symbol"])
            exit_snapshot = snapshots.get((symbol, now_boundary_ms))
            if exit_snapshot is None:
                append_durable(
                    self.ledger_path,
                    {
                        "schema": "b27-2-ledger-v1",
                        "decision_id": identity,
                        "candidate_id": row["candidate_id"],
                        "symbol": symbol,
                        "state": "UNSETTLED_MISSING_EXIT_REFERENCE",
                        "boundary_ms": entry_boundary_ms,
                        "orders_transmitted": 0,
                    },
                )
                self._settled.add(identity)
                continue
            entry = row["entry_reference"]
            entry_mid = float(entry["mid"])
            exit_mid = float(exit_snapshot["entry_mid"])
            direction = 1.0 if row["action"] == "LONG" else -1.0
            gross = direction * (exit_mid / entry_mid - 1.0) * notional
            fees = 2.0 * notional * float(costs["taker_fee_fraction_per_side"])
            half_spread = notional * (
                float(entry["relative_spread"]) + float(exit_snapshot["entry_spread"])
            ) / 2.0
            slippage = 2.0 * notional * float(costs["slippage_bps_per_side"]) * BPS
            impact = 2.0 * notional * float(costs["impact_bps_per_side"]) * BPS
            funding = 0.0
            state = row.get("funding_state")
            if state and state.get("next_funding_time_ms") is not None:
                next_funding = int(state["next_funding_time_ms"])
                if entry_boundary_ms <= next_funding <= now_boundary_ms:
                    funding = direction * float(state["last_funding_rate"]) * notional
            total_cost = fees + half_spread + slippage + impact + funding
            append_durable(
                self.ledger_path,
                {
                    "schema": "b27-2-ledger-v1",
                    "decision_id": identity,
                    "candidate_id": row["candidate_id"],
                    "symbol": symbol,
                    "utc_day": utc_day(entry_boundary_ms),
                    "state": "SETTLED",
                    "action": row["action"],
                    "boundary_ms": entry_boundary_ms,
                    "entry_exchange_ms": entry["exchange_time_ms"],
                    "exit_exchange_ms": exit_snapshot["entry_exchange_ms"],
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
                    "orders_transmitted": 0,
                    "authenticated_calls": 0,
                },
            )
            self._settled.add(identity)
            settled += 1
        return settled

    def backfill(self, lookback_hours: int = 8) -> int:
        """Decide any boundary already in the record that has no journal entry."""
        now_ms = int(time.time() * 1000)
        newest = boundary_floor(now_ms)
        oldest = newest - lookback_hours * 3_600_000
        journaled = {
            (str(row["candidate_id"]), str(row["symbol"]), int(row["boundary_ms"]))
            for row in read_jsonl(self.journal_path)
        }
        processed = 0
        boundary = oldest
        while boundary <= newest - QUARTER * 1000:
            missing = any(
                (candidate, symbol, boundary) not in journaled
                for candidate in self.candidates
                for symbol in self.symbols
            )
            if missing:
                self.run_boundary(boundary)
                processed += 1
            boundary += QUARTER * 1000
        return processed

    def serve(self, *, max_boundaries: int | None = None, sleep_fn=time.sleep) -> int:
        """Loop forever: settle, decide, sleep to the next boundary."""
        processed = 0
        while max_boundaries is None or processed < max_boundaries:
            settle = int(self.frozen["event"]["settle_seconds"])
            now_ms = int(time.time() * 1000)
            next_boundary = boundary_floor(now_ms) + QUARTER * 1000
            target = next_boundary / 1000.0 + settle
            delay = max(0.0, target - time.time())
            sleep_fn(delay)
            self.run_boundary(next_boundary)
            processed += 1
        return processed


def sample_progress(runner: ShadowRunner) -> dict:
    """How far the prospective sample is from the frozen minimum."""
    journal = read_jsonl(runner.journal_path)
    ledger = read_jsonl(runner.ledger_path)
    minimum = runner.frozen["minimum_prospective_sample"]
    valid = [row for row in journal if row.get("features")]
    boundaries = sorted({int(row["boundary_ms"]) for row in journal})
    hours = (
        (boundaries[-1] - boundaries[0]) / 3_600_000.0 if len(boundaries) > 1 else 0.0
    )
    settled = [row for row in ledger if row.get("state") == "SETTLED"]
    return {
        "decisions": len(journal),
        "valid_events": len(valid),
        "valid_events_required": int(minimum["valid_quarter_hour_events"]),
        "operational_hours": hours,
        "operational_hours_required": int(minimum["consecutive_operational_hours"]),
        "boundaries_covered": len(boundaries),
        "first_boundary_utc": utc_iso(boundaries[0]) if boundaries else None,
        "last_boundary_utc": utc_iso(boundaries[-1]) if boundaries else None,
        "settled_round_trips": len(settled),
        "complete": (
            hours >= float(minimum["consecutive_operational_hours"])
            and len(valid) >= int(minimum["valid_quarter_hour_events"])
        ),
    }


def candidate_metrics(runner: ShadowRunner) -> dict:
    """Per-candidate economics from the settled ledger only."""
    ledger = [
        row for row in read_jsonl(runner.ledger_path) if row.get("state") == "SETTLED"
    ]
    result: dict[str, dict] = {}
    for candidate_id in runner.candidates:
        rows = [row for row in ledger if row.get("candidate_id") == candidate_id]
        if not rows:
            result[candidate_id] = {"trades": 0}
            continue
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
            by_symbol[row["symbol"]] = by_symbol.get(row["symbol"], 0.0) + float(row["net_usdt"])
            by_day[str(row.get("utc_day"))] = by_day.get(str(row.get("utc_day")), 0.0) + float(row["net_usdt"])
        net_total = sum(nets)
        best_symbol = max(by_symbol, key=lambda key: by_symbol[key])
        best_day = max(by_day, key=lambda key: by_day[key])
        result[candidate_id] = {
            "trades": len(rows),
            "long": len([row for row in rows if row["action"] == "LONG"]),
            "short": len([row for row in rows if row["action"] == "SHORT"]),
            "gross_usdt": sum(float(row["gross_usdt"]) for row in rows),
            "cost_usdt": sum(float(row["cost_usdt"]) for row in rows),
            "funding_usdt": sum(float(row.get("funding_usdt", 0.0)) for row in rows),
            "net_usdt": net_total,
            "profit_factor": (sum(gains) / sum(losses)) if losses else math.inf,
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


def promotion_decision(runner: ShadowRunner) -> dict:
    """The frozen promotion gates; at most one candidate may pass."""
    gates = runner.frozen["promotion_gates"]
    progress = sample_progress(runner)
    metrics = candidate_metrics(runner)
    evaluations: dict[str, dict] = {}
    for candidate_id, values in metrics.items():
        if not values.get("trades"):
            evaluations[candidate_id] = {"eligible": False, "reason": "no closed trades"}
            continue
        checks = {
            "net_positive": values["net_usdt"] > 0.0,
            "profit_factor_above_floor": values["profit_factor"] > float(gates["profit_factor_minimum"]),
            "minimum_closed_trades": values["trades"] >= int(gates["minimum_closed_trades"]),
            "not_one_symbol": len(values["symbols"]) > 1 and values["net_without_best_symbol"] > 0.0,
            "not_one_day": len(values["days"]) > 1 and values["net_without_best_day"] > 0.0,
        }
        evaluations[candidate_id] = {"eligible": all(checks.values()), "checks": checks}
    passing = [key for key, value in evaluations.items() if value.get("eligible")]
    if not progress["complete"]:
        verdict = "SAMPLE_INCOMPLETE"
    elif not passing:
        verdict = "B27_2_ECONOMIC_NO_PASS"
    else:
        verdict = "CANDIDATE_ELIGIBLE_FOR_DEMO"
    selected = None
    if passing:
        selected = max(passing, key=lambda key: metrics[key]["net_usdt"])
    return {
        "schema": "b27-2-decision-gate-v1",
        "evaluated_utc": datetime.now(timezone.utc).isoformat(),
        "frozen_sha256": runner.frozen["_sha256"],
        "sample": progress,
        "metrics": metrics,
        "evaluations": evaluations,
        "verdict": verdict,
        "selected_candidate": selected,
        "demo_requires": [
            "human authorization and credential handling outside this agent",
            "isolated margin, one-way mode, one position, lowest practical leverage",
            "hard stop, reduce-only exits, mandatory daily flat",
            "restart recovery, reconciliation, kill switch on stale data",
        ],
    }
