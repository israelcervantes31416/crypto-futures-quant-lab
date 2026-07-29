"""CLI operativa del bot B13 (shadow forward; cero órdenes reales).

Comandos:
  smoke        corrida realtime corta con drills (no marca inicio oficial)
  start        shadow prolongado (con --official sella el inicio forward)
  status       estado del checkpoint y resumen
  reconcile    verificación de cadena de journal + checkpoint
  kill         activa el kill switch
  clear-kill   lo limpia (requiere --ack OPERATOR_ACK_CLEAR)
  report       reporte diario desde el journal
  gate         progreso del gate forward precongelado
  replay       paridad offline/realtime de las decisiones journaladas
  demo-dryrun  preparación Demo sin transmisión de órdenes
"""
from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path

from b10alpha import download as dl

from .demo_dryrun import demo_dry_run
from .replay13 import replay_run
from .report13 import daily_report, gate_progress
from .risk13 import KillSwitch13
from .runner13 import REPO, ShadowBot, load_candidate


def shadow_root() -> Path:
    root = dl.data_root(dl.load_config()) / "b13" / "shadow"
    root.mkdir(parents=True, exist_ok=True)
    return root


def forward_dir() -> Path:
    return shadow_root() / "forward"


def _git_commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True,
                              text=True, cwd=REPO, check=True).stdout.strip()
    except Exception:
        return "UNKNOWN"


def cmd_smoke(args) -> int:
    from datetime import datetime, timezone
    run_dir = shadow_root() / f"smoke-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    injections = {}
    if args.drills:
        injections = {"duplicate_once": True,
                      "checkpoint_recovery_after_seconds": max(30.0, args.seconds / 3)}
    bot = ShadowBot(run_dir=run_dir, duration_seconds=float(args.seconds),
                    official_start=False, git_commit=_git_commit(),
                    injections=injections)
    summary = bot.run()
    print(json.dumps(summary, indent=1, sort_keys=True, default=str))
    return 0 if summary["state"] in ("COMPLETE", "STOPPED") else 1


def cmd_start(args) -> int:
    run_dir = forward_dir()
    bot = ShadowBot(run_dir=run_dir,
                    duration_seconds=(float(args.seconds) if args.seconds else None),
                    official_start=bool(args.official), git_commit=_git_commit())
    summary = bot.run()
    print(json.dumps(summary, indent=1, sort_keys=True, default=str))
    return 0 if summary["state"] in ("COMPLETE", "STOPPED") else 1


def _run_dir(args) -> Path:
    return Path(args.run_dir) if args.run_dir else forward_dir()


def cmd_status(args) -> int:
    run_dir = _run_dir(args)
    checkpoint = run_dir / "checkpoint.json"
    summary = run_dir / "summary.json"
    kill = KillSwitch13(run_dir / "kill_switch.flag")
    out = {"run_dir": str(run_dir),
           "checkpoint_present": checkpoint.is_file(),
           "kill_switch_active": kill.active, "kill_reason": kill.reason()}
    if checkpoint.is_file():
        doc = json.loads(checkpoint.read_text(encoding="utf-8"))
        out.update({
            "run_id": doc.get("run_id"),
            "last_processed_slot": doc.get("last_processed_slot"),
            "equity": doc.get("paper", {}).get("equity"),
            "trades": doc.get("paper", {}).get("trades"),
            "counts": doc.get("counts"),
            "active_symbols": doc.get("active_symbols"),
        })
    if summary.is_file():
        terminal = json.loads(summary.read_text(encoding="utf-8"))
        out["last_termination_state"] = terminal.get("state")
        out["last_termination_error"] = terminal.get("error")
    journal_path = run_dir / "journal.jsonl"
    records = []
    if journal_path.is_file():
        from .journal13 import HashChainJournal
        records = list(HashChainJournal(journal_path).iter_records())
    summaries = [(i, r) for i, r in enumerate(records)
                 if r.get("kind") == "RUN_SUMMARY"]
    last_summary_index = summaries[-1][0] if summaries else -1
    later_kinds = {r.get("kind") for r in records[last_summary_index + 1:]}
    resumed_after_termination = bool(
        later_kinds & {"RESUME", "REALTIME_READY", "EXECUTION"})
    stale_limit = 1800.0
    try:
        candidate, _ = load_candidate()
        stale_limit = float(candidate["risk_limits"]["stale_data_kill_seconds"])
    except Exception:
        pass
    journal_age = (time.time() - journal_path.stat().st_mtime
                   if journal_path.is_file() else None)
    live_inferred = bool(
        not kill.active
        and journal_age is not None
        and journal_age <= stale_limit
        and (resumed_after_termination or not summaries))
    if live_inferred:
        operational = "RUNNING"
    elif kill.active:
        operational = "KILLED"
    else:
        operational = out.get("last_termination_state", "UNKNOWN")
    out.update({
        "operational_state": operational,
        "process_alive_inferred": live_inferred,
        "journal_age_seconds": None if journal_age is None else round(journal_age, 3),
        "historical_incidents": sum(
            1 for _, r in summaries if r["payload"].get("state") == "HALTED"),
        # Compatibilidad: este campo representa ahora el estado operativo,
        # no una terminación histórica que fue reanudada.
        "last_summary_state": operational,
    })
    print(json.dumps(out, indent=1, sort_keys=True, default=str))
    return 0


def cmd_reconcile(args) -> int:
    from .journal13 import CheckpointStore13, HashChainJournal
    run_dir = _run_dir(args)
    journal = HashChainJournal(run_dir / "journal.jsonl")
    chain = journal.verify_chain()
    checkpoint = CheckpointStore13(run_dir / "checkpoint.json").read()
    # el journal crece legítimamente tras el último checkpoint (p.ej. summary
    # tras un halt): el hash del checkpoint debe EXISTIR en la cadena.
    anchored = False
    if checkpoint is not None:
        target = checkpoint.get("journal_last_sha256")
        anchored = any(r.get("record_sha256") == target
                       for r in journal.iter_records())
    ok = chain["ok"] and checkpoint is not None and anchored
    print(json.dumps({"chain": chain,
                      "checkpoint_present": checkpoint is not None,
                      "checkpoint_anchored_in_journal": anchored,
                      "status": "PASS" if ok else "FAIL"},
                     indent=1, sort_keys=True))
    return 0 if ok else 1


def cmd_kill(args) -> int:
    run_dir = _run_dir(args)
    kill = KillSwitch13(run_dir / "kill_switch.flag")
    kill.activate(args.reason or "OPERATOR_MANUAL")
    print(f"kill switch activo: {kill.reason()}")
    return 0


def cmd_clear_kill(args) -> int:
    run_dir = _run_dir(args)
    kill = KillSwitch13(run_dir / "kill_switch.flag")
    kill.clear_with_operator_ack(args.ack)
    print("kill switch limpio")
    return 0


def cmd_report(args) -> int:
    report = daily_report(_run_dir(args), day_iso=args.day)
    print(json.dumps(report, indent=1, sort_keys=True, default=str))
    return 0


def cmd_gate(args) -> int:
    candidate, sha = load_candidate()
    progress = gate_progress(_run_dir(args), candidate, current_config_sha=sha)
    print(json.dumps(progress, indent=1, sort_keys=True, default=str))
    return 0


def cmd_replay(args) -> int:
    result = replay_run(_run_dir(args))
    return 0 if result.get("status") == "PASS" else 1


def cmd_demo_dryrun(args) -> int:
    result = demo_dry_run()
    return 0 if result["classification"] == "DEMO_TECHNICALLY_PREPARED_NO_ORDERS" else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="b13bot", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("smoke")
    p.add_argument("--seconds", type=float, default=1200.0)
    p.add_argument("--drills", action="store_true", default=True)
    p.set_defaults(func=cmd_smoke)

    p = sub.add_parser("start")
    p.add_argument("--seconds", type=float, default=None,
                   help="duración; omitir para correr indefinido")
    p.add_argument("--official", action="store_true",
                   help="sella el inicio oficial del período forward")
    p.set_defaults(func=cmd_start)

    for name, fn in (("status", cmd_status), ("reconcile", cmd_reconcile),
                     ("gate", cmd_gate), ("replay", cmd_replay)):
        p = sub.add_parser(name)
        p.add_argument("--run-dir", default=None)
        p.set_defaults(func=fn)

    p = sub.add_parser("kill")
    p.add_argument("--run-dir", default=None)
    p.add_argument("--reason", default="OPERATOR_MANUAL")
    p.set_defaults(func=cmd_kill)

    p = sub.add_parser("clear-kill")
    p.add_argument("--run-dir", default=None)
    p.add_argument("--ack", required=True)
    p.set_defaults(func=cmd_clear_kill)

    p = sub.add_parser("report")
    p.add_argument("--run-dir", default=None)
    p.add_argument("--day", default=None)
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("demo-dryrun")
    p.set_defaults(func=cmd_demo_dryrun)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
