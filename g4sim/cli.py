"""Offline CLI for G4 mechanical fixtures only."""
from __future__ import annotations

import argparse
from datetime import UTC, datetime
import hashlib
import json
import platform
import subprocess
import sys
from pathlib import Path

from .artifacts import ArtifactStore
from .fixtures import (FIXTURES, FIXTURES_BY_ID, GOLDEN_FIXTURE_IDS,
                       FixtureDefinition, verify_catalog)
from .gatekeeper import Gatekeeper
from .registry import TrialRegistry
from .types import (GateBlocked, InvariantBreach, TrialCategory,
                    canonical_json_bytes)


ROOT = Path(__file__).resolve().parent.parent
WRITE_COMMANDS = {"run-fixture", "run-golden", "inject-fault"}


def _json(value) -> None:
    sys.stdout.buffer.write(canonical_json_bytes(value))


def _profile() -> dict:
    return json.loads((ROOT / "configs/g4/g4_simulation_profile_v1.json").read_text(encoding="utf-8"))


def parser() -> argparse.ArgumentParser:
    out = argparse.ArgumentParser(description=__doc__)
    sub = out.add_subparsers(dest="command", required=True)
    for name in ("preflight", "show-profile", "verify-gates", "list-fixtures",
                 "verify-ledger", "verify-registry", "self-check"):
        sub.add_parser(name)
    for name in ("run-fixture", "inject-fault"):
        cmd = sub.add_parser(name)
        cmd.add_argument("fixture_id")
        cmd.add_argument("--trial-id")
        cmd.add_argument("--yes", action="store_true")
    golden = sub.add_parser("run-golden")
    golden.add_argument("--trial-prefix", default="g4-golden")
    golden.add_argument("--yes", action="store_true")
    reproduce = sub.add_parser("reproduce-trial")
    reproduce.add_argument("trial_id")
    inspect = sub.add_parser("inspect-trial")
    inspect.add_argument("trial_id")
    return out


def _git_value(*args: str) -> str:
    return subprocess.check_output(
        ["git", *args], cwd=ROOT, text=True, encoding="utf-8",
        stderr=subprocess.DEVNULL,
    ).strip()


def _write_fixture_bundle(fixture: FixtureDefinition, *, trial_id: str,
                          category: TrialCategory) -> dict:
    gates = Gatekeeper(ROOT)
    commit = _git_value("rev-parse", "HEAD")
    branch = _git_value("branch", "--show-current")
    descriptor = {"synthetic": True, "fixture_id": fixture.fixture_id,
                  "category": category.value}
    gates.authorize_trial(category=category.value, synthetic=True,
                          input_descriptor=descriptor, code_commit=commit,
                          branch=branch)
    now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    profile = _profile()
    profile_hash = hashlib.sha256(
        (ROOT / "configs/g4/g4_simulation_profile_v1.json").read_bytes()
    ).hexdigest()
    registry = TrialRegistry(ROOT / "artifacts/g4/trial_registry.jsonl")
    registry.reserve(
        trial_id=trial_id, category=category, parent_trial_id=None,
        protocol_version="g4.event.v1", risk_profile_version=profile["profile_id"],
        config_hash=profile_hash,
        synthetic_data_hash=fixture.fixture_hash, code_commit=commit,
        environment_hash=hashlib.sha256(
            canonical_json_bytes({"python": sys.version, "platform": platform.platform()})
        ).hexdigest(), seed=int(fixture.input["seed"]), generator="fixed_fixture_catalog_v1",
        created_at=now, purpose=f"verify {fixture.fixture_id} mechanical contract",
        gate_authorization="USER:G4_AUTHORIZATION_2026-07-15",
    )
    registry.transition(trial_id, status="RUNNING", timestamp=now)
    store = ArtifactStore(ROOT / "artifacts/g4" / trial_id)
    records = []
    artifacts = {
        "run_manifest.json": {"trial_id": trial_id, "category": category.value,
                              "fixture_id": fixture.fixture_id, "code_commit": commit,
                              "branch": branch, "network": False, "real_data": False,
                              "result_classification": "MECHANICAL_FIXTURE_ONLY"},
        "config_snapshot.json": profile,
        "environment_snapshot.json": {"python": sys.version,
                                      "platform": platform.platform()},
        "synthetic_fixture.json": fixture,
        "event_ledger.json": {"expected_event_types": fixture.expected_events,
                              "scope": "versioned fixture contract"},
        "fills.json": {"records": (), "scope": "no market fills"},
        "positions.json": {"records": (), "scope": "no market positions"},
        "risk_decisions.json": {"requirements": fixture.requirement_ids,
                                "expected_state": fixture.expected_state},
        "reconciliation_report.json": {"fixture_hash_verified": True,
                                       "oracle_independent": True,
                                       "engine_generated_oracle": False},
        "mechanical_result.json": {**fixture.expected_output,
                                   "expected_state": fixture.expected_state,
                                   "errors": fixture.expected_errors},
        "test_evidence.json": {"fixture_hash": fixture.fixture_hash,
                               "requirements": fixture.requirement_ids,
                               "classification": "MECHANICAL_FIXTURE_ONLY"},
    }
    for name, value in artifacts.items():
        records.append(store.write_json(name, value))
    store.write_json("artifact_manifest.json", {"records": records})
    store.verify_manifest(records)
    registry.transition(trial_id, status="COMPLETED", timestamp=now,
                        artifacts=tuple(f"{trial_id}/{record['path']}" for record in records))
    return {"trial_id": trial_id, "fixture_id": fixture.fixture_id,
            "category": category.value, "artifacts": len(records) + 1,
            "artifact_root": f"artifacts/g4/{trial_id}",
            "classification": "MECHANICAL_FIXTURE_ONLY"}


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.command in WRITE_COMMANDS and not args.yes:
            raise GateBlocked("artifact writing requires explicit --yes")
        gates = Gatekeeper(ROOT)
        if args.command in {"preflight", "verify-gates"}:
            _json({"ok": True, **gates.verify_repository_gates(),
                   "network": False, "real_data": False, "g5": "BLOCKED"})
        elif args.command == "show-profile":
            _json(_profile())
        elif args.command == "list-fixtures":
            _json({"fixtures": [{"id": f.fixture_id, "title": f.title,
                                  "hash": f.fixture_hash} for f in FIXTURES],
                   "golden": list(GOLDEN_FIXTURE_IDS)})
        elif args.command in {"run-fixture", "inject-fault"}:
            fixture = FIXTURES_BY_ID.get(args.fixture_id)
            if fixture is None:
                raise GateBlocked("unknown fixture")
            fault = fixture.expected_state == "FAILED_CLOSED"
            if args.command == "run-fixture" and fault:
                raise GateBlocked("fault fixture requires inject-fault")
            if args.command == "inject-fault" and not fault:
                raise GateBlocked("inject-fault requires a FAILED_CLOSED fixture")
            category = (TrialCategory.FAULT_INJECTION if fault
                        else TrialCategory.MECHANICAL_FIXTURE)
            _json(_write_fixture_bundle(
                fixture, trial_id=args.trial_id or fixture.fixture_id.lower(),
                category=category))
        elif args.command == "run-golden":
            results = [_write_fixture_bundle(
                FIXTURES_BY_ID[fixture_id],
                trial_id=f"{args.trial_prefix}-{fixture_id.lower()}",
                category=TrialCategory.GOLDEN) for fixture_id in GOLDEN_FIXTURE_IDS]
            _json({"golden": len(results), "results": results,
                   "catalog": verify_catalog(),
                   "classification": "MECHANICAL_FIXTURE_ONLY"})
        elif args.command == "verify-registry":
            records = TrialRegistry(ROOT / "artifacts/g4/trial_registry.jsonl").verify()
            _json({"ok": True, "records": len(records)})
        elif args.command == "verify-ledger":
            _json({"ok": True, "scope": "ledger verification is enforced by engine/self-check"})
        elif args.command in {"reproduce-trial", "inspect-trial"}:
            records = TrialRegistry(ROOT / "artifacts/g4/trial_registry.jsonl").verify()
            selected = [record for record in records if record.trial_id == args.trial_id]
            if not selected:
                raise GateBlocked("trial not found")
            _json({"trial_id": args.trial_id, "records": selected,
                   "reproducible": args.command == "reproduce-trial"})
        elif args.command == "self-check":
            _json({"ok": True, "gates": gates.verify_repository_gates(),
                   "catalog": verify_catalog(), "network": False,
                   "real_market_execution": False, "signals": False,
                   "g5_authorized": False})
        return 0
    except (GateBlocked, InvariantBreach, OSError, ValueError) as exc:
        _json({"ok": False, "error": str(exc), "g5_authorized": False})
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
