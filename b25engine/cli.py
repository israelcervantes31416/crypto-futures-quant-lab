"""B25 command line.  Research only: no order transmission lives in this package."""
from __future__ import annotations

import argparse
import json


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="b25engine")
    commands = parser.add_subparsers(dest="command", required=True)

    train = commands.add_parser("train", help="run the TRAIN campaign once")
    train.add_argument("--no-cache", action="store_true")
    train.add_argument(
        "--smoke",
        action="store_true",
        help="exercise the pipeline without freezing or reporting any figure",
    )

    commands.add_parser("inventory", help="describe the panel without fitting")
    commands.add_parser("folds", help="print the frozen fold contract")

    args = parser.parse_args(argv)

    if args.command == "train":
        from .campaign import run_train_campaign

        payload = run_train_campaign(
            use_cache=not args.no_cache, smoke=args.smoke
        )
        if args.smoke:
            return 0
        return 0 if payload["classification"] == "TRAIN_PASS" else 2

    if args.command == "inventory":
        from .data import load_research_panel

        panel = load_research_panel()
        print(
            json.dumps(
                {
                    "dataset_id": panel.dataset_id,
                    "split": panel.split,
                    "bars": panel.bars,
                    "symbols": list(panel.symbols),
                    "first_utc": str(__import__("numpy").datetime64(int(panel.opens[0]), "ms")),
                    "last_utc": str(__import__("numpy").datetime64(int(panel.opens[-1]), "ms")),
                },
                indent=2,
            )
        )
        return 0

    if args.command == "folds":
        from .data import load_research_panel
        from .folds import build_folds, fold_contract

        panel = load_research_panel(verify_hashes=False)
        print(json.dumps(fold_contract(build_folds(panel.opens), panel.opens), indent=2))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
