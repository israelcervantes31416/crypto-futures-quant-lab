"""Causal feature factory for B9.

Every feature at bar ``t`` uses only information from bars with index ``<= t``
(the bar has closed by its decision time); the target uses strictly future bars.
Rolling windows are trailing; z-scores use a trailing window that excludes the
current bar; degenerate windows collapse to a neutral 0 rather than leaking.
Features are grouped (A..F) so ablation can drop a whole family. Cross-symbol
lead/lag features are computed with both symbols aligned on the shared bar grid.

No-lookahead is enforced structurally and checked by tests
(``tests/test_b9_predictive_engine.py``): perturbing any bar ``> t`` must leave
feature row ``t`` unchanged.
"""
from __future__ import annotations

import numpy as np

EPS = 1e-12
STD_FLOOR = 1e-9


def _sw(x: np.ndarray, w: int) -> np.ndarray:
    return np.lib.stride_tricks.sliding_window_view(x, w)


def _rolling(x: np.ndarray, w: int, op) -> np.ndarray:
    """result[t] applies op to x[t-w+1 : t+1]; NaN for t < w-1."""
    n = x.size
    out = np.full(n, np.nan, dtype=np.float64)
    if n >= w:
        out[w - 1:] = op(_sw(x, w), axis=1)
    return out


def _shift1(a: np.ndarray) -> np.ndarray:
    out = np.full_like(a, np.nan)
    out[1:] = a[:-1]
    return out


def _roll_mean(x, w):
    return _rolling(x, w, np.mean)


def _roll_std(x, w):
    return _rolling(x, w, np.std)


def _roll_sum(x, w):
    return _rolling(x, w, np.sum)


def _roll_max(x, w):
    return _rolling(x, w, np.max)


def _roll_min(x, w):
    return _rolling(x, w, np.min)


def _zscore_excl(x: np.ndarray, w: int) -> np.ndarray:
    """z of x[t] against trailing window [t-w, t-1] (excludes current)."""
    mean_incl = _roll_mean(x, w)
    std_incl = _roll_std(x, w)
    mean = _shift1(mean_incl)
    std = _shift1(std_incl)
    z = np.zeros_like(x)
    valid = np.isfinite(mean) & np.isfinite(std)
    safe = valid & (std > STD_FLOOR)
    z[safe] = (x[safe] - mean[safe]) / std[safe]
    z[valid & ~safe] = 0.0
    z[~valid] = np.nan
    return z


def _ewma(x: np.ndarray, alpha: float) -> np.ndarray:
    out = np.empty_like(x)
    acc = x[0]
    out[0] = acc
    for i in range(1, x.size):
        acc = alpha * x[i] + (1.0 - alpha) * acc
        out[i] = acc
    return out


def _log_returns(close: np.ndarray) -> np.ndarray:
    r = np.zeros_like(close)
    r[1:] = np.log(close[1:] / close[:-1])
    return r


def _ret_k(close: np.ndarray, k: int) -> np.ndarray:
    out = np.full_like(close, np.nan)
    out[k:] = np.log(close[k:] / close[:-k])
    return out


def _single_symbol(sd) -> tuple[dict[str, np.ndarray], dict[str, list[str]]]:
    c = sd.mark_close
    hi = sd.mark_high
    lo = sd.mark_low
    op = sd.mark_open
    r1 = _log_returns(c)
    groups: dict[str, list[str]] = {g: [] for g in
                                    ("A_price_trend", "B_volatility", "C_volume_flow",
                                     "D_funding_basis", "E_classic", "F_structure")}
    feat: dict[str, np.ndarray] = {}

    def add(group, name, values):
        feat[name] = values.astype(np.float64)
        groups[group].append(name)

    # ---- A: price / trend ----
    for k in (1, 2, 4, 8, 16, 32):
        add("A_price_trend", f"ret{k}", _ret_k(c, k))
    ema8 = _ewma(c, 2.0 / (8 + 1))
    ema32 = _ewma(c, 2.0 / (32 + 1))
    ema12 = _ewma(c, 2.0 / (12 + 1))
    ema26 = _ewma(c, 2.0 / (26 + 1))
    add("A_price_trend", "ema_fast_dist", c / ema8 - 1.0)
    add("A_price_trend", "ema_slow_dist", c / ema32 - 1.0)
    add("A_price_trend", "ema_cross", ema8 / ema32 - 1.0)
    macd = (ema12 - ema26) / c
    add("A_price_trend", "macd", macd)
    add("A_price_trend", "macd_hist", macd - _ewma(macd, 2.0 / (9 + 1)))
    hi16 = _roll_max(hi, 16); lo16 = _roll_min(lo, 16)
    add("A_price_trend", "donchian_pos16", (c - lo16) / np.maximum(hi16 - lo16, EPS) - 0.5)
    hi64 = _roll_max(hi, 64); lo64 = _roll_min(lo, 64)
    add("A_price_trend", "donchian_pos64", (c - lo64) / np.maximum(hi64 - lo64, EPS) - 0.5)
    add("A_price_trend", "dist_high64", np.log(c / np.maximum(hi64, EPS)))
    add("A_price_trend", "dist_low64", np.log(c / np.maximum(lo64, EPS)))
    abs_r1 = np.abs(r1)
    eff = _roll_sum(r1, 16) / np.maximum(_roll_sum(abs_r1, 16), EPS)  # efficiency ratio
    add("A_price_trend", "efficiency16", eff)
    rv16 = np.sqrt(np.maximum(_roll_sum(r1 * r1, 16), 0.0))
    add("A_price_trend", "mom_vol_norm", _ret_k(c, 16) / np.maximum(rv16, EPS))
    prev_hi16 = _shift1(hi16); prev_lo16 = _shift1(lo16)
    breakout = np.where(c > prev_hi16, 1.0, np.where(c < prev_lo16, -1.0, 0.0))
    breakout[~np.isfinite(prev_hi16)] = np.nan
    add("A_price_trend", "breakout16", breakout)

    # ---- B: volatility ----
    add("B_volatility", "rv16", rv16)
    add("B_volatility", "rv64", np.sqrt(np.maximum(_roll_sum(r1 * r1, 64), 0.0)))
    add("B_volatility", "ewma_vol", np.sqrt(np.maximum(_ewma(r1 * r1, 0.06), 0.0)))
    log_hl = np.log(np.maximum(hi, EPS) / np.maximum(lo, EPS))
    tr = np.maximum(hi - lo, EPS) / c
    add("B_volatility", "atr16", _roll_mean(tr, 16))
    add("B_volatility", "parkinson16", np.sqrt(np.maximum(_roll_mean(log_hl * log_hl, 16), 0.0) / (4.0 * np.log(2.0))))
    log_co = np.log(c / op)
    gk = 0.5 * log_hl * log_hl - (2.0 * np.log(2.0) - 1.0) * log_co * log_co
    add("B_volatility", "garman_klass16", np.sqrt(np.maximum(_roll_mean(gk, 16), 0.0)))
    add("B_volatility", "range16", np.log(np.maximum(hi16, EPS) / np.maximum(lo16, EPS)))
    add("B_volatility", "bb_width20", 2.0 * _roll_std(r1, 20))
    neg = np.minimum(r1, 0.0); pos = np.maximum(r1, 0.0)
    add("B_volatility", "downside_semivar16", np.sqrt(np.maximum(_roll_mean(neg * neg, 16), 0.0)))
    add("B_volatility", "upside_semivar16", np.sqrt(np.maximum(_roll_mean(pos * pos, 16), 0.0)))
    add("B_volatility", "vol_of_vol", _roll_std(rv16, 16))
    add("B_volatility", "jump_proxy", _roll_max(abs_r1, 16) / np.maximum(rv16, EPS))

    # ---- C: volume / aggTrades flow ----
    total = np.maximum(sd.agg_base, EPS)
    signed = (sd.taker_buy - sd.taker_sell) / total
    log_qv = np.log1p(sd.quote_volume)
    log_vol = np.log1p(sd.agg_base)
    add("C_volume_flow", "rel_volume32", log_vol - _shift1(_roll_mean(log_vol, 32)))
    add("C_volume_flow", "quote_vol_z32", _zscore_excl(log_qv, 32))
    add("C_volume_flow", "trade_count_z32", _zscore_excl(np.log1p(sd.trade_count), 32))
    add("C_volume_flow", "signed_flow", signed)
    add("C_volume_flow", "flow_z32", _zscore_excl(signed, 32))
    add("C_volume_flow", "cvd_z32", _zscore_excl(_roll_sum(signed, 8), 32))
    add("C_volume_flow", "buy_ratio", sd.taker_buy / total - 0.5)
    avg_trade = sd.agg_base / np.maximum(sd.trade_count, 1.0)
    add("C_volume_flow", "avg_trade_size_z32", _zscore_excl(np.log1p(avg_trade), 32))
    amihud = abs_r1 / np.maximum(sd.quote_volume, EPS)
    add("C_volume_flow", "amihud16", np.log1p(_roll_mean(amihud, 16)))
    add("C_volume_flow", "flow_autocorr32", _roll_mean(signed * _shift1(signed), 32))

    # ---- D: funding / basis ----
    funding_bps = 1e4 * sd.funding
    basis_bps = 1e4 * sd.basis
    add("D_funding_basis", "funding_bps", funding_bps)
    add("D_funding_basis", "funding_z96", _zscore_excl(funding_bps, 96))
    add("D_funding_basis", "funding_persist16", _roll_mean(np.sign(funding_bps), 16))
    add("D_funding_basis", "basis_bps", basis_bps)
    add("D_funding_basis", "basis_change", basis_bps - _shift1(basis_bps))
    add("D_funding_basis", "basis_z32", _zscore_excl(basis_bps, 32))
    add("D_funding_basis", "funding_mom_x", funding_bps * np.sign(_ret_k(c, 16)))
    add("D_funding_basis", "basis_vol_x", basis_bps * rv16)
    # bars since last non-zero funding (causal running counter)
    since = np.zeros(sd.n, dtype=np.float64)
    count = 0
    for i in range(sd.n):
        since[i] = count
        count = 0 if sd.funding[i] != 0.0 else count + 1
    add("D_funding_basis", "bars_since_funding", np.log1p(since))

    # ---- E: classic indicators ----
    up = np.maximum(r1, 0.0); dn = np.maximum(-r1, 0.0)
    rs = _roll_mean(up, 14) / np.maximum(_roll_mean(dn, 14), EPS)
    add("E_classic", "rsi14", 100.0 - 100.0 / (1.0 + rs) - 50.0)
    hi14 = _roll_max(hi, 14); lo14 = _roll_min(lo, 14)
    add("E_classic", "stoch14", (c - lo14) / np.maximum(hi14 - lo14, EPS) - 0.5)
    add("E_classic", "williams_r14", -(hi14 - c) / np.maximum(hi14 - lo14, EPS) + 0.5)
    sma20 = _roll_mean(c, 20); std20 = _roll_std(c, 20)
    add("E_classic", "bb_pos20", (c - sma20) / np.maximum(2.0 * std20, EPS))
    roll_pv = _roll_sum(c * sd.volume, 32)
    roll_v = _roll_sum(sd.volume, 32)
    vwap = roll_pv / np.maximum(roll_v, EPS)
    add("E_classic", "vwap_dist32", np.log(c / np.maximum(vwap, EPS)))
    obv = np.cumsum(np.sign(r1) * sd.volume)
    add("E_classic", "obv_z32", _zscore_excl(obv, 32))

    # ---- F: structure ----
    add("F_structure", "autocorr1_32", _roll_mean(r1 * _shift1(r1), 32) / np.maximum(_roll_std(r1, 32) ** 2, EPS))
    # sign entropy over 32 (normalised 0..1, centred)
    sign_up = (r1 > 0).astype(np.float64)
    p_up = _roll_mean(sign_up, 32)
    p = np.clip(p_up, EPS, 1 - EPS)
    ent = -(p * np.log(p) + (1 - p) * np.log(1 - p)) / np.log(2.0)
    add("F_structure", "sign_entropy32", ent - 0.5)
    add("F_structure", "skew32", _rolling(r1, 32, lambda v, axis: _skew(v)))
    add("F_structure", "kurt32", _rolling(r1, 32, lambda v, axis: _kurt(v)))
    shift8 = _roll_mean(r1, 8)
    add("F_structure", "changepoint", (shift8 - _shift1_n(shift8, 8)) / np.maximum(rv16, EPS))
    kal = _ewma(c, 0.1)
    add("F_structure", "kalman_resid", (c - kal) / np.maximum(kal, EPS))
    add("F_structure", "regime_persist16", _roll_mean(np.sign(_ret_k(c, 4)), 16))
    hurst = _rolling(r1, 64, lambda v, axis: _hurst(v))
    add("F_structure", "hurst64", hurst)

    return feat, groups


def _skew(v: np.ndarray) -> np.ndarray:
    m = v.mean(axis=1, keepdims=True)
    s = v.std(axis=1)
    c3 = ((v - m) ** 3).mean(axis=1)
    return np.where(s > STD_FLOOR, c3 / np.maximum(s ** 3, EPS), 0.0)


def _kurt(v: np.ndarray) -> np.ndarray:
    m = v.mean(axis=1, keepdims=True)
    s = v.std(axis=1)
    c4 = ((v - m) ** 4).mean(axis=1)
    return np.where(s > STD_FLOOR, c4 / np.maximum(s ** 4, EPS) - 3.0, 0.0)


def _hurst(v: np.ndarray) -> np.ndarray:
    # Rescaled-range Hurst on each window row; simplified, causal (window in the past).
    out = np.empty(v.shape[0], dtype=np.float64)
    for i in range(v.shape[0]):
        x = v[i]
        y = np.cumsum(x - x.mean())
        r = y.max() - y.min()
        s = x.std()
        if s <= STD_FLOOR or r <= 0:
            out[i] = 0.0
        else:
            out[i] = np.log(r / s) / np.log(len(x)) - 0.5
    return out


def _shift1_n(a: np.ndarray, k: int) -> np.ndarray:
    out = np.full_like(a, np.nan)
    out[k:] = a[:-k]
    return out


GROUP_ORDER = ("A_price_trend", "B_volatility", "C_volume_flow",
               "D_funding_basis", "E_classic", "F_structure")


def _assemble(feat: dict, groups: dict, warmup: int, clip: float, n: int) -> dict:
    names = [name for g in GROUP_ORDER for name in groups[g]]
    matrix = np.clip(np.column_stack([feat[name] for name in names]).astype(np.float64), -1e6, 1e6)
    valid = np.all(np.isfinite(matrix), axis=1)
    valid[:warmup] = False
    group_index = {}
    offset = 0
    for g in GROUP_ORDER:
        k = len(groups[g])
        group_index[g] = list(range(offset, offset + k))
        offset += k
    return {"X": matrix, "names": names, "groups": group_index,
            "valid": valid, "warmup": warmup, "clip_sigma": clip}


# Feature families derivable from public OHLCV+volume klines alone (realtime parity).
# Microstructure (C) and funding/basis (D) and cross-symbol lead/lag are NOT available
# from the public realtime feed and are excluded rather than imputed.
REALTIME_AVAILABLE_GROUPS = ("A_price_trend", "B_volatility", "E_classic")
REALTIME_STRUCTURE_FEATURES = ("autocorr1_32", "sign_entropy32", "skew32", "kurt32",
                               "changepoint", "kalman_resid", "regime_persist16", "hurst64")


def single_symbol_features(sd, config: dict) -> dict:
    """Feature matrix for one symbol (no cross-symbol lead/lag). Same formulas as batch."""
    warmup = int(config["features"]["warmup_bars"])
    clip = float(config["features"]["clip_sigma"])
    feat, groups = _single_symbol(sd)
    return _assemble(feat, groups, warmup, clip, sd.n)


def build_features(bundle: dict) -> dict:
    """Return per-symbol feature matrices, names, group index map, valid mask."""
    config = bundle["config"]
    warmup = int(config["features"]["warmup_bars"])
    clip = float(config["features"]["clip_sigma"])
    data = bundle["data"]

    per_symbol: dict[str, dict] = {}
    raw: dict[str, dict] = {}
    for symbol, sd in data.items():
        feat, groups = _single_symbol(sd)
        raw[symbol] = {"feat": feat, "groups": groups}

    # cross-symbol lead/lag (both symbols share the bar grid)
    symbols = list(data.keys())
    if len(symbols) == 2:
        a, b = symbols
        ra = _log_returns(data[a].mark_close)
        rb = _log_returns(data[b].mark_close)
        for sym, own, other in ((a, ra, rb), (b, rb, ra)):
            beta = _roll_sum(own * other, 32) / np.maximum(_roll_sum(other * other, 32), EPS)
            leadlag = _roll_mean(own * _shift1(other), 32) / np.maximum(_roll_std(own, 32) * _roll_std(other, 32), EPS)
            raw[sym]["feat"]["xsym_beta32"] = beta
            raw[sym]["feat"]["xsym_leadlag32"] = leadlag
            raw[sym]["groups"]["F_structure"] += ["xsym_beta32", "xsym_leadlag32"]

    for symbol, sd in data.items():
        feat = raw[symbol]["feat"]
        groups = raw[symbol]["groups"]
        names = [name for g in ("A_price_trend", "B_volatility", "C_volume_flow",
                                "D_funding_basis", "E_classic", "F_structure")
                 for name in groups[g]]
        n = sd.n
        matrix = np.column_stack([feat[name] for name in names]).astype(np.float64)
        matrix = np.clip(matrix, -1e6, 1e6)
        finite_row = np.all(np.isfinite(matrix), axis=1)
        valid = finite_row.copy()
        valid[:warmup] = False
        group_index = {}
        offset = 0
        for g in ("A_price_trend", "B_volatility", "C_volume_flow",
                  "D_funding_basis", "E_classic", "F_structure"):
            k = len(groups[g])
            group_index[g] = list(range(offset, offset + k))
            offset += k
        per_symbol[symbol] = {
            "X": matrix, "names": names, "groups": group_index,
            "valid": valid, "warmup": warmup, "clip_sigma": clip,
        }
    return per_symbol
