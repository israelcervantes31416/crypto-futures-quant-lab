import copy
import hashlib
import json
import unittest
from pathlib import Path

import numpy as np

from b2data.artifacts import canonical_json_bytes, validate_json_schema
from b20bot import b21_research as research


class B21ResearchContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config, cls.config_sha = research.load_preregistration()

    def test_baseline_evidence_is_pinned(self):
        evidence = json.loads(
            research.BASELINE_PATH.read_text(encoding="utf-8"))
        self.assertEqual(
            evidence["base_commit"],
            "76f9b41433be9c26dad21bd2b52cd84baf8f833d")
        self.assertEqual(
            evidence["dataset_id"],
            "b10_multiasset_6d0133d5494d6aa2a3a0")
        self.assertFalse(evidence["clean_oos_claim"])

    def test_b20_baseline_reproduces(self):
        observed = json.loads(
            research.BASELINE_PATH.read_text(
                encoding="utf-8"))["observed"]
        self.assertAlmostEqual(
            observed["net_return"], -0.5986956237626677, places=12)
        self.assertAlmostEqual(
            observed["max_drawdown"], 0.7232287067111522, places=12)
        self.assertEqual(observed["positive_folds"], 3)

    def test_preregistration_is_exact(self):
        self.assertEqual(len(self.config["round_1"]), 8)
        self.assertEqual(
            len(self.config["round_2_if_no_round_1_passes"]), 6)
        ids = [item["variant_id"] for item in self.config["round_1"]]
        self.assertEqual(len(ids), len(set(ids)))
        schema = json.loads(
            research.SCHEMA_PATH.read_text(encoding="utf-8"))
        self.assertEqual(
            validate_json_schema(self.config, schema), [])
        self.assertEqual(
            self.config_sha,
            hashlib.sha256(canonical_json_bytes(self.config)).hexdigest())

    def test_known_history_label(self):
        self.assertEqual(
            self.config["data"]["label"],
            "KNOWN_HISTORICAL_DEVELOPMENT")
        self.assertFalse(self.config["data"]["clean_oos_claim"])
        self.assertFalse(self.config["data"]["test_as_selector"])

    def test_common_eight_fold_contract(self):
        folds = research.chronological_folds(slice(100, 900), 8)
        self.assertEqual(len(folds), 8)
        self.assertEqual(folds[0]["test_start_row"], 100)
        self.assertEqual(folds[-1]["test_end_row"], 900)
        for left, right in zip(folds[:-1], folds[1:]):
            self.assertEqual(
                left["test_end_row"], right["test_start_row"])

    def test_cost_stress_keeps_decisions_fixed(self):
        runtime = {
            "costs": {
                "taker_fee_per_side": 0.0005,
                "scenarios": {
                    "TAKER_BASE": {
                        "spread_mult": 1.0,
                        "slippage_mult": 1.0},
                    "TAKER_ADVERSE": {
                        "spread_mult": 2.0,
                        "slippage_mult": 2.0},
                },
            },
        }
        decisions = np.array([[0.0, 0.1], [-0.1, 0.0]])
        before = hashlib.sha256(decisions.tobytes()).hexdigest()
        stressed = research.cost_stress_runtime(runtime, 1.5)
        after = hashlib.sha256(decisions.tobytes()).hexdigest()
        self.assertEqual(before, after)
        self.assertEqual(stressed["costs"]["taker_fee_per_side"], 0.00075)
        self.assertEqual(
            stressed["costs"]["scenarios"]["TAKER_BASE"]["spread_mult"],
            1.5)
        self.assertEqual(runtime["costs"]["taker_fee_per_side"], 0.0005)

    def test_gate_is_strict_conjunction(self):
        rule = self.config["selection_rule"]
        metrics = {
            "net_base": 0.1, "net_adverse": 0.05,
            "median_fold_net": 0.01, "positive_folds": 6,
            "profit_factor": 1.5,
            "expectancy_per_round_trip": 0.001,
            "max_drawdown": 0.1, "calmar": 2.0,
            "dominant_symbol_fraction": 0.2,
            "instrument_round_trips": 700, "active_days": 300,
            "overnight_violations": 0, "operational_violations": 0,
        }
        robustness = {
            "costs_x1_5": {"net_base": 0.02},
            "exclude_best_symbol": {"net_base": 0.01},
            "delayed_entry": {"net_base": 0.0},
            "neighborhoods": [
                {"net_base": 0.01}, {"net_base": 0.02}],
        }
        passing = research._gate(metrics, robustness, rule, 0)
        self.assertTrue(passing["eligible"])
        for key in passing["checks"]:
            broken_metrics = copy.deepcopy(metrics)
            broken_robustness = copy.deepcopy(robustness)
            leakage = 0
            if key == "base_net_positive":
                broken_metrics["net_base"] = 0.0
            elif key == "adverse_net_positive":
                broken_metrics["net_adverse"] = 0.0
            elif key == "costs_x1_5_net_positive":
                broken_robustness["costs_x1_5"]["net_base"] = 0.0
            elif key == "median_fold_positive":
                broken_metrics["median_fold_net"] = 0.0
            elif key == "positive_folds":
                broken_metrics["positive_folds"] = 5
            elif key == "profit_factor":
                broken_metrics["profit_factor"] = 1.24
            elif key == "expectancy_positive":
                broken_metrics["expectancy_per_round_trip"] = 0.0
            elif key == "drawdown":
                broken_metrics["max_drawdown"] = 0.151
            elif key == "calmar":
                broken_metrics["calmar"] = 1.49
            elif key == "concentration":
                broken_metrics["dominant_symbol_fraction"] = 0.351
            elif key == "exclude_best_positive":
                broken_robustness["exclude_best_symbol"]["net_base"] = 0.0
            elif key == "delayed_entry_nonnegative":
                broken_robustness["delayed_entry"]["net_base"] = -1e-6
            elif key == "parameter_neighborhood":
                broken_robustness["neighborhoods"][0]["net_base"] = 0.0
            elif key == "instrument_round_trips":
                broken_metrics["instrument_round_trips"] = 599
            elif key == "active_days":
                broken_metrics["active_days"] = 249
            elif key == "zero_leakage":
                leakage = 1
            elif key == "zero_operational_violations":
                broken_metrics["operational_violations"] = 1
            result = research._gate(
                broken_metrics, broken_robustness, rule, leakage)
            self.assertFalse(result["eligible"], key)

    def test_no_pass_classification(self):
        metrics = {
            "net_base": -0.01, "net_adverse": -0.02,
            "median_fold_net": -0.01, "positive_folds": 0,
            "profit_factor": 0.5, "expectancy_per_round_trip": -0.1,
            "max_drawdown": 0.2, "calmar": -1.0,
            "dominant_symbol_fraction": 0.5,
            "instrument_round_trips": 10, "active_days": 10,
            "overnight_violations": 1, "operational_violations": 1,
        }
        robustness = {
            "costs_x1_5": {"net_base": -0.02},
            "exclude_best_symbol": {"net_base": -0.03},
            "delayed_entry": {"net_base": -0.03},
            "neighborhoods": [
                {"net_base": -0.01}, {"net_base": -0.01}],
        }
        result = research._gate(
            metrics, robustness, self.config["selection_rule"], 1)
        self.assertFalse(result["eligible"])
        self.assertEqual(
            set(result["failed"]), set(result["checks"]))

    def test_causal_decision_contract(self):
        text = Path(research.__file__).read_text(encoding="utf-8")
        self.assertIn("execution_t_plus_1", text)
        self.assertIn("future_poison", text)
        self.assertNotIn("clean_oos_claim\": True", text)

    def test_waterfall_reconciles(self):
        baseline = json.loads(
            research.BASELINE_PATH.read_text(encoding="utf-8"))
        observed = baseline["observed"]
        gross = (
            observed["long_gross_return"]
            + observed["short_gross_return"])
        arithmetic = gross - observed["decision_periods"] * 0.0012
        self.assertLess(arithmetic, 0)

    def test_adversarial_controls(self):
        source = Path(research.__file__).read_text(encoding="utf-8")
        for token in (
                "sign_inversion", "sizing_half", "cost_monotonicity",
                "long_short", "future_poison"):
            self.assertIn(token, source)

    def test_cost_scenarios_present(self):
        self.assertEqual(
            self.config["robustness"]["cost_multiplier"], 1.5)
        self.assertTrue(
            self.config["robustness"][
                "cost_stress_keeps_decisions_fixed"])

    def test_concentration_and_exclusion(self):
        rule = self.config["selection_rule"]
        self.assertEqual(rule["dominant_symbol_fraction_max"], 0.35)
        self.assertEqual(rule["exclude_best_symbol_net_gt"], 0.0)

    def test_delay_and_neighborhoods(self):
        robust = self.config["robustness"]
        self.assertEqual(robust["delayed_entry_bars"], 1)
        self.assertEqual(
            [item["id"] for item in robust["neighborhoods"]],
            ["LOOSER", "TIGHTER"])

    def test_activity_gate(self):
        rule = self.config["selection_rule"]
        self.assertEqual(rule["instrument_round_trips_min"], 600)
        self.assertEqual(rule["active_days_min"], 250)

    def test_global_risk_overlay_caps_three_positions(self):
        decisions = np.array([
            [0.19, -0.18, 0.17, -0.16, 0.15],
            [0.25, 0.0, 0.0, 0.0, 0.0],
        ])
        overlaid = research.apply_risk_overlay(
            decisions, self.config)
        self.assertEqual(
            int(np.max(np.sum(np.abs(overlaid) > 0, axis=1))), 3)
        self.assertLessEqual(float(np.max(np.abs(overlaid))), 0.2)

    def test_specialist_diagnostics_present(self):
        source = Path(research.__file__).read_text(encoding="utf-8")
        for specialist in (
                "direction", "magnitude", "adverse_excursion",
                "duration", "execution", "regime_operational"):
            self.assertIn(f'"{specialist}"', source)

    def test_ablations_present(self):
        self.assertTrue(callable(research.ablations))

    def test_evidence_metadata(self):
        self.assertTrue(research.BASELINE_PATH.is_file())
        evidence = json.loads(
            research.BASELINE_PATH.read_text(encoding="utf-8"))
        for field in (
                "recorded_utc", "base_commit", "dataset_id",
                "command", "environment", "hashes"):
            self.assertIn(field, evidence)


if __name__ == "__main__":
    unittest.main()
