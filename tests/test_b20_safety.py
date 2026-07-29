from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from b20bot.safety import (
    AccountArbiter, AccountBusy, AccountReconciler, KillSwitch,
    ProcessLock, SafetyError)


class FakeRest:
    base_url = "https://demo-fapi.binance.com"

    def __init__(self, *, positions=None, orders=None):
        self._positions = positions or []
        self._orders = orders or []

    def positions(self):
        return list(self._positions)

    def open_orders(self):
        return list(self._orders)


class TestProcessAndAccountArbiter(unittest.TestCase):
    def test_process_lock_is_exclusive_and_owned(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "engine.lock"
            first = ProcessLock(path)
            second = ProcessLock(path)
            first.acquire()
            with self.assertRaises(AccountBusy):
                second.acquire()
            first.release()
            second.acquire()
            second.release()
            self.assertFalse(path.exists())

    def test_active_b13_forces_shadow_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            arbiter = AccountArbiter(
                Path(tmp) / "account.lock",
                process_probe=lambda: ["B13_DEMO72"],
                now_ms=lambda: 1000)
            self.assertEqual(
                arbiter.status()["status"], "ACCOUNT_BUSY_SHADOW_ONLY")
            with self.assertRaises(AccountBusy):
                arbiter.acquire_permit(
                    ["BTCUSDT"],
                    {"status": "PASS", "unknown_orders": 0,
                     "foreign_positions": 0})

    def test_permit_requires_clean_reconcile_and_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            arbiter = AccountArbiter(
                Path(tmp) / "account.lock",
                process_probe=lambda: [], now_ms=lambda: 1000)
            permit = arbiter.acquire_permit(
                ["ETHUSDT", "BTCUSDT"],
                {"status": "PASS", "unknown_orders": 0,
                 "foreign_positions": 0})
            permit.assert_valid(1001, "BTCUSDT")
            with self.assertRaises(SafetyError):
                permit.assert_valid(31_001, "BTCUSDT")
            self.assertTrue(Path(permit.account_lock_path).exists())
            renewed = arbiter.renew_permit(
                permit,
                {"status": "PASS", "unknown_orders": 0,
                 "foreign_positions": 0},
                ttl_ms=60_000)
            self.assertEqual(renewed.expires_ms, 61_000)
            arbiter.release()


class TestReconcileAndKill(unittest.TestCase):
    def test_unknown_orders_and_foreign_positions_fail(self):
        rest = FakeRest(
            positions=[{"symbol": "SOLUSDT", "positionAmt": "1"}],
            orders=[{"symbol": "ETHUSDT", "clientOrderId": "b13-order"}])
        result = AccountReconciler(rest).reconcile({})
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["unknown_orders"], 1)
        self.assertEqual(result["foreign_positions"], 1)

    def test_known_flat_account_passes(self):
        rest = FakeRest(
            positions=[{"symbol": "BTCUSDT", "positionAmt": "0"}],
            orders=[{"symbol": "BTCUSDT",
                     "clientOrderId": "b20-o-known"}])
        result = AccountReconciler(rest).reconcile({})
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["unknown_orders"], 0)

    def test_kill_switch_requires_exact_ack(self):
        with tempfile.TemporaryDirectory() as tmp:
            kill = KillSwitch(Path(tmp) / "kill.json")
            kill.activate("STALE_DATA", now_ms=100)
            self.assertTrue(kill.active)
            with self.assertRaises(SafetyError):
                kill.clear("yes")
            kill.clear("OPERATOR_ACK_B20_CLEAR")
            self.assertFalse(kill.active)


if __name__ == "__main__":
    unittest.main()
