"""Universo point-in-time B13: regla mensual congelada sobre el pool de 35.

Regla (idéntica a B10): top-12 por mediana trailing 30d del quote volume
diario (días UTC completos anteriores a la fecha de cómputo), mínimo 8,
antigüedad de listing >= 90 días, pool congelado. Cada refresh se journalea.
"""
from __future__ import annotations

import numpy as np

DAY_MS = 86_400_000


def compute_universe(rest, pool: list[str], *, asof_day_ms: int,
                     trailing_days: int = 30, top_k: int = 12, min_k: int = 8,
                     min_listing_days: int = 90) -> dict:
    """Selección determinista con datos públicos 1d hasta el día anterior."""
    start = asof_day_ms - trailing_days * DAY_MS
    listing_probe_start = asof_day_ms - (min_listing_days + 10) * DAY_MS
    scores: dict[str, float] = {}
    excluded: dict[str, str] = {}
    for symbol in sorted(pool):
        try:
            probe = rest.klines(symbol, interval="1d",
                                start_time=listing_probe_start,
                                end_time=asof_day_ms, limit=1000)
        except Exception:
            excluded[symbol] = "REST_ERROR"
            continue
        if not probe:
            excluded[symbol] = "NO_DATA"
            continue
        first_open = int(probe[0][0])
        if asof_day_ms - first_open < min_listing_days * DAY_MS:
            excluded[symbol] = "LISTING_TOO_RECENT"
            continue
        rows = [r for r in probe if start <= int(r[0]) < asof_day_ms]
        quotes = np.array([float(r[7]) for r in rows], dtype=float)
        if quotes.size < trailing_days // 2:
            excluded[symbol] = "INSUFFICIENT_COVERAGE"
            continue
        scores[symbol] = float(np.median(quotes))
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    active = sorted(s for s, _ in ranked[:top_k])
    return {
        "asof_day_ms": int(asof_day_ms),
        "active": active,
        "count": len(active),
        "sufficient": len(active) >= min_k,
        "scores": {s: round(v, 2) for s, v in ranked},
        "excluded": excluded,
        "rule": {"metric": "TRAILING_MEDIAN_DAILY_QUOTE_VOLUME",
                 "trailing_days": trailing_days, "top_k": top_k, "min_k": min_k,
                 "min_listing_days": min_listing_days},
    }


def month_start_ms(open_ms: int) -> int:
    """Inicio del mes UTC del timestamp dado (determinista, sin reloj local)."""
    from datetime import datetime, timezone
    d = datetime.fromtimestamp(open_ms / 1000, timezone.utc)
    return int(datetime(d.year, d.month, 1, tzinfo=timezone.utc).timestamp() * 1000)
