"""Command-line surface for B26 research-only workflows."""
from __future__ import annotations

import argparse
import json

from .acquisition import acquire, normalize
from .campaign import prepare_confirmation, run_train_confirmation
from .campaign2 import prepare_confirmation_2, run_confirmation_2
from .collector import DEFAULT_SYMBOLS, MicrostructureCollector


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="python -m b26engine")
    commands = root.add_subparsers(dest="command", required=True)
    acquisition = commands.add_parser("acquire")
    acquisition.add_argument("--workers", type=int, default=24)
    commands.add_parser("normalize")
    prepare = commands.add_parser("prepare-train")
    prepare.add_argument("--no-cache", action="store_true")
    train = commands.add_parser("train")
    train.add_argument("--no-cache", action="store_true")
    prepare_two = commands.add_parser("prepare-confirmation-2")
    prepare_two.add_argument("--source-commit", required=True)
    prepare_two.add_argument("--no-cache", action="store_true")
    confirm_two = commands.add_parser("confirm-train-2")
    confirm_two.add_argument("--no-cache", action="store_true")
    resume_two = commands.add_parser("resume-confirmation-2")
    resume_two.add_argument("--no-cache", action="store_true")
    collection = commands.add_parser("collect")
    collection.add_argument(
        "--symbols", default=",".join(symbol.upper() for symbol in DEFAULT_SYMBOLS)
    )
    collection.add_argument("--duration-seconds", type=float, default=0.0)
    collection.add_argument("--segment-seconds", type=int, default=3600)
    return root


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.command == "acquire":
        result = acquire(workers=args.workers)
    elif args.command == "normalize":
        result = normalize()
    elif args.command == "prepare-train":
        result = prepare_confirmation(use_cache=not args.no_cache)
    elif args.command == "train":
        result = run_train_confirmation(use_cache=not args.no_cache)
    elif args.command == "prepare-confirmation-2":
        result = prepare_confirmation_2(
            source_commit=args.source_commit,
            use_cache=not args.no_cache,
        )
    elif args.command == "confirm-train-2":
        result = run_confirmation_2(
            resume=False, use_cache=not args.no_cache
        )
    elif args.command == "resume-confirmation-2":
        result = run_confirmation_2(
            resume=True, use_cache=not args.no_cache
        )
    elif args.command == "collect":
        symbols = tuple(
            value.strip().lower()
            for value in args.symbols.split(",")
            if value.strip()
        )
        collector = MicrostructureCollector(
            symbols=symbols, segment_seconds=args.segment_seconds
        )
        duration = (
            args.duration_seconds if args.duration_seconds > 0.0 else None
        )
        result = collector.run(duration_seconds=duration)
    else:
        raise AssertionError("unreachable")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0
