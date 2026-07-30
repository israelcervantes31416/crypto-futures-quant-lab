"""Command line interface for the isolated B30 research and shadow surface."""
from __future__ import annotations

import argparse
import json


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="python -m b30alpha")
    commands = root.add_subparsers(dest="command", required=True)
    commands.add_parser("verify-data", help="hash-verify the read-only event panel")
    channels = commands.add_parser(
        "channels", help="screen theory-fixed drift channels in basis points"
    )
    channels.add_argument("--quiet", action="store_true")
    experiment = commands.add_parser("experiment", help="run the chronological ablation")
    experiment.add_argument("--draws", type=int, default=384)
    experiment.add_argument("--stages", nargs="*", default=None)
    experiment.add_argument("--quiet", action="store_true")
    commands.add_parser("freeze", help="freeze an accepted candidate (fail-closed)")
    commands.add_parser("summarise", help="render the ablation and calibration tables")
    commands.add_parser("export-evidence", help="write the compact in-repository record")
    status = commands.add_parser("status", help="operator truth for B30")
    status.add_argument("--json", action="store_true")
    return root


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.command == "verify-data":
        from .data import event_quality, load_event_panel

        panel = load_event_panel(verify=True)
        result = event_quality(panel)
    elif args.command == "channels":
        from .channels import screen_channels

        result = screen_channels(verbose=not args.quiet)
        result = {k: v for k, v in result.items() if k != "channels"} | {
            "channels": [
                {"channel": row["channel"], "n": row["n"]}
                | {
                    key: {
                        "gross_expectancy_bps": row[key]["gross_expectancy_bps"],
                        "t_day_clustered": row[key]["t_day_clustered"],
                        "covariance_component_bps": row[key]["covariance_component_bps"],
                        "directional_tilt_bps": row[key]["directional_tilt_bps"],
                    }
                    for key in row
                    if key.endswith("h")
                }
                for row in result["channels"]
            ]
        }
    elif args.command == "experiment":
        from .experiment import run_experiment

        result = run_experiment(
            draws=args.draws, stages=args.stages, verbose=not args.quiet
        )
        result = {
            key: value
            for key, value in result.items()
            if key not in {"calibration", "economic_ablation"}
        } | {
            "economic_ablation": [
                {
                    k: v
                    for k, v in row.items()
                    if k in {
                        "stage", "closed_trades", "gross_pnl", "net_pnl",
                        "adverse_cost_net_pnl", "profit_factor", "maximum_drawdown",
                        "positive_test_months", "net_without_best_symbol",
                        "net_without_best_month", "eligible_for_shadow",
                    }
                }
                for row in result["economic_ablation"]
            ]
        }
    elif args.command == "freeze":
        from .freeze import FreezeRefused, freeze_candidate

        try:
            result = freeze_candidate()
        except FreezeRefused as refusal:
            print(f"freeze refused: {refusal}")
            return 1
    elif args.command == "summarise":
        from .summarise import main as summarise_main

        return summarise_main()
    elif args.command == "export-evidence":
        from .experiment import export_evidence

        result = export_evidence()
    else:
        from .status import status

        result = status()
        if not getattr(args, "json", False):
            from .status import render

            print(render(result))
            return 0
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False, default=str))
    return 0
