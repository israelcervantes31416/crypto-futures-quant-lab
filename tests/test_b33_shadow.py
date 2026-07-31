"""Focal tests for the B33 shadow runtime surface."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from b33flow.engine import FAMILY_B, PolicyParams
from b33flow.shadow import (
    DEMO_ALLOWED,
    MAINNET_ALLOWED,
    ORDERS_ALLOWED,
    ShadowEvent,
    ShadowJournal,
    ShadowRefusal,
    refuse_live_transmission,
)

CHAMPION = PolicyParams(
    family=FAMILY_B,
    lookback="4h",
    entry_state="LONG_LIQUIDATION",
    side=-1,
    move_threshold_sigma=2.0,
    d_oi_threshold=0.005,
    max_hold_bars=144,
    exit_on_state_flip=True,
    catastrophic_stop_fraction=0.12,
)


class TestShadow(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _journal(self) -> ShadowJournal:
        return ShadowJournal("B33-TEST-EPOCH", CHAMPION, root=self.root)

    def test_orders_demo_and_mainnet_are_all_forbidden(self) -> None:
        self.assertFalse(ORDERS_ALLOWED)
        self.assertFalse(DEMO_ALLOWED)
        self.assertFalse(MAINNET_ALLOWED)
        with self.assertRaises(ShadowRefusal):
            refuse_live_transmission(symbol="BTCUSDT", side=1, quote=1000.0)

    def test_champion_manifest_is_written_once_and_frozen(self) -> None:
        journal = self._journal()
        manifest = journal.root / "champion.json"
        self.assertTrue(manifest.exists())
        first = manifest.read_bytes()
        self._journal()
        self.assertEqual(manifest.read_bytes(), first)

    def test_unknown_action_is_refused(self) -> None:
        journal = self._journal()
        with self.assertRaises(ShadowRefusal):
            journal.append(
                ShadowEvent(1, "BTCUSDT", "SEND_ORDER", 1, 100.0, 50_000.0)
            )

    def test_time_never_goes_backwards(self) -> None:
        journal = self._journal()
        journal.append(ShadowEvent(2_000, "BTCUSDT", "OPEN_SHORT", -1, 100.0, 50_000.0))
        with self.assertRaises(ShadowRefusal):
            journal.append(
                ShadowEvent(1_000, "BTCUSDT", "CLOSE", -1, 100.0, 50_000.0)
            )

    def test_state_is_recovered_from_the_journal_after_restart(self) -> None:
        journal = self._journal()
        journal.append(ShadowEvent(1_000, "BTCUSDT", "OPEN_SHORT", -1, 100.0, 50_000.0))
        journal.append(ShadowEvent(2_000, "ETHUSDT", "OPEN_SHORT", -1, 50.0, 3_000.0))
        journal.append(ShadowEvent(3_000, "BTCUSDT", "ADD", -1, 25.0, 49_000.0))
        restarted = self._journal().recover()
        self.assertEqual(restarted.events, 3)
        self.assertEqual(restarted.positions["BTCUSDT"], {"side": -1, "quote": 125.0})
        self.assertEqual(restarted.positions["ETHUSDT"], {"side": -1, "quote": 50.0})
        self.assertEqual(restarted.last_boundary_ms, 3_000)

    def test_close_clears_the_position(self) -> None:
        journal = self._journal()
        journal.append(ShadowEvent(1_000, "BTCUSDT", "OPEN_SHORT", -1, 100.0, 50_000.0))
        journal.append(ShadowEvent(2_000, "BTCUSDT", "CLOSE", -1, 100.0, 50_000.0))
        self.assertNotIn("BTCUSDT", self._journal().recover().positions)

    def test_reverse_flips_the_recorded_side(self) -> None:
        journal = self._journal()
        journal.append(ShadowEvent(1_000, "BTCUSDT", "OPEN_SHORT", -1, 100.0, 50_000.0))
        journal.append(ShadowEvent(2_000, "BTCUSDT", "REVERSE", -1, 100.0, 50_000.0))
        self.assertEqual(
            self._journal().recover().positions["BTCUSDT"], {"side": 1, "quote": 100.0}
        )

    def test_reconciliation_detects_a_divergent_book(self) -> None:
        journal = self._journal()
        journal.append(ShadowEvent(1_000, "BTCUSDT", "OPEN_SHORT", -1, 100.0, 50_000.0))
        self.assertEqual(
            journal.reconcile({"BTCUSDT": {"side": -1, "quote": 100.0}})["status"], "PASS"
        )
        report = journal.reconcile({"BTCUSDT": {"side": 1, "quote": 100.0}})
        self.assertEqual(report["status"], "FAIL")
        self.assertEqual(report["mismatches"][0]["symbol"], "BTCUSDT")

    def test_reconciliation_detects_a_missing_position(self) -> None:
        journal = self._journal()
        journal.append(ShadowEvent(1_000, "BTCUSDT", "OPEN_SHORT", -1, 100.0, 50_000.0))
        self.assertEqual(journal.reconcile({})["status"], "FAIL")


if __name__ == "__main__":
    unittest.main()
