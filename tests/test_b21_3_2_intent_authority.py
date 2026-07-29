"""B21.3.2 — the intent resolver must be the ONLY authority that opens.

B21.3.1 computed an intent and then, separately, iterated
``decision.entry_signals`` and called ``_execute_signal`` guarded only by
``allow_entries`` / mode / adapter / lease / operational_state /
``risk.entries_blocked_reason``.  A plan of ``FLAT_NO_POSITION`` produced by
the resolver for a *safety* reason — reconciliation FAIL, an unknown position,
an unknown order, stale market data, kill switch — did not stop the entry,
because none of those conditions is mirrored in
``risk.entries_blocked_reason``.

These tests are red on the B21.3.1 base HEAD and encode the corrected
contract: decision -> intent -> hard safety gates -> risk gates ->
``intent.new_entries`` -> execution, with no alternative path.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from b21_3bot.intent import SafetyContext

from tests.test_b21_3_1_lifecycle_recovery import (
    SLOT_1600, SLOT_CONTEXT, _Adapter, histories_at, latest_for,
    make_runtime, record_closes, seed_open_position)


def entry_runtime(directory: Path, *, slot: int = SLOT_1600):
    """Runtime at an hourly close where the champion does emit an entry.

    Market *eligibility* is stabilised deliberately: it depends on live feed
    freshness, has its own tests, and is not what these tests are about. What
    is exercised here is who is allowed to open once a signal exists.
    """
    runtime, values = make_runtime(Path(directory), slot)
    runtime.account["equity"] = 5_000.0
    runtime.day_start_equity = 5_000.0
    runtime.account["reconciliation"] = "PASS"
    runtime.operational_state = "RUNNING"
    runtime.market.eligible_symbols = (
        lambda *_args, **_kwargs: {"BTCUSDT", "ETHUSDT"})
    # A unit test has no live user stream and no live feed. Both are genuine
    # production blockers, which is why they must be declared healthy here
    # explicitly instead of being defaulted to healthy in the runtime.
    runtime.authenticated_stream_healthy = True
    runtime.market.last_event_ms = runtime.now_ms()
    # A never-synced exchange clock is correctly unhealthy and would block
    # everything, which would make every guard below pass for the wrong
    # reason. The live runtime syncs during bootstrap; this does the same.
    runtime.clock.sync(lambda: runtime.now_ms())
    return runtime, values


def record_executions(runtime) -> list[dict]:
    """Intercept entry execution without reaching the exchange."""
    calls: list[dict] = []

    def _capture(decision, signal):
        calls.append({"symbol": signal.symbol, "side": signal.side,
                      "decision_id": decision.decision_id})
        return None

    runtime._execute_signal = _capture
    return calls


def process(runtime, slot: int, *, allow_entries: bool = True):
    return runtime._process_decision(
        slot, slot_context={**SLOT_CONTEXT, "slot_ms": slot},
        allow_entries=allow_entries)


class EntrySignalFixtureTests(unittest.TestCase):
    """The fixture must really offer an entry, or the guards prove nothing."""

    def test_fixture_produces_an_entry_signal_and_executes_when_safe(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = entry_runtime(Path(directory))
            calls = record_executions(runtime)
            record_closes(runtime)
            decision = process(runtime, SLOT_1600)
            self.assertTrue(
                decision.entry_signals,
                "the fixture must offer at least one entry signal")
            self.assertEqual(
                [row["symbol"] for row in calls], ["BTCUSDT"],
                "with every safety condition clean the entry must execute")
            plan = runtime.latest_position_plans["BTCUSDT"]
            self.assertEqual(plan["action"], "OPEN_LONG")


class BlockedIntentNeverExecutesTests(unittest.TestCase):
    """Each safety condition must stop the entry at the intent, not later."""

    def _blocked(self, mutate, *, expected_reason: str):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = entry_runtime(Path(directory))
            mutate(runtime)
            calls = record_executions(runtime)
            record_closes(runtime)
            decision = process(runtime, SLOT_1600)
            self.assertTrue(
                decision.entry_signals,
                "the champion still offers a signal; the block must come "
                "from the intent, not from the absence of a signal")
            plan = runtime.latest_position_plans.get("BTCUSDT")
            self.assertIsNotNone(plan, "the symbol must receive a plan")
            self.assertEqual(plan["action"], "FLAT_NO_POSITION")
            self.assertEqual(plan["reason"], expected_reason)
            self.assertEqual(
                calls, [],
                f"_execute_signal must never run for a blocked intent "
                f"({expected_reason}); observed {calls}")
            self.assertEqual(runtime.intent_blocked_entries, 1)
            return runtime

    def test_reconciliation_fail_blocks_entry(self):
        self._blocked(
            lambda runtime: runtime.account.update(
                {"reconciliation": "FAIL"}),
            expected_reason="RECONCILIATION_FAIL")

    def test_unverified_reconciliation_blocks_entry(self):
        self._blocked(
            lambda runtime: runtime.account.update(
                {"reconciliation": "NOT_RUN"}),
            expected_reason="RECONCILIATION_NOT_RUN")

    def test_unknown_positions_block_entry(self):
        self._blocked(
            lambda runtime: runtime.account.update(
                {"unknown_positions": 1}),
            expected_reason="UNKNOWN_POSITION_PRESENT")

    def test_unknown_orders_block_entry(self):
        self._blocked(
            lambda runtime: runtime.account.update({"unknown_orders": 2}),
            expected_reason="UNKNOWN_ORDER_PRESENT")

    # These three conditions are DERIVED from live signals, so injecting the
    # field directly would prove nothing: _refresh_safety_state recomputes it.
    # Each drives the real signal the production runtime would see.
    def test_stale_market_data_blocks_entry(self):
        self._blocked(
            lambda runtime: setattr(
                runtime.market, "last_event_ms",
                runtime.now_ms() - 10 * 60_000),
            expected_reason="MARKET_FEED_UNHEALTHY")

    def test_kill_switch_blocks_entry(self):
        self._blocked(
            lambda runtime: runtime.risk.loss_guard(
                day_return=0.0,
                drawdown_fraction=runtime.risk.drawdown_kill + 0.01),
            expected_reason="KILL_SWITCH")

    def test_unhealthy_clock_blocks_entry(self):
        self._blocked(
            lambda runtime: setattr(
                runtime.clock, "healthy", lambda *_a, **_k: False),
            expected_reason="CLOCK_UNHEALTHY")

    def test_authenticated_stream_down_blocks_entry(self):
        self._blocked(
            lambda runtime: setattr(
                runtime, "authenticated_stream_healthy", False),
            expected_reason="AUTHENTICATED_STREAM_UNHEALTHY")

    def test_pending_ambiguous_order_blocks_entry(self):
        def unconfirmed_submission(runtime):
            runtime.lifecycle.create(
                trade_id="ambiguous", symbol="ETHUSDT", side="LONG",
                exchange_event_id="amb-signal")
            for target in ("DECISION", "ORDER_INTENT", "SUBMISSION_UNKNOWN"):
                runtime.lifecycle.transition(
                    "ambiguous", target,
                    exchange_event_id=f"amb-{target}")

        self._blocked(
            unconfirmed_submission,
            expected_reason="PENDING_AMBIGUOUS_ORDER")

    def test_protective_coverage_failure_blocks_entry(self):
        self._blocked(
            lambda runtime: runtime.protective_coverage_failed.add("ETHUSDT"),
            expected_reason="PROTECTIVE_COVERAGE_FAILED")


class HeldPositionNeverReEnteredTests(unittest.TestCase):
    def test_hold_plan_produces_no_new_entry(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, values = entry_runtime(Path(directory))
            seed_open_position(runtime, values)
            calls = record_executions(runtime)
            record_closes(runtime)
            process(runtime, SLOT_1600)
            plan = runtime.latest_position_plans["BTCUSDT"]
            self.assertIn(plan["action"], {"HOLD", "RESIZE_DOWN"})
            self.assertEqual(
                calls, [],
                "a symbol already held must never be opened again")

    def test_exit_plan_produces_no_new_entry(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, values = entry_runtime(Path(directory))
            seed_open_position(runtime, values, entry_slot=SLOT_1600 - 82_800_000)
            calls = record_executions(runtime)
            record_closes(runtime)
            process(runtime, SLOT_1600)
            plan = runtime.latest_position_plans["BTCUSDT"]
            self.assertTrue(plan["action"].startswith("EXIT_"))
            self.assertEqual(
                calls, [],
                "a symbol being exited must never be opened in the same slot")


class ExecutionFollowsIntentOnlyTests(unittest.TestCase):
    def test_execution_is_driven_by_new_entries_not_entry_signals(self):
        """Even a hand-forged extra signal cannot open without a plan."""
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = entry_runtime(Path(directory))
            calls = record_executions(runtime)
            record_closes(runtime)
            original = runtime.intents.resolve

            def resolve_without_entries(**kwargs):
                intent = original(**kwargs)
                # simulate a resolver that declines every new entry
                object.__setattr__(intent, "new_entries", ())
                return intent

            runtime.intents.resolve = resolve_without_entries
            decision = process(runtime, SLOT_1600)
            self.assertTrue(decision.entry_signals)
            self.assertEqual(
                calls, [],
                "entry_signals must never be a source of execution authority")

    def test_allow_entries_false_still_blocks(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = entry_runtime(Path(directory))
            calls = record_executions(runtime)
            record_closes(runtime)
            process(runtime, SLOT_1600, allow_entries=False)
            self.assertEqual(calls, [])


class SafetyContextWiringTests(unittest.TestCase):
    """Every SafetyContext field must be load-bearing, not decorative."""

    def test_runtime_safety_context_reports_every_condition(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = entry_runtime(Path(directory))
            runtime.account.update({
                "reconciliation": "PASS", "unknown_positions": 0,
                "unknown_orders": 0})
            clean = runtime._safety_context()
            self.assertIsInstance(clean, SafetyContext)
            allowed, reason = clean.entries_allowed()
            self.assertTrue(allowed, f"clean context blocked by {reason}")

            # Derived conditions are driven through their real signals; the
            # ones the runtime genuinely owns are set directly.
            runtime.market.last_event_ms = runtime.now_ms() - 10 * 60_000
            runtime.clock.healthy = lambda *_a, **_k: False
            runtime.authenticated_stream_healthy = False
            runtime.account.update({
                "reconciliation": "FAIL", "unknown_positions": 3,
                "unknown_orders": 4})
            runtime.lifecycle.create(
                trade_id="amb", symbol="XRPUSDT", side="LONG",
                exchange_event_id="amb-signal")
            for target in ("DECISION", "ORDER_INTENT", "SUBMISSION_UNKNOWN"):
                runtime.lifecycle.transition(
                    "amb", target, exchange_event_id=f"amb-{target}")
            runtime.protective_coverage_failed.add("Y")
            runtime.de_risk_symbols.add("Z")
            dirty = runtime._safety_context()
            self.assertTrue(dirty.stale_market_data)
            self.assertFalse(dirty.clock_healthy)
            self.assertFalse(dirty.authenticated_stream_healthy)
            self.assertTrue(dirty.reconciliation_failed)
            self.assertEqual(dirty.unknown_position_count, 3)
            self.assertEqual(dirty.unknown_order_count, 4)
            self.assertEqual(dirty.pending_ambiguous_order_count, 1)
            self.assertIn("Y", dirty.protective_coverage_failed)
            self.assertIn("Z", dirty.de_risk_symbols)
            blocked, _ = dirty.entries_allowed()
            self.assertFalse(blocked)


if __name__ == "__main__":
    unittest.main()
