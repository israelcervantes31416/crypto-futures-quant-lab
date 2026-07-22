"""Journal sanitizado: secretos y material autenticado nunca se persisten."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re


SENSITIVE_KEY_RE = re.compile(
    r"(api[_-]?key|api[_-]?secret|secret|signature|listen[_-]?key|authorization|x-mbx-apikey)",
    re.IGNORECASE,
)
SENSITIVE_TEXT_RE = re.compile(
    r"(?i)(BINANCE_(?:DEMO_)?API_(?:KEY|SECRET)|X-MBX-APIKEY|signature|listenKey)\s*[:=]\s*[^\s,&]+"
)


def redact(value):
    if isinstance(value, dict):
        return {
            str(key): ("[REDACTED]" if SENSITIVE_KEY_RE.search(str(key)) else redact(item))
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, tuple):
        return [redact(item) for item in value]
    if isinstance(value, str):
        return SENSITIVE_TEXT_RE.sub(lambda match: match.group(1) + "=[REDACTED]", value)
    return value


def sanitize_exception(exc: BaseException) -> str:
    return redact(f"{type(exc).__name__}: {exc}")


class JsonlJournal:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def append(self, record: dict) -> None:
        safe = redact(record)
        data = json.dumps(safe, sort_keys=True, ensure_ascii=True,
                          separators=(",", ":"), allow_nan=False).encode("ascii") + b"\n"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "ab") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
