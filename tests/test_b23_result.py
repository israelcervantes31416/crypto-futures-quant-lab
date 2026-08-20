import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs" / "gates" / "b23" / "evidence"
EXTERNAL = Path.home().joinpath("TradingData", "crypto-futures-quant-lab-data", "track_b", "b23")


class B23ResultTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = json.loads(
            (EVIDENCE / "B23_TRAIN_RESULT.json").read_text(
                encoding="utf-8"))
        cls.audit = json.loads(
            (EVIDENCE / "B23_TRAIN_AUDIT.json").read_text(
                encoding="utf-8"))

    def test_terminal_state_is_no_pass(self):
        self.assertEqual(self.result["state"], "B23_NO_PASS")
        self.assertFalse(self.result["all_train_criteria_passed"])
        self.assertFalse(self.result["profitable_strategy_demonstrated"])

    def test_no_sealed_or_forward_stage_was_opened(self):
        self.assertEqual(self.result["scope"], "TRAIN_ONLY")
        self.assertEqual(self.result["sealed_splits_opened"], [])
        for key in (
            "validation_opened", "test_opened",
            "shadow_created", "demo_created",
            "mainnet_authenticated", "real_money",
        ):
            self.assertFalse(self.result[key])

    def test_all_failed_criteria_remain_failures(self):
        failed = {
            name for name, passed in self.result["criteria"].items()
            if not passed}
        self.assertEqual(len(failed), 14)
        self.assertIn("gross_positive", failed)
        self.assertIn("net_base_positive", failed)
        self.assertIn("minimum_positive_fold_share", failed)
        self.assertIn("pbo_maximum", failed)

    def test_post_result_audit_confirms_every_ledger(self):
        self.assertEqual(
            self.audit["state"], "B23_NO_PASS_AUDIT_CONFIRMED")
        self.assertTrue(self.audit["all_ledgers_valid"])
        self.assertTrue(self.audit["pbo_matches"])
        self.assertTrue(self.audit["state_classification_valid"])
        self.assertEqual(len(self.audit["ledger_checks"]), 9)
        self.assertTrue(all(
            row["valid"]
            for row in self.audit["ledger_checks"].values()))

    def test_versioned_and_external_evidence_match(self):
        for name in ("B23_TRAIN_RESULT.json", "B23_TRAIN_AUDIT.json"):
            versioned = json.loads(
                (EVIDENCE / name).read_text(encoding="utf-8"))
            external = json.loads(
                (EXTERNAL / name).read_text(encoding="utf-8"))
            self.assertEqual(versioned, external)


if __name__ == "__main__":
    unittest.main()
