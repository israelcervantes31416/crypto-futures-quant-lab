"""Features cross-sectional causales B10 (matrices n_barras × n_símbolos).

Toda feature usa únicamente información disponible al timestamp de decisión:
ventanas trailing, funding ya liquidado, normalización cross-sectional en el
mismo timestamp, winsorización trailing y NaN explícito.
"""
from __future__ import annotations

import numpy as np

M15_MS = 900_000
DAY_MS = 86_400_000
BARS_1H, BARS_4H, BARS_12H, BARS_24H, BARS_72H = 4, 16, 48, 96, 288


def _shift1(a: np.ndarray, axis=0) -> np.ndarray:
    out = np.full_like(a, np.nan)
    out[1:] = a[:-1]
    return out


def _rolling_sum(x: np.ndarray, w: int) -> np.ndarray:
    """Suma trailing inclusiva por columnas; NaN antes del warm-up."""
    out = np.full_like(x, np.nan)
    c = np.nancumsum(x, axis=0)
    out[w - 1:] = c[w - 1:] - np.vstack([np.zeros((1, x.shape[1])), c[:-w]])[: x.shape[0] - w + 1]
    return out


def _rolling_mean(x: np.ndarray, w: int) -> np.ndarray:
    valid = np.isfinite(x).astype(np.float64)
    total = _rolling_sum(np.nan_to_num(x), w)
    count = _rolling_sum(valid, w)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = total / count
    out[count < w * 0.8] = np.nan
    return out


def _rolling_std(x: np.ndarray, w: int) -> np.ndarray:
    m = _rolling_mean(x, w)
    m2 = _rolling_mean(x * x, w)
    with np.errstate(invalid="ignore"):
        var = np.maximum(m2 - m * m, 0.0)
    return np.sqrt(var)


def _ret_k(close: np.ndarray, k: int) -> np.ndarray:
    out = np.full_like(close, np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        out[k:] = np.log(close[k:] / close[:-k])
    return out


def xs_rank(x: np.ndarray, active: np.ndarray) -> np.ndarray:
    """Rank cross-sectional en [-1, 1] en el MISMO timestamp (sin futuro)."""
    out = np.full_like(x, np.nan)
    for t in range(x.shape[0]):
        row = x[t]
        mask = active[t] & np.isfinite(row)
        k = int(mask.sum())
        if k < 2:
            continue
        order = np.argsort(np.argsort(row[mask]))
        out[t, mask] = 2.0 * order / (k - 1) - 1.0
    return out


def xs_zscore(x: np.ndarray, active: np.ndarray) -> np.ndarray:
    """Z-score robusto cross-sectional (mediana/MAD) en el mismo timestamp."""
    out = np.full_like(x, np.nan)
    for t in range(x.shape[0]):
        row = x[t]
        mask = active[t] & np.isfinite(row)
        if int(mask.sum()) < 3:
            continue
        med = np.median(row[mask])
        mad = np.median(np.abs(row[mask] - med))
        if mad <= 1e-12:
            out[t, mask] = 0.0
        else:
            out[t, mask] = np.clip((row[mask] - med) / (1.4826 * mad), -5.0, 5.0)
    return out


def build_panel_matrices(bundle: dict) -> dict:
    symbols = bundle["symbols"]
    n = bundle["opens"].size
    S = len(symbols)
    fields = ("close", "high", "low", "quote", "volume", "taker_buy_base",
              "premium_close", "funding_applied", "adv_usd", "count")
    mats = {f: np.column_stack([bundle["panel"][s][f] for s in symbols]) for f in fields}
    mats["opens"] = bundle["opens"]
    mats["available"] = np.isfinite(mats["close"]) & (mats["quote"] > 0)
    return mats


def active_mask(bundle: dict, mats: dict) -> np.ndarray:
    """Universo activo por barra: selección mensual point-in-time + datos disponibles."""
    opens = mats["opens"]
    symbols = bundle["symbols"]
    idx = {s: i for i, s in enumerate(symbols)}
    active = np.zeros((opens.size, len(symbols)), dtype=bool)
    months = sorted(bundle["universe"].items())
    for i, (m_start, selected) in enumerate(months):
        m_end = months[i + 1][0] if i + 1 < len(months) else np.iinfo(np.int64).max
        rows = (opens >= m_start) & (opens < m_end)
        for s in selected:
            if s in idx:
                active[rows, idx[s]] = True
    return active & mats["available"]


def compute_features(bundle: dict, mats: dict, active: np.ndarray) -> dict:
    close = mats["close"]
    quote = mats["quote"]
    r15 = np.full_like(close, np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        r15[1:] = np.log(close[1:] / close[:-1])
    rv24 = _rolling_std(r15, BARS_24H)                       # vol trailing 24h
    feat: dict[str, np.ndarray] = {}

    # A: momentum multi-horizonte, vol-normalizado, rank, aceleración, persistencia
    for name, k in (("mom_1h", BARS_1H), ("mom_4h", BARS_4H), ("mom_12h", BARS_12H),
                    ("mom_24h", BARS_24H), ("mom_72h", BARS_72H)):
        feat[name] = _ret_k(close, k)
    with np.errstate(invalid="ignore", divide="ignore"):
        feat["mom_24h_voln"] = feat["mom_24h"] / (rv24 * np.sqrt(BARS_24H))
        feat["mom_72h_voln"] = feat["mom_72h"] / (rv24 * np.sqrt(BARS_72H))
    feat["mom_accel"] = feat["mom_4h"] - feat["mom_24h"] / 6.0
    feat["mom_persist"] = _rolling_mean(np.sign(_ret_k(close, BARS_1H)), BARS_24H)

    # B: reversal corto, distancia a VWAP/media, extremos
    feat["rev_15m"] = -r15
    feat["rev_1h"] = -feat["mom_1h"]
    feat["rev_4h"] = -feat["mom_4h"]
    pv = _rolling_sum(np.nan_to_num(close * mats["volume"]), BARS_24H)
    vv = _rolling_sum(np.nan_to_num(mats["volume"]), BARS_24H)
    with np.errstate(invalid="ignore", divide="ignore"):
        vwap24 = pv / np.maximum(vv, 1e-12)
        feat["dist_vwap"] = np.log(close / np.maximum(vwap24, 1e-12))
        feat["dist_mean24"] = np.log(close / np.maximum(_rolling_mean(close, BARS_24H), 1e-12))
    feat["rev_voln"] = -feat["mom_1h"] / np.maximum(rv24 * 2.0, 1e-9)

    # C: residual market-neutral (factor equal-weight causal del universo activo)
    mkt = np.full(close.shape[0], np.nan)
    for t in range(close.shape[0]):
        mask = active[t] & np.isfinite(r15[t])
        if int(mask.sum()) >= 2:
            mkt[t] = float(np.mean(r15[t, mask]))
    mkt_col = mkt[:, None]
    cov = _rolling_mean(r15 * mkt_col, 672) - _rolling_mean(r15, 672) * _rolling_mean(mkt_col, 672)
    var = _rolling_mean(mkt_col * mkt_col, 672) - _rolling_mean(mkt_col, 672) ** 2
    with np.errstate(invalid="ignore", divide="ignore"):
        beta = cov / np.maximum(var, 1e-12)
    beta = np.clip(beta, -3.0, 3.0)
    resid = r15 - beta * mkt_col
    feat["beta"] = beta
    feat["resid_mom_24h"] = _rolling_sum(np.nan_to_num(resid), BARS_24H)
    feat["resid_rev_1h"] = -_rolling_sum(np.nan_to_num(resid), BARS_1H)

    # D: funding / basis (sólo liquidado / observable)
    fund = mats["funding_applied"]
    feat["funding_trail_3d"] = _rolling_sum(np.nan_to_num(fund), 3 * 96)
    feat["funding_trail_9d"] = _rolling_sum(np.nan_to_num(fund), 9 * 96)
    prem = mats["premium_close"]
    feat["basis"] = prem
    feat["basis_chg_4h"] = prem - np.vstack([np.full((BARS_4H, prem.shape[1]), np.nan), prem[:-BARS_4H]])
    feat["carry_x_mom"] = -feat["funding_trail_3d"] * np.sign(feat["mom_24h"])

    # E: volatilidad / liquidez relativas
    feat["rv24"] = rv24
    with np.errstate(invalid="ignore", divide="ignore"):
        feat["rel_quote"] = quote / np.maximum(_rolling_mean(quote, 672), 1e-9)
        tb = mats["taker_buy_base"]
        feat["taker_imb"] = _rolling_mean((2.0 * tb - mats["volume"]) / np.maximum(mats["volume"], 1e-9), BARS_4H)
        feat["amihud"] = _rolling_mean(np.abs(r15) / np.maximum(quote, 1.0), BARS_24H) * 1e9
    downside = np.where(r15 < 0, r15, 0.0)
    feat["downside_vol"] = _rolling_std(downside, BARS_24H)

    # F: régimen (escalares de mercado por barra)
    mkt_series = np.nan_to_num(mkt)
    c = np.cumsum(mkt_series)
    trend = np.full(mkt.size, np.nan)
    trend[BARS_24H:] = c[BARS_24H:] - c[:-BARS_24H]
    vol_m = np.full(mkt.size, np.nan)
    for t in range(BARS_24H, mkt.size):
        vol_m[t] = np.std(mkt_series[t - BARS_24H:t])
    disp = np.full(mkt.size, np.nan)
    breadth = np.full(mkt.size, np.nan)
    for t in range(close.shape[0]):
        mask = active[t] & np.isfinite(feat["mom_24h"][t])
        if int(mask.sum()) >= 4:
            disp[t] = float(np.std(feat["mom_24h"][t, mask]))
            breadth[t] = float(np.mean(feat["mom_24h"][t, mask] > 0))
    regime = {"mkt_trend": trend, "mkt_vol": vol_m, "dispersion": disp,
              "breadth": breadth, "mkt_ret": mkt}

    return {"feat": feat, "regime": regime, "r15": r15, "beta": beta, "rv24": rv24}
