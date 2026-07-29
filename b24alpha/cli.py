"""B24 command-line entry point."""
from __future__ import annotations

import argparse
import json

from .archive import acquire
from .campaign import run_train_campaign
from .features import build_features
from .panel import build_dataset, build_inventory
from .panel import load_train_panel
from .protocol import write_protocol_freeze


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(prog="python -m b24alpha")
    commands = value.add_subparsers(dest="command", required=True)
    download = commands.add_parser("acquire")
    download.add_argument("--phase", choices=["discover", "core"], required=True)
    download.add_argument("--workers", type=int, default=16)
    commands.add_parser("inventory")
    commands.add_parser("build-panel")
    commands.add_parser("freeze-protocol")
    commands.add_parser("train")
    return value


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    if args.command == "acquire":
        acquire(phase=args.phase, workers=max(1, min(args.workers, 32)))
        return 0
    if args.command == "inventory":
        print(json.dumps(build_inventory(), indent=2, sort_keys=True))
        return 0
    if args.command == "build-panel":
        build_dataset()
        return 0
    if args.command == "freeze-protocol":
        panel = load_train_panel()
        _, registry = build_features(panel)
        print(json.dumps(
            write_protocol_freeze(panel, registry),
            indent=2,
            sort_keys=True,
        ))
        return 0
    if args.command == "train":
        print(json.dumps(
            run_train_campaign(), indent=2, sort_keys=True
        ))
        return 0
    raise SystemExit("unsupported command")
