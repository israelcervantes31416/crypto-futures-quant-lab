"""Operational CLI for B20 autonomous market intelligence."""
from __future__ import annotations

import argparse
import json

from .config import runtime_root
from .engine import B20Engine
from .service import (
    install_service, request_stop, start_background, status_snapshot,
    supervise, uninstall_service)
from .stress import run_and_write as run_stress_and_write
from .validation import run_and_write


def _print(value) -> None:
    print(json.dumps(value, indent=1, sort_keys=True, default=str))


def _close_engine(engine: B20Engine) -> None:
    try:
        engine.close()
    except Exception:
        pass


def cmd_preflight(args) -> int:
    engine = B20Engine()
    try:
        result = engine.preflight(request_demo=not args.shadow)
        _print(result)
        return 0 if result["status"] == "PASS" else 1
    finally:
        _close_engine(engine)


def cmd_start(args) -> int:
    if args.foreground:
        engine = B20Engine()
        try:
            result = engine.run(request_demo=not args.shadow)
            _print(result)
            return 0
        finally:
            _close_engine(engine)
    result = start_background(request_demo=not args.shadow)
    _print(result)
    return 0


def cmd_run_engine(args) -> int:
    engine = B20Engine()
    try:
        result = engine.run(request_demo=args.demo)
        _print(result)
        return 0
    finally:
        _close_engine(engine)


def cmd_supervise(args) -> int:
    result = supervise(request_demo=args.demo)
    _print(result)
    return 0


def cmd_status(_args) -> int:
    _print(status_snapshot())
    return 0


def cmd_reconcile(_args) -> int:
    engine = B20Engine()
    try:
        result = engine.reconcile()
        _print(result)
        return 0 if result["status"] == "PASS" else 1
    finally:
        _close_engine(engine)


def cmd_stop(_args) -> int:
    _print(request_stop())
    return 0


def cmd_install(_args) -> int:
    _print(install_service())
    return 0


def cmd_uninstall(_args) -> int:
    _print(uninstall_service())
    return 0


def cmd_validate(_args) -> int:
    result = run_and_write()
    _print(result)
    return 0


def cmd_stress(args) -> int:
    result = run_stress_and_write(args.level)
    _print(result)
    return 0 if result["classification"] == "STRESS_PASS" else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="b20bot")
    sub = parser.add_subparsers(dest="command", required=True)
    preflight = sub.add_parser("preflight")
    preflight.add_argument("--shadow", action="store_true")
    preflight.set_defaults(func=cmd_preflight)
    start = sub.add_parser("start")
    start.add_argument("--shadow", action="store_true")
    start.add_argument("--foreground", action="store_true")
    start.set_defaults(func=cmd_start)
    sub.add_parser("status").set_defaults(func=cmd_status)
    sub.add_parser("reconcile").set_defaults(func=cmd_reconcile)
    sub.add_parser("stop").set_defaults(func=cmd_stop)
    sub.add_parser("install-service").set_defaults(func=cmd_install)
    sub.add_parser("uninstall-service").set_defaults(func=cmd_uninstall)
    sub.add_parser("validate-known-history").set_defaults(
        func=cmd_validate)
    stress = sub.add_parser("stress")
    stress.add_argument(
        "--level", choices=("quick", "medium", "full"),
        default="quick")
    stress.set_defaults(func=cmd_stress)
    run_engine = sub.add_parser("run-engine", help=argparse.SUPPRESS)
    mode = run_engine.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true")
    mode.add_argument("--shadow", action="store_true")
    run_engine.set_defaults(func=cmd_run_engine)
    supervisor = sub.add_parser("supervise", help=argparse.SUPPRESS)
    mode = supervisor.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true")
    mode.add_argument("--shadow", action="store_true")
    supervisor.set_defaults(func=cmd_supervise)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
