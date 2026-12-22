from __future__ import annotations

import unittest
from dataclasses import replace
from decimal import Decimal

from tests.g4_oracles import equity as oracle_equity
from tests.g4_oracles import fee as oracle_fee
from tests.g4_oracles import funding as oracle_funding
from tests.g4_oracles import linear_pnl
from g4sim.costs import ShortfallScenario, embed_shortfall, trading_fee
from g4sim.funding import FundingBook, FundingSettlement, funding_cashflow
from g4sim.ledger import Ledger
from g4sim.positions import apply_fill, unrealized_pnl
from g4sim.types import DataInvalid, Fill, InvariantBreach, Position, Side


def fill(*, side: Side, qty: str, price: str, suffix: str = "1",
         fee_rate: str = "0.001") -> Fill:
    return Fill(fill_id=f"fill-{suffix}", order_id=f"order-{suffix}",
                trial_id="trial", symbol="BTCUSDT", side=side,
                qty=Decimal(qty), reference_price=Decimal(price),
                fill_price=Decimal(price), fill_time=int(suffix),
                fee_rate=Decimal(fee_rate), liquidity="TAKER",
                shortfall=Decimal(0))


class PositionAccountingTests(unittest.TestCase):
    def test_long_open_increase_weighted_entry(self):
        first = apply_fill(Position("BTCUSDT"), fill(side=Side.BUY, qty="2", price="100"))
        second = apply_fill(first.after, fill(side=Side.BUY, qty="1", price="130", suffix="2"))
        self.assertEqual(second.after.signed_qty, Decimal("3"))
        self.assertEqual(second.after.average_entry, Decimal("110"))
        self.assertEqual(second.realized_pnl, Decimal(0))

    def test_short_open_and_unrealized_pnl(self):
        opened = apply_fill(Position("BTCUSDT"),
                            fill(side=Side.SELL, qty="2", price="100"))
        self.assertEqual(opened.after.signed_qty, Decimal("-2"))
        self.assertEqual(unrealized_pnl(opened.after, Decimal("90")),
                         linear_pnl("-2", "100", "90"))

    def test_partial_long_close_realizes_manual_oracle(self):
        position = Position("BTCUSDT", Decimal("2"), Decimal("100"))
        update = apply_fill(position, fill(side=Side.SELL, qty="0.5", price="120"))
        self.assertEqual(update.realized_pnl, linear_pnl("0.5", "100", "120"))
        self.assertEqual(update.after, Position("BTCUSDT", Decimal("1.5"), Decimal("100")))

    def test_partial_short_close_realizes_manual_oracle(self):
        position = Position("BTCUSDT", Decimal("-2"), Decimal("100"))
        update = apply_fill(position, fill(side=Side.BUY, qty="0.5", price="80"))
        self.assertEqual(update.realized_pnl, Decimal("10"))
        self.assertEqual(update.after.signed_qty, Decimal("-1.5"))

    def test_flip_long_to_short(self):
        position = Position("BTCUSDT", Decimal("1"), Decimal("100"))
        update = apply_fill(position, fill(side=Side.SELL, qty="3", price="110"))
        self.assertEqual(update.realized_pnl, Decimal("10"))
        self.assertEqual(update.after, Position("BTCUSDT", Decimal("-2"), Decimal("110")))
        self.assertEqual(update.closed_qty, Decimal("1"))
        self.assertEqual(update.opened_qty, Decimal("2"))

    def test_flip_short_to_long(self):
        position = Position("BTCUSDT", Decimal("-1"), Decimal("100"))
        update = apply_fill(position, fill(side=Side.BUY, qty="3", price="90"))
        self.assertEqual(update.realized_pnl, Decimal("10"))
        self.assertEqual(update.after, Position("BTCUSDT", Decimal("2"), Decimal("90")))

    def test_flat_position_requires_zero_entry(self):
        with self.assertRaises(InvariantBreach):
            Position("BTCUSDT", Decimal(0), Decimal("100"))


class CostAndFundingTests(unittest.TestCase):
    def test_fee_matches_independent_notional_oracle(self):
        item = fill(side=Side.BUY, qty="2", price="101", fee_rate="0.0005")
        self.assertEqual(trading_fee(item), oracle_fee("2", "101", "0.0005"))

    def test_zero_rates_leave_price_and_fee_exact(self):
        scenario = ShortfallScenario("base", Decimal("0"), "synthetic_fixture")
        for side in (Side.BUY, Side.SELL):
            with self.subTest(side=side):
                self.assertEqual(
                    embed_shortfall(Decimal("100.25"), side, scenario),
                    (Decimal("100.25"), Decimal("0")),
                )
                item = fill(side=side, qty="3", price="100.25", fee_rate="0")
                self.assertEqual(trading_fee(item), Decimal("0"))

    def test_contract_multiplier_scales_the_fee_but_not_the_shortfall(self):
        # 3 contracts x 200 x 0.01 x 0.0005 = 0.003
        item = fill(side=Side.SELL, qty="3", price="200", fee_rate="0.0005")
        self.assertEqual(trading_fee(item, Decimal("0.01")), Decimal("0.003"))
        scenario = ShortfallScenario("adverse", Decimal("0.0010"), "synthetic_fixture")
        # A sell receives less: 200 - 200 x 0.0010 = 199.80, or 0.20 per unit.
        self.assertEqual(
            embed_shortfall(Decimal("200"), Side.SELL, scenario),
            (Decimal("199.80"), Decimal("0.20")),
        )

    def test_funding_sign_long_and_short(self):
        settlement = FundingSettlement("fund-1", "BTCUSDT", 10, 10,
                                       Decimal("0.001"), Decimal("100"), "hash")
        self.assertEqual(funding_cashflow(Position("BTCUSDT", Decimal("2"), Decimal("90")),
                                          settlement),
                         oracle_funding("2", "100", "0.001"))
        self.assertEqual(funding_cashflow(Position("BTCUSDT", Decimal("-2"), Decimal("110")),
                                          settlement),
                         oracle_funding("-2", "100", "0.001"))

    def test_negative_funding_reverses_sign(self):
        settlement = FundingSettlement("fund-neg", "BTCUSDT", 10, 10,
                                       Decimal("-0.001"), Decimal("100"), "hash")
        self.assertEqual(funding_cashflow(Position("BTCUSDT", Decimal("2"), Decimal("90")),
                                          settlement), Decimal("0.2"))

    def test_flat_funding_is_zero_but_settlement_becomes_applied(self):
        settlement = FundingSettlement("fund-flat", "BTCUSDT", 10, 10,
                                       Decimal("0.001"), Decimal("100"), "hash")
        book = FundingBook()
        self.assertEqual(book.apply(Position("BTCUSDT"), settlement), Decimal(0))
        self.assertTrue(book.has_applied("fund-flat"))

    def test_funding_is_exact_once(self):
        settlement = FundingSettlement("fund-once", "BTCUSDT", 10, 10,
                                       Decimal("0.001"), Decimal("100"), "hash")
        book = FundingBook()
        book.apply(Position("BTCUSDT", Decimal("1"), Decimal("100")), settlement)
        with self.assertRaisesRegex(DataInvalid, "duplicate"):
            book.apply(Position("BTCUSDT", Decimal("1"), Decimal("100")), settlement)

    def test_restart_restores_exact_once_checkpoint(self):
        first = FundingBook()
        settlement = FundingSettlement("boundary", "BTCUSDT", 10, 10,
                                       Decimal("0.001"), Decimal("100"), "hash")
        first.apply(Position("BTCUSDT", Decimal("1"), Decimal("100")), settlement)
        restored = FundingBook(first.checkpoint())
        with self.assertRaisesRegex(DataInvalid, "duplicate"):
            restored.apply(Position("BTCUSDT", Decimal("1"), Decimal("100")), settlement)


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.ledger = Ledger("trial")
        self.ledger.initialize(Decimal("10000"), 0)

    def test_cashflow_entries_are_double_entry_and_balanced(self):
        self.ledger.append_cashflow(event_id="fee-1", timestamp=1, component="fee",
                                    signed_amount=Decimal("-1.5"), symbol="BTCUSDT",
                                    source="fixture")
        self.ledger.verify()
        entry = self.ledger.entries[-1]
        self.assertEqual(entry.debit, entry.credit)
        self.assertEqual(self.ledger.wallet_balance, Decimal("9998.5"))

    def test_duplicate_component_event_symbol_is_rejected(self):
        kwargs = dict(event_id="same", timestamp=1, component="fee",
                      signed_amount=Decimal("-1"), symbol="BTCUSDT", source="fixture")
        self.ledger.append_cashflow(**kwargs)
        with self.assertRaisesRegex(InvariantBreach, "duplicate"):
            self.ledger.append_cashflow(**kwargs)

    def test_orphan_non_genesis_cashflow_is_rejected(self):
        self.ledger.append_cashflow(event_id="missing-event", timestamp=1,
                                    component="fee", signed_amount=Decimal("-1"),
                                    symbol="BTCUSDT", source="fixture")
        with self.assertRaisesRegex(InvariantBreach, "orphan"):
            self.ledger.verify_event_links(set())

    def test_equity_reconciles_with_manual_oracle(self):
        self.ledger.set_position(Position("BTCUSDT", Decimal("2"), Decimal("100")))
        snapshot = self.ledger.snapshot(symbol="BTCUSDT", timestamp=2,
                                        mark=Decimal("110"),
                                        maintenance_requirement=Decimal("1"),
                                        specs_version="spec", tier_id="tier",
                                        pending_cashflows=Decimal("-3"))
        self.assertEqual(snapshot.equity,
                         oracle_equity("10000", "2", "100", "110", "-3"))

    def test_zero_return_with_cost_is_negative(self):
        self.ledger.append_cashflow(event_id="fee", timestamp=1, component="fee",
                                    signed_amount=Decimal("-2"), symbol="BTCUSDT",
                                    source="fixture")
        self.ledger.set_position(Position("BTCUSDT", Decimal("1"), Decimal("100")))
        snapshot = self.ledger.snapshot(symbol="BTCUSDT", timestamp=2,
                                        mark=Decimal("100"),
                                        maintenance_requirement=Decimal(0),
                                        specs_version="spec", tier_id="tier")
        self.assertEqual(snapshot.equity, Decimal("9998"))

    def test_tamper_is_detected(self):
        item = self.ledger.entries[0]
        self.ledger._entries[0] = replace(item, signed_wallet_delta=Decimal("1"))
        with self.assertRaisesRegex(InvariantBreach, "edited|balanced"):
            self.ledger.verify()

    def test_broken_chain_is_detected(self):
        item = self.ledger.append_cashflow(event_id="fee", timestamp=1, component="fee",
                                           signed_amount=Decimal("-1"), symbol="BTCUSDT",
                                           source="fixture")
        self.ledger._entries[1] = replace(item, previous_hash="bad")
        with self.assertRaisesRegex(InvariantBreach, "broken chain"):
            self.ledger.verify()


if __name__ == "__main__":
    unittest.main()
