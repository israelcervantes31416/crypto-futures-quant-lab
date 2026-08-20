"""Chronological isolation: no stage may read past its own split boundary."""
from __future__ import annotations

import unittest

import numpy as np

from b33flow.contracts import load_contract
from b33flow.costs import CostScenario
from b33flow.engine import FAMILY_B, PolicyParams
from b33flow.screen import ScreenInput, screen_symbol
from tests.test_b33_flow_positioning import _Panel, _features

BAR_MS = 300_000


class TestSplitIsolation(unittest.TestCase):
    def setUp(self) -> None:
        self.contract = load_contract()
        self.scenario = CostScenario.from_contract(self.contract, "adverse")

    def _policy(self, **kwargs) -> PolicyParams:
        defaults = dict(
            family=FAMILY_B,
            lookback="1h",
            entry_state="NEW_LONGS",
            side=1,
            move_threshold_sigma=0.0,
            d_oi_threshold=0.0,
            max_hold_bars=864,
            exit_on_state_flip=False,
            catastrophic_stop_fraction=0.12,
        )
        defaults.update(kwargs)
        return PolicyParams(**defaults)

    def test_screening_never_exits_past_the_split_boundary(self) -> None:
        fs = _features(8000)
        boundary = 5000
        mask = np.zeros(fs.grid.size, dtype=bool)
        mask[1000:boundary] = True
        data = ScreenInput.build(fs, mask)
        self.assertEqual(data.limit, boundary)
        result = screen_symbol(data, fs, self._policy(), self.scenario)
        self.assertTrue(result["count"])
        last_entry_ms = int(result["entry_ms"].max())
        self.assertLess(last_entry_ms, int(fs.grid[boundary]))
        held = result["entry_ms"] + result["hold_bars"] * BAR_MS
        self.assertTrue(
            np.all(held <= int(fs.grid[boundary - 1])),
            "a campaign exited after the split boundary",
        )

    def test_a_long_hold_near_the_boundary_is_truncated_not_extended(self) -> None:
        # The volatility scale needs twelve days of warmup, so the window has to
        # start after bar 3456 for any boundary to be usable at all.
        fs = _features(12000)
        boundary = 7000
        mask = np.zeros(fs.grid.size, dtype=bool)
        mask[4000:boundary] = True
        wide = ScreenInput.build(fs, mask)
        result = screen_symbol(wide, fs, self._policy(max_hold_bars=5000), self.scenario)
        self.assertTrue(result["count"])
        self.assertLessEqual(
            int((result["entry_ms"] + result["hold_bars"] * BAR_MS).max()),
            int(fs.grid[boundary - 1]),
        )

    def test_future_data_cannot_change_a_screened_result(self) -> None:
        boundary = 4000
        contract = load_contract()
        long_fs = _features(9000)
        short_panel = _Panel(9000)
        for key in short_panel.values:
            short_panel.values[key] = short_panel.values[key][: boundary + 900]
        short_panel.grid = short_panel.grid[: boundary + 900]
        keep = short_panel.funding_time < short_panel.grid[-1]
        short_panel.funding_time = short_panel.funding_time[keep]
        short_panel.funding_rate = short_panel.funding_rate[keep]
        from b33flow.features import build_features

        short_fs = build_features(short_panel, contract)

        params = self._policy(max_hold_bars=48)
        results = []
        for fs in (long_fs, short_fs):
            mask = np.zeros(fs.grid.size, dtype=bool)
            mask[1000:boundary] = True
            results.append(
                screen_symbol(ScreenInput.build(fs, mask), fs, params, self.scenario)
            )
        self.assertEqual(results[0]["count"], results[1]["count"])
        np.testing.assert_allclose(results[0]["net"], results[1]["net"], rtol=1e-9)


if __name__ == "__main__":
    unittest.main()
