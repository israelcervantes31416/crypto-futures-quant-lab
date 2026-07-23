"""Features causales B12 sobre el panel 15m B10 (matrices n_barras × n_símbolos).

Toda feature usa exclusivamente información disponible al cierre de la barra t:
anclas del día previo, extremos trailing DESPLAZADOS una barra, medias
trailing, percentiles expanding causales. NaN explícito en warm-up.
"""
from __future__ import annotations

import bisect

import numpy as np

DAY_MS = 86_400_000
H1_MS = 3_600_000
M15_MS = 900_000
BARS_DAY = 96


def hour_utc(opens: np.ndarray) -> np.ndarray:
    """Hora UTC en la que CIERRA cada barra (decisiones al cierre)."""
    return (((opens + M15_MS) // H1_MS) % 24).astype(int)


def closes_on_hour(opens: np.ndarray) -> np.ndarray:
    return ((opens + M15_MS) % H1_MS) == 0


def prev_day_close_anchor(close: np.ndarray, opens: np.ndarray) -> np.ndarray:
    """Ancla por barra = close de la última barra del día UTC anterior."""
    n, S = close.shape
    day = opens // DAY_MS
    anchor = np.full((n, S), np.nan)
    last_close = np.full(S, np.nan)
    cur_anchor = np.full(S, np.nan)
    for t in range(n):
        if t > 0 and day[t] != day[t - 1]:
            cur_anchor = last_close.copy()
        anchor[t] = cur_anchor
        row = close[t]
        finite = np.isfinite(row)
        last_close[finite] = row[finite]
    return anchor


def day_so_far(close: np.ndarray, anchor: np.ndarray) -> np.ndarray:
    with np.errstate(invalid="ignore", divide="ignore"):
        out = close / anchor - 1.0
    return out


def daily_sigma(rv24: np.ndarray) -> np.ndarray:
    """Escala de vol diaria desde la vol 15m trailing 24h."""
    return rv24 * np.sqrt(BARS_DAY)


def trailing_extremes(high: np.ndarray, low: np.ndarray, w: int = 96) -> tuple[np.ndarray, np.ndarray]:
    """Máximo de high y mínimo de low sobre las w barras que TERMINAN en t-1."""
    n, S = high.shape
    hi = np.full((n, S), np.nan)
    lo = np.full((n, S), np.nan)
    h = np.where(np.isfinite(high), high, -np.inf)
    l = np.where(np.isfinite(low), low, np.inf)
    for t in range(w, n):
        hi[t] = np.max(h[t - w:t], axis=0)
        lo[t] = np.min(l[t - w:t], axis=0)
    hi[~np.isfinite(hi)] = np.nan
    lo[~np.isfinite(lo)] = np.nan
    return hi, lo


def rolling_mean(x: np.ndarray, w: int) -> np.ndarray:
    out = np.full_like(x, np.nan)
    v = np.where(np.isfinite(x), x, 0.0)
    c = np.isfinite(x).astype(float)
    cv = np.cumsum(v, axis=0)
    cc = np.cumsum(c, axis=0)
    sv = cv[w - 1:] - np.vstack([np.zeros((1, x.shape[1])), cv[:-w]])[: x.shape[0] - w + 1]
    sc = cc[w - 1:] - np.vstack([np.zeros((1, x.shape[1])), cc[:-w]])[: x.shape[0] - w + 1]
    with np.errstate(invalid="ignore", divide="ignore"):
        m = sv / sc
    m[sc < w * 0.8] = np.nan
    out[w - 1:] = m
    return out


def ret_k(close: np.ndarray, k: int) -> np.ndarray:
    out = np.full_like(close, np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        out[k:] = np.log(close[k:] / close[:-k])
    return out


def expanding_percentile_flag(x: np.ndarray, pct: float, warmup: int = 96) -> np.ndarray:
    """True donde x[t] supera el percentil trailing causal (expanding hasta t-1)."""
    flag = np.zeros(x.size, dtype=bool)
    hist: list[float] = []
    for t in range(x.size):
        if len(hist) >= warmup and np.isfinite(x[t]):
            k = int(pct * (len(hist) - 1))
            if x[t] > hist[k]:
                flag[t] = True
        if np.isfinite(x[t]):
            bisect.insort(hist, float(x[t]))
    return flag


def market_day_so_far(dsf: np.ndarray, active: np.ndarray) -> np.ndarray:
    """Media cross-sectional causal del day-so-far entre activos."""
    n = dsf.shape[0]
    out = np.full(n, np.nan)
    for t in range(n):
        mask = active[t] & np.isfinite(dsf[t])
        if int(mask.sum()) >= 2:
            out[t] = float(np.mean(dsf[t, mask]))
    return out


def xs_dispersion(x: np.ndarray, active: np.ndarray) -> np.ndarray:
    """Desviación estándar cross-sectional por barra entre activos."""
    n = x.shape[0]
    out = np.full(n, np.nan)
    for t in range(n):
        mask = active[t] & np.isfinite(x[t])
        if int(mask.sum()) >= 4:
            out[t] = float(np.std(x[t, mask]))
    return out


def build_signals(mats: dict, F: dict, active: np.ndarray) -> dict:
    """Precalcula todas las features B12 compartidas (una vez por campaña)."""
    close = mats["close"]
    opens = mats["opens"]
    anchor = prev_day_close_anchor(close, opens)
    dsf = day_so_far(close, anchor)
    sigma_d = daily_sigma(F["rv24"])
    hi96, lo96 = trailing_extremes(mats["high"], mats["low"], 96)
    prem_mean16 = rolling_mean(mats["premium_close"], 16)
    rv_mean_30d = rolling_mean(F["rv24"], 30 * BARS_DAY)
    mom_2h = ret_k(close, 8)
    mkt_dsf = market_day_so_far(dsf, active)
    beta = F["beta"]
    resid_dsf = dsf - np.where(np.isfinite(beta), beta, 1.0) * mkt_dsf[:, None]
    disp_2h = xs_dispersion(mom_2h, active)
    disp_hot = expanding_percentile_flag(disp_2h, 0.75)
    return {
        "dsf": dsf, "sigma_d": sigma_d, "hi96": hi96, "lo96": lo96,
        "prem_mean16": prem_mean16, "rv24": F["rv24"], "rv_mean_30d": rv_mean_30d,
        "mom_2h": mom_2h, "resid_dsf": resid_dsf, "disp_hot": disp_hot,
        "funding_trail_3d": F["feat"]["funding_trail_3d"],
        "hour": hour_utc(opens), "on_hour": closes_on_hour(opens),
    }
