from __future__ import annotations

import unittest
from decimal import Decimal

from g4sim.costs import FeeSnapshot, ShortfallScenario
from g4sim.engine import BacktestEngine, MechanicalStep
from g4sim.execution import ExecutionSimulator
from g4sim.funding import FundingSettlement
from g4sim.liquidation import assess, liquidation_distance, liquidation_price
from g4sim.margin import (MaintenanceTier, free_collateral, initial_margin,
                          maintenance_coverage, maintenance_requirement,
                          select_tier)
from g4sim.risk import RiskEngine, RiskInputs, drawdown_cap
from g4sim.types import (InstrumentSpec, InvariantBreach, LedgerStateSnapshot,
                         ModelUnsupported, Position, RiskDecision, RunState, Side,
                         SyntheticIntent)


def spec(**changes) -> InstrumentSpec:
    values = dict(symbol="BTCUSDT", venue="synthetic",
                  tick_size=Decimal("0.1"), step_size=Decimal("0.001"),
                  min_qty=Decimal("0.001"), max_qty=Decimal("1000"),
                  min_notional=Decimal("5"), contract_multiplier=Decimal("1"),
                  valid_from=0, valid_to=None, available_time=0,
                  source_hash="spec-v1")
    values.update(changes)
    return InstrumentSpec(**values)


def tier(**changes) -> MaintenanceTier:
    values = dict(tier_id="tier-1", notional_floor=Decimal(0),
                  notional_cap=None, maintenance_rate=Decimal("0.005"),
                  maintenance_amount=Decimal(0), valid_from=0,
                  available_time=0, source_hash="tier-v1",
                  partial_liquidation_supported=False)
    values.update(changes)
    return MaintenanceTier(**values)


def intent(side=Side.BUY, notional="1000", decision=100) -> SyntheticIntent:
    return SyntheticIntent(intent_id="intent-1", trial_id="trial-1",
                           symbol="BTCUSDT", side=side,
                           target_notional=Decimal(notional), decision_time=decision,
                           available_time=decision, fixture_id="G4-FX-001")


def fee() -> FeeSnapshot:
    return FeeSnapshot(Decimal("0.0005"), "synthetic", "linear_perpetual",
                       0, 0, "fee-v1", "synthetic_fixture")


def scenario(rate="0.001") -> ShortfallScenario:
    return ShortfallScenario("base", Decimal(rate), "synthetic_fixture:base")


class MarginAndLiquidationTests(unittest.TestCase):
    def test_margin_formulas(self):
        self.assertEqual(initial_margin(Decimal("1000"), Decimal("2")), Decimal("500"))
        self.assertEqual(maintenance_requirement(Decimal("1000"), tier()), Decimal("5"))
        self.assertEqual(maintenance_coverage(Decimal("100"), Decimal("5")), Decimal("20"))
        self.assertEqual(free_collateral(Decimal("1000"), Decimal("500"),
                                         Decimal("10"), Decimal("5")), Decimal("485"))

    def test_zero_maintenance_has_unbounded_coverage_marker(self):
        self.assertIsNone(maintenance_coverage(Decimal("100"), Decimal(0)))

    def test_tier_boundary_is_half_open(self):
        low = tier(tier_id="low", notional_cap=Decimal("1000"))
        high = tier(tier_id="high", notional_floor=Decimal("1000"))
        self.assertEqual(select_tier((low, high), Decimal("999.99"), 1).tier_id, "low")
        self.assertEqual(select_tier((low, high), Decimal("1000"), 1).tier_id, "high")

    def test_ambiguous_tiers_fail_closed(self):
        with self.assertRaises(ModelUnsupported):
            select_tier((tier(tier_id="a"), tier(tier_id="b")), Decimal("100"), 1)

    def test_long_and_short_liquidation_prices(self):
        long_price = liquidation_price(signed_qty=Decimal("1"), entry_price=Decimal("100"),
                                       isolated_margin=Decimal("50"), multiplier=Decimal("1"),
                                       tier=tier())
        short_price = liquidation_price(signed_qty=Decimal("-1"), entry_price=Decimal("100"),
                                        isolated_margin=Decimal("50"), multiplier=Decimal("1"),
                                        tier=tier())
        self.assertLess(long_price, Decimal("100"))
        self.assertGreater(short_price, Decimal("100"))
        self.assertGreater(liquidation_distance(Decimal("100"), long_price), Decimal(0))

    def test_liquidation_uses_mark_snapshot_and_pre_fee_breach(self):
        snapshot = LedgerStateSnapshot(
            trial_id="trial", timestamp=1, wallet_balance=Decimal("4"),
            unrealized_pnl=Decimal(0), pending_cashflows=Decimal(0),
            equity=Decimal("4"), eligible_collateral=Decimal("4"),
            position=Position("BTCUSDT", Decimal("1"), Decimal("100")),
            mark=Decimal("90"), maintenance_requirement=Decimal("5"),
            specs_version="spec", tier_id="tier-1")
        result = assess(snapshot, tier(), Decimal("50"))
        self.assertTrue(result.breached)
        self.assertEqual(result.action, "TOTAL_LIQUIDATION_INTENT")
        self.assertEqual(snapshot.equity, Decimal("4"))

    def test_partial_liquidation_only_when_tier_explicitly_supports_it(self):
        snapshot = LedgerStateSnapshot(
            "trial", 1, Decimal("4"), Decimal(0), Decimal(0), Decimal("4"),
            Decimal("4"), Position("BTCUSDT", Decimal("1"), Decimal("100")),
            Decimal("90"), Decimal("5"), "spec", "partial")
        result = assess(snapshot, tier(tier_id="partial",
                                       partial_liquidation_supported=True), Decimal("50"))
        self.assertEqual(result.action, "PARTIAL_LIQUIDATION_INTENT")


class RiskTests(unittest.TestCase):
    def _inputs(self, **changes) -> RiskInputs:
        values = dict(requested_qty=Decimal("10"), current_symbol_qty=Decimal(0),
                      other_gross_notional=Decimal(0), mark=Decimal("100"),
                      reconciled_equity=Decimal("1000"), peak_equity=Decimal("1000"),
                      estimated_fees=Decimal(0), adverse_known_funding=Decimal(0),
                      spec=spec(), tier=tier(), decision_time=100)
        values.update(changes)
        return RiskInputs(**values)

    def test_drawdown_boundaries_are_exact(self):
        expectations = (("0.0999", "1.00", RunState.RUNNING),
                        ("0.10", "0.75", RunState.RUNNING),
                        ("0.15", "0.50", RunState.RUNNING),
                        ("0.20", "0", RunState.PAUSED))
        for drawdown, cap, state in expectations:
            with self.subTest(drawdown=drawdown):
                actual_cap, actual_state, _ = drawdown_cap(Decimal(drawdown))
                self.assertEqual(actual_cap, Decimal(cap))
                self.assertEqual(actual_state, state)

    def test_gross_cap_reduces_never_amplifies(self):
        decision = RiskEngine().evaluate(self._inputs(requested_qty=Decimal("20")))
        self.assertTrue(decision.approved)
        self.assertEqual(decision.allowed_qty, Decimal("10"))
        self.assertLessEqual(abs(decision.allowed_qty), Decimal("20"))

    def test_extreme_request_is_capped_without_iteration_limit_artifact(self):
        wide_spec = spec(max_qty=Decimal("1000000"))
        decision = RiskEngine().evaluate(self._inputs(
            requested_qty=Decimal("999999"), spec=wide_spec))
        self.assertTrue(decision.approved)
        self.assertEqual(decision.allowed_qty, Decimal("10"))

    def test_other_symbol_gross_consumes_budget_without_netting(self):
        decision = RiskEngine().evaluate(self._inputs(requested_qty=Decimal("5"),
                                                     other_gross_notional=Decimal("800")))
        self.assertEqual(abs(decision.allowed_qty) * Decimal("100"), Decimal("200"))

    def test_final_symbol_exposure_includes_current_position(self):
        decision = RiskEngine().evaluate(self._inputs(requested_qty=Decimal("-20"),
                                                     current_symbol_qty=Decimal("10")))
        self.assertTrue(decision.approved)
        self.assertEqual(decision.allowed_qty, Decimal("-20"))
        self.assertEqual(abs(Decimal("10") + decision.allowed_qty) * Decimal("100"),
                         Decimal("1000"))

    def test_pyramiding_is_vetoed(self):
        decision = RiskEngine().evaluate(self._inputs(requested_qty=Decimal("1"),
                                                     current_symbol_qty=Decimal("1")))
        self.assertFalse(decision.approved)
        self.assertIn("pyramiding prohibited", decision.reasons)

    def test_sign_is_preserved_when_short_is_reduced(self):
        decision = RiskEngine().evaluate(self._inputs(requested_qty=Decimal("-20")))
        self.assertTrue(decision.approved)
        self.assertLess(decision.allowed_qty, Decimal(0))

    def test_missing_or_stale_inputs_pause(self):
        changes = ({"data_fresh": False}, {"mark_fresh": False},
                   {"costs_available": False}, {"funding_provenance": False},
                   {"spec": None}, {"tier": None})
        for change in changes:
            with self.subTest(change=change):
                decision = RiskEngine().evaluate(self._inputs(**change))
                self.assertEqual(decision.state, RunState.PAUSED)
                self.assertFalse(decision.approved)

    def test_simultaneous_missing_inputs_report_every_reason(self):
        control = RiskEngine().evaluate(self._inputs())
        self.assertTrue(control.approved)
        self.assertEqual(control.allowed_qty, Decimal("10"))
        cases = (
            ({"mark_fresh": False, "costs_available": False,
              "funding_provenance": False},
             ("mark stale", "cost missing", "funding provenance missing")),
            ({"data_fresh": False, "spec": None, "tier": None},
             ("required data stale", "spec missing", "tier missing")),
            # An input failure is reported before the drawdown veto is reached.
            ({"mark_fresh": False, "reconciled_equity": Decimal("800")},
             ("mark stale",)),
        )
        for changes, reasons in cases:
            with self.subTest(reasons=reasons):
                decision = RiskEngine().evaluate(self._inputs(**changes))
                self.assertFalse(decision.approved)
                self.assertEqual(decision.allowed_qty, Decimal(0))
                self.assertEqual(decision.state, RunState.PAUSED)
                self.assertEqual(decision.reasons, reasons)

    def test_invalid_equity_fails_closed(self):
        result = RiskEngine().evaluate(self._inputs(reconciled_equity=Decimal(0)))
        self.assertEqual(result.state, RunState.FAILED_CLOSED)

    def test_twenty_percent_drawdown_requires_exit_intent(self):
        result = RiskEngine().evaluate(self._inputs(reconciled_equity=Decimal("800")))
        self.assertEqual(result.state, RunState.PAUSED)
        self.assertTrue(result.exit_intent_required)
        self.assertEqual(result.allowed_qty, Decimal(0))


class ExecutionAndEngineTests(unittest.TestCase):
    def _risk(self, qty="10"):
        return RiskDecision(Decimal(qty), RunState.RUNNING, True, (), Decimal("1"))

    def test_positive_lag_is_mandatory(self):
        with self.assertRaisesRegex(InvariantBreach, "positive lag"):
            ExecutionSimulator().create_order(intent(), self._risk(), Decimal("100"), spec(), 0)

    def test_fill_before_earliest_time_is_rejected(self):
        simulator = ExecutionSimulator()
        order = simulator.create_order(intent(), self._risk(), Decimal("100"), spec(), 1)
        with self.assertRaisesRegex(InvariantBreach, "causal lag"):
            simulator.fill(order, fill_time=100, scenario=scenario(), fee=fee(), spec=spec())

    def test_buy_and_sell_shortfall_are_adverse_and_tick_rounded(self):
        simulator = ExecutionSimulator()
        for side, comparator in ((Side.BUY, lambda x: x >= Decimal("100")),
                                 (Side.SELL, lambda x: x <= Decimal("100"))):
            with self.subTest(side=side):
                order = simulator.create_order(intent(side=side), self._risk("10"),
                                               Decimal("100"), spec(), 1)
                result = simulator.fill(order, fill_time=101, scenario=scenario(),
                                        fee=fee(), spec=spec())
                self.assertTrue(comparator(result.fill_price))

    def test_partial_fill_rounds_quantity_toward_zero(self):
        simulator = ExecutionSimulator()
        order = simulator.create_order(intent(), self._risk("1.003"), Decimal("100"), spec(), 1)
        result = simulator.fill(order, fill_time=101, scenario=scenario("0"),
                                fee=fee(), spec=spec(), partial_fraction=Decimal("0.5"))
        self.assertEqual(result.qty, Decimal("0.501"))
        self.assertTrue(result.is_partial)

    def test_fee_snapshot_unknown_at_decision_is_rejected(self):
        simulator = ExecutionSimulator()
        order = simulator.create_order(intent(), self._risk(), Decimal("100"), spec(), 1)
        future_fee = FeeSnapshot(Decimal("0.001"), "synthetic", "linear_perpetual",
                                 101, 101, "future", "synthetic_fixture")
        with self.assertRaisesRegex(InvariantBreach, "not known"):
            simulator.fill(order, fill_time=101, scenario=scenario(), fee=future_fee,
                           spec=spec())

    def test_engine_is_deterministic_and_mechanical_only(self):
        step = MechanicalStep(intent(), Decimal("100"), Decimal("100"), spec(), tier(),
                              fee(), scenario("0"), latency_ms=1)
        one = BacktestEngine(trial_id="trial-1", start_time=100).run((step,))
        two = BacktestEngine(trial_id="trial-1", start_time=100).run((step,))
        self.assertEqual(one, two)
        self.assertEqual(one.classification, "MECHANICAL_FIXTURE_ONLY")
        self.assertEqual(one.positions[0].signed_qty, Decimal("10"))
        self.assertEqual(one.final_wallet, Decimal("9999.5"))

    def test_engine_applies_contractual_funding_before_risk(self):
        opening = MechanicalStep(intent(), Decimal("100"), Decimal("100"), spec(), tier(),
                                 fee(), scenario("0"), latency_ms=1)
        closing_intent = SyntheticIntent(
            intent_id="intent-2", trial_id="trial-1", symbol="BTCUSDT",
            side=Side.SELL, target_notional=Decimal("1000"), decision_time=200,
            available_time=200, fixture_id="G4-FX-011")
        settlement = FundingSettlement("fund-200", "BTCUSDT", 200, 200,
                                       Decimal("0.001"), Decimal("100"), "fund-hash")
        closing = MechanicalStep(closing_intent, Decimal("100"), Decimal("100"),
                                 spec(), tier(), fee(), scenario("0"), latency_ms=1,
                                 funding_settlements=(settlement,))
        engine = BacktestEngine(trial_id="trial-1", start_time=100)
        result = engine.run((opening, closing))
        kinds = [event.event_type.value for event in engine.events.events]
        self.assertLess(kinds.index("FUNDING_SETTLEMENT"), kinds.index("RISK_CHECK", 6))
        self.assertIn("FUNDING_CASHFLOW", kinds)
        self.assertEqual(result.final_wallet, Decimal("9998"))
        self.assertEqual(result.positions[0].signed_qty, Decimal(0))

    def test_engine_liquidation_is_breach_then_fill_then_fee(self):
        large_intent = SyntheticIntent(
            intent_id="intent-large", trial_id="trial-1", symbol="BTCUSDT",
            side=Side.BUY, target_notional=Decimal("10000"), decision_time=100,
            available_time=100, fixture_id="G4-FX-020")
        opening = MechanicalStep(large_intent, Decimal("100"), Decimal("100"),
                                 spec(), tier(), fee(), scenario("0"), latency_ms=1)
        probe = SyntheticIntent(
            intent_id="intent-probe", trial_id="trial-1", symbol="BTCUSDT",
            side=Side.SELL, target_notional=Decimal("10000"), decision_time=200,
            available_time=200, fixture_id="G4-FX-020")
        liquidation_step = MechanicalStep(
            probe, Decimal("0.05"), Decimal("0.05"), spec(), tier(), fee(),
            scenario("0"), latency_ms=1, liquidation_fill_price=Decimal("0.1"),
            liquidation_fee_rate=Decimal("0.01"), liquidation_latency_ms=1)
        engine = BacktestEngine(trial_id="trial-1", start_time=100)
        result = engine.run((opening, liquidation_step))
        kinds = [event.event_type.value for event in engine.events.events]
        breach = kinds.index("LIQUIDATION_BREACH")
        liq_fill = kinds.index("LIQUIDATION_FILL")
        fee_index = kinds.index("FEE_CASHFLOW", liq_fill)
        self.assertLess(breach, liq_fill)
        self.assertLess(liq_fill, fee_index)
        self.assertEqual(result.positions[0].signed_qty, Decimal(0))
        self.assertTrue(any(entry.component == "liquidation_fee"
                            for entry in engine.ledger.entries))


if __name__ == "__main__":
    unittest.main()
