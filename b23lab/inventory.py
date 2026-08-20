"""Read-only inventory of locally available public market data."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from b10alpha import download as b10_download
from b22lab.data import load_train_panel


def _utc(timestamp_ms: int | None) -> str | None:
    if timestamp_ms is None:
        return None
    return datetime.fromtimestamp(
        int(timestamp_ms) / 1000, timezone.utc).isoformat()


def _timestamp_stem(path: Path) -> int | None:
    try:
        return int(path.stem)
    except ValueError:
        return None


def _raw_feed_inventory(raw_root: Path, feed: str) -> dict:
    feed_root = raw_root / feed
    symbols = {}
    if feed_root.is_dir():
        for symbol_root in sorted(
                path for path in feed_root.iterdir() if path.is_dir()):
            pages = sorted(
                (path for path in symbol_root.glob("*.json") if path.is_file()),
                key=lambda path: (_timestamp_stem(path) is None,
                                  _timestamp_stem(path) or 0))
            stamps = [
                stamp for stamp in map(_timestamp_stem, pages)
                if stamp is not None]
            symbols[symbol_root.name] = {
                "pages": len(pages),
                "bytes": sum(path.stat().st_size for path in pages),
                "first_page_start_ms": min(stamps) if stamps else None,
                "first_page_start_utc": _utc(min(stamps)) if stamps else None,
                "last_page_start_ms": max(stamps) if stamps else None,
                "last_page_start_utc": _utc(max(stamps)) if stamps else None,
            }
    starts = [
        row["first_page_start_ms"] for row in symbols.values()
        if row["first_page_start_ms"] is not None]
    ends = [
        row["last_page_start_ms"] for row in symbols.values()
        if row["last_page_start_ms"] is not None]
    return {
        "feed": feed,
        "symbol_count": len(symbols),
        "page_count": sum(row["pages"] for row in symbols.values()),
        "bytes": sum(row["bytes"] for row in symbols.values()),
        "first_page_start_ms": min(starts) if starts else None,
        "first_page_start_utc": _utc(min(starts)) if starts else None,
        "last_page_start_ms": max(ends) if ends else None,
        "last_page_start_utc": _utc(max(ends)) if ends else None,
        "symbols": symbols,
    }


def build_inventory() -> dict:
    config = b10_download.load_config()
    source_root = b10_download.data_root(config)
    manifest_path = source_root / "dataset" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    panel = load_train_panel()
    feeds = {
        feed: _raw_feed_inventory(source_root / "raw", feed)
        for feed in ("k15", "mark15", "index15", "prem15", "funding")
    }
    train = panel.opens >= panel.evaluation_start_ms
    core_fields = (
        "open", "high", "low", "close", "volume", "quote", "count",
        "taker_buy_base", "taker_buy_quote",
    )
    enhanced_fields = (
        "mark_close", "index_close", "premium_close",
        "funding_applied", "adv_usd",
    )

    def coverage(fields):
        return {
            field: {
                "finite_fraction_train": float(np.isfinite(
                    panel.field(field)[train]).mean()),
                "finite_observations_train": int(np.isfinite(
                    panel.field(field)[train]).sum()),
            }
            for field in fields
        }

    observed_start = min(
        row["first_page_start_ms"] for row in feeds.values()
        if row["first_page_start_ms"] is not None)
    observed_end = max(
        row["last_page_start_ms"] for row in feeds.values()
        if row["last_page_start_ms"] is not None)
    years = (observed_end - observed_start) / (365.25 * 86_400_000)
    return {
        "schema": "b23-data-inventory-v1",
        "scope": "READ_ONLY_LOCAL_INVENTORY",
        "source_root": str(source_root),
        "dataset_id": panel.dataset_id,
        "manifest_sha256": panel.manifest_sha256,
        "manifest_file_sha256": hashlib.sha256(
            manifest_path.read_bytes()).hexdigest(),
        "manifest_state": manifest["state"],
        "panel": {
            "symbols": len(panel.symbols),
            "bars_including_warmup": panel.bars,
            "train_bars": int(train.sum()),
            "train_start_ms": panel.evaluation_start_ms,
            "train_start_utc": _utc(panel.evaluation_start_ms),
            "train_last_open_ms": int(panel.opens[-1]),
            "train_last_open_utc": _utc(int(panel.opens[-1])),
            "sealed_from_ms": panel.sealed_from_ms,
            "sealed_from_utc": _utc(panel.sealed_from_ms),
            "sealed_splits_opened": [],
        },
        "raw": {
            "feeds": feeds,
            "observed_filename_span_years": float(years),
            "multiyear_requirement_minimum_years": 2.0,
            "multiyear_requirement_met": bool(years >= 2.0),
            "limitation": (
                "Local raw page names cover less than two years. No backward "
                "extension was performed and sealed panel artifacts were not "
                "opened."
            ),
        },
        "core": {
            "classification": "CORE",
            "fields": list(core_fields),
            "coverage": coverage(core_fields),
            "ready_for_train_experiment": True,
        },
        "enhanced": {
            "classification": "ENHANCED",
            "fields": list(enhanced_fields),
            "coverage": coverage(enhanced_fields),
            "order_book_available": False,
            "aggtrades_available": False,
            "maker_fill_is_diagnostic_only": True,
        },
        "mainnet_authenticated": False,
        "real_money": False,
    }

