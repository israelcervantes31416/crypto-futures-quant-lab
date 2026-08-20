"""Empirical TRAIN-only execution-cost surface for B23."""
from __future__ import annotations

import hashlib
import json

import numpy as np

from b22lab.costs import spread_bps_proxy
from b22lab.data import load_train_panel


def _summary(values: np.ndarray) -> dict:
    values = np.asarray(values, dtype=np.float64)
    values = values[np.isfinite(values)]
    if not values.size:
        return {"count": 0}
    return {
        "count": int(values.size),
        "mean": float(np.mean(values)),
        "p10": float(np.quantile(values, 0.10)),
        "p50": float(np.quantile(values, 0.50)),
        "p90": float(np.quantile(values, 0.90)),
        "p99": float(np.quantile(values, 0.99)),
    }


def _bucket_update(table, key, valid, fill, markout) -> None:
    attempted = int(valid.sum())
    filled = int(fill.sum())
    selected = np.asarray(markout[fill], dtype=np.float64)
    selected = selected[np.isfinite(selected)]
    row = table.setdefault(str(key), {
        "attempts": 0,
        "fills": 0,
        "markout_bps_sum": 0.0,
        "markout_count": 0,
        "negative_markouts": 0,
    })
    row["attempts"] += attempted
    row["fills"] += filled
    row["markout_bps_sum"] += float(selected.sum() * 10_000.0)
    row["markout_count"] += int(selected.size)
    row["negative_markouts"] += int((selected < 0).sum())


def _finish_buckets(table) -> dict:
    result = {}
    for key, row in sorted(table.items()):
        attempts = row["attempts"]
        fills = row["fills"]
        markouts = row["markout_count"]
        result[key] = {
            "attempts": attempts,
            "fills": fills,
            "fill_rate": float(fills / attempts) if attempts else 0.0,
            "cancel_rate": float(1.0 - fills / attempts) if attempts else 0.0,
            "mean_one_hour_markout_bps": (
                float(row["markout_bps_sum"] / markouts)
                if markouts else None),
            "negative_markout_share": (
                float(row["negative_markouts"] / markouts)
                if markouts else None),
        }
    return result


def _maker_fill_diagnostic(panel, spread_bps: np.ndarray) -> dict:
    close = panel.field("close")
    high = panel.field("high")
    low = panel.field("low")
    mask = panel.universe_mask()
    start = panel.evaluation_index
    end = panel.bars - 4
    timestamps = panel.opens[start:end]
    hours = ((timestamps // 3_600_000) % 24).astype(int)
    weekdays = ((timestamps // 86_400_000 + 3) % 7).astype(int)
    with np.errstate(invalid="ignore", divide="ignore"):
        range_fraction = (
            high[start:end] - low[start:end]
        ) / np.maximum(close[start:end], 1e-12)
    liquidity = panel.field("quote")[start:end]
    eligible_matrix = mask[start:end] & np.isfinite(range_fraction)
    vol_edges = np.nanquantile(
        range_fraction[eligible_matrix], [0.2, 0.4, 0.6, 0.8])
    liq_edges = np.nanquantile(
        liquidity[mask[start:end] & np.isfinite(liquidity)],
        [0.2, 0.4, 0.6, 0.8])
    rows = []
    by_symbol = {}
    buckets = {
        "direction": {},
        "hour_utc": {},
        "weekday_utc": {},
        "volatility_quintile": {},
        "liquidity_quintile": {},
    }
    for column, symbol in enumerate(panel.symbols):
        eligible = mask[start:end, column]
        mid = close[start:end, column]
        half = spread_bps[start:end, column] / 20_000.0
        long_limit = mid * (1.0 - half)
        short_limit = mid * (1.0 + half)
        next_low = low[start + 1:end + 1, column]
        next_high = high[start + 1:end + 1, column]
        future = close[start + 4:end + 4, column]
        valid = (
            eligible & np.isfinite(mid) & np.isfinite(next_low)
            & np.isfinite(next_high) & np.isfinite(future))
        long_fill = valid & (next_low <= long_limit)
        short_fill = valid & (next_high >= short_limit)
        long_markout = np.where(
            long_fill, future / np.maximum(long_limit, 1e-12) - 1.0, np.nan)
        short_markout = np.where(
            short_fill, 1.0 - future / np.maximum(short_limit, 1e-12), np.nan)
        _bucket_update(
            buckets["direction"], "LONG", valid, long_fill, long_markout)
        _bucket_update(
            buckets["direction"], "SHORT", valid, short_fill, short_markout)
        for hour in range(24):
            chosen = valid & (hours == hour)
            _bucket_update(
                buckets["hour_utc"], hour, chosen,
                long_fill & chosen, long_markout)
            _bucket_update(
                buckets["hour_utc"], hour, chosen,
                short_fill & chosen, short_markout)
        for weekday in range(7):
            chosen = valid & (weekdays == weekday)
            _bucket_update(
                buckets["weekday_utc"], weekday, chosen,
                long_fill & chosen, long_markout)
            _bucket_update(
                buckets["weekday_utc"], weekday, chosen,
                short_fill & chosen, short_markout)
        vol_bucket = np.digitize(
            range_fraction[:, column], vol_edges, right=True) + 1
        liq_bucket = np.digitize(
            liquidity[:, column], liq_edges, right=True) + 1
        for quintile in range(1, 6):
            selected_vol = valid & (vol_bucket == quintile)
            selected_liq = valid & (liq_bucket == quintile)
            for fill, markout in (
                    (long_fill, long_markout),
                    (short_fill, short_markout)):
                _bucket_update(
                    buckets["volatility_quintile"], quintile,
                    selected_vol, fill & selected_vol, markout)
                _bucket_update(
                    buckets["liquidity_quintile"], quintile,
                    selected_liq, fill & selected_liq, markout)
        attempts = int(valid.sum()) * 2
        fills = int(long_fill.sum() + short_fill.sum())
        by_symbol[symbol] = {
            "attempts": attempts,
            "fills": fills,
            "fill_rate": float(fills / attempts) if attempts else 0.0,
            "cancel_rate": float(1.0 - fills / attempts) if attempts else 0.0,
            "one_hour_markout_bps": _summary(
                np.concatenate([long_markout, short_markout]) * 10_000.0),
        }
        if attempts:
            rows.append((attempts, fills))
    attempts = sum(row[0] for row in rows)
    fills = sum(row[1] for row in rows)
    return {
        "model": (
            "post-only limit at estimated half-spread; fill only if next-bar "
            "low/high crosses; unfilled attempts cancel; one-hour markout "
            "measures selection"
        ),
        "limitations": (
            "No order book, queue position, latency, partial-fill sequence or "
            "trade-level path is available. This cannot justify maker P&L."
        ),
        "attempts": attempts,
        "fills": fills,
        "fill_rate": float(fills / attempts) if attempts else 0.0,
        "cancel_rate": float(1.0 - fills / attempts) if attempts else 0.0,
        "by_symbol": by_symbol,
        "by_direction": _finish_buckets(buckets["direction"]),
        "by_hour_utc": _finish_buckets(buckets["hour_utc"]),
        "by_weekday_utc": _finish_buckets(buckets["weekday_utc"]),
        "by_volatility_quintile": _finish_buckets(
            buckets["volatility_quintile"]),
        "by_liquidity_quintile": _finish_buckets(
            buckets["liquidity_quintile"]),
        "quintile_edges": {
            "intrabar_range_fraction": vol_edges.tolist(),
            "quote_volume_15m_usdt": liq_edges.tolist(),
        },
    }


def build_cost_surface() -> dict:
    panel = load_train_panel()
    high = panel.field("high")
    low = panel.field("low")
    close = panel.field("close")
    count = panel.field("count")
    quote = panel.field("quote")
    spread = spread_bps_proxy(high, low, close, count)
    mask = panel.universe_mask()
    train = np.zeros(mask.shape[0], dtype=bool)
    train[panel.evaluation_index:] = True
    valid = mask & train[:, None] & np.isfinite(spread)
    observed_spread = spread[valid]
    observed_quote = quote[mask & train[:, None] & np.isfinite(quote)]
    participation_grid = [0.0001, 0.001, 0.01]
    impact_coefficient_bps = 15.0
    base_participation = 0.001
    half_spread = observed_spread / 2.0
    execution_bps = (
        np.maximum(1.5, half_spread)
        + impact_coefficient_bps * np.sqrt(base_participation))
    base_roundtrip = 10.0 + 2.0 * execution_bps
    surface = {
        "schema": "b23-cost-surface-v1",
        "scope": "TRAIN_ONLY",
        "dataset_id": panel.dataset_id,
        "manifest_sha256": panel.manifest_sha256,
        "sealed_splits_opened": [],
        "calibration": {
            "spread_proxy_bps": _summary(observed_spread),
            "quote_volume_15m_usdt": _summary(observed_quote),
            "taker_fee_bps_per_side": 5.0,
            "minimum_slippage_bps_per_side": 1.5,
            "impact_formula": "15 * sqrt(participation) bps per side",
            "impact_coefficient_bps": impact_coefficient_bps,
            "base_participation": base_participation,
            "participation_grid": participation_grid,
            "base_roundtrip_bps_distribution": _summary(base_roundtrip),
        },
        "scenarios": {
            "OPTIMISTIC": {
                "roundtrip_bps": 12.0,
                "use_for_promotion": False,
            },
            "BASE_DYNAMIC_TAKER": {
                "formula": (
                    "10 + 2*(max(1.5, spread_proxy/2) "
                    "+ 15*sqrt(participation))"
                ),
                "participation": base_participation,
                "distribution": _summary(base_roundtrip),
                "use_for_promotion": True,
            },
            "ADVERSE_DYNAMIC_TAKER": {
                "formula": "1.5 * BASE_DYNAMIC_TAKER",
                "distribution": _summary(base_roundtrip * 1.5),
                "use_for_promotion": True,
            },
        },
        "fixed_roundtrip_sensitivity_bps": [6, 8, 10, 13, 16, 20],
        "maker": _maker_fill_diagnostic(panel, spread),
        "maker_assumed_fill": False,
        "maker_can_justify_pass": False,
        "mainnet_authenticated": False,
        "real_money": False,
    }
    digest = hashlib.sha256(json.dumps(
        surface, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")).hexdigest()
    return {**surface, "cost_surface_sha256": digest}


def cost_surface_sha256(payload: dict) -> str:
    copy = dict(payload)
    claimed = copy.pop("cost_surface_sha256", None)
    actual = hashlib.sha256(json.dumps(
        copy, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")).hexdigest()
    if claimed is not None and claimed != actual:
        raise ValueError("cost surface hash mismatch")
    return actual
