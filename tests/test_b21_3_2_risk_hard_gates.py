"""B21.3.2 — the hard gates must evaluate aggregate beta and correlation.

Two P1s from the audit:

* ``RiskBook.permit_entry`` received ``maximum_absolute_factor_beta`` — the
  candidate's own beta — while ``risk_analytics`` already computed the
  exposure-weighted aggregate. Three individually permitted positions could
  therefore exceed the aggregate limit silently.
* ``correlated_factor_fraction_after`` was transported all the way into
  ``permit_entry`` and never compared against anything. A score or leverage
  penalty is not a hard gate.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from b21_3bot.config import RUNTIME_CONTRACT
from b21_3bot.safety import PositionRisk, RiskBook

from tests.test_b21_3_1_lifecycle_recovery import SLOT_1600
from tests.test_b21_3_2_intent_authority import (
    entry_runtime, process, record_closes)


def clean_book(**kwargs) -> RiskBook:
    return RiskBook(maximum_beta=1.0, maximum_es=0.025,
                    maximum_correlated_fraction=0.45, **kwargs)


def permit(book: RiskBook, **overrides) -> dict:
    payload = {
        "symbol": "BTCUSDT", "notional": 500.0, "equity": 5_000.0,
        "risk_fraction": 0.01, "beta_after": 0.4,
        "expected_shortfall_after": 0.01,
        "correlated_factor_fraction_after": 0.10,
    }
    payload.update(overrides)
    return book.permit_entry(**payload)


class AggregateBetaHardGateTests(unittest.TestCase):
    def test_aggregate_beta_within_limit_is_permitted(self):
        result = permit(clean_book(), beta_after=0.9)
        self.assertTrue(result["allowed"], result["reasons"])
        self.assertEqual(result["aggregate_beta_after"], 0.9)

    def test_aggregate_beta_above_limit_blocks(self):
        result = permit(clean_book(), beta_after=1.4)
        self.assertFalse(result["allowed"])
        self.assertIn("AGGREGATE_BETA", result["reasons"])

    def test_negative_aggregate_beta_is_judged_on_magnitude(self):
        result = permit(clean_book(), beta_after=-1.4)
        self.assertFalse(result["allowed"])
        self.assertIn("AGGREGATE_BETA", result["reasons"])

    def test_three_permitted_individual_betas_can_still_be_blocked(self):
        """The exact scenario the candidate beta hid."""
        book = clean_book()
        for index, symbol in enumerate(("AAAUSDT", "BBBUSDT")):
            book.positions[symbol] = PositionRisk(
                symbol=symbol, side="LONG", notional=500.0,
                open_risk_fraction=0.005, first_fill_ms=SLOT_1600,
                entry_price=100.0, current_price=100.0,
                leverage_level=1 + index)
        # each individual beta is a permissible 0.6, the aggregate is not
        individual = permit(book, symbol="CCCUSDT", beta_after=0.6)
        self.assertTrue(individual["allowed"], individual["reasons"])
        aggregate = permit(book, symbol="CCCUSDT", beta_after=1.8)
        self.assertFalse(aggregate["allowed"])
        self.assertIn("AGGREGATE_BETA", aggregate["reasons"])


class CorrelationHardGateTests(unittest.TestCase):
    def test_frozen_limit_is_declared_in_the_contract(self):
        self.assertTrue(RUNTIME_CONTRACT["correlation_hard_gate"])
        self.assertEqual(
            RUNTIME_CONTRACT["maximum_correlated_factor_fraction"], 0.45)

    def test_uncorrelated_candidate_is_permitted(self):
        result = permit(clean_book(), correlated_factor_fraction_after=0.10)
        self.assertTrue(result["allowed"], result["reasons"])

    def test_correlated_candidate_at_the_limit_is_permitted(self):
        result = permit(clean_book(), correlated_factor_fraction_after=0.45)
        self.assertTrue(result["allowed"], result["reasons"])

    def test_correlated_candidate_above_the_limit_is_blocked(self):
        result = permit(clean_book(), correlated_factor_fraction_after=0.46)
        self.assertFalse(result["allowed"])
        self.assertIn("CORRELATED_FACTOR_EXPOSURE", result["reasons"])

    def test_third_correlated_position_is_blocked(self):
        book = clean_book()
        for symbol in ("AAAUSDT", "BBBUSDT"):
            book.positions[symbol] = PositionRisk(
                symbol=symbol, side="LONG", notional=750.0,
                open_risk_fraction=0.005, first_fill_ms=SLOT_1600,
                entry_price=100.0, current_price=100.0, leverage_level=1)
        result = permit(
            book, symbol="CCCUSDT", correlated_factor_fraction_after=0.60)
        self.assertFalse(result["allowed"])
        self.assertIn("CORRELATED_FACTOR_EXPOSURE", result["reasons"])

    def test_reported_value_is_the_one_evaluated(self):
        result = permit(clean_book(), correlated_factor_fraction_after=0.33)
        self.assertEqual(
            result["correlated_factor_fraction_after"], 0.33)
        self.assertEqual(result["maximum_correlated_fraction"], 0.45)


class HardGateReceivesAggregateBetaTests(unittest.TestCase):
    """Captures the exact value the runtime hands to the hard gate."""

    def test_runtime_passes_aggregate_beta_not_candidate_beta(self):
        """Drives the real _execute_signal path up to the hard gate.

        A skipped test would prove nothing here, so the entry path is invoked
        directly and the values handed to permit_entry are captured. The
        sentinel raised straight after the gate stops the run before any order
        construction, so nothing reaches an exchange.
        """
        class _StopAfterGate(RuntimeError):
            pass

        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = entry_runtime(Path(directory))
            record_closes(runtime)
            decision = runtime.champion.evaluate(
                runtime.histories, runtime.market.latest, SLOT_1600,
                eligible_symbols={"BTCUSDT", "ETHUSDT"},
                portfolio_context=runtime._portfolio_context())
            self.assertTrue(
                decision.entry_signals,
                "the fixture must offer a signal to exercise the gate")
            signal = decision.entry_signals[0]

            analytics_seen: dict = {}
            original_eval = runtime.risk_analytics.evaluate

            def capture_analytics(*args, **kwargs):
                result = original_eval(*args, **kwargs)
                analytics_seen.update(result)
                return result

            captured: dict = {}
            original_permit = runtime.risk.permit_entry

            def capture_permit(**kwargs):
                captured.update(kwargs)
                original_permit(**kwargs)
                raise _StopAfterGate("hard gate reached")

            runtime.risk_analytics.evaluate = capture_analytics
            runtime.risk.permit_entry = capture_permit
            with self.assertRaises(_StopAfterGate):
                runtime._execute_signal(decision, signal)

            self.assertTrue(captured, "permit_entry must have been reached")
            self.assertIn("maximum_absolute_aggregate_beta_after",
                          analytics_seen)
            self.assertAlmostEqual(
                captured["beta_after"],
                analytics_seen["maximum_absolute_aggregate_beta_after"],
                places=12,
                msg="the hard gate must receive the AGGREGATE beta")
            self.assertAlmostEqual(
                captured["correlated_factor_fraction_after"],
                analytics_seen["correlated_factor_fraction"], places=12)
            self.assertAlmostEqual(
                captured["expected_shortfall_after"],
                analytics_seen["expected_shortfall_fraction"], places=12)

    def test_aggregate_and_candidate_beta_are_distinguishable(self):
        """Guards the previous test against a fixture where both coincide."""
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = entry_runtime(Path(directory))
            from b21_3bot.safety import PositionRisk as _PositionRisk

            runtime.risk.positions["ETHUSDT"] = _PositionRisk(
                symbol="ETHUSDT", side="SHORT", notional=600.0,
                open_risk_fraction=0.005, first_fill_ms=SLOT_1600,
                entry_price=50.0, current_price=50.0, leverage_level=1)
            equity = float(runtime.account["equity"])
            weights = {
                symbol: (row.notional / equity
                         * (1 if row.side == "LONG" else -1))
                for symbol, row in runtime.risk.positions.items()}
            analytics = runtime.risk_analytics.evaluate(
                runtime.histories, weights,
                candidate_symbol="BTCUSDT", candidate_weight=0.2)
            self.assertNotAlmostEqual(
                analytics["maximum_absolute_aggregate_beta_after"],
                analytics["maximum_absolute_factor_beta"], places=6,
                msg="with an offsetting position the aggregate must differ "
                    "from the candidate's own beta, otherwise the hard-gate "
                    "test could pass for the wrong reason")


class CorrelationNeverIncreasesExposureTests(unittest.TestCase):
    def test_correlation_penalty_only_reduces_leverage(self):
        from b21_3bot.strategy import AdaptiveLeveragePolicy

        policy = AdaptiveLeveragePolicy()
        clean = policy.select(
            0.95, net_edge=0.01, net_edge_lower_bound=0.005,
            correlation_penalty=0.0)
        correlated = policy.select(
            0.95, net_edge=0.01, net_edge_lower_bound=0.005,
            correlation_penalty=0.9)
        self.assertLessEqual(correlated["level"], clean["level"])
        self.assertLessEqual(
            correlated["risk_fraction"], clean["risk_fraction"])
        self.assertLessEqual(
            correlated["maximum_notional_fraction"],
            clean["maximum_notional_fraction"])


if __name__ == "__main__":
    unittest.main()
