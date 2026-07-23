"""B10 — guards del freeze de investigación (pre-resultados)."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from b2data import artifacts as art

REPO = Path(__file__).resolve().parent.parent
CONFIG_PATH = REPO / "configs" / "track_b" / "b10_systematic_multiasset_v1.0.json"
SCHEMA_PATH = REPO / "schemas" / "track_b_b10_systematic_multiasset.schema.json"
CONFIG = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
SCHEMA = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
DAY_MS = 86_400_000


class B10FreezeTests(unittest.TestCase):
    def test_config_validates_against_fail_closed_schema(self):
        self.assertEqual(art.validate_json_schema(CONFIG, SCHEMA), [])

    def test_window_covers_at_least_12_full_months_and_ends_on_complete_day(self):
        w = CONFIG["window"]
        days = (w["economic_end_ms_exclusive"] - w["economic_start_ms"]) // DAY_MS
        self.assertEqual(days, w["economic_days"])
        self.assertGreaterEqual(days, 365)
        self.assertEqual(w["economic_start_ms"] % DAY_MS, 0)
        self.assertEqual(w["economic_end_ms_exclusive"] % DAY_MS, 0)
        self.assertLess(w["data_buffer_start_ms"], w["economic_start_ms"])

    def test_splits_are_chronological_60_20_20_and_sealed(self):
        s = CONFIG["splits"]
        tr, va, te = s["train"], s["validation"], s["test"]
        self.assertEqual(tr["end_ms_exclusive"], va["start_ms"])
        self.assertEqual(va["end_ms_exclusive"], te["start_ms"])
        total = tr["days"] + va["days"] + te["days"]
        self.assertEqual(total, CONFIG["window"]["economic_days"])
        self.assertAlmostEqual(tr["days"] / total, 0.60, delta=0.01)
        self.assertAlmostEqual(va["days"] / total, 0.20, delta=0.01)
        self.assertAlmostEqual(te["days"] / total, 0.20, delta=0.01)
        self.assertTrue(va["sealed"])
        self.assertTrue(te["sealed"])
        self.assertTrue(s["only_train_openable_in_b10"])

    def test_universe_selection_is_point_in_time_and_survivorship_declared(self):
        u = CONFIG["universe"]
        self.assertEqual(u["selection_frequency"], "MONTHLY")
        self.assertTrue(u["selection_applied_from_next_period"])
        self.assertGreaterEqual(u["min_days_since_listing"], 90)
        self.assertGreaterEqual(u["ranking_trailing_days"], 30)
        self.assertEqual(u["max_active_symbols"], 12)
        self.assertEqual(u["min_active_symbols"], 8)
        self.assertFalse(u["survivorship_bias_fully_eliminated"])

    def test_costs_require_taker_scenarios_and_forbid_maker_pass(self):
        c = CONFIG["costs"]
        self.assertIn("TAKER_BASE", c["scenarios"])
        self.assertIn("TAKER_ADVERSE", c["scenarios"])
        self.assertTrue(c["maker_diagnostic_only"])
        self.assertFalse(c["perfect_fills_assumed"])
        self.assertFalse(CONFIG["gate"]["maker_hypothesis_can_justify_pass"])
        self.assertFalse(CONFIG["gate"]["no_cost_benchmark_can_justify_pass"])

    def test_portfolio_limits_frozen(self):
        p = CONFIG["portfolio"]
        self.assertTrue(p["beta_neutral"])
        self.assertEqual(p["max_gross_exposure"], "1.0")
        self.assertEqual(p["max_abs_net_exposure"], "0.05")
        self.assertEqual(p["max_weight_per_asset"], "0.15")
        self.assertEqual((p["max_long_positions"], p["max_short_positions"]), (4, 4))
        self.assertEqual((p["min_long_positions"], p["min_short_positions"]), (2, 2))
        self.assertFalse(p["martingale_or_addon_allowed"])

    def test_trial_budget_36_with_family_caps(self):
        b = CONFIG["trial_budget"]
        self.assertEqual(b["total_max"], 36)
        self.assertEqual((b["m1_max"], b["m2_max"], b["m3_max"], b["m4_max"]), (8, 8, 8, 12))
        self.assertTrue(b["register_before_execution"])

    def test_walkforward_embargo_at_least_max_horizon(self):
        wf = CONFIG["walkforward"]
        self.assertGreaterEqual(wf["n_folds"], 8)
        # horizonte máximo = 1 día de forced-flat = 96 barras 15m
        self.assertGreaterEqual(wf["embargo_bars_15m"], 96)
        self.assertGreaterEqual(wf["purge_bars_15m"], 96)
        self.assertTrue(wf["fold_local_universe_and_preprocessing"])

    def test_authorizations_fail_closed(self):
        a = CONFIG["authorizations"]
        for field in ("authenticated_requests_allowed", "demo_signals_allowed",
                      "mainnet_orders_allowed", "real_money_allowed",
                      "validation_consumption_allowed", "test_consumption_allowed",
                      "oos_consumption_allowed"):
            self.assertFalse(a[field], field)
        self.assertTrue(a["shadow_requires_train_pass"])

    def test_freeze_documents_exist_and_are_canonical(self):
        contract = REPO / "docs/specs/INTRADAY_B10_SYSTEMATIC_MULTI_ASSET_CONTRACT.md"
        freeze = REPO / "docs/gates/b10/decisions/B10_RESEARCH_FREEZE.md"
        for path in (contract, freeze):
            text = path.read_text(encoding="utf-8")
            self.assertIn("**Estado:** ACTIVE_CANONICAL", text)
            self.assertIn("B10", text)
        self.assertIn("survivorship_bias_fully_eliminated=false",
                      contract.read_text(encoding="utf-8"))


class B10ResultEvidenceTests(unittest.TestCase):
    EVIDENCE = REPO / "docs/gates/b10/evidence/B10_SYSTEMATIC_MULTIASSET_RESULT_2026-07-23.json"

    @unittest.skipUnless((REPO / "docs/gates/b10/evidence/B10_SYSTEMATIC_MULTIASSET_RESULT_2026-07-23.json").is_file(),
                         "evidencia B10 no presente")
    def test_evidence_validates_and_preserves_invariants(self):
        evidence = json.loads(self.EVIDENCE.read_text(encoding="utf-8"))
        schema = json.loads((REPO / "schemas/track_b_b10_result.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(art.validate_json_schema(evidence, schema), [])
        s = evidence["safety"]
        self.assertEqual(s["exchange_orders"], 0)
        self.assertEqual(s["authenticated_requests"], 0)
        for k in ("real_money_used", "demo_signals_used", "validation_consumed",
                  "test_consumed", "oos_consumed"):
            self.assertFalse(s[k], k)
        self.assertLessEqual(evidence["trial_budget"]["used"], 36)
        self.assertTrue(evidence["trial_budget"]["registered_before_execution"])
        self.assertFalse(evidence["dataset"]["survivorship_bias_fully_eliminated"])
        passers = [t for t in evidence["trials"] if t["gate_passes"]]
        if evidence["state"] == "B10_CLOSED_NO_PASS":
            self.assertEqual(passers, [])
            self.assertIsNone(evidence["selected_candidate"])
            self.assertFalse(s["profitable_strategy_demonstrated"])
        else:
            self.assertIsNotNone(evidence["selected_candidate"])


if __name__ == "__main__":
    unittest.main()
