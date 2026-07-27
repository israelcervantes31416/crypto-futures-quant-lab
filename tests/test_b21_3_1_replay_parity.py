"""B21.3.1 — replay/runtime lifecycle parity, transition by transition."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from b21_3bot.intent import DEFAULT_HORIZONS, SafetyContext
from b21_3bot.replay import (
    LifecycleReplay, compare_matrices, plan_fingerprint)

from tests.test_b21_3_1_lifecycle_recovery import (
    DAY, DAY_INDEX, HOUR, M15, SLOT_1600, SLOT_CONTEXT, _Adapter,
    histories_at, latest_for, make_runtime, record_closes,
    seed_open_position)


def slot_sequence(count: int, *, start: int = SLOT_1600) -> list[int]:
    return [start + index * M15 for index in range(count)]


class ReplayParityTests(unittest.TestCase):
    def test_replay_holds_across_off_hour_slots_like_the_runtime(self):
        replay = LifecycleReplay(symbols=("BTCUSDT", "ETHUSDT"))
        opened = False
        for slot in slot_sequence(5):
            values = histories_at(slot)
            latest = {s: latest_for(h) for s, h in values.items()}
            outcome = replay.step(
                slot_ms=slot, histories=values, latest=latest)
            if slot == SLOT_1600:
                self.assertEqual(
                    outcome["intent"].new_entries, ("BTCUSDT",))
                opened = True
            else:
                plan = outcome["intent"].plan_for("BTCUSDT")
                self.assertIsNotNone(
                    plan, "the replay must keep planning for the position")
                self.assertEqual(plan.action, "HOLD")
        self.assertTrue(opened)
        self.assertEqual(sorted(replay.book.records), ["BTCUSDT"])
        report = replay.report()
        self.assertEqual(report["actions"]["HOLD"], 4)
        self.assertEqual(report["round_trips"], 0)
        self.assertFalse(report["economic_parity_established"])

    def test_runtime_and_replay_agree_transition_by_transition(self):
        """Identical inputs must produce byte-identical lifecycle plans."""
        horizons = DEFAULT_HORIZONS
        safety = SafetyContext(reconciliation_state="PASS")
        runtime_rows: list[dict] = []
        replay_rows: list[dict] = []

        # ---- replay side: seed the same open position, then step
        replay = LifecycleReplay(symbols=("BTCUSDT", "ETHUSDT"),
                                 horizons=horizons)
        values = histories_at(SLOT_1600)
        entry_price = float(values["BTCUSDT"][-1].close)
        from b21_3bot.intent import PositionRecord
        record = PositionRecord(
            trade_id="shared", symbol="BTCUSDT", side="LONG",
            entry_intent_slot=SLOT_1600, first_fill_ms=SLOT_1600,
            last_fill_ms=SLOT_1600, average_entry_price=entry_price,
            original_quantity=0.01, current_quantity=0.01,
            isolated_margin=25.0, leverage=4, leverage_level=3,
            initial_risk_fraction=0.01, current_risk_fraction=0.01,
            initial_stop=entry_price - 500.0,
            current_stop=entry_price - 500.0,
            entry_regime="DIRECTIONAL", lifecycle_state="HELD",
            last_action="OPEN_LONG")
        replay.book.open(record)
        # the champion must not re-enter the same symbol the same day
        replay.champion.mark_entered("BTCUSDT", SLOT_1600)

        for slot in slot_sequence(4, start=SLOT_1600 + M15):
            step_values = histories_at(slot)
            latest = {s: latest_for(h) for s, h in step_values.items()}
            outcome = replay.step(
                slot_ms=slot, histories=step_values, latest=latest,
                safety=safety)
            plan = outcome["intent"].plan_for("BTCUSDT")
            replay_rows.append(plan_fingerprint(plan))

            with tempfile.TemporaryDirectory() as directory:
                runtime, run_values = make_runtime(Path(directory), slot)
                seed_open_position(runtime, run_values)
                # align the entry price so quantities and marks match
                trade = runtime.ledger.open["BTCUSDT"]
                trade.entry_price = entry_price
                trade.initial_risk_usdt = 0.01 * 500.0
                runtime.account["reconciliation"] = "PASS"
                record_closes(runtime)
                runtime._process_decision(
                    slot, slot_context={**SLOT_CONTEXT, "slot_ms": slot},
                    allow_entries=False)
                runtime_rows.append(
                    plan_fingerprint(
                        runtime.latest_position_plans["BTCUSDT"]))

        result = compare_matrices(runtime_rows, replay_rows)
        self.assertEqual(
            result["status"], "PASS",
            f"lifecycle divergence: {result['differences']}")
        self.assertEqual(result["difference_count"], 0)
        self.assertEqual(result["runtime_sha256"], result["replay_sha256"])
        self.assertEqual(len(runtime_rows), 4)

    def test_parity_comparison_detects_an_injected_divergence(self):
        """The comparator must not be vacuously green."""
        base = [{"symbol": "BTCUSDT", "action": "HOLD", "slot_ms": 1,
                 "reason": "NO_EXIT_CONDITION", "exit_reason": None}]
        drifted = [{**base[0], "action": "EXIT_MAX_HORIZON",
                    "exit_reason": "ORDINARY_MAXIMUM_HORIZON"}]
        result = compare_matrices(base, drifted)
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["difference_count"], 2)
        fields = {row["field"] for row in result["differences"]}
        self.assertEqual(fields, {"action", "exit_reason"})

    def test_parity_comparison_detects_length_mismatch(self):
        row = {"symbol": "X", "action": "HOLD", "slot_ms": 1,
               "reason": "r", "exit_reason": None}
        result = compare_matrices([row, row], [row])
        self.assertEqual(result["status"], "FAIL")
        self.assertFalse(result["length_match"])

    def test_replay_reaches_forced_flat_and_records_the_round_trip(self):
        replay = LifecycleReplay(symbols=("BTCUSDT", "ETHUSDT"))
        # open at 16:00, then jump to the 23:45 decision
        for slot in (SLOT_1600, DAY_INDEX * DAY + DAY - M15):
            values = histories_at(slot)
            latest = {s: latest_for(h) for s, h in values.items()}
            replay.step(slot_ms=slot, histories=values, latest=latest)
        self.assertEqual(replay.book.records, {})
        trades = replay.trade_matrix()
        self.assertEqual(len(trades), 1)
        self.assertIn("FORCED_FLAT", trades[0]["exit_reason"])
        report = replay.report()
        self.assertEqual(report["round_trips"], 1)
        self.assertTrue(report["event_matrix_sha256"])

    def test_replay_is_deterministic(self):
        def run():
            replay = LifecycleReplay(symbols=("BTCUSDT", "ETHUSDT"))
            for slot in slot_sequence(6):
                values = histories_at(slot)
                latest = {s: latest_for(h) for s, h in values.items()}
                replay.step(
                    slot_ms=slot, histories=values, latest=latest)
            return replay.report()

        first = run()
        second = run()
        self.assertEqual(
            first["event_matrix_sha256"], second["event_matrix_sha256"])
        self.assertEqual(
            first["trade_matrix_sha256"], second["trade_matrix_sha256"])

    def test_hard_cap_parity_between_replay_and_runtime(self):
        slot = SLOT_1600 + M15
        entry = slot - 23 * HOUR
        from b21_3bot.intent import PositionRecord
        replay = LifecycleReplay(symbols=("BTCUSDT", "ETHUSDT"))
        values = histories_at(slot)
        entry_price = float(values["BTCUSDT"][-1].close)
        record = PositionRecord(
            trade_id="cap", symbol="BTCUSDT", side="LONG",
            entry_intent_slot=entry, first_fill_ms=entry,
            average_entry_price=entry_price, original_quantity=0.01,
            current_quantity=0.01, leverage=4, leverage_level=3,
            initial_risk_fraction=0.01, current_risk_fraction=0.01,
            lifecycle_state="HELD", last_action="OPEN_LONG")
        replay.book.open(record)
        replay.champion.mark_entered("BTCUSDT", entry)
        latest = {s: latest_for(h) for s, h in values.items()}
        outcome = replay.step(
            slot_ms=slot, histories=values, latest=latest)
        replay_plan = plan_fingerprint(outcome["intent"].plan_for("BTCUSDT"))

        with tempfile.TemporaryDirectory() as directory:
            runtime, run_values = make_runtime(Path(directory), slot)
            seed_open_position(runtime, run_values, entry_slot=entry)
            runtime.ledger.open["BTCUSDT"].entry_price = entry_price
            runtime.account["reconciliation"] = "PASS"
            record_closes(runtime)
            runtime._process_decision(
                slot, slot_context={**SLOT_CONTEXT, "slot_ms": slot},
                allow_entries=False)
            runtime_plan = plan_fingerprint(
                runtime.latest_position_plans["BTCUSDT"])

        self.assertEqual(runtime_plan["action"], "EXIT_HARD_CAP")
        result = compare_matrices([runtime_plan], [replay_plan])
        self.assertEqual(
            result["status"], "PASS", str(result["differences"]))


if __name__ == "__main__":
    unittest.main()
