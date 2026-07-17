"""Máquina de estados G6: edges únicos, evidencia y rechazos."""
from __future__ import annotations

import unittest

from g5eval.errors import ProtocolViolation
from g5eval.v2_1.canonical import logical_hash
from g6eval import state_machine

H = "ab" * 32


class StateMachineTests(unittest.TestCase):
    def test_unique_next_edge_and_evidence(self):
        items: list[dict] = []
        state_machine.append(items, None, "G6_DRAFT",
                             {"candidate_config_sha256": H})
        with self.assertRaises(ProtocolViolation):
            state_machine.append(items, "G6_DRAFT", "G6_FROZEN",
                                 {"frozen_sha256": H,
                                  "final_config_sha256": H})
        with self.assertRaises(ProtocolViolation):
            state_machine.append(items, "G6_DRAFT", "G6_HUMAN_RATIFIED", {})
        state_machine.append(items, "G6_DRAFT", "G6_HUMAN_RATIFIED",
                             {"ratification_sha256": H})
        self.assertEqual(len(items), 2)

    def test_tampered_record_rejected(self):
        items: list[dict] = []
        state_machine.append(items, None, "G6_DRAFT",
                             {"candidate_config_sha256": H})
        items[0]["evidence"] = {"candidate_config_sha256": "ff" * 32}
        with self.assertRaises(ProtocolViolation):
            state_machine.verify_records(items)

    def test_injected_state_rejected(self):
        body = {"sequence": 0, "from_state": None, "to_state": "G6_CLOSED",
                "evidence": {"closure_sha256": H, "classification": "PASS"},
                "previous_hash": None}
        items = [{**body, "record_hash": logical_hash(body)}]
        with self.assertRaises(ProtocolViolation):
            state_machine.verify_records(items)

    def test_close_from_evaluability_requires_non_evaluable(self):
        items: list[dict] = []
        for expected, to_state, evidence in (
                (None, "G6_DRAFT", {"candidate_config_sha256": H}),
                ("G6_DRAFT", "G6_HUMAN_RATIFIED", {"ratification_sha256": H}),
                ("G6_HUMAN_RATIFIED", "G6_FROZEN",
                 {"frozen_sha256": H, "final_config_sha256": H}),
                ("G6_FROZEN", "G6_INDEPENDENT_AUDIT_PASSED",
                 {"independent_audit_sha256": H}),
                ("G6_INDEPENDENT_AUDIT_PASSED", "G6_EVALUABILITY_DIAGNOSED",
                 {"evaluability_report_sha256": H})):
            state_machine.append(items, expected, to_state, evidence)
        with self.assertRaises(ProtocolViolation):
            state_machine.append(items, "G6_EVALUABILITY_DIAGNOSED",
                                 "G6_CLOSED",
                                 {"closure_sha256": H,
                                  "classification": "PASS"})
        state_machine.append(items, "G6_EVALUABILITY_DIAGNOSED", "G6_CLOSED",
                             {"closure_sha256": H,
                              "classification": "NON_EVALUABLE"})
        with self.assertRaises(ProtocolViolation):
            state_machine.append(items, "G6_CLOSED", "G6_DRAFT",
                                 {"candidate_config_sha256": H})


if __name__ == "__main__":
    unittest.main()
