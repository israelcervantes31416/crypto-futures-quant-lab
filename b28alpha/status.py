"""Compact B28 operator status without touching B27.2R."""
from __future__ import annotations

import json
from pathlib import Path

from .contracts import B28_RESEARCH_ROOT, B28_SHADOW_ROOT

RESULT_PATH = B28_RESEARCH_ROOT / "historical_result.json"


def status_payload(*, result_path: Path = RESULT_PATH) -> dict:
    if not result_path.is_file():
        return {
            "mission": "B28",
            "state": "B28_BLOCKED",
            "active_family": None,
            "candidate_hash": None,
            "process_state": "NOT_STARTED",
            "data_health": "NO_HISTORICAL_RESULT",
            "demo_eligibility": "BLOCKED",
            "next_action": "run: python -m b28alpha discover",
        }
    result = json.loads(result_path.read_text(encoding="utf-8"))
    comparison = result["economic_comparison"]
    selected = result.get("selected_family")
    selected_row = next(
        (row for row in comparison if row["family"] == selected), None
    )
    if selected_row is None:
        process_state = "NOT_STARTED_ECONOMIC_NO_PASS"
        demo = "BLOCKED_ECONOMIC_NO_PASS"
        next_action = (
            "Do not start shadow or Demo; a new economic mechanism requires "
            "a separate USER-authorized mission."
        )
    else:
        # A selected candidate is not sufficient by itself: the shadow module
        # must create its own durable state before RUNNING can be reported.
        process_state = (
            "SHADOW_STATE_PRESENT"
            if B28_SHADOW_ROOT.is_dir()
            else "CANDIDATE_FROZEN_SHADOW_NOT_STARTED"
        )
        demo = "BLOCKED_PENDING_INDEPENDENT_SHADOW"
        next_action = "start and supervise the isolated B28 public-data shadow"
    return {
        "mission": "B28",
        "state": result["final_status"],
        "active_family": selected,
        "candidate_hash": result.get("historical_candidate_hash"),
        "process_state": process_state,
        "latest_event": None,
        "families": {
            row["family"]: {
                "decisions": {
                    "LONG": row["long_count"],
                    "SHORT": row["short_count"],
                    "FLAT": row["flat_count"],
                },
                "closed_outcomes": row["closed_trades"],
                "gross_pnl": row["gross_pnl"],
                "net_pnl": row["net_pnl"],
                "adverse_cost_net_pnl": row[
                    "adverse_cost_net_pnl"
                ],
                "profit_factor": row["profit_factor"],
                "maximum_drawdown": row["maximum_drawdown"],
                "eligible_for_shadow": row["eligible_for_shadow"],
            }
            for row in comparison
        },
        "uncertainty": (
            selected_row["model_diagnostics"]
            if selected_row is not None
            else "NO_ACTIVE_CANDIDATE"
        ),
        "data_health": {
            "state": "PASS_HASH_VERIFIED_DEVELOPMENT",
            "dataset_id": result["dataset"]["dataset_id"],
            "split": result["dataset"]["split"],
            "sealed_splits_opened": result["sealed_splits_opened"],
            "b27_prospective_outcomes_used": result[
                "b27_prospective_outcomes_used"
            ],
        },
        "demo_eligibility": demo,
        "next_action": next_action,
    }


def render_status(payload: dict) -> str:
    lines = [
        f"state             : {payload['state']}",
        f"active family     : {payload.get('active_family') or 'NONE'}",
        f"candidate hash    : {payload.get('candidate_hash') or 'NONE'}",
        f"process state     : {payload['process_state']}",
    ]
    for family, row in payload.get("families", {}).items():
        lines.append(
            f"{family}                  : trades={row['closed_outcomes']} "
            f"gross={row['gross_pnl']:.4f} net={row['net_pnl']:.4f} "
            f"adverse={row['adverse_cost_net_pnl']:.4f} "
            f"PF={row['profit_factor']:.4f} "
            f"DD={row['maximum_drawdown']:.4f}"
        )
    data_health = payload.get("data_health")
    if isinstance(data_health, dict):
        data_health = data_health["state"]
    lines.extend(
        [
            f"uncertainty       : {('NO_ACTIVE_CANDIDATE' if payload.get('active_family') is None else 'MODEL_RECORDED')}",
            f"data health       : {data_health}",
            f"Demo              : {payload['demo_eligibility']}",
            f"next action       : {payload['next_action']}",
        ]
    )
    return "\n".join(lines)
