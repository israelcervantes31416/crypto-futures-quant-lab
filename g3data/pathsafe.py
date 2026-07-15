"""Rutas seguras: todo artefacto vive bajo una raíz permitida; sin path traversal."""
from __future__ import annotations

import re
from pathlib import Path

_SAFE_SEGMENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def safe_segment(value: str) -> str:
    if not _SAFE_SEGMENT.match(value) or ".." in value:
        raise ValueError(f"unsafe path segment: {value!r}")
    return value


def safe_join(root: Path, *segments: str) -> Path:
    path = root
    for seg in segments:
        path = path / safe_segment(seg)
    resolved = path.resolve()
    if root.resolve() not in resolved.parents and resolved != root.resolve():
        raise ValueError(f"path escapes root: {path}")
    return path
