"""Cost-aware, causal targets for B9.

The economic bar return follows the frozen backtester basis: a position decided
at bar ``t`` executes at ``t+1`` and earns ``mark_close/mark_open - 1`` per held
bar. The forward executable return over horizon ``h`` is therefore the sum of the
intrabar returns of bars ``t+1 .. t+h`` (never the signal bar). A label is LONG
only if that forward return strictly exceeds a per-symbol cost barrier, SHORT if
it is below the negative barrier, otherwise FLAT. Entry/exit must stay within the
same UTC day (no overnight; the backtester forces flat at day end).
"""
from __future__ import annotations

import numpy as np

DAY_MS = 86_400_000

SHORT, FLAT, LONG = 0, 1, 2  # class indices for the 3-way head


def cost_barrier_bps(symbol: str, config: dict) -> float:
    """Round-trip hurdle in return units (not bps): fees + slippage + spread + margin."""
    fee = float(config["costs"]["fee_taker_per_side"])          # per side, fraction
    slip_bps = float(config["costs"]["scenarios"]["BASE"][symbol])
    spread_bps = float(config["target"]["spread_proxy_bps"])
    margin_bps = float(config["target"]["uncertainty_margin_bps"])
    round_trip = (2.0 * fee
                  + 2.0 * slip_bps / 1e4
                  + 2.0 * spread_bps / 1e4
                  + margin_bps / 1e4)
    return round_trip


def build_targets(sd, config: dict) -> dict:
    """Forward returns, cost-aware class label, future vol, MAE/MFE per bar."""
    n = sd.n
    open_ = sd.mark_open
    close = sd.mark_close
    opens = sd.opens
    intrabar = close / open_ - 1.0                      # return the backtester credits per held bar
    horizons = list(config["target"]["horizons_bars"])
    primary = int(config["target"]["primary_horizon_bars"])
    barrier = cost_barrier_bps(sd.symbol, config)

    fwd = {h: np.full(n, np.nan) for h in horizons}
    eligible = np.zeros(n, dtype=bool)
    label = np.full(n, FLAT, dtype=np.int64)
    future_vol = np.full(n, np.nan)
    mae = np.full(n, np.nan)                             # max adverse excursion (long convention)
    mfe = np.full(n, np.nan)                             # max favourable excursion
    day = opens // DAY_MS
    max_h = max(horizons)

    for t in range(n):
        if t + max_h >= n:
            continue
        # entry at t+1, longest exit at t+max_h must stay in the same UTC day
        if day[t + 1] != day[t + max_h]:
            continue
        cum = 0.0
        run_min = 0.0
        run_max = 0.0
        for k in range(1, max_h + 1):
            cum += intrabar[t + k]
            run_min = min(run_min, cum)
            run_max = max(run_max, cum)
            if k in fwd:
                fwd[k][t] = cum
        eligible[t] = True
        future_vol[t] = float(np.std(intrabar[t + 1:t + max_h + 1]))
        mae[t] = run_min
        mfe[t] = run_max
        primary_fwd = fwd[primary][t]
        if primary_fwd > barrier:
            label[t] = LONG
        elif primary_fwd < -barrier:
            label[t] = SHORT
        else:
            label[t] = FLAT

    return {
        "symbol": sd.symbol,
        "fwd": fwd,
        "primary_fwd": fwd[primary],
        "label": label,
        "eligible": eligible,
        "future_vol": future_vol,
        "mae": mae,
        "mfe": mfe,
        "cost_barrier": barrier,
        "primary_horizon": primary,
        "horizons": horizons,
    }


def class_distribution(label: np.ndarray, eligible: np.ndarray) -> dict:
    sel = label[eligible]
    total = int(sel.size) or 1
    return {
        "short": int(np.sum(sel == SHORT)),
        "flat": int(np.sum(sel == FLAT)),
        "long": int(np.sum(sel == LONG)),
        "long_frac": float(np.mean(sel == LONG)),
        "short_frac": float(np.mean(sel == SHORT)),
        "flat_frac": float(np.mean(sel == FLAT)),
        "eligible": total,
    }
