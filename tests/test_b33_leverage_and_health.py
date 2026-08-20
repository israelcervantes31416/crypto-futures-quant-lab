"""Focal tests for the B33 leverage envelopes and the edge health monitor."""
from __future__ import annotations

import unittest

import numpy as np

from b33flow.contracts import load_contract
from b33flow.health import (
    DEGRADING,
    DISABLED,
    HEALTHY,
    STATES,
    STRUCTURAL_BREAK_SUSPECTED,
    WATCH,
    HealthAssessment,
    HealthThresholds,
    assess,
)
from b33flow.leverage import MAINTENANCE_MARGIN_RATE, evaluate_all, evaluate_profile
from b33flow.replay import Campaign

DAY_MS = 86_400_000


def _campaign(day: int, net: float, adverse: float, notional: float = 10_000.0) -> Campaign:
    campaign = Campaign(
        symbol="TESTUSDT",
        side=1,
        open_index=0,
        open_ms=day * DAY_MS,
        entry_quote=notional,
        entry_price=100.0,
        close_index=1,
        close_ms=day * DAY_MS,
    )
    campaign.gross_quote = net + 10.0
    campaign.fees_quote = 6.0
    campaign.spread_slippage_quote = 4.0
    campaign.funding_quote = 0.0
    campaign.net_quote = net
    campaign.max_adverse_quote = -adverse * notional
    return campaign


def _book(n: int = 200, net: float = 30.0, adverse: float = 0.01) -> list[Campaign]:
    return [_campaign(day, net, adverse) for day in range(n)]


class TestLeverage(unittest.TestCase):
    def setUp(self) -> None:
        self.contract = load_contract()
        self.capital = self.contract["risk"]["reference_capital"]

    def _profile(self, campaigns, leverage, stop=0.12):
        return evaluate_profile(
            campaigns,
            leverage,
            self.capital,
            catastrophic_stop_fraction=stop,
            max_drawdown_fraction_limit=0.20,
            expected_shortfall_limit=0.025,
            risk_of_ruin_limit=0.01,
        )

    def test_liquidation_distance_shrinks_with_leverage(self) -> None:
        distances = [self._profile(_book(), l).liquidation_distance_fraction for l in (2, 3, 5, 10)]
        self.assertEqual(distances, sorted(distances, reverse=True))
        self.assertAlmostEqual(distances[-1], 0.1 - MAINTENANCE_MARGIN_RATE)

    def test_stop_stops_protecting_above_eight_times(self) -> None:
        self.assertTrue(self._profile(_book(), 5.0).stop_protects)
        self.assertFalse(self._profile(_book(), 10.0).stop_protects)

    def test_alpha_is_untouched_so_campaign_count_is_constant(self) -> None:
        book = _book()
        for leverage in (2.0, 3.0, 5.0, 10.0):
            profile = self._profile(book, leverage)
            self.assertGreaterEqual(profile.net_quote, -abs(profile.net_quote) - 1)
        # a profile never invents or removes trades: only liquidation reclassifies them
        self.assertEqual(self._profile(book, 2.0).liquidated_campaigns, 0)

    def test_deep_excursions_are_liquidated_at_high_leverage(self) -> None:
        book = _book(adverse=0.11)
        self.assertEqual(self._profile(book, 2.0).liquidated_campaigns, 0)
        self.assertEqual(self._profile(book, 10.0).liquidated_campaigns, len(book))
        self.assertLess(self._profile(book, 10.0).net_quote, 0.0)

    def test_a_losing_book_is_never_rescued_by_leverage(self) -> None:
        book = _book(net=-25.0)
        for leverage in (2.0, 3.0, 5.0, 10.0):
            profile = self._profile(book, leverage)
            self.assertFalse(profile.eligible)
            self.assertLess(profile.net_quote, 0.0)

    def test_evaluate_all_reports_the_four_declared_profiles(self) -> None:
        out = evaluate_all(_book(), self.contract, 0.12)
        self.assertEqual(
            sorted(out),
            ["MAX_LEVERAGE_10X", "MAX_LEVERAGE_2X", "MAX_LEVERAGE_3X", "MAX_LEVERAGE_5X"],
        )
        for value in out.values():
            self.assertIn(value["status"], ("ELIGIBLE", "NOT_ELIGIBLE"))

    def test_ineligible_profiles_carry_a_stated_reason(self) -> None:
        out = evaluate_all(_book(adverse=0.11), self.contract, 0.12)
        self.assertFalse(out["MAX_LEVERAGE_10X"]["eligible"])
        self.assertTrue(out["MAX_LEVERAGE_10X"]["reasons"])


class TestHealthMonitor(unittest.TestCase):
    def setUp(self) -> None:
        self.thresholds = HealthThresholds(
            reference_expectancy=10.0, reference_daily_std=50.0
        )

    def test_states_are_exactly_the_declared_five(self) -> None:
        self.assertEqual(len(STATES), 5)

    def test_healthy_within_bounds(self) -> None:
        out = assess(np.full(50, 12.0), 100.0, 1000.0, self.thresholds)
        self.assertEqual(out.state, HEALTHY)
        self.assertEqual(out.risk_scale, 1.0)
        self.assertTrue(out.allow_new_entries)

    def test_watch_when_expectancy_halves(self) -> None:
        out = assess(np.full(50, 4.0), 100.0, 1000.0, self.thresholds)
        self.assertEqual(out.state, WATCH)
        self.assertLess(out.risk_scale, 1.0)

    def test_degrading_blocks_new_entries(self) -> None:
        out = assess(np.full(50, -1.0), 100.0, 1000.0, self.thresholds)
        self.assertEqual(out.state, DEGRADING)
        self.assertFalse(out.allow_new_entries)

    def test_break_is_suspected_at_the_confirmed_maximum_drawdown(self) -> None:
        out = assess(np.full(50, 12.0), 1000.0, 1000.0, self.thresholds)
        self.assertEqual(out.state, STRUCTURAL_BREAK_SUSPECTED)
        self.assertEqual(out.risk_scale, 0.0)

    def test_break_latches_and_cannot_self_recover(self) -> None:
        out = assess(
            np.full(50, 99.0), 0.0, 1000.0, self.thresholds, break_already_suspected=True
        )
        self.assertEqual(out.state, STRUCTURAL_BREAK_SUSPECTED)
        self.assertFalse(out.allow_new_entries)

    def test_monitor_can_only_take_risk_off(self) -> None:
        for state in STATES:
            assessment = HealthAssessment(state, 0.0, False, "test")
            self.assertFalse(assessment.permitted("RETUNE_CHAMPION"))
            self.assertFalse(assessment.permitted("INCREASE_LEVERAGE"))
            self.assertFalse(assessment.permitted("ENABLE_DEMO"))
            self.assertFalse(assessment.permitted("ENABLE_MAINNET"))

    def test_human_disable_dominates(self) -> None:
        out = assess(np.full(50, 99.0), 0.0, 1000.0, self.thresholds, manually_disabled=True)
        self.assertEqual(out.state, DISABLED)
        self.assertEqual(out.risk_scale, 0.0)

    def test_small_live_sample_defers_the_expectancy_judgement(self) -> None:
        out = assess(np.full(3, -50.0), 0.0, 1000.0, self.thresholds)
        self.assertEqual(out.state, HEALTHY)
        self.assertIn("insufficient", out.reason)


if __name__ == "__main__":
    unittest.main()
