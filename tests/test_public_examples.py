from dataclasses import replace
from decimal import Decimal
import unittest

from examples.execution_costs import cost_rows
from examples.temporal_validation import availability_rows, synthetic_contract
from g4sim.types import ConfigInvalid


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


class ContractAvailabilityTests(unittest.TestCase):
    """Boundaries the example does not show: valid_from 100, available_time, valid_to 180."""

    def _usable(self, times, **changes):
        contract = replace(synthetic_contract(), **changes)
        return [contract.known_and_effective(time) for time in times]

    def test_coincident_start_is_inclusive(self):
        self.assertEqual(self._usable((99, 100, 101), available_time=100), [False, True, True])

    def test_future_contract_cannot_be_used_early(self):
        self.assertEqual(
            self._usable((120, 499, 500), valid_from=500, available_time=500, valid_to=None),
            [False, False, True],
        )

    def test_open_ended_contract_does_not_expire(self):
        self.assertEqual(self._usable((119, 120, 10**12), valid_to=None), [False, True, True])

    def test_information_arriving_at_expiry_is_never_usable(self):
        self.assertEqual(
            self._usable((179, 180, 181), available_time=180), [False, False, False]
        )

    def test_availability_before_the_effective_time_is_rejected(self):
        with self.assertRaisesRegex(ConfigInvalid, "available before valid_from"):
            replace(synthetic_contract(), available_time=99)


if __name__ == "__main__":
    unittest.main()
