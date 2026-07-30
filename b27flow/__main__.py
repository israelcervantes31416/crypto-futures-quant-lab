"""Compact operator surface for the repaired B27.2 prospective shadow.

    python -m b27flow status
    python -m b27flow status --json
    python -m b27flow init-epoch
    python -m b27flow shadow
    python -m b27flow backfill
    python -m b27flow decide

All market access is through already durable public collector files.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from . import prospective
from .contracts import REQUIRED_STREAMS, build_contracts
from .coverage import (
    audit_segments,
    capability_matrix,
    read_operational_logs,
)
from .reader import segment_paths

DEFAULT_COLLECTOR_ROOT = prospective.DEFAULT_COLLECTOR_ROOT
DEFAULT_SHADOW_ROOT = prospective.DEFAULT_SHADOW_ROOT
MAX_WRITE_AGE_SECONDS = 120.0
MAX_HEARTBEAT_AGE_SECONDS = 1_200.0


def _processes(pattern: str) -> list[dict]:
    command = (
        "Get-CimInstance Win32_Process | "
        f"Where-Object {{ $_.CommandLine -match '{pattern}' }} | "
        "Select-Object ProcessId,ParentProcessId,CreationDate,CommandLine | "
        "ConvertTo-Json -Depth 3 -Compress"
    )
    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-Command", command],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    text = completed.stdout.strip()
    if completed.returncode != 0 or not text:
        return []
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return []
    return payload if isinstance(payload, list) else [payload]


def running_collector_processes() -> list[dict]:
    return _processes(r"(?i)-m\s+b26engine\s+collect(\s|$)")


def running_shadow_processes() -> list[dict]:
    return _processes(r"(?i)-m\s+b27flow\s+shadow(\s|$)")


def head_commit() -> str | None:
    return prospective.git_head()


def _read_optional_json(
    path: Path, *, kernel_locked: bool = False
) -> tuple[dict | None, str | None]:
    if not path.is_file():
        return None, None
    try:
        reader = (
            prospective.read_kernel_locked_json
            if kernel_locked
            else prospective.read_json_strict
        )
        return reader(path), None
    except (prospective.B27ShadowError, OSError) as exc:
        return None, str(exc)


def collector_status(root: Path) -> dict:
    quality_path = root / "quality-current.json"
    quality, quality_error = _read_optional_json(quality_path)
    quality = quality or {}
    counters = quality.get("counters", {})
    clock = prospective.read_jsonl_tolerant(root / "clock.jsonl")
    segments = segment_paths(root)
    partials = sorted((root / "segments").glob("*.partial"))
    newest = max(
        [path.stat().st_mtime for path in segments + partials], default=0.0
    )
    manifest = prospective.read_jsonl_tolerant(root / "manifest.jsonl")
    started_ns = quality.get("started_time_ns")
    uptime_hours = (
        (time.time_ns() - int(started_ns)) / 3.6e12 if started_ns else None
    )
    return {
        "root": str(root),
        "collector_commit": quality.get("collector_commit"),
        "uptime_hours": uptime_hours,
        "symbols": quality.get("symbols"),
        "messages": counters.get("messages"),
        "agg_trades": counters.get("agg_trades"),
        "agg_trade_gaps": counters.get("agg_trade_gaps"),
        "depth_gaps": counters.get("depth_gaps"),
        "disconnects": counters.get("disconnects"),
        "rest_errors": counters.get("rest_errors"),
        "clock_samples": counters.get("clock_samples"),
        "clock_local_minus_server_ms": (
            clock[-1].get("local_minus_server_ms") if clock else None
        ),
        "closed_segments": len(segments),
        "hashed_segments": len(
            [row for row in manifest if row.get("sha256")]
        ),
        "open_partials": len(partials),
        "seconds_since_last_write": (
            time.time() - newest if newest else None
        ),
        "public_only": quality.get("public_only"),
        "credentials_used": quality.get("credentials_used"),
        "order_transmission": quality.get("order_transmission"),
        "quality_error": quality_error,
    }


def trade_feed_state(collector: dict, rows_by_stream: dict) -> dict:
    counted = collector.get("agg_trades")
    sampled = int(rows_by_stream.get("aggTrade", 0))
    fresh = (
        collector.get("seconds_since_last_write") is not None
        and collector["seconds_since_last_write"] <= MAX_WRITE_AGE_SECONDS
    )
    flowing = bool(counted) and fresh
    return {
        "counter": counted,
        "sampled_rows": sampled,
        "writes_fresh": fresh,
        "state": (
            "FLOWING" if flowing else ("SAMPLE_ONLY" if sampled else "ABSENT")
        ),
    }


def _heartbeat_age(heartbeat: dict | None, now: datetime) -> float | None:
    if heartbeat is None:
        return None
    try:
        recorded = datetime.fromisoformat(str(heartbeat["recorded_utc"]))
    except (KeyError, TypeError, ValueError):
        return None
    if recorded.tzinfo is None:
        recorded = recorded.replace(tzinfo=timezone.utc)
    return (now - recorded).total_seconds()


def classify_shadow_authority(
    *,
    processes: list[dict],
    heartbeat: dict | None,
    heartbeat_error: str | None,
    lock: dict | None,
    lock_error: str | None,
    epoch: dict | None,
    head: str | None,
    collector_commit: str | None,
    now: datetime | None = None,
) -> dict:
    """Pure process/heartbeat/build classifier used by status and focal tests."""

    now = now or datetime.now(timezone.utc)
    writer_count = len(processes)
    age = _heartbeat_age(heartbeat, now)
    errors = [
        error for error in (heartbeat_error, lock_error) if error is not None
    ]
    process_pids = {int(process["ProcessId"]) for process in processes}
    heartbeat_pid = (
        int(heartbeat.get("pid", -1)) if heartbeat is not None else None
    )
    lock_pid = int(lock.get("pid", -1)) if lock is not None else None

    if writer_count > 1:
        errors.append(f"multiple shadow writers: {writer_count}")
    elif writer_count == 0:
        if heartbeat is not None and heartbeat.get("state") != "STOPPED":
            errors.append("heartbeat present/fresh history but process absent")
    else:
        if heartbeat is None:
            errors.append("process alive but heartbeat absent")
        elif age is None or age > MAX_HEARTBEAT_AGE_SECONDS:
            errors.append("process alive but heartbeat stale")
        elif heartbeat.get("state") not in {
            "RECOVERING",
            "WAITING_NEXT_BOUNDARY",
            "RUNNING",
        }:
            errors.append(
                f"process alive with invalid heartbeat state "
                f"{heartbeat.get('state')!r}"
            )
        if lock is None:
            errors.append("process alive but writer lock metadata absent")
        if heartbeat_pid not in process_pids:
            errors.append("heartbeat PID does not identify the shadow process")
        if lock_pid not in process_pids:
            errors.append("lock PID does not identify the shadow process")

    if epoch is None:
        errors.append("immutable prospective epoch absent")
    else:
        expected = {
            "campaign_id": epoch["campaign_id"],
            "epoch_sha256": epoch["_sha256"],
            "frozen_sha256": epoch["frozen_candidates_sha256"],
            "code_commit": epoch["repaired_code_commit"],
            "collector_build": epoch["collector_build"],
        }
        for authority_name, authority in (
            ("heartbeat", heartbeat),
            ("lock", lock),
        ):
            if authority is None:
                continue
            for field, value in expected.items():
                if authority.get(field) != value:
                    errors.append(
                        f"{authority_name} {field} mismatch: "
                        f"{authority.get(field)!r} != {value!r}"
                    )
        if head is not None and epoch["repaired_code_commit"] != head:
            errors.append("repository HEAD differs from repaired epoch build")
        if (
            collector_commit is not None
            and epoch["collector_build"] != collector_commit
        ):
            errors.append("collector build differs from repaired epoch")

    running = writer_count == 1 and not errors
    if running:
        state = "RUNNING"
    elif writer_count > 1:
        state = "ERROR_MULTIPLE_WRITERS"
    elif writer_count == 0:
        state = "STOPPED" if not errors else "ERROR_NOT_RUNNING"
    elif heartbeat is None:
        state = "ERROR_HEARTBEAT_ABSENT"
    elif age is None or age > MAX_HEARTBEAT_AGE_SECONDS:
        state = "ERROR_HEARTBEAT_STALE"
    else:
        state = "ERROR_AUTHORITY_MISMATCH"
    return {
        "state": state,
        "writer_count": writer_count,
        "running": running,
        "heartbeat_age_seconds": age,
        "processes": processes,
        "heartbeat": heartbeat,
        "lock": lock,
        "errors": errors,
    }


def _empty_sample() -> dict:
    return {
        "journal_decisions": 0,
        "unique_valid_market_events": 0,
        "valid_events": 0,
        "valid_events_required": 1000,
        "candidate_evaluations": 0,
        "actionable_decisions": 0,
        "flat_decisions": 0,
        "abstentions": 0,
        "settled_round_trips": 0,
        "pending_outcomes": 0,
        "invalid_outcomes": 0,
        "current_consecutive_operational_hours": 0.0,
        "operational_hours": 0.0,
        "operational_hours_required": 72.0,
        "total_observed_span_hours": 0.0,
        "boundaries_covered": 0,
        "eligible_boundaries": 0,
        "first_boundary_utc": None,
        "last_boundary_utc": None,
        "latest_boundary_ms": None,
        "complete": False,
    }


def next_automatic_action(payload: dict) -> str:
    """Operational truth in the exact priority order required by B27.2R."""

    collector = payload["collector"]
    collector_writers = payload["collector_writer_count"]
    age = collector.get("seconds_since_last_write")
    if collector_writers == 0 or age is None:
        return "start public collector from synchronized main: scripts/collector_start.ps1"
    if age > MAX_WRITE_AGE_SECONDS:
        return "collector stale: scripts/collector_stop.ps1 then scripts/collector_start.ps1"
    if collector_writers != 1:
        return (
            f"repair collector writer count ({collector_writers}); exactly one is required"
        )
    shadow = payload["shadow"]
    if shadow["writer_count"] != 1 or not shadow["running"]:
        return (
            "repair/start the shadow writer from synchronized main: "
            "scripts/b27_shadow_start.ps1"
        )
    if payload["epoch_state"] != "PASS":
        return "quarantine mismatched shadow state and establish one repaired epoch"
    if payload["frozen_hash_state"] != "PASS":
        return "stop shadow: frozen candidate hash mismatch"
    if payload["integrity"]["state"] != "PASS":
        return "stop shadow and repair authoritative-record integrity"
    if payload["reconciliation"]["state"] == "FAIL":
        return "stop shadow and repair journal-ledger reconciliation"
    sample = payload["sample"]
    if not sample["complete"]:
        remaining_events = max(
            0,
            int(sample["valid_events_required"])
            - int(sample["unique_valid_market_events"]),
        )
        remaining_hours = max(
            0.0,
            float(sample["operational_hours_required"])
            - float(sample["current_consecutive_operational_hours"]),
        )
        return (
            f"keep repaired shadow running: {remaining_events} unique valid "
            f"events and {remaining_hours:.1f} consecutive operational hours remain"
        )
    if payload["terminal_decision"] is None:
        return "final decision available: python -m b27flow decide"
    if payload["terminal_decision"].get("selected_candidate") is not None:
        return "human Demo authorization required; no automatic order action"
    return "terminal NO_PASS is immutable; stop this mechanism"


def build_status(args) -> dict:
    root = Path(args.root)
    shadow_root = Path(args.shadow)
    head = head_commit()
    contracts = build_contracts()
    collector = collector_status(root)
    collector_processes = running_collector_processes()
    segments = segment_paths(root)
    sample_paths = segments[-1:] + sorted(
        (root / "segments").glob("*.partial")
    )[-1:]
    audit = audit_segments(
        sample_paths, rows_per_segment=args.rows_per_segment
    )
    coverage = capability_matrix(audit, read_operational_logs(root))
    rows_by_stream = {
        key: value["rows"] for key, value in audit["streams"].items()
    }
    trade_feed = trade_feed_state(collector, rows_by_stream)
    missing = [
        stream
        for stream in coverage["missing_required_streams"]
        if not (
            stream == "aggTrade" and trade_feed["state"] == "FLOWING"
        )
    ]
    coverage_state = "PASS" if not missing else "FAIL"

    epoch = None
    epoch_error = None
    try:
        epoch = prospective.load_epoch(shadow_root)
    except prospective.B27ShadowError as exc:
        epoch_error = str(exc)
    heartbeat, heartbeat_error = _read_optional_json(
        shadow_root / prospective.HEARTBEAT_NAME
    )
    lock, lock_error = _read_optional_json(
        shadow_root / prospective.LOCK_NAME,
        kernel_locked=True,
    )
    shadow_processes = running_shadow_processes()
    shadow = classify_shadow_authority(
        processes=shadow_processes,
        heartbeat=heartbeat,
        heartbeat_error=heartbeat_error,
        lock=lock,
        lock_error=lock_error,
        epoch=epoch,
        head=head,
        collector_commit=collector.get("collector_commit"),
    )

    runner = None
    runner_error = None
    if epoch is not None:
        try:
            runner = prospective.ShadowRunner(
                collector_root=root,
                shadow_root=shadow_root,
                enforce_build=False,
            )
        except prospective.B27ShadowError as exc:
            runner_error = str(exc)
    if runner is None:
        sample = _empty_sample()
        metrics = {
            candidate: {
                "trades": 0,
                "net_usdt": 0.0,
                "profit_factor": None,
                "profit_factor_infinite": False,
            }
            for candidate in ("V1", "V2", "V3")
        }
        integrity = {
            "state": "FAIL",
            "errors": [error for error in (epoch_error, runner_error) if error],
        }
        reconciliation = {
            "state": "FAIL",
            "counts": {
                "actionable": 0,
                "settled": 0,
                "pending": 0,
                "terminal_invalid": 0,
            },
            "errors": list(integrity["errors"]),
        }
        gate = {
            "verdict": "PROMOTION_BLOCKED_INTEGRITY",
            "selected_candidate": None,
        }
    else:
        sample = prospective.sample_progress(runner)
        metrics = prospective.candidate_metrics(runner)
        integrity = prospective.integrity_report(runner)
        try:
            reconciliation = prospective.reconcile(runner)
        except prospective.B27ShadowError as exc:
            reconciliation = {
                "state": "FAIL",
                "counts": {
                    "actionable": sample["actionable_decisions"],
                    "settled": sample["settled_round_trips"],
                    "pending": sample["pending_outcomes"],
                    "terminal_invalid": sample["invalid_outcomes"],
                },
                "errors": [str(exc)],
            }
        try:
            gate = prospective.promotion_decision(runner)
        except prospective.B27ShadowError as exc:
            gate = {
                "verdict": "PROMOTION_BLOCKED_INTEGRITY",
                "selected_candidate": None,
                "error": str(exc),
            }
    terminal, terminal_error = _read_optional_json(
        shadow_root / prospective.FINAL_DECISION_NAME
    )
    if terminal_error:
        integrity = {
            "state": "FAIL",
            "errors": list(integrity.get("errors", []))
            + [terminal_error],
        }
    if terminal is not None:
        gate = {
            "verdict": terminal.get("verdict"),
            "selected_candidate": terminal.get("selected_candidate"),
        }

    epoch_errors = []
    if epoch_error:
        epoch_errors.append(epoch_error)
    if epoch is not None:
        if epoch["repaired_code_commit"] != head:
            epoch_errors.append("epoch repaired code differs from repository HEAD")
        if epoch["collector_build"] != collector.get("collector_commit"):
            epoch_errors.append("epoch collector build differs from running collector")
    epoch_state = "PASS" if not epoch_errors else "FAIL"
    frozen_state = (
        "PASS"
        if epoch is not None
        and epoch["frozen_candidates_sha256"] == prospective.FROZEN_SHA256
        else "FAIL"
    )
    payload = {
        "schema": "b27-2r-operator-status-v2",
        "recorded_utc": datetime.now(timezone.utc).isoformat(),
        "repository_head": head,
        "head_commit": head,
        "preregistration_sha256": contracts.preregistration_sha256,
        "frozen_candidates_sha256": prospective.FROZEN_SHA256,
        "frozen_hash_state": frozen_state,
        "epoch": epoch,
        "epoch_state": epoch_state,
        "epoch_errors": epoch_errors,
        "prospective_start_utc": (
            epoch.get("prospective_start_utc") if epoch else None
        ),
        "campaign_id": epoch.get("campaign_id") if epoch else None,
        "collector": collector,
        "collector_writer_count": len(collector_processes),
        "collector_processes": collector_processes,
        "trade_feed": trade_feed,
        "required_streams": sorted(REQUIRED_STREAMS),
        "coverage_gate": coverage_state,
        "coverage_gate_from_segment_sample": coverage["coverage_gate"],
        "missing_required_streams": missing,
        "rows_by_stream_in_sample": rows_by_stream,
        "shadow": {"root": str(shadow_root), **shadow},
        "sample": sample,
        "candidates": metrics,
        "integrity": integrity,
        "reconciliation": reconciliation,
        "gate_state": gate["verdict"],
        "gate_verdict": gate["verdict"],
        "selected_candidate": gate.get("selected_candidate"),
        "terminal_decision": terminal,
        "demo": {
            "state": "BLOCKED",
            "reason": "repair does not authorize Demo; later explicit human authorization is required",
        },
    }
    payload["next_automatic_action"] = next_automatic_action(payload)
    payload["operational"] = (
        len(collector_processes) == 1
        and collector.get("seconds_since_last_write") is not None
        and collector["seconds_since_last_write"] <= MAX_WRITE_AGE_SECONDS
        and shadow["running"]
        and epoch_state == "PASS"
        and frozen_state == "PASS"
        and integrity["state"] == "PASS"
        and reconciliation["state"] in {"PASS", "PENDING"}
    )
    return payload


def print_status(payload: dict) -> None:
    collector = payload["collector"]
    sample = payload["sample"]
    shadow = payload["shadow"]
    print(f"repository HEAD     : {payload['repository_head']}")
    print(f"collector build     : {collector['collector_commit']}")
    print(f"collector writers   : {payload['collector_writer_count']}")
    print(f"collector write age : {collector['seconds_since_last_write']} s")
    print(
        f"collector feed      : {payload['trade_feed']['state']} "
        f"(agg trades {collector['agg_trades']}, gaps {collector['agg_trade_gaps']})"
    )
    print(
        f"collector segments  : {collector['closed_segments']} closed, "
        f"{collector['hashed_segments']} hashed"
    )
    print(
        f"shadow build        : "
        f"{(payload['epoch'] or {}).get('repaired_code_commit')}"
    )
    print(
        f"shadow writers      : {shadow['writer_count']} "
        f"({shadow['state']}, heartbeat age {shadow['heartbeat_age_seconds']} s)"
    )
    print(f"campaign / epoch    : {payload['campaign_id']} / {payload['epoch_state']}")
    print(f"prospective start   : {payload['prospective_start_utc']}")
    print(f"latest boundary     : {sample['last_boundary_utc']}")
    print(
        f"unique valid events : {sample['unique_valid_market_events']}/"
        f"{sample['valid_events_required']}"
    )
    print(
        f"candidate evals     : {sample['candidate_evaluations']}  "
        f"actionable {sample['actionable_decisions']}  "
        f"FLAT {sample['flat_decisions']}  abstain {sample['abstentions']}"
    )
    print(
        f"outcomes            : settled {sample['settled_round_trips']}  "
        f"pending {sample['pending_outcomes']}  invalid {sample['invalid_outcomes']}"
    )
    print(
        f"consecutive hours   : "
        f"{sample['current_consecutive_operational_hours']:.2f}/"
        f"{sample['operational_hours_required']:.0f}  "
        f"(total span {sample['total_observed_span_hours']:.2f})"
    )
    for candidate_id, metrics in payload["candidates"].items():
        pf = metrics.get("profit_factor")
        pf_text = (
            "inf"
            if metrics.get("profit_factor_infinite")
            else "n/a"
            if pf is None
            else f"{pf:.3f}"
        )
        print(
            f"{candidate_id:20}: trades={metrics.get('trades', 0)} "
            f"net={metrics.get('net_usdt', 0.0):.4f} PF={pf_text}"
        )
    print(f"integrity           : {payload['integrity']['state']}")
    print(f"reconciliation      : {payload['reconciliation']['state']}")
    print(f"gate                : {payload['gate_state']}")
    print(
        f"Demo                : {payload['demo']['state']} "
        f"({payload['demo']['reason']})"
    )
    print(f"next action         : {payload['next_automatic_action']}")


def _refuse_mixed_epoch_creation(shadow_root: Path) -> None:
    epoch_path = shadow_root / prospective.EPOCH_NAME
    if epoch_path.exists():
        return
    authorities = (
        prospective.JOURNAL_NAME,
        prospective.SNAPSHOT_NAME,
        prospective.LEDGER_NAME,
        prospective.HEARTBEAT_NAME,
        prospective.FINAL_DECISION_NAME,
    )
    present = [name for name in authorities if (shadow_root / name).exists()]
    if present:
        raise prospective.B27ShadowError(
            "shadow state predates the repaired epoch; quarantine the complete "
            f"directory first (found {present})"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="b27flow")
    parser.add_argument(
        "command",
        choices=(
            "status",
            "init-epoch",
            "shadow",
            "backfill",
            "decide",
            "request-stop",
            "quarantine",
        ),
    )
    parser.add_argument("--root", default=str(DEFAULT_COLLECTOR_ROOT))
    parser.add_argument("--shadow", default=str(DEFAULT_SHADOW_ROOT))
    parser.add_argument("--rows-per-segment", type=int, default=20_000)
    parser.add_argument("--max-boundaries", type=int)
    parser.add_argument("--prospective-start-ms", type=int)
    parser.add_argument("--pid", type=int)
    parser.add_argument("--reason")
    parser.add_argument("--build")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    try:
        if args.command == "status":
            payload = build_status(args)
            if args.json:
                print(
                    json.dumps(
                        payload, indent=2, sort_keys=True, default=float
                    )
                )
            else:
                print_status(payload)
            return 0 if payload["operational"] else 2

        shadow_root = Path(args.shadow)
        collector_root = Path(args.root)
        if args.command == "quarantine":
            processes = running_shadow_processes()
            if processes:
                raise prospective.B27ShadowError(
                    f"refusing quarantine while {len(processes)} shadow writer(s) exist"
                )
            if not args.reason or not args.build:
                raise prospective.B27ShadowError(
                    "quarantine requires --reason and --build"
                )
            payload = prospective.quarantine_shadow(
                shadow_root, reason=args.reason, build=args.build
            )
            print(json.dumps(payload, indent=2, sort_keys=True))
            return 0

        if args.command == "init-epoch":
            _refuse_mixed_epoch_creation(shadow_root)
            payload = prospective.create_epoch(
                shadow_root,
                collector_root,
                prospective_start_ms=args.prospective_start_ms,
            )
            print(json.dumps(payload, indent=2, sort_keys=True))
            return 0

        if args.command == "request-stop":
            if args.pid is None:
                raise prospective.B27ShadowError("request-stop requires --pid")
            payload = prospective.request_stop(shadow_root, args.pid)
            print(json.dumps(payload, indent=2, sort_keys=True))
            return 0

        runner = prospective.ShadowRunner(
            collector_root=collector_root, shadow_root=shadow_root
        )
        if args.command == "backfill":
            processed = runner.recover_missed()
            print(
                json.dumps(
                    {
                        "campaign_id": runner.epoch["campaign_id"],
                        "boundaries_processed": processed,
                    },
                    indent=2,
                )
            )
            return 0
        if args.command == "decide":
            payload = prospective.decide_once(runner)
            print(json.dumps(payload, indent=2, sort_keys=True, default=float))
            return 0
        print(
            json.dumps(
                {
                    "shadow": "starting",
                    "campaign_id": runner.epoch["campaign_id"],
                    "epoch_sha256": runner.epoch["_sha256"],
                    "frozen_sha256": runner.frozen["_sha256"],
                    "code_commit": runner.epoch["repaired_code_commit"],
                    "collector_root": str(runner.collector_root),
                    "shadow_root": str(runner.shadow_root),
                }
            ),
            flush=True,
        )
        runner.serve(max_boundaries=args.max_boundaries)
        return 0
    except prospective.B27ShadowError as exc:
        print(f"B27_2R_BLOCKED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
