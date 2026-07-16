from __future__ import annotations

import unittest
from dataclasses import replace
from decimal import Decimal, getcontext
from unittest.mock import patch

from g5eval.errors import ProtocolViolation
from g5eval.v2_1.engine import (Bar, FundingEvent, PendingTarget, PortfolioEngine,
                                _block_returns, _segmented_bootstrap)
from g5eval.v2_1.portfolio import PortfolioLedger

from tests.v21_fixtures import complete_synthetic_inputs, synthetic_bars, synthetic_funding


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

    def test_decimal_context_is_independent_of_process_precision(self):
        original = getcontext().prec
        try:
            getcontext().prec = 7
            low = PortfolioLedger("low")
            low.execute(symbol="BTCUSDT", signed_delta=Decimal("0.123456789"),
                        reference_price=Decimal("12345.678901"),
                        reference_event_time=20, decision_time=10,
                        fill_time=21, scenario="base", kind="OPEN")
            getcontext().prec = 50
            high = PortfolioLedger("high")
            high.execute(symbol="BTCUSDT", signed_delta=Decimal("0.123456789"),
                         reference_price=Decimal("12345.678901"),
                         reference_event_time=20, decision_time=10,
                         fill_time=21, scenario="base", kind="OPEN")
            self.assertEqual(low.fees, high.fees)
            self.assertEqual(low.positions["BTCUSDT"].average_entry,
                             high.positions["BTCUSDT"].average_entry)
        finally:
            getcontext().prec = original

    def test_short_fill_is_reduced_to_hard_post_fill_gross_cap(self):
        engine = PortfolioEngine(variant="strategy", scenario="base",
                                 interval="4h", bars=(), funding=(), trial_id="risk")
        engine.marks = {"BTCUSDT": Decimal("101"), "ETHUSDT": Decimal("100")}
        requested = Decimal("-10000") / Decimal("101")
        allowed = engine._risk_reduced_delta(
            "BTCUSDT", requested, Decimal("99"), decision_time=10,
            reference_event_time=20, fill_time=21)
        engine.ledger.execute(
            symbol="BTCUSDT", signed_delta=allowed, reference_price=Decimal("99"),
            reference_event_time=20, decision_time=10, fill_time=21,
            scenario="base", kind="OPEN")
        snapshot = engine.ledger.snapshot(21, engine.marks)
        self.assertLessEqual(snapshot.gross_multiple, Decimal(1))

    def test_fill_that_would_be_immediately_liquidatable_is_vetoed(self):
        engine = PortfolioEngine(variant="strategy", scenario="base",
                                 interval="4h", bars=(), funding=(), trial_id="risk")
        engine.marks = {"BTCUSDT": Decimal("100"), "ETHUSDT": Decimal("100")}
        allowed = engine._risk_reduced_delta(
            "BTCUSDT", Decimal("1"), Decimal("300"), decision_time=10,
            reference_event_time=20, fill_time=21)
        self.assertEqual(allowed, Decimal(0))

    def test_liquidation_fill_waits_for_event_after_mark_availability(self):
        engine = PortfolioEngine(variant="strategy", scenario="base",
                                 interval="4h", bars=(), funding=(), trial_id="liq")
        engine.marks = {"BTCUSDT": Decimal("40"), "ETHUSDT": Decimal("100")}
        engine.ledger.execute(symbol="BTCUSDT", signed_delta=Decimal("1"),
                              reference_price=Decimal("100"), reference_event_time=5,
                              decision_time=1, fill_time=6, scenario="base", kind="OPEN")
        engine.liquidation_pending["BTCUSDT"] = 30
        early = Bar("BTCUSDT", "4h", 25, 26, Decimal("40"), Decimal("1"),
                    "early", "development")
        engine._fill_pending(early)
        self.assertEqual(engine.ledger.positions["BTCUSDT"].quantity, Decimal(1))
        late = Bar("BTCUSDT", "4h", 40, 41, Decimal("40"), Decimal("1"),
                   "late", "development")
        engine._fill_pending(late)
        self.assertEqual(engine.ledger.positions["BTCUSDT"].quantity, Decimal(0))
        self.assertEqual(engine.ledger.fills[-1].scenario, "stress")

    def test_total_liquidation_is_previewed_before_fill(self):
        engine = PortfolioEngine(variant="strategy", scenario="base",
                                 interval="4h", bars=(), funding=(), trial_id="liq")
        engine.marks = {"BTCUSDT": Decimal("40"), "ETHUSDT": Decimal("100")}
        engine.ledger.execute(symbol="BTCUSDT", signed_delta=Decimal("1"),
                              reference_price=Decimal("100"), reference_event_time=5,
                              decision_time=1, fill_time=6, scenario="base", kind="OPEN")
        engine.liquidation_pending["BTCUSDT"] = 30
        with patch.object(engine, "_candidate_passes",
                          wraps=engine._candidate_passes) as preview:
            engine._fill_pending(Bar(
                "BTCUSDT", "4h", 40, 41, Decimal("40"), Decimal("1"),
                "liquidate", "development"))
        preview.assert_called()
        self.assertEqual(engine.ledger.positions["BTCUSDT"].quantity, Decimal(0))

    def test_reducing_fill_is_previewed_and_post_fill_revalidated(self):
        engine = PortfolioEngine(variant="strategy", scenario="base",
                                 interval="4h", bars=(), funding=(), trial_id="reduce")
        engine.marks = {"BTCUSDT": Decimal("100"), "ETHUSDT": Decimal("100")}
        engine.ledger.execute(symbol="BTCUSDT", signed_delta=Decimal("10"),
                              reference_price=Decimal("100"), reference_event_time=5,
                              decision_time=1, fill_time=6, scenario="base", kind="OPEN")
        engine.pending["BTCUSDT"] = PendingTarget(
            "BTCUSDT", Decimal("5"), 10, "risk-checked-reduction")
        engine._fill_pending(Bar("BTCUSDT", "4h", 20, 21, Decimal("100"),
                                 Decimal("1000000"), "reduce", "development"))
        self.assertEqual(engine.ledger.positions["BTCUSDT"].quantity, Decimal("5"))
        self.assertTrue(engine._ledger_within_limits(engine.ledger, 21))

    def test_mark_or_funding_drift_schedules_first_eligible_full_reduction(self):
        engine = PortfolioEngine(variant="strategy", scenario="base",
                                 interval="4h", bars=(), funding=(), trial_id="drift")
        engine.marks = {"BTCUSDT": Decimal("100"), "ETHUSDT": Decimal("100")}
        engine.ledger.execute(symbol="BTCUSDT", signed_delta=Decimal("-50"),
                              reference_price=Decimal("100"), reference_event_time=5,
                              decision_time=1, fill_time=6, scenario="base", kind="OPEN")
        engine.marks["BTCUSDT"] = Decimal("130")
        engine._schedule_drift_reduction(10)
        self.assertEqual(engine.pending["BTCUSDT"].target_qty, Decimal(0))
        self.assertEqual(engine.pending["BTCUSDT"].reason, "RISK_DRIFT")


class GapSafeD27Oracles(unittest.TestCase):
    def test_nonoverlapping_blocks_never_bridge_missing_timestamps(self):
        returns = tuple(Decimal("0.01") for _ in range(6))
        timestamps = (1, 2, 10, 11, 12, 13)
        blocks = _block_returns(returns, timestamps, length=2, step=1)
        expected = (Decimal("1.01") * Decimal("1.01") - Decimal(1))
        self.assertEqual(blocks, (expected, expected, expected))

    def test_gap_cannot_be_compressed_into_an_extra_block(self):
        returns = tuple(Decimal("0.01") for _ in range(4))
        timestamps = (1, 2, 10, 11)
        blocks = _block_returns(returns, timestamps, length=3, step=1)
        self.assertEqual(blocks, ())
        self.assertIsNone(_segmented_bootstrap(
            returns, timestamps, length=3, step=1))

    def test_critical_bar_gap_segments_and_classifies_inconclusive(self):
        bars, funding = complete_synthetic_inputs()
        gap_time = 1_600_000_000_000 + 550 * 14_400_000
        bars = [bar for bar in bars if not (
            bar.interval == "4h" and bar.event_time == gap_time)]
        result = PortfolioEngine(
            variant="strategy", scenario="base", interval="4h", bars=bars,
            funding=funding, trial_id="gap", compute_bootstrap=True).run()
        self.assertFalse(result.invalidity_flags)
        self.assertIn("critical_D25_failure", result.non_evaluable_reasons)


class PointInTimeEligibilityOracles(unittest.TestCase):
    def test_lagged_daily_median_caps_each_symbol_notional_at_one_basis_point(self):
        bars, funding = complete_synthetic_inputs()
        bars = [replace(bar, quote_volume=Decimal("100000"))
                if bar.interval == "1d" else bar for bar in bars]
        result = PortfolioEngine(
            variant="strategy", scenario="base", interval="4h", bars=bars,
            funding=funding, trial_id="capacity", compute_bootstrap=False).run()
        self.assertTrue(result.decisions)
        for decision in result.decisions:
            for symbol in ("BTCUSDT", "ETHUSDT"):
                if decision.eligible[symbol]:
                    mark = (Decimal("100") if symbol == "BTCUSDT" else Decimal("50"))
                    self.assertLessEqual(abs(decision.targets[symbol] * mark),
                                         Decimal("10.1"))

    def test_delisting_metadata_forces_zero_eligibility_and_no_scored_returns(self):
        bars, funding = complete_synthetic_inputs()
        result = PortfolioEngine(
            variant="strategy", scenario="base", interval="4h", bars=bars,
            funding=funding, trial_id="delisted",
            delisting_time={"BTCUSDT": 0, "ETHUSDT": 0},
            compute_bootstrap=False).run()
        self.assertFalse(result.decisions)
        self.assertFalse(result.returns)
        self.assertIn("no_D25_eligible_symbol", result.non_evaluable_reasons)


class EventDrivenFundingOracles(unittest.TestCase):
    def test_late_older_mark_never_regresses_latest_causal_mark(self):
        funding = [
            FundingEvent("BTCUSDT", 20, 20, Decimal(0), Decimal("200"),
                         "newer-mark", "warmup"),
            FundingEvent("BTCUSDT", 10, 30, Decimal(0), Decimal("100"),
                         "older-late-mark", "warmup"),
        ]
        engine = PortfolioEngine(variant="strategy", scenario="base",
                                 interval="4h", bars=(), funding=funding,
                                 trial_id="mark-order")
        engine.run()
        self.assertEqual(engine.mark_times["BTCUSDT"], 20)
        self.assertEqual(engine.marks["BTCUSDT"], Decimal("200"))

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
