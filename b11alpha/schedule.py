"""Construcción de pesos B11-A: retención por horizonte + rebalanceo 2h/4h/8h.

decided[t] = pesos decididos al cierre de la barra t (efectivos en t+1, mismo
contrato que el simulador B10). En cada barra de rebalanceo:

1. Retención: una posición se conserva sin re-competir si su lado sigue activo
   en la histéresis y su edad es menor que el horizonte H del trial.
2. Slots restantes: candidatos activos en histéresis (incluidas posiciones que
   agotaron H y siguen activas), ordenados por z; las ALTAS nuevas exigen
   entradas permitidas por régimen en esa barra.
3. Mínimo 2 largos y 2 cortos elegibles; si no, libro FLAT (regla B10).
4. Sizing inverse-vol, neutralización de beta y límites B10; banda no-trade
   0.05 (B11). Sin cap de turnover por rebalanceo: no está en el freeze B11.

Forced-flat diario UTC con la convención exacta de B10 (flat durante la última
barra del día). Overnight imposible por construcción.
"""
from __future__ import annotations

import numpy as np

from b10alpha import portfolio as pf
from b11alpha.signal import M15_MS, REB_MS, H_BARS, signal_rows_1h

DAY_MS = 86_400_000


def selected_weights(longs: np.ndarray, shorts: np.ndarray,
                     beta: np.ndarray, rv: np.ndarray, config) -> np.ndarray:
    """Pesos para una selección explícita de largos/cortos.

    Mismo sizing que ``b10alpha.portfolio.target_weights`` (inverse-vol,
    neutralización de beta en 3 pasadas, caps de peso/gross/net) con dos
    diferencias: la selección top-k viene dada por la retención y la
    histéresis B11 (no por el orden por score), y la proyección/ajuste de net
    se aplica SOLO dentro del libro seleccionado, garantizando los límites
    congelados sobre los pesos finales. b10alpha no se modifica.
    """
    p = config["portfolio"]
    max_w = float(p["max_weight_per_asset"])
    max_gross = float(p["max_gross_exposure"])
    max_net = float(p["max_abs_net_exposure"])
    w = np.zeros(beta.shape[0])
    if longs.size == 0 or shorts.size == 0:
        return w
    inv_l = 1.0 / np.maximum(rv[longs], 1e-9)
    inv_s = 1.0 / np.maximum(rv[shorts], 1e-9)
    w[longs] = 0.5 * inv_l / inv_l.sum()
    w[shorts] = -0.5 * inv_s / inv_s.sum()
    book = np.zeros_like(w, dtype=bool)
    book[longs] = True
    book[shorts] = True
    b = np.where(np.isfinite(beta), beta, 1.0)
    for _ in range(3):
        denom = float(np.sum((b[book]) ** 2)) or 1.0
        port_beta = float(np.sum(w * b))
        w[book] -= port_beta * b[book] / denom
        w = np.clip(w, -max_w, max_w)
        gross = float(np.sum(np.abs(w)))
        if gross > max_gross and gross > 0:
            w *= max_gross / gross
        net = float(np.sum(w))
        if abs(net) > max_net:
            w[book] -= (net - np.sign(net) * max_net) / int(book.sum())
    w[~book] = 0.0
    return w


def decided_weights(z: np.ndarray, sides: np.ndarray, active: np.ndarray,
                    beta: np.ndarray, rv: np.ndarray, opens: np.ndarray,
                    allowed: np.ndarray, config, horizon: str,
                    rebalance: str) -> np.ndarray:
    """Programa de pesos decididos B11-A (ver docstring del módulo)."""
    p = config["portfolio"]
    kl, ks = int(p["max_long_positions"]), int(p["max_short_positions"])
    ml, ms = int(p["min_long_positions"]), int(p["min_short_positions"])
    h_bars = H_BARS[horizon]
    reb_ms = REB_MS[rebalance]
    n, S = z.shape
    decided = np.zeros((n, S))
    prev = np.zeros(S)
    held_side = np.zeros(S, dtype=np.int8)
    entry_row = np.full(S, -1, dtype=np.int64)
    day = opens // DAY_MS
    is_reb = ((opens + M15_MS) % reb_ms) == 0

    def _flat():
        held_side[:] = 0
        entry_row[:] = -1
        return np.zeros(S)

    for t in range(n):
        last_of_day_next = (t + 2 >= n) or (t + 1 < n and day[t + 1] != day[min(t + 2, n - 1)])
        if last_of_day_next:
            prev = _flat()
        elif is_reb[t]:
            hyst = sides[t]
            elig = active[t] & np.isfinite(z[t]) & np.isfinite(rv[t]) & (rv[t] > 1e-9)
            retained = (held_side != 0) & (hyst == held_side) & elig \
                & ((t - entry_row) < h_bars)
            ret_l = np.nonzero(retained & (held_side == 1))[0]
            ret_s = np.nonzero(retained & (held_side == -1))[0]
            longs, shorts = list(ret_l), list(ret_s)
            cand_l = np.nonzero(elig & (hyst == 1) & ~retained)[0]
            cand_s = np.nonzero(elig & (hyst == -1) & ~retained)[0]
            if allowed[t]:
                for s in cand_l[np.argsort(-z[t, cand_l])]:
                    if len(longs) >= kl:
                        break
                    longs.append(int(s))
                for s in cand_s[np.argsort(z[t, cand_s])]:
                    if len(shorts) >= ks:
                        break
                    shorts.append(int(s))
            if len(longs) < ml or len(shorts) < ms:
                prev = _flat()
            else:
                sel_l = np.array(longs[:kl], dtype=np.int64)
                sel_s = np.array(shorts[:ks], dtype=np.int64)
                tw = selected_weights(sel_l, sel_s, beta[t], rv[t], config)
                tw = pf.apply_no_trade_band(tw, prev, config)
                new_side = np.zeros(S, dtype=np.int8)
                new_side[sel_l] = 1
                new_side[sel_s] = -1
                new_side[np.abs(tw) < 1e-12] = 0
                started = (new_side != 0) & (new_side != held_side)
                entry_row[started] = t
                entry_row[new_side == 0] = -1
                held_side = new_side
                prev = tw
        decided[t] = prev
    return decided


def overnight_violations(decided: np.ndarray, opens: np.ndarray) -> int:
    """Días cuya última barra se mantiene con posición distinta de cero.

    decided[t] es efectivo durante la barra t+1; la posición que llegaría a la
    medianoche es decided[t] cuando t+1 es la última barra del día. El
    forced-flat diario exige que sea exactamente cero en todos los días.
    """
    day = opens // DAY_MS
    n = decided.shape[0]
    count = 0
    for t in range(n - 2):
        if day[t + 1] == day[t] and day[t + 2] != day[t + 1]:
            if np.abs(decided[t]).sum() > 1e-12:
                count += 1
    # última barra del panel: la posición decidida no tiene barra siguiente
    if np.abs(decided[n - 2]).sum() > 1e-12 if n >= 2 else False:
        count += 1
    return count
