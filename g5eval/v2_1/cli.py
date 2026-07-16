"""Fixed-surface v2.1 CLI: readiness, one reservation and one execution."""
from __future__ import annotations

import argparse
import json

from . import protocol
from .guards import TrialReadinessVerifier
from .registry import V21TrialRegistry
from .runner import SelectionTrialRunner


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m g5eval.v2_1.cli")
    parser.add_argument("command", choices=("verify-readiness", "reserve",
                                            "execute", "retry"))
    args = parser.parse_args(argv)
    if args.command == "verify-readiness":
        attestation = TrialReadinessVerifier(protocol.ROOT).verify()
        payload = {"trial_id": attestation.trial_id,
                   "attestation_hash": attestation.attestation_hash}
    elif args.command == "reserve":
        record = V21TrialRegistry(protocol.ROOT).reserve()
        payload = {"trial_id": record.trial_id, "status": record.status,
                   "budget_before": record.budget_before,
                   "budget_after": record.budget_after}
    elif args.command == "execute":
        path, report = SelectionTrialRunner(protocol.ROOT).execute()
        payload = {"result_path": path.relative_to(protocol.ROOT).as_posix(), **report}
    else:
        path, report = SelectionTrialRunner(protocol.ROOT).retry()
        payload = {"result_path": path.relative_to(protocol.ROOT).as_posix(), **report}
    print(json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
