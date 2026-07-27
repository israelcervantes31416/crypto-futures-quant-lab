"""B21.3.2 — exit policy coherence and durable protection repair.

Two P1s:

* the natural entry path installed a stop with ``take_profit_price=None``
  while the technical probe installed both, so the exit policy differed
  between the probe and the strategy;
* ``_manage_positions`` repaired missing coverage but discarded the response,
  so the repaired protective identity was never persisted and a restart could
  not claim it — the exchange would hold our own stop as an unknown order.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from b21_3bot.config import RUNTIME_CONTRACT
from b21_3bot.runtime import Runtime

from tests.test_b21_3_1_lifecycle_recovery import (
    SLOT_1600, SLOT_1615, _Adapter, _Lease, histories_at, latest_for,
    make_runtime, seed_open_position)


class ExitPolicyCoherenceTests(unittest.TestCase):
    def test_contract_states_the_policy_explicitly(self):
        self.assertEqual(
            RUNTIME_CONTRACT["exit_policy"],
            "MANDATORY_STOP_PLUS_INTENT_EXITS")
        self.assertFalse(
            RUNTIME_CONTRACT["strategic_take_profit"],
            "no replay has evaluated a take-profit level, so the contract "
            "must not claim one")
        self.assertTrue(
            RUNTIME_CONTRACT["strategic_take_profit_reason"])

    def test_no_strategic_take_profit_is_claimed_anywhere(self):
        """The natural path and the contract must agree with each other."""
        source = (Path(__file__).resolve().parents[1]
                  / "b21_3bot" / "runtime.py").read_text(encoding="utf-8")
        # every strategic protection call passes take_profit_price=None
        self.assertIn("take_profit_price=None", source)
        self.assertNotIn("take_profit_price=take_profit", source)

    def test_stop_is_mandatory_for_every_held_position(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, values = make_runtime(Path(directory), SLOT_1615)
            seed_open_position(runtime, values, initial_risk_usdt=0.01 * 2.0)
            runtime._sync_position_records()
            record = runtime.positions.records["BTCUSDT"]
            self.assertIsNotNone(
                record.current_stop,
                "a held position must always carry a protective stop level")
            self.assertIsNone(
                record.take_profit,
                "no strategic take profit is claimed by the contract")


class _Rest:
    """Exchange view with no protective orders at all — coverage must fail."""

    def open_orders(self):
        return []

    def open_algo_orders(self):
        return []


class _RepairAdapter(_Adapter):
    """Adapter whose protection repair returns a concrete algo identity."""

    def __init__(self, *, client_algo_id="b21-3-repair-1", algo_id=99001):
        super().__init__()
        self.client_algo_id = client_algo_id
        self.algo_id = algo_id
        self.calls: list[dict] = []
        self.rest = _Rest()

    def protect_or_flatten(self, lease, *, intent_id, symbol, side,
                           quantity, stop_price, take_profit_price=None):
        self.calls.append({
            "symbol": symbol, "side": side, "quantity": quantity,
            "stop_price": stop_price,
            "take_profit_price": take_profit_price})
        return {
            "stop": {"clientAlgoId": self.client_algo_id,
                     "algoId": self.algo_id},
            "take_profit": None,
        }


class _FailingRepairAdapter(_Adapter):
    def protect_or_flatten(self, *_args, **_kwargs):
        return {"stop": {}, "take_profit": None}


class DurableProtectionRepairTests(unittest.TestCase):
    def _seeded(self, directory: Path, adapter):
        runtime, values = make_runtime(Path(directory), SLOT_1615)
        runtime.account["reconciliation"] = "PASS"
        runtime.authenticated_stream_healthy = True
        runtime.market.last_event_ms = runtime.now_ms()
        seed_open_position(runtime, values, initial_risk_usdt=0.01 * 2.0)
        runtime._sync_position_records()
        runtime.adapter = adapter
        runtime.lease = _Lease(
            lease_id="repair", owner_pid=1, issued_ms=runtime.now_ms(),
            expires_ms=runtime.now_ms() + 3_600_000,
            authenticated_host="https://demo-fapi.binance.com",
            account_reconciled=True, config_sha256="test")
        runtime.risk.entries_blocked_reason = "PROTECTIVE_COVERAGE_REPAIR"
        runtime.protective_coverage_failed.add("BTCUSDT")
        return runtime, values

    def test_repair_persists_identity_record_and_journal(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            adapter = _RepairAdapter()
            runtime, _ = self._seeded(root, adapter)
            trade = runtime.ledger.open["BTCUSDT"]
            payload = runtime._persist_protection_repair(
                trade, adapter.protect_or_flatten(
                    runtime.lease, intent_id=trade.decision_id,
                    symbol="BTCUSDT", side="LONG", quantity=trade.quantity,
                    stop_price=98.0),
                stop_price=98.0)
            self.assertEqual(
                payload["stop_client_algo_id"], "b21-3-repair-1")
            self.assertEqual(payload["protection_state"], "PROTECTED")
            record = runtime.positions.records["BTCUSDT"]
            self.assertEqual(record.protection_state, "PROTECTED")
            self.assertAlmostEqual(record.current_stop, 98.0)
            self.assertEqual(trade.stop_client_id, "b21-3-repair-1")
            journalled = [
                row["payload"] for row in runtime.journal.records()
                if row["kind"] == "POSITION_ACTION"
                and row["payload"].get("action") == "PROTECTION_REPAIRED"]
            self.assertEqual(len(journalled), 1)
            self.assertEqual(
                journalled[0]["stop_client_algo_id"], "b21-3-repair-1")
            # the repair clears its own block once coverage is restored
            self.assertNotIn("BTCUSDT", runtime.protective_coverage_failed)
            self.assertIsNone(runtime.risk.entries_blocked_reason)

    def test_repaired_protection_survives_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            adapter = _RepairAdapter()
            runtime, _ = self._seeded(root, adapter)
            trade = runtime.ledger.open["BTCUSDT"]
            runtime._persist_protection_repair(
                trade, adapter.protect_or_flatten(
                    runtime.lease, intent_id=trade.decision_id,
                    symbol="BTCUSDT", side="LONG", quantity=trade.quantity,
                    stop_price=98.0),
                stop_price=98.0)

            stamp = SLOT_1615 + 900_000
            recovered = Runtime(root=root, now_ms=lambda: stamp)
            for symbol, history in histories_at(SLOT_1615).items():
                recovered.market.seed(symbol, history)
                recovered.market.latest[symbol].update(latest_for(history))
            recovered._restore_checkpoint(recovered.checkpoint.load())
            recovered._sync_position_records()
            record = recovered.positions.records["BTCUSDT"]
            self.assertEqual(
                record.protection_state, "PROTECTED",
                "the repaired stop must still be recognised after restart")
            self.assertAlmostEqual(record.current_stop, 98.0)
            self.assertEqual(
                recovered.ledger.open["BTCUSDT"].stop_client_id,
                "b21-3-repair-1",
                "the protective identity must be claimable, never unknown")

    def test_repair_is_not_duplicated(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            adapter = _RepairAdapter()
            runtime, _ = self._seeded(root, adapter)
            trade = runtime.ledger.open["BTCUSDT"]
            response = adapter.protect_or_flatten(
                runtime.lease, intent_id=trade.decision_id,
                symbol="BTCUSDT", side="LONG", quantity=trade.quantity,
                stop_price=98.0)
            runtime._persist_protection_repair(
                trade, response, stop_price=98.0)
            runtime._persist_protection_repair(
                trade, response, stop_price=98.0)
            journalled = [
                row for row in runtime.journal.records()
                if row["kind"] == "POSITION_ACTION"
                and row["payload"].get("action") == "PROTECTION_REPAIRED"]
            self.assertEqual(
                len(journalled), 1,
                "the same repaired identity must be journalled exactly once")

    def test_manage_positions_persists_the_repair_it_performs(self):
        """Drives the real repair call site, not the persistence helper.

        Added after mutation testing: deleting the _persist_protection_repair
        call from _manage_positions left the suite green, because every test
        invoked the helper directly. The call site itself must be covered.
        """
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            adapter = _RepairAdapter()
            runtime, _ = self._seeded(root, adapter)
            trade = runtime.ledger.open["BTCUSDT"]
            price = float(trade.entry_price)
            runtime.market.latest["BTCUSDT"]["mark_price"] = price
            # the exchange holds no protective order, so the real coverage
            # verifier fails and _manage_positions must repair for itself
            runtime._manage_positions()

            self.assertTrue(
                adapter.calls,
                "the repair itself must have been attempted")
            journalled = [
                row["payload"] for row in runtime.journal.records()
                if row["kind"] == "POSITION_ACTION"
                and row["payload"].get("action") == "PROTECTION_REPAIRED"]
            self.assertTrue(
                journalled,
                "the repair performed by _manage_positions must be durable")
            self.assertEqual(
                runtime.positions.records["BTCUSDT"].protection_state,
                "PROTECTED")
            self.assertEqual(
                runtime.ledger.open["BTCUSDT"].stop_client_id,
                journalled[-1]["stop_client_algo_id"])

    def test_failed_repair_is_recorded_and_keeps_entries_blocked(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime, _ = self._seeded(root, _FailingRepairAdapter())
            trade = runtime.ledger.open["BTCUSDT"]
            payload = runtime._persist_protection_repair(
                trade, {"stop": {}}, stop_price=98.0)
            self.assertEqual(
                payload["protection_state"], "PROTECTION_FAILED")
            self.assertIn("BTCUSDT", runtime.protective_coverage_failed)
            record = runtime.positions.records["BTCUSDT"]
            self.assertEqual(record.protection_state, "PROTECTION_FAILED")
            context = runtime._safety_context()
            allowed, reason = context.entries_allowed()
            self.assertFalse(
                allowed, "an unprotected position must block new entries")
            self.assertIn(
                reason,
                {"PROTECTIVE_COVERAGE_FAILED", "PROTECTIVE_COVERAGE_REPAIR"})


if __name__ == "__main__":
    unittest.main()
