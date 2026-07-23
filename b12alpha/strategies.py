"""Estrategias B12: eventos de entrada → libro con tenencia hasta cierre/salida.

Reglas universales congeladas: peso fijo 0.25 por posición, máximo 4 por lado,
una entrada por símbolo y día UTC, cierre forzoso diario (decided=0 cuando la
siguiente barra es la última del día, convención B10) y overnight imposible.
Cada estrategia emite entradas (fila de decisión al cierre, símbolo, lado,
prioridad, salida opcional); el ensamblador construye la matriz decided[t]
efectiva en t+1 vía el simulador B10.
"""
from __future__ import annotations

import numpy as np

DAY_MS = 86_400_000


def flat_rows_mask(opens: np.ndarray) -> np.ndarray:
    n = opens.size
    day = opens // DAY_MS
    mask = np.zeros(n, dtype=bool)
    for t in range(n):
        if (t + 2 >= n) or (t + 1 < n and day[t + 1] != day[min(t + 2, n - 1)]):
            mask[t] = True
    return mask


def assemble_decided(entries: dict, opens: np.ndarray, n: int, S: int,
                     weight: float = 0.25, max_per_side: int = 4,
                     max_gross: float = 1.0) -> np.ndarray:
    """entries[t] = lista de (strength, symbol, side, exit_row|None).

    Respeta AMBOS límites congelados: máximo 4 posiciones por lado Y gross
    total <= 1.0 (con peso 0.25 ⇒ máximo 4 posiciones totales, prioridad por
    fuerza entre ambos lados).
    """
    decided = np.zeros((n, S))
    flat = flat_rows_mask(opens)
    day = opens // DAY_MS
    book: dict[int, tuple[int, int | None]] = {}
    entered_today: set[int] = set()
    for t in range(n):
        if t > 0 and day[t] != day[t - 1]:
            book.clear()
            entered_today.clear()
        if flat[t]:
            book.clear()
            continue
        book = {s: (sd, ex) for s, (sd, ex) in book.items() if ex is None or t < ex}
        for strength, s, side, ex in sorted(entries.get(t, ()), key=lambda e: (-e[0], e[1])):
            if s in book or s in entered_today:
                continue
            if sum(1 for sd, _ in book.values() if sd == side) >= max_per_side:
                continue
            if (len(book) + 1) * weight > max_gross + 1e-12:
                continue
            book[s] = (side, ex)
            entered_today.add(s)
        for s, (sd, _) in book.items():
            decided[t, s] = weight * sd
    return decided


def _candidates(t, active, *finites):
    mask = active[t].copy()
    for f in finites:
        mask &= np.isfinite(f[t])
    return np.nonzero(mask)[0]


def day_tsmom_entries(sig: dict, active: np.ndarray, *, hour: int, z_entry: float,
                      side_mode: str, residual: bool = False) -> dict:
    """Momentum del día en curso al cierre de la hora fija; hold hasta el cierre."""
    dsf = sig["resid_dsf"] if residual else sig["dsf"]
    sigma = sig["sigma_d"]
    rows = np.nonzero(sig["on_hour"] & (sig["hour"] == hour))[0]
    entries: dict[int, list] = {}
    for t in rows:
        out = []
        for s in _candidates(t, active, dsf, sigma):
            if sigma[t, s] < 1e-9:
                continue
            z = dsf[t, s] / sigma[t, s]
            if side_mode in ("sym", "long") and z >= z_entry:
                out.append((abs(z), int(s), 1, None))
            if side_mode in ("sym", "short") and z <= -z_entry:
                out.append((abs(z), int(s), -1, None))
        if out:
            entries[int(t)] = out
    return entries


def breakout_entries(sig: dict, mats: dict, active: np.ndarray, *, side_mode: str,
                     hours: tuple = tuple(range(4, 21)),
                     require_compression: bool = False,
                     compression_factor: float = 0.6) -> dict:
    """Ruptura del rango trailing 24h (extremos desplazados); hold hasta cierre."""
    close = mats["close"]
    hi, lo = sig["hi96"], sig["lo96"]
    rv = sig["rv24"]
    rv30 = sig["rv_mean_30d"]
    rows = np.nonzero(sig["on_hour"] & np.isin(sig["hour"], hours))[0]
    entries: dict[int, list] = {}
    for t in rows:
        out = []
        for s in _candidates(t, active, close, hi, lo, rv):
            if rv[t, s] < 1e-9:
                continue
            if require_compression:
                if not np.isfinite(rv30[t, s]) or not rv[t, s] < compression_factor * rv30[t, s]:
                    continue
            if side_mode in ("sym", "long") and close[t, s] > hi[t, s]:
                strength = (close[t, s] / hi[t, s] - 1.0) / rv[t, s]
                out.append((strength, int(s), 1, None))
            elif side_mode in ("sym", "short") and close[t, s] < lo[t, s]:
                strength = (lo[t, s] / close[t, s] - 1.0) / rv[t, s]
                out.append((strength, int(s), -1, None))
        if out:
            entries[int(t)] = out
    return entries


def funding_event_entries(sig: dict, active: np.ndarray, *, mode: str,
                          threshold: float = 0.0005, top_k: int = 2,
                          hold_bars: int = 8) -> dict:
    """Carry de funding: posición CONTRA el lado que paga (recibe funding).

    mode='event': entra a las 07:00/15:00 con predictor causal (media trailing
    4h del premium index) y sale 2h después (cruza el evento 08:00/16:00).
    mode='hold_day': entra a la 01:00 contra el funding trailing 3d extremo
    (top-k por |predictor|) y mantiene hasta el cierre (cruza 08:00 y 16:00).
    """
    if mode == "event":
        pred = sig["prem_mean16"]
        hours = (7, 15)
        exit_after = hold_bars
    else:
        pred = sig["funding_trail_3d"]
        hours = (1,)
        exit_after = None
    rows = np.nonzero(sig["on_hour"] & np.isin(sig["hour"], hours))[0]
    entries: dict[int, list] = {}
    for t in rows:
        cand = []
        for s in _candidates(t, active, pred):
            p = pred[t, s]
            if mode == "event" and abs(p) < threshold:
                continue
            if abs(p) <= 0:
                continue
            cand.append((abs(p), int(s), -1 if p > 0 else 1,
                         None if exit_after is None else int(t) + exit_after))
        cand.sort(key=lambda e: (-e[0], e[1]))
        if cand:
            entries[int(t)] = cand[:top_k]
    return entries


def xs_short_winners_entries(sig: dict, active: np.ndarray, *,
                             hours: tuple = (4, 8, 12, 16, 20), top_k: int = 2,
                             hold_bars: int = 8) -> dict:
    """Descendiente SHORT-only del hallazgo B11: corto de ganadores 2h extremos
    solo con dispersión cross-sectional caliente (percentil trailing 0.75)."""
    mom = sig["mom_2h"]
    rows = np.nonzero(sig["on_hour"] & np.isin(sig["hour"], hours) & sig["disp_hot"])[0]
    entries: dict[int, list] = {}
    for t in rows:
        cand = []
        for s in _candidates(t, active, mom):
            if mom[t, s] > 0:
                cand.append((mom[t, s], int(s), -1, int(t) + hold_bars))
        cand.sort(key=lambda e: (-e[0], e[1]))
        if cand:
            entries[int(t)] = cand[:top_k]
    return entries


def build_experiment_decided(spec: dict, sig: dict, mats: dict,
                             active: np.ndarray) -> np.ndarray:
    """Construye la matriz decided del experimento según su spec congelado."""
    n, S = mats["close"].shape
    fam = spec["family"]
    p = spec["params"]
    if fam in ("DAY_TSMOM", "RESIDUAL_DAY_TSMOM"):
        entries = day_tsmom_entries(sig, active, hour=p["hour"], z_entry=p["z_entry"],
                                    side_mode=p["side_mode"],
                                    residual=(fam == "RESIDUAL_DAY_TSMOM"))
    elif fam in ("BREAKOUT_RANGE", "VOL_COMPRESSION_BREAKOUT"):
        entries = breakout_entries(sig, mats, active, side_mode=p["side_mode"],
                                   require_compression=(fam == "VOL_COMPRESSION_BREAKOUT"),
                                   compression_factor=p.get("compression_factor", 0.6),
                                   hours=tuple(p.get("hours", range(4, 21))))
    elif fam == "FUNDING_EVENT_CARRY":
        entries = funding_event_entries(sig, active, mode=p["mode"],
                                        threshold=p.get("threshold", 0.0005),
                                        top_k=p.get("top_k", 2),
                                        hold_bars=p.get("hold_bars", 8))
    elif fam == "REVERSAL_OFFSPRING_SHORT_ONLY":
        entries = xs_short_winners_entries(sig, active, top_k=p.get("top_k", 2),
                                           hold_bars=p.get("hold_bars", 8))
    else:
        raise ValueError(f"familia desconocida: {fam}")
    return assemble_decided(entries, mats["opens"], n, S,
                            weight=p.get("weight", 0.25),
                            max_per_side=p.get("max_per_side", 4))
