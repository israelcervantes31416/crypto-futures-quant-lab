from decimal import Decimal
import unittest

from examples.execution_costs import cost_rows
from examples.temporal_validation import availability_rows


class PublicExamplesTests(unittest.TestCase):
    def test_shortfall_and_fee_remain_separate(self):
        expected = [
            ("base", Decimal("1000.20"), Decimal("0.40"), Decimal("0.80016")),
            ("adverse", Decimal("1000.80"), Decimal("1.60"), Decimal("0.80064")),
            ("stress", Decimal("1002.00"), Decimal("4.00"), Decimal("0.80160")),
        ]
        self.assertEqual(cost_rows(), expected)

    def test_availability_and_exclusive_expiry(self):
        self.assertEqual(
            availability_rows(),
            [(100, False), (119, False), (120, True), (179, True), (180, False)],
        )


if __name__ == "__main__":
    unittest.main()
