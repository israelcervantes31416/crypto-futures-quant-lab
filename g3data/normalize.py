"""Normalización determinista raw→normalized (DATA-001..006, DATA-010).

Reglas: sin ffill/backfill/interpolación; duplicado exacto se deduplica y se
cuenta; conflicto (misma clave, payload distinto) va a quarantine y FALLA;
venues jamás se mezclan; `ingested_at` no participa del hash lógico.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .canonical import (atomic_write_text, canonical_record_line,
                        normalized_logical_hash, read_jsonl, sha256_file,
                        write_canonical_jsonl)
from .pathsafe import relative_posix, safe_join
from .schemas import SCHEMA_VERSIONS, record_id, validate_record
from .timeutil import interval_ms, iso_utc


class NormalizationConflictError(RuntimeError):
    pass


class VenueMixError(RuntimeError):
    pass


@dataclass
class NormalizeResult:
    dataset_type: str
    venue: str
    symbol: str
    interval: str | None
    records: list[dict]
    exact_duplicates_dropped: int
    conflicts: list[dict]
    source_snapshot_ids: list[str]


def _dedup(records: list[dict]) -> tuple[list[dict], int, list[dict]]:
    by_id: dict[str, dict] = {}
    dupes = 0
    conflicts: list[dict] = []
    for rec in records:
        rid = rec["record_id"]
        prev = by_id.get(rid)
        if prev is None:
            by_id[rid] = rec
            continue
        if canonical_record_line(prev) == canonical_record_line(rec):
            dupes += 1  # duplicado exacto: se descarta de forma determinista y contada
        else:
            conflicts.append({"record_id": rid, "kept": prev, "conflicting": rec})
    ordered = sorted(by_id.values(), key=lambda r: (r["event_time"], r["record_id"]))
    return ordered, dupes, conflicts


def _single_venue(records: list[dict]) -> str:
    venues = {r["venue"] for r in records}
    if len(venues) > 1:
        raise VenueMixError(f"mixed venues in one logical dataset: {sorted(venues)}")
    return next(iter(venues)) if venues else ""


def normalize_binance_klines(symbol: str, interval: str, native_rows: list[list[str]],
                             snapshot_id: str, source_version: str,
                             available_lag_ms: int, ingested_at: int) -> list[dict]:
    step = interval_ms(interval)
    out = []
    schema_version = SCHEMA_VERSIONS["bars"]
    for row in native_rows:
        open_time = int(row[0])
        close_time = int(row[6])
        interval_end = open_time + step
        rec = {
            "venue": "binance_usdm",
            "product_type": "perpetual_linear",
            "instrument_id": f"binance_usdm:{symbol}:perp",
            "symbol": symbol,
            "interval": interval,
            "interval_start": open_time,
            "interval_end": interval_end,
            "event_time": interval_end,
            "available_time": interval_end + available_lag_ms,
            "source_close_time": close_time,
            "open": row[1], "high": row[2], "low": row[3], "close": row[4],
            "base_volume": row[5], "quote_volume": row[7],
            "trade_count": int(row[8]),
            "source_snapshot_id": snapshot_id,
            "source_version": source_version,
            "ingested_at": ingested_at,
            "schema_version": schema_version,
        }
        rec["record_id"] = record_id("bars", rec["venue"], rec["instrument_id"], interval, open_time)
        out.append(rec)
    return out


def normalize_binance_funding(symbol: str, native: list[dict], snapshot_id: str,
                              source_version: str, ingested_at: int) -> list[dict]:
    out = []
    schema_version = SCHEMA_VERSIONS["funding_settlement"]
    for item in native:
        ft = int(item["fundingTime"])
        rec = {
            "venue": "binance_usdm",
            "instrument_id": f"binance_usdm:{symbol}:perp",
            "symbol": symbol,
            "funding_time": ft,
            "event_time": ft,
            # la fuente no publica available_time del settlement; se usa el propio
            # settlement como cota inferior contractual y se documenta la limitación.
            "available_time": ft,
            "funding_rate": str(item["fundingRate"]),
            "mark_price": (str(item["markPrice"]) if item.get("markPrice") not in (None, "") else None),
            "source_snapshot_id": snapshot_id,
            "source_version": source_version,
            "ingested_at": ingested_at,
            "schema_version": schema_version,
        }
        rec["record_id"] = record_id("funding_settlement", rec["venue"], rec["instrument_id"], ft)
        out.append(rec)
    return out


def normalize_binance_specs(exchange_info: dict, symbol: str, snapshot_id: str,
                            source_version: str, observed_at: int, ingested_at: int) -> list[dict]:
    schema_version = SCHEMA_VERSIONS["instrument_specs"]
    sym = next((s for s in exchange_info.get("symbols", []) if s.get("symbol") == symbol), None)
    if sym is None:
        return []
    filters = {f.get("filterType"): f for f in sym.get("filters", [])}
    price_f = filters.get("PRICE_FILTER", {})
    lot_f = filters.get("LOT_SIZE", {})
    notional_f = filters.get("MIN_NOTIONAL", {})
    onboard = sym.get("onboardDate")
    rec = {
        "venue": "binance_usdm",
        "instrument_id": f"binance_usdm:{symbol}:perp",
        "symbol": symbol,
        "event_time": observed_at,
        "observed_at": observed_at,
        "available_time": observed_at,
        # vigencia point-in-time: desde la observación; NO retroactivo (DATA contract)
        "valid_from": observed_at,
        "valid_to": None,
        "status": sym.get("status"),
        "contract_type": sym.get("contractType"),
        "quote_asset": sym.get("quoteAsset"),
        "margin_asset": sym.get("marginAsset"),
        "tick_size": str(price_f.get("tickSize")) if price_f.get("tickSize") else None,
        "step_size": str(lot_f.get("stepSize")) if lot_f.get("stepSize") else None,
        "min_qty": str(lot_f.get("minQty")) if lot_f.get("minQty") else None,
        "max_qty": str(lot_f.get("maxQty")) if lot_f.get("maxQty") else None,
        "min_notional": str(notional_f.get("notional")) if notional_f.get("notional") else None,
        "price_precision": int(sym.get("pricePrecision")),
        "quantity_precision": int(sym.get("quantityPrecision")),
        "onboard_date": int(onboard) if onboard is not None else None,
        "filters_native": filters,
        "source_snapshot_id": snapshot_id,
        "source_version": source_version,
        "ingested_at": ingested_at,
        "schema_version": schema_version,
    }
    rec["record_id"] = record_id("instrument_specs", rec["venue"], rec["instrument_id"], observed_at)
    return [rec]


def normalize_okx_specs(instruments: list[dict], inst_id: str, snapshot_id: str,
                        source_version: str, observed_at: int, ingested_at: int) -> list[dict]:
    schema_version = SCHEMA_VERSIONS["instrument_specs"]
    item = next((i for i in instruments if i.get("instId") == inst_id), None)
    if item is None:
        return []
    rec = {
        "venue": "okx_swap",
        "instrument_id": f"okx_swap:{inst_id}",
        "symbol": inst_id,
        "event_time": observed_at,
        "observed_at": observed_at,
        "available_time": observed_at,
        "valid_from": observed_at,
        "valid_to": None,
        "status": item.get("state"),
        "contract_type": item.get("instType"),
        "quote_asset": item.get("settleCcy"),
        "margin_asset": item.get("settleCcy"),
        "tick_size": item.get("tickSz"),
        "step_size": item.get("lotSz"),
        "min_qty": item.get("minSz"),
        "max_qty": None,
        "min_notional": None,
        "price_precision": len(item.get("tickSz", "0").split(".")[-1]) if "." in item.get("tickSz", "0") else 0,
        "quantity_precision": len(item.get("lotSz", "0").split(".")[-1]) if "." in item.get("lotSz", "0") else 0,
        "onboard_date": int(item["listTime"]) if item.get("listTime") else None,
        "contract_multiplier": item.get("ctVal"),
        "filters_native": item,
        "source_snapshot_id": snapshot_id,
        "source_version": source_version,
        "ingested_at": ingested_at,
        "schema_version": schema_version,
    }
    rec["record_id"] = record_id("instrument_specs", rec["venue"], rec["instrument_id"], observed_at)
    return [rec]


def finalize_dataset(dataset_type: str, records: list[dict]) -> NormalizeResult:
    venue = _single_venue(records)
    ordered, dupes, conflicts = _dedup(records)
    errors: list[str] = []
    for rec in ordered:
        errors.extend(f"{rec.get('record_id')}: {e}" for e in validate_record(dataset_type, rec))
    if errors:
        raise ValueError("schema validation failed: " + "; ".join(errors[:10]))
    symbols = {r["symbol"] for r in ordered}
    intervals = {r.get("interval") for r in ordered}
    return NormalizeResult(
        dataset_type=dataset_type, venue=venue,
        symbol=next(iter(symbols)) if len(symbols) == 1 else "MULTI",
        interval=next(iter(intervals)) if len(intervals) == 1 else None,
        records=ordered, exact_duplicates_dropped=dupes, conflicts=conflicts,
        source_snapshot_ids=sorted({r["source_snapshot_id"] for r in ordered}),
    )


def write_normalized(data_root: Path, result: NormalizeResult, run_id: str,
                     quarantine_on_conflict: bool = True) -> dict:
    base = safe_join(data_root, "normalized", result.venue, result.dataset_type, result.symbol)
    name = f"{result.symbol}.{result.interval or 'na'}.{result.dataset_type}"
    if result.conflicts:
        qdir = safe_join(data_root, "quarantine", result.venue, result.dataset_type)
        qdir.mkdir(parents=True, exist_ok=True)
        qpath = qdir / f"{name}.conflicts.json"
        qpath.write_text(json.dumps(result.conflicts, sort_keys=True, indent=1, default=str),
                         encoding="utf-8")
        if quarantine_on_conflict:
            raise NormalizationConflictError(
                f"{len(result.conflicts)} key conflicts quarantined at {qpath}")
    artifact_path = base / f"{name}.jsonl"
    artifact_rel = relative_posix(data_root, artifact_path)
    logical = normalized_logical_hash(result.records)
    mpath_existing = artifact_path.with_suffix(".manifest.json")
    expected_byte_hash = None
    if artifact_path.exists():
        expected_byte_hash = sha256_file(artifact_path)
        existing_records = read_jsonl(artifact_path)
        existing_logical = normalized_logical_hash(existing_records)
        if existing_logical != logical:
            raise FileExistsError(
                f"normalized artifact exists with different logical hash (revision requires new version): {artifact_path}")
    else:
        expected_byte_hash = write_canonical_jsonl(artifact_path, result.records)
    manifest = {
        "schema": "g3.normalized_manifest.v1",
        "run_id": run_id,
        "venue": result.venue,
        "dataset_type": result.dataset_type,
        "symbol": result.symbol,
        "interval": result.interval,
        "path": artifact_rel,
        "record_count": len(result.records),
        "exact_duplicates_dropped": result.exact_duplicates_dropped,
        "conflict_count": len(result.conflicts),
        "source_snapshot_ids": result.source_snapshot_ids,
        "normalized_logical_hash": logical,
        "artifact_byte_hash": expected_byte_hash,
        "schema_version": SCHEMA_VERSIONS[result.dataset_type],
        "min_event_time": result.records[0]["event_time"] if result.records else None,
        "max_event_time": result.records[-1]["event_time"] if result.records else None,
    }
    mpath = artifact_path.with_suffix(".manifest.json")
    if mpath.exists():
        previous = json.loads(mpath.read_text(encoding="ascii"))
        stable_fields = set(manifest) - {"run_id"}
        drift = sorted(field for field in stable_fields if previous.get(field) != manifest[field])
        if drift:
            raise ValueError(f"normalized manifest drift ({drift}): {mpath}")
        if sha256_file(artifact_path) != previous["artifact_byte_hash"]:
            raise ValueError(f"normalized artifact hash mismatch: {artifact_path}")
        return previous
    atomic_write_text(
        mpath,
        json.dumps(manifest, sort_keys=True, indent=1, ensure_ascii=True) + "\n",
        encoding="ascii",
    )
    return manifest
