"""Compact operator surface for B27.

    python -m b27flow status              # one screen: collector, sample, economics
    python -m b27flow status --json
    python -m b27flow shadow              # run the frozen prospective shadow loop
    python -m b27flow backfill            # decide boundaries already in the record
    python -m b27flow decide              # run the frozen promotion gates once

Read-only against the market: no network client, no credential, no order path.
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
from .coverage import audit_segments, capability_matrix, coverage_gate, read_operational_logs
from .reader import segment_paths

DEFAULT_COLLECTOR_ROOT = prospective.DEFAULT_COLLECTOR_ROOT
DEFAULT_SHADOW_ROOT = prospective.DEFAULT_SHADOW_ROOT
#: A durable record older than this cannot support a quarter-hour decision.
MAX_WRITE_AGE_SECONDS = 120.0


def running_collector() -> dict | None:
    """The single collector writer, from the process table, or None."""
    try:
        completed = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match "
                "'(?i)-m\\s+b26engine\\s+collect(\\s|$)' } | "
                "Select-Object ProcessId,CreationDate,CommandLine | ConvertTo-Json -Depth 3",
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    text = completed.stdout.strip()
    if not text:
        return None
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return None
    if isinstance(payload, list):
        return {"count": len(payload), "processes": payload}
    return {"count": 1, "processes": [payload]}


def head_commit() -> str | None:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, timeout=20
        )
    except (OSError, subprocess.SubprocessError):
        return None
    value = completed.stdout.strip()
    return value if re.fullmatch(r"[0-9a-f]{40}", value) else None


def collector_status(root: Path) -> dict:
    quality_path = root / "quality-current.json"
    quality = (
        json.loads(quality_path.read_text(encoding="utf-8"))
        if quality_path.is_file()
        else {}
    )
    counters = quality.get("counters", {})
    clock = prospective.read_jsonl(root / "clock.jsonl")
    segments = segment_paths(root)
    partials = sorted((root / "segments").glob("*.partial"))
    newest = max([path.stat().st_mtime for path in segments + partials], default=0.0)
    manifest = prospective.read_jsonl(root / "manifest.jsonl")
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
        "clock_local_minus_server_ms": (clock[-1]["local_minus_server_ms"] if clock else None),
        "closed_segments": len(segments),
        "hashed_segments": len([row for row in manifest if row.get("sha256")]),
        "open_partials": len(partials),
        "seconds_since_last_write": (time.time() - newest) if newest else None,
        "public_only": quality.get("public_only"),
        "credentials_used": quality.get("credentials_used"),
        "order_transmission": quality.get("order_transmission"),
    }


def trade_feed_state(collector: dict, rows_by_stream: dict) -> dict:
    """Is the trade feed actually flowing right now?

    Segment sampling alone lies in both directions: a closed segment written
    before the collector was repaired shows no trades even while the live process
    persists thousands, and a fresh partial can still be buffering. The
    collector's own counter is the authoritative signal; the sampled rows only
    corroborate it.
    """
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
        "state": "FLOWING" if flowing else ("SAMPLE_ONLY" if sampled else "ABSENT"),
    }


def next_automatic_action(sample: dict, gate: dict, collector: dict) -> str:
    if collector.get("seconds_since_last_write") is None:
        return "start the collector: scripts/collector_start.ps1"
    if collector["seconds_since_last_write"] > MAX_WRITE_AGE_SECONDS:
        return "restart the collector: scripts/collector_stop.ps1 then collector_start.ps1"
    if not sample.get("complete"):
        remaining_events = max(
            0, int(sample["valid_events_required"]) - int(sample["valid_events"])
        )
        remaining_hours = max(
            0.0, float(sample["operational_hours_required"]) - float(sample["operational_hours"])
        )
        return (
            f"keep collecting: {remaining_events} valid events and "
            f"{remaining_hours:.1f} operational hours remaining, then "
            "python -m b27flow decide"
        )
    if gate.get("verdict") == "B27_2_ECONOMIC_NO_PASS":
        return "declare B27_2_ECONOMIC_NO_PASS and stop this mechanism"
    if gate.get("verdict") == "CANDIDATE_ELIGIBLE_FOR_DEMO":
        return (
            f"candidate {gate.get('selected_candidate')} cleared the frozen gates: "
            "human authorization required for Demo credentials"
        )
    return "python -m b27flow decide"


def build_status(args) -> dict:
    root = Path(args.root)
    contracts = build_contracts()
    collector = collector_status(root)
    process = running_collector()
    segments = segment_paths(root)
    sample_paths = segments[-1:] + sorted((root / "segments").glob("*.partial"))[-1:]
    audit = audit_segments(sample_paths, rows_per_segment=args.rows_per_segment)
    coverage = capability_matrix(audit, read_operational_logs(root))
    runner = prospective.ShadowRunner(collector_root=root, shadow_root=Path(args.shadow))
    sample = prospective.sample_progress(runner)
    metrics = prospective.candidate_metrics(runner)
    gate = prospective.promotion_decision(runner)
    heartbeat = (
        json.loads(runner.heartbeat_path.read_text(encoding="utf-8"))
        if runner.heartbeat_path.is_file()
        else None
    )
    shadow_alive = (
        heartbeat is not None
        and (
            datetime.now(timezone.utc)
            - datetime.fromisoformat(heartbeat["recorded_utc"])
        ).total_seconds()
        < 1_200
    )
    rows_by_stream = {key: value["rows"] for key, value in audit["streams"].items()}
    trade_feed = trade_feed_state(collector, rows_by_stream)
    missing = [
        stream
        for stream in coverage["missing_required_streams"]
        if not (stream == "aggTrade" and trade_feed["state"] == "FLOWING")
    ]
    gate_state = "PASS" if not missing else "FAIL"
    return {
        "schema": "b27-2-operator-status-v1",
        "recorded_utc": datetime.now(timezone.utc).isoformat(),
        "head_commit": head_commit(),
        "trade_feed": trade_feed,
        "preregistration_sha256": contracts.preregistration_sha256,
        "frozen_candidates_sha256": runner.frozen["_sha256"],
        "collector": collector,
        "collector_processes": (process or {}).get("count", 0),
        "required_streams": sorted(REQUIRED_STREAMS),
        "coverage_gate": gate_state,
        "coverage_gate_from_segment_sample": coverage["coverage_gate"],
        "missing_required_streams": missing,
        "rows_by_stream_in_sample": rows_by_stream,
        "sample": sample,
        "candidates": metrics,
        "shadow": {
            "root": str(runner.shadow_root),
            "alive": shadow_alive,
            "heartbeat": heartbeat,
            "state": "RUNNING" if shadow_alive else "NOT_RUNNING",
        },
        "demo": {
            "state": "BLOCKED",
            "reason": "no candidate promoted; Demo also requires credential handling outside this agent",
        },
        "gate_verdict": gate["verdict"],
        "selected_candidate": gate["selected_candidate"],
        "next_automatic_action": next_automatic_action(sample, gate, collector),
    }


def print_status(payload: dict) -> None:
    collector = payload["collector"]
    sample = payload["sample"]
    print(f"head commit        : {payload['head_commit']}")
    print(f"collector build    : {collector['collector_commit']}")
    print(f"collector writers  : {payload['collector_processes']}")
    print(
        f"uptime hours       : "
        f"{collector['uptime_hours']:.2f}" if collector["uptime_hours"] else "uptime hours       : n/a"
    )
    print(f"last write age s   : {collector['seconds_since_last_write']}")
    print(f"messages           : {collector['messages']}")
    print(f"agg trades         : {collector['agg_trades']} (gaps {collector['agg_trade_gaps']})")
    print(f"depth gaps         : {collector['depth_gaps']}  disconnects {collector['disconnects']}")
    print(f"clock offset ms    : {collector['clock_local_minus_server_ms']}")
    print(f"segments           : {collector['closed_segments']} closed, {collector['hashed_segments']} hashed")
    print(f"coverage gate      : {payload['coverage_gate']}  missing {payload['missing_required_streams'] or 'none'}")
    print(
        f"trade feed         : {payload['trade_feed']['state']} "
        f"(counter {payload['trade_feed']['counter']}, sampled {payload['trade_feed']['sampled_rows']})"
    )
    print(f"rows by stream     : {payload['rows_by_stream_in_sample']}")
    print(
        f"sample             : {sample['valid_events']}/{sample['valid_events_required']} valid events, "
        f"{sample['operational_hours']:.2f}/{sample['operational_hours_required']} h, "
        f"complete={sample['complete']}"
    )
    print(f"settled outcomes   : {sample['settled_round_trips']}")
    for candidate_id, metrics in payload["candidates"].items():
        if not metrics.get("trades"):
            print(f"  {candidate_id:3}              : no closed trades yet")
            continue
        print(
            f"  {candidate_id:3}              : trades={metrics['trades']} "
            f"net={metrics['net_usdt']:.4f} PF={metrics['profit_factor']:.3f} "
            f"maxDD={metrics['max_drawdown_usdt']:.4f}"
        )
    print(f"shadow             : {payload['shadow']['state']}")
    print(f"demo               : {payload['demo']['state']} ({payload['demo']['reason']})")
    print(f"gate verdict       : {payload['gate_verdict']}")
    print(f"next action        : {payload['next_automatic_action']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="b27flow")
    parser.add_argument("command", choices=("status", "shadow", "backfill", "decide"))
    parser.add_argument("--root", default=str(DEFAULT_COLLECTOR_ROOT))
    parser.add_argument("--shadow", default=str(DEFAULT_SHADOW_ROOT))
    parser.add_argument("--rows-per-segment", type=int, default=20_000)
    parser.add_argument("--lookback-hours", type=int, default=8)
    parser.add_argument("--max-boundaries", type=int)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if args.command == "status":
        payload = build_status(args)
        if args.json:
            print(json.dumps(payload, indent=2, sort_keys=True, default=float))
        else:
            print_status(payload)
        return 0 if payload["coverage_gate"] == "PASS" else 2

    runner = prospective.ShadowRunner(
        collector_root=Path(args.root), shadow_root=Path(args.shadow)
    )
    if args.command == "backfill":
        processed = runner.backfill(lookback_hours=args.lookback_hours)
        print(json.dumps({"boundaries_processed": processed}, indent=2))
        return 0
    if args.command == "decide":
        payload = prospective.promotion_decision(runner)
        target = runner.shadow_root / "b27-2-decision-gate.json"
        target.write_text(
            json.dumps(payload, indent=2, sort_keys=True, default=float) + "\n",
            encoding="utf-8",
        )
        print(json.dumps(payload, indent=2, sort_keys=True, default=float))
        return 0
    print(
        json.dumps(
            {
                "shadow": "starting",
                "frozen_sha256": runner.frozen["_sha256"],
                "collector_root": str(runner.collector_root),
                "shadow_root": str(runner.shadow_root),
            }
        ),
        flush=True,
    )
    runner.backfill(lookback_hours=args.lookback_hours)
    runner.serve(max_boundaries=args.max_boundaries)
    return 0


if __name__ == "__main__":
    sys.exit(main())
