"""Focused guards for the TRAIN-only B25-to-B26 attribution driver."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from b26engine import model
from scripts import b25_b26_attribution as attribution


class B25B26AttributionTests(unittest.TestCase):
    def test_preregistration_explicitly_hashes_b26_replay(self):
        preregistration = json.loads(
            attribution.DEFAULT_PREREGISTRATION.read_text(encoding="utf-8")
        )
        self.assertIn(
            "b26engine/replay.py",
            preregistration["economic_source_sha256"],
        )
        self.assertEqual(
            preregistration["scope"]["split"],
            "TRAIN",
        )
        for key in (
            "validation_opened",
            "test_opened",
            "oos_opened",
            "shadow_trading",
            "demo",
            "order_transmission",
            "real_money",
            "new_models",
            "new_sleeves",
        ):
            self.assertFalse(preregistration["scope"][key])

    def test_every_preregistered_comparison_names_one_factor_or_block(self):
        preregistration = json.loads(
            attribution.DEFAULT_PREREGISTRATION.read_text(encoding="utf-8")
        )
        comparisons = preregistration["comparisons"]
        self.assertEqual(
            len({row["comparison"] for row in comparisons}),
            len(comparisons),
        )
        for row in comparisons:
            self.assertTrue(row["control"])
            self.assertTrue(row["treatment"])
            self.assertTrue(row["only_modified_factor_or_block"])

    def test_classification_contract(self):
        self.assertEqual(
            attribution._classification(1.0),
            "ECONOMICALLY_HELPFUL",
        )
        self.assertEqual(
            attribution._classification(-1.0),
            "ECONOMICALLY_HARMFUL",
        )
        self.assertEqual(
            attribution._classification(0.01),
            "ECONOMICALLY_NEUTRAL",
        )
        self.assertEqual(
            attribution._classification(float("nan")),
            "INCONCLUSIVE",
        )

    def test_no_hazards_returns_unit_survival(self):
        shape = (3, 2)
        hazards = attribution._no_hazards(
            stop_probability=np.full(shape, 0.5)
        )
        np.testing.assert_array_equal(hazards.survival, np.ones(shape))
        for value in (
            hazards.stop_first,
            hazards.edge_decay_first,
            hazards.regime_break_first,
            hazards.liquidity_break_first,
            hazards.time_cap_first,
        ):
            np.testing.assert_array_equal(value, np.zeros(shape))

    def test_diagnostic_samples_respect_fold_availability(self):
        class Forecasts:
            pass

        forecasts = Forecasts()
        forecasts.mu = np.full((4, 8, 4), np.nan)
        forecasts.mu[0, 7, :3] = 1.0
        outcomes = np.full((4, 4), np.nan)
        outcomes[0, :2] = 1.0
        self.assertEqual(
            attribution._diagnostic_samples(
                forecasts,
                outcomes,
                expert_index=7,
            ),
            2,
        )
        self.assertEqual(
            attribution._diagnostic_samples(
                forecasts,
                outcomes,
                expert_index=7,
                horizon_index=0,
            ),
            2,
        )
        self.assertEqual(
            attribution._diagnostic_samples(
                forecasts,
                outcomes,
                expert_index=6,
            ),
            0,
        )

    def test_one_horizon_router_keeps_only_registered_horizon(self):
        router = attribution._one_horizon_router(model, 3)
        active = model.COMPATIBILITY[:, 0] > 0.0
        np.testing.assert_array_equal(
            router.horizon_weights[active, 3],
            np.ones(int(active.sum())),
        )
        np.testing.assert_array_equal(
            router.horizon_weights[:, :3],
            np.zeros((len(model.REGIMES), 3)),
        )

    def test_diagnostic_router_scope_is_in_memory_and_restored(self):
        original_ids = model.VARIANT_IDS
        baseline = model._simple_router(model.COMPATIBILITY)

        def frozen_routers(inner, outcomes, costs, regimes):
            return {
                name: baseline for name in attribution.FROZEN_VARIANTS
            }, {"source": "synthetic"}

        with patch.object(model, "_router_variants", frozen_routers):
            with attribution._diagnostic_router_scope(model):
                self.assertEqual(
                    model.VARIANT_IDS,
                    (*original_ids, *attribution.DIAGNOSTIC_MODEL_VARIANTS),
                )
                variants, diagnostics = model._router_variants(
                    None, None, None, None
                )
                self.assertIn(attribution.CORE_SIMPLE, variants)
                self.assertIn("ATTR-EXPERT-E8", variants)
                self.assertIn("ATTR-E1-H92", variants)
                self.assertEqual(
                    diagnostics["source"],
                    "synthetic",
                )
            self.assertEqual(model.VARIANT_IDS, original_ids)
            self.assertIs(model._router_variants, frozen_routers)

    def test_flat_bundle_has_no_available_signal(self):
        from types import SimpleNamespace

        source = SimpleNamespace(
            mu=np.ones((3, 2), dtype=np.float32),
            se_mu=np.ones((3, 2), dtype=np.float32),
            sigma=np.ones((3, 2), dtype=np.float32),
            horizon_bars={0: 92},
            laws={0: object()},
            folds=(),
            diagnostics={"candidate_id": "SOURCE"},
        )
        flat = attribution._flat_bundle(source)
        self.assertFalse(np.isfinite(flat.mu).any())
        self.assertFalse(np.isfinite(flat.se_mu).any())
        self.assertFalse(np.isfinite(flat.sigma).any())
        self.assertEqual(flat.laws, {})

    def test_output_directory_inside_repository_is_rejected(self):
        path = attribution.REPO_ROOT / "forbidden-attribution-output"
        with self.assertRaises(attribution.AttributionError):
            attribution._safe_external_output(path)

    def test_empty_external_output_directory_is_allowed(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "run"
            self.assertEqual(
                attribution._safe_external_output(path),
                path.resolve(),
            )

    def test_runtime_split_accepts_causal_warmup_plus_train(self):
        attribution._assert_train_runtime_split("TRAIN")
        attribution._assert_train_runtime_split("WARMUP+TRAIN")
        with self.assertRaises(attribution.AttributionError):
            attribution._assert_train_runtime_split("VALIDATION")
        with self.assertRaises(attribution.AttributionError):
            attribution._assert_train_runtime_split("TEST")

    def test_b25_reproduction_accepts_only_protocol_metadata_drift(self):
        report = {
            "verdict": "B25_REPRODUCED_WITH_DIFFERENCES",
            "difference_count": 1,
            "differences": [
                {
                    "path": "protocol_sha256",
                    "canonical": "a",
                    "reproduced": "b",
                }
            ],
            "terminal_evidence": {"unchanged": True},
        }
        payload = {"selected_candidate": "B25-H4-HIERARCHICAL-FULL"}
        with patch.object(
            attribution.subprocess,
            "run",
        ), patch.object(
            attribution,
            "_load_json",
            side_effect=(report, payload),
        ):
            accepted, observed = attribution._run_b25_reproduction(
                Path("unused"), label="synthetic"
            )
        self.assertIs(observed, payload)
        self.assertTrue(
            accepted["attribution_acceptance"]["accepted"]
        )

    def test_b25_reproduction_rejects_any_economic_difference(self):
        report = {
            "verdict": "B25_REPRODUCED_WITH_DIFFERENCES",
            "difference_count": 1,
            "differences": [
                {
                    "path": "trials.B25.isolated.net_pnl_usdt",
                    "canonical": 1.0,
                    "reproduced": 2.0,
                }
            ],
            "terminal_evidence": {"unchanged": True},
        }
        with patch.object(
            attribution.subprocess,
            "run",
        ), patch.object(
            attribution,
            "_load_json",
            side_effect=(report, {}),
        ):
            with self.assertRaises(attribution.AttributionError):
                attribution._run_b25_reproduction(
                    Path("unused"), label="synthetic"
                )


if __name__ == "__main__":
    unittest.main()
