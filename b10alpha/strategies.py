"""Estrategias B10 (exactamente cuatro familias congeladas) y scheduling."""
from __future__ import annotations

import numpy as np

from b10alpha import portfolio as pf
from b10alpha.features import xs_zscore

DAY_MS = 86_400_000
M15_MS = 900_000
REBALANCE_MS = {"1h": 3_600_000, "4h": 14_400_000}


def m1_scores(F: dict, active: np.ndarray, params: dict) -> np.ndarray:
    """M1 — momentum cross-sectional vol-ajustado."""
    key = "mom_72h_voln" if params.get("lookback") == "72h" else "mom_24h_voln"
    return xs_zscore(F["feat"][key], active)


def m2_scores(F: dict, active: np.ndarray, params: dict) -> np.ndarray:
    """M2 — reversal cross-sectional con filtros de vol y liquidez."""
    key = "rev_4h" if params.get("lookback") == "4h" else "rev_1h"
    raw = xs_zscore(F["feat"][key], active)
    rvz = xs_zscore(F["feat"]["rv24"], active)
    liq = F["feat"]["rel_quote"]
    filtered = raw.copy()
    filtered[np.abs(rvz) > 2.5] = np.nan          # vol extremo: fuera
    filtered[liq < 0.3] = np.nan                  # liquidez seca: fuera
    return filtered


def m3_scores(F: dict, active: np.ndarray, params: dict) -> np.ndarray:
    """M3 — carry de funding/basis observado (long carry favorable)."""
    key = "funding_trail_9d" if params.get("trail") == "9d" else "funding_trail_3d"
    carry = -F["feat"][key]                        # funding positivo pagado por longs → short carry
    raw = xs_zscore(carry, active)
    if params.get("basis_filter", True):
        basis_z = xs_zscore(F["feat"]["basis"], active)
        raw[np.sign(basis_z) == -np.sign(raw)] = np.where(
            np.abs(basis_z[np.sign(basis_z) == -np.sign(raw)]) > 2.0, np.nan,
            raw[np.sign(basis_z) == -np.sign(raw)])
    momo = F["feat"]["mom_24h_voln"]
    adverse = np.sign(momo) == -np.sign(raw)
    raw[adverse & (np.abs(momo) > 2.0)] = np.nan   # momentum adverso fuerte: abstener
    return raw


def m4_scores(F: dict, active: np.ndarray, params: dict,
              family_scores: dict, prior_utility: dict) -> np.ndarray:
    """M4 — ensemble regime-gated por reglas congeladas + utilidad walk-forward previa."""
    weights = {}
    for fam in ("M1", "M2", "M3"):
        weights[fam] = max(prior_utility.get(fam, 0.0), 0.0) + 1e-3
    total = sum(weights.values())
    out = np.zeros_like(family_scores["M1"])
    counts = np.zeros_like(out)
    for fam, sc in family_scores.items():
        w = weights[fam] / total
        contrib = np.where(np.isfinite(sc), sc * w, 0.0)
        out += contrib
        counts += np.isfinite(sc).astype(float)
    out[counts == 0] = np.nan
    # gating de régimen congelado: abstención en vol de mercado extrema
    vol = F["regime"]["mkt_vol"]
    finite = np.isfinite(vol)
    if finite.any():
        # percentil trailing causal (expanding hasta t, sin futuro)
        thresh = np.full(vol.size, np.nan)
        sorted_hist: list[float] = []
        values = vol.copy()
        for t in range(vol.size):
            if len(sorted_hist) >= 96:
                import bisect
                k = int(0.95 * (len(sorted_hist) - 1))
                thresh[t] = sorted(sorted_hist)[k]
            if np.isfinite(values[t]):
                sorted_hist.append(float(values[t]))
        extreme = np.isfinite(thresh) & np.isfinite(vol) & (vol > thresh)
        out[extreme] = np.nan                      # abstención total en régimen extremo
    return out


def weights_schedule(scores: np.ndarray, active: np.ndarray, beta: np.ndarray,
                     rv: np.ndarray, opens: np.ndarray, config, rebalance: str) -> np.ndarray:
    """decided[t] = pesos decididos al cierre de t (efectivos en t+1); forced-flat diario."""
    reb_ms = REBALANCE_MS[rebalance]
    n, S = scores.shape
    decided = np.zeros((n, S))
    prev = np.zeros(S)
    day = opens // DAY_MS
    is_reb = ((opens + M15_MS) % reb_ms) == 0
    for t in range(n):
        last_of_day_next = (t + 2 >= n) or (t + 1 < n and day[t + 1] != day[min(t + 2, n - 1)])
        if last_of_day_next:
            prev = np.zeros(S)                     # flat durante la última barra del día
        elif is_reb[t]:
            tw = pf.target_weights(scores[t], active[t], beta[t], rv[t], config)
            tw = pf.apply_no_trade_band(tw, prev, config)
            tw = pf.apply_turnover_cap(tw, prev, config)
            prev = tw
        decided[t] = prev
    return decided


def forward_returns(close: np.ndarray, horizon_bars: int) -> np.ndarray:
    out = np.full_like(close, np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        out[:-horizon_bars] = close[horizon_bars:] / close[:-horizon_bars] - 1.0
    return out
