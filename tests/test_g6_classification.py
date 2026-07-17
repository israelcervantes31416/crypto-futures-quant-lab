"""Mapa cerrado de clasificación G6 y bloqueo de test/G7."""
from __future__ import annotations

import unittest

from g5eval.errors import ProtocolViolation
from g6eval import protocol
from g6eval.classification import D27_TO_G6, classify_g6
from g6eval.evaluability import EvaluabilityReport
from g6eval.guards import g7_remains_blocked


def report(blocks: int) -> EvaluabilityReport:
    satisfied = blocks >= protocol.MIN_COMPLETE_BLOCKS
    return EvaluabilityReport(
        evaluable_blocks=blocks, required_blocks=protocol.MIN_COMPLETE_BLOCKS,
        verdict="EVALUABILITY_SATISFIED" if satisfied else "NON_EVALUABLE",
        covered_intervals=0, uncovered_intervals=0,
        reasons=() if satisfied else ("insufficient blocks",))


class ClassificationMapTests(unittest.TestCase):
    def test_threshold_table_is_closed(self):
        self.assertEqual(set(D27_TO_G6), {"POSITIVE", "NEGATIVE",
                                          "INCONCLUSIVE"})
        self.assertEqual(set(D27_TO_G6.values()) | {"NON_EVALUABLE"},
                         set(protocol.CLASSIFICATIONS))
        with self.assertRaises(ProtocolViolation):
            classify_g6(report(12), "SHARPE_GOOD")

    def test_primary_metric_matches_v21_rule(self):
        self.assertEqual(classify_g6(report(12), "POSITIVE").classification,
                         "PASS")
        self.assertEqual(classify_g6(report(12), "NEGATIVE").classification,
                         "FAIL")
        self.assertEqual(classify_g6(report(12), "INCONCLUSIVE").classification,
                         "INCONCLUSIVE")

    def test_fail_blocks_test_and_g7(self):
        outcome = classify_g6(report(12), "NEGATIVE")
        self.assertFalse(outcome.test_opening_permitted)
        self.assertTrue(outcome.g7_blocked)
        self.assertTrue(outcome.closes_gate)

    def test_inconclusive_blocks_test_and_g7(self):
        outcome = classify_g6(report(12), "INCONCLUSIVE")
        self.assertFalse(outcome.test_opening_permitted)
        self.assertTrue(outcome.g7_blocked)

    def test_non_evaluable_blocks_everything(self):
        outcome = classify_g6(report(11))
        self.assertEqual(outcome.classification, "NON_EVALUABLE")
        self.assertFalse(outcome.test_opening_permitted)
        self.assertTrue(outcome.g7_blocked)

    def test_invalid_experiment_is_non_evaluable(self):
        outcome = classify_g6(report(12), "POSITIVE", experiment_valid=False)
        self.assertEqual(outcome.classification, "NON_EVALUABLE")

    def test_pass_does_not_open_g7_automatically(self):
        outcome = classify_g6(report(12), "POSITIVE")
        self.assertTrue(outcome.test_opening_permitted)
        # PASS sin auditoría post-resultado válida sigue bloqueando G7; con
        # auditoría válida solo queda pendiente de mandato humano, nunca
        # autorizado por el motor.
        self.assertTrue(g7_remains_blocked("PASS", post_result_audit_valid=False))
        self.assertFalse(g7_remains_blocked("PASS", post_result_audit_valid=True))
        for classification in ("FAIL", "INCONCLUSIVE", "NON_EVALUABLE"):
            self.assertTrue(g7_remains_blocked(
                classification, post_result_audit_valid=True))


if __name__ == "__main__":
    unittest.main()
