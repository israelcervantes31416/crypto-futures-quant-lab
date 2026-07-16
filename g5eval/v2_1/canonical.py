"""Lossless canonical JSON and SHA-256 helpers for v2.1."""
from __future__ import annotations

import hashlib
import json
import math
import os
import sys
import tempfile
from dataclasses import asdict, is_dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any


class CanonicalError(ValueError):
    pass


def normalize(value: Any) -> Any:
    if is_dataclass(value):
        value = asdict(value)
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise CanonicalError("non-finite Decimal is forbidden")
        if value == 0:
            return "0"
        rendered = format(value, "f")
        if "." in rendered:
            rendered = rendered.rstrip("0").rstrip(".")
        return rendered
    if isinstance(value, float):
        if not math.isfinite(value):
            raise CanonicalError("non-finite float is forbidden")
        raise CanonicalError("float persistence is forbidden; convert to Decimal")
    if isinstance(value, dict):
        return {str(key): normalize(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [normalize(item) for item in value]
    if value is None or isinstance(value, (str, int, bool)):
        return value
    raise CanonicalError(f"unsupported canonical type: {type(value).__name__}")


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(normalize(value), sort_keys=True, separators=(",", ":"),
                       ensure_ascii=True, allow_nan=False) + "\n").encode("ascii")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def logical_hash(value: Any) -> str:
    return sha256_bytes(canonical_bytes(value))


def fsync_directory(path: Path) -> None:
    """Persist a directory entry on the frozen Windows/POSIX runtimes."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        create_file = ctypes.windll.kernel32.CreateFileW
        create_file.argtypes = [wintypes.LPCWSTR, wintypes.DWORD,
                                wintypes.DWORD, wintypes.LPVOID,
                                wintypes.DWORD, wintypes.DWORD,
                                wintypes.HANDLE]
        create_file.restype = wintypes.HANDLE
        handle = create_file(
            str(path), 0x80000000, 0x00000001 | 0x00000002, None,
            3, 0x02000000, None)
        invalid = wintypes.HANDLE(-1).value
        if handle == invalid:
            raise OSError(ctypes.get_last_error(), f"cannot open directory: {path}")
        try:
            if not ctypes.windll.kernel32.FlushFileBuffers(handle):
                error = ctypes.get_last_error()
                # Windows filesystems commonly reject FlushFileBuffers on a
                # directory handle. Renames use MOVEFILE_WRITE_THROUGH below;
                # every file itself is fsync'd before that durable rename.
                if error not in (0, 1, 5, 50):
                    raise OSError(error, f"cannot flush directory: {path}")
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
        return
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def durable_rename(source: Path, target: Path, *, replace: bool) -> None:
    if sys.platform == "win32":
        import ctypes
        flags = 0x00000008 | (0x00000001 if replace else 0)
        if not ctypes.windll.kernel32.MoveFileExW(str(source), str(target), flags):
            error = ctypes.get_last_error()
            if error in (80, 183):
                raise FileExistsError(target)
            raise OSError(error, f"durable rename failed: {source} -> {target}")
        return
    if replace:
        os.replace(source, target)
    else:
        os.rename(source, target)
    fsync_directory(target.parent)


def atomic_write(path: Path, data: bytes, *, overwrite: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not overwrite and path.exists():
        raise FileExistsError(path)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp",
                                     dir=path.parent)
    temp_path = Path(temporary)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if overwrite:
            durable_rename(temp_path, path, replace=True)
        else:
            # link() is an atomic create-if-absent operation; unlike replace(),
            # it cannot overwrite a concurrently created target.
            os.link(temp_path, path)
            temp_path.unlink()
        fsync_directory(path.parent)
    finally:
        if temp_path.exists():
            temp_path.unlink()


def atomic_write_json(path: Path, value: Any, *, overwrite: bool = True) -> str:
    data = canonical_bytes(value)
    atomic_write(path, data, overwrite=overwrite)
    return sha256_bytes(data)
