from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

import numpy as np

from b29alpha.contracts import FINAL_STATES, load_contract
from b29alpha.data import (
    BUCKETS_PER_DAY,
    _aggregate_trades,
    _empty_day,
)
from b29alpha.economics import evaluate, select_non_overlapping
from b29alpha.model import (
    exponential_mark_states,
    fit_hawkes,
    robust_filter,
)


class B29ContractTests(unittest.TestCase):
    def test_predeclared_regime_sample_and_terminal_states(self):
        contract = load_contract()
        self.assertEqual(42, len(contract["days"]))
        self.assertEqual(contract["days"], sorted(set(contract["days"])))
        self.assertFalse(contract["sampling_contract"]["profitability_used"])
        self.assertEqual(5000, contract["event_clock"]["bucket_ms"])
        self.assertIn("B29_ECONOMIC_NO_PASS", FINAL_STATES)

    def test_native_spot_microseconds_and_futures_milliseconds(self):
        day_start = 1_782_864_000_000
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            spot = root / "spot.zip"
            futures = root / "futures.zip"
            with zipfile.ZipFile(spot, "w") as archive:
                archive.writestr(
                    "spot.csv",
                    (
                        "1,100.0,2.0,1,1,1782864000000123,False,True\n"
                        "2,100.1,1.0,2,2,1782864000001123,True,True\n"
                    ),
                )
            with zipfile.ZipFile(futures, "w") as archive:
                archive.writestr(
                    "futures.csv",
                    (
                        "agg_trade_id,price,quantity,first_trade_id,"
                        "last_trade_id,transact_time,is_buyer_maker\n"
                        "1,100.0,1.0,1,1,1782864000001,false\n"
                        "2,99.9,1.0,2,2,1782864000002,true\n"
                    ),
                )
            arrays = _empty_day()
            _aggregate_trades(spot, arrays, day_start=day_start, market=0)
            _aggregate_trades(futures, arrays, day_start=day_start, market=1)
            self.assertEqual([1, 1, 1, 1], arrays.counts[0].tolist())
            self.assertEqual([2, 2], arrays.events.tolist())


class B29ModelTests(unittest.TestCase):
    def test_hawkes_projection_is_stable(self):
        rng = np.random.default_rng(29)
        counts = rng.poisson(0.2, size=(BUCKETS_PER_DAY, 4)).astype(np.int32)
        marks = counts * rng.uniform(0.1, 2.0, size=counts.shape)
        states = exponential_mark_states(marks)
        fit = fit_hawkes(
            counts,
            marks,
            states,
            np.ones(BUCKETS_PER_DAY, dtype=bool),
        )
        self.assertLessEqual(fit.spectral_radius, 0.9200001)
        self.assertTrue((fit.branching >= 0).all())

    def test_robust_filter_is_causal_and_resets_by_day(self):
        rng = np.random.default_rng(7)
        observations = rng.normal(size=(BUCKETS_PER_DAY * 2, 5))
        args = (
            np.zeros(5),
            np.ones(5),
            np.full(5, 0.95),
            np.full(5, 0.05),
            np.ones(5),
        )
        original = robust_filter(observations, *args)[0]
        changed = observations.copy()
        changed[100:, 0] += 1000.0
        perturbed = robust_filter(changed, *args)[0]
        np.testing.assert_allclose(original[:100], perturbed[:100])
        reset = BUCKETS_PER_DAY
        changed = observations.copy()
        changed[:reset, :] += 1000.0
        second = robust_filter(changed, *args)[0]
        np.testing.assert_allclose(original[reset], second[reset])


class B29EconomicsTests(unittest.TestCase):
    def test_portfolio_is_non_overlapping_and_no_weak_result_passes(self):
        records = [
            {
                "entry_ms": 100,
                "exit_ms": 200,
                "selection_score": 1.0,
                "symbol_code": 0,
                "day": "2026-01-01",
                "month": "2026-01",
                "symbol": "BTCUSDT",
                "side": 1,
                "gross_bps": 5.0,
                "funding_rate_sum": 0.0,
            },
            {
                "entry_ms": 100,
                "exit_ms": 200,
                "selection_score": 2.0,
                "symbol_code": 1,
                "day": "2026-01-01",
                "month": "2026-01",
                "symbol": "ETHUSDT",
                "side": 1,
                "gross_bps": 4.0,
                "funding_rate_sum": 0.0,
            },
        ]
        selected = select_non_overlapping(records)
        self.assertEqual(1, len(selected))
        self.assertEqual("ETHUSDT", selected[0]["symbol"])
        result = evaluate(selected, load_contract(), stage="synthetic")
        self.assertLess(result["net_pnl"], 0)
        self.assertFalse(result["eligible_for_shadow"])


if __name__ == "__main__":
    unittest.main()
