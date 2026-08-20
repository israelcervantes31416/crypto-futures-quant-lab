"""Command line entrypoint for the B33 research engine."""
from __future__ import annotations

import argparse
import json


def _print(value: object) -> None:
    print(json.dumps(value, indent=2, sort_keys=True, default=str))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m b33flow")
    command = parser.add_subparsers(dest="command", required=True)
    command.add_parser("verify-contract")
    acquisition = command.add_parser("acquire")
    acquisition.add_argument("--products", default="")
    command.add_parser("data-gate")
    command.add_parser("build-panel")
    mechanism = command.add_parser("mechanism")
    mechanism.add_argument("--split", default="development")
    mechanism.add_argument("--label", default="mechanism_study")
    development = command.add_parser("development")
    development.add_argument("--max-trials", type=int, default=0)
    command.add_parser("selection")
    command.add_parser("confirmation")
    command.add_parser("leverage-profiles")
    report = command.add_parser("report")
    report.add_argument("--shadow-started", action="store_true")
    args = parser.parse_args(argv)

    if args.command == "verify-contract":
        from .contracts import contract_hash, load_contract, mission_hash, source_hash

        contract = load_contract()
        _print(
            {
                "schema": contract["schema"],
                "contract_sha256": contract_hash(),
                "mission_sha256": mission_hash(),
                "source_sha256": source_hash(),
                "terminal_states": contract["terminal_states"],
            }
        )
        return 0
    if args.command == "acquire":
        from .acquire import acquire

        products = tuple(p for p in args.products.split(",") if p) or None
        _print(acquire(products=products))
        return 0
    if args.command == "data-gate":
        from .datagate import run_data_gate

        _print(run_data_gate())
        return 0
    if args.command == "build-panel":
        from .panel import build_panel

        _print(build_panel())
        return 0
    if args.command == "mechanism":
        from .mechanism import run_mechanism_study

        _print(run_mechanism_study(split=args.split, label=args.label))
        return 0
    if args.command == "development":
        from .experiment import run_development

        _print(run_development(max_trials=args.max_trials or None))
        return 0
    if args.command == "selection":
        from .experiment import run_selection

        _print(run_selection())
        return 0
    if args.command == "confirmation":
        from .experiment import run_confirmation

        _print(run_confirmation())
        return 0
    if args.command == "leverage-profiles":
        from .experiment import run_leverage_profiles

        _print(run_leverage_profiles())
        return 0
    if args.command == "report":
        from .report import build_manifest, build_result

        result = build_result(shadow_started=args.shadow_started)
        manifest = build_manifest()
        _print(
            {
                "final_status": result["final_status"],
                "reason": result["reason"],
                "failure_cause": result.get("failure_cause"),
                "artifacts": len(manifest["artifacts"]),
            }
        )
        return 0
    raise AssertionError(args.command)
