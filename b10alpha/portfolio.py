"""Construcción de cartera long-short beta-neutral B10 (límites congelados)."""
from __future__ import annotations

import numpy as np


def target_weights(scores: np.ndarray, active: np.ndarray, beta: np.ndarray,
                   rv: np.ndarray, config) -> np.ndarray:
    """Scores → pesos objetivo bajo los límites congelados del freeze.

    top-k long / bottom-k short por score, inverse-vol sizing, neutralización de
    beta, caps de peso/gross/net; si no hay mínimo 2+2 elegibles → FLAT.
    """
    p = config["portfolio"]
    max_w = float(p["max_weight_per_asset"])
    max_gross = float(p["max_gross_exposure"])
    max_net = float(p["max_abs_net_exposure"])
    kl, ks = p["max_long_positions"], p["max_short_positions"]
    ml, ms = p["min_long_positions"], p["min_short_positions"]

    w = np.zeros_like(scores)
    mask = active & np.isfinite(scores) & np.isfinite(rv) & (rv > 1e-9)
    idx = np.nonzero(mask)[0]
    if idx.size < ml + ms:
        return w
    order = idx[np.argsort(scores[idx])]
    shorts = order[:ks]
    longs = order[-kl:]
    if longs.size < ml or shorts.size < ms or np.intersect1d(longs, shorts).size:
        return w
    inv_l = 1.0 / np.maximum(rv[longs], 1e-9)
    inv_s = 1.0 / np.maximum(rv[shorts], 1e-9)
    w[longs] = 0.5 * inv_l / inv_l.sum()
    w[shorts] = -0.5 * inv_s / inv_s.sum()

    # neutralización de beta (proyección) + re-imposición de límites, 3 pasadas
    b = np.where(np.isfinite(beta), beta, 1.0)
    for _ in range(3):
        denom = float(np.sum((b[mask]) ** 2)) or 1.0
        port_beta = float(np.sum(w * b))
        w[mask] -= port_beta * b[mask] / denom
        w = np.clip(w, -max_w, max_w)
        gross = float(np.sum(np.abs(w)))
        if gross > max_gross and gross > 0:
            w *= max_gross / gross
        net = float(np.sum(w))
        if abs(net) > max_net:
            active_n = int(mask.sum())
            w[mask] -= (net - np.sign(net) * max_net) / active_n
    # sólo las posiciones seleccionadas mantienen peso
    keep = np.zeros_like(w, dtype=bool)
    keep[longs] = True
    keep[shorts] = True
    w[~keep] = 0.0
    return w


def apply_no_trade_band(target: np.ndarray, previous: np.ndarray, config) -> np.ndarray:
    band = float(config["portfolio"]["no_trade_band_weight"])
    out = target.copy()
    small = np.abs(target - previous) < band
    out[small] = previous[small]
    return out


def apply_turnover_cap(target: np.ndarray, previous: np.ndarray, config) -> np.ndarray:
    cap = float(config["portfolio"]["max_turnover_per_rebalance"])
    delta = target - previous
    turnover = float(np.sum(np.abs(delta)))
    if turnover <= cap or turnover <= 0:
        return target
    return previous + delta * (cap / turnover)
