"""B11 — guards del freeze en dos etapas (sin ejecución, sin trials)."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from b2data import artifacts as art

REPO = Path(__file__).resolve().parent.parent
CONFIG = json.loads((REPO / "configs/track_b/b11_cost_aware_intraday_reversal_v1.0.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((REPO / "schemas/track_b_b11_cost_aware_intraday_reversal.schema.json").read_text(encoding="utf-8"))


class B11FreezeTests(unittest.TestCase):
    def test_config_validates_against_fail_closed_schema(self):
        self.assertEqual(art.validate_json_schema(CONFIG, SCHEMA), [])

    def test_stage_a_frozen_not_executed_and_b_not_authorized(self):
        self.assertEqual(CONFIG["stage"]["a_economic_viability"], "FROZEN_NOT_EXECUTED")
        self.assertEqual(CONFIG["stage"]["b_passive_execution"], "NOT_AUTHORIZED")
        a = CONFIG["authorizations"]
        self.assertFalse(a["b11_a_execution_authorized"])
        self.assertFalse(a["b11_b_authorized"])
        self.assertFalse(a["campaigns_allowed_this_freeze"])
        self.assertFalse(a["backtests_allowed_this_freeze"])
        self.assertFalse(a["downloads_allowed_this_freeze"])

    def test_reuses_b10_dataset_identity_exactly(self):
        d = CONFIG["data"]
        self.assertTrue(d["reuses_dataset"])
        self.assertEqual(d["dataset_id"], "b10_multiasset_6d0133d5494d6aa2a3a0")
        self.assertEqual(d["manifest_sha256"],
                         "e43076bc35b9af4b540602fde0548dcd2a06b929218700e1a6efe2d352c658ca")
        self.assertEqual(d["economic_split"], "TRAIN")
        self.assertFalse(d["new_downloads_allowed"])
        self.assertFalse(d["validation_test_oos_access_allowed"])

    def test_signal_horizons_and_no_principal_privilege(self):
        s = CONFIG["signal"]
        self.assertEqual(s["computation_frequency"], "1h")
        self.assertEqual(s["horizons"], ["2h", "4h", "8h"])
        self.assertEqual(s["principal_horizon"], "4h")
        self.assertFalse(s["principal_horizon_gate_privilege"])
        self.assertEqual(s["rebalance_grid"], ["2h", "4h", "8h"])
        self.assertTrue(s["forced_flat_daily_utc"])
        self.assertFalse(s["overnight_allowed"])

    def test_costs_taker_mandatory_and_maker_cannot_pass(self):
        c = CONFIG["costs"]
        self.assertEqual(c["scenarios_required"], ["TAKER_BASE", "TAKER_ADVERSE"])
        self.assertFalse(c["maker_can_produce_pass"])
        self.assertFalse(c["no_cost_benchmark_can_justify_pass"])

    def test_trial_budget_18_with_horizon_caps_and_early_stop(self):
        b = CONFIG["trial_budget"]
        self.assertEqual(b["total_max"], 18)
        self.assertEqual(b["per_horizon_max"], {"2h": 6, "4h": 6, "8h": 6})
        self.assertTrue(b["register_before_execution"])
        self.assertIn("9 trials", b["early_stop_rule"])

    def test_b11_b_gate_is_fully_quantitative(self):
        g = CONFIG["b11_b_authorization_gate"]
        self.assertEqual(g["turnover_total_max"], "420.0")
        self.assertEqual(g["turnover_reduction_vs_b10_m2_min"], "0.60")
        self.assertEqual(g["net_taker_base_substantially_better_min"], "-0.10")
        self.assertEqual(g["cost_edge_ratio_max"], "1.25")
        self.assertEqual(g["min_month_fraction_ic_positive"], "0.60")
        self.assertEqual(g["max_single_asset_pnl_fraction"], "0.40")
        self.assertEqual(g["min_contributing_symbols"], 8)
        self.assertEqual(g["closure_if_none"], "B11_A_CLOSED_NO_EXECUTION_CASE")
        # las definiciones cualitativas quedan ancladas a números, no a juicio posterior
        for field in ("substantially_smaller_definition", "sufficiently_close_definition",
                      "minimum_stability_definition"):
            self.assertGreater(len(g[field]), 20, field)
        # coherencia numérica con los baselines B10 congelados
        base = CONFIG["b10_comparable_baselines"]
        self.assertAlmostEqual(float(g["turnover_total_max"]),
                               float(base["m2_best_turnover_total"]) * (1 - float(g["turnover_reduction_vs_b10_m2_min"])),
                               delta=1.0)
        self.assertGreater(float(g["net_taker_base_substantially_better_min"]),
                           float(base["m2_best_net_taker_base"]))

    def test_walkforward_embargo_covers_max_horizon(self):
        wf = CONFIG["walkforward"]
        # horizonte máximo 8h = 32 barras 15m; embargo congelado 96 >= 32
        self.assertGreaterEqual(wf["embargo_bars_15m"], 32)
        self.assertGreaterEqual(wf["purge_bars_15m"], 32)
        self.assertEqual(wf["n_folds"], 8)

    def test_freeze_documents_exist_and_are_canonical(self):
        contract = REPO / "docs/specs/INTRADAY_B11_COST_AWARE_REVERSAL_CONTRACT.md"
        freeze = REPO / "docs/gates/b11/decisions/B11_RESEARCH_FREEZE.md"
        reqs = REPO / "docs/gates/b11/decisions/B11_EXECUTION_DATA_REQUIREMENTS.md"
        for path in (contract, freeze, reqs):
            text = path.read_text(encoding="utf-8")
            self.assertIn("**Estado:** ACTIVE_CANONICAL", text)
        self.assertIn("B11_A_CLOSED_NO_EXECUTION_CASE", freeze.read_text(encoding="utf-8"))
        req_text = reqs.read_text(encoding="utf-8")
        for token in ("fill probability", "time-to-fill", "partial fill", "adverse selection",
                      "queue uncertainty", "post-only rejection", "cancel/replace",
                      "Level 3", "maker optimista nunca"):
            self.assertIn(token, req_text, token)

    def test_campaign_module_requires_user_mandate(self):
        # El freeze prohibía ejecutar sin acto USER; el mandato 2026-07-23
        # autorizó B11-A (TRAIN-only). El módulo de campaña solo puede existir
        # junto con ese mandato canónico, y el freeze v1.0 permanece intacto.
        mandate = REPO / "docs/gates/b11/decisions/B11_A_EXECUTION_MANDATE.md"
        if (REPO / "b11alpha").exists():
            text = mandate.read_text(encoding="utf-8")
            self.assertIn("**Estado:** ACTIVE_CANONICAL", text)
            self.assertIn("exclusivamente sobre TRAIN", text)
            self.assertIn("B11-B no se implementa ni autoriza", text)
        else:
            self.assertFalse(mandate.exists())


if __name__ == "__main__":
    unittest.main()
