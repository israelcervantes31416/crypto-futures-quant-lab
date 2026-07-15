"""Controles de calidad, clasificación de gaps y métricas de cobertura.

Solo estadísticas descriptivas de integridad/cobertura. Este módulo MUST NOT
calcular señales, retornos de estrategia ni métricas de desempeño.
"""
from __future__ import annotations

from decimal import Decimal

from .timeutil import DAY_MS, expected_bar_starts, floor_to_interval, interval_ms

GAP_CLASSES = ("before_listing", "after_delisting", "known_maintenance",
               "official_absence", "acquisition_error", "source_conflict",
               "not_published", "unknown")


def check_bars(records: list[dict], interval: str, cutoff_ms: int) -> list[str]:
    errors: list[str] = []
    step = interval_ms(interval)
    prev_start = None
    seen = set()
    for rec in records:
        rid = rec["record_id"]
        start, end = rec["interval_start"], rec["interval_end"]
        if rid in seen:
            errors.append(f"duplicate record_id {rid}")
        seen.add(rid)
        if start % step != 0:
            errors.append(f"misaligned interval_start {start}")
        if end - start != step:
            errors.append(f"wrong duration bar at {start}")
        if rec["event_time"] != end:
            errors.append(f"event_time != interval_end at {start}")
        if rec.get("source_close_time") != end - 1:
            errors.append(f"source_close_time != interval_end-1 at {start}")
        if rec["available_time"] < end:
            errors.append(f"available_time before close at {start}")
        if prev_start is not None and start <= prev_start:
            errors.append(f"non-monotonic interval_start at {start}")
        prev_start = start
        o, h, l, c = (Decimal(rec["open"]), Decimal(rec["high"]),
                      Decimal(rec["low"]), Decimal(rec["close"]))
        if not (h >= o and h >= c and l <= o and l <= c and h >= l):
            errors.append(f"invalid OHLC at {start}")
        if min(o, h, l, c) <= 0:
            errors.append(f"non-positive price at {start}")
        if Decimal(rec["base_volume"]) < 0:
            errors.append(f"negative volume at {start}")
        if end > cutoff_ms:
            errors.append(f"partial/future bar beyond cutoff at {start}")
    return errors


def check_funding(records: list[dict], cutoff_ms: int) -> list[str]:
    errors: list[str] = []
    prev = None
    seen = set()
    for rec in records:
        ft = rec["funding_time"]
        if ft in seen:
            errors.append(f"duplicate funding_time {ft}")
        seen.add(ft)
        if prev is not None and ft <= prev:
            errors.append(f"non-monotonic funding_time {ft}")
        prev = ft
        try:
            Decimal(rec["funding_rate"])
        except Exception:
            errors.append(f"invalid funding_rate at {ft}")
        if ft > cutoff_ms:
            errors.append(f"funding beyond cutoff at {ft}")
        if rec.get("available_time", ft) > cutoff_ms:
            errors.append(f"funding not available by cutoff at {ft}")
    return errors


def check_specs(records: list[dict]) -> list[str]:
    errors: list[str] = []
    for rec in records:
        for field in ("tick_size", "step_size"):
            value = rec.get(field)
            if value is None or Decimal(value) <= 0:
                errors.append(f"{field} not positive: {value}")
        mn = rec.get("min_notional")
        if mn is not None and Decimal(mn) < 0:
            errors.append(f"negative min_notional {mn}")
        if rec.get("status") in (None, ""):
            errors.append("unknown status")
        if rec.get("valid_from") is not None and rec.get("observed_at") is not None:
            if rec["valid_from"] < rec["observed_at"]:
                errors.append("retroactive valid_from before observed_at (PIT violation)")
    return errors


def observed_funding_schedule(records: list[dict]) -> dict:
    """Describe el schedule observado (intervalos entre settlements) sin asumir 8h universal."""
    gaps: dict[int, int] = {}
    times = [r["funding_time"] for r in records]
    for a, b in zip(times, times[1:]):
        gaps[b - a] = gaps.get(b - a, 0) + 1
    changes = [{"at": b, "interval_ms": b - a} for a, b in zip(times, times[1:])
               if (b - a) not in list(gaps)[:1]]
    return {"intervals_observed_ms": dict(sorted(gaps.items())),
            "n_settlements": len(times),
            "first": times[0] if times else None,
            "last": times[-1] if times else None}


def find_bar_gaps(records: list[dict], interval: str, listing_hint_ms: int | None,
                  cutoff_ms: int, delisting_hint_ms: int | None = None) -> list[dict]:
    """Gaps hasta el último cierre final; clasificación conservadora point-in-time."""
    if not records:
        return []
    have = {r["interval_start"] for r in records}
    first = records[0]["interval_start"]
    finalized_end = floor_to_interval(cutoff_ms, interval)
    gaps = []
    for start in expected_bar_starts(first, finalized_end, interval):
        if start not in have:
            if listing_hint_ms is not None and start < listing_hint_ms:
                cls = "before_listing"
            elif delisting_hint_ms is not None and start >= delisting_hint_ms:
                cls = "after_delisting"
            else:
                cls = "unknown"
            gaps.append({"interval_start": start, "classification": cls})
    return gaps


def coverage_metrics(records: list[dict], interval: str, cutoff_ms: int) -> dict:
    if not records:
        return {"rows": 0}
    first = records[0]["interval_start"]
    last_end = records[-1]["interval_end"]
    finalized_end = floor_to_interval(cutoff_ms, interval)
    expected_total = len(expected_bar_starts(first, finalized_end, interval))
    win_start = cutoff_ms - 30 * DAY_MS
    rows_30d = [r for r in records if r["interval_start"] >= win_start and r["interval_end"] <= cutoff_ms]
    expected_30d = len(expected_bar_starts(max(first, win_start), finalized_end, interval))
    return {
        "coverage_basis": "first_observed_interval_to_last_finalized_close",
        "first_observed_is_listing": False,
        "rows": len(records),
        "first_interval_start": first,
        "last_interval_end": last_end,
        "expected_bars_total": expected_total,
        "missing_total": expected_total - len(records),
        "completeness_total": round(len(records) / expected_total, 6) if expected_total else None,
        "rows_last_30d": len(rows_30d),
        "expected_last_30d": expected_30d,
        "completeness_last_30d": round(len(rows_30d) / expected_30d, 6) if expected_30d else None,
    }


def check_l1_quote(quote: dict, observed_at_ms: int, max_age_ms: int) -> list[str]:
    """Valida una muestra L1 de forma descriptiva; no estima ejecución ni costos."""
    errors: list[str] = []
    try:
        bid = Decimal(str(quote["bidPrice"]))
        ask = Decimal(str(quote["askPrice"]))
        event_time = int(quote["time"])
    except (KeyError, ValueError, TypeError):
        return ["invalid L1 quote schema"]
    if bid <= 0 or ask <= 0 or bid > ask:
        errors.append("invalid L1 bid/ask")
    if event_time > observed_at_ms:
        errors.append("L1 quote timestamp is in the future")
    elif observed_at_ms - event_time > max_age_ms:
        errors.append("stale L1 quote")
    return errors


def eligibility_inputs_4h(records: list[dict], decision_time_ms: int) -> dict:
    """INFRAESTRUCTURA para la regla frozen (99% de 180 barras 4h en 30 días previos,
    con endpoints exactos del lookback). Solo describe insumos de elegibilidad;
    MUST NOT usarse para generar señal ni estados en G3.
    """
    win_start = decision_time_ms - 30 * DAY_MS
    usable = [r for r in records
              if r["interval_start"] >= win_start
              and r["interval_end"] <= decision_time_ms
              and r["available_time"] <= decision_time_ms]
    have = {r["interval_start"] for r in usable}
    expected = expected_bar_starts(win_start, decision_time_ms, "4h")
    endpoint_first = expected[0] in have if expected else False
    endpoint_last = expected[-1] in have if expected else False
    ratio = len(have) / len(expected) if expected else 0.0
    return {
        "decision_time": decision_time_ms,
        "expected_bars": len(expected),
        "usable_bars": len(have),
        "ratio": round(ratio, 6),
        "meets_99pct": ratio >= 0.99,
        "lookback_endpoint_first_present": endpoint_first,
        "lookback_endpoint_last_present": endpoint_last,
        "note": "descriptive-infrastructure-only; no signal computed",
    }
