"""B21.3.2 — the journal is the authority across the crash window.

Durable order per slot: journal the LIFECYCLE action, mutate the book in
memory, transmit, then checkpoint.  B21.3.1 did not replay those journal
actions on restore, so a crash between the journal write and the checkpoint
lost ``EXIT_REQUESTED``: the next slot re-planned the position as HOLD and
silently abandoned an exit that may already have been sent to the exchange.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from b21_3bot.runtime import Runtime

from tests.test_b21_3_1_lifecycle_recovery import (
    HOUR, M15, SLOT_1600, SLOT_1615, SLOT_1630, SLOT_CONTEXT, _Adapter,
    _Lease, histories_at, latest_for, make_runtime, record_closes,
    seed_open_position)


def restart(root: Path, slot: int):
    """Fresh Runtime on the same root, as a supervisor restart would do."""
    stamp = slot + 5_000
    recovered = Runtime(root=root, now_ms=lambda: stamp)
    for symbol, history in histories_at(slot).items():
        recovered.market.seed(symbol, history)
        recovered.market.latest[symbol].update(latest_for(history))
    recovered._restore_checkpoint(recovered.checkpoint.load())
    recovered.mode = "DEMO"
    recovered.adapter = _Adapter()
    # Without an account lease the runtime deliberately transmits nothing, so
    # the restarted engine needs one to be able to dispatch the recovered exit.
    recovered.lease = _Lease(
        lease_id="restart", owner_pid=1, issued_ms=stamp,
        expires_ms=stamp + 3_600_000,
        authenticated_host="https://demo-fapi.binance.com",
        account_reconciled=True, config_sha256="test")
    recovered.operational_state = "RUNNING"
    recovered.account["reconciliation"] = "PASS"
    recovered.authenticated_stream_healthy = True
    recovered.market.last_event_ms = recovered.now_ms()
    recovered.market.eligible_symbols = (
        lambda *_a, **_k: {"BTCUSDT", "ETHUSDT"})
    return recovered


class CrashBetweenJournalAndCheckpointTests(unittest.TestCase):
    def test_exit_requested_is_rebuilt_from_the_journal(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime, values = make_runtime(root, SLOT_1615)
            runtime.account["reconciliation"] = "PASS"
            entry_price = float(values["BTCUSDT"][-1].close)
            seed_open_position(
                runtime, values, initial_risk_usdt=0.01 * 2.0)
            # checkpoint FIRST, so the exit lands only in the journal
            runtime._checkpoint()
            checkpoint_sequence = runtime.journal.sequence
            runtime.market.latest["BTCUSDT"]["mark_price"] = entry_price - 3.0
            closes = record_closes(runtime)
            # the crash: the journal advances, the final checkpoint never lands
            runtime._checkpoint = lambda: None
            runtime._process_decision(
                SLOT_1615,
                slot_context={**SLOT_CONTEXT, "slot_ms": SLOT_1615},
                allow_entries=False)
            self.assertEqual(len(closes), 1)
            self.assertEqual(closes[0]["reason"], "STOP_LEVEL_REACHED")
            self.assertGreater(
                runtime.journal.sequence, checkpoint_sequence,
                "the exit action must be journalled after the checkpoint")

            # crash: no further checkpoint is written
            recovered = restart(root, SLOT_1630)
            self.assertIn("BTCUSDT", recovered.ledger.open)
            self.assertGreaterEqual(
                recovered.counters.get("lifecycle_actions_replayed", 0), 1)
            # price recovers well above the stop: without journal replay the
            # position would be re-planned as HOLD and the exit abandoned
            recovered.market.latest["BTCUSDT"]["mark_price"] = (
                entry_price + 5.0)
            resumed = record_closes(recovered)
            recovered._process_decision(
                SLOT_1630,
                slot_context={**SLOT_CONTEXT, "slot_ms": SLOT_1630},
                allow_entries=False)
            plan = recovered.latest_position_plans["BTCUSDT"]
            self.assertEqual(
                plan["action"], "EXIT_STOP",
                "the journalled exit must survive a crash before checkpoint")
            self.assertEqual(plan["exit_reason"], "STOP_LEVEL_REACHED")
            self.assertEqual(
                {row["reason"] for row in resumed}, {"STOP_LEVEL_REACHED"},
                "exactly one exit reason; never a second, different one")

    def test_hold_is_rebuilt_and_does_not_become_an_exit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime, values = make_runtime(root, SLOT_1615)
            runtime.account["reconciliation"] = "PASS"
            seed_open_position(runtime, values)
            runtime._checkpoint()
            record_closes(runtime)
            runtime._process_decision(
                SLOT_1615,
                slot_context={**SLOT_CONTEXT, "slot_ms": SLOT_1615},
                allow_entries=False)
            self.assertEqual(
                runtime.latest_position_plans["BTCUSDT"]["action"], "HOLD")

            recovered = restart(root, SLOT_1630)
            closes = record_closes(recovered)
            recovered._process_decision(
                SLOT_1630,
                slot_context={**SLOT_CONTEXT, "slot_ms": SLOT_1630},
                allow_entries=False)
            self.assertEqual(
                recovered.latest_position_plans["BTCUSDT"]["action"], "HOLD")
            self.assertEqual(closes, [])
            self.assertIn("BTCUSDT", recovered.ledger.open)

    def test_replay_never_duplicates_the_exit_order(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime, values = make_runtime(root, SLOT_1615)
            runtime.account["reconciliation"] = "PASS"
            # entry far in the past so the hard cap fires deterministically
            seed_open_position(
                runtime, values, entry_slot=SLOT_1615 - 23 * HOUR)
            runtime._checkpoint()
            closes = record_closes(runtime)
            runtime._process_decision(
                SLOT_1615,
                slot_context={**SLOT_CONTEXT, "slot_ms": SLOT_1615},
                allow_entries=False)
            self.assertEqual(len(closes), 1)

            recovered = restart(root, SLOT_1630)
            resumed = record_closes(recovered)
            recovered._process_decision(
                SLOT_1630,
                slot_context={**SLOT_CONTEXT, "slot_ms": SLOT_1630},
                allow_entries=False)
            plan = recovered.latest_position_plans["BTCUSDT"]
            self.assertTrue(plan["action"].startswith("EXIT_"))
            self.assertIn("EXIT_ALREADY_REQUESTED", plan["blocks"])
            self.assertEqual(
                {row["reason"] for row in resumed},
                {"HARD_CAP_23H_FROM_FIRST_FILL"})

    def test_replayed_actions_never_open_a_new_position(self):
        """A recovered exit must not be confused with an entry authority."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime, values = make_runtime(root, SLOT_1600)
            runtime.account["reconciliation"] = "PASS"
            seed_open_position(
                runtime, values, entry_slot=SLOT_1600 - 23 * HOUR)
            runtime._checkpoint()
            record_closes(runtime)
            runtime._process_decision(
                SLOT_1600,
                slot_context={**SLOT_CONTEXT, "slot_ms": SLOT_1600},
                allow_entries=False)

            recovered = restart(root, SLOT_1600 + M15)
            executed: list[str] = []
            recovered._execute_signal = (
                lambda decision, signal: executed.append(signal.symbol))
            record_closes(recovered)
            recovered._process_decision(
                SLOT_1600 + M15,
                slot_context={**SLOT_CONTEXT, "slot_ms": SLOT_1600 + M15},
                allow_entries=True)
            self.assertEqual(executed, [])


if __name__ == "__main__":
    unittest.main()
