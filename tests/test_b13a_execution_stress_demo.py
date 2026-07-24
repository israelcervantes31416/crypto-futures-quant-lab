from __future__ import annotations

import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from b13bot.execution_stress_demo import (
    ExecutionStressCampaign, load_config, stress_oid)


class TestExecutionStressFreeze(unittest.TestCase):
    def test_not_alpha_and_symbol_separation(self):
        config, digest = load_config()
        self.assertEqual(config["classification"],
                         "EXECUTION_STRESS_NOT_ALPHA")
        self.assertFalse(config["profitability_credit"])
        self.assertEqual(config["symbols"], ["AAVEUSDT", "AVAXUSDT"])
        self.assertEqual(config["leverage_cycle"], [2, 3, 5])
        self.assertLessEqual(config["max_transmissions_per_10_minutes"], 7)
        self.assertEqual(len(digest), 64)

    def test_client_id_prefix_and_exactness(self):
        first = stress_oid("run", "AAVEUSDT", "open", 1)
        self.assertEqual(first, stress_oid("run", "AAVEUSDT", "open", 1))
        self.assertTrue(first.startswith("B13ASTRESS_"))
        self.assertLessEqual(len(first), 36)

    def test_minimum_notional_quantity(self):
        with tempfile.TemporaryDirectory() as tmp:
            campaign = ExecutionStressCampaign(Path(tmp))
            campaign.filters["AAVEUSDT"] = {
                "MARKET_LOT_SIZE": {
                    "stepSize": "0.01", "minQty": "0.01"},
                "MIN_NOTIONAL": {"notional": "5"},
            }
            qty = campaign._minimum_quantity(
                "AAVEUSDT", Decimal("80"))
            self.assertGreaterEqual(qty * Decimal("80"), Decimal("5"))

    def test_window_limiter_is_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            campaign = ExecutionStressCampaign(
                Path(tmp), wall_time=lambda: 1000)
            campaign.state["transmission_times_ms"] = [1_000_000] * 7
            self.assertFalse(campaign._transmission_allowed())


if __name__ == "__main__":
    unittest.main()
