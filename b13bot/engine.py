"""Motor de señal B13: paridad estructural con el backtest B10/B12.

No copia fórmulas: importa y ejecuta las MISMAS funciones de b12alpha sobre la
ventana trailing de barras 15m. La única adaptación es extender la grilla con
dos timestamps futuros (deterministas en la grilla 15m) para que la regla de
cierre forzoso del último día use tiempo real y no el borde del array.

Convenciones idénticas al backtest:
- decisión al cierre de la barra t; ejecución en la barra t+1;
- z = day_so_far / sigma_d al cierre de la hora 16 UTC (leg DAYMOM);
- ruptura de extremos trailing 96 desplazados con compresión rv24<cf*rv30
  (leg VCB, horas 4..20);
- peso por posición 0.125 por leg, máximo 4 por lado, gross<=1 por leg;
- ensemble = 0.5*decided_DAYMOM + 0.5*decided_VCB;
- decided=0 en la fila cuya barra siguiente es la última del día UTC.
"""
from __future__ import annotations

import numpy as np

from b12alpha import signals as sg
from b12alpha import strategies as st

M15_MS = 900_000
DAY_MS = 86_400_000


class EngineError(RuntimeError):
    pass


def build_window_matrices(symbols: list[str], history: dict, grid: np.ndarray) -> dict:
    """history[s] = dict de arrays alineados a `grid` (NaN donde falta barra)."""
    def col(field):
        return np.column_stack([history[s][field] for s in symbols])
    mats = {
        "opens": grid.astype(np.int64),
        "close": col("close"), "high": col("high"), "low": col("low"),
        "quote": col("quote"), "adv_usd": col("adv_usd"),
    }
    return mats


def build_leg_signals(mats: dict) -> dict:
    """Subconjunto exacto de señales B12 que usan las dos familias del candidato."""
    close = mats["close"]
    opens = mats["opens"]
    r15 = np.full_like(close, np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        r15[1:] = np.log(close[1:] / close[:-1])
    # rv24 con la MISMA regla de cobertura del backtest (b10alpha.features)
    from b10alpha.features import _rolling_std, _rolling_mean
    rv24 = _rolling_std(r15, 96)
    anchor = sg.prev_day_close_anchor(close, opens)
    dsf = sg.day_so_far(close, anchor)
    sigma_d = sg.daily_sigma(rv24)
    hi96, lo96 = sg.trailing_extremes(mats["high"], mats["low"], 96)
    rv_mean_30d = sg.rolling_mean(rv24, 30 * 96)
    return {
        "dsf": dsf, "sigma_d": sigma_d, "hi96": hi96, "lo96": lo96,
        "rv24": rv24, "rv_mean_30d": rv_mean_30d,
        "hour": sg.hour_utc(opens), "on_hour": sg.closes_on_hour(opens),
    }


def ensemble_decided(candidate: dict, mats: dict, active: np.ndarray) -> np.ndarray:
    """Matriz decided del ensemble congelado sobre la ventana, grilla extendida."""
    n, S = mats["close"].shape
    opens_ext = np.concatenate([mats["opens"],
                                [mats["opens"][-1] + M15_MS,
                                 mats["opens"][-1] + 2 * M15_MS]])
    sig = build_leg_signals(mats)
    decided = np.zeros((n + 2, S))
    for leg in candidate["strategy"]["legs"]:
        params = leg["params"]
        if leg["family"] == "DAY_TSMOM":
            entries = st.day_tsmom_entries(sig, active, hour=params["hour"],
                                           z_entry=params["z_entry"],
                                           side_mode=params["side_mode"])
        elif leg["family"] == "VOL_COMPRESSION_BREAKOUT":
            entries = st.breakout_entries(
                sig, mats, active, side_mode=params["side_mode"],
                require_compression=True,
                compression_factor=params["compression_factor"],
                hours=tuple(params["hours"]))
        else:
            raise EngineError(f"familia no congelada: {leg['family']}")
        part = st.assemble_decided(entries, opens_ext, n + 2, S,
                                   weight=params["weight"],
                                   max_per_side=candidate["strategy"]["assembly"]
                                   ["max_per_side_per_leg"])
        decided += float(leg["scale"]) * part
    return decided[:n]


def decision_row(candidate: dict, symbols: list[str], history: dict,
                 grid: np.ndarray, active_symbols: set[str]) -> dict:
    """Targets del ensemble para la ÚLTIMA barra cerrada de la grilla."""
    mats = build_window_matrices(symbols, history, grid)
    available = np.isfinite(mats["close"]) & np.isfinite(mats["quote"]) \
        & (np.nan_to_num(mats["quote"]) > 0)
    member = np.array([s in active_symbols for s in symbols])
    active = available & member[None, :]
    decided = ensemble_decided(candidate, mats, active)
    t = decided.shape[0] - 1
    sig = build_leg_signals(mats)
    diagnostics = {}
    for i, s in enumerate(symbols):
        z = (sig["dsf"][t, i] / sig["sigma_d"][t, i]
             if np.isfinite(sig["dsf"][t, i]) and np.isfinite(sig["sigma_d"][t, i])
             and sig["sigma_d"][t, i] > 1e-9 else None)
        comp = (bool(sig["rv24"][t, i] < candidate["strategy"]["legs"][1]["params"]
                     ["compression_factor"] * sig["rv_mean_30d"][t, i])
                if np.isfinite(sig["rv24"][t, i]) and np.isfinite(sig["rv_mean_30d"][t, i])
                else None)
        diagnostics[s] = {
            "active": bool(active[t, i]),
            "z_daymom": None if z is None else round(float(z), 4),
            "vol_compressed": comp,
            "target_weight": round(float(decided[t, i]), 6),
        }
    return {
        "row_open_ms": int(grid[t]),
        "hour_utc_close": int(sig["hour"][t]),
        "on_hour": bool(sig["on_hour"][t]),
        "targets": {s: float(decided[t, i]) for i, s in enumerate(symbols)
                    if abs(decided[t, i]) > 1e-12},
        "full_row": decided[t].tolist(),
        "diagnostics": diagnostics,
    }
