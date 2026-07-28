"""Independent audit of the frozen B23 TRAIN output; never reruns models."""
from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from pathlib import Path

from .audit import independent_pbo

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs" / "gates" / "b23" / "evidence"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit_train_result(result_path: Path, ledger_root: Path) -> dict:
    result = json.loads(result_path.read_text(encoding="utf-8"))
    ledger_checks = {}
    all_valid = True
    mappings = {
        **{
            f"base_{name}": metrics
            for name, metrics in result["base_variants"].items()},
        **{
            f"scenario_{name}": metrics
            for name, metrics in result["scenarios"].items()},
    }
    for ledger_name, expected in mappings.items():
        path = ledger_root / f"{ledger_name}.json"
        ledger = json.loads(path.read_text(encoding="utf-8"))
        trades = ledger["trades"]
        net = sum(float(row["net_usdt"]) for row in trades)
        gross = sum(float(row["gross_usdt"]) for row in trades)
        costs = sum(
            float(row["fees_usdt"]) + float(row["slippage_usdt"])
            + float(row["funding_usdt"]) for row in trades)
        identity_error = max((
            abs(
                float(row["gross_usdt"]) - float(row["fees_usdt"])
                - float(row["slippage_usdt"])
                - float(row["funding_usdt"]) - float(row["net_usdt"]))
            for row in trades), default=0.0)
        entries_next = all(
            int(row["entry_index"]) - int(row["signal_index"]) == 1
            for row in trades)
        exits_next = all(
            int(row["exit_index"]) - int(row["exit_signal_index"]) == 1
            for row in trades
            if row["exit_reason"] not in {"STOP", "FOLD_END_FLATTEN"})
        quantities_quantized = all(
            (
                Decimal(str(row["quantity"])) / Decimal("0.001")
            ) == (
                Decimal(str(row["quantity"])) / Decimal("0.001")
            ).to_integral_value()
            for row in trades)
        stop_fills_adverse_or_equal = all(
            (
                float(row["exit_price"]) <= (
                    float(row["entry_price"])
                    - float(row["initial_risk_usdt"])
                    / max(float(row["quantity"]), 1e-12))
                + 1e-10 * max(1.0, float(row["entry_price"]))
                if int(row["side"]) > 0 else
                float(row["exit_price"]) >= (
                    float(row["entry_price"])
                    + float(row["initial_risk_usdt"])
                    / max(float(row["quantity"]), 1e-12))
                - 1e-10 * max(1.0, float(row["entry_price"]))
            )
            for row in trades if row["exit_reason"] == "STOP")
        checks = {
            "file_sha256": _sha256(path),
            "round_trips_match":
                len(trades) == int(expected["round_trips"]),
            "net_matches": abs(net - float(expected["net_pnl_usdt"])) <= 1e-9,
            "gross_matches":
                abs(gross - float(expected["gross_usdt"])) <= 1e-9,
            "costs_match":
                abs(costs - float(expected["total_costs_usdt"])) <= 1e-9,
            "maximum_trade_identity_error": identity_error,
            "all_entries_next_bar": entries_next,
            "all_discretionary_exits_next_bar": exits_next,
            "quantities_quantized": quantities_quantized,
            "stop_fills_adverse_or_equal": stop_fills_adverse_or_equal,
        }
        valid = (
            checks["round_trips_match"] and checks["net_matches"]
            and checks["gross_matches"] and checks["costs_match"]
            and identity_error <= 1e-9 and entries_next and exits_next
            and quantities_quantized and stop_fills_adverse_or_equal)
        checks["valid"] = valid
        all_valid = all_valid and valid
        ledger_checks[ledger_name] = checks

    pbo_input = {
        name: {
            "per_fold_net": {
                fold: row["net_pnl_usdt"]
                for fold, row in metrics["per_fold"].items()}}
        for name, metrics in result["base_variants"].items()}
    recomputed_pbo = independent_pbo(pbo_input)
    pbo_matches = abs(
        recomputed_pbo["probability_of_backtest_overfitting_proxy"]
        - result["pbo"][
            "probability_of_backtest_overfitting_proxy"]) <= 1e-12
    failed_criteria = sorted(
        name for name, passed in result["criteria"].items() if not passed)
    state_valid = (
        result["state"] == "B23_NO_PASS"
        and not result["all_train_criteria_passed"]
        and bool(failed_criteria))
    return {
        "schema": "b23-train-independent-audit-v1",
        "state": (
            "B23_NO_PASS_AUDIT_CONFIRMED"
            if all_valid and pbo_matches and state_valid
            else "B23_TRAIN_AUDIT_INVALID"),
        "scope": "TRAIN_ONLY",
        "sealed_splits_opened": [],
        "result_file_sha256": _sha256(result_path),
        "ledger_checks": ledger_checks,
        "all_ledgers_valid": all_valid,
        "pbo_recomputed": recomputed_pbo,
        "pbo_matches": pbo_matches,
        "failed_criteria": failed_criteria,
        "state_classification_valid": state_valid,
        "validation_opened": result["validation_opened"],
        "test_opened": result["test_opened"],
        "shadow_created": result["shadow_created"],
        "demo_created": result["demo_created"],
        "profitable_strategy_demonstrated": False,
        "mainnet_authenticated": False,
        "real_money": False,
    }
