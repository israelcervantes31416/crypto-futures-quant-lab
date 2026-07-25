"""Command-line interface for B21.2."""
from __future__ import annotations

import argparse
import json

from .runtime import preflight, run_engine, run_probe
from .service import install_service, start, status, stop, supervise
from .stress import run_stress


def _print(value) -> None:
    print(json.dumps(value, indent=2, sort_keys=True))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="b21-2")
    commands = parser.add_subparsers(dest="command", required=True)
    pre = commands.add_parser("preflight")
    pre.add_argument("--cycles", type=int, default=10)
    pre.add_argument("--force-history", action="store_true")
    start_cmd = commands.add_parser("start")
    start_cmd.add_argument("--mode", choices=("SHADOW", "DEMO"), default="DEMO")
    commands.add_parser("status")
    commands.add_parser("stop")
    commands.add_parser("probe")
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
    if args.command == "preflight":
        result = preflight(
            cycles=args.cycles, force_history=args.force_history)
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
