"""Atribución económica B11-A: ¿por qué rank IC > 0 con retorno bruto < 0?

Diagnóstico determinista sobre los resultados EXISTENTES de la campaña B11-A
(mandato USER 2026-07-23). No es una campaña: cero trials nuevos, cero tuning,
cero cambios de señal/costos, cero descargas, cero VALIDATION/TEST/OOS.

Método:
1. Replay exacto de los 3 trials seleccionados (mejor bruto, menor turnover,
   mejor IC) y verificación del ``pnl_series_sha256`` contra el registry: si un
   hash no reproduce, el diagnóstico se detiene (posible bug material).
2. Diagnósticos a nivel de SEÑAL (sin cartera): spread por cuantiles del
   forward return al horizonte, monotonicidad, spread de cola negociable
   (top-4 − bottom-4), spread full-rank (análogo P&L del rank IC) y
   dependencia de la primera barra/hora.
3. Waterfall de construcción: variantes incrementales desde la captura cruda
   de la señal (1h, EW, overnight) hasta la construcción congelada exacta
   (la variante final DEBE igualar bit a bit los pesos del trial congelado).
4. Descomposición LONG/SHORT, holding real, truncación por forced-flat,
   estabilidad (fold/mes/símbolo/hora UTC/régimen) y edge por turnover.

Las reglas de clasificación están congeladas en ``classify()`` ANTES de
observar los números; el módulo no selecciona ni reinterpreta resultados.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from b10alpha import backtest as bt
from b10alpha import campaign as b10camp
from b10alpha import strategies as st
from b11alpha import campaign as camp
from b11alpha import schedule as sch
from b11alpha import signal as sig

DAY_MS = 86_400_000
H1_MS = 3_600_000
M15_MS = 900_000

# Trials bajo estudio (congelados por las categorías del mandato de diagnóstico:
# mejor bruto, menor turnover, mejor rank IC; duplicados eliminados).
SELECTED_TRIALS = (
    "B11A-002-H4H-R2H-L1H",   # mejor retorno bruto (-0.0309)
    "B11A-007-H2H-R8H-L1H",   # menor turnover (310); mejor neto BASE/ADVERSE
    "B11A-001-H2H-R2H-L1H",   # mejor rank IC (+0.0294)
)

REGISTRY_PATH = Path(__file__).resolve().parents[1] / \
    "docs/gates/b11/evidence/B11_A_TRIAL_REGISTRY.jsonl"


class AttributionError(RuntimeError):
    pass


def load_registry_specs() -> dict:
    """Specs y hashes esperados de los trials seleccionados, desde el registry."""
    planned, complete = {}, {}
    for line in REGISTRY_PATH.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if rec.get("phase") == "PLANNED":
            planned[rec["trial_id"]] = rec
        elif rec.get("phase") == "COMPLETE" and rec.get("result") == "COMPLETE":
            complete[rec["trial_id"]] = rec
    out = {}
    for tid in SELECTED_TRIALS:
        if tid not in planned or tid not in complete:
            raise AttributionError(f"trial {tid} ausente del registry")
        out[tid] = {"spec": planned[tid]["spec"],
                    "expected_pnl_sha256": complete[tid]["metrics"]["pnl_series_sha256"],
                    "expected_gross": complete[tid]["metrics"]["gross_return"],
                    "expected_turnover": complete[tid]["metrics"]["turnover_total"]}
    return out


# --------------------------------------------------------------------------- #
# utilidades comunes
# --------------------------------------------------------------------------- #
def eco_segment(opens: np.ndarray, runtime) -> slice:
    rows = np.nonzero((opens >= runtime["window"]["economic_start_ms"])
                      & (opens < runtime["splits"]["train"]["end_ms_exclusive"]))[0]
    return slice(int(rows[0]), int(rows[-1]) + 1)


def engine_held(decided_seg: np.ndarray, quote_seg: np.ndarray,
                opens_seg: np.ndarray, config, *, day_flat: bool = True) -> np.ndarray:
    """Réplica exacta de la evolución de posiciones de ``b10alpha.backtest.simulate``
    (contrato t+1, flat al arrancar el día, cierre permitido sin liquidez,
    escalado por cap de participación), sin la contabilidad de costos. La
    conciliación del caller exige igualdad exacta con el motor. ``day_flat``
    False sólo se usa en la variante diagnóstica overnight del waterfall."""
    c = config["costs"]
    equity = float(c["equity_notional_usdt"])
    max_part = float(c["max_participation_of_bar_quote_volume"])
    n, S = decided_seg.shape
    day = opens_seg // DAY_MS
    held = np.zeros(S)
    out = np.zeros((n, S))
    for t in range(n):
        target = decided_seg[t - 1].copy() if t > 0 else np.zeros(S)
        if day_flat and t > 0 and day[t] != day[t - 1]:
            target = np.zeros(S)
        delta = target - held
        for s in np.nonzero(np.abs(delta) > 1e-12)[0]:
            trade_notional = abs(delta[s]) * equity
            q = quote_seg[t, s]
            bar_q = q if np.isfinite(q) and q > 0 else 0.0
            if bar_q <= 0:
                if abs(target[s]) < abs(held[s]):
                    pass                     # cierre permitido
                else:
                    delta[s] = 0.0
                    continue
            else:
                participation = trade_notional / bar_q
                if participation > max_part:
                    delta[s] *= max_part / participation
        held = held + delta
        out[t] = held
    return out


def seg_returns(close_seg: np.ndarray) -> np.ndarray:
    """Retornos por barra sobre el segmento, como los calcula el motor."""
    r = np.zeros_like(close_seg)
    with np.errstate(invalid="ignore", divide="ignore"):
        r[1:] = close_seg[1:] / close_seg[:-1] - 1.0
    return np.where(np.isfinite(r), r, 0.0)


def flat_rows_mask(opens: np.ndarray) -> np.ndarray:
    """Filas donde la convención B10 exige pesos decididos = 0 (fin de día)."""
    n = opens.size
    day = opens // DAY_MS
    mask = np.zeros(n, dtype=bool)
    for t in range(n):
        if (t + 2 >= n) or (t + 1 < n and day[t + 1] != day[min(t + 2, n - 1)]):
            mask[t] = True
    return mask


# --------------------------------------------------------------------------- #
# 1) diagnósticos a nivel de señal (sin cartera)
# --------------------------------------------------------------------------- #
def signal_level_diagnostics(z: np.ndarray, close: np.ndarray, active: np.ndarray,
                             opens: np.ndarray, seg: slice, horizon: str,
                             folds: list[dict], *, n_quantiles: int = 4,
                             top_k: int = 4) -> dict:
    """Spread por cuantiles, cola negociable, full-rank y primera barra/hora."""
    h_bars = sig.H_BARS[horizon]
    fwd = st.forward_returns(close, h_bars)          # [t, t+H]
    fwd_skip1 = np.full_like(close, np.nan)          # [t+1 barra, t+H]
    with np.errstate(invalid="ignore", divide="ignore"):
        fwd_skip1[:-h_bars] = close[h_bars:] / close[1:-h_bars + 1 or None] - 1.0
    fwd_skip4 = np.full_like(close, np.nan)          # [t+1h, t+H]
    if h_bars > 4:
        with np.errstate(invalid="ignore", divide="ignore"):
            fwd_skip4[:-h_bars] = close[h_bars:] / close[4:-h_bars + 4 or None] - 1.0

    is_sig = sig.signal_rows_1h(opens)
    rows = np.nonzero(is_sig[seg.start:seg.stop])[0] + seg.start
    q_sums = np.zeros(n_quantiles)
    q_counts = np.zeros(n_quantiles)
    per_row = []                                     # (row, tail, fullrank, mid)
    tail_skip1, tail_skip4 = [], []
    for t in rows:
        mask = active[t] & np.isfinite(z[t]) & np.isfinite(fwd[t])
        k = int(mask.sum())
        if k < 2 * top_k:
            continue
        idx = np.nonzero(mask)[0]
        order = idx[np.argsort(z[t, idx])]           # ascendente en z
        f = fwd[t]
        # cuantiles por rank de z
        edges = np.linspace(0, k, n_quantiles + 1, dtype=int)
        qm = []
        for q in range(n_quantiles):
            grp = order[edges[q]:edges[q + 1]]
            m = float(np.mean(f[grp]))
            qm.append(m)
            q_sums[q] += m
            q_counts[q] += 1
        top = order[-top_k:]                          # z alto = pasado perdedor = LONG
        bot = order[:top_k]
        tail = float(np.mean(f[top]) - np.mean(f[bot]))
        fullrank_w = np.argsort(np.argsort(z[t, idx])).astype(float)
        fullrank_w -= fullrank_w.mean()
        denom = np.sum(np.abs(fullrank_w)) or 1.0
        fullrank = float(np.sum(fullrank_w / denom * f[idx]) * 2.0)
        mid = qm[n_quantiles // 2] - qm[n_quantiles // 2 - 1]
        per_row.append((int(t), tail, fullrank, float(mid)))
        f1 = fwd_skip1[t]
        if np.all(np.isfinite(f1[top])) and np.all(np.isfinite(f1[bot])):
            tail_skip1.append(float(np.mean(f1[top]) - np.mean(f1[bot])))
        f4 = fwd_skip4[t]
        if h_bars > 4 and np.all(np.isfinite(f4[top])) and np.all(np.isfinite(f4[bot])):
            tail_skip4.append(float(np.mean(f4[top]) - np.mean(f4[bot])))

    q_means = [float(q_sums[q] / q_counts[q]) if q_counts[q] else None
               for q in range(n_quantiles)]
    tails = np.array([x[1] for x in per_row])
    fulls = np.array([x[2] for x in per_row])
    row_ids = np.array([x[0] for x in per_row])
    fold_tail = []
    for fold in folds:
        in_f = (row_ids >= fold["test_start_row"]) & (row_ids < fold["test_end_row"])
        fold_tail.append(float(np.mean(tails[in_f])) if in_f.any() else None)
    mono = all(q_means[i] is not None and q_means[i + 1] is not None
               and q_means[i] <= q_means[i + 1] for i in range(n_quantiles - 1))
    valid_fold_tail = [x for x in fold_tail if x is not None]
    return {
        "horizon": horizon, "n_signal_rows_used": len(per_row),
        "quantile_mean_fwd": q_means,
        "quantile_monotonic_increasing": bool(mono),
        "top_minus_bottom_quantile": (None if q_means[0] is None or q_means[-1] is None
                                      else round(q_means[-1] - q_means[0], 8)),
        "tradeable_tail_spread_mean_per_row": float(np.mean(tails)),
        "tradeable_tail_spread_positive_row_fraction": float(np.mean(tails > 0)),
        "fullrank_spread_mean_per_row": float(np.mean(fulls)),
        "mid_quantile_spread_mean_per_row": float(np.mean([x[3] for x in per_row])),
        "tail_spread_skip_first_bar_mean": (float(np.mean(tail_skip1)) if tail_skip1 else None),
        "tail_spread_skip_first_hour_mean": (float(np.mean(tail_skip4)) if tail_skip4 else None),
        "fold_tail_spread_means": fold_tail,
        "fold_tail_spread_positive_fraction": (float(np.mean([x > 0 for x in valid_fold_tail]))
                                               if valid_fold_tail else None),
    }


# --------------------------------------------------------------------------- #
# 2) waterfall de construcción (variantes incrementales, bruto sin costos)
# --------------------------------------------------------------------------- #
def variant_weights(z, sides, active, beta, rv, opens, allowed, config, *,
                    reb_ms: int, forced_flat: bool, use_hysteresis: bool,
                    horizon_bars: int | None, sizing: str,
                    beta_neutral_caps: bool, band: bool) -> np.ndarray:
    """Constructor paramétrico. Con todos los flags al valor congelado DEBE
    reproducir bit a bit ``sch.decided_weights`` (se verifica en el caller)."""
    p = config["portfolio"]
    kl, ks = int(p["max_long_positions"]), int(p["max_short_positions"])
    ml, ms = int(p["min_long_positions"]), int(p["min_short_positions"])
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
        if forced_flat and last_of_day_next:
            prev = _flat()
        elif is_reb[t]:
            elig = active[t] & np.isfinite(z[t]) & np.isfinite(rv[t]) & (rv[t] > 1e-9)
            if use_hysteresis:
                hyst = sides[t]
            else:
                hyst = np.where(z[t] > 0, 1, np.where(z[t] < 0, -1, 0)).astype(np.int8)
                hyst[~np.isfinite(z[t])] = 0
            if horizon_bars is not None:
                retained = (held_side != 0) & (hyst == held_side) & elig \
                    & ((t - entry_row) < horizon_bars)
            else:
                retained = np.zeros(S, dtype=bool)
            ret_l = np.nonzero(retained & (held_side == 1))[0]
            ret_s = np.nonzero(retained & (held_side == -1))[0]
            longs, shorts = list(ret_l), list(ret_s)
            cand_l = np.nonzero(elig & (hyst == 1) & ~retained)[0]
            cand_s = np.nonzero(elig & (hyst == -1) & ~retained)[0]
            entries_ok = allowed[t] if use_hysteresis else True
            if entries_ok:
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
                if sizing == "ew" and not beta_neutral_caps:
                    tw = np.zeros(S)
                    tw[sel_l] = 0.5 / sel_l.size
                    tw[sel_s] = -0.5 / sel_s.size
                else:
                    tw = sch.selected_weights(sel_l, sel_s, beta[t], rv[t], config)
                if band:
                    from b10alpha import portfolio as pf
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


def construction_waterfall(z, sides, active, F, mats, opens, allowed, runtime, seg,
                           spec, frozen_decided) -> list[dict]:
    """Bruto de cada variante incremental hasta la construcción congelada.

    El bruto de cada variante se calcula con la MISMA evolución de posiciones
    del motor (``engine_held``); la única excepción declarada es V1, que
    permite overnight (day_flat=False) para medir la captura cruda de la señal.
    """
    reb_ms = sig.REB_MS[spec["rebalance"]]
    h_bars = sig.H_BARS[spec["horizon"]]
    beta, rv = F["beta"], F["rv24"]
    r_seg = seg_returns(mats["close"][seg])
    steps = [
        ("V1_RAW_SIGNAL_1H_EW_OVERNIGHT",
         dict(reb_ms=H1_MS, forced_flat=False, use_hysteresis=False,
              horizon_bars=None, sizing="ew", beta_neutral_caps=False, band=False)),
        ("V2_PLUS_FORCED_FLAT_DAILY",
         dict(reb_ms=H1_MS, forced_flat=True, use_hysteresis=False,
              horizon_bars=None, sizing="ew", beta_neutral_caps=False, band=False)),
        ("V3_PLUS_REBALANCE_GRID",
         dict(reb_ms=reb_ms, forced_flat=True, use_hysteresis=False,
              horizon_bars=None, sizing="ew", beta_neutral_caps=False, band=False)),
        ("V4_PLUS_HYSTERESIS_REGIME",
         dict(reb_ms=reb_ms, forced_flat=True, use_hysteresis=True,
              horizon_bars=None, sizing="ew", beta_neutral_caps=False, band=False)),
        ("V5_PLUS_RETENTION_HORIZON",
         dict(reb_ms=reb_ms, forced_flat=True, use_hysteresis=True,
              horizon_bars=h_bars, sizing="ew", beta_neutral_caps=False, band=False)),
        ("V6_PLUS_INVVOL_BETA_CAPS",
         dict(reb_ms=reb_ms, forced_flat=True, use_hysteresis=True,
              horizon_bars=h_bars, sizing="invvol", beta_neutral_caps=True, band=False)),
        ("V7_PLUS_NO_TRADE_BAND_FROZEN",
         dict(reb_ms=reb_ms, forced_flat=True, use_hysteresis=True,
              horizon_bars=h_bars, sizing="invvol", beta_neutral_caps=True, band=True)),
    ]
    out = []
    prev_gross = None
    for name, kw in steps:
        decided = variant_weights(z, sides, active, beta, rv, opens, allowed,
                                  runtime, **kw)
        if name == "V7_PLUS_NO_TRADE_BAND_FROZEN":
            if not np.array_equal(decided, frozen_decided):
                raise AttributionError(
                    "la variante final del waterfall no reproduce los pesos congelados")
        day_flat = kw["forced_flat"]
        held = engine_held(decided[seg], mats["quote"][seg], opens[seg], runtime,
                           day_flat=day_flat)
        gross = float(np.sum(held * r_seg))
        turnover = float(np.sum(np.abs(np.diff(np.vstack([np.zeros((1, held.shape[1])),
                                                          held]), axis=0))))
        out.append({"variant": name, "gross_return": round(gross, 6),
                    "delta_vs_previous": (None if prev_gross is None
                                          else round(gross - prev_gross, 6)),
                    "turnover_total": round(turnover, 2),
                    "avg_gross_exposure": round(float(np.mean(np.sum(np.abs(held), axis=1))), 4)})
        prev_gross = gross
    return out


# --------------------------------------------------------------------------- #
# 3) descomposición del trial congelado
# --------------------------------------------------------------------------- #
def frozen_trial_decomposition(held_seg, r_seg, opens_seg, allowed_seg, folds,
                               seg_start, symbols) -> dict:
    n, S = held_seg.shape
    pnl_mat = held_seg * r_seg
    pnl = np.sum(pnl_mat, axis=1)
    long_pnl = float(np.sum(np.where(held_seg > 0, held_seg, 0.0) * r_seg))
    short_pnl = float(np.sum(np.where(held_seg < 0, held_seg, 0.0) * r_seg))
    per_symbol = np.sum(pnl_mat, axis=0)

    seg_opens = opens_seg
    hours = ((seg_opens // H1_MS) % 24).astype(int)
    by_hour = {f"{h:02d}": round(float(np.sum(pnl[hours == h])), 6) for h in range(24)}
    months = {}
    for t in range(pnl.size):
        mk = camp.month_key(int(seg_opens[t]))
        months[mk] = months.get(mk, 0.0) + float(pnl[t])
    regime = {"normal": round(float(np.sum(pnl[allowed_seg])), 6),
              "extreme_vol": round(float(np.sum(pnl[~allowed_seg])), 6)}
    fold_gross = []
    for fold in folds:
        a, b = fold["test_start_row"] - seg_start, fold["test_end_row"] - seg_start
        fold_gross.append(round(float(np.sum(pnl[max(a, 0):max(b, 0)])), 6))

    # trades: tramo maximal con signo constante por símbolo (posición del motor)
    trades = []
    day = seg_opens // DAY_MS
    for s in range(S):
        side = np.sign(held_seg[:, s])
        t = 0
        while t < n:
            if side[t] == 0:
                t += 1
                continue
            start = t
            sgn = side[t]
            ret = 0.0
            while t < n and side[t] == sgn:
                ret += held_seg[t, s] * r_seg[t, s]
                t += 1
            end = t - 1
            # un cierre por forced-flat deja la última barra mantenida en la
            # penúltima del día (o el motor fuerza flat al arrancar el día)
            ended_by_flat = ((end + 2 < n and day[end + 2] != day[end + 1])
                             or (end + 1 < n and day[end + 1] != day[end]))
            trades.append({"symbol": s, "side": int(sgn), "bars": end - start + 1,
                           "ret": ret, "forced_flat_exit": bool(ended_by_flat)})
    n_tr = len(trades)
    tr_ret = np.array([x["ret"] for x in trades]) if trades else np.array([0.0])
    tr_bars = np.array([x["bars"] for x in trades]) if trades else np.array([0])
    ff = np.array([x["forced_flat_exit"] for x in trades]) if trades else np.array([False])
    long_tr = [x for x in trades if x["side"] > 0]
    short_tr = [x for x in trades if x["side"] < 0]

    total = float(np.sum(pnl))
    return {
        "gross_total": round(total, 6),
        "long_short": {
            "gross_long": round(long_pnl, 6), "gross_short": round(short_pnl, 6),
            "long_share_of_gross": (round(long_pnl / total, 4) if abs(total) > 1e-12 else None),
            "long_trades": len(long_tr), "short_trades": len(short_tr),
            "long_hit_rate": (round(float(np.mean([x["ret"] > 0 for x in long_tr])), 4)
                              if long_tr else None),
            "short_hit_rate": (round(float(np.mean([x["ret"] > 0 for x in short_tr])), 4)
                               if short_tr else None),
            "long_mean_ret_per_trade": (round(float(np.mean([x["ret"] for x in long_tr])), 8)
                                        if long_tr else None),
            "short_mean_ret_per_trade": (round(float(np.mean([x["ret"] for x in short_tr])), 8)
                                         if short_tr else None),
        },
        "trades": {
            "count": n_tr,
            "mean_ret": round(float(np.mean(tr_ret)), 8),
            "hit_rate": round(float(np.mean(tr_ret > 0)), 4),
            "holding_bars_mean": round(float(np.mean(tr_bars)), 2),
            "holding_bars_p50": float(np.percentile(tr_bars, 50)),
            "holding_bars_p90": float(np.percentile(tr_bars, 90)),
            "forced_flat_exit_fraction": round(float(np.mean(ff)), 4),
            "forced_flat_exit_mean_ret": (round(float(np.mean(tr_ret[ff])), 8)
                                          if ff.any() else None),
            "completed_exit_mean_ret": (round(float(np.mean(tr_ret[~ff])), 8)
                                        if (~ff).any() else None),
        },
        "per_symbol_gross": {symbols[s]: round(float(per_symbol[s]), 6)
                             for s in range(S) if abs(per_symbol[s]) > 1e-9},
        "positive_symbols": int(np.sum(per_symbol > 1e-9)),
        "negative_symbols": int(np.sum(per_symbol < -1e-9)),
        "by_month_gross": {str(k): round(v, 6) for k, v in sorted(months.items())},
        "positive_months": int(sum(1 for v in months.values() if v > 0)),
        "by_hour_utc_gross": by_hour,
        "by_regime_gross": regime,
        "fold_gross": fold_gross,
        "loss_concentration_worst_day_fraction": _worst_day_fraction(pnl, seg_opens),
    }


def _worst_day_fraction(pnl: np.ndarray, seg_opens: np.ndarray):
    day_pnl: dict[int, float] = {}
    for t in range(pnl.size):
        d = int(seg_opens[t] // DAY_MS)
        day_pnl[d] = day_pnl.get(d, 0.0) + float(pnl[t])
    total_abs = sum(abs(v) for v in day_pnl.values()) or 1.0
    return round(max((abs(v) for v in day_pnl.values()), default=0.0) / total_abs, 4)


# --------------------------------------------------------------------------- #
# 4) alineación IC–P&L por fold
# --------------------------------------------------------------------------- #
def ic_pnl_alignment(z, close, active, opens, seg, horizon, folds,
                     signal_diag, fold_gross) -> dict:
    h_bars = sig.H_BARS[horizon]
    fwd = st.forward_returns(close, h_bars)
    is_sig = sig.signal_rows_1h(opens)
    fold_ics = []
    for fold in folds:
        rows = np.nonzero(is_sig[fold["test_start_row"]:fold["test_end_row"]])[0] \
            + fold["test_start_row"]
        ics = bt.rank_ic(z, fwd, active, rows)
        fold_ics.append(float(np.mean(ics)) if ics else None)
    tail = signal_diag["fold_tail_spread_means"]
    pairs_ic_tail = [(a, b) for a, b in zip(fold_ics, tail) if a is not None and b is not None]
    pairs_ic_gross = [(a, g) for a, g in zip(fold_ics, fold_gross) if a is not None]

    def _corr(pairs):
        if len(pairs) < 3:
            return None
        x = np.array([p[0] for p in pairs])
        y = np.array([p[1] for p in pairs])
        sx, sy = np.std(x), np.std(y)
        if sx < 1e-15 or sy < 1e-15:
            return None
        return round(float(np.corrcoef(x, y)[0, 1]), 4)

    return {
        "fold_ics": [None if v is None else round(v, 6) for v in fold_ics],
        "fold_tail_spreads": [None if v is None else round(v, 8) for v in tail],
        "fold_portfolio_gross": fold_gross,
        "corr_ic_vs_tail_spread": _corr(pairs_ic_tail),
        "corr_ic_vs_portfolio_gross": _corr(pairs_ic_gross),
        "folds_ic_positive_tail_negative": sum(1 for a, b in pairs_ic_tail if a > 0 and b < 0),
        "folds_ic_positive_gross_negative": sum(1 for a, g in pairs_ic_gross if a > 0 and g < 0),
    }


# --------------------------------------------------------------------------- #
# 5) clasificación con reglas congeladas (declaradas antes de ver resultados)
# --------------------------------------------------------------------------- #
def classify(trial_results: list[dict]) -> dict:
    """Reglas congeladas:

    B (PORTFOLIO_CONSTRUCTION_DESTROYS_GROSS_EDGE) exige, en ≥1 trial:
      - spread de cola negociable medio > 0 y ≥5/8 folds con spread positivo, Y
      - la variante cruda V1 (captura EW 1h de la misma señal) con bruto > 0, Y
      - un paso concreto del waterfall con delta negativo que vuelve el
        acumulado ≤ 0 (componente responsable identificable).
    A (REVERSAL_SIGNAL_ECONOMICALLY_NULL) exige, en TODOS los trials:
      - spread de cola negociable ≤ 0 o inestable (<5/8 folds positivos), Y
      - variante cruda V1 con bruto ≤ 0 (la construcción no es la causa
        principal: ni la captura cruda de la señal gana).
    C (B11_ATTRIBUTION_INCONCLUSIVE) en cualquier otro caso.
    """
    b_candidates, a_votes = [], []
    for tr in trial_results:
        sd = tr["signal_level"]
        wf = tr["waterfall"]
        tail_pos = sd["tradeable_tail_spread_mean_per_row"] > 0
        folds_ok = (sd["fold_tail_spread_positive_fraction"] or 0) >= 5 / 8
        v1 = wf[0]["gross_return"]
        cum_flip = None
        for stepped in wf[1:]:
            if stepped["delta_vs_previous"] is not None and \
                    stepped["delta_vs_previous"] < 0 and stepped["gross_return"] <= 0:
                cum_flip = stepped["variant"]
                break
        if tail_pos and folds_ok and v1 > 0 and cum_flip:
            b_candidates.append({"trial_id": tr["trial_id"], "flip_step": cum_flip,
                                 "v1_gross": v1})
        a_votes.append((not (tail_pos and folds_ok)) and v1 <= 0)
    if b_candidates:
        return {"classification": "PORTFOLIO_CONSTRUCTION_DESTROYS_GROSS_EDGE",
                "evidence": b_candidates}
    if all(a_votes):
        return {"classification": "REVERSAL_SIGNAL_ECONOMICALLY_NULL",
                "evidence": {"all_trials_tail_spread_weak_and_raw_capture_nonpositive": True}}
    return {"classification": "B11_ATTRIBUTION_INCONCLUSIVE",
            "evidence": {"mixed_signals_between_trials": [
                {"trial_id": tr["trial_id"],
                 "tail_mean": tr["signal_level"]["tradeable_tail_spread_mean_per_row"],
                 "v1_gross": tr["waterfall"][0]["gross_return"]}
                for tr in trial_results]}}


# --------------------------------------------------------------------------- #
# orquestación
# --------------------------------------------------------------------------- #
def run_attribution(mats, active, F, runtime, b11, symbols, *, log=print) -> dict:
    opens = mats["opens"]
    close = mats["close"]
    seg = eco_segment(opens, runtime)
    folds = b10camp.make_folds(opens, runtime)
    specs = load_registry_specs()

    log("precomputando señal 1h, histéresis y régimen (lookback 1h)...", flush=True)
    allowed = sig.entries_allowed_series(F, b11)
    z = sig.b11_signal(F, mats, active, "1h", b11)
    sides = sig.hysteresis_sides(z, opens, allowed, b11)

    trial_results = []
    for tid in SELECTED_TRIALS:
        info = specs[tid]
        spec = info["spec"]
        log(f"replay {tid}...", flush=True)
        decided = sch.decided_weights(z, sides, active, F["beta"], F["rv24"], opens,
                                      allowed, runtime, spec["horizon"], spec["rebalance"])
        res = bt.simulate(opens[seg], close[seg], mats["quote"][seg], mats["adv_usd"][seg],
                          mats["funding_applied"][seg], decided[seg], runtime, "TAKER_BASE")
        pnl_sha = hashlib.sha256(res["pnl_net_series"].tobytes()).hexdigest()
        if pnl_sha != info["expected_pnl_sha256"]:
            raise AttributionError(
                f"replay de {tid} no reproduce pnl_series_sha256 del registry: "
                f"esperado {info['expected_pnl_sha256']}, obtenido {pnl_sha}")
        held_seg = engine_held(decided[seg], mats["quote"][seg], opens[seg], runtime,
                               day_flat=True)
        r_seg = seg_returns(close[seg])
        gross_direct = float(np.sum(held_seg * r_seg))
        per_symbol_direct = np.sum(held_seg * r_seg, axis=0)
        recon = {
            "pnl_sha256_matches_registry": True,
            "gross_engine": round(res["gross_return"], 8),
            "gross_reconstructed_held_times_r": round(gross_direct, 8),
            "gross_matches": bool(abs(res["gross_return"] - gross_direct) < 1e-9),
            "gross_matches_registry": bool(abs(res["gross_return"] - info["expected_gross"]) < 1e-9),
            "per_symbol_sum_matches_gross": bool(
                abs(float(np.sum(res["per_symbol_pnl"])) - res["gross_return"]) < 1e-9),
            "per_symbol_reconstruction_matches": bool(
                np.allclose(per_symbol_direct, res["per_symbol_pnl"], atol=1e-9)),
            "turnover_matches_registry": bool(
                abs(res["turnover_total"] - info["expected_turnover"]) < 1e-6),
        }
        if not all(v for k, v in recon.items() if isinstance(v, bool)):
            raise AttributionError(f"conciliación de P&L falló en {tid}: {recon}")

        sd = signal_level_diagnostics(z, close, active, opens, seg, spec["horizon"], folds)
        wf = construction_waterfall(z, sides, active, F, mats, opens, allowed, runtime,
                                    seg, spec, decided)
        dec = frozen_trial_decomposition(held_seg, r_seg, opens[seg], allowed[seg],
                                         folds, seg.start, symbols)
        align = ic_pnl_alignment(z, close, active, opens, seg, spec["horizon"], folds,
                                 sd, dec["fold_gross"])
        turnover = res["turnover_total"]
        trial_results.append({
            "trial_id": tid, "horizon": spec["horizon"], "rebalance": spec["rebalance"],
            "lookback": spec["params"]["lookback"],
            "reconciliation": recon,
            "signal_level": sd,
            "waterfall": wf,
            "decomposition": dec,
            "ic_pnl_alignment": align,
            "turnover": {
                "total": round(turnover, 2),
                "gross_per_unit_turnover": (round(res["gross_return"] / turnover, 8)
                                            if turnover > 0 else None),
                "gross_per_trade": (round(res["gross_return"] / dec["trades"]["count"], 8)
                                    if dec["trades"]["count"] else None),
            },
        })
        log(f"{tid}: tail_spread={sd['tradeable_tail_spread_mean_per_row']:+.6f} "
            f"fullrank={sd['fullrank_spread_mean_per_row']:+.6f} "
            f"V1_raw={wf[0]['gross_return']:+.4f} frozen={wf[-1]['gross_return']:+.4f}",
            flush=True)

    verdict = classify(trial_results)
    return {"trials": trial_results, "verdict": verdict}


def main(argv=None) -> int:
    """Ejecuta el diagnóstico completo y escribe la evidencia versionada."""
    from b10alpha import dataset as ds
    from b10alpha import features as ft
    from b11alpha import config as cfg

    bundle_cfg = cfg.load_all()
    b11, runtime = bundle_cfg["b11"], bundle_cfg["runtime"]
    print(f"identidad dataset verificada: {bundle_cfg['identity']}", flush=True)
    print("cargando panel TRAIN B10 (hashes verificados, sellados intactos)...", flush=True)
    bundle = ds.load_train_panel()
    mats = ft.build_panel_matrices(bundle)
    active = ft.active_mask(bundle, mats)
    F = ft.compute_features(bundle, mats, active)

    out = run_attribution(mats, active, F, runtime, b11, bundle["symbols"])
    out["schema"] = "track-b-b11-reversal-attribution-v1"
    out["date"] = "2026-07-23"
    out["dataset"] = {"dataset_id": bundle["dataset_id"],
                      "manifest_sha256": bundle_cfg["identity"]["manifest_sha256"],
                      "economic_split": "TRAIN"}
    out["inputs"] = {
        "registry_path": str(REGISTRY_PATH.relative_to(REGISTRY_PATH.parents[4])),
        "registry_sha256": hashlib.sha256(REGISTRY_PATH.read_bytes()).hexdigest(),
        "selected_trials": list(SELECTED_TRIALS),
        "selection_rule": "mejor bruto, menor turnover, mejor rank IC; sin duplicados",
    }
    out["safety"] = {
        "new_trials": 0, "tuning": False, "downloads": 0, "maker_simulated": False,
        "validation_consumed": False, "test_consumed": False, "oos_consumed": False,
        "exchange_orders": 0, "b11_frozen_params_modified": False,
    }
    target = REGISTRY_PATH.parent / "B11_REVERSAL_ATTRIBUTION_RESULT_2026-07-23.json"
    target.write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str) + "\n",
                      encoding="utf-8", newline="\n")
    print("=" * 68, flush=True)
    print(f"CLASIFICACION: {out['verdict']['classification']}", flush=True)
    print(f"evidencia: {target}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
