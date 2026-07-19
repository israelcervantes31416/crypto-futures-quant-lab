"""Closed CLI for the single authorized B5-C01 TRAIN run."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from b34 import analytic

from . import c01_breakout


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m b5.cli")
    subparsers = parser.add_subparsers(dest="command", required=True)
    run = subparsers.add_parser("run-c01")
    run.add_argument("--output-root", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result = c01_breakout.run_c01(output_root=Path(args.output_root))
    except (c01_breakout.B5Error, analytic.B34Error, OSError, ValueError) as exc:
        print(f"B5 C01 FAIL: {exc}", file=sys.stderr)
        return 2
    payload = {
        "state": "COMPLETE",
        "candidate_id": c01_breakout.CANDIDATE_ID,
        "candidate_fingerprint": result["candidate_fingerprint"],
        "candidate_manifest_sha256": result["candidate_manifest_sha256"],
        "train_screen": result["train_screen"]["state"],
        "validation_consumed": False,
        "test_consumed": False,
        "summaries": result["summaries"],
    }
    print(json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
