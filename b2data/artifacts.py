"""Almacenamiento local atómico, hashing SHA-256 y manifest de procedencia B2.

Neutral al track: reutiliza patrones técnicos (temp+fsync+replace, hashing de
contenido, rutas relativas seguras) sin lógica científica, estado ni nombres de
Track A. Solo biblioteca estándar.

Propiedades:
- escritura atómica (archivo temporal + fsync + replace);
- una corrida jamás se sobrescribe (fail-closed);
- SHA-256 verificado sobre los bytes exactos almacenados;
- manifest JSON estable con rutas relativas y sin secretos ni rutas absolutas.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

_SAFE_SEGMENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")

MANIFEST_NAME = "manifest.json"
MANIFEST_SCHEMA = "track_b.b2_public_rest_manifest.v1"


class ArtifactError(RuntimeError):
    """Error de almacenamiento o de integridad de artefactos."""


class RunConflictError(ArtifactError):
    """Una corrida existente nunca se sobrescribe silenciosamente."""


# --------------------------------------------------------------------------- #
# Hashing y escritura atómica
# --------------------------------------------------------------------------- #
def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def safe_segment(value: str) -> str:
    if not isinstance(value, str) or ".." in value or not _SAFE_SEGMENT.match(value):
        raise ArtifactError(f"unsafe path segment: {value!r}")
    return value


def atomic_write_bytes(path: Path, data: bytes) -> None:
    """Publica bytes por temp+fsync+replace; nunca deja bytes parciales."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    with open(tmp, "xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    tmp.replace(path)


def canonical_json_bytes(obj) -> bytes:
    return (json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=True) + "\n").encode("ascii")


def iso_utc(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def run_id_from_ms(ms: int) -> str:
    stamp = datetime.fromtimestamp(ms / 1000, tz=timezone.utc)
    return "b2_1_" + stamp.strftime("%Y%m%dT%H%M%S") + f"{ms % 1000:03d}Z"


# --------------------------------------------------------------------------- #
# Validador mínimo de JSON Schema (subconjunto Draft 2020-12, sin dependencias)
# --------------------------------------------------------------------------- #
def _type_ok(instance, declared: str) -> bool:
    if declared == "object":
        return isinstance(instance, dict)
    if declared == "array":
        return isinstance(instance, list)
    if declared == "string":
        return isinstance(instance, str)
    if declared == "integer":
        return isinstance(instance, int) and not isinstance(instance, bool)
    if declared == "number":
        return isinstance(instance, (int, float)) and not isinstance(instance, bool)
    if declared == "boolean":
        return isinstance(instance, bool)
    if declared == "null":
        return instance is None
    return True


def _has_duplicates(items: list) -> bool:
    seen = [json.dumps(item, sort_keys=True) for item in items]
    return len(set(seen)) != len(seen)


# Conjunto explícito de keywords soportadas por el validador mínimo. Incluye las
# de validación y las de metadata realmente usadas por track_b_b2_data.schema.json.
# Cualquier keyword fuera de este conjunto es fail-closed (no se ignora).
_SUPPORTED_SCHEMA_KEYWORDS = frozenset({
    # metadata / anotaciones (no restringen la instancia):
    "$schema", "$id", "title", "description",
    # validación soportada:
    "type", "const", "enum", "required", "properties", "additionalProperties",
    "items", "minItems", "maxItems", "uniqueItems", "minimum", "maximum",
    "minLength", "maxLength",
})


def _unsupported_schema_keywords(schema, path: str = "$") -> list[str]:
    """Recorre recursivamente el schema y reporta keywords/formas no soportadas.

    Fail-closed: una keyword desconocida (a cualquier nivel) o un
    `additionalProperties` distinto de `false` produce un error en vez de
    ignorarse, para que futuras restricciones no queden sin aplicar.
    """
    errors: list[str] = []
    if not isinstance(schema, dict):
        return errors
    for keyword in schema:
        if keyword not in _SUPPORTED_SCHEMA_KEYWORDS:
            errors.append(f"{path}: unsupported schema keyword {keyword!r} "
                          f"(minimal validator is fail-closed)")
    if "additionalProperties" in schema and schema["additionalProperties"] is not False:
        errors.append(f"{path}: unsupported additionalProperties form "
                      f"(only false is supported by the minimal validator)")
    if "items" in schema and not isinstance(schema["items"], dict):
        errors.append(f"{path}: unsupported items form (only a single subschema object)")
    properties = schema.get("properties")
    if isinstance(properties, dict):
        for key, subschema in properties.items():
            errors.extend(_unsupported_schema_keywords(subschema, f"{path}.properties.{key}"))
    items = schema.get("items")
    if isinstance(items, dict):
        errors.extend(_unsupported_schema_keywords(items, f"{path}.items"))
    return errors


def _validate_instance(instance, schema: dict, path: str) -> list[str]:
    errors: list[str] = []
    declared_type = schema.get("type")
    if declared_type is not None and not _type_ok(instance, declared_type):
        return [f"{path}: expected type {declared_type}, got {type(instance).__name__}"]
    if "const" in schema and instance != schema["const"]:
        errors.append(f"{path}: expected const {schema['const']!r}, got {instance!r}")
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: {instance!r} not in enum {schema['enum']}")
    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            errors.append(f"{path}: shorter than minLength {schema['minLength']}")
        if "maxLength" in schema and len(instance) > schema["maxLength"]:
            errors.append(f"{path}: longer than maxLength {schema['maxLength']}")
    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(f"{path}: below minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append(f"{path}: above maximum {schema['maximum']}")
    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errors.append(f"{path}: fewer than minItems {schema['minItems']}")
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            errors.append(f"{path}: more than maxItems {schema['maxItems']}")
        if schema.get("uniqueItems") and _has_duplicates(instance):
            errors.append(f"{path}: items are not unique")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, item in enumerate(instance):
                errors.extend(_validate_instance(item, item_schema, f"{path}[{index}]"))
    if isinstance(instance, dict):
        properties = schema.get("properties", {})
        for required in schema.get("required", []):
            if required not in instance:
                errors.append(f"{path}: missing required property {required!r}")
        if schema.get("additionalProperties") is False:
            for key in instance:
                if key not in properties:
                    errors.append(f"{path}: additional property {key!r} not allowed")
        for key, subschema in properties.items():
            if key in instance:
                errors.extend(_validate_instance(instance[key], subschema, f"{path}.{key}"))
    return errors


def validate_json_schema(instance, schema: dict, path: str = "$") -> list[str]:
    """Valida `instance` contra el subconjunto soportado de JSON Schema.

    Fail-closed: primero comprueba que el schema use solo keywords soportadas
    (ver `_SUPPORTED_SCHEMA_KEYWORDS`); una keyword desconocida a cualquier nivel
    es un error, no se ignora en silencio. Luego valida la instancia conservando:
    type (bool no cuenta como integer/number), const, enum, required,
    additionalProperties=false, arrays, uniqueItems, mínimos/máximos y longitudes.
    No soporta `$ref` (el schema es autocontenido).
    """
    errors = _unsupported_schema_keywords(schema, path)
    errors.extend(_validate_instance(instance, schema, path))
    return errors


# --------------------------------------------------------------------------- #
# Escritura de corrida (raw + manifest)
# --------------------------------------------------------------------------- #
@dataclass
class ArtifactRecord:
    name: str            # ruta relativa dentro de la corrida, p.ej. "klines/BTCUSDT_1m.raw.json"
    body: bytes
    endpoint: str
    method: str
    path: str
    params: dict
    http_status: int
    receipt_time_ms: int
    rate_weight_headers: dict = field(default_factory=dict)
    record_count: int | None = None
    first_open_time_ms: int | None = None
    last_open_time_ms: int | None = None


class ProbeRunWriter:
    """Escribe una corrida única con archivos raw y un manifest de procedencia."""

    def __init__(self, output_root: Path):
        self.output_root = Path(output_root).resolve()

    def run_dir(self, run_id: str) -> Path:
        safe_segment(run_id)
        return self.output_root / run_id

    def write(self, run_id: str, artifacts: list[ArtifactRecord], header: dict) -> dict:
        run_dir = self.run_dir(run_id)
        if run_dir.exists():
            raise RunConflictError(f"run already exists (overwrite not allowed): {run_id}")
        run_dir.mkdir(parents=True, exist_ok=False)

        manifest_artifacts: list[dict] = []
        for art in artifacts:
            parts = art.name.split("/")
            for part in parts:
                safe_segment(part)
            target = run_dir.joinpath(*parts)
            atomic_write_bytes(target, art.body)
            digest = sha256_file(target)
            if digest != sha256_bytes(art.body):
                raise RunConflictError(f"hash mismatch after write: {art.name}")
            manifest_artifacts.append({
                "name": art.name,
                "endpoint": art.endpoint,
                "method": art.method,
                "path": art.path,
                "params": art.params,
                "http_status": art.http_status,
                "byte_size": len(art.body),
                "sha256": digest,
                "record_count": art.record_count,
                "first_open_time_ms": art.first_open_time_ms,
                "last_open_time_ms": art.last_open_time_ms,
                "receipt_time_ms": art.receipt_time_ms,
                "receipt_time_iso": iso_utc(art.receipt_time_ms),
                "rate_weight_headers": art.rate_weight_headers,
            })

        manifest = dict(header)
        manifest["schema"] = MANIFEST_SCHEMA
        manifest["run_id"] = run_id
        manifest["closed_only"] = True
        manifest["artifacts"] = manifest_artifacts
        manifest_bytes = canonical_json_bytes(manifest)
        atomic_write_bytes(run_dir / MANIFEST_NAME, manifest_bytes)
        return manifest
