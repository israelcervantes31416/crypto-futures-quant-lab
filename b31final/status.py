"""Operator truth for B31.  Reads only B31 state; never touches B27.2R or sealed splits."""
from __future__ import annotations

import datetime as dt
import json

from .contracts import TERMINAL_STATES, contract_hash, load_contract, source_hash
from .paths import data_root, research_root, shadow_root


def status() -> dict:
    contract = load_contract()
    result_path = research_root() / "final_result.json"
    frozen_path = research_root() / "frozen_candidate.json"
    payload = {
        "schema": "b31-operator-status-v1",
        "mission": "B31",
        "generated_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "contract_sha256": contract_hash(),
        "source_sha256": source_hash(),
        "data_root": str(data_root()),
        "process_name": "b31final",
        "b27_state_shared": False,
        "sealed_splits_opened": [],
        "screening_panel_access": "READ_ONLY",
        "result_present": result_path.is_file(),
        "frozen_candidate_present": frozen_path.is_file(),
        "shadow_root_exists": shadow_root().is_dir(),
    }
    if not result_path.is_file():
        payload.update(final_state=None,
                       next_action="run: python -m b31final experiment")
        return payload
    result = json.loads(result_path.read_text(encoding="utf-8"))
    state = result.get("final_state")
    if state not in TERMINAL_STATES:
        raise RuntimeError(f"recorded final state is not authorised: {state}")
    confirmation = result["confirmation"]
    stress = result.get("confirmation_stress") or {}
    freeze = result.get("freeze") or {}
    payload.update(
        result_sha256=result.get("result_sha256"),
        freeze_sha256=freeze.get("freeze_sha256"),
        thesis=result["thesis"]["name"],
        screening_dataset_id=result["data"]["screening"]["dataset_id"],
        minute_dataset_id=result["data"]["minute_panel"]["dataset_id"],
        minute_rows=result["data"]["minute_panel"]["minutes"],
        development_block=result["chronology"]["development"],
        selection_block=result["chronology"]["selection"],
        confirmation_block=result["chronology"]["confirmation"],
        selected_candidate=result["selected_candidate"],
        candidates_considered=len(result["candidate_set"]),
        cost_model=result["cost_model"],
        closed_trades=confirmation["closed_trades"],
        trading_days=confirmation.get("trading_days"),
        gross_pnl=confirmation["gross_pnl"],
        net_pnl=confirmation["net_pnl"],
        adverse_net_pnl=confirmation["adverse_net_pnl"],
        profit_factor=confirmation["profit_factor"],
        maximum_drawdown=confirmation["maximum_drawdown"],
        expected_shortfall_usdt=confirmation.get("expected_shortfall_usdt"),
        risk_of_ruin=(confirmation.get("risk_of_ruin") or {}).get(
            "probability_below_floor"
        ),
        mean_cost_bps=confirmation.get("mean_cost_bps"),
        gross_expectancy_bps=confirmation.get("gross_expectancy_bps"),
        net_expectancy_bps=confirmation.get("net_expectancy_bps"),
        mean_mae_bps=confirmation.get("mean_mae_bps"),
        failing_acceptance_floors=[
            key for key, value in confirmation["acceptance_checks"].items() if not value
        ],
        survives_every_leave_one_out=stress.get("survives_every_leave_one_out"),
        accepted=result["accepted"],
        final_state=state,
        shadow_state=(
            "NOT_STARTED_CONFIRMATION_FAILED"
            if not result["accepted"]
            else "AWAITING_START"
        ),
        demo_eligibility="BLOCKED",
        demo_reason=(
            "the frozen candidate did not clear the predeclared floors on untouched "
            "confirmation; Demo additionally requires explicit human authorisation"
        ),
        orders_transmitted=False,
        mainnet_authenticated=False,
        real_money=False,
        credentials_used=False,
        next_action=(
            "no action: confirmation is spent and the frozen candidate failed. The "
            "reversion direction is closed at these horizons and costs; any further work "
            "needs a mechanism whose gross edge exceeds cost by more than a few basis "
            "points, and a confirmation block that has never been read."
        ),
    )
    return payload


def render(payload: dict) -> str:
    line = lambda label, value: f"{label:26s}: {value}"
    rows = [
        line("contract", payload["contract_sha256"][:16]),
        line("source", payload["source_sha256"][:16]),
        line("data root", payload["data_root"]),
        line("B27.2R state shared", payload["b27_state_shared"]),
        line("screening access", payload["screening_panel_access"]),
        line("sealed splits opened", payload["sealed_splits_opened"] or "none"),
    ]
    if not payload.get("result_present"):
        rows += [line("result", "absent"), line("next action", payload["next_action"])]
        return "\n".join(rows)
    fmt = lambda v, s="+.3f": ("n/a" if v is None else format(v, s))
    rows += [
        line("thesis", payload["thesis"]),
        line("screening dataset", payload["screening_dataset_id"]),
        line("minute dataset", f"{payload['minute_dataset_id']} "
                               f"({payload['minute_rows']} rows)"),
        line("development", f"{payload['development_block']['first'][:10]} .. "
                            f"{payload['development_block']['last'][:10]}"),
        line("selection", f"{payload['selection_block']['first'][:10]} .. "
                          f"{payload['selection_block']['last'][:10]}"),
        line("confirmation", f"{payload['confirmation_block']['first'][:10]} .. "
                             f"{payload['confirmation_block']['last'][:10]}"),
        line("candidates considered", payload["candidates_considered"]),
        line("selected candidate", payload["selected_candidate"]),
        line("freeze", (payload.get("freeze_sha256") or "")[:16]),
        line("closed trades", f"{payload['closed_trades']} "
                              f"over {payload.get('trading_days')} days"),
        line("gross PnL", f"{fmt(payload['gross_pnl'])} USDT"),
        line("net PnL", f"{fmt(payload['net_pnl'])} USDT"),
        line("adverse-cost net PnL", f"{fmt(payload['adverse_net_pnl'])} USDT"),
        line("profit factor", fmt(payload["profit_factor"], ".3f")),
        line("gross vs cost per trade", f"{fmt(payload['gross_expectancy_bps'], '+.2f')} bps "
                                        f"vs {fmt(payload['mean_cost_bps'], '.2f')} bps"),
        line("mean adverse excursion", f"{fmt(payload['mean_mae_bps'], '+.1f')} bps"),
        line("maximum drawdown", f"{fmt(payload['maximum_drawdown'], '.3f')} USDT"),
        line("risk of ruin", fmt(payload["risk_of_ruin"], ".4f")),
        line("failing floors", ", ".join(payload["failing_acceptance_floors"]) or "(none)"),
        line("accepted", payload["accepted"]),
        line("shadow", payload["shadow_state"]),
        line("Demo", f"{payload['demo_eligibility']} ({payload['demo_reason']})"),
        line("orders transmitted", payload["orders_transmitted"]),
        line("real money", payload["real_money"]),
        line("FINAL STATE", payload["final_state"]),
        line("next action", payload["next_action"]),
    ]
    return "\n".join(rows)
