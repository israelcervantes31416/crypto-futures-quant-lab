"""Deterministic candidate freeze.  Fail-closed: nothing is frozen without acceptance.

The freeze exists so that a candidate which *does* clear the predeclared floors can be
pinned exactly — sources, measures, specification, estimation, uncertainty, generator,
barriers, policy, size, stopping, universe, costs and hashes — before any shadow reads it.
It refuses to run otherwise, so a NO_PASS can never leak into a shadow by accident.
"""
from __future__ import annotations

import datetime as dt
import json

from .contracts import canonical_bytes, contract_hash, load_contract, sha256_bytes, source_hash
from .experiment import atomic_json
from .measures import realised_measure_definitions
from .paths import research_root


class FreezeRefused(RuntimeError):
    """The evidence does not record an accepted candidate."""


def freeze_candidate() -> dict:
    contract = load_contract()
    path = research_root() / "historical_result.json"
    if not path.is_file():
        raise FreezeRefused("no historical result: run python -m b30alpha experiment")
    result = json.loads(path.read_text(encoding="utf-8"))
    selected = result.get("selected_stage")
    final = result.get("final_evaluation") or {}
    if not selected or not final.get("eligible_for_shadow"):
        failing = [
            key for key, value in (final.get("acceptance_checks") or {}).items()
            if not value
        ]
        raise FreezeRefused(
            "refusing to freeze: the evaluation months did not clear "
            f"{len(failing)} predeclared floor(s): {', '.join(failing)}. "
            f"Recorded final state is {result.get('final_state')}."
        )
    frozen = {
        "schema": "b30-frozen-candidate-v1",
        "mission": "B30",
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "contract_sha256": contract_hash(),
        "source_sha256": source_hash(),
        "upstream_result_sha256": result["result_sha256"],
        "source_identities": result["dataset"],
        "realised_measures": realised_measure_definitions(),
        "specification": {
            "scale_model": contract["scale_model"],
            "drift_model": contract["drift_model"],
            "path_law": contract["path_law"],
            "uncertainty": contract["uncertainty"],
            "barriers": contract["barriers"],
            "control": contract["control"],
        },
        "design": result["kept_design"],
        "universe": result["dataset"]["symbols"],
        "horizon": contract["horizon"],
        "costs": contract["economics"],
        "economics_at_freeze": {
            key: final.get(key)
            for key in (
                "closed_trades", "gross_pnl", "net_pnl", "adverse_cost_net_pnl",
                "profit_factor", "maximum_drawdown", "certainty_equivalent_usdt",
            )
        },
        "orders_transmitted": False,
        "mainnet_authenticated": False,
        "real_money": False,
        "credentials_used": False,
    }
    frozen["freeze_sha256"] = sha256_bytes(canonical_bytes(frozen))
    atomic_json(research_root() / "frozen_candidate.json", frozen)
    return frozen
