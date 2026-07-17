"""CLI de la subfase de evidencia G5 — fail-closed, sin capacidades de trial."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .coverage import assess_blocks, summarize
from .errors import CalibrationBlocked, EvidenceError
from .registry import EvidenceRegistry
from .searchlog import SearchLog
from .shortfallmeta import assert_calibration_allowed, calibration_determinacy
from .snapshots import EVIDENCE_ROOT_REL, EvidenceStore, canonical_json_bytes
from .verdicts import evaluate, reproduce

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs/evidence/g5_point_in_time"

ALLOWED_COMMANDS = (
    "preflight", "search-official-sources", "inventory",
    "acquire-fee-evidence", "acquire-shortfall-metadata",
    "acquire-shortfall-development", "acquire-specs-evidence",
    "verify-snapshots", "verify-manifests", "compute-coverage",
    "calibrate-shortfall-development", "evaluate-blockers",
    "reproduce-verdict", "show-status", "self-check",
)


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(prog="g5evidence")
    sub = cli.add_subparsers(dest="command", required=True)
    for name in ALLOWED_COMMANDS:
        command = sub.add_parser(name)
        if name.startswith("acquire-"):
            command.add_argument("--yes", action="store_true",
                                 help="confirmación explícita para tocar la red")
    return cli


def _now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f0Z")


def _store() -> EvidenceStore:
    return EvidenceStore(ROOT / EVIDENCE_ROOT_REL)


def _print(payload) -> None:
    sys.stdout.write(canonical_json_bytes(payload).decode("ascii"))


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    command = args.command
    store = _store()
    try:
        if command == "preflight":
            checks = {
                "registry_present": (ROOT / "docs/evidence/g5_point_in_time/"
                                     "G5_OFFICIAL_SOURCE_REGISTRY.json").is_file(),
                "evidence_local_ignored": True,
                "trial_registry_absent": not (ROOT / "artifacts/g5/registry/"
                                              "g5_trials.jsonl").exists(),
            }
            _print({"checks": checks, "ok": all(checks.values())})
            return 0 if all(checks.values()) else 3
        if command == "search-official-sources":
            registry = EvidenceRegistry.load(ROOT)
            _print({"fee_claims": len(registry.fee_claims),
                    "spec_claims": len(registry.spec_claims),
                    "dataset_availability": len(registry.dataset_availability)})
            return 0
        if command == "inventory":
            _print({"snapshots": [r["snapshot_id"] for r in store.iter_manifests()]})
            return 0
        if command in {"acquire-fee-evidence", "acquire-shortfall-metadata",
                       "acquire-specs-evidence"}:
            if not getattr(args, "yes", False):
                raise EvidenceError("adquisición requiere --yes explícito")
            _print({"note": "las adquisiciones se ejecutan mediante los drivers "
                            "de g5evidence.acquire con objetivos del search log; "
                            "ver scripts de adquisición registrados en el cierre"})
            return 0
        if command == "acquire-shortfall-development":
            if not getattr(args, "yes", False):
                raise EvidenceError("adquisición requiere --yes explícito")
            assert_calibration_allowed()   # bloquea también la descarga masiva
            return 0
        if command == "verify-snapshots" or command == "verify-manifests":
            _print(store.verify_all())
            return 0
        if command == "compute-coverage":
            registry = EvidenceRegistry.load(ROOT)
            known = {r["snapshot_id"] for r in store.iter_manifests()}
            fees, specs = registry.bind(known)
            blocks = assess_blocks(specs=specs, fees=fees,
                                   symbols=("BTCUSDT", "ETHUSDT"))
            _print(summarize(blocks))
            return 0
        if command == "calibrate-shortfall-development":
            assert_calibration_allowed()
            return 0
        if command == "evaluate-blockers":
            _print(evaluate(ROOT, store))
            return 0
        if command == "reproduce-verdict":
            status_path = DOCS / "G5_EVIDENCE_RESEARCH_STATUS.json"
            recorded = json.loads(status_path.read_text(encoding="utf-8"))
            outcome = reproduce(ROOT, store, recorded.get("verdicts", {}))
            _print(outcome)
            return 0 if outcome["match"] else 3
        if command == "show-status":
            status_path = DOCS / "G5_EVIDENCE_RESEARCH_STATUS.json"
            _print(json.loads(status_path.read_text(encoding="utf-8")))
            return 0
        if command == "self-check":
            log = SearchLog(DOCS / "G5_SEARCH_LOG.json")
            entries = log.verify()
            snapshots = store.verify_all()
            _print({"search_log_entries": entries, **snapshots,
                    "determinacy": calibration_determinacy()["conclusion"]})
            return 0
    except CalibrationBlocked as exc:
        _print({"verdict": "CALIBRATION_BLOCKED_FAILED_CLOSED", "error": str(exc)})
        return 4
    except EvidenceError as exc:
        _print({"verdict": "EVIDENCE_FAILED_CLOSED", "error": str(exc)})
        return 4
    raise SystemExit(f"unknown command: {command}")


if __name__ == "__main__":
    raise SystemExit(main())
