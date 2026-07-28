"""Own append-only journal, hash chain and atomic checkpoint for B21.3."""
from __future__ import annotations

import hashlib
import json
import os
import threading
import uuid
from pathlib import Path

from .config import CONFIG_SHA256, SYSTEM_ID, canonical_json_bytes
from .safety import ProcessLock

EVENT_KINDS = frozenset({
    "PUBLIC_MARKET", "DECISION", "ORDER_INTENT", "ORDER_ACK",
    "FILL", "ACCOUNTING", "RECONCILIATION", "RISK", "SYSTEM",
    "CHALLENGER", "REPORT", "AUTHENTICATED", "LIFECYCLE",
    "ALGO", "PROBE", "GATE",
    # B21.3.2: explicit per-position intent actions (HOLD / RESIZE / EXIT_*).
    # These MUST NOT share the LIFECYCLE kind: LifecycleBook.replay() reads
    # LIFECYCLE records as order state transitions and raised
    # "journal lifecycle continuation lacks origin" on every restart that
    # followed a slot, halting the engine.
    "POSITION_ACTION",
    # B21.3.3: contabilidad atribuida. ATTRIBUTION asigna cada resultado a su
    # bucket, PARTIAL_REALIZATION registra el hecho economico completo de una
    # reduccion parcial (precio de fill, comisiones y P&L realizado), y
    # CAMPAIGN_BOUNDARY sella el baseline posterior a los probes.
    #
    # Sin PARTIAL_REALIZATION la mitad que un resize reduce en el exchange
    # desaparece de la contabilidad: en B21.3.2 reaparecio como una diferencia
    # de reconciliacion de -0.67375497 USDT que nadie podia explicar.
    "ATTRIBUTION",
    "PARTIAL_REALIZATION",
    "CAMPAIGN_BOUNDARY",
})
CHECKPOINT_SCHEMA = "b21-3-checkpoint-v2"
JOURNAL_SCHEMA = "b21-3-journal-v2"
GENESIS_HASH = "0" * 64


class StateError(RuntimeError):
    pass


class Journal:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._writer = ProcessLock(
            self.path.parent / "journal.writer.lock",
            lease_path=self.path.parent / "journal.writer.lease.json",
            role="journal-writer", runtime_root=self.path.parent)
        self._writer_session = False
        self.sequence = 0
        self.last_hash = GENESIS_HASH
        self.event_ids: set[str] = set()
        self.sequence_hashes: dict[int, str] = {0: GENESIS_HASH}
        if self.path.exists():
            self._recover()

    def _ensure_writer(self) -> None:
        if self._writer.acquired:
            return
        self._writer.acquire()
        # Another process may have appended between object construction and
        # acquisition.  Recover again while the kernel lock is held.
        if self.path.exists():
            self._recover()

    def close(self) -> None:
        with self._lock:
            self._writer_session = False
            self._writer.release()

    def begin_writer_session(self) -> None:
        with self._lock:
            self._ensure_writer()
            self._writer_session = True

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass

    def _recover(self) -> None:
        previous = GENESIS_HASH
        expected = 1
        ids: set[str] = set()
        hashes = {0: GENESIS_HASH}
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeError) as exc:
            raise StateError("B21.3 journal cannot be read") from exc
        for raw in lines:
            if not raw.strip():
                continue
            try:
                record = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise StateError("B21.3 journal contains invalid JSON") from exc
            claimed = record.pop("record_hash", None)
            actual = hashlib.sha256(canonical_json_bytes(record)).hexdigest()
            if (
                record.get("schema") != JOURNAL_SCHEMA
                or int(record.get("sequence", -1)) != expected
                or record.get("previous_hash") != previous
                or claimed != actual
            ):
                raise StateError("B21.3 journal chain or sequence invalid")
            event_id = str(record.get("event_id", ""))
            if not event_id or event_id in ids:
                raise StateError("B21.3 journal event id duplicated")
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
        with self._lock:
            self._ensure_writer()
            try:
                if kind not in EVENT_KINDS:
                    raise StateError(
                        f"unsupported B21.3 event kind: {kind}")
                if not event_id or event_id in self.event_ids:
                    raise StateError("duplicate or empty B21.3 event id")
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
                record_hash = hashlib.sha256(
                    canonical_json_bytes(record)).hexdigest()
                record["record_hash"] = record_hash
                encoded = canonical_json_bytes(record) + b"\n"
                try:
                    with self.path.open("ab", buffering=0) as handle:
                        handle.write(encoded)
                        os.fsync(handle.fileno())
                except OSError as exc:
                    raise StateError(
                        "B21.3 journal append failed") from exc
                self.sequence += 1
                self.last_hash = record_hash
                self.sequence_hashes[self.sequence] = record_hash
                self.event_ids.add(str(event_id))
                self._writer.heartbeat(
                    journal_sequence=self.sequence,
                    journal_hash=self.last_hash,
                    journal_path=str(self.path.resolve()))
                return record
            finally:
                if not self._writer_session:
                    self._writer.release()

    def hash_at(self, sequence: int) -> str | None:
        with self._lock:
            return self.sequence_hashes.get(int(sequence))

    def records(self, *, after_sequence: int = 0) -> list[dict]:
        """Return already-verified journal records after a sequence."""
        with self._lock:
            minimum = int(after_sequence)
            values = []
            if not self.path.is_file():
                return values
            try:
                lines = self.path.read_text(
                    encoding="utf-8").splitlines()
            except (OSError, UnicodeError) as exc:
                raise StateError(
                    "B21.3 journal cannot be read") from exc
            for raw in lines:
                if not raw.strip():
                    continue
                record = json.loads(raw)
                if int(record.get("sequence", 0)) > minimum:
                    values.append(record)
            return values

    def verify(self) -> dict:
        with self._lock:
            recovered = Journal(self.path)
            return {
                "status": "PASS",
                "sequence": recovered.sequence,
                "last_hash": recovered.last_hash,
                "events": len(recovered.event_ids),
            }

    @staticmethod
    def repair_concurrent_chain(
            path: Path, *, expected_sha256: str,
            backup_path: Path, evidence_path: Path,
            runtime_root: Path) -> dict:
        """Repair only a verified concurrent sequence/previous-hash race.

        Every source record must be valid JSON with an independently valid
        record hash, schema, system ID, kind and unique event ID.  Payloads,
        timestamps, kinds and event IDs are preserved byte-for-value; only
        sequence, previous_hash and record_hash are rebuilt in file order.
        """
        path = Path(path)
        backup_path = Path(backup_path)
        evidence_path = Path(evidence_path)
        runtime_root = Path(runtime_root)
        if path.resolve().parent != runtime_root.resolve():
            raise StateError("journal repair path is outside runtime root")
        for lock_name, lease_name in (
                ("engine.lock", "engine.lease.json"),
                ("supervisor.lock", "supervisor.lease.json"),
                ("journal.writer.lock", "journal.writer.lease.json")):
            inspected = ProcessLock.inspect(
                runtime_root / lock_name,
                lease_path=runtime_root / lease_name)
            if inspected["held"]:
                raise StateError(
                    f"journal repair refused while {lock_name} is held")
        original = path.read_bytes()
        source_sha256 = hashlib.sha256(original).hexdigest()
        if source_sha256.lower() != str(expected_sha256).lower():
            raise StateError("journal repair source hash mismatch")
        records = []
        event_ids: set[str] = set()
        anomalies = []
        previous = GENESIS_HASH
        expected = 1
        for line_number, raw in enumerate(
                original.decode("utf-8").splitlines(), start=1):
            if not raw.strip():
                continue
            try:
                source = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise StateError(
                    "journal repair source contains invalid JSON") from exc
            record = dict(source)
            claimed = record.pop("record_hash", None)
            actual = hashlib.sha256(
                canonical_json_bytes(record)).hexdigest()
            event_id = str(record.get("event_id", ""))
            if (
                claimed != actual
                or record.get("schema") != JOURNAL_SCHEMA
                or record.get("system_id") != SYSTEM_ID
                or record.get("kind") not in EVENT_KINDS
                or not event_id
                or event_id in event_ids
            ):
                raise StateError(
                    "journal repair refused non-chain corruption")
            event_ids.add(event_id)
            if (
                int(record.get("sequence", -1)) != expected
                or record.get("previous_hash") != previous
            ):
                anomalies.append({
                    "line": line_number,
                    "source_sequence": record.get("sequence"),
                    "repaired_sequence": expected,
                    "previous_hash_mismatch":
                        record.get("previous_hash") != previous,
                })
            record["sequence"] = expected
            record["previous_hash"] = previous
            repaired_hash = hashlib.sha256(
                canonical_json_bytes(record)).hexdigest()
            record["record_hash"] = repaired_hash
            records.append(record)
            previous = repaired_hash
            expected += 1
        if not anomalies:
            raise StateError("journal repair found no chain anomaly")
        backup_path.parent.mkdir(parents=True, exist_ok=True)
        if backup_path.exists():
            if hashlib.sha256(
                    backup_path.read_bytes()).hexdigest() != source_sha256:
                raise StateError("journal repair backup path collision")
        else:
            with backup_path.open("xb", buffering=0) as handle:
                handle.write(original)
                os.fsync(handle.fileno())
        repaired = b"".join(
            canonical_json_bytes(record) + b"\n"
            for record in records)
        repaired_sha256 = hashlib.sha256(repaired).hexdigest()
        temp = path.with_name(
            f"{path.name}.{os.getpid()}.{uuid.uuid4().hex}.repair.tmp")
        with temp.open("xb", buffering=0) as handle:
            handle.write(repaired)
            os.fsync(handle.fileno())
        os.replace(temp, path)
        verified = Journal(path).verify()
        evidence = {
            "schema": "b21-3-journal-chain-repair-v1",
            "status": "PASS",
            "source_sha256": source_sha256,
            "backup_path": str(backup_path),
            "repaired_sha256": repaired_sha256,
            "records_preserved": len(records),
            "event_ids_preserved": len(event_ids),
            "chain_anomalies_repaired": len(anomalies),
            "anomalies": anomalies,
            "payloads_modified": False,
            "verified": verified,
        }
        evidence_path.parent.mkdir(parents=True, exist_ok=True)
        evidence_temp = evidence_path.with_name(
            f"{evidence_path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
        with evidence_temp.open("wb") as handle:
            handle.write(canonical_json_bytes(evidence) + b"\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(evidence_temp, evidence_path)
        return evidence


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
        temp = self.path.with_name(
            f"{self.path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
        try:
            with temp.open("wb") as handle:
                handle.write(canonical_json_bytes(document) + b"\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp, self.path)
        except OSError as exc:
            raise StateError("B21.3 checkpoint write failed") from exc
        return document

    def load(self) -> dict | None:
        if not self.path.is_file():
            return None
        try:
            document = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError) as exc:
            raise StateError("B21.3 checkpoint cannot be read") from exc
        claimed = document.pop("checkpoint_sha256", None)
        actual = hashlib.sha256(canonical_json_bytes(document)).hexdigest()
        if claimed != actual:
            raise StateError("B21.3 checkpoint hash mismatch")
        if (
            document.get("schema") != CHECKPOINT_SCHEMA
            or document.get("schema_version") != 2
            or document.get("system_id") != SYSTEM_ID
            or document.get("config_sha256") != CONFIG_SHA256
        ):
            raise StateError("B21.3 checkpoint is incompatible")
        return dict(document.get("state") or {})
