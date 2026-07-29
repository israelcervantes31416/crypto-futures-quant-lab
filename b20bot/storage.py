"""Durable SQLite state plus hash-chained critical evidence."""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

from b13bot.journal13 import CheckpointStore13, HashChainJournal

from .types import FeatureSnapshot, MarketEvent, RankingRow


class StorageError(RuntimeError):
    pass


SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA synchronous=FULL;
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY,
    symbol TEXT NOT NULL,
    kind TEXT NOT NULL,
    event_time_ms INTEGER NOT NULL,
    received_time_ms INTEGER NOT NULL,
    sequence_no INTEGER NOT NULL,
    source TEXT NOT NULL,
    payload_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_symbol_time
    ON events(symbol, event_time_ms);
CREATE TABLE IF NOT EXISTS features (
    symbol TEXT NOT NULL,
    decision_time_ms INTEGER NOT NULL,
    quality TEXT NOT NULL,
    freshness_ms INTEGER NOT NULL,
    values_json TEXT NOT NULL,
    sources_json TEXT NOT NULL,
    missing_json TEXT NOT NULL,
    evidence_label TEXT NOT NULL,
    PRIMARY KEY(symbol, decision_time_ms)
);
CREATE TABLE IF NOT EXISTS rankings (
    symbol TEXT NOT NULL,
    decision_time_ms INTEGER NOT NULL,
    rank_no INTEGER NOT NULL,
    decision TEXT NOT NULL,
    net_edge REAL NOT NULL,
    row_json TEXT NOT NULL,
    PRIMARY KEY(symbol, decision_time_ms)
);
CREATE TABLE IF NOT EXISTS decisions (
    intent_id TEXT PRIMARY KEY,
    symbol TEXT NOT NULL,
    decision_time_ms INTEGER NOT NULL,
    state TEXT NOT NULL,
    payload_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS positions (
    symbol TEXT PRIMARY KEY,
    payload_json TEXT NOT NULL,
    updated_ms INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS fills (
    fill_id TEXT PRIMARY KEY,
    intent_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    event_time_ms INTEGER NOT NULL,
    payload_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS model_registry (
    model_id TEXT PRIMARY KEY,
    role TEXT NOT NULL,
    version TEXT NOT NULL,
    frozen INTEGER NOT NULL,
    payload_json TEXT NOT NULL,
    updated_ms INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS metrics (
    name TEXT NOT NULL,
    timestamp_ms INTEGER NOT NULL,
    value REAL NOT NULL,
    labels_json TEXT NOT NULL,
    PRIMARY KEY(name, timestamp_ms, labels_json)
);
CREATE TABLE IF NOT EXISTS heartbeats (
    component TEXT PRIMARY KEY,
    timestamp_ms INTEGER NOT NULL,
    state TEXT NOT NULL,
    details_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runtime_state (
    state_key TEXT PRIMARY KEY,
    payload_json TEXT NOT NULL,
    updated_ms INTEGER NOT NULL
);
"""


def _json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


class B20Store:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.connection = sqlite3.connect(
            self.path, timeout=30.0, isolation_level=None,
            check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        with self._lock:
            self.connection.executescript(SCHEMA_SQL)

    @contextmanager
    def transaction(self):
        with self._lock:
            self.connection.execute("BEGIN IMMEDIATE")
            try:
                yield self.connection
            except Exception:
                self.connection.execute("ROLLBACK")
                raise
            else:
                self.connection.execute("COMMIT")

    def close(self) -> None:
        with self._lock:
            self.connection.close()

    def insert_event(self, event: MarketEvent) -> bool:
        with self.transaction() as conn:
            cursor = conn.execute(
                """INSERT OR IGNORE INTO events
                (event_id,symbol,kind,event_time_ms,received_time_ms,
                 sequence_no,source,payload_json)
                VALUES (?,?,?,?,?,?,?,?)""",
                (event.event_id, event.symbol, event.kind, event.event_time_ms,
                 event.received_time_ms, event.sequence, event.source,
                 _json(event.payload)))
            return cursor.rowcount == 1

    def upsert_features(self, snapshot: FeatureSnapshot) -> None:
        with self.transaction() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO features
                (symbol,decision_time_ms,quality,freshness_ms,values_json,
                 sources_json,missing_json,evidence_label)
                VALUES (?,?,?,?,?,?,?,?)""",
                (snapshot.symbol, snapshot.decision_time_ms,
                 snapshot.quality.value, snapshot.freshness_ms,
                 _json(snapshot.values), _json(snapshot.sources),
                 _json(snapshot.missing), snapshot.evidence_label))

    def replace_rankings(self, rows: list[RankingRow]) -> None:
        if not rows:
            return
        decision_time = rows[0].decision_time_ms
        with self.transaction() as conn:
            conn.execute(
                "DELETE FROM rankings WHERE decision_time_ms=?",
                (decision_time,))
            conn.executemany(
                """INSERT INTO rankings
                (symbol,decision_time_ms,rank_no,decision,net_edge,row_json)
                VALUES (?,?,?,?,?,?)""",
                [(row.symbol, row.decision_time_ms, row.rank,
                  row.decision.value, row.net_edge, _json(row.to_dict()))
                 for row in rows])

    def record_decision(self, intent_id: str, symbol: str,
                        decision_time_ms: int, state: str,
                        payload: dict) -> None:
        with self.transaction() as conn:
            existing = conn.execute(
                "SELECT state,payload_json FROM decisions WHERE intent_id=?",
                (intent_id,)).fetchone()
            if existing is not None and existing["state"] not in {
                    "PLANNED", "UNKNOWN"}:
                raise StorageError(
                    f"intent already terminal: {intent_id} "
                    f"{existing['state']}")
            conn.execute(
                """INSERT OR REPLACE INTO decisions
                (intent_id,symbol,decision_time_ms,state,payload_json)
                VALUES (?,?,?,?,?)""",
                (intent_id, symbol, int(decision_time_ms), state,
                 _json(payload)))

    def decision(self, intent_id: str) -> dict | None:
        row = self.connection.execute(
            """SELECT intent_id,symbol,decision_time_ms,state,payload_json
            FROM decisions WHERE intent_id=?""", (intent_id,)).fetchone()
        if row is None:
            return None
        return {
            "intent_id": row["intent_id"], "symbol": row["symbol"],
            "decision_time_ms": row["decision_time_ms"],
            "state": row["state"],
            "payload": json.loads(row["payload_json"])}

    def record_fill(self, fill_id: str, intent_id: str, symbol: str,
                    event_time_ms: int, payload: dict) -> bool:
        with self.transaction() as conn:
            cursor = conn.execute(
                """INSERT OR IGNORE INTO fills
                (fill_id,intent_id,symbol,event_time_ms,payload_json)
                VALUES (?,?,?,?,?)""",
                (fill_id, intent_id, symbol, int(event_time_ms),
                 _json(payload)))
            return cursor.rowcount == 1

    def upsert_position(self, symbol: str, updated_ms: int,
                        payload: dict | None) -> None:
        with self.transaction() as conn:
            if payload is None:
                conn.execute(
                    "DELETE FROM positions WHERE symbol=?", (symbol,))
            else:
                conn.execute(
                    """INSERT OR REPLACE INTO positions
                    (symbol,payload_json,updated_ms) VALUES (?,?,?)""",
                    (symbol, _json(payload), int(updated_ms)))

    def positions(self) -> dict[str, dict]:
        rows = self.connection.execute(
            "SELECT symbol,payload_json FROM positions").fetchall()
        return {
            row["symbol"]: json.loads(row["payload_json"])
            for row in rows}

    def latest_rankings(self) -> list[dict]:
        row = self.connection.execute(
            "SELECT MAX(decision_time_ms) AS t FROM rankings").fetchone()
        if row is None or row["t"] is None:
            return []
        values = self.connection.execute(
            """SELECT row_json FROM rankings WHERE decision_time_ms=?
            ORDER BY rank_no""", (row["t"],)).fetchall()
        return [json.loads(value["row_json"]) for value in values]

    def heartbeat(self, component: str, timestamp_ms: int, state: str,
                  details: dict | None = None) -> None:
        with self.transaction() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO heartbeats
                (component,timestamp_ms,state,details_json) VALUES (?,?,?,?)""",
                (component, int(timestamp_ms), state, _json(details or {})))

    def record_metrics(self, timestamp_ms: int, values: dict[str, float],
                       labels: dict | None = None) -> None:
        encoded_labels = _json(labels or {})
        with self.transaction() as conn:
            conn.executemany(
                """INSERT OR REPLACE INTO metrics
                (name,timestamp_ms,value,labels_json) VALUES (?,?,?,?)""",
                [(str(name), int(timestamp_ms), float(value), encoded_labels)
                 for name, value in values.items()])

    def set_runtime_state(self, key: str, timestamp_ms: int,
                          payload: dict) -> None:
        with self.transaction() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO runtime_state
                (state_key,payload_json,updated_ms) VALUES (?,?,?)""",
                (str(key), _json(payload), int(timestamp_ms)))

    def runtime_state(self, key: str) -> dict | None:
        row = self.connection.execute(
            "SELECT payload_json FROM runtime_state WHERE state_key=?",
            (str(key),)).fetchone()
        return (
            None if row is None else json.loads(row["payload_json"]))

    def health(self) -> dict:
        quick = self.connection.execute("PRAGMA quick_check").fetchone()[0]
        counts = {}
        for table in ("events", "features", "rankings", "decisions",
                      "positions", "fills", "model_registry", "metrics",
                      "runtime_state"):
            counts[table] = self.connection.execute(
                f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        return {"sqlite": quick, "counts": counts}


class CriticalEvidence:
    """The only durable channel for order/reconcile/kill/promotion evidence."""
    def __init__(self, root: Path) -> None:
        root = Path(root)
        self.journal = HashChainJournal(root / "critical-evidence.jsonl")
        self.checkpoint = CheckpointStore13(root / "checkpoint.json")

    def append(self, kind: str, payload: dict) -> dict:
        return self.journal.append(kind, payload)

    def write_checkpoint(self, state: dict) -> None:
        self.checkpoint.write({
            "schema": "b20-checkpoint-v1",
            "journal_last_sha256": self.journal.last_hash,
            "state": state,
        })

    def recover(self) -> dict | None:
        document = self.checkpoint.read()
        if document is None:
            return None
        chain = self.journal.verify_chain()
        if not chain["ok"]:
            raise StorageError("critical evidence hash chain is invalid")
        target = document.get("journal_last_sha256")
        anchored = (
            target == chain["last_sha256"]
            or any(
                row.get("record_sha256") == target
                for row in self.journal.iter_records()))
        if not anchored:
            raise StorageError("checkpoint is not anchored to critical evidence")
        return document["state"]
