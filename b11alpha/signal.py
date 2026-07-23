"""Señal B11-A: reversal cross-sectional M2 (B10) + filtros congelados B11.

La señal se calcula cada 1h (barras 15m que cierran en punto de hora). La
histéresis es un disparador Schmitt a nivel señal: un símbolo se activa cuando
|z| >= 1.0 (entrada) y se desactiva cuando |z| < 0.25 (salida), z no finito, o
cruce fuerte al lado contrario. El filtro de régimen bloquea ACTIVACIONES
cuando la vol de mercado supera el percentil trailing causal 0.95; las salidas
siempre están permitidas. Todo causal: estado forward-only, sin futuro.
"""
from __future__ import annotations

import bisect

import numpy as np

from b10alpha import strategies as st

M15_MS = 900_000
H1_MS = 3_600_000
REB_MS = {"2h": 7_200_000, "4h": 14_400_000, "8h": 28_800_000}
H_BARS = {"2h": 8, "4h": 16, "8h": 32}


def signal_rows_1h(opens: np.ndarray) -> np.ndarray:
    """Barras 15m cuyo cierre cae en punto de hora (frecuencia de señal 1h)."""
    return ((opens + M15_MS) % H1_MS) == 0


def b11_signal(F: dict, mats: dict, active: np.ndarray, lookback: str,
               b11: dict) -> np.ndarray:
    """z M2 (misma señal B10) + filtros de liquidez congelados B11 encima."""
    z = st.m2_scores(F, active, {"lookback": lookback})
    filt = b11["filters"]
    min_rel = float(filt["min_rel_quote_volume"])
    min_adv = float(filt["min_adv_usd_millions"]) * 1e6
    rel = F["feat"]["rel_quote"]
    adv = mats["adv_usd"]
    out = z.copy()
    out[~np.isfinite(rel) | (rel < min_rel)] = np.nan
    out[~np.isfinite(adv) | (adv < min_adv)] = np.nan
    return out


def entries_allowed_series(F: dict, b11: dict, warmup: int = 96) -> np.ndarray:
    """True por barra si la vol de mercado NO supera el percentil trailing 0.95.

    Percentil causal expanding (misma semántica que el gating de régimen de M4
    en B10, con inserción ordenada para eficiencia). Sin historial suficiente
    (warm-up) las entradas se permiten.
    """
    pct = float(b11["filters"]["regime_skip_mkt_vol_trailing_pctile"])
    vol = F["regime"]["mkt_vol"]
    allowed = np.ones(vol.size, dtype=bool)
    hist: list[float] = []
    for t in range(vol.size):
        if len(hist) >= warmup and np.isfinite(vol[t]):
            k = int(pct * (len(hist) - 1))
            if vol[t] > hist[k]:
                allowed[t] = False
        if np.isfinite(vol[t]):
            bisect.insort(hist, float(vol[t]))
    return allowed


def hysteresis_sides(z: np.ndarray, opens: np.ndarray, allowed: np.ndarray,
                     b11: dict) -> np.ndarray:
    """Estado de histéresis por símbolo, en {-1, 0, +1}, actualizado cada 1h.

    Reglas congeladas (evaluadas en este orden en cada barra de señal):
    1. z no finito -> inactivo (filtros M2/B11 expulsan el símbolo).
    2. |z| < exit_z -> inactivo.
    3. cruce fuerte contrario (activo en un lado y |z| >= entry_z en el otro):
       con entradas permitidas cambia de lado; bloqueadas, sale a inactivo.
    4. inactivo con |z| >= entry_z y entradas permitidas -> se activa.
    Entre barras de señal el estado se mantiene (cálculo de señal cada 1h).
    """
    entry_z = float(b11["filters"]["hysteresis_entry_z"])
    exit_z = float(b11["filters"]["hysteresis_exit_z"])
    n, S = z.shape
    is_sig = signal_rows_1h(opens)
    sides = np.zeros((n, S), dtype=np.int8)
    cur = np.zeros(S, dtype=np.int8)
    for t in range(n):
        if is_sig[t]:
            v = z[t]
            finite = np.isfinite(v)
            cur[~finite] = 0
            weak = finite & (np.abs(v) < exit_z)
            cur[weak] = 0
            desired = np.where(v >= entry_z, 1, np.where(v <= -entry_z, -1, 0)).astype(np.int8)
            flip = finite & (cur != 0) & (desired == -cur)
            if allowed[t]:
                cur[flip] = -cur[flip]
                fresh = finite & (cur == 0) & (desired != 0)
                cur[fresh] = desired[fresh]
            else:
                cur[flip] = 0
        sides[t] = cur
    return sides
