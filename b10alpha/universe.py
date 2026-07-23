"""Universo mensual point-in-time B10 (sin volumen futuro, sin retrospectiva)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

DAY_MS = 86_400_000


def month_starts(start_ms: int, end_ms: int) -> list[int]:
    """Inicios de mes UTC dentro de [start_ms, end_ms)."""
    out = []
    dt = datetime.fromtimestamp(start_ms / 1000, tz=timezone.utc)
    dt = dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    while True:
        ms = int(dt.timestamp() * 1000)
        if ms >= end_ms:
            break
        if ms >= start_ms:
            out.append(ms)
        dt = dt.replace(year=dt.year + 1, month=1) if dt.month == 12 else dt.replace(month=dt.month + 1)
    return out


def load_daily(root: Path, symbol: str) -> dict | None:
    path = root / "raw" / "daily" / f"{symbol}.json"
    if not path.is_file():
        return None
    rows = json.loads(path.read_text(encoding="utf-8"))
    if not rows:
        return None
    opens = np.array([int(r[0]) for r in rows], dtype=np.int64)
    quote = np.array([float(r[7]) for r in rows], dtype=np.float64)
    return {"opens": opens, "quote": quote}


def build_monthly_universe(root: Path, candidates: list[dict], config) -> dict:
    """Para cada inicio de mes: elegibles (>=90d listing, 30d cobertura) y top-12."""
    u = config["universe"]
    w = config["window"]
    trailing = u["ranking_trailing_days"]
    min_listing = u["min_days_since_listing"]
    months = month_starts(w["economic_start_ms"], w["economic_end_ms_exclusive"])
    daily = {}
    for cand in candidates:
        data = load_daily(root, cand["symbol"])
        if data is not None:
            daily[cand["symbol"]] = {"onboard_ms": cand["onboard_ms"], **data}
    universe: dict[str, list[str]] = {}
    for t in months:
        window_start = t - trailing * DAY_MS
        scored = []
        for symbol, d in daily.items():
            if d["onboard_ms"] > t - min_listing * DAY_MS:
                continue  # listado hace <90 días: no elegible
            mask = (d["opens"] >= window_start) & (d["opens"] < t)
            if int(mask.sum()) < trailing:
                continue  # cobertura trailing incompleta
            q = d["quote"][mask]
            if np.any(q <= 0):
                continue
            scored.append((symbol, float(np.median(q))))
        scored.sort(key=lambda item: (-item[1], item[0]))
        selected = [s for s, _ in scored[:u["max_active_symbols"]]]
        if len(selected) < u["min_active_symbols"]:
            selected = []  # mes FLAT: no forzar cartera incompleta
        universe[str(t)] = selected
    return universe


def union_symbols(universe: dict) -> list[str]:
    out: set[str] = set()
    for symbols in universe.values():
        out.update(symbols)
    return sorted(out)
