"""Journal JSONL append-only con cadena de hash SHA-256 verificable.

Cada línea es JSON canónico con ``sequence_number``, ``previous_event_hash``,
el evento y ``event_hash`` = SHA-256 del contenido canónico (secuencia + hash
previo + evento). No se mutan líneas previas; la cadena es verificable de forma
independiente. Escritura durable (append + flush + fsync).
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from b2data import artifacts as art

from .events import EngineEvent

GENESIS_HASH = "0" * 64


class JournalError(RuntimeError):
    pass


def compute_event_hash(sequence_number: int, previous_event_hash: str, event: dict) -> str:
    payload = {
        "sequence_number": sequence_number,
        "previous_event_hash": previous_event_hash,
        "event": event,
    }
    return art.sha256_bytes(art.canonical_json_bytes(payload))


class Journal:
    """Escritor/lector append-only del journal de una corrida."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._sequence = 0
        self._last_hash = GENESIS_HASH

    @property
    def sequence(self) -> int:
        return self._sequence

    @property
    def last_hash(self) -> str:
        return self._last_hash

    def attach(self, sequence: int, last_hash: str) -> None:
        """Reanuda la cadena tras recuperación: los nuevos appends continúan aquí."""
        self._sequence = int(sequence)
        self._last_hash = last_hash

    def _line_bytes(self, sequence_number: int, previous_event_hash: str,
                    event: dict, event_hash: str) -> bytes:
        record = {
            "sequence_number": sequence_number,
            "previous_event_hash": previous_event_hash,
            "event": event,
            "event_hash": event_hash,
        }
        return json.dumps(record, sort_keys=True, ensure_ascii=True,
                          separators=(",", ":")).encode("ascii") + b"\n"

    def append(self, event: EngineEvent) -> dict:
        record = event.to_record()
        sequence_number = self._sequence + 1
        previous = self._last_hash
        event_hash = compute_event_hash(sequence_number, previous, record)
        line = self._line_bytes(sequence_number, previous, record, event_hash)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "ab") as stream:
            stream.write(line)
            stream.flush()
            os.fsync(stream.fileno())
        self._sequence = sequence_number
        self._last_hash = event_hash
        return {
            "sequence_number": sequence_number,
            "previous_event_hash": previous,
            "event": record,
            "event_hash": event_hash,
        }

    @staticmethod
    def read_all(path: Path) -> list[dict]:
        try:
            lines = Path(path).read_text(encoding="utf-8").splitlines()
            return [json.loads(line) for line in lines if line]
        except (OSError, UnicodeError, ValueError) as exc:
            raise JournalError(f"journal cannot be decoded: {exc}") from None

    @staticmethod
    def verify_chain(path: Path) -> list[dict]:
        """Verifica secuencia creciente y cadena de hash; devuelve las entradas."""
        entries = Journal.read_all(path)
        previous = GENESIS_HASH
        for index, entry in enumerate(entries, start=1):
            if entry.get("sequence_number") != index:
                raise JournalError(f"journal sequence break at line {index}")
            if entry.get("previous_event_hash") != previous:
                raise JournalError(f"journal previous-hash mismatch at line {index}")
            recomputed = compute_event_hash(index, previous, entry.get("event"))
            if recomputed != entry.get("event_hash"):
                raise JournalError(f"journal event-hash mismatch at line {index}")
            previous = entry["event_hash"]
        return entries
