"""Pines de costos G6 idénticos al v2.1 congelado (D-34)."""
from __future__ import annotations

import unittest
from decimal import Decimal

from g6eval import protocol
from g6eval.engine import assert_cost_pins_match_v21


class CostPinTests(unittest.TestCase):
    def test_cost_pins_equal_v21(self):
        assert_cost_pins_match_v21()

    def test_pins_are_the_ratified_values(self):
        costs = protocol.load_config()["costs_risk"]
        self.assertEqual(Decimal(costs["fee_one_way"]), Decimal("0.0005"))
        self.assertEqual(
            {k: Decimal(v) for k, v in costs["shortfall_one_way"].items()},
            {"base": Decimal("0.0003"), "adverse": Decimal("0.0006"),
             "stress": Decimal("0.0012")})
        self.assertEqual(costs["capital_usdt"], "10000")
        self.assertEqual(costs["max_gross_exposure_x_equity"], "1")


if __name__ == "__main__":
    unittest.main()
