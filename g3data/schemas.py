"""Schemas normalizados versionados (DATA-001/002/008).

Tipos: tiempos int64 epoch ms UTC; magnitudes contractuales como string
decimal exacto (nunca float binario); enteros para conteos. `record_id`
determinista e idempotente por clave lógica.
"""
from __future__ import annotations

import hashlib
import re
from decimal import Decimal, InvalidOperation

SCHEMA_VERSIONS = {
    "bars": "g3.bars.v1",
    "funding_settlement": "g3.funding_settlement.v1",
    "instrument_specs": "g3.instrument_specs.v1",
    "fee_snapshot": "g3.fee_snapshot.v1",
    "listing_evidence": "g3.listing_evidence.v1",
    "l1_sample": "g3.l1_sample.v1",
    "trades_sample": "g3.trades_sample.v1",
}

_DECIMAL_RE = re.compile(r"^-?\d+(\.\d+)?([eE][+-]?\d+)?$")

_TIME_FIELDS = ("event_time", "available_time", "ingested_at", "interval_start",
                "interval_end", "observed_at", "valid_from", "valid_to", "funding_time")

COMMON_REQUIRED = ("venue", "instrument_id", "event_time", "available_time",
                   "ingested_at", "source_version", "record_id", "schema_version",
                   "source_snapshot_id")

DATASET_REQUIRED = {
    "bars": COMMON_REQUIRED + ("interval", "interval_start", "interval_end", "open",
                               "high", "low", "close", "base_volume"),
    "funding_settlement": COMMON_REQUIRED + ("funding_time", "funding_rate"),
    "instrument_specs": COMMON_REQUIRED + ("observed_at", "valid_from", "status",
                                           "contract_type", "quote_asset", "margin_asset",
                                           "tick_size", "step_size", "min_qty", "price_precision",
                                           "quantity_precision", "filters_native"),
    "fee_snapshot": COMMON_REQUIRED + ("observed_at", "taker_rate_no_vip", "tier", "product"),
    "listing_evidence": COMMON_REQUIRED + ("observed_at", "evidence_kind", "status"),
    "l1_sample": COMMON_REQUIRED + ("bid_price", "bid_qty", "ask_price", "ask_qty"),
    "trades_sample": COMMON_REQUIRED + ("price", "qty", "trade_time", "is_buyer_maker"),
}

DECIMAL_FIELDS = {
    "bars": ("open", "high", "low", "close", "base_volume", "quote_volume"),
    "funding_settlement": ("funding_rate", "mark_price"),
    "instrument_specs": ("tick_size", "step_size", "min_qty", "max_qty", "min_notional"),
    "fee_snapshot": ("taker_rate_no_vip", "maker_rate_reference"),
    "l1_sample": ("bid_price", "bid_qty", "ask_price", "ask_qty"),
    "trades_sample": ("price", "qty"),
}


class SchemaError(ValueError):
    pass


def is_decimal_string(value) -> bool:
    if not isinstance(value, str) or not _DECIMAL_RE.match(value):
        return False
    try:
        Decimal(value)
        return True
    except InvalidOperation:
        return False


def record_id(dataset_type: str, venue: str, instrument_id: str, *key_parts) -> str:
    payload = "|".join([dataset_type, venue, instrument_id, *[str(p) for p in key_parts]])
    return hashlib.sha256(payload.encode("ascii")).hexdigest()[:32]


def validate_record(dataset_type: str, rec: dict) -> list[str]:
    errors: list[str] = []
    required = DATASET_REQUIRED.get(dataset_type)
    if required is None:
        return [f"unknown dataset_type {dataset_type}"]
    for field in required:
        if rec.get(field) is None:
            errors.append(f"missing field {field}")
    for field in _TIME_FIELDS:
        value = rec.get(field)
        if value is not None and not isinstance(value, int):
            errors.append(f"time field {field} must be int64 epoch ms, got {type(value).__name__}")
    for field in DECIMAL_FIELDS.get(dataset_type, ()):
        value = rec.get(field)
        if value is not None and not is_decimal_string(value):
            errors.append(f"field {field} must be exact decimal string, got {value!r}")
    if isinstance(rec.get("event_time"), int) and isinstance(rec.get("available_time"), int):
        if rec["available_time"] < rec["event_time"] and dataset_type in ("bars",):
            errors.append("available_time < event_time (bar cannot be available before close)")
    if rec.get("schema_version") not in (None, SCHEMA_VERSIONS.get(dataset_type)):
        errors.append(f"schema_version mismatch: {rec.get('schema_version')}")
    return errors
