"""B21.3.3 — el modelo contable cableado al runtime como ruta vinculante.

No basta con que las clases existan. Estas pruebas recorren la cadena completa
que exige el mandato:

    evento del exchange → atribución → ledger correcto → reconciliación
    → risk state → status → journal → checkpoint → restart
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from b21_3bot.accounting import (
    RECONCILIATION_UNLATCH_STREAK, STRATEGY_ATTRIBUTION, AccountingError)
from b21_3bot.runtime import Runtime
from b21_3bot.telemetry import OpenTrade

from tests.test_b21_3_1_lifecycle_recovery import (
    SLOT_1615, make_runtime, seed_open_position)

EQUITY = 4996.30112853
PROBE_NET = -1.34702063


def probe_trade(quantity=0.0024, entry_price=64703.1) -> OpenTrade:
    return OpenTrade(
        trade_id="hold-probe-1785190292650", signal_event_id="s",
        decision_id="B21-3-2-HOLDPROBE-1785190292650",
        symbol="BTCUSDT", side="LONG", engine="B21_3_2_TECHNICAL_PROBE",
        entry_regime="TECHNICAL_HOLD_PROBE", entry_time_ms=SLOT_1615,
        entry_price=entry_price, quantity=quantity,
        initial_risk_usdt=1.0, leverage_level=1, leverage=2,
        risk_fraction=0.0, maximum_notional_fraction=0.0,
        initial_margin_usdt=10.0)


class LedgerRoutingTests(unittest.TestCase):
    def test_the_runtime_has_two_separate_ledgers(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = make_runtime(Path(directory), SLOT_1615)
            self.assertEqual(runtime.ledger.attribution, STRATEGY_ATTRIBUTION)
            self.assertEqual(
                runtime.technical_ledger.attribution, "TECHNICAL_PROBE")
            self.assertIsNot(runtime.ledger, runtime.technical_ledger)

    def test_the_strategy_ledger_refuses_a_probe_in_the_runtime(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = make_runtime(Path(directory), SLOT_1615)
            with self.assertRaises(AccountingError):
                runtime.ledger.open_trade(probe_trade())

    def test_ledger_for_routes_by_who_holds_the_position(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = make_runtime(Path(directory), SLOT_1615)
            runtime.technical_ledger.open_trade(probe_trade())
            self.assertIs(
                runtime.ledger_for("BTCUSDT"), runtime.technical_ledger)
            self.assertIs(runtime.ledger_for("ETHUSDT"), runtime.ledger)

    def test_ledger_for_trade_routes_by_attribution(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = make_runtime(Path(directory), SLOT_1615)
            self.assertIs(
                runtime.ledger_for_trade(probe_trade()),
                runtime.technical_ledger)

    def test_open_trades_sees_both_attributions(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, values = make_runtime(Path(directory), SLOT_1615)
            runtime.technical_ledger.open_trade(probe_trade())
            self.assertIn("BTCUSDT", runtime.open_trades())
            self.assertNotIn("BTCUSDT", runtime.ledger.open)

    def test_own_positions_reports_the_probe_so_it_is_never_unknown(self):
        """El lifecycle sigue compartido: un probe no puede quedar huérfano."""
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = make_runtime(Path(directory), SLOT_1615)
            runtime.technical_ledger.open_trade(probe_trade())
            self.assertIn("BTCUSDT", runtime._own_positions())


class AttributionOnCloseTests(unittest.TestCase):
    def _closed(self, runtime, *, ledger, exit_price):
        return ledger.close_trade(
            "BTCUSDT", exit_time_ms=SLOT_1615 + 7_200_000,
            exit_price=exit_price, exit_regime="REPLAY",
            exit_reason="EXIT_MAX_HORIZON", fees=0.05)

    def test_a_probe_close_lands_in_the_technical_bucket(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = make_runtime(Path(directory), SLOT_1615)
            runtime.technical_ledger.open_trade(probe_trade())
            closed = self._closed(
                runtime, ledger=runtime.technical_ledger, exit_price=64000.0)
            bucket = runtime._attribute_closed(closed, reason="prueba")
            self.assertEqual(bucket, "TECHNICAL_PROBE")
            buckets = runtime.attribution.buckets()
            self.assertLess(buckets["TECHNICAL_PROBE"], 0.0)
            self.assertAlmostEqual(
                buckets["NATURAL_STRATEGY"], 0.0, places=12)

    def test_the_attribution_is_journalled_with_its_credit_flag(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = make_runtime(Path(directory), SLOT_1615)
            runtime.technical_ledger.open_trade(probe_trade())
            closed = self._closed(
                runtime, ledger=runtime.technical_ledger, exit_price=64000.0)
            runtime._attribute_closed(closed, reason="prueba")
            rows = [
                row["payload"] for row in runtime.journal.records()
                if row["kind"] == "ATTRIBUTION"]
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["bucket"], "TECHNICAL_PROBE")
            self.assertFalse(
                rows[0]["strategy_pnl_credit"],
                "el credito estrategico debe quedar dicho, y ser false")


class CampaignBoundaryWiringTests(unittest.TestCase):
    def _with_probe_history(self, directory: Path):
        runtime, _ = make_runtime(directory, SLOT_1615)
        runtime.technical_ledger.open_trade(probe_trade())
        closed = runtime.technical_ledger.close_trade(
            "BTCUSDT", exit_time_ms=SLOT_1615 + 7_200_000,
            exit_price=64703.1 - 561.0, exit_regime="REPLAY",
            exit_reason="EXCHANGE_PROTECTIVE_ALGO", fees=0.12)
        runtime._attribute_closed(closed, reason="probe historico")
        return runtime, closed

    def test_sealing_preserves_the_technical_loss(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, closed = self._with_probe_history(Path(directory))
            technical_before = runtime.technical_net_pnl()
            payload = runtime.seal_campaign_boundary(exchange_equity=EQUITY)
            self.assertAlmostEqual(
                runtime.technical_net_pnl(), technical_before, places=12,
                msg="sellar la frontera no puede borrar la perdida tecnica")
            self.assertAlmostEqual(
                payload["technical_net_preserved"], technical_before,
                places=12)
            self.assertEqual(
                payload["technical_closed_trades_preserved"], 1)

    def test_the_baseline_is_the_real_equity_now(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = self._with_probe_history(Path(directory))
            runtime.seal_campaign_boundary(exchange_equity=EQUITY)
            self.assertAlmostEqual(
                runtime.campaign_boundary.baseline_equity, EQUITY, places=8)
            self.assertAlmostEqual(
                runtime.attribution.baseline_equity, EQUITY, places=8)

    def test_the_strategy_starts_at_absolute_zero(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = self._with_probe_history(Path(directory))
            runtime.seal_campaign_boundary(exchange_equity=EQUITY)
            zero = runtime.strategy_zero_state()
            for field in ("natural_orders", "natural_fills",
                          "strategy_closed_trades"):
                self.assertEqual(zero[field], 0, field)
            for field in ("strategy_net_pnl", "strategy_expectancy",
                          "strategy_consecutive_losses", "strategy_drawdown"):
                self.assertAlmostEqual(zero[field], 0.0, places=12, msg=field)
            self.assertNotAlmostEqual(
                zero["technical_net_preserved"], 0.0, places=6,
                msg="la perdida tecnica sigue ahi, fuera de la estrategia")

    def test_the_boundary_is_journalled_and_survives_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime, _ = self._with_probe_history(root)
            payload = runtime.seal_campaign_boundary(exchange_equity=EQUITY)
            rows = [
                row for row in runtime.journal.records()
                if row["kind"] == "CAMPAIGN_BOUNDARY"]
            self.assertEqual(len(rows), 1)

            recovered = Runtime(root=root, now_ms=lambda: SLOT_1615 + 60_000)
            recovered._restore_checkpoint(recovered.checkpoint.load())
            self.assertIsNotNone(recovered.campaign_boundary)
            self.assertEqual(
                recovered.campaign_boundary.campaign_id,
                payload["campaign_id"])
            self.assertAlmostEqual(
                recovered.campaign_boundary.baseline_equity, EQUITY, places=8)
            self.assertAlmostEqual(
                recovered.technical_net_pnl(),
                runtime.technical_net_pnl(), places=12,
                msg="un reinicio no puede perder la historia tecnica")


class EconomicCampaignStateTests(unittest.TestCase):
    def test_without_a_boundary_the_campaign_is_blocked(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = make_runtime(Path(directory), SLOT_1615)
            state = runtime.economic_campaign_state()
            self.assertEqual(state["economic_campaign_state"], "BLOCKED")
            self.assertFalse(state["new_entries_allowed"])
            self.assertIn("NO_CAMPAIGN_BOUNDARY", state["block_reasons"])

    def test_a_latched_reconciliation_blocks_the_campaign(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = make_runtime(Path(directory), SLOT_1615)
            runtime.seal_campaign_boundary(exchange_equity=EQUITY)
            runtime.reconciliation_latch.latch("RECONCILIATION_FAILURE")
            state = runtime.economic_campaign_state()
            self.assertEqual(state["economic_campaign_state"], "BLOCKED")
            self.assertIn(
                "LATCHED:RECONCILIATION_FAILURE", state["block_reasons"])

    def test_a_blocked_entry_reason_blocks_the_campaign(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = make_runtime(Path(directory), SLOT_1615)
            runtime.seal_campaign_boundary(exchange_equity=EQUITY)
            runtime.risk.entries_blocked_reason = "DRAWDOWN_KILL"
            state = runtime.economic_campaign_state()
            self.assertEqual(state["economic_campaign_state"], "BLOCKED")
            self.assertEqual(state["block_reason"], "DRAWDOWN_KILL")

    def test_a_clean_sealed_campaign_is_active(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, _ = make_runtime(Path(directory), SLOT_1615)
            runtime.seal_campaign_boundary(exchange_equity=EQUITY)
            state = runtime.economic_campaign_state()
            self.assertEqual(state["economic_campaign_state"], "ACTIVE")
            self.assertTrue(state["new_entries_allowed"])
            self.assertIsNone(state["block_reason"])


class UnlockPreconditionTests(unittest.TestCase):
    """El desbloqueo exige TODAS las precondiciones, no sólo la racha."""

    def _runtime(self, directory: Path):
        runtime, _ = make_runtime(directory, SLOT_1615)
        runtime.seal_campaign_boundary(exchange_equity=EQUITY)
        runtime.risk.entries_blocked_reason = "RECONCILIATION_FAILURE"
        runtime.reconciliation_latch.latch("RECONCILIATION_FAILURE")
        return runtime

    def _dual(self, *, account="PASS", strategy="PASS", unattributed=0.0):
        return {
            "status": "PASS" if account == strategy == "PASS" else "FAIL",
            "account": {"status": account, "unattributed": unattributed},
            "strategy": {"status": strategy, "reasons": []},
        }

    def _clean_result(self):
        return {
            "exchange_positions": 0, "unknown_positions": 0,
            "unknown_orders": 0, "position_mismatches": [],
        }

    def test_three_pass_with_everything_clean_unlocks(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = self._runtime(Path(directory))
            for _ in range(RECONCILIATION_UNLATCH_STREAK):
                runtime._observe_reconciliation(
                    self._dual(), result=self._clean_result(),
                    now=runtime.now_ms())
            self.assertIsNone(runtime.risk.entries_blocked_reason)
            self.assertIsNone(runtime.reconciliation_latch.latched_reason)

    def test_a_strategy_fail_never_unlocks_even_with_the_streak(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = self._runtime(Path(directory))
            for _ in range(6):
                runtime._observe_reconciliation(
                    self._dual(strategy="FAIL"), result=self._clean_result(),
                    now=runtime.now_ms())
            self.assertEqual(
                runtime.risk.entries_blocked_reason,
                "RECONCILIATION_FAILURE",
                "una PASS de cuenta no puede tapar una FAIL de estrategia")

    def test_unknowns_block_the_unlock(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = self._runtime(Path(directory))
            dirty = {**self._clean_result(), "unknown_orders": 1}
            for _ in range(6):
                runtime._observe_reconciliation(
                    self._dual(), result=dirty, now=runtime.now_ms())
            self.assertEqual(
                runtime.risk.entries_blocked_reason, "RECONCILIATION_FAILURE")

    def test_an_unattributed_residual_blocks_the_unlock(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = self._runtime(Path(directory))
            for _ in range(6):
                runtime._observe_reconciliation(
                    self._dual(unattributed=-0.67375497),
                    result=self._clean_result(), now=runtime.now_ms())
            self.assertEqual(
                runtime.risk.entries_blocked_reason, "RECONCILIATION_FAILURE")

    def test_it_never_clears_a_different_kill_switch(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = self._runtime(Path(directory))
            runtime.risk.entries_blocked_reason = "DRAWDOWN_KILL"
            for _ in range(6):
                runtime._observe_reconciliation(
                    self._dual(), result=self._clean_result(),
                    now=runtime.now_ms())
            self.assertEqual(
                runtime.risk.entries_blocked_reason, "DRAWDOWN_KILL",
                "este desbloqueo solo puede levantar el de reconciliacion")

    def test_the_latch_and_unlatch_are_journalled(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = self._runtime(Path(directory))
            for _ in range(RECONCILIATION_UNLATCH_STREAK):
                runtime._observe_reconciliation(
                    self._dual(), result=self._clean_result(),
                    now=runtime.now_ms())
            actions = [
                row["payload"].get("action")
                for row in runtime.journal.records()
                if row["kind"] == "GATE"]
            self.assertIn("UNLATCH", actions)
            unlatch = [
                row["payload"] for row in runtime.journal.records()
                if row["kind"] == "GATE"
                and row["payload"].get("action") == "UNLATCH"][0]
            self.assertEqual(unlatch["cleared_only"], "RECONCILIATION_FAILURE")
            self.assertTrue(unlatch["other_kill_switches_untouched"])
            self.assertIn("preconditions", unlatch)

    def test_the_streak_survives_a_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime = self._runtime(root)
            runtime._observe_reconciliation(
                self._dual(), result=self._clean_result(),
                now=runtime.now_ms())
            runtime._observe_reconciliation(
                self._dual(), result=self._clean_result(),
                now=runtime.now_ms())
            runtime._checkpoint()
            recovered = Runtime(root=root, now_ms=lambda: SLOT_1615 + 60_000)
            recovered._restore_checkpoint(recovered.checkpoint.load())
            self.assertEqual(
                recovered.reconciliation_latch.consecutive_pass, 2,
                "un reinicio no puede perder la racha ya conseguida")


if __name__ == "__main__":
    unittest.main()
