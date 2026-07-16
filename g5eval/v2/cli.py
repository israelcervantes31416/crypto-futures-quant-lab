"""Read-only CLI for inspecting the ratified and frozen G5 v2 protocol."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from g4sim.types import canonical_json_bytes
from g5eval.errors import G5Error

from . import protocol
from .guards import V2CandidateGuard
from .preflight import run_candidate_preflight
from .ratification import validate_candidate_bundle, validate_final_bundle

ROOT = protocol.ROOT
ALLOWED_COMMANDS = (
    "audit-pr-stack",
    "verify-v1",
    "show-v1-closure",
    "verify-v2-draft",
    "show-v2-changes",
    "show-shortfall-candidate",
    "compare-v1-v2",
    "verify-v2-config",
    "verify-v2-frozen",
    "verify-frozen-hash",
    "show-ratification",
    "verify-ratification-guard",
    "generate-ratification-packet",
    "show-status",
    "self-check",
)


def parser() -> argparse.ArgumentParser:
    command = argparse.ArgumentParser(prog="g5eval-v2-candidate")
    sub = command.add_subparsers(dest="command", required=True)
    for name in ALLOWED_COMMANDS:
        sub.add_parser(name)
    return command


def _emit(payload: dict) -> None:
    sys.stdout.write(canonical_json_bytes(payload).decode("utf-8"))


def _doc(rel: str) -> dict:
    path = ROOT / rel
    return {"path": rel, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "present": path.is_file()}


def _verify_v1() -> dict:
    status = json.loads((ROOT / "docs/gates/g5/v1/G5_V1_EXECUTABILITY_STATUS.json")
                        .read_text(encoding="utf-8"))
    frozen = ROOT / status["frozen_path"]
    return {
        "status": status["status"],
        "frozen_hash_match": hashlib.sha256(frozen.read_bytes()).hexdigest()
        == status["frozen_sha256"],
        "trial_reserved": status["trial_reserved"],
        "trial_executed": status["trial_executed"],
        "trial_budget_remaining": status["trial_budget_remaining"],
    }


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.command == "audit-pr-stack":
            _emit(_doc("docs/audits/G5_PR6_PR7_INDEPENDENT_AUDIT.md"))
        elif args.command == "verify-v1":
            payload = _verify_v1()
            _emit(payload)
            return 0 if payload["frozen_hash_match"] else 3
        elif args.command == "show-v1-closure":
            _emit(_doc("docs/gates/g5/v1/G5_V1_EXECUTABILITY_CLOSURE.md"))
        elif args.command == "verify-v2-draft":
            _emit(validate_candidate_bundle(ROOT))
        elif args.command in {"verify-v2-config", "verify-v2-frozen",
                              "verify-frozen-hash"}:
            _emit(validate_final_bundle(ROOT))
        elif args.command in {"show-v2-changes", "compare-v1-v2"}:
            _emit(_doc("docs/gates/g2/candidates/v2/G2_V1_V2_CHANGELOG.md"))
        elif args.command == "show-shortfall-candidate":
            _emit({"candidate": {k: str(v) for k, v in protocol.SHORTFALLS.items()},
                   "human_ratified": True, "frozen": True,
                   "independent_audit_passed": False})
        elif args.command == "show-ratification":
            _emit(_doc("docs/gates/g2/ratifications/G2_V2_RATIFICATION_2026-07-16.md"))
        elif args.command == "verify-ratification-guard":
            _emit(V2CandidateGuard(ROOT).verify_all_blocked())
        elif args.command == "generate-ratification-packet":
            # Generation is deterministic inspection: no file is created.
            _emit(_doc("docs/gates/g2/candidates/v2/G2_V2_RATIFICATION_PACKET.md"))
        elif args.command == "show-status":
            _emit(json.loads((ROOT / protocol.FROZEN_STATUS_REL)
                             .read_text(encoding="utf-8")))
        elif args.command == "self-check":
            _emit({"v1": _verify_v1(), "v2": run_candidate_preflight(ROOT)})
        return 0
    except (OSError, ValueError, G5Error) as exc:
        _emit({"verdict": "BLOCKED_FAILED_CLOSED", "error": str(exc)})
        return 4
    raise SystemExit(f"unknown command: {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())
