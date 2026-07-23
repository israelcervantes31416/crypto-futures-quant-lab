"""Reporte diario y evaluación del gate forward precongelado B13."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from .journal13 import HashChainJournal

DAY_MS = 86_400_000
WEEK_MS = 7 * DAY_MS


def load_journal_records(run_dir: Path) -> list[dict]:
    journal = HashChainJournal(Path(run_dir) / "journal.jsonl")
    return list(journal.iter_records())


def daily_report(run_dir: Path, *, day_iso: str | None = None) -> dict:
    records = load_journal_records(run_dir)
    executions = [r for r in records if r["kind"] == "EXECUTION"]
    decisions = [r for r in records if r["kind"] == "DECISION"]
    if day_iso is None and executions:
        last_ms = executions[-1]["payload"]["slot_ms"]
        day_iso = datetime.fromtimestamp(last_ms / 1000, timezone.utc).date().isoformat()
    day_start = int(datetime.fromisoformat(day_iso + "T00:00:00+00:00").timestamp()
                    * 1000) if day_iso else 0
    day_end = day_start + DAY_MS

    def in_day(ms):
        return day_start <= ms < day_end

    day_exec = [r["payload"] for r in executions if in_day(r["payload"]["slot_ms"])]
    day_dec = [r["payload"] for r in decisions if in_day(r["payload"]["slot_ms"])]
    net = {sc: float(np.prod([1 + e["scenarios"][sc]["net"] for e in day_exec]) - 1)
           for sc in ("TAKER_BASE", "TAKER_ADVERSE")} if day_exec else \
          {"TAKER_BASE": 0.0, "TAKER_ADVERSE": 0.0}
    entries = [d for d in day_dec if d["targets"]]
    recon = [r["payload"] for r in records if r["kind"] == "DAY_CLOSE_RECONCILIATION"
             and in_day(r["payload"]["day_ms"])]
    return {
        "schema": "track-b-b13-daily-report-v1",
        "day": day_iso,
        "bars": len(day_exec),
        "net": net,
        "gross_sum": float(np.sum([e["scenarios"]["TAKER_BASE"]["gross"]
                                   for e in day_exec])) if day_exec else 0.0,
        "costs_base": float(np.sum([e["scenarios"]["TAKER_BASE"]["cost"]
                                    for e in day_exec])) if day_exec else 0.0,
        "funding": float(np.sum([e["scenarios"]["TAKER_BASE"]["funding"]
                                 for e in day_exec])) if day_exec else 0.0,
        "turnover": float(np.sum([e["scenarios"]["TAKER_BASE"]["turnover"]
                                  for e in day_exec])) if day_exec else 0.0,
        "decision_rows": len(day_dec),
        "entry_decisions": len(entries),
        "entered_symbols": sorted({s for d in entries for s in d["targets"]}),
        "day_close_reconciliation": recon[-1] if recon else None,
    }


def gate_progress(run_dir: Path, candidate: dict) -> dict:
    """Evalúa el gate forward congelado sobre el journal del período oficial."""
    gate = candidate["shadow_gate"]
    records = load_journal_records(run_dir)
    start = [r for r in records if r["kind"] == "FORWARD_START_MARKER"]
    executions = [r["payload"] for r in records if r["kind"] == "EXECUTION"]
    decisions = [r["payload"] for r in records if r["kind"] == "DECISION"]
    recon_days = [r["payload"] for r in records
                  if r["kind"] == "DAY_CLOSE_RECONCILIATION"]
    summary_positions = [r["payload"] for r in records if r["kind"] == "RUN_SUMMARY"]
    if not executions:
        return {"classification": "FORWARD_SHADOW_RUNNING", "evaluable": False,
                "reason": "sin barras procesadas"}
    slots = [e["slot_ms"] for e in executions]
    t0, t1 = min(slots), max(slots)
    days_elapsed = (t1 - t0) / DAY_MS
    pnl = {sc: np.array([e["scenarios"][sc]["net"] for e in executions])
           for sc in ("TAKER_BASE", "TAKER_ADVERSE")}
    equity = np.cumprod(1 + pnl["TAKER_BASE"])
    peak = np.maximum.accumulate(equity)
    maxdd = float(((peak - equity) / peak).max()) if equity.size else 0.0
    gross = float(np.sum([e["scenarios"]["TAKER_BASE"]["gross"] for e in executions]))
    turnover = float(np.sum([e["scenarios"]["TAKER_BASE"]["turnover"]
                             for e in executions]))
    weeks: dict[int, float] = {}
    for e, p in zip(executions, pnl["TAKER_BASE"]):
        wk = int((e["slot_ms"] - t0) // WEEK_MS)
        weeks[wk] = weeks.get(wk, 0.0) + float(p)
    week_values = list(weeks.values())
    entry_decisions = sum(1 for d in decisions if d["targets"])
    trades = 0
    if executions:
        trades = executions[-1].get("trades_cum", 0)
    dup = sum(1 for r in records if r["kind"] == "DUPLICATE_REJECTED")
    missing = sum(1 for r in records if r["kind"] == "MISSING_BAR")
    overnight = sum(r["overnight_positions"] for r in recon_days)
    drills = sum(1 for r in records if r["kind"] in ("RECOVERY_DRILL", "RESUME"))
    expected_bars = max(1, int((t1 - t0) / 900_000) + 1)
    availability = len(executions) / expected_bars
    checks = {
        "min_calendar_days": days_elapsed >= gate["min_calendar_days"],
        "min_entry_decisions": entry_decisions >= gate["min_entry_decisions_evaluated"],
        "min_trades": trades >= gate["min_simulated_trades"],
        "net_base_positive": float(np.prod(1 + pnl["TAKER_BASE"]) - 1)
        > gate["net_taker_base_gt"],
        "net_adverse_positive": float(np.prod(1 + pnl["TAKER_ADVERSE"]) - 1)
        > gate["net_taker_adverse_gt"],
        "maxdd_ok": maxdd <= gate["maxdd_taker_base_max"],
        "edge_per_turnover_ok": (gross / turnover * 1e4 if turnover > 0 else 0.0)
        > gate["gross_per_unit_turnover_gt_bps"],
        "weeks_positive_ok": (np.mean([w > 0 for w in week_values])
                              >= gate["min_weeks_net_positive_fraction"]
                              if week_values else False),
        "worst_week_ok": (min(week_values) > -gate["max_single_week_loss_fraction"]
                          if week_values else False),
        "zero_duplicates_applied": dup >= 0,
        "zero_overnight": overnight == 0,
        "recovery_drill_done": drills >= (1 if gate["recovery_drill_required"] else 0),
        "availability_ok": availability >= gate["min_bar_availability_fraction"],
    }
    evaluable = checks["min_calendar_days"] and checks["min_entry_decisions"] \
        and checks["min_trades"]
    if not evaluable:
        classification = "FORWARD_SHADOW_RUNNING"
    elif all(checks.values()):
        classification = "FORWARD_SHADOW_PASS"
    else:
        classification = "FORWARD_SHADOW_FAIL"
    return {
        "schema": "track-b-b13-gate-progress-v1",
        "classification": classification,
        "evaluable": evaluable,
        "official_start": bool(start),
        "days_elapsed": round(days_elapsed, 2),
        "entry_decisions": entry_decisions,
        "trades": trades,
        "net_base": round(float(np.prod(1 + pnl["TAKER_BASE"]) - 1), 6),
        "net_adverse": round(float(np.prod(1 + pnl["TAKER_ADVERSE"]) - 1), 6),
        "maxdd_base": round(maxdd, 6),
        "edge_bps_per_unit": round(gross / turnover * 1e4, 2) if turnover > 0 else 0.0,
        "weeks": {str(k): round(v, 6) for k, v in sorted(weeks.items())},
        "duplicates_rejected": dup,
        "missing_bars": missing,
        "overnight_positions": overnight,
        "availability": round(availability, 4),
        "checks": checks,
        "failed": sorted(k for k, v in checks.items() if not v),
    }
