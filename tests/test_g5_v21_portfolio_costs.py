from __future__ import annotations

import unittest
from decimal import Decimal

from g5eval.errors import ProtocolViolation
from g5eval.v2_1.engine import PortfolioEngine
from g5eval.v2_1.portfolio import PortfolioLedger

from tests.v21_fixtures import synthetic_bars, synthetic_funding


class IndependentCostAccountingOracles(unittest.TestCase):
    def test_fee_shortfall_and_position_are_disjoint(self):
        ledger = PortfolioLedger("synthetic")
        fill = ledger.execute(
            symbol="BTCUSDT", signed_delta=Decimal("1"),
            reference_price=Decimal("100"), reference_event_time=20,
            decision_time=10, fill_time=21, scenario="base", kind="OPEN")
        self.assertEqual(fill.fill_price, Decimal("100.0300"))
        self.assertEqual(fill.shortfall_cost, Decimal("0.0300"))
        self.assertEqual(fill.fee, Decimal("0.05001500"))
        self.assertEqual(ledger.wallet_balance, Decimal("9999.94998500"))

    def test_funding_occurs_without_intent_and_exactly_once(self):
        ledger = PortfolioLedger("synthetic")
        ledger.execute(symbol="BTCUSDT", signed_delta=Decimal("2"),
                       reference_price=Decimal("100"), reference_event_time=20,
                       decision_time=10, fill_time=21, scenario="base", kind="OPEN")
        record = ledger.settle_funding(
            record_id="f1", symbol="BTCUSDT", event_time=30,
            rate=Decimal("0.001"), mark_price=Decimal("110"))
        self.assertEqual(record.position_before, Decimal("2"))
        self.assertEqual(record.signed_cashflow, Decimal("-0.220"))
        with self.assertRaises(ProtocolViolation):
            ledger.settle_funding(record_id="f1", symbol="BTCUSDT", event_time=30,
                                  rate=Decimal("0.001"), mark_price=Decimal("110"))

    def test_multi_symbol_equity_identity_is_exact_decimal(self):
        ledger = PortfolioLedger("synthetic")
        ledger.execute(symbol="BTCUSDT", signed_delta=Decimal("1"),
                       reference_price=Decimal("100"), reference_event_time=20,
                       decision_time=10, fill_time=21, scenario="base", kind="OPEN")
        ledger.execute(symbol="ETHUSDT", signed_delta=Decimal("2"),
                       reference_price=Decimal("50"), reference_event_time=20,
                       decision_time=10, fill_time=21, scenario="base", kind="OPEN")
        snapshot = ledger.snapshot(30, {"BTCUSDT": Decimal("110"),
                                       "ETHUSDT": Decimal("45")})
        oracle_unrealized = (Decimal("110") - Decimal("100.0300")) + (
            Decimal("2") * (Decimal("45") - Decimal("50.0150")))
        self.assertEqual(snapshot.unrealized_pnl, oracle_unrealized)
        self.assertEqual(snapshot.equity,
                         Decimal("10000") - snapshot.fees + oracle_unrealized)
        self.assertTrue(all(isinstance(value, Decimal) for value in (
            snapshot.equity, snapshot.gross_notional, snapshot.fees)))

    def test_conceptual_isolated_liquidation_uses_mark(self):
        ledger = PortfolioLedger("synthetic")
        ledger.execute(symbol="BTCUSDT", signed_delta=Decimal("1"),
                       reference_price=Decimal("100"), reference_event_time=20,
                       decision_time=10, fill_time=21, scenario="base", kind="OPEN")
        self.assertFalse(ledger.liquidation_breached("BTCUSDT", Decimal("60")))
        self.assertTrue(ledger.liquidation_breached("BTCUSDT", Decimal("49")))


class EventDrivenFundingOracles(unittest.TestCase):
    def test_engine_processes_all_settlements_even_without_fills(self):
        bars = synthetic_bars(interval="4h", count=100, warmup_count=100)
        funding = synthetic_funding(count_4h=100)
        result = PortfolioEngine(variant="strategy", scenario="stress",
                                 interval="4h", bars=bars, funding=funding,
                                 trial_id="synthetic").run()
        self.assertFalse(result.fills)
        self.assertEqual(len(result.funding), len(funding))
        self.assertTrue(all(item.signed_cashflow == 0 for item in result.funding))

    def test_scenarios_use_identical_funding_event_ids(self):
        bars = synthetic_bars(interval="4h", count=600, warmup_count=540)
        funding = synthetic_funding(count_4h=600)
        base = PortfolioEngine(variant="strategy", scenario="base", interval="4h",
                               bars=bars, funding=funding, trial_id="s").run()
        stress = PortfolioEngine(variant="strategy", scenario="stress", interval="4h",
                                 bars=bars, funding=funding, trial_id="s").run()
        self.assertEqual([item.record_id for item in base.funding],
                         [item.record_id for item in stress.funding])


if __name__ == "__main__":
    unittest.main()
