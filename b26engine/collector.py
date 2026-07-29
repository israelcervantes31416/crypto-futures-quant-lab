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
        "/fapi/v1/openInterest",
        "/fapi/v1/premiumIndex",
    }
)
DEFAULT_SYMBOLS = ("btcusdt", "ethusdt", "solusdt", "bnbusdt")


class B26CollectorError(RuntimeError):
    pass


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
    ) -> None:
        self.root = Path(root)
        self.symbols = tuple(symbol.lower() for symbol in symbols)
        if not self.symbols or any(
            not symbol.endswith("usdt") or not symbol.isalnum()
            for symbol in self.symbols
        ):
            raise B26CollectorError("invalid public collector symbols")
        self.writer = SegmentWriter(self.root, segment_seconds=segment_seconds)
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
        }
        self._poll_thread: threading.Thread | None = None
        self._quality_lock = threading.Lock()
        self._record_lock = threading.RLock()
        self._started_ns = time.time_ns()

    def _write_quality_snapshot(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        target = self.root / "quality-current.json"
        temporary = target.with_name(
            f"{target.name}.{os.getpid()}.{threading.get_ident()}.tmp"
        )
        with self._quality_lock:
            temporary.write_text(
                json.dumps(self.report(), indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            os.replace(temporary, target)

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
            previous = data.get("pu")
            current = data.get("u")
            last = self.depth_last.get(symbol)
            if (
                last is not None
                and previous is not None
                and int(previous) != int(last)
            ):
                self.counters["depth_gaps"] += 1
                _append_durable(
                    self.root / "gaps.jsonl",
                    {
                        "type": "DEPTH_SEQUENCE_GAP",
                        "symbol": symbol,
                        "expected_previous": last,
                        "observed_previous": int(previous),
                        "observed_current": int(current) if current is not None else None,
                        "receive_time_ns": receive_ns,
                    },
                )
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

    def _poll_loop(self) -> None:
        while not self.stop_event.wait(60.0):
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

    def run(self, *, duration_seconds: float | None = None) -> dict:
        self.root.mkdir(parents=True, exist_ok=True)
        self._poll_thread = threading.Thread(
            target=self._poll_loop, name="b26-public-rest-poller", daemon=True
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
                    name, lambda *_: self.stop_event.set()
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
                    if self.stop_event.wait(min(30.0, 2.0 ** min(5, self.counters["reconnects"]))):
                        break
                first = False
                socket = websocket.WebSocketApp(
                    self.stream_url(),
                    on_message=self._on_message,
                    on_error=self._on_error,
                    on_close=self._on_close,
                )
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
                if timer is not None:
                    timer.cancel()
                if deadline is not None and time.monotonic() >= deadline:
                    break
        finally:
            self.stop_event.set()
            if self._poll_thread is not None:
                self._poll_thread.join(timeout=5)
            segment = self.writer.close()
            report = self.report()
            report["last_segment"] = segment
            target = self.root / "quality-latest.json"
            target.write_text(
                json.dumps(report, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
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
            "public_only": True,
            "credentials_used": False,
            "order_transmission": False,
            "authenticated_endpoints": False,
            "root": str(self.root),
        }
