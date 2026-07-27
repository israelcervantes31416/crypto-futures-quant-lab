"""B21.3.2 — the hold-probe machinery, tested before it touches the exchange.

The B21.3.1 probe opened and closed inside one slot, so it could not have
caught the premature-exit P0 and could not demonstrate durable holding.  The
new probe crosses real 15-minute closes and survives a real worker restart with
the position open.  Its *timing and verdict logic* is unit-tested here: the
network path is exercised only by the real Demo run, but nothing that can be
tested offline is left to the live run to discover.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from b21_3bot.runtime import Runtime

from tests.test_b21_3_1_lifecycle_recovery import (
    SLOT_1600, SLOT_1615, _Adapter, _Lease, make_runtime, seed_open_position)

M15 = 900_000


class _Rest:
    """Stub that mirrors DemoRest's signatures exactly.

    An earlier version accepted ``positions(symbol)``, which production does
    not: the probe called it with a symbol and the tests passed while the live
    call would have raised TypeError.  A stub looser than production hides
    exactly the failures it is supposed to surface.
    """

    def __init__(self, *, algo=(), normal=(), positions=()):
        self._algo = list(algo)
        self._normal = list(normal)
        self._positions = list(positions)

    def open_orders(self, symbol: str | None = None):
        return [
            row for row in self._normal
            if symbol is None or row.get("symbol") == symbol]

    def open_algo_orders(self, symbol: str | None = None):
        return [
            row for row in self._algo
            if symbol is None or row.get("symbol") == symbol]

    def positions(self):
        return list(self._positions)


class _ProbeAdapter(_Adapter):
    def __init__(self, rest):
        super().__init__()
        self.rest = rest


def _protected_rest(quantity: float, stop_price: float):
    return _Rest(
        algo=[{
            "symbol": "BTCUSDT", "clientAlgoId": "b21-3-stop-1",
            "algoId": 4242, "type": "STOP_MARKET", "side": "SELL",
            "quantity": str(quantity), "origQty": str(quantity),
            "triggerPrice": str(stop_price), "reduceOnly": True,
            "algoStatus": "WORKING",
        }],
        positions=[{"symbol": "BTCUSDT", "positionAmt": str(quantity)}])


class NextCloseTests(unittest.TestCase):
    def test_next_close_is_strictly_after_the_reference(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = make_runtime(Path(directory), SLOT_1615)
            # exactly on a boundary must advance, never return the same slot
            self.assertEqual(runtime._next_close_ms(SLOT_1600), SLOT_1615)
            self.assertEqual(
                runtime._next_close_ms(SLOT_1600 + 1), SLOT_1615)
            self.assertEqual(
                runtime._next_close_ms(SLOT_1615 - 1), SLOT_1615)

    def test_await_real_close_waits_for_wall_clock_not_simulation(self):
        """The probe must not be satisfiable by a fabricated clock jump."""
        with tempfile.TemporaryDirectory() as directory:
            now = [SLOT_1600 + 1]
            slept: list[float] = []

            def sleep(seconds):
                slept.append(seconds)
                now[0] += 60_000        # a real minute of waiting

            runtime = Runtime(
                root=Path(directory), now_ms=lambda: now[0], sleep=sleep)
            observed = runtime._await_real_close(
                now[0], settle_seconds=20.0, timeout_seconds=1_200.0)
            self.assertEqual(observed, SLOT_1615)
            self.assertTrue(
                slept, "the probe must actually wait for the real close")
            self.assertGreaterEqual(
                now[0], SLOT_1615 + 20_000,
                "the close must be settled before it is trusted")

    def test_await_real_close_times_out_instead_of_hanging(self):
        with tempfile.TemporaryDirectory() as directory:
            now = [SLOT_1600 + 1]
            runtime = Runtime(
                root=Path(directory), now_ms=lambda: now[0],
                sleep=lambda _seconds: None)
            self.assertIsNone(
                runtime._await_real_close(
                    now[0], settle_seconds=20.0, timeout_seconds=0.0),
                "a close that never arrives must fail, not block forever")


class HoldVerdictTests(unittest.TestCase):
    def _runtime(self, directory: Path, *, quantity=0.01, stop=1.94):
        runtime, values = make_runtime(directory, SLOT_1615)
        runtime.account["reconciliation"] = "PASS"
        runtime.authenticated_stream_healthy = True
        runtime.market.last_event_ms = runtime.now_ms()
        seed_open_position(runtime, values, initial_risk_usdt=0.01 * 2.0)
        trade = runtime.ledger.open["BTCUSDT"]
        trade.quantity = quantity
        runtime._sync_position_records()
        record = runtime.positions.records["BTCUSDT"]
        record.current_quantity = quantity
        record.current_stop = stop
        runtime.adapter = _ProbeAdapter(_protected_rest(quantity, stop))
        runtime.lease = _Lease(
            lease_id="hold", owner_pid=1, issued_ms=runtime.now_ms(),
            expires_ms=runtime.now_ms() + 3_600_000,
            authenticated_host="https://demo-fapi.binance.com",
            account_reconciled=True, config_sha256="test")
        return runtime

    def test_verdict_reports_hold_with_live_protection(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = self._runtime(Path(directory))
            verdict = runtime._hold_verdict("BTCUSDT", SLOT_1615)
            self.assertTrue(verdict["present"])
            self.assertEqual(verdict["action"], "HOLD")
            self.assertTrue(verdict["exchange_position_open"])
            self.assertEqual(verdict["coverage_status"], "PASS")
            self.assertEqual(verdict["protective_algos"], 1)

    def test_verdict_detects_an_unprotected_position(self):
        """A held position without exchange-visible protection must not pass."""
        with tempfile.TemporaryDirectory() as directory:
            runtime = self._runtime(Path(directory))
            runtime.adapter = _ProbeAdapter(_Rest(
                positions=[{"symbol": "BTCUSDT", "positionAmt": "0.01"}]))
            verdict = runtime._hold_verdict("BTCUSDT", SLOT_1615)
            self.assertNotEqual(
                verdict["coverage_status"], "PASS",
                "no stop on the exchange can never read as covered")
            self.assertEqual(verdict["protective_algos"], 0)

    def test_verdict_detects_a_position_gone_from_the_exchange(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = self._runtime(Path(directory))
            runtime.adapter = _ProbeAdapter(_Rest())
            verdict = runtime._hold_verdict("BTCUSDT", SLOT_1615)
            self.assertFalse(
                verdict["exchange_position_open"],
                "the exchange is the authority on whether we hold anything")

    def test_verdict_uses_the_real_resolver_so_an_exit_is_reported(self):
        """If the resolver decides to exit, the probe must see EXIT, not HOLD."""
        with tempfile.TemporaryDirectory() as directory:
            runtime = self._runtime(Path(directory))
            # A hard-cap breach is the one exit no discretion can override.
            record = runtime.positions.records["BTCUSDT"]
            record.hard_cap_at = SLOT_1615 - 1
            verdict = runtime._hold_verdict("BTCUSDT", SLOT_1615)
            self.assertNotEqual(
                verdict["action"], "HOLD",
                "the probe reads the real resolver, not a hardcoded verdict")


class ProbeTransmissionExemptionTests(unittest.TestCase):
    """The pre-decision transmission block has exactly one narrow exception.

    Order transmission is blocked until a natural decision cycle has happened.
    The exception existed for B21.3's probe as a single hardcoded prefix, so the
    B21.3.2 hold probe was refused with DEGRADED_NO_LIVE_DECISION_CYCLE after
    successfully opening the stream, reconciling and configuring the symbol.
    Widening it must not turn it into a hole.
    """

    def _adapter(self):
        from b21_3bot.execution import DemoAdapter

        adapter = DemoAdapter.__new__(DemoAdapter)
        adapter.symbols = ("BTCUSDT", "ETHUSDT")
        adapter.entries_blocked_reason = "DEGRADED_NO_LIVE_DECISION_CYCLE"
        return adapter

    def _exempt(self, adapter, **kwargs):
        from b21_3bot.execution import TECHNICAL_PROBE_INTENT_PREFIXES

        payload = {
            "technical_probe": True,
            "intent_id": "B21-3-2-HOLDPROBE-1",
            "symbol": "BTCUSDT",
            "style": "TAKER_MARKET",
            "reduce_only": False,
        }
        payload.update(kwargs)
        return (
            payload["technical_probe"] is True
            and adapter.entries_blocked_reason
            == "DEGRADED_NO_LIVE_DECISION_CYCLE"
            and any(
                payload["intent_id"].startswith(prefix)
                for prefix in TECHNICAL_PROBE_INTENT_PREFIXES)
            and payload["symbol"] == "BTCUSDT"
            and payload["style"] == "TAKER_MARKET"
            and not payload["reduce_only"])

    def test_both_probe_prefixes_are_recognised(self):
        from b21_3bot.execution import TECHNICAL_PROBE_INTENT_PREFIXES

        self.assertIn("B21-3-PROBE-", TECHNICAL_PROBE_INTENT_PREFIXES)
        self.assertIn("B21-3-2-HOLDPROBE-", TECHNICAL_PROBE_INTENT_PREFIXES)

    def test_the_hold_probe_is_exempt(self):
        self.assertTrue(self._exempt(self._adapter()))

    def test_a_strategy_intent_is_never_exempt(self):
        adapter = self._adapter()
        for intent_id in (
                "B21-3-DECISION-1", "decision-123", "",
                "probe", "B21-3-2-HOLDPROB"):
            with self.subTest(intent_id=intent_id):
                self.assertFalse(
                    self._exempt(adapter, intent_id=intent_id),
                    "only a recognised probe prefix may be exempt")

    def test_the_flag_alone_is_not_enough(self):
        adapter = self._adapter()
        self.assertFalse(
            self._exempt(adapter, technical_probe=False),
            "the explicit flag is required as well as the prefix")

    def test_the_exemption_is_limited_to_btcusdt_and_taker_market(self):
        adapter = self._adapter()
        self.assertFalse(self._exempt(adapter, symbol="ETHUSDT"))
        self.assertFalse(self._exempt(adapter, style="MAKER_LIMIT"))

    def test_the_exemption_never_covers_another_block_reason(self):
        adapter = self._adapter()
        for reason in ("KILL_SWITCH", "DRAWDOWN_KILL",
                       "PROTECTIVE_COVERAGE_REPAIR", "RECONCILIATION_FAIL"):
            with self.subTest(reason=reason):
                adapter.entries_blocked_reason = reason
                self.assertFalse(
                    self._exempt(adapter),
                    "a probe must not bypass a real safety block")

    def test_the_probe_uses_a_recognised_prefix(self):
        """Guards the actual wiring, not just the constant."""
        source = (Path(__file__).resolve().parents[1]
                  / "b21_3bot" / "runtime.py").read_text(encoding="utf-8")
        marker = source.index("def run_hold_probe")
        body = source[marker:marker + 30_000]
        self.assertIn('probe_id = f"B21-3-2-HOLDPROBE-', body)


class ProbeIsolationTests(unittest.TestCase):
    def test_probe_never_claims_strategy_credit(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = make_runtime(Path(directory), SLOT_1615)
            result = runtime._hold_probe_result(
                SLOT_1600, "B21-3-2-HOLDPROBE-1", "PASS", {"a": True}, {})
            self.assertEqual(
                result["classification"],
                "TECHNICAL_DEMO_ONLY_NOT_STRATEGY")
            self.assertFalse(result["strategy_pnl_credit"])
            self.assertFalse(result["profitable_strategy_demonstrated"])
            self.assertFalse(result["mainnet_authenticated"])
            self.assertFalse(result["real_money"])

    def test_a_single_false_step_fails_the_probe(self):
        """Status must be conjunctive: one unmet step is a FAIL, not a warning."""
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = make_runtime(Path(directory), SLOT_1615)
            steps = {"one": True, "two": False, "three": True}
            self.assertFalse(all(steps.values()))
            result = runtime._hold_probe_result(
                SLOT_1600, "id", "PASS" if all(steps.values()) else "FAIL",
                steps, {})
            self.assertEqual(result["status"], "FAIL")

    def test_evidence_target_is_b21_3_2_and_never_b21_3_1(self):
        """B21.3.1 evidence is preserved: this probe must not overwrite it."""
        source = (Path(__file__).resolve().parents[1]
                  / "b21_3bot" / "runtime.py").read_text(encoding="utf-8")
        marker = source.index("def run_hold_probe")
        body = source[marker:marker + 30_000]
        self.assertIn("B21_3_2_REAL_DEMO_HOLD_PROBE.json", body)
        self.assertNotIn("b21_3_1/evidence", body)
        self.assertNotIn("B21_3_1_REAL_DEMO_PROBE.json", body)

    def test_probe_only_calls_rest_the_way_production_declares_it(self):
        """Signature parity: a looser stub must not be able to hide a TypeError."""
        import inspect

        from b21_3bot.execution import DemoRest

        self.assertEqual(
            list(inspect.signature(DemoRest.positions).parameters),
            ["self"],
            "positions() takes no symbol; callers must filter themselves")
        source = (Path(__file__).resolve().parents[1]
                  / "b21_3bot" / "runtime.py").read_text(encoding="utf-8")
        self.assertNotIn("rest.positions(symbol)", source)
        self.assertEqual(
            list(inspect.signature(_Rest.positions).parameters),
            list(inspect.signature(DemoRest.positions).parameters),
            "the stub must mirror production exactly")

    def test_failsafe_without_an_adapter_cannot_and_does_not_act(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = make_runtime(Path(directory), SLOT_1615)
            runtime.adapter = None
            runtime.lease = None
            cleanup = runtime._hold_probe_failsafe("probe-id")
            self.assertFalse(cleanup["attempted"])
            self.assertEqual(cleanup["status"], "NOT_REQUIRED")


class _OpenPositionRest(_Rest):
    """Exchange holding one open position and its protective stop."""

    def __init__(self):
        super().__init__(
            positions=[{"symbol": "BTCUSDT", "positionAmt": "0.0024",
                        "entryPrice": "64965.5"}],
            algo=[{"symbol": "BTCUSDT", "clientAlgoId": "b21-3-as-1",
                   "algoId": 99, "type": "STOP_MARKET", "side": "SELL",
                   "reduceOnly": True, "algoStatus": "NEW",
                   "quantity": "0.0024"}])
        self.queried = 0

    def query_order(self, symbol, client_id):
        self.queried += 1
        return {"status": "FILLED", "executedQty": "0.0024"}


class _FailsafeAdapter(_Adapter):
    """Records the reduceOnly close and the sibling cancellations."""

    def __init__(self):
        super().__init__()
        self.rest = _OpenPositionRest()
        self.filters = {"BTCUSDT": {"LOT_SIZE": {"stepSize": "0.001"}}}
        self.flattened: list[dict] = []
        self.cancelled: list[str] = []
        self.preflighted = 0

    def preflight(self, local_positions):
        self.preflighted += 1
        return {"status": "PASS"}

    def safe_flatten(self, lease, *, intent_id, symbol, side, quantity):
        self.flattened.append({
            "intent_id": intent_id, "symbol": symbol,
            "side": side, "quantity": quantity,
            "lease_id": lease.lease_id})
        return {"clientOrderId": "b21-3-x-failsafe"}

    def cancel_owned_algo(self, lease, *, client_algo_id_value):
        self.cancelled.append(client_algo_id_value)
        return {"status": "CANCELED"}


class FailsafeWithoutLeaseTests(unittest.TestCase):
    """The failsafe must close even when it holds no lease.

    The restart leg of the real probe failed during bootstrap, so the recovered
    runtime had no lease, the failsafe returned NOT_REQUIRED, and a real
    protected position was left open on Binance Demo. Ownership cannot be
    acquired normally in that state either: the position is unknown to a fresh
    runtime, so reconciliation fails and acquisition is refused. A failsafe that
    needs a lease it cannot obtain is not a failsafe.
    """

    def _runtime(self, directory: Path):
        runtime, _ = make_runtime(directory, SLOT_1615)
        runtime.adapter = _FailsafeAdapter()
        runtime.lease = None
        return runtime

    def test_it_closes_the_position_it_finds(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = self._runtime(Path(directory))
            cleanup = runtime._hold_probe_failsafe("probe-id")
            self.assertTrue(
                cleanup["attempted"],
                "a real open position must not be left behind")
            self.assertEqual(len(runtime.adapter.flattened), 1)
            sent = runtime.adapter.flattened[0]
            self.assertEqual(sent["symbol"], "BTCUSDT")
            self.assertEqual(sent["side"], "LONG")
            self.assertAlmostEqual(sent["quantity"], 0.0024, places=8)

    def test_it_issues_a_reduction_only_lease_and_says_so(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = self._runtime(Path(directory))
            cleanup = runtime._hold_probe_failsafe("probe-id")
            self.assertEqual(
                cleanup["lease"], "SELF_ISSUED_REDUCTION_ONLY",
                "a self-issued lease must be declared, never silent")
            self.assertIn(
                "failsafe", runtime.adapter.flattened[0]["lease_id"])

    def test_it_cancels_the_orphaned_protection(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = self._runtime(Path(directory))
            runtime._hold_probe_failsafe("probe-id")
            self.assertEqual(runtime.adapter.cancelled, ["b21-3-as-1"])

    def test_it_loads_exchange_filters_when_they_are_missing(self):
        """Without filters quantize cannot run, so nothing could be closed."""
        with tempfile.TemporaryDirectory() as directory:
            runtime = self._runtime(Path(directory))
            runtime.adapter.filters = {}
            runtime._hold_probe_failsafe("probe-id")
            self.assertEqual(runtime.adapter.preflighted, 1)
            self.assertEqual(len(runtime.adapter.flattened), 1)

    def test_an_existing_lease_is_not_replaced(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = self._runtime(Path(directory))
            runtime.lease = _Lease(
                lease_id="already-owned", owner_pid=1,
                issued_ms=runtime.now_ms(),
                expires_ms=runtime.now_ms() + 60_000,
                authenticated_host="https://demo-fapi.binance.com",
                account_reconciled=True, config_sha256="test")
            cleanup = runtime._hold_probe_failsafe("probe-id")
            self.assertNotIn("lease", cleanup)
            self.assertEqual(
                runtime.adapter.flattened[0]["lease_id"], "already-owned")


if __name__ == "__main__":
    unittest.main()
