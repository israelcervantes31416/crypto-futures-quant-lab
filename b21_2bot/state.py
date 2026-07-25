"""Own append-only journal, hash chain and atomic checkpoint for B21.2."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from .config import CONFIG_SHA256, SYSTEM_ID, canonical_json_bytes

EVENT_KINDS = frozenset({
    "PUBLIC_MARKET", "DECISION", "ORDER_INTENT", "ORDER_ACK",
    "FILL", "ACCOUNTING", "RECONCILIATION", "RISK", "SYSTEM",
    "CHALLENGER", "REPORT", "AUTHENTICATED", "LIFECYCLE",
    "ALGO", "PROBE", "GATE",
})
CHECKPOINT_SCHEMA = "b21-2-checkpoint-v2"
JOURNAL_SCHEMA = "b21-2-journal-v2"
GENESIS_HASH = "0" * 64


class StateError(RuntimeError):
    pass


class Journal:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.sequence = 0
        self.last_hash = GENESIS_HASH
        self.event_ids: set[str] = set()
        self.sequence_hashes: dict[int, str] = {0: GENESIS_HASH}
        if self.path.exists():
            self._recover()

    def _recover(self) -> None:
        previous = GENESIS_HASH
        expected = 1
        ids: set[str] = set()
        hashes = {0: GENESIS_HASH}
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeError) as exc:
            raise StateError("B21.2 journal cannot be read") from exc
        for raw in lines:
            if not raw.strip():
                continue
            try:
                record = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise StateError("B21.2 journal contains invalid JSON") from exc
            claimed = record.pop("record_hash", None)
            actual = hashlib.sha256(canonical_json_bytes(record)).hexdigest()
            if (
                record.get("schema") != JOURNAL_SCHEMA
                or int(record.get("sequence", -1)) != expected
                or record.get("previous_hash") != previous
                or claimed != actual
            ):
                raise StateError("B21.2 journal chain or sequence invalid")
            event_id = str(record.get("event_id", ""))
            if not event_id or event_id in ids:
                raise StateError("B21.2 journal event id duplicated")
            ids.add(event_id)
            previous = claimed
            hashes[expected] = claimed
            expected += 1
        self.sequence = expected - 1
        self.last_hash = previous
        self.event_ids = ids
        self.sequence_hashes = hashes

    def append(self, kind: str, event_id: str, timestamp_ms: int,
               payload: dict) -> dict:
        if kind not in EVENT_KINDS:
            raise StateError(f"unsupported B21.2 event kind: {kind}")
        if not event_id or event_id in self.event_ids:
            raise StateError("duplicate or empty B21.2 event id")
        record = {
            "schema": JOURNAL_SCHEMA,
            "system_id": SYSTEM_ID,
            "sequence": self.sequence + 1,
            "previous_hash": self.last_hash,
            "kind": kind,
            "event_id": str(event_id),
            "timestamp_ms": int(timestamp_ms),
            "payload": payload,
        }
        record_hash = hashlib.sha256(canonical_json_bytes(record)).hexdigest()
        record["record_hash"] = record_hash
        encoded = canonical_json_bytes(record) + b"\n"
        try:
            with self.path.open("ab", buffering=0) as handle:
                handle.write(encoded)
                os.fsync(handle.fileno())
        except OSError as exc:
            raise StateError("B21.2 journal append failed") from exc
        self.sequence += 1
        self.last_hash = record_hash
        self.sequence_hashes[self.sequence] = record_hash
        self.event_ids.add(str(event_id))
        return record

    def hash_at(self, sequence: int) -> str | None:
        return self.sequence_hashes.get(int(sequence))

    def records(self, *, after_sequence: int = 0) -> list[dict]:
        """Return already-verified journal records after a sequence."""
        minimum = int(after_sequence)
        values = []
        if not self.path.is_file():
            return values
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeError) as exc:
            raise StateError("B21.2 journal cannot be read") from exc
        for raw in lines:
            if not raw.strip():
                continue
            record = json.loads(raw)
            if int(record.get("sequence", 0)) > minimum:
                values.append(record)
        return values

    def verify(self) -> dict:
        recovered = Journal(self.path)
        return {
            "status": "PASS",
            "sequence": recovered.sequence,
            "last_hash": recovered.last_hash,
            "events": len(recovered.event_ids),
        }


class Checkpoint:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, state: dict) -> dict:
        document = {
            "schema": CHECKPOINT_SCHEMA,
            "schema_version": 2,
            "system_id": SYSTEM_ID,
            "config_sha256": CONFIG_SHA256,
            "state": state,
        }
        digest = hashlib.sha256(canonical_json_bytes(document)).hexdigest()
        document["checkpoint_sha256"] = digest
        temp = self.path.with_suffix(".tmp")
        try:
            with temp.open("wb") as handle:
                handle.write(canonical_json_bytes(document) + b"\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp, self.path)
        except OSError as exc:
            raise StateError("B21.2 checkpoint write failed") from exc
        return document

    def load(self) -> dict | None:
        if not self.path.is_file():
            return None
        try:
            document = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError) as exc:
            raise StateError("B21.2 checkpoint cannot be read") from exc
        claimed = document.pop("checkpoint_sha256", None)
        actual = hashlib.sha256(canonical_json_bytes(document)).hexdigest()
        if claimed != actual:
            raise StateError("B21.2 checkpoint hash mismatch")
        if (
            document.get("schema") != CHECKPOINT_SCHEMA
            or document.get("schema_version") != 2
            or document.get("system_id") != SYSTEM_ID
            or document.get("config_sha256") != CONFIG_SHA256
        ):
            raise StateError("B21.2 checkpoint is incompatible")
        return dict(document.get("state") or {})
