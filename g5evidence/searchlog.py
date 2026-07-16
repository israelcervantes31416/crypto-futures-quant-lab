"""Registro append-only de búsquedas (positivas y negativas) con hash chain.

Una búsqueda negativa no prueba inexistencia; documenta exhaustividad. El log
vive en docs/evidence/g5_point_in_time/G5_SEARCH_LOG.json como lista JSON
canónica reconstruible; su integridad se verifica por hashes encadenados.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .errors import EvidenceError
from .snapshots import canonical_json_bytes


def _entry_hash(body: dict) -> str:
    return hashlib.sha256(canonical_json_bytes(body)).hexdigest()


class SearchLog:
    def __init__(self, path: Path) -> None:
        self.path = path

    def _load(self) -> list[dict]:
        if not self.path.exists():
            return []
        return json.loads(self.path.read_text(encoding="utf-8"))

    def append(self, *, query: str, domain: str, date_utc: str,
               routes_inspected: list[str], result: str,
               limitation: str = "", snapshot_ids: list[str] | None = None) -> dict:
        entries = self._load()
        body = {
            "query": query, "domain": domain, "date_utc": date_utc,
            "routes_inspected": routes_inspected, "result": result,
            "limitation": limitation, "snapshot_ids": snapshot_ids or [],
            "previous_hash": entries[-1]["entry_hash"] if entries else None,
        }
        body["entry_hash"] = _entry_hash({k: v for k, v in body.items()
                                          if k != "entry_hash"})
        entries.append(body)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(entries, sort_keys=True, indent=1,
                                        ensure_ascii=True) + "\n", encoding="ascii")
        return body

    def verify(self) -> int:
        previous = None
        entries = self._load()
        for entry in entries:
            expected = _entry_hash({k: v for k, v in entry.items()
                                    if k != "entry_hash"})
            if entry["entry_hash"] != expected or entry["previous_hash"] != previous:
                raise EvidenceError("search log chain broken or edited")
            previous = entry["entry_hash"]
        return len(entries)
