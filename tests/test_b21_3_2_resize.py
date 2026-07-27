"""B21.3.2 — RESIZE_DOWN is a real, durable partial reduction.

The intent model could emit RESIZE_DOWN but the runtime only ever transmitted
full exits, so a declared action was not executable.  Reducing exposure can
never create new risk, which is why it is implemented rather than removed from
the contract.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from b21_3bot.config import RUNTIME_CONTRACT
from b21_3bot.intent import IntentResolver, SafetyContext
from b21_3bot.runtime import Runtime

from tests.test_b21_3_1_lifecycle_recovery import (
    SLOT_1615, SLOT_1630, _Adapter, _Lease, histories_at, latest_for,
    make_runtime, record_closes, seed_open_position)
from tests.test_b21_3_1_adversarial_lifecycle import record_at


class _ResizeAdapter(_Adapter):
    """Adapter recording reduceOnly sends and returning a full fill."""

    def __init__(self, *, step="0.001"):
        super().__init__()
        self.step = step
        self.sends: list[dict] = []
        self.protections: list[dict] = []

    def quantize(self, symbol, quantity, price=None, *,
                 round_price_up=False, enforce_min_notional=True):
        from decimal import ROUND_DOWN, Decimal

        step = Decimal(self.step)
        qty = (Decimal(str(quantity)) / step).to_integral_value(
            rounding=ROUND_DOWN) * step
        if qty <= 0:
            raise RuntimeError("quantity rounds to zero")
        return format(qty, "f"), None

    def send(self, lease, *, intent_id, symbol, side, quantity, style,
             price=None, reduce_only=False, sequence=0, phase=None,
             technical_probe=False):
        self.sends.append({
            "symbol": symbol, "side": side, "quantity": quantity,
            "reduce_only": reduce_only, "phase": phase,
            "sequence": sequence, "style": style})
        return {"executedQty": str(quantity), "status": "FILLED",
                "clientOrderId": f"b21-3-resize-{sequence}"}

    def protect_or_flatten(self, lease, *, intent_id, symbol, side,
                           quantity, stop_price, take_profit_price=None):
        self.protections.append({
            "symbol": symbol, "quantity": quantity,
            "stop_price": stop_price,
            "take_profit_price": take_profit_price})
        return {"stop": {"clientAlgoId": f"b21-3-stop-{len(self.protections)}",
                         "algoId": 5000 + len(self.protections)},
                "take_profit": None}


def resize_runtime(root: Path, *, slot: int = SLOT_1615, quantity=0.1):
    runtime, values = make_runtime(root, slot)
    runtime.account["reconciliation"] = "PASS"
    runtime.authenticated_stream_healthy = True
    runtime.market.last_event_ms = runtime.now_ms()
    seed_open_position(runtime, values, initial_risk_usdt=0.01 * 2.0)
    trade = runtime.ledger.open["BTCUSDT"]
    trade.quantity = quantity
    runtime._sync_position_records()
    runtime.positions.records["BTCUSDT"].current_quantity = quantity
    adapter = _ResizeAdapter()
    runtime.adapter = adapter
    runtime.lease = _Lease(
        lease_id="resize", owner_pid=1, issued_ms=runtime.now_ms(),
        expires_ms=runtime.now_ms() + 3_600_000,
        authenticated_host="https://demo-fapi.binance.com",
        account_reconciled=True, config_sha256="test")
    runtime.de_risk_symbols.add("BTCUSDT")
    return runtime, adapter


class ContractTests(unittest.TestCase):
    def test_contract_declares_resize_down_implemented(self):
        self.assertTrue(RUNTIME_CONTRACT["resize_down_implemented"])
        self.assertFalse(
            RUNTIME_CONTRACT["resize_up_authorized"],
            "scaling into a winner remains unauthorised without replay")

    def test_resolver_sets_a_concrete_target_quantity(self):
        resolver = IntentResolver()
        record = record_at()
        record.current_quantity = 0.10
        intent = resolver.resolve(
            slot_ms=SLOT_1615, records={"BTCUSDT": record},
            marks={"BTCUSDT": 100.0},
            safety=SafetyContext(de_risk_symbols=("BTCUSDT",)))
        plan = intent.plan_for("BTCUSDT")
        self.assertEqual(plan.action, "RESIZE_DOWN")
        self.assertAlmostEqual(plan.target_quantity, 0.05)
        self.assertIn("BTCUSDT", intent.resize_intents)
        self.assertIn(
            "BTCUSDT", intent.desired_positions,
            "a de-risked position stays desired; it is reduced, not closed")


class ExecutionTests(unittest.TestCase):
    def test_partial_reduce_only_order_is_sent(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, adapter = resize_runtime(Path(directory))
            record_closes(runtime)
            runtime._process_decision(
                SLOT_1615,
                slot_context={"slot_ms": SLOT_1615, "status": "PASS",
                              "decision_eligible_count": 2,
                              "decision_eligible_symbols": ["BTCUSDT",
                                                            "ETHUSDT"]},
                allow_entries=False)
            self.assertEqual(len(adapter.sends), 1, adapter.sends)
            send = adapter.sends[0]
            self.assertTrue(send["reduce_only"])
            self.assertEqual(send["side"], "SELL")
            self.assertEqual(send["phase"], "EXIT")
            self.assertAlmostEqual(float(send["quantity"]), 0.05, places=6)

    def test_remaining_position_risk_and_margin_are_scaled(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = resize_runtime(Path(directory))
            record = runtime.positions.records["BTCUSDT"]
            before_risk = record.current_risk_fraction
            before_margin = record.isolated_margin or 25.0
            record.isolated_margin = before_margin
            plan = type("P", (), {
                "symbol": "BTCUSDT", "target_quantity": 0.05,
                "slot_ms": SLOT_1615, "reason": "PORTFOLIO_DE_RISK",
                "action": "RESIZE_DOWN"})()
            payload = runtime._execute_resize_down(plan)
            self.assertIsNotNone(payload)
            self.assertAlmostEqual(record.current_quantity, 0.05, places=6)
            self.assertLess(record.current_risk_fraction, before_risk)
            self.assertLess(record.isolated_margin, before_margin)
            self.assertAlmostEqual(
                runtime.ledger.open["BTCUSDT"].quantity, 0.05, places=6)
            self.assertEqual(record.resize_count, 1)

    def test_stop_is_reinstalled_for_the_remaining_quantity(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, adapter = resize_runtime(Path(directory))
            plan = type("P", (), {
                "symbol": "BTCUSDT", "target_quantity": 0.05,
                "slot_ms": SLOT_1615, "reason": "PORTFOLIO_DE_RISK",
                "action": "RESIZE_DOWN"})()
            runtime._execute_resize_down(plan)
            self.assertTrue(adapter.protections)
            self.assertAlmostEqual(
                float(adapter.protections[-1]["quantity"]), 0.05, places=6)
            self.assertIsNone(
                adapter.protections[-1]["take_profit_price"],
                "no strategic take profit is claimed")

    def test_never_inverts_or_fully_closes(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, adapter = resize_runtime(Path(directory))
            plan = type("P", (), {
                "symbol": "BTCUSDT", "target_quantity": 0.0,
                "slot_ms": SLOT_1615, "reason": "PORTFOLIO_DE_RISK",
                "action": "RESIZE_DOWN"})()
            self.assertIsNone(
                runtime._execute_resize_down(plan),
                "a target of zero is an exit, not a resize")
            self.assertEqual(adapter.sends, [])
            self.assertAlmostEqual(
                runtime.ledger.open["BTCUSDT"].quantity, 0.1, places=6)

    def test_target_above_current_is_refused_before_touching_the_adapter(self):
        """The guard must reject up front, not rely on quantisation failing."""
        with tempfile.TemporaryDirectory() as directory:
            runtime, adapter = resize_runtime(Path(directory))
            touched: list[str] = []
            original_quantize = adapter.quantize

            def watch_quantize(*args, **kwargs):
                touched.append("quantize")
                return original_quantize(*args, **kwargs)

            adapter.quantize = watch_quantize
            plan = type("P", (), {
                "symbol": "BTCUSDT", "target_quantity": 0.5,
                "slot_ms": SLOT_1615, "reason": "PORTFOLIO_DE_RISK",
                "action": "RESIZE_DOWN"})()
            self.assertIsNone(runtime._execute_resize_down(plan))
            self.assertEqual(
                adapter.sends, [],
                "a resize must never increase exposure")
            self.assertEqual(
                touched, [],
                "an increase must be refused by the guard before any "
                "exchange interaction, not incidentally by quantisation")
            self.assertAlmostEqual(
                runtime.ledger.open["BTCUSDT"].quantity, 0.1, places=6)

    def test_dust_remainder_is_refused_and_journalled(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, adapter = resize_runtime(
                Path(directory), quantity=0.001)
            plan = type("P", (), {
                "symbol": "BTCUSDT", "target_quantity": 0.0005,
                "slot_ms": SLOT_1615, "reason": "PORTFOLIO_DE_RISK",
                "action": "RESIZE_DOWN"})()
            self.assertIsNone(runtime._execute_resize_down(plan))
            self.assertEqual(adapter.sends, [])
            refusals = [
                row for row in runtime.journal.records()
                if row["kind"] == "RISK"
                and "resize" in row["event_id"]]
            self.assertTrue(refusals, "the refusal must be auditable")

    def test_a_refusal_repeated_on_the_same_slot_does_not_raise(self):
        """Journal.append RAISES on a duplicate id, so refusals must be guarded.

        Refusal branches fire exactly when the runtime is already in an
        anomalous state, and the same slot is reprocessed after a restart. An
        unguarded append there would turn a handled anomaly into a StateError.
        """
        with tempfile.TemporaryDirectory() as directory:
            runtime, adapter = resize_runtime(
                Path(directory), quantity=0.001)
            plan = type("P", (), {
                "symbol": "BTCUSDT", "target_quantity": 0.0005,
                "slot_ms": SLOT_1615, "reason": "PORTFOLIO_DE_RISK",
                "action": "RESIZE_DOWN"})()
            self.assertIsNone(runtime._execute_resize_down(plan))
            self.assertIsNone(
                runtime._execute_resize_down(plan),
                "the same refusal must be idempotent, not fatal")
            refusals = [
                row for row in runtime.journal.records()
                if row["kind"] == "RISK" and "resize" in row["event_id"]]
            self.assertEqual(
                len(refusals), 1,
                "the refusal is recorded once, not once per attempt")
            self.assertEqual(adapter.sends, [])
            self.assertEqual(runtime.journal.verify()["status"], "PASS")

    def test_quantisation_refusal_is_also_guarded(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, adapter = resize_runtime(Path(directory))

            def refuse(*_args, **_kwargs):
                raise RuntimeError("exchange refused the quantisation")

            adapter.quantize = refuse
            plan = type("P", (), {
                "symbol": "BTCUSDT", "target_quantity": 0.05,
                "slot_ms": SLOT_1615, "reason": "PORTFOLIO_DE_RISK",
                "action": "RESIZE_DOWN"})()
            self.assertIsNone(runtime._execute_resize_down(plan))
            self.assertIsNone(runtime._execute_resize_down(plan))
            self.assertEqual(runtime.journal.verify()["status"], "PASS")
            self.assertEqual(adapter.sends, [])

    def test_resize_is_journalled_and_survives_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime, _ = resize_runtime(root)
            plan = type("P", (), {
                "symbol": "BTCUSDT", "target_quantity": 0.05,
                "slot_ms": SLOT_1615, "reason": "PORTFOLIO_DE_RISK",
                "action": "RESIZE_DOWN"})()
            runtime._execute_resize_down(plan)
            journalled = [
                row["payload"] for row in runtime.journal.records()
                if row["kind"] == "POSITION_ACTION"
                and row["payload"].get("action") == "RESIZE_DOWN"]
            self.assertEqual(len(journalled), 1)
            self.assertAlmostEqual(
                journalled[0]["target_quantity"], 0.05, places=6)

            stamp = SLOT_1630 + 5_000
            recovered = Runtime(root=root, now_ms=lambda: stamp)
            for symbol, history in histories_at(SLOT_1630).items():
                recovered.market.seed(symbol, history)
                recovered.market.latest[symbol].update(latest_for(history))
            recovered._restore_checkpoint(recovered.checkpoint.load())
            recovered._sync_position_records()
            self.assertAlmostEqual(
                recovered.ledger.open["BTCUSDT"].quantity, 0.05, places=6)
            self.assertEqual(
                recovered.positions.records["BTCUSDT"].resize_count, 1)

    def test_repeated_resize_uses_a_new_exact_once_sequence(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, adapter = resize_runtime(Path(directory), quantity=0.4)
            for target in (0.2, 0.1):
                plan = type("P", (), {
                    "symbol": "BTCUSDT", "target_quantity": target,
                    "slot_ms": SLOT_1615, "reason": "PORTFOLIO_DE_RISK",
                    "action": "RESIZE_DOWN"})()
                runtime._execute_resize_down(plan)
            sequences = [row["sequence"] for row in adapter.sends]
            self.assertEqual(len(sequences), 2)
            self.assertEqual(
                len(set(sequences)), 2,
                "each de-risk step needs its own exact-once identity")
            self.assertAlmostEqual(
                runtime.ledger.open["BTCUSDT"].quantity, 0.1, places=6)


if __name__ == "__main__":
    unittest.main()
