"""Closed CLI for separately authorized B5 C01/C02/C03/C04 TRAIN runs."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from b34 import analytic

from . import (c01_breakout, c02_basis_mean_reversion, c03_prev_utc_breakout,
               c04_cumulative_vwap_reversion, c05_walkforward_logistic)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m b5.cli")
    subparsers = parser.add_subparsers(dest="command", required=True)
    run_c01 = subparsers.add_parser("run-c01")
    run_c01.add_argument("--output-root", required=True)
    run_c02 = subparsers.add_parser("run-c02")
    run_c02.add_argument("--output-root", required=True)
    run_c03 = subparsers.add_parser("run-c03")
    run_c03.add_argument("--output-root", required=True)
    run_c04 = subparsers.add_parser("run-c04")
    run_c04.add_argument("--output-root", required=True)
    run_c05 = subparsers.add_parser("run-c05")
    run_c05.add_argument("--output-root", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "run-c01":
            module = c01_breakout
            result = module.run_c01(output_root=Path(args.output_root))
        elif args.command == "run-c02":
            module = c02_basis_mean_reversion
            result = module.run_c02(output_root=Path(args.output_root))
        elif args.command == "run-c03":
            module = c03_prev_utc_breakout
            result = module.run_c03(output_root=Path(args.output_root))
        elif args.command == "run-c04":
            module = c04_cumulative_vwap_reversion
            result = module.run_c04(output_root=Path(args.output_root))
        else:
            module = c05_walkforward_logistic
            result = module.run_c05(output_root=Path(args.output_root))
    except (c01_breakout.B5Error, c02_basis_mean_reversion.B5Error,
            c03_prev_utc_breakout.B5Error, c04_cumulative_vwap_reversion.B5Error,
            c05_walkforward_logistic.B5Error,
            analytic.B34Error, OSError, ValueError) as exc:
        label = args.command.removeprefix("run-").upper()
        print(f"B5 {label} FAIL: {exc}", file=sys.stderr)
        return 2
    payload = {
        "state": "COMPLETE",
        "candidate_id": module.CANDIDATE_ID,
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
