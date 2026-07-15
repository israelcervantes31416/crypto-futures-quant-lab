"""Versioned catalog of 60 synthetic G4 fixtures and independent oracle contracts."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .types import RESULT_CLASSIFICATION, logical_hash


@dataclass(frozen=True)
class FixtureDefinition:
    fixture_id: str
    title: str
    input: dict[str, Any]
    expected_output: dict[str, Any]
    oracle: dict[str, Any]
    expected_events: tuple[str, ...]
    expected_ledger: tuple[str, ...]
    expected_state: str
    expected_errors: tuple[str, ...]
    expected_warnings: tuple[str, ...]
    requirement_ids: tuple[str, ...]
    fixture_hash: str


_GOLDEN_CONTRACTS: dict[int, dict[str, Any]] = {
    1: {"input": {"actions": [["BUY", "1", "100"], ["SELL", "1", "110"]],
                  "fee_rate": "0"},
        "expected": {"realized_pnl": "10", "final_qty": "0", "final_wallet": "10010"},
        "formula": "1*(110-100)=10"},
    2: {"input": {"actions": [["SELL", "1", "100"], ["BUY", "1", "90"]],
                  "fee_rate": "0"},
        "expected": {"realized_pnl": "10", "final_qty": "0", "final_wallet": "10010"},
        "formula": "-1*(90-100)=10"},
    3: {"input": {"actions": [["BUY", "1", "100"], ["SELL", "2", "90"]],
                  "fee_rate": "0"},
        "expected": {"realized_pnl": "-10", "final_qty": "-1",
                     "average_entry": "90"},
        "formula": "1*(90-100)=-10; residual=-1@90"},
    4: {"input": {"actions": [["SELL", "1", "100"], ["BUY", "2", "110"]],
                  "fee_rate": "0"},
        "expected": {"realized_pnl": "-10", "final_qty": "1",
                     "average_entry": "110"},
        "formula": "-1*(110-100)=-10; residual=1@110"},
    5: {"input": {"actions": [["BUY", "2", "100"], ["SELL", "0.5", "110"]],
                  "fee_rate": "0"},
        "expected": {"realized_pnl": "5", "final_qty": "1.5",
                     "average_entry": "100"},
        "formula": "0.5*(110-100)=5; residual=1.5@100"},
    9: {"input": {"actions": [["BUY", "1", "100"], ["SELL", "1", "100"]],
                  "fee_rate": "0.001"},
        "expected": {"gross_pnl": "0", "fees": "0.2", "final_wallet": "9999.8"},
        "formula": "100*0.001+100*0.001=0.2"},
    11: {"input": {"actions": [["BUY", "1", "100"], ["SELL", "1", "100"]],
                   "fee_rate": "0.001", "funding_rate": "0.001", "funding_mark": "100"},
         "expected": {"gross_pnl": "0", "fees": "0.2", "funding": "-0.1",
                      "final_wallet": "9999.7"},
         "formula": "0-0.2-(1*100*0.001)=9999.7-10000"},
    12: {"input": {"signed_qty": "1", "mark": "100", "funding_rate": "0.001"},
         "expected": {"funding": "-0.1"},
         "formula": "-(1*100*0.001)=-0.1"},
    20: {"input": {"signed_qty": "1", "entry": "100", "isolated_margin": "50",
                   "maintenance_rate": "0.005", "maintenance_amount": "0", "equity": "0.4",
                   "maintenance_requirement": "0.5", "mark": "60"},
         "expected": {"breached": True, "action": "TOTAL_LIQUIDATION_INTENT",
                      "liquidation_price": "50.25125628140703517587939698"},
         "formula": "(100-50)/(1-0.005)"},
    21: {"input": {"signed_qty": "-1", "entry": "100", "isolated_margin": "50",
                   "maintenance_rate": "0.005", "maintenance_amount": "0", "equity": "0.4",
                   "maintenance_requirement": "0.5", "mark": "160"},
         "expected": {"breached": True, "action": "TOTAL_LIQUIDATION_INTENT",
                      "liquidation_price": "149.2537313432835820895522388"},
         "formula": "(50+100)/(1+0.005)"},
    24: {"input": {"side": "BUY", "raw_price": "100.01", "tick_size": "0.1"},
         "expected": {"rounded_price": "100.1"},
         "formula": "ceil(100.01/0.1)*0.1"},
    25: {"input": {"side": "SELL", "raw_price": "100.09", "tick_size": "0.1"},
         "expected": {"rounded_price": "100.0"},
         "formula": "floor(100.09/0.1)*0.1"},
}


def _make(number: int, title: str, scenario: str, requirements: str,
          state: str = "COMPLETED", error: str = "",
          events: str = "RECONCILIATION,RUN_COMPLETED",
          ledger: str = "initialization_adjustment") -> FixtureDefinition:
    fixture_id = f"G4-FX-{number:03d}"
    golden = _GOLDEN_CONTRACTS.get(number, {})
    expected_output = {
        "classification": RESULT_CLASSIFICATION,
        "scenario": scenario,
        "mechanical_only": True,
        **golden.get("expected", {}),
    }
    oracle = {
        "method": "independent_manual_contract_v1",
        "expected_scenario": scenario,
        "engine_generated": False,
        "expected_state": state,
        "expected_error": error or None,
        "manual_formula": golden.get("formula", "contract assertion/fault predicate"),
    }
    body = {
        "fixture_id": fixture_id, "title": title,
        "input": {"synthetic": True, "scenario": scenario, "seed": number,
                  "symbol": "BTCUSDT", "initial_wallet": "10000",
                  "logical_time": number * 1000, **golden.get("input", {})},
        "expected_output": expected_output, "oracle": oracle,
        "expected_events": tuple(item for item in events.split(",") if item),
        "expected_ledger": tuple(item for item in ledger.split(",") if item),
        "expected_state": state,
        "expected_errors": (error,) if error else (), "expected_warnings": (),
        "requirement_ids": tuple(requirements.split()),
    }
    return FixtureDefinition(**body, fixture_hash=logical_hash(body))


_CASES = (
    (1, "Long open hold close", "long_open_hold_close", "BT-003 BT-004 EQ-DOM-01", "COMPLETED", "", "DIRECTION_INTENT_SYNTHETIC,SIMULATED_ORDER,FILL,POSITION_UPDATED,RECONCILIATION,RUN_COMPLETED", "initialization_adjustment,realized_pnl,fee"),
    (2, "Short open hold close", "short_open_hold_close", "BT-003 BT-004 EQ-DOM-01", "COMPLETED", "", "DIRECTION_INTENT_SYNTHETIC,SIMULATED_ORDER,FILL,POSITION_UPDATED,RECONCILIATION,RUN_COMPLETED", "initialization_adjustment,realized_pnl,fee"),
    (3, "Flip long to short", "flip_long_short", "BT-003 BT-004", "COMPLETED", "", "FILL,POSITION_UPDATED,RECONCILIATION", "realized_pnl,fee"),
    (4, "Flip short to long", "flip_short_long", "BT-003 BT-004", "COMPLETED", "", "FILL,POSITION_UPDATED,RECONCILIATION", "realized_pnl,fee"),
    (5, "Partial close", "partial_close", "BT-003 BT-004", "COMPLETED", "", "FILL,POSITION_UPDATED,RECONCILIATION", "realized_pnl,fee"),
    (6, "Partial fill", "partial_fill", "BT-003", "COMPLETED", "", "PARTIAL_FILL,POSITION_UPDATED,RECONCILIATION", "fee"),
    (7, "Deterministic rejection", "rejection", "BT-009", "PAUSED", "ORDER_REJECTED", "ORDER_REJECTED,PAUSE", "initialization_adjustment"),
    (8, "Zero return without costs", "zero_return_no_cost", "BT-006 CF-001 EQ-DOM-07"),
    (9, "Zero return with fee", "zero_return_fee", "BT-006 CF-001 CF-002", "COMPLETED", "", "FILL,FEE_CASHFLOW,RECONCILIATION", "fee"),
    (10, "Zero return with shortfall", "zero_return_shortfall", "BT-006 CF-002", "COMPLETED", "", "FILL,RECONCILIATION", "initialization_adjustment"),
    (11, "Zero return with fee and funding", "zero_return_fee_funding", "BT-005 BT-006 CF-001 CF-003", "COMPLETED", "", "FILL,FEE_CASHFLOW,FUNDING_CASHFLOW,RECONCILIATION", "fee,funding"),
    (12, "Funding long pays", "funding_long_pays", "BT-005 CF-003 EQ-DOM-04", "COMPLETED", "", "FUNDING_SETTLEMENT,FUNDING_CASHFLOW,RECONCILIATION", "funding"),
    (13, "Funding long receives", "funding_long_receives", "BT-005 CF-003 EQ-DOM-04", "COMPLETED", "", "FUNDING_SETTLEMENT,FUNDING_CASHFLOW,RECONCILIATION", "funding"),
    (14, "Funding short pays", "funding_short_pays", "BT-005 CF-003 EQ-DOM-04", "COMPLETED", "", "FUNDING_SETTLEMENT,FUNDING_CASHFLOW,RECONCILIATION", "funding"),
    (15, "Funding short receives", "funding_short_receives", "BT-005 CF-003 EQ-DOM-04", "COMPLETED", "", "FUNDING_SETTLEMENT,FUNDING_CASHFLOW,RECONCILIATION", "funding"),
    (16, "Funding flat", "funding_flat", "BT-005 CF-003", "COMPLETED", "", "FUNDING_SETTLEMENT,RECONCILIATION", "initialization_adjustment"),
    (17, "Duplicate funding", "funding_duplicate", "BT-005 SA-005", "FAILED_CLOSED", "duplicate funding settlement", "FUNDING_SETTLEMENT,FAILED_CLOSED", "funding"),
    (18, "Restart at funding boundary", "funding_restart", "BT-005 BT-011", "COMPLETED", "", "FUNDING_SETTLEMENT,RECONCILIATION", "funding"),
    (19, "Mark differs from last", "mark_not_last", "BT-007 RP-004 EQ-DOM-05"),
    (20, "Long liquidation", "liquidation_long", "BT-007 RP-004", "COMPLETED", "", "MARK_UPDATE,MARGIN_CHECK,LIQUIDATION_BREACH,LIQUIDATION_INTENT,LIQUIDATION_FILL,RECONCILIATION", "realized_pnl,liquidation_fee"),
    (21, "Short liquidation", "liquidation_short", "BT-007 RP-004", "COMPLETED", "", "MARK_UPDATE,MARGIN_CHECK,LIQUIDATION_BREACH,LIQUIDATION_INTENT,LIQUIDATION_FILL,RECONCILIATION", "realized_pnl,liquidation_fee"),
    (22, "Maintenance tier boundary", "tier_boundary", "BT-007 CF-004 RP-003"),
    (23, "Liquidation fee after breach", "liquidation_fee_after_breach", "BT-007 CF-002", "COMPLETED", "", "LIQUIDATION_BREACH,LIQUIDATION_FILL,FEE_CASHFLOW,RECONCILIATION", "liquidation_fee"),
    (24, "Tick rounding buy", "tick_round_buy", "BT-008 CF-005 RP-001"),
    (25, "Tick rounding sell", "tick_round_sell", "BT-008 CF-005 RP-001"),
    (26, "Quantity step", "qty_step", "BT-008 CF-005 RP-001"),
    (27, "Minimum notional rejection", "min_notional_reject", "BT-008 CF-005", "PAUSED", "minimum quantity/notional not met", "ORDER_REJECTED,PAUSE", "initialization_adjustment"),
    (28, "Rounding never increases risk", "rounding_no_amplification", "BT-008 CF-005 RP-001"),
    (29, "Drawdown 9.99 percent", "drawdown_0999", "RP-006"),
    (30, "Drawdown 10 percent", "drawdown_10", "RP-006"),
    (31, "Drawdown 15 percent", "drawdown_15", "RP-006"),
    (32, "Drawdown 20 percent", "drawdown_20", "RP-006 RP-007", "PAUSED", "human rearm required", "RISK_CHECK,PAUSE", "initialization_adjustment"),
    (33, "Gross exposure cap", "gross_cap", "RP-001 RP-002"),
    (34, "Per symbol cap", "per_symbol_cap", "RP-002"),
    (35, "Correlation one no diversification", "correlation_one", "RP-005"),
    (36, "Insufficient free collateral", "free_collateral_fail", "RP-003 RP-007", "PAUSED", "free collateral", "RISK_CHECK,PAUSE", "initialization_adjustment"),
    (37, "Insufficient maintenance coverage", "maintenance_coverage_fail", "RP-003 RP-007", "PAUSED", "maintenance coverage", "RISK_CHECK,PAUSE", "initialization_adjustment"),
    (38, "Insufficient liquidation distance", "liquidation_distance_fail", "RP-004 RP-007", "PAUSED", "liquidation distance", "RISK_CHECK,PAUSE", "initialization_adjustment"),
    (39, "Stale required data", "data_stale", "BT-009 RP-007 DATA-001", "PAUSED", "required data stale", "PAUSE", "initialization_adjustment"),
    (40, "Stale spec", "spec_stale", "BT-009 RP-007", "PAUSED", "spec/tier stale", "PAUSE", "initialization_adjustment"),
    (41, "Missing mark", "mark_missing", "BT-009 RP-007", "PAUSED", "mark stale", "PAUSE", "initialization_adjustment"),
    (42, "Out of order event", "event_out_of_order", "SA-005 BT-001", "FAILED_CLOSED", "event out of causal order", "FAILED_CLOSED", "initialization_adjustment"),
    (43, "Duplicate event", "event_duplicate", "SA-005 BT-011", "FAILED_CLOSED", "duplicate event", "FAILED_CLOSED", "initialization_adjustment"),
    (44, "Ledger imbalance", "ledger_imbalance", "SA-008 BT-004 CF-001", "FAILED_CLOSED", "ledger is not balanced", "FAILED_CLOSED", "initialization_adjustment"),
    (45, "Corrupt hash", "hash_corrupt", "SA-005 SA-006 BT-010", "FAILED_CLOSED", "hash mismatch", "FAILED_CLOSED", "initialization_adjustment"),
    (46, "Mixed venue", "venue_mixed", "DATA-010 SA-005", "FAILED_CLOSED", "venue mix", "FAILED_CLOSED", "initialization_adjustment"),
    (47, "Missing gate", "gate_missing", "BT-012 RP-010", "FAILED_CLOSED", "G4 human authorization absent", "FAILED_CLOSED", ""),
    (48, "Selection trial blocked", "selection_trial_blocked", "BT-012 RM-005", "FAILED_CLOSED", "trial category not allowed", "FAILED_CLOSED", ""),
    (49, "Real data blocked", "real_data_blocked", "BT-012 DATA-010", "FAILED_CLOSED", "prohibited G4 input", "FAILED_CLOSED", ""),
    (50, "Kill switch without presumed fill", "kill_switch_no_fill", "RP-007 RP-009", "PAUSED", "", "KILL_SWITCH,PAUSE", "initialization_adjustment"),
    (51, "Rearm without authority blocked", "rearm_no_authority", "RP-009", "PAUSED", "human rearm required", "PAUSE", "initialization_adjustment"),
    (52, "Technical retry traced", "technical_retry", "BT-011 RM-004 RM-005"),
    (53, "Prefix invariance", "prefix_invariance", "BT-001 RM-001 DATA-001"),
    (54, "Same seed deterministic", "same_seed", "BT-010"),
    (55, "Audit timestamp excluded from logical hash", "audit_timestamp_invariance", "BT-010 DATA-004 DATA-009"),
    (56, "Atomic write interruption", "atomic_write_interruption", "SA-005 SA-006 BT-011", "FAILED_CLOSED", "stale partial", "FAILED_CLOSED", "initialization_adjustment"),
    (57, "Registry truncation", "registry_truncated", "BT-011 RM-004", "FAILED_CLOSED", "registry is truncated", "FAILED_CLOSED", ""),
    (58, "Orphan artifact", "artifact_orphan", "SA-006", "FAILED_CLOSED", "orphan artifacts", "FAILED_CLOSED", ""),
    (59, "Path traversal", "path_traversal", "SA-005 SA-007", "FAILED_CLOSED", "unsafe artifact path", "FAILED_CLOSED", ""),
    (60, "Live endpoint blocked", "live_endpoint_blocked", "SA-007 TS-005", "FAILED_CLOSED", "network endpoint is prohibited", "FAILED_CLOSED", ""),
)


FIXTURES = tuple(_make(*case) for case in _CASES)
FIXTURES_BY_ID = {fixture.fixture_id: fixture for fixture in FIXTURES}
GOLDEN_FIXTURE_IDS = (
    "G4-FX-001", "G4-FX-002", "G4-FX-003", "G4-FX-004",
    "G4-FX-005", "G4-FX-009", "G4-FX-011", "G4-FX-012",
    "G4-FX-020", "G4-FX-021", "G4-FX-024", "G4-FX-025",
)


def verify_catalog() -> dict[str, Any]:
    if len(FIXTURES) != 60 or len(FIXTURES_BY_ID) != 60:
        raise ValueError("G4 fixture catalog must contain exactly 60 unique fixtures")
    for fixture in FIXTURES:
        body = dict(fixture.__dict__)
        stored = body.pop("fixture_hash")
        if logical_hash(body) != stored:
            raise ValueError(f"fixture hash mismatch: {fixture.fixture_id}")
        if not fixture.requirement_ids or fixture.oracle.get("engine_generated") is not False:
            raise ValueError(f"fixture lacks independent oracle/requirements: {fixture.fixture_id}")
    return {"fixtures": 60, "golden": len(GOLDEN_FIXTURE_IDS),
            "catalog_hash": logical_hash(FIXTURES)}
