"""Closed CLI for the authorized B34 build and TRAIN-only engineering benchmarks."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import analytic, backtester


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m b34.cli")
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in ("build", "benchmark"):
        sub = subparsers.add_parser(command)
        sub.add_argument("--output-root", required=True)
    return parser


def _build_summary(result: dict) -> dict:
    quality = result["quality_report"]
    return {
        "state": "COMPLETE",
        "analytic_dataset_id": result["analytic_dataset_id"],
        "manifest_sha256": result["manifest_sha256"],
        "bars_by_symbol": {
            symbol: values["bar_count"] for symbol, values in quality["symbols"].items()
        },
        "total_bars": quality["total_bars"],
        "funding_events_by_symbol": {
            symbol: values["funding_event_count"]
            for symbol, values in quality["symbols"].items()
        },
        "split_counts": quality["split_counts"],
        "gaps": quality["gaps"],
        "duplicates": quality["duplicates"],
        "incomplete_bars": quality["incomplete_bars"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    output_root = Path(args.output_root)
    try:
        if args.command == "build":
            payload = _build_summary(analytic.build_analytic_dataset(output_root=output_root))
        else:
            result = backtester.run_engineering_benchmarks(output_root=output_root)
            payload = {
                "state": "COMPLETE",
                "manifest_sha256": result["manifest_sha256"],
                "economic_split_consumed": result["summary"]["economic_split_consumed"],
                "validation_consumed": result["summary"]["validation_consumed"],
                "test_consumed": result["summary"]["test_consumed"],
                "benchmarks": result["summary"]["benchmarks"],
            }
    except analytic.B34Error as exc:
        print(f"B34 FAIL: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
