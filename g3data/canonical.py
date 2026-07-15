"""Serialización canónica y modelo de tres hashes (DATA-009).

- `source_byte_hash`: SHA-256 de los bytes raw exactos.
- `normalized_logical_hash`: SHA-256 de registros normalizados en forma canónica,
  EXCLUYENDO `ingested_at` y metadata operativa no determinista.
- `artifact_byte_hash`: SHA-256 de los bytes exactos del artefacto serializado.

Forma canónica: JSON por línea, claves ordenadas, sin espacios, `ensure_ascii`,
LF, decimales como strings exactos. Cross-platform por construcción.
"""
from __future__ import annotations

import hashlib
import json
import os
from decimal import Decimal
from pathlib import Path

OPERATIONAL_FIELDS = frozenset({"ingested_at"})


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _jsonable(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, float):
        # floats binarios prohibidos en campos contractuales; si llegan, se
        # serializan con repr estable y el schema debe haberlos rechazado antes.
        raise TypeError("float not allowed in canonical records; use Decimal-as-string or int")
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return value


def canonical_record_line(record: dict, *, drop_operational: bool = True) -> str:
    items = {k: v for k, v in record.items() if not (drop_operational and k in OPERATIONAL_FIELDS)}
    return json.dumps(_jsonable(items), sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def normalized_logical_hash(records: list[dict]) -> str:
    h = hashlib.sha256()
    for rec in records:
        h.update(canonical_record_line(rec).encode("ascii"))
        h.update(b"\n")
    return h.hexdigest()


def write_canonical_jsonl(path: Path, records: list[dict]) -> str:
    """Escribe JSONL canónico (CON `ingested_at` si está presente) y devuelve artifact_byte_hash."""
    payload = "".join(canonical_record_line(r, drop_operational=False) + "\n" for r in records).encode("ascii")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "xb") as fh:
        fh.write(payload)
        fh.flush()
        os.fsync(fh.fileno())
    tmp.replace(path)
    return sha256_bytes(payload)


def atomic_write_text(path: Path, text: str, *, encoding: str) -> None:
    """Publica texto por temp+fsync+replace; no deja bytes parcialmente escritos."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    with open(tmp, "x", encoding=encoding, newline="\n") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    tmp.replace(path)


def read_jsonl(path: Path) -> list[dict]:
    out = []
    with open(path, "r", encoding="ascii") as fh:
        for line in fh:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out
