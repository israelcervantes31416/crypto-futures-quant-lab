"""CLI G5 fail-closed. Sin comandos de optimización, reintento o cambio de
parámetros; la ejecución exige autorización, freeze, preflight READY y
confirmación explícita. Tras un resultado económico válido queda bloqueada
permanentemente por el TrialRegistry (N=1)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from g4sim.types import canonical_json_bytes

from . import protocol
from .errors import G5Error, GateBlockedG5
from .preflight import Preflight
from .registry import G5TrialRegistry

ROOT = Path(__file__).resolve().parents[1]

ALLOWED_COMMANDS = (
    "preflight", "verify-protocol", "verify-data", "verify-g4",
    "build-split-manifest", "show-locked-partitions", "run-synthetic-parity",
    "verify-trial", "inspect-summary", "reproduce-metrics-readonly",
    "verify-artifacts", "show-status",
)


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(
        prog="g5eval",
        description="Evaluación preinscrita G5 (protocolo congelado G2 v1.0)")
    sub = cli.add_subparsers(dest="command", required=True)
    for name in ALLOWED_COMMANDS:
        command = sub.add_parser(name)
        if name in {"verify-trial", "inspect-summary",
                    "reproduce-metrics-readonly", "verify-artifacts"}:
            command.add_argument("--trial", default=None)
    return cli


def _print(payload: dict) -> None:
    sys.stdout.write(canonical_json_bytes(payload).decode("utf-8"))


def _preflight() -> dict:
    report = Preflight(ROOT).run()
    return report.as_dict()


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    command = args.command
    try:
        if command == "preflight":
            payload = _preflight()
            _print(payload)
            return 0 if payload["verdict"] == "READY" else 3
        if command == "verify-protocol":
            _print({"protocol": protocol.protocol_manifest(),
                    "protocol_hash": protocol.protocol_hash()})
            return 0
        if command == "verify-data":
            payload = _preflight()
            data_checks = [c for c in payload["checks"]
                           if c["check_id"].startswith(("g3-", "artifact-"))]
            ok = all(c["ok"] for c in data_checks)
            _print({"verdict": "PASS" if ok else "FAIL", "checks": data_checks})
            return 0 if ok else 3
        if command == "verify-g4":
            payload = _preflight()
            g4_checks = [c for c in payload["checks"]
                         if c["check_id"].startswith("g4-")]
            ok = all(c["ok"] for c in g4_checks)
            _print({"verdict": "PASS" if ok else "FAIL", "checks": g4_checks})
            return 0 if ok else 3
        if command == "show-locked-partitions":
            _print({"allowed": list(protocol.G5_ALLOWED_PARTITIONS),
                    "locked": list(protocol.G5_LOCKED_PARTITIONS),
                    "test_final_locked": True})
            return 0
        if command == "show-status":
            status = json.loads((ROOT / "docs/gates/g5/G5_STATUS.json")
                                .read_text(encoding="utf-8"))
            _print(status)
            return 0
        if command == "build-split-manifest":
            from .splitbuild import build_and_write_split_manifest
            payload = build_and_write_split_manifest(ROOT)
            _print(payload)
            return 0
        if command == "run-synthetic-parity":
            _print({"note": "la paridad sintética G5→G4 se ejecuta en la suite "
                            "offline (tests/test_g5_engine_parity.py); este "
                            "comando no toca datos reales",
                    "command": "python -m unittest tests.test_g5_engine_parity -v"})
            return 0
        if command in {"verify-trial", "inspect-summary",
                       "reproduce-metrics-readonly", "verify-artifacts"}:
            registry = G5TrialRegistry(ROOT / "artifacts/g5/registry/g5_trials.jsonl")
            state = registry.selection_trial_state()
            if not state["reserved"]:
                _print({"verdict": "NO_TRIAL",
                        "detail": "no existe selection_trial reservado ni "
                                  "ejecutado; N=1 intacto",
                        "budget_remaining": state["budget_remaining"]})
                return 3
            _print({"records": [r.__dict__ for r in state["records"]]})
            return 0
    except (G5Error, GateBlockedG5) as exc:
        _print({"verdict": "BLOCKED_FAILED_CLOSED", "error": str(exc)})
        return 4
    raise SystemExit(f"unknown command: {command}")


if __name__ == "__main__":
    raise SystemExit(main())
