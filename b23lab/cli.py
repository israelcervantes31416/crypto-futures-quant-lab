"""Command-line entry points for B23 offline evidence generation."""
from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path

from .audit import run_b22_audit
from .campaign import run_train_campaign
from .costs import build_cost_surface
from .inventory import build_inventory
from .protocol import build_protocol
from .result_audit import audit_train_result


def _atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(value, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="b23lab")
    commands = parser.add_subparsers(dest="command", required=True)
    audit = commands.add_parser("audit-b22")
    audit.add_argument("--output", type=Path)
    inventory = commands.add_parser("inventory")
    inventory.add_argument("--output", type=Path, action="append")
    costs = commands.add_parser("freeze-costs")
    costs.add_argument("--output", type=Path, action="append")
    protocol = commands.add_parser("freeze-protocol")
    protocol.add_argument("--cost-surface", type=Path, required=True)
    protocol.add_argument("--output", type=Path, action="append")
    campaign = commands.add_parser("run-train")
    campaign.add_argument("--output", type=Path, action="append")
    campaign.add_argument("--ledger-root", type=Path, required=True)
    result_audit = commands.add_parser("audit-train-result")
    result_audit.add_argument("--result", type=Path, required=True)
    result_audit.add_argument("--ledger-root", type=Path, required=True)
    result_audit.add_argument("--output", type=Path, action="append")
    args = parser.parse_args(argv)
    if args.command == "audit-b22":
        result = run_b22_audit()
        if args.output:
            _atomic_json(args.output, result)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result["state"] in {
            "B22_AUDIT_CONFIRMED_NO_PASS",
            "B22_AUDIT_INVALIDATED",
        } else 2
    if args.command == "inventory":
        result = build_inventory()
    elif args.command == "freeze-costs":
        result = build_cost_surface()
    elif args.command == "freeze-protocol":
        cost_surface = json.loads(
            args.cost_surface.read_text(encoding="utf-8"))
        result = build_protocol(cost_surface)
    elif args.command == "run-train":
        result, ledgers = run_train_campaign()
        args.ledger_root.mkdir(parents=True, exist_ok=True)
        for name, ledger in ledgers.items():
            _atomic_json(args.ledger_root / f"{name}.json", ledger)
    elif args.command == "audit-train-result":
        result = audit_train_result(args.result, args.ledger_root)
    else:
        return 2
    for output in args.output or ():
        _atomic_json(output, result)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
