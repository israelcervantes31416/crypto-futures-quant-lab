from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from b28alpha.contracts import FAMILY_IDS, M15_MS, contract_payload
from b28alpha.features import _decision_rows, _forward_return
from b28alpha.mathutils import fit_ridge
from b28alpha.status import status_payload


class TestB28Alpha(unittest.TestCase):
    def test_exactly_three_authorized_families(self) -> None:
        self.assertEqual(FAMILY_IDS, ("H", "S", "L"))
        self.assertEqual(
            set(contract_payload()["families"]), {"H", "S", "L"}
        )

    def test_decision_grid_forces_flat_before_utc_boundary(self) -> None:
        opens = np.arange(2 * 96, dtype=np.int64) * M15_MS
        rows = _decision_rows(opens)
        close_hours = ((opens[rows] + M15_MS) // 3_600_000) % 24
        self.assertEqual(set(close_hours.tolist()), {0, 4, 8, 12, 16})
        self.assertNotIn(20, close_hours.tolist())
        for row in rows:
            if row + 17 >= opens.size:
                continue
            close_hour = int(
                ((opens[row] + M15_MS) // 3_600_000) % 24
            )
            exit_ms = int(opens[row + 1] + 16 * M15_MS)
            if close_hour == 16:
                self.assertEqual(
                    exit_ms // 86_400_000,
                    (opens[row] + M15_MS) // 86_400_000,
                )

    def test_target_is_next_open_to_four_hour_open(self) -> None:
        prices = np.arange(100.0, 140.0)[:, None]
        active = np.ones(prices.shape, dtype=bool)
        target = _forward_return(prices, active, 16)
        self.assertAlmostEqual(
            float(target[0, 0]), prices[17, 0] / prices[1, 0] - 1.0
        )
        self.assertTrue(np.isnan(target[-17:, 0]).all())

    def test_ridge_is_deterministic_and_regularized(self) -> None:
        x = np.column_stack(
            [np.linspace(-1.0, 1.0, 1200), np.ones(1200)]
        )
        y = 0.002 + 0.01 * x[:, 0]
        first = fit_ridge(x, y, penalty=10.0)
        second = fit_ridge(x, y, penalty=10.0)
        np.testing.assert_array_equal(
            first.coefficient, second.coefficient
        )
        np.testing.assert_array_equal(
            first.predict(x[:10]), second.predict(x[:10])
        )

    def test_positive_net_without_gross_edge_cannot_pass(self) -> None:
        evidence = json.loads(
            (
                Path(__file__).resolve().parents[1]
                / "docs/evidence/B28_HISTORICAL_RESULT.json"
            ).read_text(encoding="utf-8")
        )
        hawkes = next(
            row
            for row in evidence["economic_comparison"]
            if row["family"] == "H"
        )
        self.assertGreater(hawkes["net_pnl"], 0.0)
        self.assertLess(hawkes["gross_pnl"], 0.0)
        self.assertFalse(hawkes["eligible_for_shadow"])

    def test_no_pass_status_blocks_shadow_and_demo(self) -> None:
        row = {
            "family": "H",
            "long_count": 1,
            "short_count": 0,
            "flat_count": 9,
            "closed_trades": 1,
            "gross_pnl": -1.0,
            "net_pnl": -2.0,
            "adverse_cost_net_pnl": -3.0,
            "profit_factor": 0.5,
            "maximum_drawdown": 2.0,
            "eligible_for_shadow": False,
        }
        payload = {
            "final_status": "B28_ECONOMIC_NO_PASS",
            "selected_family": None,
            "historical_candidate_hash": None,
            "economic_comparison": [row],
            "dataset": {
                "dataset_id": "fixture",
                "split": "WARMUP+TRAIN",
            },
            "sealed_splits_opened": [],
            "b27_prospective_outcomes_used": False,
        }
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "result.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            status = status_payload(result_path=path)
        self.assertEqual(
            status["process_state"], "NOT_STARTED_ECONOMIC_NO_PASS"
        )
        self.assertEqual(
            status["demo_eligibility"], "BLOCKED_ECONOMIC_NO_PASS"
        )


if __name__ == "__main__":
    unittest.main()
