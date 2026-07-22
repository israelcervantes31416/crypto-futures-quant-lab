"""Focused offline guards for the B7 postmortem-driven campaign freeze."""
from __future__ import annotations

import copy
import hashlib
import json
import unittest
from pathlib import Path

from b2data import artifacts as b2art


ROOT = Path(__file__).resolve().parents[1]
CAMPAIGN_PATH = ROOT / "configs/track_b/b7_alpha_research_campaign_v1.0.json"
CANDIDATE_PATHS = [
    ROOT / "configs/track_b/b7_c01_v1.0.json",
    ROOT / "configs/track_b/b7_c02_v1.0.json",
    ROOT / "configs/track_b/b7_c03_v1.0.json",
]
CAMPAIGN_SCHEMA_PATH = ROOT / "schemas/track_b_b7_alpha_research_campaign.schema.json"
CANDIDATE_SCHEMA_PATH = ROOT / "schemas/track_b_b7_candidate.schema.json"
POSTMORTEM_PATH = ROOT / "docs/gates/b7/evidence/B7_POSTMORTEM_AND_CAMPAIGN_FREEZE_2026-07-22.json"
POSTMORTEM_SCHEMA_PATH = ROOT / "schemas/track_b_b7_postmortem_freeze.schema.json"
DECISION_PATH = ROOT / "docs/gates/b7/decisions/B7_ALPHA_RESEARCH_FREEZE_2026-07-22.md"
PREVIOUS_CLOSEOUT_PATH = ROOT / "docs/gates/b5/evidence/B5_B51_SCIENTIFIC_CLOSEOUT_2026-07-22.json"
PREVIOUS_SCREEN_PATH = ROOT / "configs/track_b/b5_c06_v1.0.json"
CURRENT_STATE_PATH = ROOT / "docs/core/CURRENT_STATE.md"
ROADMAP_PATH = ROOT / "docs/roadmap/INTRADAY_AUTOMATION_ROADMAP.md"
RELEASE_PATH = ROOT / "docs/releases/V0_1_0_PAPER_LOCAL_RELEASE_NOTES.md"
RELEASE_SHA256 = "45fceb29e0126f7ddf8bb92bf4c8eec642e2eb6707bc759c34f82528f7f6fcae"


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


class B7AlphaResearchFreezeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.campaign = load_json(CAMPAIGN_PATH)
        cls.candidates = [load_json(path) for path in CANDIDATE_PATHS]
        cls.campaign_schema = load_json(CAMPAIGN_SCHEMA_PATH)
        cls.candidate_schema = load_json(CANDIDATE_SCHEMA_PATH)
        cls.postmortem = load_json(POSTMORTEM_PATH)
        cls.postmortem_schema = load_json(POSTMORTEM_SCHEMA_PATH)
        cls.previous = load_json(PREVIOUS_CLOSEOUT_PATH)
        cls.previous_screen = load_json(PREVIOUS_SCREEN_PATH)["train_screen"]

    def test_configs_validate_against_fail_closed_schemas(self) -> None:
        self.assertEqual(b2art.validate_json_schema(self.campaign, self.campaign_schema), [])
        self.assertEqual(self.campaign_schema["const"], self.campaign)
        self.assertEqual(b2art.validate_json_schema(self.postmortem, self.postmortem_schema), [])
        self.assertEqual(self.postmortem_schema["const"], self.postmortem)
        self.assertEqual(len(self.candidate_schema["enum"]), 3)
        for candidate in self.candidates:
            self.assertEqual(b2art.validate_json_schema(candidate, self.candidate_schema), [])

    def test_candidate_schema_rejects_parameter_mutation(self) -> None:
        for candidate in self.candidates:
            mutated = copy.deepcopy(candidate)
            mutated["frozen_parameters"]["parameter_overrides_allowed"] = True
            self.assertTrue(b2art.validate_json_schema(mutated, self.candidate_schema))

    def test_exact_budget_order_and_execution_state(self) -> None:
        self.assertEqual(self.campaign["campaign_id"], "B7-ALPHA-RESEARCH-2026-01")
        self.assertEqual(self.campaign["state"], "CLOSED_NO_PASS")
        self.assertEqual((self.campaign["budget_consumed"], self.campaign["budget_total"]), (3, 3))
        expected = ["B7-C01", "B7-C02", "B7-C03"]
        self.assertEqual(self.campaign["candidate_order"], expected)
        self.assertEqual([item["candidate_id"] for item in self.candidates], expected)
        self.assertTrue(all(item["execution_state"] == "NOT_EXECUTED" for item in self.candidates))
        self.assertEqual([item["execution_state"] for item in self.campaign["candidates"]],
                         ["CONSUMED_TRAIN_SCREEN_FAIL", "CONSUMED_TRAIN_SCREEN_FAIL",
                          "CONSUMED_TRAIN_SCREEN_FAIL"])

    def test_campaign_pins_candidate_bytes(self) -> None:
        by_id = {item["candidate_id"]: item for item in self.campaign["candidates"]}
        for path, candidate in zip(CANDIDATE_PATHS, self.candidates):
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(by_id[candidate["candidate_id"]]["config_sha256"], digest)
            self.assertEqual(ROOT / by_id[candidate["candidate_id"]]["config_path"], path)

    def test_previous_closeout_is_not_reinterpreted(self) -> None:
        self.assertEqual(self.previous["total_candidates"], 9)
        self.assertEqual(self.previous["train_screen_pass"], 0)
        self.assertEqual(self.previous["train_screen_fail"], 7)
        self.assertEqual(self.previous["train_insufficient_activity"], 2)
        self.assertFalse(self.previous["economic_recomputation_performed"])
        self.assertEqual(self.postmortem["previous_candidates"], 9)
        self.assertEqual(self.postmortem["previous_train_pass"], 0)
        self.assertFalse(self.postmortem["economic_recomputation_performed"])
        self.assertEqual(len(self.postmortem["previous_candidate_diagnostics"]), 9)
        prior_by_id = {item["candidate_id"]: item for item in self.previous["candidates"]}
        for item in self.postmortem["previous_candidate_diagnostics"]:
            prior = prior_by_id[item["candidate_id"]]
            for key in ("entries_btc", "active_days_btc", "turnover_btc",
                        "gross_return_btc", "base_net_return_btc",
                        "adverse_net_return_btc", "base_max_drawdown_btc"):
                self.assertEqual(item[key], prior[key])

    def test_postmortem_categories_and_design_rules_are_complete(self) -> None:
        self.assertEqual(self.postmortem["failure_category_counts"], {
            "NO_GROSS_EDGE": 3,
            "GROSS_EDGE_INSUFFICIENT_AFTER_COSTS": 3,
            "INSUFFICIENT_ACTIVITY": 2,
            "EXCESS_ACTIVITY": 3,
            "EXCESS_RISK": 6,
            "CROSS_ASSET_INSTABILITY": 3,
            "GROSS_METRIC_NOT_RECORDED": 2,
        })
        self.assertEqual(len(self.postmortem["design_rules"]), 8)
        self.assertIn("PRIORITIZE_GROSS_EDGE_BEFORE_COST_OPTIMIZATION",
                      self.postmortem["design_rules"])
        self.assertIn("NEVER_RESCUE_OR_RETUNE_AFTER_OBSERVING_A_RESULT",
                      self.postmortem["design_rules"])

    def test_candidate_configs_are_exact_and_distinct(self) -> None:
        families = {item["family"] for item in self.candidates}
        self.assertEqual(families, {
            "TREND_PULLBACK_RESUMPTION",
            "PRICE_SHOCK_REJECTION",
            "POST_FUNDING_CROWDING_UNWIND",
        })
        previous_families = {item["family"] for item in self.previous["candidates"]}
        self.assertTrue(families.isdisjoint(previous_families))
        for item in self.candidates:
            self.assertIn("not", item["dissimilarity_from_previous_candidates"].lower())
            controls = item["overfitting_controls"]
            self.assertTrue(controls["single_configuration"])
            self.assertFalse(controls["grid_search_allowed"])
            self.assertFalse(controls["parameter_sweep_allowed"])
            self.assertFalse(controls["retuning_allowed"])
            self.assertFalse(controls["retrospective_selection_allowed"])
            self.assertFalse(item["frozen_parameters"]["parameter_overrides_allowed"])

    def test_thresholds_and_costs_are_not_relaxed(self) -> None:
        screen = self.campaign["train_screen"]
        for key in ("minimum_entries", "maximum_entries", "minimum_active_utc_days",
                    "maximum_turnover", "base_net_return_strictly_greater_than",
                    "adverse_net_return_strictly_greater_than",
                    "base_max_drawdown_strictly_less_than", "required_overnight_positions",
                    "required_rule_violations", "precedence"):
            self.assertEqual(screen[key], self.previous_screen[key])
        self.assertEqual(screen["gross_return_strictly_greater_than"], "0")
        expected_costs = {
            "BASE": {"BTCUSDT": 1, "ETHUSDT": 2},
            "ADVERSE": {"BTCUSDT": 3, "ETHUSDT": 5},
            "STRESS": {"BTCUSDT": 8, "ETHUSDT": 12},
        }
        self.assertEqual(self.campaign["cost_model"]["fee_taker_per_side"], "0.0005")
        self.assertEqual(self.campaign["cost_model"]["slippage_bps_per_side"], expected_costs)
        for item in self.candidates:
            self.assertEqual(item["train_screen"], {
                key: screen[key] for key in item["train_screen"]
            })
            self.assertEqual(item["cost_model_reference"]["fee_taker_per_side"], "0.0005")
            self.assertEqual(item["cost_model_reference"]["slippage_bps_per_side"], expected_costs)

    def test_btc_decides_and_eth_never_decides(self) -> None:
        symbol_policy = self.campaign["symbol_policy"]
        self.assertEqual(symbol_policy["decisive_symbol"], "BTCUSDT")
        self.assertEqual(symbol_policy["replication_symbol"], "ETHUSDT")
        self.assertFalse(symbol_policy["replication_decides"])
        for item in self.candidates:
            self.assertEqual(item["decisive_symbol"], "BTCUSDT")
            self.assertEqual(item["replication_symbol"], "ETHUSDT")
            self.assertFalse(item["replication_decides"])
            self.assertEqual(item["replication_mode"], "LOCKED_FORMULA_AND_PARAMETERS_FROM_BTC")

    def test_information_timing_and_backtester_compatibility(self) -> None:
        for item in self.candidates:
            timing = item["information_timing"]
            self.assertFalse(timing["lookahead_allowed"])
            self.assertTrue(timing["prefix_invariance_required"])
            self.assertEqual(timing["execution_time"], "OPEN_T_PLUS_1")
            self.assertEqual(item["exposure_set"], [-1, 0, 1])
            self.assertEqual(item["forced_flat"]["authority"], "b34.backtester")
            self.assertFalse(item["forced_flat"]["overnight_allowed"])
        c03 = self.candidates[2]
        self.assertFalse(c03["information_timing"]["funding_estimate_as_feature_allowed"])
        self.assertFalse(c03["information_timing"]["future_or_revised_settlement_as_feature_allowed"])
        self.assertFalse(c03["information_timing"]["retroactive_settlement_feature_allowed"])
        self.assertIn("never captures", c03["entry_rule"]["fill"])

    def test_execution_is_recorded_but_forbidden_scopes_remain_false(self) -> None:
        locks = self.campaign["scope_locks"]
        for key in ("execution_performed", "backtest_runner_created", "train_result_created"):
            self.assertTrue(locks[key])
        for key in ("economic_recomputation_performed", "validation_consumed",
                    "test_consumed", "oos_consumed", "testnet_used", "live_used",
                    "real_orders_sent", "real_money_used"):
            self.assertFalse(locks[key])
        for key in ("execution_performed", "economic_recomputation_performed",
                    "validation_consumed", "test_consumed", "oos_consumed",
                    "testnet_used", "live_used", "real_orders_sent", "real_money_used"):
            self.assertFalse(self.postmortem[key])
        for candidate in self.candidates:
            auth = candidate["authorizations"]
            self.assertFalse(auth["implementation_in_current_increment_allowed"])
            self.assertFalse(auth["execution_in_current_increment_allowed"])
            for key in ("validation_allowed", "test_allowed", "oos_allowed",
                        "testnet_allowed", "live_allowed", "real_orders_allowed",
                        "real_money_allowed"):
                self.assertFalse(auth[key])

    def test_all_three_runners_and_consumed_evidence_exist(self) -> None:
        for candidate in self.candidates:
            for relative in candidate["implementation_files_planned"]:
                self.assertTrue((ROOT / relative).is_file())
        b7_evidence = ROOT / "docs/gates/b7/evidence"
        expected = [POSTMORTEM_PATH.name, "B7_CAMPAIGN_CLOSEOUT_2026-07-22.json"]
        for cid in ("C01", "C02", "C03"):
            expected += [
                f"B7_{cid}_CANDIDATE_MANIFEST_2026-07-22.json",
                f"B7_{cid}_EXACT_ONCE_LEDGER_2026-07-22.json",
                f"B7_{cid}_EXECUTION_FREEZE_2026-07-22.json",
                f"B7_{cid}_TRAIN_RESULT_2026-07-22.json",
                f"B7_{cid}_TRAIN_RESULT_2026-07-22.md",
            ]
        self.assertEqual(sorted(path.name for path in b7_evidence.iterdir()),
                         sorted(expected))

    def test_next_increment_is_closed_after_no_pass(self) -> None:
        nxt = self.campaign["next_increment"]
        self.assertEqual(nxt["only_candidate"], "NONE")
        self.assertEqual(nxt["scope"], "CAMPAIGN_CLOSED_NO_PASS")
        self.assertEqual(nxt["next_authorized_scope"], "NONE_B7_CLOSED")
        self.assertFalse(nxt["c02_before_c01_consumed_allowed"])
        self.assertFalse(nxt["c03_before_c02_consumed_allowed"])
        self.assertFalse(self.campaign["execution_policy"]["candidate_c04_allowed"])
        self.assertEqual(self.postmortem["next_increment_only"],
                         "IMPLEMENT_AND_EXECUTE_EXACTLY_ONCE_B7-C01_ON_TRAIN")
        self.assertFalse(self.postmortem["candidate_c04_allowed"])
        self.assertTrue(self.candidates[0]["authorizations"]["next_increment_single_train_run_allowed"])
        self.assertFalse(self.candidates[1]["authorizations"]["next_increment_single_train_run_allowed"])
        self.assertFalse(self.candidates[2]["authorizations"]["next_increment_single_train_run_allowed"])

    def test_current_state_roadmap_and_decision_are_coherent(self) -> None:
        current = CURRENT_STATE_PATH.read_text(encoding="utf-8")
        roadmap = ROADMAP_PATH.read_text(encoding="utf-8")
        decision = DECISION_PATH.read_text(encoding="utf-8")
        for text in (current, roadmap):
            self.assertIn("B7-ALPHA-RESEARCH-2026-01", text)
            self.assertIn("CLOSED_NO_PASS", text)
            self.assertIn("TRAIN_SCREEN_FAIL", text)
            self.assertIn("3/3", text)
            self.assertIn("B7-C03", text)
            self.assertIn("VALIDATION/TEST/OOS", text)
        self.assertIn("FROZEN_NOT_EXECUTED", decision)
        self.assertIn("0/3", decision)
        joined = "\n".join((current, roadmap, decision)).lower()
        for forbidden in ("estrategia rentable demostrada", "validation abierta",
                          "testnet autorizado", "live autorizado", "candidato c04"):
            self.assertNotIn(forbidden, joined)

    def test_v010_release_remains_immutable_and_referenced(self) -> None:
        self.assertEqual(hashlib.sha256(RELEASE_PATH.read_bytes()).hexdigest(), RELEASE_SHA256)
        campaign_release = self.campaign["release_baseline"]
        self.assertEqual(campaign_release["tag"], "v0.1.0-paper-local")
        self.assertEqual(campaign_release["state"], "RELEASED")
        self.assertTrue(campaign_release["immutable"])
        self.assertFalse(campaign_release["profitable_strategy_demonstrated"])
        for path in (CURRENT_STATE_PATH, ROADMAP_PATH, DECISION_PATH):
            self.assertIn("v0.1.0-paper-local", path.read_text(encoding="utf-8"))

    def test_canonical_manifest_contains_every_b7_freeze_artifact(self) -> None:
        manifest = load_json(ROOT / "docs/CANONICAL_DOCS.json")
        paths = {item["path"] for item in manifest["documents"]}
        expected = {
            "configs/track_b/b7_alpha_research_campaign_v1.0.json",
            "configs/track_b/b7_c01_v1.0.json",
            "configs/track_b/b7_c02_v1.0.json",
            "configs/track_b/b7_c03_v1.0.json",
            "schemas/track_b_b7_alpha_research_campaign.schema.json",
            "schemas/track_b_b7_candidate.schema.json",
            "schemas/track_b_b7_postmortem_freeze.schema.json",
            "schemas/track_b_b7_c02_result.schema.json",
            "schemas/track_b_b7_c03_result.schema.json",
            "schemas/track_b_b7_campaign_closeout.schema.json",
            "tests/test_b7_c02_shock_rejection.py",
            "tests/test_b7_c03_post_funding_unwind.py",
            "docs/gates/b7/evidence/B7_POSTMORTEM_AND_CAMPAIGN_FREEZE_2026-07-22.json",
            "docs/gates/b7/evidence/B7_CAMPAIGN_CLOSEOUT_2026-07-22.json",
            "docs/gates/b7/decisions/B7_ALPHA_RESEARCH_FREEZE_2026-07-22.md",
            "docs/gates/b7/decisions/B7_CAMPAIGN_CLOSEOUT_2026-07-22.md",
            "tests/test_b7_alpha_research_freeze.py",
        }
        self.assertTrue(expected <= paths)

    def test_campaign_closeout_is_no_pass_and_sealed(self) -> None:
        closeout = load_json(
            ROOT / "docs/gates/b7/evidence/B7_CAMPAIGN_CLOSEOUT_2026-07-22.json")
        closeout_schema = load_json(
            ROOT / "schemas/track_b_b7_campaign_closeout.schema.json")
        self.assertEqual(b2art.validate_json_schema(closeout, closeout_schema), [])
        self.assertEqual(closeout_schema["properties"]["state"]["const"], "CLOSED_NO_PASS")
        self.assertEqual(closeout["state"], "CLOSED_NO_PASS")
        self.assertEqual(closeout["budget_consumed"], 3)
        self.assertEqual(closeout["train_screen_pass"], 0)
        self.assertEqual(closeout["train_screen_fail"], 3)
        self.assertEqual(closeout["train_insufficient_activity"], 0)
        self.assertEqual(closeout["technically_invalid"], 0)
        self.assertFalse(closeout["profitable_strategy_demonstrated"])
        self.assertFalse(closeout["train_candidate_passed"])
        self.assertFalse(closeout["real_money_authorized"])
        self.assertFalse(closeout["candidate_c04_allowed"])
        self.assertEqual(closeout["next_authorized_scope"], "NONE_B7_CLOSED")
        self.assertEqual([c["candidate_id"] for c in closeout["candidates"]],
                         ["B7-C01", "B7-C02", "B7-C03"])
        self.assertTrue(all(c["final_state"] == "TRAIN_SCREEN_FAIL"
                            for c in closeout["candidates"]))
        self.assertTrue(all(c["exact_once_state"] == "CONSUMED"
                            for c in closeout["candidates"]))
        for key in ("validation_consumed", "test_consumed", "oos_consumed",
                    "testnet_used", "live_used", "real_orders_sent", "real_money_used"):
            self.assertFalse(closeout[key])

    def test_campaign_closeout_matches_frozen_result_evidence(self) -> None:
        closeout = load_json(
            ROOT / "docs/gates/b7/evidence/B7_CAMPAIGN_CLOSEOUT_2026-07-22.json")
        for c in closeout["candidates"]:
            result = load_json(ROOT / c["result_evidence"])
            self.assertEqual(c["execution_commit_sha"], result["execution_commit_sha"])
            self.assertEqual(c["candidate_fingerprint"], result["candidate_fingerprint"])
            self.assertEqual(c["reason_codes"], result["reason_codes"])
            self.assertEqual(c["btc"]["gross_return"],
                             result["metrics"]["BTCUSDT"]["gross_return"])
            self.assertEqual(c["btc"]["base_net_return"],
                             result["metrics"]["BTCUSDT"]["BASE"]["net_return"])
            self.assertEqual(c["btc"]["adverse_net_return"],
                             result["metrics"]["BTCUSDT"]["ADVERSE"]["net_return"])


if __name__ == "__main__":
    unittest.main()
