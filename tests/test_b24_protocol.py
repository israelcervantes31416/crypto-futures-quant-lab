import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from b24alpha.campaign import B24CampaignError, claim_train_attempt
from b24alpha.forecast import build_folds, forward_return
from b24alpha.panel import Panel
from b24alpha.protocol import (
    CANDIDATES,
    protocol_payload,
    verify_frozen_code_hashes,
    verify_protocol,
)


def multiyear_panel():
    start = int(np.datetime64("2019-09-01T00:00:00").astype(
        "datetime64[ms]"
    ).astype(np.int64))
    end = int(np.datetime64("2025-01-01T00:00:00").astype(
        "datetime64[ms]"
    ).astype(np.int64))
    opens = np.arange(start, end, 900_000, dtype=np.int64)
    return Panel(
        dataset_id="synthetic-multiyear",
        manifest_sha256="b" * 64,
        symbols=("BTCUSDT", "ETHUSDT"),
        opens=opens,
        arrays={},
        universe_monthly={},
        split="WARMUP+TRAIN",
    )


class B24ProtocolTests(unittest.TestCase):
    def test_forecast_target_is_real_forward_return(self):
        close = np.array([[100.0], [101.0], [103.0], [106.0]])
        target = forward_return(close, 2)
        self.assertAlmostEqual(target[0, 0], 0.03)
        self.assertAlmostEqual(target[1, 0], 106.0 / 101.0 - 1.0)
        self.assertTrue(np.isnan(target[-1, 0]))

    def test_folds_are_expanding_purged_and_nonoverlapping(self):
        folds = build_folds(multiyear_panel())
        self.assertEqual(len(folds), 7)
        for previous, current in zip(folds, folds[1:]):
            self.assertEqual(previous.calibration_start, current.calibration_start)
            self.assertLess(previous.calibration_end, current.calibration_end)
            self.assertLessEqual(previous.evaluation_end, current.evaluation_start)
        self.assertTrue(all(fold.purge_bars == 92 for fold in folds))

    def test_protocol_hash_budget_and_candidate_registration(self):
        panel = multiyear_panel()
        registry = {"return_4h": {
            "shape": [panel.bars, 2],
            "dtype": "float32",
            "causal": True,
            "available_at": "confirmed close t",
        }}
        payload = protocol_payload(panel, registry)
        self.assertEqual(verify_protocol(payload), payload["protocol_sha256"])
        self.assertEqual(payload["candidate_budget"]["maximum_families"], 3)
        self.assertEqual(payload["candidate_budget"]["registered_now"], 2)
        self.assertFalse(payload["candidate_budget"]["fourth_family"])
        self.assertEqual(len(CANDIDATES), 2)
        self.assertEqual(
            payload["candidate_budget"]["candidate_c_template"]["id"],
            "B24-C-CAUSAL-REGIME-SELECTOR",
        )
        self.assertEqual(payload["dataset"]["sealed_splits_opened"], [])

    def test_frozen_code_hash_mutation_rejected(self):
        panel = multiyear_panel()
        registry = {"return_4h": {
            "shape": [panel.bars, 2],
            "dtype": "float32",
            "causal": True,
            "available_at": "confirmed close t",
        }}
        payload = protocol_payload(panel, registry)
        payload["code_hashes"]["features.py"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "code hash mismatch"):
            verify_frozen_code_hashes(payload)

    def test_train_claim_is_exclusive_and_durable(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "claim.json"
            payload = {
                "protocol_sha256": "a" * 64,
                "dataset_id": "dataset",
            }
            claim_train_attempt(path, payload)
            observed = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(
                observed["protocol_sha256"], payload["protocol_sha256"]
            )
            with self.assertRaisesRegex(
                B24CampaignError, "already claimed"
            ):
                claim_train_attempt(path, payload)


if __name__ == "__main__":
    unittest.main()
