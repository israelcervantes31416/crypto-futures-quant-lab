"""B21.3.2 — the safety gate's inputs must be driven, not just declared.

Transporting a field into ``SafetyContext`` is not wiring it.  Six of the seven
fields added for the SafetyContext P1 were initialised in ``__init__``, read in
``_safety_context`` and never written by anything, so those gates could never
fire — the identical defect to the correlation limit that was passed into
``permit_entry`` and never evaluated.  Each test here drives a real runtime
signal and asserts the gate reacts.
"""
from __future__ import annotations

import contextlib
import tempfile
import unittest
from pathlib import Path

from b21_3bot.safety import reconcile_account

from tests.test_b21_3_1_lifecycle_recovery import (
    SLOT_1615, make_runtime, seed_open_position)


def healthy(directory: Path):
    runtime, values = make_runtime(directory, SLOT_1615)
    runtime.account["reconciliation"] = "PASS"
    runtime.authenticated_stream_healthy = True
    runtime.market.last_event_ms = runtime.now_ms()
    # A never-synced clock is correctly unhealthy, and the live runtime syncs
    # during bootstrap; these tests are about the other gates, so the clock is
    # synced here rather than left in its fail-closed initial state.
    runtime.clock.sync(lambda: runtime.now_ms())
    return runtime, values


#: B21.3.3 desactivo el de-risk de la campana natural: su utilidad economica no
#: esta evaluada y cada reduccion paga una comision taker. Estas pruebas siguen
#: siendo valiosas y no se borran: verifican el MECANISMO -- aritmetica del
#: disparo, realizacion economica en el replay, no borrar un de-risk fijado por
#: otro -- con el interruptor puesto explicitamente. Asi, el dia que se evalue y
#: se reactive, el mecanismo ya esta probado; y la decision de tenerlo apagado
#: por defecto se prueba aparte, en test_b21_3_3_de_risk_decision.py.
@contextlib.contextmanager
def de_risk_enabled():
    from b21_3bot.config import RUNTIME_CONTRACT

    previous = RUNTIME_CONTRACT["de_risk_enabled"]
    RUNTIME_CONTRACT["de_risk_enabled"] = True
    try:
        yield
    finally:
        RUNTIME_CONTRACT["de_risk_enabled"] = previous


class _Rest:
    def __init__(self, *, positions=(), normal=(), algo=()):
        self.base_url = "https://demo-fapi.binance.com"
        self._positions = list(positions)
        self._normal = list(normal)
        self._algo = list(algo)

    def positions(self):
        return list(self._positions)

    def open_orders(self, symbol=None):
        return list(self._normal)

    def open_algo_orders(self, symbol=None):
        return list(self._algo)


class BaselineTests(unittest.TestCase):
    def test_a_healthy_runtime_allows_entries(self):
        """Otherwise every test below would pass by blocking everything."""
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = healthy(Path(directory))
            allowed, reason = runtime._safety_context().entries_allowed()
            self.assertTrue(allowed, reason)


class KillSwitchTests(unittest.TestCase):
    def test_drawdown_kill_raises_the_kill_switch(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = healthy(Path(directory))
            runtime.risk.loss_guard(
                day_return=0.0,
                drawdown_fraction=runtime.risk.drawdown_kill + 0.01)
            context = runtime._safety_context()
            self.assertTrue(context.kill_switch)
            allowed, reason = context.entries_allowed()
            self.assertFalse(allowed)
            self.assertEqual(reason, "KILL_SWITCH")

    def test_daily_loss_kill_raises_the_kill_switch(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = healthy(Path(directory))
            runtime.risk.loss_guard(
                day_return=-(runtime.risk.daily_loss_limit + 0.01),
                drawdown_fraction=0.0)
            self.assertTrue(runtime._safety_context().kill_switch)

    def test_an_ordinary_block_is_not_a_kill_switch(self):
        """Not every block is lethal; conflating them would hide the real one."""
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = healthy(Path(directory))
            runtime.risk.entries_blocked_reason = (
                "PROTECTIVE_COVERAGE_REPAIR")
            context = runtime._safety_context()
            self.assertFalse(context.kill_switch)
            allowed, reason = context.entries_allowed()
            self.assertFalse(allowed)
            self.assertEqual(reason, "PROTECTIVE_COVERAGE_REPAIR")


class ClockTests(unittest.TestCase):
    def test_an_unhealthy_clock_blocks_entries(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = healthy(Path(directory))
            runtime.clock.healthy = lambda *_a, **_k: False
            context = runtime._safety_context()
            self.assertFalse(context.clock_healthy)
            allowed, reason = context.entries_allowed()
            self.assertFalse(allowed)
            self.assertEqual(reason, "CLOCK_UNHEALTHY")

    def test_an_unmeasurable_clock_is_treated_as_unhealthy(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = healthy(Path(directory))

            def explode(*_a, **_k):
                raise RuntimeError("clock probe failed")

            runtime.clock.healthy = explode
            self.assertFalse(runtime._safety_context().clock_healthy)


class MarketFeedTests(unittest.TestCase):
    def test_a_stale_feed_blocks_entries(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = healthy(Path(directory))
            runtime.market.last_event_ms = runtime.now_ms() - 10 * 60_000
            context = runtime._safety_context()
            self.assertFalse(context.market_feed_healthy)
            self.assertTrue(context.stale_market_data)
            allowed, _ = context.entries_allowed()
            self.assertFalse(allowed)

    def test_market_data_stale_is_recomputed_not_latched(self):
        """A stale flag that never clears would freeze the bot forever."""
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = healthy(Path(directory))
            runtime.market.last_event_ms = runtime.now_ms() - 10 * 60_000
            self.assertTrue(runtime._safety_context().stale_market_data)
            runtime.market.last_event_ms = runtime.now_ms()
            self.assertFalse(runtime._safety_context().stale_market_data)


class UnknownSymbolTests(unittest.TestCase):
    def test_reconciliation_reports_which_symbol_is_unknown(self):
        rest = _Rest(
            positions=[{"symbol": "XRPUSDT", "positionAmt": "5"}],
            algo=[{"symbol": "XRPUSDT", "clientAlgoId": "someone-else-1"}])
        result = reconcile_account(rest, {})
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(
            result["unknown_position_symbols"], ["XRPUSDT"],
            "a tally cannot say which symbol to refuse")
        self.assertEqual(result["unknown_order_symbols"], ["XRPUSDT"])

    def test_the_runtime_carries_those_symbols_into_the_gate(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = healthy(Path(directory))
            runtime.account["unknown_position_symbols"] = ["XRPUSDT"]
            context = runtime._safety_context()
            self.assertEqual(context.unknown_symbols, ("XRPUSDT",))


class AmbiguousOrderTests(unittest.TestCase):
    def test_an_unconfirmed_submission_blocks_new_entries(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = healthy(Path(directory))
            runtime.lifecycle.create(
                trade_id="ambiguous-1", symbol="BTCUSDT", side="LONG",
                exchange_event_id="amb-signal")
            for target in ("DECISION", "ORDER_INTENT", "SUBMISSION_UNKNOWN"):
                runtime.lifecycle.transition(
                    "ambiguous-1", target,
                    exchange_event_id=f"amb-{target}")
            context = runtime._safety_context()
            self.assertEqual(context.pending_ambiguous_order_count, 1)
            allowed, reason = context.entries_allowed()
            self.assertFalse(
                allowed,
                "a second order beside an ambiguous one is how one becomes two")
            self.assertEqual(reason, "PENDING_AMBIGUOUS_ORDER")

    def test_a_resolved_order_stops_blocking(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = healthy(Path(directory))
            runtime.lifecycle.create(
                trade_id="ambiguous-2", symbol="BTCUSDT", side="LONG",
                exchange_event_id="amb2-signal")
            for target in ("DECISION", "ORDER_INTENT", "SUBMISSION_UNKNOWN"):
                runtime.lifecycle.transition(
                    "ambiguous-2", target,
                    exchange_event_id=f"amb2-{target}")
            self.assertFalse(
                runtime._safety_context().entries_allowed()[0])
            runtime.lifecycle.transition(
                "ambiguous-2", "RECONCILED",
                exchange_event_id="amb2-resolved")
            self.assertEqual(
                runtime._safety_context().pending_ambiguous_order_count, 0)
            self.assertTrue(runtime._safety_context().entries_allowed()[0])


class DeRiskTests(unittest.TestCase):
    def _open(self, directory: Path):
        runtime, values = healthy(directory)
        seed_open_position(runtime, values, initial_risk_usdt=0.01 * 2.0)
        return runtime

    def _threshold(self, runtime):
        from b21_3bot.config import RUNTIME_CONTRACT

        return float(RUNTIME_CONTRACT["de_risk_threshold_fraction_of_kill"])

    def test_the_trigger_is_declared_in_the_contract_not_hardcoded(self):
        """A parameter I chose must be visible, with its honest provenance."""
        from b21_3bot.config import RUNTIME_CONTRACT

        self.assertGreater(
            RUNTIME_CONTRACT["de_risk_threshold_fraction_of_kill"], 0.0)
        self.assertLess(
            RUNTIME_CONTRACT["de_risk_threshold_fraction_of_kill"], 1.0,
            "de-risking must begin BEFORE the lethal threshold")
        self.assertFalse(
            RUNTIME_CONTRACT["de_risk_evaluated_by_replay"],
            "no replay evaluated this trigger and the contract must say so")
        self.assertTrue(RUNTIME_CONTRACT["de_risk_reason"])

    def test_a_loss_state_de_risks_open_positions(self):
        with de_risk_enabled():
            with tempfile.TemporaryDirectory() as directory:
                runtime = self._open(Path(directory))
                runtime.account["drawdown"] = (
                    runtime.risk.drawdown_kill * self._threshold(runtime))
                context = runtime._safety_context()
                self.assertIn("BTCUSDT", context.de_risk_symbols)

    def test_just_below_the_trigger_does_not_de_risk(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = self._open(Path(directory))
            runtime.account["drawdown"] = (
                runtime.risk.drawdown_kill * self._threshold(runtime) * 0.9)
            self.assertEqual(
                runtime._safety_context().de_risk_symbols, (),
                "the trigger must be a threshold, not always-on")

    def test_the_trigger_fires_before_the_kill_switch(self):
        """Trim the book before freezing it, or the reduction never happens."""
        with de_risk_enabled():
            with tempfile.TemporaryDirectory() as directory:
                runtime = self._open(Path(directory))
                runtime.account["drawdown"] = (
                    runtime.risk.drawdown_kill * self._threshold(runtime))
                context = runtime._safety_context()
                self.assertIn("BTCUSDT", context.de_risk_symbols)
                self.assertFalse(
                    context.kill_switch,
                    "de-risking must engage while trading is still permitted")

    def test_a_daily_loss_short_of_the_kill_also_de_risks(self):
        with de_risk_enabled():
            with tempfile.TemporaryDirectory() as directory:
                runtime = self._open(Path(directory))
                runtime.account["day_return"] = (
                    -runtime.risk.daily_loss_limit * self._threshold(runtime))
                self.assertIn(
                    "BTCUSDT", runtime._safety_context().de_risk_symbols)

    def test_recomputing_never_erases_a_de_risk_set_elsewhere(self):
        """Losing a de-risk instruction is worse than keeping a stale one."""
        with de_risk_enabled():
            with tempfile.TemporaryDirectory() as directory:
                runtime = self._open(Path(directory))
                runtime.de_risk_symbols.add("ETHUSDT")
                runtime.account["drawdown"] = 0.0
                runtime.account["day_return"] = 0.0
                context = runtime._safety_context()
                self.assertIn(
                    "ETHUSDT", context.de_risk_symbols,
                    "an externally flagged de-risk must survive the refresh")
                runtime.account["drawdown"] = runtime.risk.drawdown_kill / 2.0
                both = runtime._safety_context().de_risk_symbols
                self.assertIn("ETHUSDT", both)
                self.assertIn("BTCUSDT", both)

    def test_no_loss_means_no_de_risk(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = self._open(Path(directory))
            runtime.account["drawdown"] = 0.0
            runtime.account["day_return"] = 0.0
            self.assertEqual(
                runtime._safety_context().de_risk_symbols, ())

    def test_de_risking_never_adds_exposure(self):
        """A loss may only reduce: it must not authorise a single new entry."""
        with tempfile.TemporaryDirectory() as directory:
            runtime = self._open(Path(directory))
            runtime.account["drawdown"] = runtime.risk.drawdown_kill / 2.0
            records = runtime._sync_position_records()
            # A mark above the stop, so this exercises de-risking rather than
            # a stop exit (which is what a mark below the stop would give).
            mark = float(records["BTCUSDT"].current_stop) + 1.0
            intent = runtime.intents.resolve(
                slot_ms=SLOT_1615 + 3 * 3_600_000,
                records=records, marks={"BTCUSDT": mark},
                safety=runtime._safety_context())
            self.assertEqual(intent.new_entries, ())
            plan = intent.plan_for("BTCUSDT")
            self.assertIn(
                plan.action, {"RESIZE_DOWN", "HOLD"},
                "de-risking reduces or holds; it never scales in")


class NoDecorativeFieldTests(unittest.TestCase):
    def test_every_safety_field_is_written_somewhere(self):
        """Guards the whole class of defect, not just today's instances."""
        import dataclasses

        from b21_3bot.intent import SafetyContext

        source = (Path(__file__).resolve().parents[1]
                  / "b21_3bot" / "runtime.py").read_text(encoding="utf-8")
        refresh = source[source.index("def _refresh_safety_state"):
                         source.index("def _safety_context")]
        driven = {
            "kill_switch": "kill_switch_active",
            "clock_healthy": "clock_healthy",
            "market_feed_healthy": "market_data_stale",
            "stale_market_data": "market_data_stale",
            "unknown_symbols": "unknown_symbols",
            "pending_ambiguous_order_count": "pending_ambiguous_orders",
            # Kept in its own set so recomputing it cannot erase a de-risk
            # flagged by anything else; the gate receives the union.
            "de_risk_symbols": "loss_de_risk_symbols",
        }
        for field, attribute in driven.items():
            self.assertIn(
                f"self.{attribute} =", refresh,
                f"{field} is read by the gate but never written")
        declared = {f.name for f in dataclasses.fields(SafetyContext)}
        self.assertTrue(set(driven).issubset(declared))


if __name__ == "__main__":
    unittest.main()
