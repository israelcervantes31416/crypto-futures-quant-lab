import unittest
from pathlib import Path

from b20bot import b21_stress as stress


class B21StressContractTests(unittest.TestCase):
    def test_final_stress_contract(self):
        self.assertEqual(stress.LEVEL_EVENTS["full"], 120_000)
        self.assertLess(
            stress.LEVEL_EVENTS["quick"],
            stress.LEVEL_EVENTS["medium"])
        self.assertLess(
            stress.LEVEL_EVENTS["medium"],
            stress.LEVEL_EVENTS["full"])

    def test_stress_is_not_alpha(self):
        source = Path(stress.__file__).read_text(encoding="utf-8")
        self.assertIn('"economic_evidence_credit": False', source)
        self.assertIn(
            '"profitable_strategy_demonstrated": False', source)

    def test_required_failure_probes_present(self):
        source = Path(stress.__file__).read_text(encoding="utf-8")
        for token in (
                "tamper_blocked", "sequence_gap_blocked",
                "partial_final_record_ignored",
                "checkpoint_recovery_exact_once",
                "prohibited_execution_surfaces_absent"):
            self.assertIn(token, source)


if __name__ == "__main__":
    unittest.main()
