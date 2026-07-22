"""Carga focal fail-closed de barras públicas TRAIN para B6 paper local.

El loader fija una ventana pequeña del dataset analítico B34 180d y no analiza
filas VALIDATION/TEST/OOS. Los CSV completos se hashean para verificar su
identidad, pero solo se materializan las ocho primeras barras TRAIN por símbolo.
"""
from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from b2data import artifacts as art
from b34 import analytic
from b34 import extension_180d as b34ext

from .replay import ACCEPTED, ReplayBarSource, ReplayError


DATASET_ID = "b34_analytic_d2c50179e5ff5fcf61fa"
MANIFEST_SHA256 = "2d4d2f4fe12557b24e829bbc333a70042e04cd14adcf5ed0baa9d44c8b51d52c"
MANIFEST_BYTE_SIZE = 2262
SPLIT = "TRAIN"
SYMBOLS = ("BTCUSDT", "ETHUSDT")
INTERVAL = "15m"
INTERVAL_MS = 900000
START_MS = 1768780800000  # 2026-01-19T00:00:00Z
END_MS = 1768787100000  # 2026-01-19T01:45:00Z, último bar_open incluido
BARS_PER_SYMBOL = 8
DEFAULT_B34_OUTPUT_RELATIVE = Path("data/track_b/b34")
FORBIDDEN_PATH_TOKENS = ("validation", "test", "oos")

SOURCE_FILES = (
    {
        "symbol": "BTCUSDT",
        "relative_path": "bars/BTCUSDT_15m.csv",
        "sha256": "cbf91c00ede897434bd37f708f232ee1af2653b131dba67838ded81e924f8d50",
        "byte_size": 4601440,
    },
    {
        "symbol": "ETHUSDT",
        "relative_path": "bars/ETHUSDT_15m.csv",
        "sha256": "d54ad17b99daf0f1b4e7fc64ac68f194346db29114f962049e274a4fdfe2955e",
        "byte_size": 4576160,
    },
)


class PublicTrainReplayError(ReplayError):
    """La fuente pública local no satisface la identidad TRAIN fijada."""


@dataclass(frozen=True)
class PublicTrainSpec:
    dataset_id: str = DATASET_ID
    manifest_sha256: str = MANIFEST_SHA256
    split: str = SPLIT
    symbols: tuple[str, ...] = SYMBOLS
    interval: str = INTERVAL
    interval_ms: int = INTERVAL_MS
    start_ms: int = START_MS
    end_ms: int = END_MS
    bars_per_symbol: int = BARS_PER_SYMBOL


@dataclass(frozen=True)
class PublicTrainWindow:
    records: tuple[dict, ...]
    source: ReplayBarSource
    input_reference: dict
    resolved_b34_output_root: Path


CANONICAL_SPEC = PublicTrainSpec()


def _utc(timestamp_ms: int) -> str:
    return datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ")


def _validate_spec(spec: PublicTrainSpec) -> None:
    if spec.dataset_id != DATASET_ID:
        raise PublicTrainReplayError("public TRAIN dataset_id differs from canonical pin")
    if spec.manifest_sha256 != MANIFEST_SHA256:
        raise PublicTrainReplayError("public TRAIN manifest SHA-256 differs from canonical pin")
    if spec.split != SPLIT:
        raise PublicTrainReplayError("public replay is restricted to split TRAIN")
    if tuple(spec.symbols) != SYMBOLS:
        raise PublicTrainReplayError("public replay symbols differ from BTCUSDT/ETHUSDT")
    if spec.interval != INTERVAL or spec.interval_ms != INTERVAL_MS:
        raise PublicTrainReplayError("public replay interval differs from 15m")
    if (spec.start_ms != START_MS or spec.end_ms != END_MS
            or spec.bars_per_symbol != BARS_PER_SYMBOL):
        raise PublicTrainReplayError("public replay window differs from the canonical fixed window")


def _safe_path(path: Path, label: str) -> Path:
    resolved = Path(path).resolve()
    for part in resolved.parts:
        folded = part.casefold()
        if any(token in folded for token in FORBIDDEN_PATH_TOKENS):
            raise PublicTrainReplayError(
                f"{label} path contains/resolves to a forbidden VALIDATION/TEST/OOS component")
    return resolved


def _safe_relative(dataset_dir: Path, relative: str) -> Path:
    rel = Path(relative)
    if rel.is_absolute() or ".." in rel.parts:
        raise PublicTrainReplayError("public source relative path is unsafe")
    target = _safe_path(dataset_dir / rel, "public source")
    try:
        target.relative_to(dataset_dir)
    except ValueError:
        raise PublicTrainReplayError("public source escapes the analytic dataset") from None
    return target


def resolve_b34_output_root(*, root: Path,
                            b34_output_root: Path | None) -> tuple[Path, str]:
    if b34_output_root is None:
        output_root = root.resolve() / DEFAULT_B34_OUTPUT_RELATIVE
        resolution = "REPOSITORY_DEFAULT_B34_OUTPUT_ROOT"
    else:
        output_root = Path(b34_output_root)
        resolution = "EXPLICIT_B34_OUTPUT_ROOT"
    return _safe_path(output_root, "B34 output root"), resolution


def _load_object(path: Path, label: str) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise PublicTrainReplayError(f"invalid {label}: {exc}") from None
    if not isinstance(value, dict):
        raise PublicTrainReplayError(f"invalid {label}: expected object")
    return value


def _verify_manifest(dataset_dir: Path, *, root: Path,
                     spec: PublicTrainSpec) -> tuple[dict, dict, dict]:
    manifest_path = _safe_relative(dataset_dir, "analytic_manifest.json")
    if not manifest_path.is_file():
        raise PublicTrainReplayError("canonical analytic manifest is missing")
    if manifest_path.stat().st_size != MANIFEST_BYTE_SIZE:
        raise PublicTrainReplayError("canonical analytic manifest size differs")
    if art.sha256_file(manifest_path) != spec.manifest_sha256:
        raise PublicTrainReplayError("canonical analytic manifest SHA-256 differs")
    manifest = _load_object(manifest_path, "canonical analytic manifest")

    try:
        config, schema = b34ext.load_config_and_schema(root)
        configured_id = analytic.analytic_dataset_id(config, schema)
    except Exception as exc:  # noqa: BLE001 - config/schema must fail closed
        raise PublicTrainReplayError(
            f"cannot validate canonical B34 config/schema: {exc}") from None
    if configured_id != spec.dataset_id:
        raise PublicTrainReplayError("configured analytic dataset_id differs from canonical pin")
    if (config.get("decision_interval") != spec.interval
            or config.get("interval_ms") != spec.interval_ms
            or tuple(config.get("symbols", ())) != spec.symbols):
        raise PublicTrainReplayError("configured symbols/interval differ from public replay pin")
    if (manifest.get("schema") != "track-b-b34-analytic-180d-manifest-v1"
            or manifest.get("state") != "COMPLETE"
            or manifest.get("analytic_dataset_id") != spec.dataset_id
            or manifest.get("decision_interval") != spec.interval
            or manifest.get("validation_consumed") is not False
            or manifest.get("test_consumed") is not False):
        raise PublicTrainReplayError("analytic manifest metadata is incompatible or unsealed")

    listed = manifest.get("artifacts")
    if not isinstance(listed, list):
        raise PublicTrainReplayError("analytic manifest artifact list is invalid")
    artifacts: dict[str, dict] = {}
    for item in listed:
        if (not isinstance(item, dict)
                or set(item) != {"relative_path", "byte_size", "sha256"}
                or not isinstance(item.get("relative_path"), str)
                or item["relative_path"] in artifacts):
            raise PublicTrainReplayError(
                "analytic manifest artifact entry is invalid/duplicate")
        artifacts[item["relative_path"]] = item

    split_meta = artifacts.get("split_manifest.json")
    if split_meta is None:
        raise PublicTrainReplayError("split manifest is absent from analytic manifest")
    split_path = _safe_relative(dataset_dir, "split_manifest.json")
    if (not split_path.is_file()
            or split_path.stat().st_size != split_meta["byte_size"]
            or art.sha256_file(split_path) != split_meta["sha256"]):
        raise PublicTrainReplayError("split manifest hash/size differs")
    split_manifest = _load_object(split_path, "split manifest")
    return manifest, split_manifest, config


def _train_bounds(config: dict, split_manifest: dict,
                  spec: PublicTrainSpec) -> dict:
    configured = [item for item in config.get("splits", [])
                  if item.get("label") == SPLIT]
    published = [item for item in split_manifest.get("splits", [])
                 if isinstance(item, dict) and item.get("label") == SPLIT]
    if (split_manifest.get("state") != "COMPLETE"
            or len(configured) != 1 or len(published) != 1):
        raise PublicTrainReplayError(
            "TRAIN split metadata is absent, duplicated or incomplete")
    frozen = configured[0]
    observed = published[0]
    if (observed.get("start_ms") != frozen.get("start_ms")
            or observed.get("end_ms_exclusive") != frozen.get("end_ms_exclusive")
            or observed.get("bars_per_symbol") != {
                symbol: frozen.get("expected_bars_per_symbol")
                for symbol in spec.symbols}):
        raise PublicTrainReplayError("TRAIN split manifest differs from frozen config")
    window_end_exclusive = spec.end_ms + spec.interval_ms
    if not (frozen["start_ms"] <= spec.start_ms <= spec.end_ms
            and window_end_exclusive <= frozen["end_ms_exclusive"]):
        raise PublicTrainReplayError("public replay timestamps fall outside TRAIN")
    return observed


def _read_symbol_window(path: Path, *, symbol: str,
                        spec: PublicTrainSpec) -> list[dict]:
    rows: list[dict] = []
    try:
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames != analytic.ANALYTIC_COLUMNS:
                raise PublicTrainReplayError(
                    f"analytic CSV columns differ for {symbol}")
            for source_row in reader:
                try:
                    opened = int(source_row["bar_open_ms"])
                except (KeyError, TypeError, ValueError):
                    raise PublicTrainReplayError(
                        f"invalid bar_open_ms for {symbol}") from None
                if opened < spec.start_ms:
                    continue
                if len(rows) >= spec.bars_per_symbol:
                    break
                expected_open = spec.start_ms + len(rows) * spec.interval_ms
                try:
                    structural_ok = (
                        opened == expected_open
                        and int(source_row["bar_close_ms"])
                        == opened + spec.interval_ms - 1
                        and int(source_row["decision_time_ms"])
                        == opened + spec.interval_ms
                        and source_row["source_bar_count"] == "15"
                        and source_row["is_complete"] == "true"
                    )
                except (KeyError, TypeError, ValueError):
                    structural_ok = False
                if (source_row.get("symbol") != symbol
                        or source_row.get("split_label") != SPLIT
                        or not structural_ok):
                    raise PublicTrainReplayError(
                        "public TRAIN bar is duplicated, disordered, invalid "
                        f"or mislabeled for {symbol}")
                rows.append({
                    "symbol": symbol,
                    "bar_open_ms": opened,
                    "open": source_row["open"],
                    "high": source_row["high"],
                    "low": source_row["low"],
                    "close": source_row["close"],
                    "split_label": source_row["split_label"],
                })
    except OSError as exc:
        raise PublicTrainReplayError(
            f"cannot read public TRAIN bars for {symbol}: {exc}") from None
    if (len(rows) != spec.bars_per_symbol
            or rows[-1]["bar_open_ms"] != spec.end_ms):
        raise PublicTrainReplayError(
            f"fixed public TRAIN window is incomplete for {symbol}")
    return rows


def validate_public_train_records(
        records: list[dict], *,
        spec: PublicTrainSpec = CANONICAL_SPEC) -> ReplayBarSource:
    _validate_spec(spec)
    expected_total = spec.bars_per_symbol * len(spec.symbols)
    if len(records) != expected_total:
        raise PublicTrainReplayError(
            "public TRAIN window has an unexpected total bar count")
    for index in range(spec.bars_per_symbol):
        expected_open = spec.start_ms + index * spec.interval_ms
        for symbol_index, symbol in enumerate(spec.symbols):
            row = records[index * len(spec.symbols) + symbol_index]
            if (row.get("symbol") != symbol
                    or row.get("bar_open_ms") != expected_open
                    or str(row.get("split_label", "")).upper() != SPLIT):
                raise PublicTrainReplayError(
                    "public TRAIN bars are missing, duplicated, disordered "
                    "or outside TRAIN")
    source = ReplayBarSource(
        records, symbols=list(spec.symbols), interval_ms=spec.interval_ms,
        gap_tolerance_intervals=0)
    classified = list(source)
    if (len(classified) != expected_total
            or any(item.kind != ACCEPTED for item in classified)):
        reason = next(
            (item.reason_code for item in classified if item.kind != ACCEPTED),
            "COUNT")
        raise PublicTrainReplayError(
            f"public TRAIN bars failed replay validation: {reason}")
    return source


def load_public_train_window(
        *, root: Path, b34_output_root: Path | None = None,
        spec: PublicTrainSpec = CANONICAL_SPEC) -> PublicTrainWindow:
    """Verifica identidad local y carga exactamente ocho barras TRAIN/símbolo."""
    _validate_spec(spec)
    base = Path(root).resolve()
    output_root, resolution = resolve_b34_output_root(
        root=base, b34_output_root=b34_output_root)
    dataset_dir = _safe_path(
        output_root / "analytic" / spec.dataset_id, "analytic dataset")
    if not dataset_dir.is_dir():
        raise PublicTrainReplayError("canonical public TRAIN dataset is absent")

    manifest, split_manifest, config = _verify_manifest(
        dataset_dir, root=base, spec=spec)
    _train_bounds(config, split_manifest, spec)
    artifact_map = {
        item["relative_path"]: item for item in manifest["artifacts"]}

    by_symbol: dict[str, list[dict]] = {}
    source_files: list[dict] = []
    for expected in SOURCE_FILES:
        relative = expected["relative_path"]
        listed = artifact_map.get(relative)
        identity = {
            key: expected[key] for key in
            ("relative_path", "byte_size", "sha256")}
        if listed != identity:
            raise PublicTrainReplayError(
                f"source identity differs in manifest: {relative}")
        path = _safe_relative(dataset_dir, relative)
        if not path.is_file():
            raise PublicTrainReplayError(
                f"public TRAIN source file is missing: {relative}")
        if path.stat().st_size != expected["byte_size"]:
            raise PublicTrainReplayError(
                f"public TRAIN source size differs: {relative}")
        if art.sha256_file(path) != expected["sha256"]:
            raise PublicTrainReplayError(
                f"public TRAIN source SHA-256 differs: {relative}")
        by_symbol[expected["symbol"]] = _read_symbol_window(
            path, symbol=expected["symbol"], spec=spec)
        source_files.append(dict(expected))

    if set(by_symbol) != set(spec.symbols):
        raise PublicTrainReplayError(
            "one or more required public TRAIN symbols are absent")
    records = [
        by_symbol[symbol][index]
        for index in range(spec.bars_per_symbol) for symbol in spec.symbols]
    source = validate_public_train_records(records, spec=spec)
    expected_total = spec.bars_per_symbol * len(spec.symbols)
    reference = {
        "schema": "track-b-b6-paper-input-reference-v1",
        "source_kind": "PUBLIC_LOCAL_TRAIN_BARS",
        "public_real_bars_used": True,
        "builtin_fixture_used": False,
        "dataset_id": spec.dataset_id,
        "manifest_sha256": spec.manifest_sha256,
        "split": spec.split,
        "symbols": list(spec.symbols),
        "interval": spec.interval,
        "interval_ms": spec.interval_ms,
        "start_timestamp_utc": _utc(spec.start_ms),
        "end_timestamp_utc": _utc(spec.end_ms),
        "bars_per_symbol": spec.bars_per_symbol,
        "total_bars": expected_total,
        "source_relative": f"analytic/{spec.dataset_id}",
        "source_files": source_files,
        "data_root_resolution": resolution,
        "input_content_sha256": source.content_sha256(),
    }
    return PublicTrainWindow(
        records=tuple(records), source=source, input_reference=reference,
        resolved_b34_output_root=output_root)
