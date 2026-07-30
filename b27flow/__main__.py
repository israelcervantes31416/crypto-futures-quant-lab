"""Compact operator surface for B27.1.

    python -m b27flow status
    python -m b27flow status --root <collector root> --shadow <shadow root>

Read-only: it prints what the durable record says and exits non-zero when the
feed is not fit to trade on.  No network, no credentials, no orders.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from .contracts import REQUIRED_STREAMS, build_contracts
from .coverage import capability_matrix, coverage_gate, read_operational_logs
from .reader import segment_paths
from .shadow import ACCOUNTING_NAME, JOURNAL_NAME, LEDGER_NAME, _read_jsonl

DEFAULT_COLLECTOR_ROOT = Path.home().joinpath("TradingData", "crypto-futures-quant-lab-data", "track_b", "b26_shadow")
#: A feed older than this cannot support a quarter-hour decision.
MAX_TRADE_AGE_SECONDS = 120.0


def collector_status(root: Path) -> dict:
    quality_path = root / "quality-current.json"
    quality = (
        json.loads(quality_path.read_text(encoding="utf-8"))
        if quality_path.is_file()
        else {}
    )
    counters = quality.get("counters", {})
    clock_path = root / "clock.jsonl"
    clock = _read_jsonl(clock_path)[-1] if clock_path.is_file() else None
    segments = segment_paths(root)
    partials = sorted((root / "segments").glob("*.partial"))
    newest = max(
        [path.stat().st_mtime for path in segments + partials], default=0.0
    )
    return {
        "root": str(root),
        "public_only": quality.get("public_only"),
        "credentials_used": quality.get("credentials_used"),
        "order_transmission": quality.get("order_transmission"),
        "symbols": quality.get("symbols"),
        "messages": counters.get("messages"),
        "agg_trades": counters.get("agg_trades"),
        "agg_trade_gaps": counters.get("agg_trade_gaps"),
        "depth_gaps": counters.get("depth_gaps"),
        "disconnects": counters.get("disconnects"),
        "rest_errors": counters.get("rest_errors"),
        "agg_trade_last_id": quality.get("agg_trade_last_id"),
        "clock_local_minus_server_ms": (clock or {}).get("local_minus_server_ms"),
        "closed_segments": len(segments),
        "open_partials": len(partials),
        "seconds_since_last_write": (time.time() - newest) if newest else None,
        "quality_recorded_utc": quality.get("recorded_utc"),
    }


def shadow_status(root: Path) -> dict:
    journal = _read_jsonl(root / JOURNAL_NAME)
    ledger = _read_jsonl(root / LEDGER_NAME)
    accounting_path = root / ACCOUNTING_NAME
    settled = [row for row in ledger if row.get("state") == "SETTLED"]
    actions: dict[str, int] = {}
    reasons: dict[str, int] = {}
    for row in journal:
        actions[str(row.get("action"))] = actions.get(str(row.get("action")), 0) + 1
        reason = row.get("abstention_reason")
        if reason:
            reasons[str(reason)] = reasons.get(str(reason), 0) + 1
    return {
        "root": str(root),
        "decisions": len(journal),
        "actions": actions,
        "top_abstentions": dict(sorted(reasons.items(), key=lambda item: -item[1])[:5]),
        "settled_round_trips": len(settled),
        "gross_usdt": sum(float(row.get("gross_usdt", 0.0)) for row in settled),
        "net_usdt": sum(float(row.get("net_usdt", 0.0)) for row in settled),
        "orders_transmitted": sum(int(row.get("orders_transmitted", 0)) for row in ledger),
        "accounting": (
            json.loads(accounting_path.read_text(encoding="utf-8"))
            if accounting_path.is_file()
            else None
        ),
    }


def verdict(collector: dict, coverage: dict) -> tuple[str, list[str]]:
    problems: list[str] = []
    passed, missing = coverage_gate(coverage)
    if not passed:
        problems.append(f"required streams absent from the durable record: {missing}")
    age = collector.get("seconds_since_last_write")
    if age is None or age > MAX_TRADE_AGE_SECONDS:
        problems.append(f"stale durable record: {age} s since the last write")
    if not collector.get("agg_trades"):
        problems.append("no aggregate trades counted by the running collector")
    if collector.get("credentials_used") or collector.get("order_transmission"):
        problems.append("collector reports a non-public surface")
    return ("READY_FOR_DECISIONS" if not problems else "NOT_FIT_TO_TRADE", problems)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="b27flow")
    parser.add_argument("command", choices=("status",))
    parser.add_argument("--root", default=str(DEFAULT_COLLECTOR_ROOT))
    parser.add_argument("--shadow")
    parser.add_argument("--rows-per-segment", type=int, default=20_000)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    root = Path(args.root)
    contracts = build_contracts()
    collector = collector_status(root)
    from .coverage import audit_segments

    segments = segment_paths(root)
    sample = segments[-2:] + sorted((root / "segments").glob("*.partial"))[-1:]
    audit = audit_segments(sample, rows_per_segment=args.rows_per_segment)
    coverage = capability_matrix(audit, read_operational_logs(root))
    state, problems = verdict(collector, coverage)
    payload = {
        "schema": "b27-1-operator-status-v1",
        "preregistration_sha256": contracts.preregistration_sha256,
        "required_streams": sorted(REQUIRED_STREAMS),
        "collector": collector,
        "coverage_gate": coverage["coverage_gate"],
        "missing_required_streams": coverage["missing_required_streams"],
        "stream_rows_in_sample": {
            key: value["rows"] for key, value in audit["streams"].items()
        },
        "verdict": state,
        "problems": problems,
    }
    if args.shadow:
        payload["shadow"] = shadow_status(Path(args.shadow))

    if args.json:
        print(json.dumps(payload, indent=2, sort_keys=True, default=float))
    else:
        print(f"verdict            : {state}")
        print(f"coverage gate      : {coverage['coverage_gate']}")
        print(f"missing streams    : {coverage['missing_required_streams'] or 'none'}")
        print(f"symbols            : {collector['symbols']}")
        print(f"messages           : {collector['messages']}")
        print(f"agg trades         : {collector['agg_trades']} (gaps {collector['agg_trade_gaps']})")
        print(f"depth gaps         : {collector['depth_gaps']}  disconnects {collector['disconnects']}")
        print(f"clock offset ms    : {collector['clock_local_minus_server_ms']}")
        print(f"last write age s   : {collector['seconds_since_last_write']}")
        print(f"sample rows        : {payload['stream_rows_in_sample']}")
        if args.shadow:
            shadow = payload["shadow"]
            print(
                f"shadow             : decisions={shadow['decisions']} "
                f"settled={shadow['settled_round_trips']} net={shadow['net_usdt']:.4f} "
                f"orders={shadow['orders_transmitted']}"
            )
        for problem in problems:
            print(f"problem            : {problem}")
    return 0 if state == "READY_FOR_DECISIONS" else 2


if __name__ == "__main__":
    sys.exit(main())
