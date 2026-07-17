"""Presupuestos G6 atómicos e independientes, y aislamiento sintético."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from g5eval.errors import GateBlockedG5 as GateBlockedG6
from g5eval.errors import ProtocolViolation
from g6eval import protocol
from g6eval.registry import CONTROL_REL, G6Control

ROOT = Path(__file__).resolve().parents[1]
DIGEST = "cd" * 32
H = "ee" * 32


def advance(control: G6Control, upto: str) -> None:
    steps = [
        (None, "G6_DRAFT", {"candidate_config_sha256": H}),
        ("G6_DRAFT", "G6_HUMAN_RATIFIED", {"ratification_sha256": H}),
        ("G6_HUMAN_RATIFIED", "G6_FROZEN",
         {"frozen_sha256": H, "final_config_sha256": H}),
        ("G6_FROZEN", "G6_INDEPENDENT_AUDIT_PASSED",
         {"independent_audit_sha256": H}),
        ("G6_INDEPENDENT_AUDIT_PASSED", "G6_EVALUABILITY_DIAGNOSED",
         {"evaluability_report_sha256": H}),
        ("G6_EVALUABILITY_DIAGNOSED", "G6_VALIDATION_AUTHORIZED",
         {"validation_authorization_sha256": H}),
        ("G6_VALIDATION_AUTHORIZED", "G6_VALIDATION_EXECUTED",
         {"validation_result_manifest_sha256": H}),
        ("G6_VALIDATION_EXECUTED", "G6_RESULTS_AUDITED",
         {"post_result_audit_sha256": H}),
        ("G6_RESULTS_AUDITED", "G6_TEST_OPEN_AUTHORIZED",
         {"test_opening_attestation_sha256": H}),
    ]
    for expected, to_state, evidence in steps:
        control.transition(expected, to_state, evidence)
        if to_state == upto:
            return


class BudgetTests(unittest.TestCase):
    def control(self, tmp: str) -> G6Control:
        return G6Control(Path(tmp))

    def test_budgets_atomic_and_single_use(self):
        with tempfile.TemporaryDirectory() as tmp:
            control = self.control(tmp)
            advance(control, "G6_VALIDATION_AUTHORIZED")
            self.assertEqual(control.budget_remaining("validation"), 1)
            record = control.reserve("validation", human_act_sha256=DIGEST)
            self.assertEqual((record.budget_before, record.budget_after), (1, 0))
            self.assertEqual(control.budget_remaining("validation"), 0)
            with self.assertRaises(ProtocolViolation):
                control.reserve("validation", human_act_sha256=DIGEST)

    def test_budgets_are_independent(self):
        with tempfile.TemporaryDirectory() as tmp:
            control = self.control(tmp)
            advance(control, "G6_VALIDATION_AUTHORIZED")
            control.reserve("validation", human_act_sha256=DIGEST)
            # consumir validation no toca test_opening…
            self.assertEqual(control.budget_remaining("test_opening"), 1)
            # …y test_opening sigue gateado por su propio estado.
            with self.assertRaises(GateBlockedG6):
                control.reserve("test_opening", human_act_sha256=DIGEST)

    def test_reserve_requires_gate_state_and_human_act(self):
        with tempfile.TemporaryDirectory() as tmp:
            control = self.control(tmp)
            advance(control, "G6_EVALUABILITY_DIAGNOSED")
            with self.assertRaises(GateBlockedG6):
                control.reserve("validation", human_act_sha256=DIGEST)
            advance_from = control.state()
            self.assertEqual(advance_from, "G6_EVALUABILITY_DIAGNOSED")
            control.transition("G6_EVALUABILITY_DIAGNOSED",
                               "G6_VALIDATION_AUTHORIZED",
                               {"validation_authorization_sha256": H})
            with self.assertRaises(ProtocolViolation):
                control.reserve("validation", human_act_sha256="bad")

    def test_non_evaluable_path_consumes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            control = self.control(tmp)
            advance(control, "G6_EVALUABILITY_DIAGNOSED")
            control.transition("G6_EVALUABILITY_DIAGNOSED", "G6_CLOSED",
                               {"closure_sha256": H,
                                "classification": "NON_EVALUABLE"})
            self.assertEqual(control.budget_remaining("validation"), 1)
            self.assertEqual(control.budget_remaining("test_opening"), 1)

    def test_real_root_control_is_fail_closed_and_untouched(self):
        # G6 no está autorizado (intento previo invalidado): instanciar el
        # control sobre la raíz real es fail-closed. El control.json histórico
        # puede existir como artefacto preservado, pero no puede operarse ni
        # los presupuestos del status pueden decrementarse.
        with self.assertRaises(GateBlockedG6):
            G6Control(ROOT)
        status = json.loads((ROOT / protocol.STATUS_REL).read_text("utf-8"))
        budget = status["budget"]
        self.assertEqual(budget["validation_budget_remaining"], 1)
        self.assertEqual(budget["test_opening_budget_remaining"], 1)
        self.assertFalse(budget["validation_reserved"])
        self.assertFalse(budget["test_opening_reserved"])

    def test_synthetic_repetition_does_not_mutate_real_state(self):
        before = (ROOT / protocol.STATUS_REL).read_bytes()
        control_before = ((ROOT / CONTROL_REL).read_bytes()
                          if (ROOT / CONTROL_REL).exists() else None)
        for _ in range(2):
            with tempfile.TemporaryDirectory() as tmp:
                control = self.control(tmp)
                advance(control, "G6_VALIDATION_AUTHORIZED")
                control.reserve("validation", human_act_sha256=DIGEST)
        self.assertEqual((ROOT / protocol.STATUS_REL).read_bytes(), before)
        control_after = ((ROOT / CONTROL_REL).read_bytes()
                         if (ROOT / CONTROL_REL).exists() else None)
        self.assertEqual(control_after, control_before)


if __name__ == "__main__":
    unittest.main()
