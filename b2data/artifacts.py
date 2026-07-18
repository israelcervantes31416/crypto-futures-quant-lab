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

from . import history as hist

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


def atomic_create_bytes(path: Path, data: bytes) -> None:
    """Escritura atómica inmutable: un target existente es conflicto."""
    if path.exists():
        raise RunConflictError(f"artifact already exists (overwrite not allowed): {path.name}")
    atomic_write_bytes(path, data)


def atomic_replace_json(path: Path, obj) -> None:
    """Reemplazo atómico reservado a estado mutable (progress/report)."""
    atomic_write_bytes(path, canonical_json_bytes(obj))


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


# --------------------------------------------------------------------------- #
# Dataset histórico B2.2: páginas raw inmutables + progress reanudable
# --------------------------------------------------------------------------- #
HISTORY_PROGRESS_NAME = "progress.json"
HISTORY_REPORT_NAME = "continuity_report.json"
HISTORY_MANIFEST_NAME = "dataset_manifest.json"
HISTORY_PROGRESS_SCHEMA = "track_b.b2_history_progress.v1"
HISTORY_REPORT_SCHEMA = "track_b.b2_history_continuity.v1"
HISTORY_MANIFEST_SCHEMA = "track_b.b2_history_dataset_manifest.v1"


def history_dataset_id(config: dict) -> str:
    """ID determinista sin reloj, usuario ni ruta local."""
    identity = {
        "venue": config["venue"],
        "symbols": config["symbols"],
        "interval": config["interval"],
        "start_utc": config["start_utc"],
        "end_utc_exclusive": config["end_utc_exclusive"],
        "schema_version": config["schema_version"],
        "config_contract": "track_b_b2_history",
    }
    return "b2_history_" + sha256_bytes(canonical_json_bytes(identity))[:20]


def _safe_relative_path(root: Path, relative: str) -> Path:
    candidate = Path(relative)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise ArtifactError(f"unsafe relative artifact path: {relative!r}")
    target = root.joinpath(*candidate.parts)
    try:
        target.resolve().relative_to(root.resolve())
    except ValueError:
        raise ArtifactError(f"artifact path escapes dataset: {relative!r}") from None
    return target


def _allowed_weight_headers(headers: dict) -> dict:
    result = {}
    for key, value in (headers or {}).items():
        lowered = str(key).lower()
        if not (lowered.startswith("x-mbx-used-weight") or lowered == "retry-after"):
            raise ArtifactError(f"non-allowlisted response header: {lowered}")
        result[lowered] = str(value)
    return result


class HistoryDatasetStore:
    """Persistencia local reanudable; no contiene transporte ni rellena datos."""

    def __init__(self, output_root: Path, config: dict):
        self.output_root = Path(output_root).resolve()
        self.config = config
        self.dataset_id = history_dataset_id(config)
        self.dataset_dir = self.output_root / "history" / self.dataset_id
        self.progress_path = self.dataset_dir / HISTORY_PROGRESS_NAME
        self.report_path = self.dataset_dir / HISTORY_REPORT_NAME
        self.manifest_path = self.dataset_dir / HISTORY_MANIFEST_NAME
        self.config_sha256 = sha256_bytes(canonical_json_bytes(config))

    def _initial_progress(self) -> dict:
        return {
            "schema": HISTORY_PROGRESS_SCHEMA,
            "schema_version": self.config["schema_version"],
            "dataset_id": self.dataset_id,
            "config_sha256": self.config_sha256,
            "state": "IN_PROGRESS",
            "controls": {},
            "symbols": {symbol: {"pages": []} for symbol in self.config["symbols"]},
        }

    def load_progress(self) -> dict:
        if not self.progress_path.exists():
            return self._initial_progress()
        try:
            progress = json.loads(self.progress_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            raise ArtifactError(f"invalid progress.json: {exc}") from None
        expected = self._initial_progress()
        for key in ("schema", "schema_version", "dataset_id", "config_sha256", "state"):
            if progress.get(key) != expected[key]:
                raise ArtifactError(f"progress metadata incompatible: {key}")
        if set(progress.get("symbols", {})) != set(self.config["symbols"]):
            raise ArtifactError("progress metadata incompatible: symbols")
        if not isinstance(progress.get("controls"), dict):
            raise ArtifactError("progress controls must be an object")
        for symbol in self.config["symbols"]:
            entry = progress["symbols"].get(symbol)
            if not isinstance(entry, dict) or not isinstance(entry.get("pages"), list):
                raise ArtifactError(f"progress pages invalid for {symbol}")
        return progress

    def write_progress(self, progress: dict) -> None:
        self.dataset_dir.mkdir(parents=True, exist_ok=True)
        if progress.get("state") == "COMPLETE":
            raise ArtifactError("progress.json cannot declare COMPLETE")
        atomic_replace_json(self.progress_path, progress)

    def record_control(self, progress: dict, *, name: str, body: bytes,
                       endpoint: str, path: str, params: dict, http_status: int,
                       receipt_time_ms: int, rate_weight_headers: dict,
                       record_count: int | None = None) -> None:
        if name not in ("server_time.raw.json", "exchange_info.raw.json"):
            raise ArtifactError(f"unexpected history control artifact: {name}")
        target = self.dataset_dir / name
        atomic_create_bytes(target, body)
        progress["controls"][name] = {
            "relative_path": name,
            "sha256": sha256_file(target),
            "byte_size": len(body),
            "endpoint": endpoint,
            "method": "GET",
            "path": path,
            "params": dict(params),
            "http_status": int(http_status),
            "receipt_time_ms": int(receipt_time_ms),
            "rate_weight_headers": _allowed_weight_headers(rate_weight_headers),
            "record_count": record_count,
        }
        self.write_progress(progress)

    def read_verified_control(self, progress: dict, name: str) -> bytes | None:
        metadata = progress.get("controls", {}).get(name)
        if metadata is None:
            return None
        if metadata.get("relative_path") != name:
            raise ArtifactError(f"control metadata incompatible: {name}")
        target = _safe_relative_path(self.dataset_dir, name)
        if not target.is_file():
            raise ArtifactError(f"missing control artifact: {name}")
        if sha256_file(target) != metadata.get("sha256"):
            raise ArtifactError(f"control hash mismatch: {name}")
        body = target.read_bytes()
        if len(body) != metadata.get("byte_size"):
            raise ArtifactError(f"control byte size mismatch: {name}")
        return body

    def record_page(self, progress: dict, *, symbol: str, sequence: int,
                    body: bytes, bars: list[dict], request: dict,
                    http_status: int, receipt_time_ms: int,
                    rate_weight_headers: dict) -> dict:
        if symbol not in self.config["symbols"] or not bars:
            raise ArtifactError("cannot record an empty or unauthorized historical page")
        first_open = bars[0]["open_time"]
        last_open = bars[-1]["open_time"]
        relative = f"pages/{symbol}/{sequence:05d}_{first_open}_{last_open}.raw.json"
        target = _safe_relative_path(self.dataset_dir, relative)
        atomic_create_bytes(target, body)
        metadata = {
            "symbol": symbol,
            "sequence": sequence,
            "relative_path": relative,
            "sha256": sha256_file(target),
            "byte_size": len(body),
            "record_count": len(bars),
            "first_open_ms": first_open,
            "last_open_ms": last_open,
            "method": "GET",
            "path": "/fapi/v1/klines",
            "params": dict(request),
            "http_status": int(http_status),
            "receipt_time_ms": int(receipt_time_ms),
            "rate_weight_headers": _allowed_weight_headers(rate_weight_headers),
        }
        progress["symbols"][symbol]["pages"].append(metadata)
        self.write_progress(progress)
        return metadata

    def verified_symbol_pages(self, progress: dict, symbol: str,
                              window: hist.HistoryWindow) -> tuple[list[dict], list[dict]]:
        pages = progress["symbols"][symbol]["pages"]
        verified_pages: list[dict] = []
        all_bars: list[dict] = []
        previous_last: int | None = None
        cursor = window.start_ms
        for expected_sequence, metadata in enumerate(pages, start=1):
            if metadata.get("symbol") != symbol or metadata.get("sequence") != expected_sequence:
                raise ArtifactError(f"page sequence metadata incompatible for {symbol}")
            expected_relative = (
                f"pages/{symbol}/{expected_sequence:05d}_"
                f"{metadata.get('first_open_ms')}_{metadata.get('last_open_ms')}.raw.json")
            if metadata.get("relative_path") != expected_relative:
                raise ArtifactError(f"page path metadata incompatible for {symbol} sequence {expected_sequence}")
            params = metadata.get("params")
            if not isinstance(params, dict) or params.get("symbol") != symbol:
                raise ArtifactError(f"page request metadata incompatible for {symbol}")
            if (params.get("interval") != self.config["interval"]
                    or params.get("startTime") != cursor
                    or params.get("endTime") != window.end_ms_exclusive - 1
                    or not isinstance(params.get("limit"), int)
                    or not 1 <= params["limit"] <= self.config["page_limit"]):
                raise ArtifactError(f"page request parameters incompatible for {symbol} sequence {expected_sequence}")
            target = _safe_relative_path(self.dataset_dir, expected_relative)
            if not target.is_file() or sha256_file(target) != metadata.get("sha256"):
                raise ArtifactError(f"page hash mismatch for {symbol} sequence {expected_sequence}")
            body = target.read_bytes()
            if len(body) != metadata.get("byte_size"):
                raise ArtifactError(f"page byte size mismatch for {symbol} sequence {expected_sequence}")
            try:
                rows = json.loads(body.decode("utf-8"))
            except (UnicodeDecodeError, ValueError) as exc:
                raise ArtifactError(f"invalid raw page JSON for {symbol}: {exc}") from None
            bars = hist.validate_page(rows, window=window)
            if (len(bars) != metadata.get("record_count")
                    or not bars
                    or bars[0]["open_time"] != metadata.get("first_open_ms")
                    or bars[-1]["open_time"] != metadata.get("last_open_ms")):
                raise ArtifactError(f"page content metadata mismatch for {symbol} sequence {expected_sequence}")
            if len(bars) > params["limit"] or bars[0]["open_time"] != cursor:
                raise ArtifactError(f"page cursor/count mismatch for {symbol} sequence {expected_sequence}")
            if previous_last is not None:
                hist.validate_boundary(previous_last, bars[0]["open_time"], window.interval_ms)
                hist.assert_progress(previous_last, bars[-1]["open_time"])
            previous_last = bars[-1]["open_time"]
            cursor = hist.next_start_after(previous_last, window.interval_ms)
            verified_pages.append(metadata)
            all_bars.extend(bars)
        return verified_pages, all_bars

    def write_continuity_report(self, report: dict) -> None:
        self.dataset_dir.mkdir(parents=True, exist_ok=True)
        atomic_replace_json(self.report_path, report)

    def write_complete_manifest(self, manifest: dict) -> dict:
        if self.manifest_path.exists():
            raise RunConflictError("dataset_manifest.json already exists")
        artifacts_list = []
        for path in sorted(self.dataset_dir.rglob("*")):
            if (not path.is_file() or path == self.manifest_path
                    or path.name.endswith(".part")):
                continue
            relative = path.relative_to(self.dataset_dir).as_posix()
            artifacts_list.append({
                "relative_path": relative,
                "byte_size": path.stat().st_size,
                "sha256": sha256_file(path),
            })
        document = dict(manifest)
        document["schema"] = HISTORY_MANIFEST_SCHEMA
        document["state"] = "COMPLETE"
        document["dataset_id"] = self.dataset_id
        document["artifacts"] = artifacts_list
        atomic_create_bytes(self.manifest_path, canonical_json_bytes(document))
        return document

    def verified_complete_manifest(self) -> dict | None:
        if not self.manifest_path.exists():
            return None
        try:
            manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            raise ArtifactError(f"invalid dataset_manifest.json: {exc}") from None
        if (manifest.get("schema") != HISTORY_MANIFEST_SCHEMA
                or manifest.get("state") != "COMPLETE"
                or manifest.get("dataset_id") != self.dataset_id):
            raise ArtifactError("dataset manifest metadata incompatible")
        listed = manifest.get("artifacts")
        if not isinstance(listed, list):
            raise ArtifactError("dataset manifest artifacts must be a list")
        for item in listed:
            if not isinstance(item, dict):
                raise ArtifactError("invalid dataset manifest artifact entry")
            target = _safe_relative_path(self.dataset_dir, item.get("relative_path", ""))
            if (not target.is_file() or target == self.manifest_path
                    or target.stat().st_size != item.get("byte_size")
                    or sha256_file(target) != item.get("sha256")):
                raise ArtifactError(f"dataset manifest hash mismatch: {item.get('relative_path')}")
        return manifest
