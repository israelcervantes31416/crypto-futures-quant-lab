"""B28 operator command."""
from __future__ import annotations

import argparse
import json

from .experiment import run_discovery
from .status import render_status, status_payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m b28alpha")
    subparsers = parser.add_subparsers(dest="command", required=True)
    discover = subparsers.add_parser(
        "discover", help="run the fixed H/S/L historical comparison"
    )
    discover.add_argument(
        "--no-persist", action="store_true", help="do not write external result"
    )
    status = subparsers.add_parser(
        "status", help="show B28 economic and operational state"
    )
    status.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "discover":
        result = run_discovery(persist=not args.no_persist)
        compact = {
            "final_status": result["final_status"],
            "selected_family": result["selected_family"],
            "source_sha256": result["source_sha256"],
            "runtime_seconds": result["runtime_seconds"],
            "comparison": [
                {
                    key: row[key]
                    for key in (
                        "family",
                        "closed_trades",
                        "gross_pnl",
                        "net_pnl",
                        "adverse_cost_net_pnl",
                        "profit_factor",
                        "maximum_drawdown",
                        "positive_periods",
                        "net_pnl_without_best_symbol",
                        "eligible_for_shadow",
                    )
                }
                for row in result["economic_comparison"]
            ],
        }
        print(json.dumps(compact, indent=2, sort_keys=True))
        return 0
    if args.command == "status":
        payload = status_payload()
        if args.json:
            print(json.dumps(payload, indent=2, sort_keys=True))
        else:
            print(render_status(payload))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
