"""Command-line interface for B21.3."""
from __future__ import annotations

import argparse
import json

from .runtime import (
    observe_real_slots, observe_real_slots_after_restart,
    preflight, run_engine, run_hold_probe, run_probe, seal_campaign)
from .service import install_service, start, status, stop, supervise
from .stress import run_stress


def _print(value) -> None:
    print(json.dumps(value, indent=2, sort_keys=True))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="b21-3")
    commands = parser.add_subparsers(dest="command", required=True)
    pre = commands.add_parser("preflight")
    pre.add_argument("--cycles", type=int, default=10)
    pre.add_argument("--force-history", action="store_true")
    live = commands.add_parser("observe-real-slots")
    live.add_argument("--consecutive", type=int, default=3)
    live.add_argument("--after-restart", type=int, default=1)
    live_restart = commands.add_parser(
        "observe-real-slots-after-restart",
        help=argparse.SUPPRESS)
    live_restart.add_argument("--consecutive", type=int, default=3)
    live_restart.add_argument("--after-restart", type=int, default=1)
    start_cmd = commands.add_parser("start")
    start_cmd.add_argument("--mode", choices=("SHADOW", "DEMO"), default="DEMO")
    commands.add_parser("status")
    commands.add_parser("stop")
    commands.add_parser("probe")
    seal = commands.add_parser("seal-campaign")
    seal.add_argument("--campaign-id", default=None)
    seal.add_argument("--after-probe", default=None)
    seal.add_argument("--probe-net-before", type=float, default=None)
    seal.add_argument("--probe-net-source", default=None)
    # B21.3.2: the probe that actually holds across real closes and survives a
    # real worker restart with the position open.
    commands.add_parser("hold-probe")
    stress = commands.add_parser("stress")
    stress.add_argument("--events", type=int, default=120_000)
    install = commands.add_parser("install-service")
    install.add_argument(
        "--mode", choices=("SHADOW", "DEMO"), default="DEMO")
    install.add_argument("--no-start", action="store_true")
    engine = commands.add_parser("run-engine", help=argparse.SUPPRESS)
    engine.add_argument(
        "--mode", choices=("SHADOW", "DEMO"), default="DEMO")
    engine.add_argument("--maximum-events", type=int)
    supervisor = commands.add_parser("supervise", help=argparse.SUPPRESS)
    supervisor.add_argument(
        "--mode", choices=("SHADOW", "DEMO"), default="DEMO")
    args = parser.parse_args(argv)
    if args.command == "seal-campaign":
        result = seal_campaign(
            campaign_id=args.campaign_id, after_probe=args.after_probe,
            probe_net_before=args.probe_net_before,
            probe_net_source=args.probe_net_source)
        _print(result)
        return 0 if result["status"] == "PASS" else 2
    if args.command == "preflight":
        result = preflight(
            cycles=args.cycles, force_history=args.force_history)
        _print(result)
        return 0 if result["status"] == "PASS" else 2
    if args.command == "observe-real-slots":
        result = observe_real_slots(
            consecutive=args.consecutive,
            after_restart=args.after_restart)
        _print(result)
        return 0 if result["status"] == "PASS" else 2
    if args.command == "observe-real-slots-after-restart":
        result = observe_real_slots_after_restart(
            consecutive=args.consecutive,
            after_restart=args.after_restart)
        _print(result)
        return 0 if result["status"] == "PASS" else 2
    if args.command == "start":
        _print(start(mode=args.mode))
    elif args.command == "status":
        _print(status())
    elif args.command == "stop":
        _print(stop())
    elif args.command == "probe":
        result = run_probe()
        _print(result)
        return 0 if result["status"] == "PASS" else 2
    elif args.command == "hold-probe":
        result = run_hold_probe()
        _print(result)
        return 0 if result["status"] == "PASS" else 2
    elif args.command == "stress":
        _print(run_stress(events=args.events))
    elif args.command == "install-service":
        _print(install_service(
            mode=args.mode, start_now=not args.no_start))
    elif args.command == "run-engine":
        run_engine(
            mode=args.mode, maximum_events=args.maximum_events)
    elif args.command == "supervise":
        supervise(mode=args.mode)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
