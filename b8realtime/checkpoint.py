"""Checkpoint B8 atómico, recuperable y libre de secretos."""
from __future__ import annotations

import json
from pathlib import Path

from b2data import artifacts as art

from .journal import redact

SCHEMA = "track-b-b8-realtime-checkpoint-v1"


class CheckpointError(RuntimeError):
    pass


class CheckpointStore:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def write(self, state: dict) -> None:
        document = {"schema": SCHEMA, **redact(state)}
        text = json.dumps(document, sort_keys=True, ensure_ascii=True,
                          separators=(",", ":"))
        if "[REDACTED]" in text:
            raise CheckpointError("checkpoint attempted to contain sensitive fields")
        art.atomic_replace_json(self.path, document)

    def read(self) -> dict | None:
        if not self.path.exists():
            return None
        try:
            document = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError) as exc:
            raise CheckpointError(f"checkpoint corrupt: {type(exc).__name__}") from None
        if not isinstance(document, dict) or document.get("schema") != SCHEMA:
            raise CheckpointError("checkpoint schema invalid")
        return document
