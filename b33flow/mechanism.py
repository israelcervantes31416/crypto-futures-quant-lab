"""Mechanism studies that must clear a gross-edge bar before any model exists.

The question is narrow and economic: conditional on a price move of a given
size, does knowing whether open interest was *created* or *destroyed* change the
distribution of what happens next, by enough to pay an eleven to thirteen basis
point taker round trip?  The OHLCV-only control answers the second half.
"""
from __future__ import annotations

import gc
from datetime import datetime, timezone

import numpy as np

from .contracts import canonical_json_bytes, load_contract
from .features import (
    POSITIONING_STATES,
    BARS_PER_DAY,
    build_features,
    positioning_state,
)
from .panel import load_cached
from .paths import research_root

LOOKBACKS = {"1h": 12, "4h": 48, "12h": 144}
HORIZONS = {"1h": 12, "4h": 48, "12h": 144, "1d": 288, "3d": 864}
MOVE_THRESHOLDS = (1.0, 1.5, 2.0, 3.0)
SEED = 20260731


def split_mask(grid: np.ndarray, contract: dict, split: str) -> np.ndarray:
    bounds = contract["splits"][split]
    first = int(
        datetime.fromisoformat(bounds["first"])
        .replace(tzinfo=timezone.utc)
        .timestamp()
        * 1000
    )
    last = int(
        datetime.fromisoformat(bounds["last_exclusive"])
        .replace(tzinfo=timezone.utc)
        .timestamp()
        * 1000
    )
    return (grid >= first) & (grid < last)


def forward_return(close: np.ndarray, horizon: int) -> np.ndarray:
    future = np.full_like(close, np.nan, dtype=float)
    if horizon < close.size:
        future[:-horizon] = close[horizon:]
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.log(future / close)


def decorrelate(indices: np.ndarray, cooldown: int) -> np.ndarray:
    """Greedy left-to-right thinning so selected events never overlap."""
    if indices.size == 0:
        return indices
    kept = [int(indices[0])]
    for value in indices[1:]:
        if int(value) - kept[-1] >= cooldown:
            kept.append(int(value))
    return np.asarray(kept, dtype=np.int64)


def block_bootstrap_mean_ci(
    values: np.ndarray, block: int, draws: int, rng: np.random.Generator
) -> tuple[float, float, float]:
    """Moving-block bootstrap of the mean, built as one index matrix.

    The study calls this several hundred times, so the resampling is vectorised
    rather than looped: block starts are drawn once per replicate and expanded
    into a ``(draws, n)`` index matrix in a single gather.
    """
    n = values.size
    if n == 0:
        return float("nan"), float("nan"), float("nan")
    block = max(1, min(block, n))
    blocks = int(np.ceil(n / block))
    starts_high = max(1, n - block + 1)
    starts = rng.integers(0, starts_high, size=(draws, blocks))
    offsets = np.arange(block)
    index = (starts[:, :, None] + offsets[None, None, :]).reshape(draws, -1)[:, :n]
    np.clip(index, 0, n - 1, out=index)
    means = values[index].mean(axis=1)
    return (
        float(np.mean(means)),
        float(np.quantile(means, 0.025)),
        float(np.quantile(means, 0.975)),
    )


def _key(look: str, threshold: float, horizon: str, state: int | str) -> tuple:
    return (look, threshold, horizon, state)


def _pooled(store: dict[tuple, list[np.ndarray]], key: tuple) -> np.ndarray:
    parts = store.get(key)
    return np.concatenate(parts) if parts else np.zeros(0)


def _summary(
    values: np.ndarray, rng: np.random.Generator, *, block: int = 8, draws: int = 400
) -> dict:
    if values.size == 0:
        return {"n": 0}
    mean_bps = float(np.mean(values) * 1e4)
    _, lo, hi = block_bootstrap_mean_ci(values, block, draws, rng)
    # Concentration as a share of the sum is degenerate whenever the sum is near
    # zero, which is exactly where it would be quoted most misleadingly.  The
    # mean recomputed without the largest five percent of moves is bounded,
    # always interpretable, and answers the same question: how much of this cell
    # is a handful of events?
    order = np.argsort(np.abs(values))
    keep = order[: max(1, int(round(values.size * 0.95)))]
    trimmed_bps = float(np.mean(values[keep]) * 1e4)
    return {
        "n": int(values.size),
        "mean_bps": mean_bps,
        "median_bps": float(np.median(values) * 1e4),
        "ci95_low_bps": float(lo * 1e4),
        "ci95_high_bps": float(hi * 1e4),
        "hit_rate": float(np.mean(values > 0)),
        "std_bps": float(np.std(values) * 1e4),
        "mean_bps_excluding_top5pct": trimmed_bps,
        "top5pct_share_of_mean": (
            float(1.0 - trimmed_bps / mean_bps) if abs(mean_bps) > 1e-9 else float("nan")
        ),
    }


def run_mechanism_study(
    split: str = "development",
    contract: dict | None = None,
    *,
    label: str = "mechanism_study",
) -> dict:
    contract = contract or load_contract()
    if split != "development":
        raise RuntimeError("mechanism studies are restricted to DEVELOPMENT")
    rng = np.random.default_rng(SEED)

    # Pooled event returns, streamed one symbol at a time: the machine cannot
    # hold every symbol's feature matrix, but the event samples themselves are
    # small because overlapping events are thinned away.
    pooled: dict[tuple, list[np.ndarray]] = {}

    def _push(key: tuple, values: np.ndarray) -> None:
        if values.size:
            pooled.setdefault(key, []).append(values)

    for symbol in contract["universe"]["symbols"]:
        panel = load_cached(symbol, contract)
        fs = build_features(panel, contract)
        mask = split_mask(fs.grid, contract, split) & fs.tradable
        forwards = {
            name: forward_return(fs.close, horizon)
            for name, horizon in HORIZONS.items()
        }
        for look_label, look in LOOKBACKS.items():
            ret_w = fs.get(f"ret_{look_label}")
            norm = fs.get(f"ret_{look_label}_norm")
            d_oi = fs.get(f"d_oi_{look_label}")
            state = positioning_state(ret_w, d_oi)
            for threshold in MOVE_THRESHOLDS:
                big = mask & np.isfinite(norm) & (np.abs(norm) >= threshold)
                for horizon_label, horizon in HORIZONS.items():
                    fwd = forwards[horizon_label]
                    usable = big & np.isfinite(fwd)
                    cooldown = max(horizon, look)
                    control_idx = decorrelate(np.flatnonzero(usable), cooldown)
                    _push(
                        _key(look_label, threshold, horizon_label, "CONTROL"),
                        fwd[control_idx],
                    )
                    _push(
                        _key(look_label, threshold, horizon_label, "CONTROL_SIGNED"),
                        np.sign(ret_w[control_idx]) * fwd[control_idx],
                    )
                    for s in range(4):
                        idx = decorrelate(np.flatnonzero(usable & (state == s)), cooldown)
                        _push(_key(look_label, threshold, horizon_label, s), fwd[idx])
        del panel, fs, mask, forwards
        gc.collect()
        print(f"  mechanism {symbol}", flush=True)

    results: list[dict] = []
    for look_label in LOOKBACKS:
        for threshold in MOVE_THRESHOLDS:
            for horizon_label in HORIZONS:
                control = _pooled(pooled, _key(look_label, threshold, horizon_label, "CONTROL"))
                signed = _pooled(
                    pooled, _key(look_label, threshold, horizon_label, "CONTROL_SIGNED")
                )
                control_summary = _summary(control, rng)
                signed_summary = _summary(signed, rng)
                for s, name in enumerate(POSITIONING_STATES):
                    values = _pooled(pooled, _key(look_label, threshold, horizon_label, s))
                    stats = _summary(values, rng)
                    if stats["n"] == 0:
                        continue
                    edge = stats["mean_bps"]
                    results.append(
                        {
                            "lookback": look_label,
                            "move_threshold_sigma": threshold,
                            "horizon": horizon_label,
                            "state": name,
                            **stats,
                            "directional_edge_bps": abs(edge),
                            "implied_side": "LONG" if edge > 0 else "SHORT",
                            "control_all_moves_mean_bps": control_summary.get("mean_bps"),
                            "control_all_moves_n": control_summary.get("n"),
                            "control_signed_by_move_mean_bps": signed_summary.get("mean_bps"),
                            "edge_over_unconditional_bps": abs(edge)
                            - abs(control_summary.get("mean_bps", 0.0) or 0.0),
                        }
                    )

    root = research_root()
    root.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": "b33-mechanism-study-v1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "split": split,
        "seed": SEED,
        "symbols": contract["universe"]["symbols"],
        "lookbacks": LOOKBACKS,
        "horizons": HORIZONS,
        "move_thresholds_sigma": list(MOVE_THRESHOLDS),
        "cost_reference_bps_round_trip": 16.0,
        "rows": results,
    }
    path = root / f"{label}.json"
    path.write_bytes(canonical_json_bytes(payload))

    strong = sorted(
        (r for r in results if r["n"] >= 100),
        key=lambda r: r["directional_edge_bps"],
        reverse=True,
    )[:25]
    # A cell "separates from zero" when its bootstrap interval excludes zero.
    # Reported next to the count expected by chance, because 240 cells inspected
    # at 95% produce about twelve such cells even when nothing is there.
    separated = [
        r
        for r in results
        if r["n"] >= 100 and (r["ci95_low_bps"] > 0) == (r["ci95_high_bps"] > 0)
    ]
    above_cost = [
        r
        for r in separated
        if r["directional_edge_bps"] > payload["cost_reference_bps_round_trip"]
    ]
    return {
        "mechanism_study": str(path),
        "rows": len(results),
        "cells_with_sample_at_least_100": sum(1 for r in results if r["n"] >= 100),
        "cells_separated_from_zero": len(separated),
        "cells_expected_by_chance_at_95pct": round(
            0.05 * sum(1 for r in results if r["n"] >= 100), 1
        ),
        "cells_above_adverse_round_trip": len(above_cost),
        "best_excess_over_unconditional_bps": round(
            max((r["edge_over_unconditional_bps"] for r in results), default=0.0), 2
        ),
        "top_by_directional_edge": [
            {
                "state": r["state"],
                "lookback": r["lookback"],
                "sigma": r["move_threshold_sigma"],
                "horizon": r["horizon"],
                "n": r["n"],
                "edge_bps": round(r["directional_edge_bps"], 2),
                "side": r["implied_side"],
                "ci95": [round(r["ci95_low_bps"], 2), round(r["ci95_high_bps"], 2)],
                "control_bps": round(r["control_all_moves_mean_bps"] or 0.0, 2),
                "excess_bps": round(r["edge_over_unconditional_bps"], 2),
                "mean_bps_excluding_top5pct": round(r["mean_bps_excluding_top5pct"], 2),
            }
            for r in strong
        ],
    }
