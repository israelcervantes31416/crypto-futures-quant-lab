"""Causal B9 TRAIN dataset: verified B34 analytic + aggTrades microstructure.

Fail-closed: dataset identities and manifest SHA-256 are checked against the
frozen B9 config before any row is consumed. Only the TRAIN split is loaded;
VALIDATION/TEST rows are never materialised here.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from b2data import artifacts as b2art
from b34 import extension_180d as b34ext

CONFIG_RELATIVE = "configs/track_b/b9_systematic_predictive_v1.0.json"
SCHEMA_RELATIVE = "schemas/track_b_b9_systematic_predictive.schema.json"

AGG_COLUMNS_REQUIRED = {
    "minute_open_ms", "symbol", "total_base_qty", "total_quote_qty",
    "taker_buy_base_qty", "taker_sell_base_qty", "close",
}


class B9DataError(RuntimeError):
    pass


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def default_b34_output_root(base: Path) -> Path:
    return (base / "data/track_b/b34").resolve()


def default_aggtrades_root() -> Path:
    env = os.environ.get("AGGTRADES_DATA_ROOT")
    if env:
        return Path(env).resolve()
    return (Path.home() / "TradingData" / "crypto-futures-quant-lab-data").resolve()


def _load_object(path: Path, label: str) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise B9DataError(f"invalid {label}: {exc}") from None
    if not isinstance(value, dict):
        raise B9DataError(f"invalid {label}: expected object")
    return value


def load_config(root: Path | None = None) -> dict:
    base = (root or repo_root()).resolve()
    config = _load_object(base / CONFIG_RELATIVE, "B9 config")
    schema = _load_object(base / SCHEMA_RELATIVE, "B9 schema")
    errors = b2art.validate_json_schema(config, schema)
    if errors:
        raise B9DataError("B9 config/schema mismatch: " + "; ".join(errors[:5]))
    return config


@dataclass
class SymbolData:
    symbol: str
    opens: np.ndarray          # int64 bar_open_ms
    t_open: np.ndarray
    t_high: np.ndarray
    t_low: np.ndarray
    t_close: np.ndarray
    volume: np.ndarray
    quote_volume: np.ndarray
    trade_count: np.ndarray
    mark_open: np.ndarray
    mark_high: np.ndarray
    mark_low: np.ndarray
    mark_close: np.ndarray
    basis: np.ndarray
    funding: np.ndarray
    agg_base: np.ndarray
    agg_quote: np.ndarray
    taker_buy: np.ndarray
    taker_sell: np.ndarray
    rows: list                 # raw TRAIN analytic dicts (for the backtester)

    @property
    def n(self) -> int:
        return int(self.opens.size)


def _verify_aggtrades_dir(config: dict, aggtrades_root: Path) -> Path:
    dataset_id = config["data"]["aggtrades_dataset_id"]
    dataset_dir = (Path(aggtrades_root) / "track_b" / "b2" / "aggtrades"
                   / "datasets" / dataset_id)
    manifest_path = dataset_dir / "aggtrades_manifest.json"
    if not manifest_path.is_file():
        raise B9DataError("aggTrades manifest missing")
    digest = b2art.sha256_file(manifest_path)
    if digest != config["data"]["aggtrades_manifest_sha256"]:
        raise B9DataError("aggTrades manifest SHA-256 differs from B9 freeze")
    manifest = _load_object(manifest_path, "aggTrades manifest")
    if (manifest.get("dataset_id") != dataset_id
            or manifest.get("state") != "COMPLETE"):
        raise B9DataError("aggTrades manifest ID/state incompatible")
    return dataset_dir


def _load_agg_15m(symbol: str, dataset_dir: Path, config: dict) -> dict:
    data = config["data"]
    start = data["train_start_ms"]
    end = data["train_end_ms_exclusive"]
    minute_ms = data["source_interval_ms"]
    per_bar = data["source_bars_per_decision_bar"]
    interval = data["interval_ms"]
    n_bars = data["expected_train_bars_per_symbol"]
    csv_path = dataset_dir / "microstructure" / f"{symbol}_1m.csv"
    total_base = np.zeros(n_bars, dtype=np.float64)
    total_quote = np.zeros(n_bars, dtype=np.float64)
    taker_buy = np.zeros(n_bars, dtype=np.float64)
    taker_sell = np.zeros(n_bars, dtype=np.float64)
    minute_count = np.zeros(n_bars, dtype=np.int64)
    expected_minute = start
    consumed = 0
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or not AGG_COLUMNS_REQUIRED <= set(reader.fieldnames):
            raise B9DataError(f"aggTrades 1m columns incompatible for {symbol}")
        for row in reader:
            m = int(row["minute_open_ms"])
            if m < start:
                continue
            if m >= end:
                break
            if row.get("symbol") != symbol:
                raise B9DataError(f"aggTrades symbol mismatch for {symbol}")
            if m != expected_minute:
                raise B9DataError(f"aggTrades minutes not contiguous for {symbol} at {m}")
            bar = (m - start) // interval
            tb = float(row["total_base_qty"]); tq = float(row["total_quote_qty"])
            bb = float(row["taker_buy_base_qty"]); ss = float(row["taker_sell_base_qty"])
            for value in (tb, tq, bb, ss):
                if not math.isfinite(value) or value < 0:
                    raise B9DataError("aggTrades value not finite non-negative")
            total_base[bar] += tb; total_quote[bar] += tq
            taker_buy[bar] += bb; taker_sell[bar] += ss
            minute_count[bar] += 1
            expected_minute += minute_ms
            consumed += 1
    if consumed != n_bars * per_bar:
        raise B9DataError(f"aggTrades TRAIN minute count differs for {symbol}: {consumed}")
    if not np.all(minute_count == per_bar):
        raise B9DataError(f"aggTrades 15m bar not backed by 15 minutes for {symbol}")
    return {"total_base": total_base, "total_quote": total_quote,
            "taker_buy": taker_buy, "taker_sell": taker_sell}


def _train_rows(rows: list, symbol: str, config: dict) -> list:
    start = config["data"]["train_start_ms"]
    interval = config["data"]["interval_ms"]
    expected = config["data"]["expected_train_bars_per_symbol"]
    train = [row for row in rows if row["split_label"] == "TRAIN"]
    if len(train) != expected:
        raise B9DataError(f"TRAIN bar count differs from freeze for {symbol}: {len(train)}")
    for i, row in enumerate(train):
        if row["symbol"] != symbol:
            raise B9DataError("TRAIN row symbol mismatch")
        opened = int(row["bar_open_ms"])
        if opened != start + i * interval:
            raise B9DataError("TRAIN rows are not contiguous and ordered")
        if int(row["decision_time_ms"]) != opened + interval:
            raise B9DataError("TRAIN decision timestamp incompatible")
    return train


def _symbol_arrays(symbol: str, train: list, agg: dict) -> SymbolData:
    n = len(train)
    fields = ("open", "high", "low", "close", "volume", "quote_volume",
              "mark_open", "mark_high", "mark_low", "mark_close",
              "basis_close", "funding_rate_applied")
    cols = {name: np.empty(n, dtype=np.float64) for name in fields}
    opens = np.empty(n, dtype=np.int64)
    trade_count = np.empty(n, dtype=np.float64)
    for i, row in enumerate(train):
        opens[i] = int(row["bar_open_ms"])
        for name in fields:
            cols[name][i] = float(row[name])
        trade_count[i] = float(row["trade_count"])
    for name in ("open", "high", "low", "close", "mark_open", "mark_high",
                 "mark_low", "mark_close"):
        if not np.all(np.isfinite(cols[name])) or not np.all(cols[name] > 0):
            raise B9DataError(f"{symbol} {name} not finite positive")
    return SymbolData(
        symbol=symbol, opens=opens,
        t_open=cols["open"], t_high=cols["high"], t_low=cols["low"], t_close=cols["close"],
        volume=cols["volume"], quote_volume=cols["quote_volume"], trade_count=trade_count,
        mark_open=cols["mark_open"], mark_high=cols["mark_high"],
        mark_low=cols["mark_low"], mark_close=cols["mark_close"],
        basis=cols["basis_close"], funding=cols["funding_rate_applied"],
        agg_base=agg["total_base"], agg_quote=agg["total_quote"],
        taker_buy=agg["taker_buy"], taker_sell=agg["taker_sell"], rows=train)


def load_train(config: dict | None = None, *, root: Path | None = None,
               b34_output_root: Path | None = None,
               aggtrades_root: Path | None = None) -> dict:
    """Verify identities and load per-symbol TRAIN arrays + lineage."""
    base = (root or repo_root()).resolve()
    config = config or load_config(base)
    b34_root = Path(b34_output_root) if b34_output_root else default_b34_output_root(base)
    agg_root = Path(aggtrades_root) if aggtrades_root else default_aggtrades_root()

    verified = b34ext.verify(output_root=b34_root, root=base)
    if (verified["analytic_dataset_id"] != config["data"]["analytic_dataset_id"]
            or verified["manifest_sha256"] != config["data"]["analytic_manifest_sha256"]):
        raise B9DataError("verified B34 analytic identity differs from B9 freeze")
    agg_dir = _verify_aggtrades_dir(config, agg_root)

    data: dict[str, SymbolData] = {}
    for symbol in config["data"]["symbols"]:
        train = _train_rows(verified["rows_by_symbol"][symbol], symbol, config)
        agg = _load_agg_15m(symbol, agg_dir, config)
        data[symbol] = _symbol_arrays(symbol, train, agg)
    lineage = {
        "analytic_dataset_id": verified["analytic_dataset_id"],
        "analytic_manifest_sha256": verified["manifest_sha256"],
        "aggtrades_dataset_id": config["data"]["aggtrades_dataset_id"],
        "aggtrades_manifest_sha256": config["data"]["aggtrades_manifest_sha256"],
        "economic_split": "TRAIN",
        "symbols": list(config["data"]["symbols"]),
        "interval_ms": config["data"]["interval_ms"],
        "train_start_ms": config["data"]["train_start_ms"],
        "train_end_ms_exclusive": config["data"]["train_end_ms_exclusive"],
        "bars_per_symbol": config["data"]["expected_train_bars_per_symbol"],
    }
    return {"data": data, "lineage": lineage, "config": config}


def derived_dataset_id(lineage: dict) -> str:
    digest = hashlib.sha256(b2art.canonical_json_bytes(lineage)).hexdigest()[:20]
    return f"b9_causal_train_{digest}"


def derived_manifest(bundle: dict) -> dict:
    lineage = bundle["lineage"]
    config = bundle["config"]
    warmup = config["features"]["warmup_bars"]
    per_symbol = {}
    for symbol, sd in bundle["data"].items():
        per_symbol[symbol] = {
            "bars": sd.n,
            "first_bar_open_ms": int(sd.opens[0]),
            "last_bar_open_ms": int(sd.opens[-1]),
            "gaps": 0,
            "duplicates": 0,
            "warmup_bars": warmup,
            "feature_availability_bar_index": warmup,
        }
    return {
        "schema": "track-b-b9-causal-dataset-manifest-v1",
        "state": "COMPLETE",
        "derived_dataset_id": derived_dataset_id(lineage),
        "lineage": lineage,
        "symbols": per_symbol,
        "missingness": "NONE_MATERIALIZED_TRAIN_ONLY",
        "reserved_splits_not_materialized": ["VALIDATION", "TEST"],
    }
