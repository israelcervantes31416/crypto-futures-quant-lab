"""Command line entrypoint for the B32 research engine."""
from __future__ import annotations

import argparse
import json

from .contracts import contract_hash, load_contract, source_hash
from .experiment import run_development, run_selection


def _print(value: object) -> None:
    print(json.dumps(value, indent=2, sort_keys=True, default=str))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m b32engine")
    command = parser.add_subparsers(dest="command", required=True)
    command.add_parser("verify-contract")
    development = command.add_parser("development")
    development.add_argument("--skip-hash-verification", action="store_true")
    selection = command.add_parser("selection")
    selection.add_argument("--skip-hash-verification", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "verify-contract":
        contract = load_contract()
        _print(
            {
                "schema": contract["schema"],
                "contract_sha256": contract_hash(),
                "source_sha256": source_hash(),
                "terminal_states": contract["terminal_states"],
            }
        )
        return 0
    if args.command == "development":
        _print(
            run_development(
                verify_hashes=not args.skip_hash_verification
            )
        )
        return 0
    if args.command == "selection":
        _print(
            run_selection(
                verify_hashes=not args.skip_hash_verification
            )
        )
        return 0
    raise AssertionError(args.command)
