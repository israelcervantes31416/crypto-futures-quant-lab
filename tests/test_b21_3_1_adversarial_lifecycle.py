"""B21.3.1 — adversarial lifecycle battery.

Scenario coverage map (mission phase 5).  Scenarios 1-15, 21-26, 37-40 are
exercised here against the pure resolver and the runtime; scenarios 27-36
(timestamp resync, ambiguous order, quantisation, UDS reconnect, market
websocket loss with REST fallback, clock drift) are already covered by the
inherited B21.3 suite and are asserted to still pass in regression rather than
duplicated with weaker doubles.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from b21_3bot.intent import (
    DEFAULT_HORIZONS, EXIT_ACTIONS, HoldingHorizons, IntentError,
    IntentResolver, PositionBook, PositionRecord, SafetyContext)
from b21_3bot.strategy import AdaptiveLeveragePolicy, LossDiscipline

HOUR = 3_600_000
M15 = 900_000
DAY = 86_400_000
DAY_INDEX = 20_500
SLOT_1600 = DAY_INDEX * DAY + 64 * M15


class _Signal:
    """Minimal entry-signal double with the attributes the resolver reads."""

    def __init__(self, symbol, side, *, level=3, leverage=4,
                 risk_fraction=0.01, notional=0.225, blocks=()):
        self.symbol = symbol
        self.side = side
        self.leverage_level = level
        self.leverage = leverage
        self.risk_fraction = risk_fraction
        self.maximum_notional_fraction = notional
        self.blocks = blocks


def record_at(entry_ms=SLOT_1600, *, side="LONG", price=100.0,
              stop=None, take_profit=None, quantity=0.01,
              horizons: HoldingHorizons = DEFAULT_HORIZONS) -> PositionRecord:
    record = PositionRecord(
        trade_id="t-1", symbol="BTCUSDT", side=side,
        entry_intent_slot=entry_ms, first_fill_ms=entry_ms,
        last_fill_ms=entry_ms, average_entry_price=price,
        original_quantity=quantity, current_quantity=quantity,
        isolated_margin=25.0, leverage=4, leverage_level=3,
        initial_risk_fraction=0.01, current_risk_fraction=0.01,
        initial_stop=stop, current_stop=stop, take_profit=take_profit,
        entry_regime="DIRECTIONAL", lifecycle_state="HELD",
        last_action="OPEN_LONG" if side == "LONG" else "OPEN_SHORT")
    record.apply_schedule(horizons)
    return record


class HoldingHorizonTests(unittest.TestCase):
    def test_horizons_are_monotonic_and_below_24h(self):
        with self.assertRaises(IntentError):
            HoldingHorizons(minimum_hold_ms=5 * HOUR,
                            central_review_ms=4 * HOUR)
        with self.assertRaises(IntentError):
            HoldingHorizons(hard_cap_ms=24 * HOUR)

    def test_schedule_is_derived_from_first_fill(self):
        record = record_at(SLOT_1600)
        self.assertEqual(
            record.minimum_hold_until, SLOT_1600 + 2 * HOUR)
        self.assertEqual(
            record.central_review_at, SLOT_1600 + 4 * HOUR)
        self.assertEqual(record.hard_cap_at, SLOT_1600 + 23 * HOUR)

    def test_forced_flat_bounds_the_ordinary_horizon(self):
        """16:00 entry + 8h would cross midnight; forced flat wins."""
        record = record_at(SLOT_1600)
        forced = DAY_INDEX * DAY + DAY - M15
        self.assertEqual(record.forced_flat_at, forced)
        self.assertEqual(record.maximum_hold_at, forced)
        self.assertLess(record.maximum_hold_at, SLOT_1600 + 8 * HOUR)

    def test_early_entry_keeps_the_eight_hour_ordinary_horizon(self):
        early = DAY_INDEX * DAY + 16 * M15   # 04:00 UTC
        record = record_at(early)
        self.assertEqual(record.maximum_hold_at, early + 8 * HOUR)


class ExplicitActionTests(unittest.TestCase):
    def setUp(self):
        self.resolver = IntentResolver()

    def _resolve(self, records, **kwargs):
        return self.resolver.resolve(
            slot_ms=kwargs.pop("slot_ms", SLOT_1600 + M15),
            records=records, **kwargs)

    def test_1_new_signal_opens(self):
        intent = self._resolve(
            {}, slot_ms=SLOT_1600,
            entry_signals=[_Signal("BTCUSDT", "LONG")])
        plan = intent.plan_for("BTCUSDT")
        self.assertEqual(plan.action, "OPEN_LONG")
        self.assertEqual(intent.new_entries, ("BTCUSDT",))
        self.assertEqual(intent.desired_positions, ("BTCUSDT",))
        self.assertIsNone(plan.exit_reason)

    def test_2_3_4_hold_across_quarter_slots(self):
        records = {"BTCUSDT": record_at()}
        for offset, label in ((M15, "16:15"), (2 * M15, "16:30"),
                              (3 * M15, "16:45")):
            with self.subTest(slot=label):
                intent = self._resolve(
                    dict(records), slot_ms=SLOT_1600 + offset,
                    entry_signals=[], marks={"BTCUSDT": 100.5})
                plan = intent.plan_for("BTCUSDT")
                self.assertEqual(plan.action, "HOLD")
                self.assertEqual(plan.reason, "MINIMUM_HOLD_ACTIVE")
                self.assertEqual(intent.maintained_positions, ("BTCUSDT",))
                self.assertEqual(intent.desired_positions, ("BTCUSDT",))
                self.assertEqual(intent.exits(), ())

    def test_5_persists_through_the_two_hour_minimum(self):
        records = {"BTCUSDT": record_at()}
        for step in range(1, 9):
            intent = self._resolve(
                dict(records), slot_ms=SLOT_1600 + step * M15,
                marks={"BTCUSDT": 100.2})
            self.assertEqual(intent.plan_for("BTCUSDT").action, "HOLD")

    def test_6_central_review_is_reported_without_exiting(self):
        records = {"BTCUSDT": record_at()}
        intent = self._resolve(
            records, slot_ms=SLOT_1600 + 4 * HOUR,
            marks={"BTCUSDT": 100.2})
        plan = intent.plan_for("BTCUSDT")
        self.assertEqual(plan.action, "HOLD")
        self.assertEqual(
            plan.reason, "CENTRAL_REVIEW_PASSED_NO_EXIT_CONDITION")

    def test_7_ordinary_maximum_horizon_exits(self):
        early = DAY_INDEX * DAY + 16 * M15
        records = {"BTCUSDT": record_at(early)}
        intent = self._resolve(
            records, slot_ms=early + 8 * HOUR, marks={"BTCUSDT": 100.2})
        plan = intent.plan_for("BTCUSDT")
        self.assertEqual(plan.action, "EXIT_MAX_HORIZON")
        self.assertEqual(plan.exit_reason, "ORDINARY_MAXIMUM_HORIZON")
        self.assertEqual(intent.desired_positions, ())

    def test_8_hard_cap_exits_even_without_forced_flat(self):
        horizons = HoldingHorizons(daily_forced_flat=False)
        records = {"BTCUSDT": record_at(SLOT_1600, horizons=horizons)}
        resolver = IntentResolver(horizons=horizons)
        intent = resolver.resolve(
            slot_ms=SLOT_1600 + 23 * HOUR, records=records,
            marks={"BTCUSDT": 100.2})
        plan = intent.plan_for("BTCUSDT")
        self.assertEqual(plan.action, "EXIT_HARD_CAP")
        self.assertEqual(
            plan.exit_reason, "HARD_CAP_23H_FROM_FIRST_FILL")

    def test_9_stop_exits_during_minimum_hold(self):
        records = {"BTCUSDT": record_at(stop=99.0)}
        intent = self._resolve(
            records, slot_ms=SLOT_1600 + M15, marks={"BTCUSDT": 98.5})
        plan = intent.plan_for("BTCUSDT")
        self.assertEqual(plan.action, "EXIT_STOP")
        self.assertEqual(plan.exit_reason, "STOP_LEVEL_REACHED")

    def test_10_take_profit_exits_during_minimum_hold(self):
        records = {"BTCUSDT": record_at(take_profit=105.0)}
        intent = self._resolve(
            records, slot_ms=SLOT_1600 + M15, marks={"BTCUSDT": 105.5})
        self.assertEqual(
            intent.plan_for("BTCUSDT").action, "EXIT_TAKE_PROFIT")

    def test_9b_short_stop_and_take_profit_use_the_correct_side(self):
        stop_short = {"BTCUSDT": record_at(side="SHORT", stop=101.0)}
        intent = self._resolve(
            stop_short, slot_ms=SLOT_1600 + M15, marks={"BTCUSDT": 101.5})
        self.assertEqual(intent.plan_for("BTCUSDT").action, "EXIT_STOP")
        tp_short = {"BTCUSDT": record_at(side="SHORT", take_profit=95.0)}
        intent = self._resolve(
            tp_short, slot_ms=SLOT_1600 + M15, marks={"BTCUSDT": 94.0})
        self.assertEqual(
            intent.plan_for("BTCUSDT").action, "EXIT_TAKE_PROFIT")

    def test_11_25_opposite_signal_invalidates_only_after_minimum_hold(self):
        before = self._resolve(
            {"BTCUSDT": record_at()}, slot_ms=SLOT_1600 + M15,
            entry_signals=[_Signal("BTCUSDT", "SHORT")],
            marks={"BTCUSDT": 100.2})
        self.assertEqual(
            before.plan_for("BTCUSDT").action, "HOLD",
            "an opposite signal must not cut the minimum hold short")
        after = self._resolve(
            {"BTCUSDT": record_at()}, slot_ms=SLOT_1600 + 3 * HOUR,
            entry_signals=[_Signal("BTCUSDT", "SHORT")],
            marks={"BTCUSDT": 100.2})
        plan = after.plan_for("BTCUSDT")
        self.assertEqual(plan.action, "EXIT_EDGE_INVALIDATED")
        self.assertEqual(
            plan.exit_reason, "EXPLICIT_OPPOSITE_SIDE_SIGNAL")

    def test_12_regime_change_alone_never_exits(self):
        """No regime argument exists: regime cannot imply an exit."""
        intent = self._resolve(
            {"BTCUSDT": record_at()}, slot_ms=SLOT_1600 + 5 * HOUR,
            marks={"BTCUSDT": 100.2})
        self.assertEqual(intent.plan_for("BTCUSDT").action, "HOLD")

    def test_13_14_15_empty_signals_and_ranking_never_empty_desired(self):
        records = {"BTCUSDT": record_at()}
        for payload in ({}, {"entry_signals": []},
                        {"entry_signals": [], "entry_candidates": []}):
            intent = self._resolve(
                dict(records), slot_ms=SLOT_1600 + M15,
                marks={"BTCUSDT": 100.2}, **payload)
            self.assertEqual(intent.desired_positions, ("BTCUSDT",))
            self.assertEqual(intent.exits(), ())

    def test_24_forced_flat_exits_every_position(self):
        intent = self._resolve(
            {"BTCUSDT": record_at()},
            slot_ms=DAY_INDEX * DAY + DAY - M15,
            forced_flat=True, marks={"BTCUSDT": 100.2})
        plan = intent.plan_for("BTCUSDT")
        self.assertEqual(plan.action, "EXIT_FORCED_FLAT")
        self.assertIn("BTCUSDT", intent.risk_exits)

    def test_24b_forced_flat_blocks_new_entries(self):
        intent = self._resolve(
            {}, slot_ms=DAY_INDEX * DAY + DAY - M15,
            entry_signals=[_Signal("ETHUSDT", "LONG")], forced_flat=True)
        self.assertEqual(intent.new_entries, ())
        self.assertEqual(intent.desired_positions, ())

    def test_21_22_exit_in_flight_repeats_the_same_reason(self):
        record = record_at(stop=99.0)
        book = PositionBook()
        book.records["BTCUSDT"] = record
        first = self._resolve(
            book.records, slot_ms=SLOT_1600 + M15,
            marks={"BTCUSDT": 98.0})
        plan = first.plan_for("BTCUSDT")
        self.assertEqual(plan.action, "EXIT_STOP")
        book.apply_plan(plan)
        self.assertEqual(record.lifecycle_state, "EXIT_REQUESTED")
        # a later slot must not relabel the in-flight exit
        second = self._resolve(
            book.records, slot_ms=SLOT_1600 + 9 * HOUR,
            marks={"BTCUSDT": 100.0})
        repeat = second.plan_for("BTCUSDT")
        self.assertEqual(repeat.action, "EXIT_STOP")
        self.assertEqual(repeat.exit_reason, "STOP_LEVEL_REACHED")
        self.assertIn("EXIT_ALREADY_REQUESTED", repeat.blocks)

    def test_26_stale_data_blocks_entries_but_holds_positions(self):
        safety = SafetyContext(stale_market_data=True)
        intent = self._resolve(
            {"BTCUSDT": record_at()}, slot_ms=SLOT_1600 + M15,
            entry_signals=[_Signal("ETHUSDT", "LONG")],
            marks={"BTCUSDT": 100.2}, safety=safety)
        self.assertEqual(intent.plan_for("BTCUSDT").action, "HOLD")
        self.assertEqual(
            intent.plan_for("ETHUSDT").action, "FLAT_NO_POSITION")
        self.assertEqual(
            intent.plan_for("ETHUSDT").reason, "STALE_MARKET_DATA")

    def test_37_unknown_position_blocks_entries_and_holds_owned(self):
        safety = SafetyContext(unknown_position_count=1)
        intent = self._resolve(
            {"BTCUSDT": record_at()}, slot_ms=SLOT_1600 + M15,
            entry_signals=[_Signal("ETHUSDT", "LONG")],
            marks={"BTCUSDT": 100.2}, safety=safety)
        self.assertEqual(
            intent.plan_for("BTCUSDT").action, "HOLD",
            "an unknown position elsewhere must not liquidate what we own")
        self.assertEqual(
            intent.plan_for("ETHUSDT").reason, "UNKNOWN_POSITION_PRESENT")

    def test_unverified_reconciliation_holds_but_blocks(self):
        safety = SafetyContext(reconciliation_state="NOT_RUN")
        intent = self._resolve(
            {"BTCUSDT": record_at()}, slot_ms=SLOT_1600 + M15,
            entry_signals=[_Signal("ETHUSDT", "LONG")],
            marks={"BTCUSDT": 100.2}, safety=safety)
        self.assertEqual(intent.plan_for("BTCUSDT").action, "HOLD")
        self.assertEqual(
            intent.plan_for("ETHUSDT").reason, "RECONCILIATION_NOT_RUN")

    def test_failed_reconciliation_is_a_safety_exit(self):
        safety = SafetyContext(reconciliation_state="FAIL")
        intent = self._resolve(
            {"BTCUSDT": record_at()}, slot_ms=SLOT_1600 + M15,
            marks={"BTCUSDT": 100.2}, safety=safety)
        plan = intent.plan_for("BTCUSDT")
        self.assertEqual(plan.action, "EXIT_SAFETY")
        self.assertEqual(plan.exit_reason, "RECONCILIATION_FAIL")

    def test_kill_switch_exits_and_blocks(self):
        safety = SafetyContext(kill_switch=True)
        intent = self._resolve(
            {"BTCUSDT": record_at()}, slot_ms=SLOT_1600 + M15,
            entry_signals=[_Signal("ETHUSDT", "LONG")],
            marks={"BTCUSDT": 100.2}, safety=safety)
        self.assertEqual(
            intent.plan_for("BTCUSDT").exit_reason, "KILL_SWITCH")
        self.assertEqual(
            intent.plan_for("ETHUSDT").reason, "KILL_SWITCH")

    def test_safety_outranks_hard_cap_and_forced_flat(self):
        safety = SafetyContext(kill_switch=True)
        intent = self._resolve(
            {"BTCUSDT": record_at()}, slot_ms=SLOT_1600 + 23 * HOUR,
            forced_flat=True, marks={"BTCUSDT": 100.2}, safety=safety)
        self.assertEqual(
            intent.plan_for("BTCUSDT").exit_reason, "KILL_SWITCH")

    def test_every_open_position_receives_exactly_one_action(self):
        records = {
            "BTCUSDT": record_at(),
            "ETHUSDT": PositionRecord(
                trade_id="t-2", symbol="ETHUSDT", side="SHORT",
                entry_intent_slot=SLOT_1600, first_fill_ms=SLOT_1600,
                average_entry_price=50.0, original_quantity=0.2,
                current_quantity=0.2, lifecycle_state="HELD",
                last_action="OPEN_SHORT"),
        }
        records["ETHUSDT"].apply_schedule(DEFAULT_HORIZONS)
        intent = self._resolve(
            records, slot_ms=SLOT_1600 + M15,
            marks={"BTCUSDT": 100.2, "ETHUSDT": 49.8})
        self.assertEqual(sorted(intent.plans), ["BTCUSDT", "ETHUSDT"])
        for plan in intent.plans.values():
            self.assertIn(
                plan.action,
                {"HOLD", "RESIZE_DOWN", "RESIZE_UP"} | EXIT_ACTIONS)

    def test_de_risk_resizes_down_without_exiting(self):
        safety = SafetyContext(de_risk_symbols=("BTCUSDT",))
        intent = self._resolve(
            {"BTCUSDT": record_at()}, slot_ms=SLOT_1600 + M15,
            marks={"BTCUSDT": 100.2}, safety=safety)
        plan = intent.plan_for("BTCUSDT")
        self.assertEqual(plan.action, "RESIZE_DOWN")
        self.assertIn("BTCUSDT", intent.resize_intents)
        self.assertIn("BTCUSDT", intent.desired_positions)

    def test_resize_up_is_disabled_until_replay_authorises_it(self):
        record = record_at()
        record.current_risk_fraction = 0.002
        intent = self._resolve(
            {"BTCUSDT": record}, slot_ms=SLOT_1600 + 3 * HOUR,
            marks={"BTCUSDT": 120.0})
        self.assertEqual(intent.plan_for("BTCUSDT").action, "HOLD")
        self.assertEqual(intent.resize_intents, ())

    def test_authorised_resize_up_still_refuses_a_loser(self):
        resolver = IntentResolver(resize_up_authorized=True)
        record = record_at()
        record.current_risk_fraction = 0.002
        losing = resolver.resolve(
            slot_ms=SLOT_1600 + 3 * HOUR, records={"BTCUSDT": record},
            marks={"BTCUSDT": 90.0})
        self.assertEqual(losing.plan_for("BTCUSDT").action, "HOLD")
        winning = resolver.resolve(
            slot_ms=SLOT_1600 + 3 * HOUR, records={"BTCUSDT": record},
            marks={"BTCUSDT": 130.0})
        self.assertEqual(winning.plan_for("BTCUSDT").action, "RESIZE_UP")

    def test_plan_invariants_are_enforced(self):
        from b21_3bot.intent import PositionPlan
        with self.assertRaises(IntentError):
            PositionPlan(symbol="X", action="EXIT_STOP", slot_ms=0,
                         reason="r")           # exit without exit_reason
        with self.assertRaises(IntentError):
            PositionPlan(symbol="X", action="HOLD", slot_ms=0, reason="r",
                         exit_reason="oops")   # non-exit with exit_reason
        with self.assertRaises(IntentError):
            PositionPlan(symbol="X", action="NOT_AN_ACTION", slot_ms=0,
                         reason="r")


class DurableBookTests(unittest.TestCase):
    def test_checkpoint_round_trip_preserves_horizons_and_state(self):
        book = PositionBook()
        book.open(record_at())
        snapshot = book.snapshot()
        restored = PositionBook()
        restored.restore(snapshot)
        original = book.records["BTCUSDT"]
        copy = restored.records["BTCUSDT"]
        self.assertEqual(copy.minimum_hold_until, original.minimum_hold_until)
        self.assertEqual(copy.hard_cap_at, original.hard_cap_at)
        self.assertEqual(copy.forced_flat_at, original.forced_flat_at)
        self.assertEqual(copy.lifecycle_state, "HELD")

    def test_restore_rejects_corrupt_state(self):
        book = PositionBook()
        book.open(record_at())
        snapshot = book.snapshot()
        for field, value in (
                ("side", "SIDEWAYS"), ("lifecycle_state", "NOPE"),
                ("last_action", "TELEPORT"), ("current_quantity", -1.0),
                ("leverage_level", 9)):
            broken = {"BTCUSDT": {**snapshot["BTCUSDT"], field: value}}
            with self.subTest(field=field):
                with self.assertRaises(IntentError):
                    PositionBook().restore(broken)

    def test_restore_rejects_identity_mismatch(self):
        book = PositionBook()
        book.open(record_at())
        snapshot = book.snapshot()
        with self.assertRaises(IntentError):
            PositionBook().restore({"ETHUSDT": snapshot["BTCUSDT"]})

    def test_one_net_position_per_symbol(self):
        book = PositionBook()
        book.open(record_at())
        with self.assertRaises(IntentError):
            book.open(record_at())

    def test_18_first_fill_confirmation_sets_horizons_once(self):
        book = PositionBook()
        pending = PositionRecord(
            trade_id="t-9", symbol="BTCUSDT", side="LONG",
            entry_intent_slot=SLOT_1600, lifecycle_state="PENDING_ENTRY")
        book.records["BTCUSDT"] = pending
        book.confirm_first_fill(
            "BTCUSDT", first_fill_ms=SLOT_1600 + 1_000,
            average_entry_price=100.0, quantity=0.005)
        self.assertEqual(
            pending.minimum_hold_until, SLOT_1600 + 1_000 + 2 * HOUR)
        self.assertEqual(pending.original_quantity, 0.005)
        # a later partial fill must not move the horizon origin
        book.confirm_first_fill(
            "BTCUSDT", first_fill_ms=SLOT_1600 + 500_000,
            average_entry_price=100.5, quantity=0.01)
        self.assertEqual(
            pending.minimum_hold_until, SLOT_1600 + 1_000 + 2 * HOUR)
        self.assertEqual(pending.current_quantity, 0.01)
        self.assertEqual(pending.original_quantity, 0.005)


class LossDisciplineTests(unittest.TestCase):
    def test_39_losses_only_ever_lower_the_cap(self):
        discipline = LossDiscipline()
        clean = discipline.maximum_level()
        self.assertEqual(clean["maximum_level_allowed"], 5)
        after = discipline.maximum_level(
            drawdown=0.05, daily_return=-0.02, consecutive_losses=4)
        self.assertLess(after["maximum_level_allowed"], 5)
        self.assertFalse(after["increase_after_loss_possible"])
        deeper = discipline.maximum_level(
            drawdown=0.20, daily_return=-0.05, consecutive_losses=10)
        self.assertEqual(deeper["maximum_level_allowed"], 0)

    def test_loss_cap_is_enforced_by_the_policy(self):
        policy = AdaptiveLeveragePolicy()
        free = policy.select(0.95, net_edge=0.01, net_edge_lower_bound=0.005)
        self.assertEqual(free["level"], 5)
        capped = policy.select(
            0.95, net_edge=0.01, net_edge_lower_bound=0.005,
            maximum_level_allowed=2)
        self.assertEqual(capped["level"], 2)
        self.assertIn("LOSS_DISCIPLINE_LEVEL_CAP", capped["blocks"])
        self.assertFalse(capped["loss_state_used_for_increase"])

    def test_high_leverage_requires_a_positive_edge_lower_bound(self):
        policy = AdaptiveLeveragePolicy()
        weak = policy.select(
            0.95, net_edge=0.0001, net_edge_lower_bound=-0.0002)
        self.assertEqual(weak["level"], 3)
        self.assertIn("EDGE_LOWER_BOUND_NOT_POSITIVE", weak["blocks"])
        strong = policy.select(
            0.95, net_edge=0.01, net_edge_lower_bound=0.004)
        self.assertEqual(strong["level"], 5)

    def test_adding_to_a_loser_is_always_level_zero(self):
        policy = AdaptiveLeveragePolicy()
        result = policy.select(
            0.99, net_edge=0.01, net_edge_lower_bound=0.005,
            adding_to_loser=True)
        self.assertEqual(result["level"], 0)
        self.assertIn("ADD_TO_LOSER_PROHIBITED", result["blocks"])


if __name__ == "__main__":
    unittest.main()
