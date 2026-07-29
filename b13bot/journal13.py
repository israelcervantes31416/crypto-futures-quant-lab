"""Journal append-only con cadena de hash, checkpoint atómico y exact-once B13."""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

GENESIS = "0" * 64


def _canonical(record: dict) -> bytes:
    return json.dumps(record, sort_keys=True, ensure_ascii=True,
                      separators=(",", ":"), default=str).encode("ascii")


class JournalError(RuntimeError):
    pass


class HashChainJournal:
    """JSONL append-only; cada registro sella el hash del anterior."""

    def __init__(self, path: Path, *, fsync: bool = True) -> None:
        self.path = Path(path)
        self.fsync = bool(fsync)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.last_hash = GENESIS
        self.count = 0
        if self.path.is_file():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                record = json.loads(line)
                self.last_hash = record["record_sha256"]
                self.count += 1

    def append(self, kind: str, payload: dict) -> dict:
        record = {
            "seq": self.count + 1, "kind": kind,
            "utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "prev_sha256": self.last_hash, "payload": payload,
        }
        record["record_sha256"] = hashlib.sha256(_canonical(record)).hexdigest()
        with open(self.path, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(record, sort_keys=True, default=str) + "\n")
            handle.flush()
            if self.fsync:
                os.fsync(handle.fileno())
        self.last_hash = record["record_sha256"]
        self.count += 1
        return record

    def verify_chain(self) -> dict:
        prev = GENESIS
        n = 0
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            claimed = record.pop("record_sha256")
            if record.get("prev_sha256") != prev:
                return {"ok": False, "broken_at_seq": record.get("seq"), "records": n}
            digest = hashlib.sha256(_canonical(record)).hexdigest()
            if digest != claimed:
                return {"ok": False, "broken_at_seq": record.get("seq"), "records": n}
            prev = claimed
            n += 1
        return {"ok": True, "records": n, "last_sha256": prev}

    def iter_records(self):
        if not self.path.is_file():
            return
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                yield json.loads(line)


class CheckpointStore13:
    """Checkpoint atómico (write-temp + replace) con identidad de run."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, document: dict) -> None:
        document = dict(document)
        document["checkpoint_sha256"] = hashlib.sha256(
            _canonical({k: v for k, v in document.items()
                        if k != "checkpoint_sha256"})).hexdigest()
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(document, sort_keys=True, default=str) + "\n",
                       encoding="utf-8", newline="\n")
        os.replace(tmp, self.path)

    def read(self) -> dict | None:
        if not self.path.is_file():
            return None
        document = json.loads(self.path.read_text(encoding="utf-8"))
        claimed = document.get("checkpoint_sha256")
        digest = hashlib.sha256(
            _canonical({k: v for k, v in document.items()
                        if k != "checkpoint_sha256"})).hexdigest()
        if claimed != digest:
            raise JournalError("checkpoint corrupto: hash no coincide")
        return document


class ProcessedBarsLedger:
    """Exact-once: una barra (symbol, open_ms) se procesa a lo sumo una vez,
    incluso a través de reinicios (persistido en el checkpoint)."""

    def __init__(self, initial: dict[str, int] | None = None) -> None:
        self.last_processed: dict[str, int] = dict(initial or {})

    def is_duplicate(self, symbol: str, open_ms: int) -> bool:
        last = self.last_processed.get(symbol)
        return last is not None and open_ms <= last

    def mark(self, symbol: str, open_ms: int) -> None:
        if self.is_duplicate(symbol, open_ms):
            raise JournalError(f"barra ya procesada: {symbol} {open_ms}")
        self.last_processed[symbol] = int(open_ms)

    def snapshot(self) -> dict[str, int]:
        return dict(self.last_processed)
