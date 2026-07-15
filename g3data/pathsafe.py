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


def relative_posix(root: Path, path: Path) -> str:
    """Devuelve una ruta POSIX relativa y prueba que no escape ``root``."""
    root_resolved = root.resolve()
    path_resolved = path.resolve()
    try:
        return path_resolved.relative_to(root_resolved).as_posix()
    except ValueError as exc:
        raise ValueError(f"path escapes root: {path}") from exc


def resolve_under(root: Path, relative_path: str) -> Path:
    """Resuelve una ruta POSIX relativa no confiable bajo ``root``."""
    candidate = Path(relative_path)
    if candidate.is_absolute() or not candidate.parts or ".." in candidate.parts:
        raise ValueError(f"unsafe relative path: {relative_path!r}")
    resolved = (root / candidate).resolve()
    root_resolved = root.resolve()
    if resolved != root_resolved and root_resolved not in resolved.parents:
        raise ValueError(f"path escapes root: {relative_path!r}")
    return resolved
