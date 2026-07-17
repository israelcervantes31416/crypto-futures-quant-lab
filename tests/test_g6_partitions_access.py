"""Particiones G6 deny-by-default y apertura de test solo con attestation."""
from __future__ import annotations

import unittest

from g5eval.errors import GateBlockedG5 as GateBlockedG6
from g6eval import protocol
from g6eval.data_access import G6PartitionGuard
from g6eval.guards import (TestOpeningAttestation,
                           verify_test_opening_attestation)

DIGEST = "ab" * 32


def attestation(**overrides) -> TestOpeningAttestation:
    base = dict(
        validation_classification="PASS", evaluable_blocks=12,
        frozen_sha256=protocol.FROZEN_SHA256,
        final_config_sha256=protocol.FINAL_CONFIG_SHA256,
        audit_blocker_count=0, audit_material_count=0,
        early_test_access_count=0, adaptive_tuning_detected=False,
        human_act_sha256=DIGEST, timestamp_utc="2026-07-16T00:00:00Z",
        opening_log_path="docs/gates/g6/openings/log.jsonl")
    base.update(overrides)
    return TestOpeningAttestation(**base)


class PartitionGuardTests(unittest.TestCase):
    def test_default_deny_without_phase(self):
        guard = G6PartitionGuard()
        for partition in ("validation", "test", "metadata_only"):
            with self.assertRaises(GateBlockedG6):
                guard.check(partition)
        self.assertTrue(all(r["decision"] == "DENY"
                            for r in guard.log.records))

    def test_phase_a_cannot_touch_validation_or_test(self):
        guard = G6PartitionGuard()
        guard.enter_phase("A")
        guard.check("metadata_only")
        for partition in ("validation", "test"):
            with self.assertRaises(GateBlockedG6):
                guard.check(partition)

    def test_phase_b_cannot_touch_test(self):
        guard = G6PartitionGuard()
        guard.enter_phase("B")
        guard.check("validation")
        with self.assertRaises(GateBlockedG6):
            guard.check("test")

    def test_test_inaccessible_without_attestation(self):
        guard = G6PartitionGuard()
        with self.assertRaises(GateBlockedG6):
            guard.enter_phase("C")
        with self.assertRaises(GateBlockedG6):
            guard.check("test")

    def test_caller_truthy_flag_cannot_bypass_verification(self):
        # G6E-m01: el guard verifica internamente; un truthy arbitrario no es
        # una attestation canónica y se rechaza aunque el llamador "afirme".
        guard = G6PartitionGuard()
        with self.assertRaises(GateBlockedG6):
            guard.enter_phase("C", test_attestation=True)
        with self.assertRaises(GateBlockedG6):
            guard.enter_phase("C", test_attestation={"valid": True})
        self.assertTrue(all(r["decision"] == "DENY"
                            for r in guard.log.records))

    def test_tampered_attestation_hash_rejected_internally(self):
        guard = G6PartitionGuard()
        with self.assertRaises(GateBlockedG6):
            guard.enter_phase("C",
                              test_attestation=attestation(
                                  frozen_sha256="00" * 32))
        with self.assertRaises(GateBlockedG6):
            guard.enter_phase("C",
                              test_attestation=attestation(
                                  human_act_sha256="not-a-hash"))
        with self.assertRaises(GateBlockedG6):
            guard.check("test")

    def test_test_accessible_only_with_complete_attestation(self):
        att = attestation()
        verify_test_opening_attestation(att)
        guard = G6PartitionGuard()
        guard.enter_phase("C", test_attestation=att)
        guard.check("test")
        self.assertEqual(guard.log.records[-1]["decision"], "ALLOW")

    def test_failed_attestation_leaves_budgets_and_state_untouched(self):
        import json
        import tempfile
        from pathlib import Path
        from g5eval.v2_1.canonical import canonical_bytes
        from g6eval.registry import G6Control
        from tests.test_g6_registry import advance
        with tempfile.TemporaryDirectory() as tmp:
            control = G6Control(Path(tmp))
            advance(control, "G6_TEST_OPEN_AUTHORIZED")
            before = canonical_bytes(control.verify())
            guard = G6PartitionGuard()
            with self.assertRaises(GateBlockedG6):
                guard.enter_phase("C",
                                  test_attestation=attestation(
                                      audit_material_count=1))
            self.assertEqual(canonical_bytes(control.verify()), before)
            self.assertEqual(control.budget_remaining("validation"), 1)
            self.assertEqual(control.budget_remaining("test_opening"), 1)


class AttestationTests(unittest.TestCase):
    def test_every_precondition_is_mandatory(self):
        failures = (
            dict(validation_classification="INCONCLUSIVE"),
            dict(validation_classification="FAIL"),
            dict(evaluable_blocks=11),
            dict(frozen_sha256="00" * 32),
            dict(final_config_sha256="00" * 32),
            dict(audit_blocker_count=1),
            dict(audit_material_count=1),
            dict(early_test_access_count=1),
            dict(adaptive_tuning_detected=True),
            dict(human_act_sha256=""),
            dict(timestamp_utc=""),
            dict(opening_log_path=""),
        )
        for overrides in failures:
            with self.assertRaises(GateBlockedG6, msg=overrides):
                verify_test_opening_attestation(attestation(**overrides))


if __name__ == "__main__":
    unittest.main()
