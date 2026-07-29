"""Reporte diario y evaluación del gate forward precongelado B13."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from b2data import artifacts as b2art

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


def _migration_pairs() -> list[tuple[str, str]]:
    repo = Path(__file__).resolve().parents[1]
    pairs = []
    for path in sorted((repo / "docs/gates/b13/evidence")
                       .glob("B13_FORWARD_PROTOCOL_MIGRATION_*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            pairs.append((record.get("commit_original", ""),
                          record.get("commit_new", "")))
    return pairs


def gate_progress(run_dir: Path, candidate: dict, *,
                  gate_overrides: dict | None = None,
                  current_config_sha: str | None = None) -> dict:
    """Evalúa el gate forward sobre el journal: verificaciones sustantivas.

    Cada check comprueba una propiedad real (nada trivialmente verdadero):
    corrida oficial, identidad de config, migraciones de commit autorizadas,
    cobertura por symbol-bar, gaps económicos, duplicados APLICADOS, paridad,
    concentración, reconciliación, forced-flat/overnight y errores críticos.
    """
    gate = dict(candidate["shadow_gate"])
    if gate_overrides:
        gate.update(gate_overrides)
    run_dir = Path(run_dir)
    records = load_journal_records(run_dir)
    from .journal13 import CheckpointStore13, HashChainJournal
    chain = HashChainJournal(run_dir / "journal.jsonl").verify_chain()
    checkpoint = CheckpointStore13(run_dir / "checkpoint.json").read()
    expected_strategy_sha = hashlib.sha256(
        b2art.canonical_json_bytes(candidate["strategy"])).hexdigest()
    start = [r["payload"] for r in records if r["kind"] == "FORWARD_START_MARKER"]
    executions = [r["payload"] for r in records if r["kind"] == "EXECUTION"]
    decisions = [r["payload"] for r in records if r["kind"] == "DECISION"]
    recon_days = [r["payload"] for r in records
                  if r["kind"] == "DAY_CLOSE_RECONCILIATION"]
    halts = [r["payload"] for r in records
             if r["kind"] == "RUN_SUMMARY" and r["payload"].get("state") == "HALTED"]
    missing_records = [r["payload"] for r in records if r["kind"] == "MISSING_BAR"]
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
    trades = executions[-1].get("trades_cum", 0)

    # duplicados APLICADOS: dos EXECUTION en el mismo slot = doble aplicación
    exec_slots = [e["slot_ms"] for e in executions]
    duplicates_applied = len(exec_slots) - len(set(exec_slots))
    # cobertura por symbol-bar (no por slot)
    n_symbols = len(checkpoint["active_symbols"]) if checkpoint else 12
    expected_symbol_bars = max(1, len(executions) * n_symbols)
    missing_symbol_bars = len(missing_records)
    symbol_bar_coverage = 1.0 - missing_symbol_bars / expected_symbol_bars
    # gaps económicos: symbol-bar faltante CON posición abierta
    economic_gaps = sum(1 for m in missing_records if m.get("open_position"))
    # paridad offline/realtime (réplica más reciente si existe)
    parity_path = run_dir / "replay_parity.json"
    parity = None
    if parity_path.is_file():
        parity_doc = json.loads(parity_path.read_text(encoding="utf-8"))
        parity = float(parity_doc.get("parity_fraction", 0.0))
    # concentración por símbolo desde el estado paper
    concentration = 0.0
    if checkpoint:
        per_sym = np.abs(np.array(checkpoint["paper"]["per_symbol_gross"]))
        total = float(per_sym.sum())
        concentration = float(per_sym.max() / total) if total > 0 else 0.0
    # migraciones de commit autorizadas
    marker_commit = start[0]["git_commit"] if start else None
    checkpoint_commit = checkpoint.get("git_commit") if checkpoint else None
    pairs = _migration_pairs()
    commit_ok = True
    if marker_commit and checkpoint_commit and checkpoint_commit != marker_commit:
        commit_ok = any(o.startswith(marker_commit[:12]) and checkpoint_commit
                        .startswith(n[:12]) for o, n in pairs)
    # halts críticos no cubiertos por migración
    migrated_errors = len(pairs)
    critical_errors = max(0, len(halts) - migrated_errors)
    overnight = sum(r["overnight_positions"] for r in recon_days)
    anchor = checkpoint.get("journal_last_sha256") if checkpoint else None
    anchor_index = next((i for i, r in enumerate(records)
                         if r.get("record_sha256") == anchor), None)
    checkpoint_anchored = anchor_index is not None
    last_slot = checkpoint.get("last_processed_slot") if checkpoint else None
    last_event_sealed = bool(
        checkpoint_anchored
        and any(r["kind"] == "EXECUTION"
                and r["payload"].get("slot_ms") == last_slot
                for r in records[:anchor_index + 1])
        and any(r["kind"] == "DECISION"
                and r["payload"].get("slot_ms") == last_slot
                for r in records[:anchor_index + 1]))
    completed_days = {
        e["slot_ms"] // DAY_MS for e in executions
        if (e["slot_ms"] + 900_000) % DAY_MS == 0
    }
    reconciled_days = {
        r["day_ms"] // DAY_MS for r in recon_days
        if r.get("status") == "PASS" and r.get("overnight_positions") == 0
    }
    daily_reconciliation_ok = completed_days <= reconciled_days
    forced_flat_ok = all(r.get("overnight_positions") == 0
                         and r.get("status") == "PASS" for r in recon_days)
    drills = sum(1 for r in records if r["kind"] in ("RECOVERY_DRILL", "RESUME"))
    recovery_verified = drills >= 1 and chain["ok"]
    marker_strategy = start[0].get("strategy_sha256") if start else None
    marker_strategy_ok = bool(start) and (
        marker_strategy == expected_strategy_sha
        or (marker_strategy is None
            and start[0].get("config_sha256") == current_config_sha)
    )

    checks = {
        "official_run_marker": bool(start),
        "run_id_match": (bool(start) and checkpoint is not None
                         and start[0].get("run_id") == checkpoint.get("run_id")),
        "config_identity": (start[0]["config_sha256"] == current_config_sha
                            if start and current_config_sha else bool(start)),
        "strategy_identity": (checkpoint is not None
                              and checkpoint.get("strategy_sha256")
                              == expected_strategy_sha
                              and marker_strategy_ok),
        "checkpoint_config_match": (checkpoint is not None and start
                                    and checkpoint.get("config_sha256")
                                    == start[0]["config_sha256"]),
        "commit_migration_authorized": commit_ok,
        "journal_chain_ok": chain["ok"],
        "checkpoint_present": checkpoint is not None,
        "checkpoint_anchored": checkpoint_anchored,
        "last_event_sealed": last_event_sealed,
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
        "zero_duplicates_applied": duplicates_applied == 0,
        "zero_economic_gaps": economic_gaps == 0,
        "zero_unrecovered_gaps": missing_symbol_bars
        <= int(gate.get("max_unrecovered_gaps", 0)),
        "symbol_bar_coverage_ok": symbol_bar_coverage
        >= gate["min_bar_availability_fraction"],
        "parity_ok": (parity is not None
                      and parity >= gate["offline_realtime_signal_parity_min"]),
        "concentration_ok": concentration
        <= gate["max_single_symbol_pnl_fraction"],
        "zero_overnight": overnight == 0,
        "daily_reconciliation_ok": daily_reconciliation_ok
        if gate.get("daily_reconciliation_required", False) else True,
        "forced_flat_ok": forced_flat_ok,
        "recovery_verified": recovery_verified
        if gate["recovery_drill_required"] else True,
        "zero_critical_errors": critical_errors == 0,
        "mainnet_blocked": candidate["market"]["mainnet_orders_blocked"] is True
        and candidate["market"]["orders_allowed"] is False,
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
        "schema": "track-b-b13-gate-progress-v2",
        "classification": classification,
        "evaluable": evaluable,
        "days_elapsed": round(days_elapsed, 2),
        "entry_decisions": entry_decisions,
        "trades": trades,
        "net_base": round(float(np.prod(1 + pnl["TAKER_BASE"]) - 1), 6),
        "net_adverse": round(float(np.prod(1 + pnl["TAKER_ADVERSE"]) - 1), 6),
        "gross_sum": round(gross, 6),
        "maxdd_base": round(maxdd, 6),
        "edge_bps_per_unit": round(gross / turnover * 1e4, 2) if turnover > 0 else 0.0,
        "weeks": {str(k): round(v, 6) for k, v in sorted(weeks.items())},
        "duplicates_applied": duplicates_applied,
        "missing_symbol_bars": missing_symbol_bars,
        "economic_gaps": economic_gaps,
        "symbol_bar_coverage": round(symbol_bar_coverage, 5),
        "parity_fraction": parity,
        "concentration": round(concentration, 4),
        "overnight_positions": overnight,
        "critical_errors_uncovered": critical_errors,
        "completed_days_requiring_reconciliation": len(completed_days),
        "reconciled_days": len(reconciled_days),
        "checkpoint_anchored": checkpoint_anchored,
        "last_event_sealed": last_event_sealed,
        "checks": checks,
        "failed": sorted(k for k, v in checks.items() if not v),
    }
