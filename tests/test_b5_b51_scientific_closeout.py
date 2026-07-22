"""Focused coherence guards for the evidence-only B5/B5.1 closeout."""
from __future__ import annotations

import json
import re
import unittest
from collections import Counter
from decimal import Decimal
from pathlib import Path

from b2data import artifacts as b2art


ROOT = Path(__file__).resolve().parents[1]
CLOSEOUT_PATH = ROOT / "docs/gates/b5/evidence/B5_B51_SCIENTIFIC_CLOSEOUT_2026-07-22.json"
SCHEMA_PATH = ROOT / "schemas/track_b_b5_b51_scientific_closeout.schema.json"
DECISION_PATH = ROOT / "docs/gates/b5/decisions/B5_B51_SCIENTIFIC_CLOSEOUT_2026-07-22.md"
CURRENT_PATH = ROOT / "docs/core/CURRENT_STATE.md"
ROADMAP_PATH = ROOT / "docs/roadmap/INTRADAY_AUTOMATION_ROADMAP.md"
ALLOWED_REASONS = {
    "NEGATIVE_GROSS_RETURN", "BASE_NET_NOT_POSITIVE",
    "ADVERSE_NET_NOT_POSITIVE", "INSUFFICIENT_ENTRIES",
    "INSUFFICIENT_ACTIVE_DAYS", "EXCESS_ENTRIES", "EXCESS_TURNOVER",
    "BASE_MAX_DRAWDOWN_EXCEEDED", "TECHNICAL_INVALIDITY",
    "NO_RECORDED_METRIC",
}


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


class MachineReadableCloseoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.closeout = load_json(CLOSEOUT_PATH)
        cls.schema = load_json(SCHEMA_PATH)
        cls.candidates = cls.closeout["candidates"]

    def test_json_validates_against_fail_closed_schema(self):
        self.assertEqual(b2art.validate_json_schema(self.closeout, self.schema), [])
        self.assertEqual(self.schema["const"], self.closeout)

    def test_exact_candidate_and_state_counts(self):
        self.assertEqual(len(self.candidates), 9)
        ids = [item["candidate_id"] for item in self.candidates]
        self.assertEqual(len(ids), len(set(ids)))
        campaigns = Counter(item["campaign_id"] for item in self.candidates)
        self.assertEqual(campaigns, {"B5": 6, "B5.1-RAPID-2026-01": 3})
        states = Counter(item["final_state"] for item in self.candidates)
        self.assertEqual(states["TRAIN_SCREEN_FAIL"], 7)
        self.assertEqual(states["TRAIN_INSUFFICIENT_ACTIVITY"], 2)
        self.assertEqual(states["TRAIN_SCREEN_PASS"], 0)
        self.assertEqual(states["TECHNICALLY_INVALID"], 0)
        self.assertEqual(self.closeout["train_screen_fail"], 7)
        self.assertEqual(self.closeout["train_insufficient_activity"], 2)
        self.assertEqual(self.closeout["train_screen_pass"], 0)

    def test_budgets_are_fully_consumed_without_pass(self):
        campaigns = {item["campaign_id"]: item for item in self.closeout["campaigns"]}
        self.assertEqual((campaigns["B5"]["budget_consumed"],
                          campaigns["B5"]["budget_total"]), (6, 6))
        self.assertEqual((campaigns["B5.1-RAPID-2026-01"]["budget_consumed"],
                          campaigns["B5.1-RAPID-2026-01"]["budget_total"]), (3, 3))
        self.assertEqual({item["state"] for item in campaigns.values()}, {"CLOSED_NO_PASS"})
        self.assertFalse(campaigns["B5.1-RAPID-2026-01"]["independent_train_evidence"])

    def test_oos_flags_sources_and_hashes_are_closed(self):
        sha1 = re.compile(r"^[0-9a-f]{40}$")
        sha256 = re.compile(r"^[0-9a-f]{64}$")
        for item in self.candidates:
            self.assertFalse(item["validation_consumed"])
            self.assertFalse(item["test_consumed"])
            self.assertFalse(item["oos_consumed"])
            self.assertTrue((ROOT / item["evidence_path"]).is_file())
            if item["execution_commit_sha"] is not None:
                self.assertRegex(item["execution_commit_sha"], sha1)
            self.assertRegex(item["candidate_manifest_sha256"], sha256)
        self.assertFalse(self.closeout["validation_consumed"])
        self.assertFalse(self.closeout["test_consumed"])
        self.assertFalse(self.closeout["oos_consumed"])
        self.assertTrue(self.closeout["generated_from_canonical_evidence_only"])
        self.assertFalse(self.closeout["economic_recomputation_performed"])

    def test_rejection_reasons_use_only_enum(self):
        used = {reason for item in self.candidates for reason in item["rejection_reasons"]}
        self.assertTrue(used <= ALLOWED_REASONS)
        self.assertNotIn("TECHNICAL_INVALIDITY", used)
        by_id = {item["candidate_id"]: item for item in self.candidates}
        self.assertEqual(by_id["B51-C02-FLOW-ABSORPTION"]["rejection_reasons"],
                         ["INSUFFICIENT_ENTRIES", "INSUFFICIENT_ACTIVE_DAYS"])

    def test_favorable_eth_replication_never_overrides_btc(self):
        by_id = {item["candidate_id"]: item for item in self.candidates}
        for candidate_id in ("B5-C05-LOG15-WF4H-COST20",
                             "B51-C03-OPENING-RANGE-FLOW"):
            item = by_id[candidate_id]
            self.assertGreater(Decimal(item["base_net_return_eth"]), Decimal("0"))
            self.assertGreater(Decimal(item["adverse_net_return_eth"]), Decimal("0"))
            self.assertEqual(item["decisive_symbol"], "BTCUSDT")
            self.assertFalse(item["replication_decides"])
            self.assertNotEqual(item["final_state"], "TRAIN_SCREEN_PASS")

    def test_next_scope_is_paper_local_only(self):
        self.assertEqual(self.closeout["next_authorized_scope"], "B6_PAPER_LOCAL_ONLY")
        self.assertFalse(self.closeout["new_strategy_authorized"])
        self.assertFalse(self.closeout["retuning_authorized"])
        self.assertFalse(self.closeout["b6_implementation_performed"])
        constraints = self.closeout["next_scope_constraints"]
        self.assertTrue(constraints["public_data_only"])
        self.assertTrue(constraints["simulated_orders_only"])
        for key in ("testnet_allowed", "shadow_allowed", "live_allowed",
                    "real_orders_allowed", "real_money_allowed"):
            self.assertFalse(constraints[key])


class CanonicalNarrativeCoherenceTests(unittest.TestCase):
    def test_current_state_and_roadmap_match_closeout(self):
        current = CURRENT_PATH.read_text(encoding="utf-8")
        roadmap = ROADMAP_PATH.read_text(encoding="utf-8")
        for text in (current, roadmap):
            self.assertIn("CLOSED_NO_PASS", text)
            self.assertIn("9 candidatos", text)
            self.assertIn("VALIDATION/TEST/OOS", text)
            # B6 paper local quedó implementado y COMPLETE tras el cierre B5/B5.1;
            # testnet permanece explícitamente bloqueado y no implica rentabilidad.
            self.assertIn("B6 PAPER LOCAL v1 COMPLETE", text)
        self.assertIn("TESTNET", roadmap.upper())
        self.assertIn("testnet", current.lower())

    def test_active_closeout_documents_do_not_open_forbidden_scopes(self):
        texts = [path.read_text(encoding="utf-8") for path in
                 (DECISION_PATH, CURRENT_PATH, ROADMAP_PATH)]
        joined = "\n".join(texts).lower()
        for forbidden in ("validation abierta", "validation open",
                          "nueva estrategia autorizada", "testnet autorizado",
                          "live autorizado", "dinero real autorizado"):
            self.assertNotIn(forbidden, joined)
        self.assertIn("testnet", joined)
        self.assertIn("bloquead", joined)


if __name__ == "__main__":
    unittest.main()
