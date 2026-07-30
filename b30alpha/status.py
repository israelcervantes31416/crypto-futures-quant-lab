"""Operator truth for B30.  Reads only B30 state; never touches B27.2R or B29."""
from __future__ import annotations

import datetime as dt
import json
import os

from .contracts import FINAL_STATES, contract_hash, load_contract, source_hash
from .paths import data_root, research_root, shadow_root


def status() -> dict:
    contract = load_contract()
    result_path = research_root() / "historical_result.json"
    payload = {
        "schema": "b30-operator-status-v1",
        "mission": "B30",
        "generated_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "contract_sha256": contract_hash(),
        "source_sha256": source_hash(),
        "data_root": str(data_root()),
        "b27_authoritative_state_shared": False,
        "b29_access": "READ_ONLY",
        "process_name": "b30alpha",
        "historical_result_present": result_path.is_file(),
    }
    if not result_path.is_file():
        payload.update(
            final_state=None,
            next_action="run: python -m b30alpha experiment",
        )
        return payload
    result = json.loads(result_path.read_text(encoding="utf-8"))
    final = result.get("final_evaluation") or {}
    gate = (result.get("gate_population") or {}).get(
        result.get("selected_stage") or "selected_candidate_evaluation", {}
    )
    horizon = result.get("horizon_stability") or {}
    primary = result["dataset"]["primary_horizon"]
    state = result.get("final_state")
    if state not in FINAL_STATES:
        raise RuntimeError(f"recorded final state is not authorised: {state}")
    payload.update(
        result_sha256=result.get("result_sha256"),
        dataset_id=result["dataset"]["dataset_id"],
        dataset_file_sha256=result["dataset"]["dataset_file_sha256"],
        primary_horizon=primary,
        decision_points=result["dataset"]["decision_points"],
        design_selection_months=result["chronology"]["design_selection_months"],
        evaluation_months=result["chronology"]["evaluation_months"],
        designs_trialled_on_selection_months=(
            result["component_selection"]["designs_trialled_on_selection_months"]
        ),
        kept_components=result["component_selection"]["kept_components"],
        killed_components=result["component_selection"]["killed_components"],
        closed_trades=final.get("closed_trades"),
        gross_pnl=final.get("gross_pnl"),
        net_pnl=final.get("net_pnl"),
        adverse_cost_net_pnl=final.get("adverse_cost_net_pnl"),
        profit_factor=final.get("profit_factor"),
        maximum_drawdown=final.get("maximum_drawdown"),
        expected_shortfall_usdt=(
            (final.get("risk_of_ruin") or {}).get("p95_maximum_drawdown")
        ),
        risk_of_ruin=(final.get("risk_of_ruin") or {}).get("probability_below_floor"),
        failing_acceptance_floors=[
            key for key, value in (final.get("acceptance_checks") or {}).items()
            if not value
        ],
        gate_gross_expectancy_bps=gate.get("gross_expectancy_bps"),
        gate_gross_t_day_clustered=gate.get("gross_t_day_clustered"),
        gate_gross_p05_bps=gate.get("gross_p05_bps"),
        round_trip_cost_bps=contract["economics"]["round_trip_cost_bps_baseline"],
        horizon_stability={
            label: {
                "gross_expectancy_bps": row.get("gross_expectancy_bps"),
                "gross_t_day_clustered": row.get("gross_t_day_clustered"),
            }
            for label, row in horizon.items()
        },
        selected_stage=result.get("selected_stage"),
        final_state=state,
        frozen_candidate_present=(research_root() / "frozen_candidate.json").is_file(),
        shadow_state=(
            "NOT_STARTED_ECONOMIC_NO_PASS"
            if state == "B30_ECONOMIC_NO_PASS"
            else "AWAITING_FREEZE"
        ),
        demo_eligibility="BLOCKED",
        demo_reason=(
            "no candidate cleared the predeclared economic floors on the evaluation "
            "months; Demo additionally requires explicit human authorisation"
        ),
        orders_transmitted=False,
        mainnet_authenticated=False,
        real_money=False,
        credentials_used=False,
        next_action=result.get("next_action")
        or (
            "no action: B30 returned an economic NO_PASS. Any further work on this "
            "mechanism needs a materially larger independent sample, not more tuning."
        ),
    )
    payload["shadow_root_exists"] = shadow_root().is_dir()
    return payload


def render(payload: dict) -> str:
    def line(label: str, value) -> str:
        return f"{label:24s}: {value}"

    rows = [
        line("contract", payload["contract_sha256"][:16]),
        line("source", payload["source_sha256"][:16]),
        line("data root", payload["data_root"]),
        line("B27.2R state shared", payload["b27_authoritative_state_shared"]),
        line("B29 access", payload["b29_access"]),
    ]
    if not payload.get("historical_result_present"):
        rows.append(line("historical result", "absent"))
        rows.append(line("next action", payload["next_action"]))
        return "\n".join(rows)
    rows += [
        line("dataset", f"{payload['dataset_id']} ({payload['decision_points']} decisions)"),
        line("primary horizon", payload["primary_horizon"]),
        line("selection months", ",".join(payload["design_selection_months"])),
        line("evaluation months", ",".join(payload["evaluation_months"])),
        line("designs trialled", payload["designs_trialled_on_selection_months"]),
        line("kept components", ", ".join(payload["kept_components"]) or "(none)"),
        line("killed components", ", ".join(payload["killed_components"]) or "(none)"),
        line("closed trades", payload["closed_trades"]),
        line("gross PnL", f"{payload['gross_pnl']:+.3f} USDT"),
        line("net PnL", f"{payload['net_pnl']:+.3f} USDT"),
        line("adverse-cost net PnL", f"{payload['adverse_cost_net_pnl']:+.3f} USDT"),
        line("profit factor", payload["profit_factor"]),
        line("maximum drawdown", f"{payload['maximum_drawdown']:.3f} USDT"),
        line("risk of ruin", payload["risk_of_ruin"]),
        line(
            "gate gross expectancy",
            f"{payload['gate_gross_expectancy_bps']:+.2f} bps "
            f"(t={payload['gate_gross_t_day_clustered']:.2f}, "
            f"p05={payload['gate_gross_p05_bps']:+.2f}) "
            f"vs {payload['round_trip_cost_bps']} bps cost",
        ),
        line("failing floors", ", ".join(payload["failing_acceptance_floors"]) or "(none)"),
        line("selected stage", payload["selected_stage"]),
        line("frozen candidate", payload["frozen_candidate_present"]),
        line("shadow", payload["shadow_state"]),
        line("Demo", f"{payload['demo_eligibility']} ({payload['demo_reason']})"),
        line("orders transmitted", payload["orders_transmitted"]),
        line("mainnet authenticated", payload["mainnet_authenticated"]),
        line("real money", payload["real_money"]),
        line("FINAL STATE", payload["final_state"]),
        line("next action", payload["next_action"]),
    ]
    return "\n".join(rows)
