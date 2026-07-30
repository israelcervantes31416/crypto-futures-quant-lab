"""Operationally concise B29 status."""
from __future__ import annotations

import json

from .paths import research_root, shadow_root


def status() -> dict:
    result_path = research_root() / "historical_result.json"
    if not result_path.is_file():
        return {
            "mission": "B29",
            "state": "RESEARCH_NOT_COMPLETE",
            "process_state": "NOT_STARTED",
            "next_action": "finish event-level historical development",
        }
    result = json.loads(result_path.read_text(encoding="utf-8"))
    selected = result.get("selected_stage")
    row = next(
        (
            item
            for item in result["economic_comparison"]
            if item["stage"] == selected
        ),
        result["economic_comparison"][-1],
    )
    heartbeat = shadow_root() / "heartbeat.json"
    shadow = (
        json.loads(heartbeat.read_text(encoding="utf-8"))
        if heartbeat.is_file()
        else None
    )
    return {
        "mission": "B29",
        "state": result["final_status"],
        "model_freeze_hash": result.get("candidate_hash"),
        "process_state": (
            shadow.get("process_state") if shadow else "NOT_STARTED"
        ),
        "last_event": shadow.get("last_event") if shadow else None,
        "latent_state": shadow.get("latent_state") if shadow else None,
        "break_probability": (
            shadow.get("break_probability") if shadow else None
        ),
        "decision": shadow.get("decision") if shadow else "FLAT",
        "closed_trades": row["closed_trades"],
        "gross_pnl": row["gross_pnl"],
        "net_pnl": row["net_pnl"],
        "adverse_cost_net_pnl": row["adverse_cost_net_pnl"],
        "profit_factor": row["profit_factor"],
        "maximum_drawdown": row["maximum_drawdown"],
        "data_health": (
            shadow.get("data_health") if shadow else "HISTORICAL_ONLY"
        ),
        "demo": "BLOCKED",
        "next_action": (
            "freeze and start independent B29 shadow"
            if result.get("selected_stage")
            else "mechanism rejected economically; do not start shadow"
        ),
    }
