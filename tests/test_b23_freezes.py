import hashlib
import json
import unittest
from pathlib import Path

from b23lab.costs import cost_surface_sha256
from b23lab.protocol import protocol_sha256


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs" / "gates" / "b23" / "evidence"
EXTERNAL = Path.home().joinpath("TradingData", "crypto-futures-quant-lab-data", "track_b", "b23")


def load(name):
    return json.loads((EVIDENCE / name).read_text(encoding="utf-8"))


class B23FreezeTests(unittest.TestCase):
    def test_inventory_is_honest_about_available_history(self):
        inventory = load("B23_DATA_INVENTORY.json")
        self.assertEqual(
            inventory["panel"]["sealed_splits_opened"], [])
        self.assertLess(
            inventory["raw"]["observed_filename_span_years"], 2.0)
        self.assertFalse(
            inventory["raw"]["multiyear_requirement_met"])
        self.assertIn("CORE", inventory["core"]["classification"])
        self.assertIn("ENHANCED", inventory["enhanced"]["classification"])

    def test_cost_surface_hash_is_self_consistent(self):
        surface = load("B23_COST_SURFACE_FREEZE.json")
        self.assertEqual(
            cost_surface_sha256(surface),
            surface["cost_surface_sha256"])
        self.assertEqual(surface["sealed_splits_opened"], [])
        self.assertFalse(surface["maker_assumed_fill"])
        self.assertFalse(surface["maker_can_justify_pass"])

    def test_maker_diagnostic_includes_required_strata(self):
        maker = load("B23_COST_SURFACE_FREEZE.json")["maker"]
        self.assertEqual(set(maker["by_direction"]), {"LONG", "SHORT"})
        self.assertEqual(len(maker["by_hour_utc"]), 24)
        self.assertEqual(len(maker["by_weekday_utc"]), 7)
        self.assertEqual(len(maker["by_volatility_quintile"]), 5)
        self.assertEqual(len(maker["by_liquidity_quintile"]), 5)
        self.assertAlmostEqual(
            maker["fill_rate"] + maker["cancel_rate"], 1.0)

    def test_protocol_hash_and_cost_binding_are_valid(self):
        protocol = load("B23_PROTOCOL_FREEZE.json")
        surface = load("B23_COST_SURFACE_FREEZE.json")
        self.assertEqual(
            protocol_sha256(protocol), protocol["protocol_sha256"])
        self.assertEqual(
            protocol["cost_surface_sha256"],
            surface["cost_surface_sha256"])

    def test_protocol_is_one_hypothesis_two_ablations_and_next_bar(self):
        protocol = load("B23_PROTOCOL_FREEZE.json")
        self.assertEqual(protocol["scope"], "TRAIN_ONLY")
        self.assertEqual(protocol["sealed_splits_opened"], [])
        self.assertEqual(protocol["execution"]["entry_fill"], "open t+1")
        self.assertEqual(protocol["execution"]["entry_delay_bars"], 1)
        self.assertIn(
            "hourly",
            protocol["registered_hypothesis"]["decision_grid"])
        self.assertEqual(
            protocol["registered_hypothesis"]["label"],
            "close[t+48] / close[t] - 1")
        self.assertEqual(protocol["attempt_budget"]["main_hypotheses"], 1)
        self.assertEqual(protocol["attempt_budget"]["ablations"], 2)
        self.assertFalse(
            protocol["attempt_budget"]["post_result_retuning_allowed"])

    def test_protocol_registers_every_required_gate(self):
        criteria = load("B23_PROTOCOL_FREEZE.json")["promotion_criteria"]
        for key in (
            "gross_positive",
            "net_base_positive",
            "expectancy_strictly_positive",
            "profit_factor_strictly_above",
            "minimum_positive_fold_share",
            "pbo_maximum",
            "net_without_best_symbol_positive",
            "net_without_best_month_positive",
            "costs_x1_5_positive",
            "costs_x2_minimum_fraction_of_base",
            "both_parameter_neighbors_positive",
            "ledger_reconciled",
        ):
            self.assertIn(key, criteria)

    def test_external_and_committed_freezes_are_identical(self):
        for name in (
            "B23_DATA_INVENTORY.json",
            "B23_COST_SURFACE_FREEZE.json",
            "B23_PROTOCOL_FREEZE.json",
        ):
            committed = (EVIDENCE / name).read_bytes()
            external = (EXTERNAL / name).read_bytes()
            self.assertEqual(
                hashlib.sha256(committed).hexdigest(),
                hashlib.sha256(external).hexdigest())


if __name__ == "__main__":
    unittest.main()
