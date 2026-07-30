"""Public, zero-order microstructure collector for B26.

The collector has no credential provider and no authenticated or order method.
It persists combined-stream events into rotating gzip JSONL segments, records
exchange and receive timestamps, tracks depth sequence continuity, polls public
open interest, and hashes every closed segment.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import signal
import subprocess
import threading
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import websocket

from .paths import B26_SHADOW_ROOT

PUBLIC_WS = "wss://fstream.binance.com/stream"
PUBLIC_REST = "https://fapi.binance.com"
ALLOWED_REST_PATHS = frozenset(
    {
        "/fapi/v1/time",
        "/fapi/v1/depth",
        "/fapi/v1/openInterest",
        "/fapi/v1/premiumIndex",
        # B27.1: the venue's websocket surface reachable from this environment
        # delivers bookTicker and depth only.  Aggregate trades are the primary
        # input of the order-flow mechanism and they are available over this
        # public GET, so they are polled instead of silently missing.
        "/fapi/v1/aggTrades",
    }
)
DEFAULT_SYMBOLS = ("btcusdt", "ethusdt", "solusdt", "bnbusdt")


class B26CollectorError(RuntimeError):
    pass


class ProcessLock:
    """Kernel-released single-instance lock with auditable owner metadata."""

    def __init__(self, path: Path, metadata: dict) -> None:
        self.path = Path(path)
        self.metadata = metadata
        self.handle = None

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = self.path.open("a+b")
        if self.path.stat().st_size == 0:
            self.handle.write(b"\0")
            self.handle.flush()
        self.handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            self.handle.close()
            self.handle = None
            raise B26CollectorError(
                f"collector lock is already held: {self.path}"
            ) from error
        encoded = (
            json.dumps(self.metadata, indent=2, sort_keys=True) + "\n"
        ).encode("utf-8")
        self.handle.seek(0)
        self.handle.truncate()
        self.handle.write(encoded)
        self.handle.flush()
        os.fsync(self.handle.fileno())

    def release(self) -> None:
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

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *_):
        self.release()


def current_code_commit() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=Path(__file__).resolve().parents[1],
            text=True,
            timeout=10,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return "UNKNOWN"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _append_durable(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as output:
        output.write(json.dumps(row, sort_keys=True) + "\n")
        output.flush()
        os.fsync(output.fileno())


def _write_json_atomic(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(
        f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp"
    )
    with temporary.open("x", encoding="utf-8", newline="\n") as output:
        output.write(json.dumps(value, indent=2, sort_keys=True) + "\n")
        output.flush()
        os.fsync(output.fileno())
    os.replace(temporary, path)


def public_get(path: str, params: dict | None = None) -> dict:
    if path not in ALLOWED_REST_PATHS:
        raise B26CollectorError(f"public REST path not allowlisted: {path}")
    query = urllib.parse.urlencode(params or {})
    url = PUBLIC_REST + path + ("?" + query if query else "")
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "b26-shadow-collector/1.0"},
        method="GET",
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.loads(response.read().decode("utf-8"))


@dataclass
class SegmentWriter:
    root: Path
    segment_seconds: int = 3600
    code_commit: str = "UNKNOWN"

    def __post_init__(self) -> None:
        self.handle = None
        self.path: Path | None = None
        self.final_path: Path | None = None
        self.segment_start = 0
        self.records = 0
        self.first_receive_ns: int | None = None
        self.last_receive_ns: int | None = None
        self._lock = threading.RLock()
        self.run_id = f"{os.getpid()}-{time.time_ns()}"
        segment_root = self.root / "segments"
        if segment_root.is_dir():
            cutoff = time.time() - 2 * self.segment_seconds
            for partial in segment_root.glob("*.partial"):
                if partial.stat().st_mtime >= cutoff:
                    continue
                _append_durable(
                    self.root / "recovery.jsonl",
                    {
                        "type": "ORPHAN_PARTIAL_SEGMENT_PRESERVED",
                        "path": partial.relative_to(self.root).as_posix(),
                        "bytes": partial.stat().st_size,
                        "sha256": sha256_file(partial),
                        "observed_utc": datetime.now(timezone.utc).isoformat(),
                        "deleted": False,
                    },
                )

    def _bucket(self, receive_ns: int) -> int:
        seconds = receive_ns // 1_000_000_000
        return seconds // self.segment_seconds * self.segment_seconds

    def _open(self, receive_ns: int) -> None:
        bucket = self._bucket(receive_ns)
        timestamp = datetime.fromtimestamp(bucket, timezone.utc).strftime(
            "%Y%m%dT%H%M%SZ"
        )
        stem = f"microstructure-{timestamp}-{self.run_id}.jsonl.gz"
        self.final_path = self.root / "segments" / stem
        self.path = self.final_path.with_name(self.final_path.name + ".partial")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = gzip.open(
            self.path, "xt", encoding="utf-8", newline="\n", compresslevel=6
        )
        self.segment_start = bucket
        self.records = 0
        self.first_receive_ns = receive_ns
        self.last_receive_ns = receive_ns

    def append(self, row: dict) -> None:
        with self._lock:
            receive_ns = int(row["receive_time_ns"])
            bucket = self._bucket(receive_ns)
            if self.handle is None:
                self._open(receive_ns)
            elif bucket != self.segment_start:
                self.close()
                self._open(receive_ns)
            assert self.handle is not None
            self.handle.write(json.dumps(row, sort_keys=True) + "\n")
            self.handle.flush()
            self.records += 1
            self.last_receive_ns = receive_ns

    def close(self) -> dict | None:
        with self._lock:
            if self.handle is None or self.path is None or self.final_path is None:
                return None
            self.handle.close()
            os.replace(self.path, self.final_path)
            record = {
                "schema": "b26-shadow-segment-v1",
                "path": self.final_path.relative_to(self.root).as_posix(),
                "bytes": self.final_path.stat().st_size,
                "sha256": sha256_file(self.final_path),
                "records": self.records,
                "first_receive_time_ns": self.first_receive_ns,
                "last_receive_time_ns": self.last_receive_ns,
                "closed_utc": datetime.now(timezone.utc).isoformat(),
                "collector_commit": self.code_commit,
                "collector_run_id": self.run_id,
            }
            _append_durable(self.root / "manifest.jsonl", record)
            self.handle = None
            self.path = None
            self.final_path = None
            return record


class MicrostructureCollector:
    def __init__(
        self,
        *,
        root: Path = B26_SHADOW_ROOT,
        symbols: tuple[str, ...] = DEFAULT_SYMBOLS,
        segment_seconds: int = 3600,
        code_commit: str | None = None,
        agg_trade_interval_seconds: float = 1.0,
        slow_poll_interval_seconds: float = 60.0,
    ) -> None:
        self.root = Path(root)
        self.symbols = tuple(symbol.lower() for symbol in symbols)
        if not self.symbols or any(
            not symbol.endswith("usdt") or not symbol.isalnum()
            for symbol in self.symbols
        ):
            raise B26CollectorError("invalid public collector symbols")
        self.code_commit = code_commit or current_code_commit()
        self.writer = SegmentWriter(
            self.root,
            segment_seconds=segment_seconds,
            code_commit=self.code_commit,
        )
        self.stop_event = threading.Event()
        self.depth_last: dict[str, int] = {}
        self.dedup: set[str] = set()
        self.dedup_limit = 500_000
        self.counters = {
            "messages": 0,
            "duplicates": 0,
            "depth_gaps": 0,
            "disconnects": 0,
            "reconnects": 0,
            "rest_polls": 0,
            "rest_errors": 0,
            "agg_trades": 0,
            "agg_trade_gaps": 0,
            "clock_samples": 0,
        }
        #: Highest aggregate-trade id already persisted, per symbol.
        self.agg_trade_last: dict[str, int] = {}
        self.agg_trade_interval_seconds = agg_trade_interval_seconds
        self.slow_poll_interval_seconds = slow_poll_interval_seconds
        self._last_slow_poll = 0.0
        self._poll_thread: threading.Thread | None = None
        self._quality_lock = threading.Lock()
        self._record_lock = threading.RLock()
        self._resync_lock = threading.Lock()
        self._resync_required: set[str] = set()
        self._socket_lock = threading.Lock()
        self._active_socket = None
        self._started_ns = time.time_ns()
        self.process_lock = ProcessLock(
            self.root / "collector.lock",
            {
                "schema": "b26-collector-lock-v1",
                "pid": os.getpid(),
                "created_utc": datetime.now(timezone.utc).isoformat(),
                "root": str(self.root),
                "collector_commit": self.code_commit,
                "public_only": True,
                "credentials_used": False,
                "order_transmission": False,
            },
        )

    def _write_quality_snapshot(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        target = self.root / "quality-current.json"
        with self._quality_lock:
            _write_json_atomic(target, self.report())

    def stream_url(self) -> str:
        streams = []
        for symbol in self.symbols:
            streams.extend(
                (
                    f"{symbol}@aggTrade",
                    f"{symbol}@bookTicker",
                    f"{symbol}@depth20@100ms",
                    f"{symbol}@forceOrder",
                    f"{symbol}@markPrice@1s",
                )
            )
        return PUBLIC_WS + "?" + urllib.parse.urlencode(
            {"streams": "/".join(streams)}
        )

    def _event_id(self, stream: str, data: dict) -> str:
        event = (
            stream,
            data.get("e"),
            data.get("s"),
            data.get("E"),
            data.get("a"),
            data.get("u"),
            data.get("T"),
        )
        return hashlib.blake2b(
            json.dumps(event, separators=(",", ":")).encode("utf-8"),
            digest_size=16,
        ).hexdigest()

    def _record(self, stream: str, data: dict, *, source: str) -> None:
        with self._record_lock:
            self._record_locked(stream, data, source=source)

    def _record_locked(self, stream: str, data: dict, *, source: str) -> None:
        receive_ns = time.time_ns()
        event_id = self._event_id(stream, data)
        if event_id in self.dedup:
            self.counters["duplicates"] += 1
            return
        self.dedup.add(event_id)
        if len(self.dedup) > self.dedup_limit:
            self.dedup.clear()
            self.dedup.add(event_id)
        symbol = str(data.get("s", "")).upper()
        if "depth" in stream:
            first = data.get("U")
            previous = data.get("pu")
            current = data.get("u")
            last = self.depth_last.get(symbol)
            contiguous = True
            if last is not None and current is not None:
                contiguous = (
                    previous is not None and int(previous) == int(last)
                ) or (
                    first is not None
                    and int(first) <= int(last) + 1 <= int(current)
                )
            if last is not None and not contiguous:
                self.counters["depth_gaps"] += 1
                _append_durable(
                    self.root / "gaps.jsonl",
                    {
                        "type": "DEPTH_SEQUENCE_GAP",
                        "symbol": symbol,
                        "expected_previous": last,
                        "observed_previous": (
                            int(previous) if previous is not None else None
                        ),
                        "observed_current": int(current) if current is not None else None,
                        "receive_time_ns": receive_ns,
                        "classification": "unknown",
                        "resync_requested": True,
                    },
                )
                with self._resync_lock:
                    self._resync_required.add(symbol)
            if current is not None:
                self.depth_last[symbol] = int(current)
        exchange_ms = data.get("E", data.get("T", data.get("time")))
        row = {
            "schema": "b26-shadow-event-v1",
            "event_id": event_id,
            "source": source,
            "stream": stream,
            "symbol": symbol,
            "exchange_time_ms": int(exchange_ms) if exchange_ms is not None else None,
            "receive_time_ns": receive_ns,
            "latency_ms": (
                receive_ns / 1_000_000.0 - int(exchange_ms)
                if exchange_ms is not None
                else None
            ),
            "sequence": {
                "first": data.get("U"),
                "final": data.get("u"),
                "previous": data.get("pu"),
            },
            "payload": data,
        }
        self.writer.append(row)
        self.counters["messages"] += 1
        if self.counters["messages"] % 50_000 == 0:
            self._write_quality_snapshot()

    def _resync_symbol(self, symbol: str, *, reason: str) -> None:
        snapshot = public_get(
            "/fapi/v1/depth", {"symbol": symbol.upper(), "limit": 1000}
        )
        last = int(snapshot["lastUpdateId"])
        self.depth_last[symbol.upper()] = last
        _append_durable(
            self.root / "resync.jsonl",
            {
                "type": "DEPTH_SNAPSHOT_RESYNC",
                "symbol": symbol.upper(),
                "reason": reason,
                "classification": (
                    "recovered_by_snapshot"
                    if reason == "INITIAL_SNAPSHOT"
                    else "recovered_by_resync"
                ),
                "last_update_id": last,
                "snapshot_sha256": hashlib.sha256(
                    json.dumps(
                        snapshot, sort_keys=True, separators=(",", ":")
                    ).encode("utf-8")
                ).hexdigest(),
                "receive_time_ns": time.time_ns(),
                "public_get": True,
            },
        )

    def _resync_pending(self) -> None:
        with self._resync_lock:
            symbols = sorted(self._resync_required)
            self._resync_required.clear()
        for symbol in symbols:
            try:
                self._resync_symbol(symbol.lower(), reason="SEQUENCE_GAP")
            except Exception as exc:
                with self._resync_lock:
                    self._resync_required.add(symbol)
                _append_durable(
                    self.root / "disconnects.jsonl",
                    {
                        "type": "DEPTH_RESYNC_ERROR",
                        "symbol": symbol,
                        "error": type(exc).__name__,
                        "receive_time_ns": time.time_ns(),
                    },
                )

    def _slow_poll_due(self) -> bool:
        """Open interest and premium index keep their slow cadence."""
        now = time.monotonic()
        if now - self._last_slow_poll < self.slow_poll_interval_seconds:
            return False
        self._last_slow_poll = now
        return True

    def _poll_agg_trades(self, symbol: str) -> int:
        """Persist aggregate trades from the public GET, with id-gap accounting.

        The websocket `aggTrade` stream is not delivered on this venue surface, and
        a trade stream that is subscribed but never persisted is worse than one
        that is polled: the record looks complete while the mechanism's primary
        input is missing.  Trades are deduplicated by aggregate id upstream, so a
        repeated page costs nothing; a genuine hole in the id sequence is recorded
        instead of being smoothed over.
        """
        upper = symbol.upper()
        last_id = self.agg_trade_last.get(upper)
        params = {"symbol": upper, "limit": 1000}
        if last_id is not None:
            params["fromId"] = last_id + 1
        trades = public_get("/fapi/v1/aggTrades", params)
        if not isinstance(trades, list) or not trades:
            return 0
        recorded = 0
        for trade in trades:
            try:
                aggregate_id = int(trade["a"])
                trade_time = int(trade["T"])
            except (KeyError, TypeError, ValueError):
                continue
            if last_id is not None and aggregate_id > last_id + 1 and recorded == 0:
                self.counters["agg_trade_gaps"] += 1
                _append_durable(
                    self.root / "gaps.jsonl",
                    {
                        "type": "AGG_TRADE_ID_GAP",
                        "symbol": upper,
                        "expected_next": last_id + 1,
                        "observed_first": aggregate_id,
                        "missing": aggregate_id - last_id - 1,
                        "receive_time_ns": time.time_ns(),
                        "classification": "unknown",
                    },
                )
            payload = dict(trade)
            payload["e"] = "aggTrade"
            payload["s"] = upper
            payload["E"] = trade_time
            self._record(f"{symbol}@aggTradeRest", payload, source="PUBLIC_REST_GET")
            recorded += 1
            if last_id is None or aggregate_id > last_id:
                last_id = aggregate_id
        if last_id is not None:
            self.agg_trade_last[upper] = last_id
        self.counters["agg_trades"] += recorded
        return recorded

    def _record_clock_drift(self) -> None:
        """Measure venue-versus-local clock offset; latency alone cannot show it."""
        before_ns = time.time_ns()
        payload = public_get("/fapi/v1/time")
        after_ns = time.time_ns()
        server_ms = int(payload["serverTime"])
        local_ms = (before_ns + after_ns) / 2_000_000.0
        _append_durable(
            self.root / "clock.jsonl",
            {
                "type": "CLOCK_DRIFT_SAMPLE",
                "server_time_ms": server_ms,
                "local_time_ms": local_ms,
                "local_minus_server_ms": local_ms - server_ms,
                "round_trip_ms": (after_ns - before_ns) / 1_000_000.0,
                "receive_time_ns": after_ns,
            },
        )
        self.counters["clock_samples"] += 1

    def _poll_loop(self) -> None:
        while not self.stop_event.is_set():
            self._resync_pending()
            for symbol in self.symbols:
                if self.stop_event.is_set():
                    break
                try:
                    self._poll_agg_trades(symbol)
                    self.counters["rest_polls"] += 1
                except Exception as exc:
                    self.counters["rest_errors"] += 1
                    _append_durable(
                        self.root / "disconnects.jsonl",
                        {
                            "type": "AGG_TRADE_POLL_ERROR",
                            "symbol": symbol.upper(),
                            "error": type(exc).__name__,
                            "receive_time_ns": time.time_ns(),
                        },
                    )
            if self.stop_event.wait(self.agg_trade_interval_seconds):
                break
            if self.counters["rest_polls"] % 60 == 0:
                try:
                    self._record_clock_drift()
                except Exception:
                    self.counters["rest_errors"] += 1
            if not self._slow_poll_due():
                continue
            for symbol in self.symbols:
                if self.stop_event.is_set():
                    break
                try:
                    data = public_get(
                        "/fapi/v1/openInterest", {"symbol": symbol.upper()}
                    )
                    data["e"] = "openInterest"
                    data["E"] = data.get("time")
                    self._record(
                        f"{symbol}@openInterest", data, source="PUBLIC_REST_GET"
                    )
                    premium = public_get(
                        "/fapi/v1/premiumIndex", {"symbol": symbol.upper()}
                    )
                    premium["e"] = "premiumIndexRest"
                    self._record(
                        f"{symbol}@premiumIndexRest",
                        premium,
                        source="PUBLIC_REST_GET",
                    )
                    self.counters["rest_polls"] += 2
                except Exception as exc:
                    self.counters["rest_errors"] += 1
                    _append_durable(
                        self.root / "disconnects.jsonl",
                        {
                            "type": "REST_POLL_ERROR",
                            "symbol": symbol.upper(),
                            "error": type(exc).__name__,
                            "receive_time_ns": time.time_ns(),
                        },
                    )

    def _on_message(self, _socket, message: str) -> None:
        value = json.loads(message)
        stream = str(value.get("stream", ""))
        data = value.get("data")
        if isinstance(data, dict):
            self._record(stream, data, source="PUBLIC_WEBSOCKET")

    def _on_error(self, _socket, error) -> None:
        _append_durable(
            self.root / "disconnects.jsonl",
            {
                "type": "WEBSOCKET_ERROR",
                "error": type(error).__name__,
                "receive_time_ns": time.time_ns(),
            },
        )

    def _on_close(self, _socket, code, message) -> None:
        self.counters["disconnects"] += 1
        _append_durable(
            self.root / "disconnects.jsonl",
            {
                "type": "WEBSOCKET_CLOSE",
                "code": code,
                "message": str(message)[:200],
                "receive_time_ns": time.time_ns(),
            },
        )

    def request_stop(self) -> None:
        """Wake the reconnect loop and close the active socket for a real flush."""
        self.stop_event.set()
        with self._socket_lock:
            socket = self._active_socket
        if socket is not None:
            socket.close()

    def run(self, *, duration_seconds: float | None = None) -> dict:
        self.root.mkdir(parents=True, exist_ok=True)
        with self.process_lock:
            for symbol in self.symbols:
                self._resync_symbol(symbol, reason="INITIAL_SNAPSHOT")
            self._poll_thread = threading.Thread(
                target=self._poll_loop,
                name="b26-public-rest-poller",
                daemon=True,
            )
            self._poll_thread.start()
            deadline = (
                time.monotonic() + float(duration_seconds)
                if duration_seconds is not None and duration_seconds > 0
                else None
            )
            previous_handlers = {}
            for name in (signal.SIGINT, signal.SIGTERM):
                try:
                    previous_handlers[name] = signal.signal(
                        name, lambda *_: self.request_stop()
                    )
                except (ValueError, OSError):
                    pass
            try:
                first = True
                while not self.stop_event.is_set():
                    if deadline is not None and time.monotonic() >= deadline:
                        break
                    if not first:
                        self.counters["reconnects"] += 1
                        if self.stop_event.wait(
                            min(
                                30.0,
                                2.0
                                ** min(5, self.counters["reconnects"]),
                            )
                        ):
                            break
                    first = False
                    socket = websocket.WebSocketApp(
                        self.stream_url(),
                        on_message=self._on_message,
                        on_error=self._on_error,
                        on_close=self._on_close,
                    )
                    with self._socket_lock:
                        self._active_socket = socket
                    timeout = None
                    if deadline is not None:
                        timeout = max(0.1, deadline - time.monotonic())
                        timer = threading.Timer(timeout, socket.close)
                        timer.daemon = True
                        timer.start()
                    else:
                        timer = None
                    socket.run_forever(
                        ping_interval=20,
                        ping_timeout=10,
                        skip_utf8_validation=True,
                    )
                    with self._socket_lock:
                        if self._active_socket is socket:
                            self._active_socket = None
                    if timer is not None:
                        timer.cancel()
                    if deadline is not None and time.monotonic() >= deadline:
                        break
            finally:
                self.request_stop()
                if self._poll_thread is not None:
                    self._poll_thread.join(timeout=5)
                segment = self.writer.close()
                report = self.report()
                report["last_segment"] = segment
                target = self.root / "quality-latest.json"
                _write_json_atomic(target, report)
                for name, handler in previous_handlers.items():
                    try:
                        signal.signal(name, handler)
                    except (ValueError, OSError):
                        pass
        return report

    def report(self) -> dict:
        return {
            "schema": "b26-microstructure-collection-quality-v1",
            "recorded_utc": datetime.now(timezone.utc).isoformat(),
            "started_time_ns": self._started_ns,
            "symbols": [symbol.upper() for symbol in self.symbols],
            "counters": dict(self.counters),
            "depth_last_sequence": dict(self.depth_last),
            "agg_trade_last_id": dict(self.agg_trade_last),
            "public_only": True,
            "credentials_used": False,
            "order_transmission": False,
            "authenticated_endpoints": False,
            "root": str(self.root),
            "collector_commit": self.code_commit,
            "single_instance_lock": str(self.process_lock.path),
        }
