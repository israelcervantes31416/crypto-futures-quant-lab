from __future__ import annotations

import unittest
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

import numpy as np

from b26engine.governance import (
    HYPOTHESES,
    append_confirmation_2_result,
    claim_confirmation_2,
    definitions_hash,
)
from b26engine.gate import evaluate_gate
from b26engine.model import (
    COMPATIBILITY,
    CONFIRMATION_CANDIDATE,
    EXPERTS,
    HORIZONS,
    _simple_router,
    expert_contract,
)
from b26engine.regime import REGIME_INDEX
from b26engine.stats import spa_test
from b26engine.protocol import (
    ECONOMIC_PARITY_FIELDS,
    PROMOTION_CRITERIA,
    verify_confirmation_2_economic_parity,
)


class B26ExpertContractTests(unittest.TestCase):
    def test_experts_are_distinct_and_have_own_features(self):
        self.assertEqual(len(EXPERTS), 8)
        self.assertEqual(len({expert.family for expert in EXPERTS}), len(EXPERTS))
        self.assertTrue(all(expert.features for expert in EXPERTS))
        self.assertEqual(HORIZONS, (16, 32, 48, 92))
        self.assertEqual(
            CONFIRMATION_CANDIDATE, "B26-C4-ORTHOGONAL-REGIME-MOE"
        )

    def test_out_of_domain_states_have_zero_structural_weight(self):
        self.assertTrue(
            np.all(COMPATIBILITY[REGIME_INDEX["TRANSITION"]] == 0.0)
        )
        self.assertTrue(np.all(COMPATIBILITY[REGIME_INDEX["UNKNOWN"]] == 0.0))
        router = _simple_router(COMPATIBILITY)
        self.assertTrue(
            np.all(router.expert_weights[REGIME_INDEX["TRANSITION"]] == 0.0)
        )

    def test_deep_and_graph_complexity_are_explicitly_not_promoted(self):
        contract = expert_contract()
        self.assertFalse(contract["sequential_deep_model"]["promoted"])
        self.assertFalse(contract["neural_graph_model"]["promoted"])
        self.assertFalse(contract["microstructure_book_model"]["promoted"])

    def test_compatibility_mutation_is_detected_by_weights(self):
        baseline = _simple_router(COMPATIBILITY)
        mutated = COMPATIBILITY.copy()
        mutated[REGIME_INDEX["BREAKOUT"], 1] = 0.0
        changed = _simple_router(mutated)
        self.assertGreater(
            baseline.expert_weights[REGIME_INDEX["BREAKOUT"], 0, 1], 0.0
        )
        self.assertEqual(
            changed.expert_weights[REGIME_INDEX["BREAKOUT"], 0, 1], 0.0
        )


class B26GovernanceTests(unittest.TestCase):
    def test_hypotheses_are_named_unique_and_include_rejections(self):
        identifiers = [row["hypothesis_id"] for row in HYPOTHESES]
        self.assertEqual(len(identifiers), len(set(identifiers)))
        self.assertEqual(len(definitions_hash()), 64)
        decisions = " ".join(row["predecision"] for row in HYPOTHESES)
        self.assertIn("REJECT", decisions)
        confirmation = [
            row for row in HYPOTHESES if row["stage"] == "CONFIRMATION"
        ]
        self.assertEqual(len(confirmation), 1)

    def test_empty_economics_can_never_fabricate_a_pass(self):
        result = evaluate_gate(
            PROMOTION_CRITERIA,
            isolated={},
            continuous={},
            audit={"valid": False},
            calibration={},
            multiplicity={},
            stress={
                "LABEL_PERMUTATION": {"core_passed": False},
                "FUTURE_SHIFT": {"detected": False},
                "PLACEBO": {"core_passed": False},
            },
            comparisons={},
            governance={
                "sealed_splits_opened": [],
                "zero_leakage": False,
                "confirmation_claim_count": 0,
            },
        )
        self.assertEqual(result["verdict"], "B26_TRAIN_NO_PASS")
        self.assertGreater(result["checks_failed"], 20)

    def test_confirmation_two_claim_is_separate_and_exactly_once(self):
        with tempfile.TemporaryDirectory() as directory:
            claim = Path(directory) / "confirmation_2_claim.json"
            with patch(
                "b26engine.governance.CONFIRMATION_2_CLAIM_PATH", claim
            ):
                value = claim_confirmation_2("p" * 64)
                self.assertEqual(value["attempt"], 2)
                self.assertEqual(value["parent_attempt"], 1)
                with self.assertRaises(RuntimeError):
                    claim_confirmation_2("p" * 64)

    def test_confirmation_two_result_append_is_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            versioned = Path(directory) / "versioned.jsonl"
            external = Path(directory) / "external.jsonl"
            definition = (
                json.dumps(
                    {
                        "record_type": "HYPOTHESIS_DEFINITION",
                        "hypothesis_id": "B26-H12-REGIME-MOE",
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                )
                + "\n"
            )
            versioned.write_text(definition, encoding="utf-8")
            external.write_text(definition, encoding="utf-8")
            result = {
                "finished_utc": "2026-07-29T00:00:00Z",
                "classification": "B26_TRAIN_NO_PASS",
            }
            with (
                patch(
                    "b26engine.governance.CONFIRMATION_2_VERSIONED_REGISTRY",
                    versioned,
                ),
                patch(
                    "b26engine.governance.CONFIRMATION_2_EXTERNAL_REGISTRY",
                    external,
                ),
            ):
                append_confirmation_2_result(result)
                append_confirmation_2_result(result)
            rows = [
                json.loads(line)
                for line in versioned.read_text().splitlines()
            ]
            self.assertEqual(
                sum(
                    row["record_type"] == "CONFIRMATION_RESULT"
                    for row in rows
                ),
                1,
            )
            self.assertEqual(versioned.read_bytes(), external.read_bytes())

    def test_confirmation_two_economic_parity_is_byte_strict(self):
        parent = {
            field: {"field": field} for field in ECONOMIC_PARITY_FIELDS
        }
        parent["dataset"] = {
            "b26_data_contract_sha256": "data",
            "sealed_splits_opened": [],
        }
        payload = json.loads(json.dumps(parent))
        with (
            patch(
                "b26engine.protocol.load_protocol_freeze",
                return_value=parent,
            ),
            patch(
                "b26engine.protocol.data_contract_hash",
                return_value="data",
            ),
        ):
            verify_confirmation_2_economic_parity(payload)
            payload["risk"]["field"] = "changed"
            with self.assertRaises(RuntimeError):
                verify_confirmation_2_economic_parity(payload)


class B26SPATests(unittest.TestCase):
    def test_spa_rejects_when_one_registered_trial_has_stable_edge(self):
        generator = np.random.default_rng(7)
        periods = 600
        performance = generator.normal(0.0, 1.0, size=(periods, 4))
        performance[:, 2] += 0.35
        result = spa_test(performance, block=10, resamples=400, seed=11)
        self.assertLess(result["p_value"], 0.05)
        self.assertEqual(result["trials"], 4)

    def test_spa_is_deterministic(self):
        generator = np.random.default_rng(8)
        performance = generator.normal(0.0, 1.0, size=(300, 3))
        first = spa_test(performance, block=10, resamples=100, seed=9)
        second = spa_test(performance, block=10, resamples=100, seed=9)
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
