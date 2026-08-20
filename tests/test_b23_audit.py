import json
import unittest
from pathlib import Path

import numpy as np

from b22lab.backtest import BacktestConfig
from b23lab.audit import independent_pbo


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = (
    ROOT / "docs" / "gates" / "b23" / "evidence"
    / "B22_INDEPENDENT_AUDIT.json"
)


class B23IndependentAuditTests(unittest.TestCase):
    def test_b22_base_execution_is_same_bar(self):
        self.assertEqual(BacktestConfig().entry_delay_bars, 0)

    def test_pbo_is_independently_ranked_by_held_out_fold(self):
        audits = {
            "A": {"per_fold_net": {0: 10.0, 1: -5.0, 2: 10.0}},
            "B": {"per_fold_net": {0: -1.0, 1: 2.0, 2: -1.0}},
        }
        result = independent_pbo(audits)
        self.assertEqual(len(result["trials"]), 3)
        self.assertGreaterEqual(
            result["probability_of_backtest_overfitting_proxy"], 0.0)
        self.assertLessEqual(
            result["probability_of_backtest_overfitting_proxy"], 1.0)

    def test_committed_audit_is_train_only_and_invalidates_b22(self):
        payload = json.loads(EVIDENCE.read_text(encoding="utf-8"))
        self.assertEqual(payload["scope"], "TRAIN_ONLY")
        self.assertEqual(payload["sealed_splits_opened"], [])
        self.assertEqual(payload["state"], "B22_AUDIT_INVALIDATED")
        self.assertTrue(payload["published_results_reproduced_exactly"])
        self.assertTrue(payload["independent_metrics_path_matches"])

    def test_material_defects_are_explicit(self):
        payload = json.loads(EVIDENCE.read_text(encoding="utf-8"))
        defects = {row["id"]: row for row in payload["defects"]}
        self.assertIn("B22-AUDIT-001", defects)
        self.assertIn("B22-AUDIT-002", defects)
        self.assertIn("B22-AUDIT-003", defects)
        self.assertEqual(
            defects["B22-AUDIT-001"]["severity"], "MATERIAL")
        self.assertGreater(
            defects["B22-AUDIT-001"]["extra_bars"], 0)

    def test_recomputed_trade_invariants_hold(self):
        payload = json.loads(EVIDENCE.read_text(encoding="utf-8"))
        self.assertTrue(all(payload["engine_checks"].values()))
        for candidate in payload["candidate_reproduction"].values():
            independent = candidate["independent"]
            errors = np.asarray([
                independent["maximum_net_identity_error"],
                independent["maximum_fee_recalculation_error"],
                independent["maximum_slippage_recalculation_error"],
                independent["maximum_funding_recalculation_error"],
                independent["maximum_stop_price_error"],
            ])
            self.assertTrue(np.all(errors <= 1e-9))
            self.assertEqual(independent["quantization_failures"], 0)

    def test_b23_package_has_no_exchange_or_order_adapter(self):
        source = "\n".join(
            path.read_text(encoding="utf-8").lower()
            for path in (ROOT / "b23lab").glob("*.py"))
        for forbidden in (
            "fapi.binance.com",
            "api.binance.com",
            "create_order(",
            "place_order(",
            "api_key",
            "api_secret",
        ):
            self.assertNotIn(forbidden, source)

    def test_audit_has_no_permission_to_claim_profit(self):
        payload = json.loads(EVIDENCE.read_text(encoding="utf-8"))
        self.assertFalse(payload["profitable_strategy_demonstrated"])
        self.assertFalse(payload["mainnet_authenticated"])
        self.assertFalse(payload["real_money"])


if __name__ == "__main__":
    unittest.main()
