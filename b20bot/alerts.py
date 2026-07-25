"""Local alerts with optional adapters disabled when unconfigured."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path


class AlertManager:
    def __init__(self, path: Path, *, adapters=None,
                 now_ms=None) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.adapters = list(adapters or [])
        self.now_ms = now_ms or (
            lambda: time.time_ns() // 1_000_000)

    def emit(self, severity: str, code: str, message: str,
             details: dict | None = None) -> dict:
        record = {
            "timestamp_ms": int(self.now_ms()),
            "severity": str(severity), "code": str(code),
            "message": str(message), "details": details or {}}
        with open(self.path, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(record, sort_keys=True) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        for adapter in self.adapters:
            if getattr(adapter, "configured", False):
                adapter.send(record)
        return record

    def latest(self, limit=100) -> list[dict]:
        if not self.path.is_file():
            return []
        lines = self.path.read_text(
            encoding="utf-8").splitlines()[-int(limit):]
        return [json.loads(line) for line in lines if line.strip()]
