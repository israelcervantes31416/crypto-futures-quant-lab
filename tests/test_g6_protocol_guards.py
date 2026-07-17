"""Pines del contrato G6, linaje G5 inmutable, anti-tuning y gate G7."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from g5eval.errors import GateBlockedG5 as GateBlockedG6
from g5eval.errors import ProtocolViolation
from g6eval import protocol
from g6eval.guards import (assert_g7_never_auto, assert_hard_blocks,
                           assert_no_adaptive_change, verify_human_act)

ROOT = Path(__file__).resolve().parents[1]


class FrozenPinsTests(unittest.TestCase):
    def test_objective_is_d27_only(self):
        config = protocol.verify_frozen(ROOT)
        self.assertEqual(config["objective"]["authority"], "D-27_ONLY")
        self.assertEqual(
            config["objective"]["estimand"],
            "arithmetic_mean_of_nonoverlapping_30d_simple_net_portfolio_returns_vs_FLAT_zero")

    def test_v21_hashes_pinned_and_n1_untouched(self):
        config = protocol.verify_frozen(ROOT)
        lineage = config["g5_lineage"]
        self.assertEqual(lineage["frozen_v2_1_sha256"],
                         protocol.G5_FROZEN_V2_1_SHA256)
        self.assertEqual(lineage["g5_trial_id"], protocol.G5_TRIAL_ID)
        self.assertFalse(lineage["n1_reused"])
        g5 = json.loads((ROOT / "docs/gates/g5/G5_STATUS.json")
                        .read_text("utf-8"))
        self.assertTrue(g5["g5_closed"])
        self.assertEqual(g5["selection_trial_budget_remaining"], 0)
        self.assertEqual(g5["v2_1_result_manifest_sha256"],
                         protocol.G5_RESULT_MANIFEST_SHA256)

    def test_status_keeps_gate_unauthorized(self):
        status = protocol.load_status(ROOT)
        self.assertFalse(status["g6_authorized"])
        self.assertFalse(status["validation_open"])
        self.assertTrue(status["test_final_locked"])
        assert_g7_never_auto(status)
        assert_hard_blocks(status)


class GuardTests(unittest.TestCase):
    def test_adaptive_selection_fails_closed(self):
        frozen = {"band": "0.0022", "blocks": 12}
        assert_no_adaptive_change(frozen, dict(frozen))
        with self.assertRaises(GateBlockedG6):
            assert_no_adaptive_change(frozen, {"band": "0.0021", "blocks": 12})

    def test_g7_never_auto_authorized(self):
        with self.assertRaises(GateBlockedG6):
            assert_g7_never_auto({"g7_authorized": True})
        with self.assertRaises(GateBlockedG6):
            assert_g7_never_auto({})

    def test_hard_blocks_immutable(self):
        for key in ("testnet_authorized", "live_authorized",
                    "real_money_authorized"):
            status = {"testnet_authorized": False, "live_authorized": False,
                      "real_money_authorized": False}
            status[key] = True
            with self.assertRaises(GateBlockedG6):
                assert_hard_blocks(status)

    def test_every_human_act_is_verified_artifact(self):
        digest = "ab" * 32
        self.assertEqual(
            verify_human_act({"authority": "USER", "act_sha256": digest}),
            digest)
        with self.assertRaises(GateBlockedG6):
            verify_human_act({"authority": "agent", "act_sha256": digest})
        with self.assertRaises(GateBlockedG6):
            verify_human_act({"authority": "USER", "act_sha256": "READY"})

    def test_frozen_tamper_detection(self):
        import g6eval.protocol as p
        original = p.FROZEN_SHA256
        try:
            p.FROZEN_SHA256 = "00" * 32
            with self.assertRaises(ProtocolViolation):
                p.verify_frozen(ROOT)
        finally:
            p.FROZEN_SHA256 = original


if __name__ == "__main__":
    unittest.main()
