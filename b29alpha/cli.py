"""Command line interface for the isolated B29 research surface."""
from __future__ import annotations

import argparse
import json

from .data import acquire, build_dataset, verify_sources


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="python -m b29alpha")
    commands = root.add_subparsers(dest="command", required=True)
    commands.add_parser("acquire")
    commands.add_parser("verify-data")
    commands.add_parser("build-data")
    commands.add_parser("experiment")
    commands.add_parser("status")
    return root


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.command == "acquire":
        result = acquire()
    elif args.command == "verify-data":
        result = verify_sources()
    elif args.command == "build-data":
        result = build_dataset()
    elif args.command == "experiment":
        from .experiment import run_experiment

        result = run_experiment()
    else:
        from .status import status

        result = status()
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    return 0
