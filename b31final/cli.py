"""Command line interface for the isolated B31 final-candidate surface."""
from __future__ import annotations

import argparse
import json


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="python -m b31final")
    commands = root.add_subparsers(dest="command", required=True)
    acquire = commands.add_parser("acquire-minutes", help="download official 1m archives")
    acquire.add_argument("--first", default="2020-01")
    acquire.add_argument("--last", default="2024-12")
    build = commands.add_parser("build-panel", help="assemble the 1m execution panel")
    build.add_argument("--first", default="2020-01")
    build.add_argument("--last", default="2024-12")
    commands.add_parser("verify-data", help="verify both panels read-only")
    experiment = commands.add_parser("experiment", help="development, selection, confirmation")
    experiment.add_argument("--quiet", action="store_true")
    experiment.add_argument("--verify-hashes", action="store_true")
    diagnose = commands.add_parser(
        "diagnose", help="cause analysis on development, after confirmation is preserved"
    )
    diagnose.add_argument("--quiet", action="store_true")
    commands.add_parser("summarise", help="render the result tables")
    commands.add_parser("export-evidence", help="write the compact repository record")
    status = commands.add_parser("status", help="operator truth for B31")
    status.add_argument("--json", action="store_true")
    return root


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.command == "acquire-minutes":
        from .acquire import acquire_funding, acquire_minutes
        from .contracts import load_contract

        symbols = tuple(load_contract()["universe"]["symbols"])
        manifest = acquire_minutes(symbols, args.first, args.last)
        acquire_funding(symbols, args.first, args.last)
        result = {
            "files": len(manifest["files"]),
            "unavailable": len(manifest["unavailable"]),
            "source_dataset_sha256": manifest["source_dataset_sha256"],
        }
    elif args.command == "build-panel":
        from .acquire import build_minute_panel
        from .contracts import load_contract

        symbols = tuple(load_contract()["universe"]["symbols"])
        result = build_minute_panel(symbols, args.first, args.last, progress=False)
    elif args.command == "verify-data":
        from .contracts import load_contract
        from .data import load_minutes, load_screening, screening_quality

        contract = load_contract()
        screening = load_screening(verify_hashes=True)
        minutes = load_minutes(verify=True)
        result = {
            "screening": screening_quality(screening, contract),
            "minute_panel": {
                "dataset_id": minutes.dataset_id,
                "minutes": int(minutes.opens.size),
                "symbols": list(minutes.symbols),
            },
        }
    elif args.command == "experiment":
        from .experiment import run_experiment

        full = run_experiment(verbose=not args.quiet, verify_hashes=args.verify_hashes)
        result = {
            key: full[key]
            for key in (
                "final_state", "accepted", "selected_candidate", "result_sha256",
                "profitable_strategy_demonstrated",
            )
        }
        result["confirmation"] = {
            k: full["confirmation"][k]
            for k in ("closed_trades", "gross_pnl", "net_pnl", "adverse_net_pnl",
                      "profit_factor", "maximum_drawdown", "eligible")
        }
    elif args.command == "diagnose":
        from .diagnose import run_diagnosis

        full = run_diagnosis(verbose=not args.quiet)
        result = {
            key: full[key]
            for key in ("analysis_sha256", "gross_edge_monotone_in_volatility_state",
                        "thesis_super_linearity_supported", "mean_mae_bps_unmanaged")
        }
    elif args.command == "export-evidence":
        from .experiment import export_evidence

        full = export_evidence()
        result = {k: full[k] for k in ("compact_sha256", "final_status", "accepted")}
    elif args.command == "summarise":
        from .summarise import main as summarise_main

        return summarise_main()
    else:
        from .status import render, status

        result = status()
        if not getattr(args, "json", False):
            print(render(result))
            return 0
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False, default=str))
    return 0
