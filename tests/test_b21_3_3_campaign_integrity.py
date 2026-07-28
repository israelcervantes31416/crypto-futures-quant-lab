"""B21.3.3 — frontera de campaña, reconciliación dual y desbloqueo honesto.

Cubre los hallazgos 6 y 7 de la auditoría:

* ``RECONCILIATION_FAILURE`` podía quedarse pegado después de recuperar, dejando
  el runtime vivo con las entradas bloqueadas para siempre y sin que el estado
  lo dijera;
* el baseline de campaña se fijó ANTES de los probes, de modo que la pérdida
  técnica del probe se atribuía a la campaña natural y la reconciliación no
  podía cuadrar nunca.
"""
from __future__ import annotations

import unittest

from b21_3bot.accounting import (
    RECONCILIATION_LATCH_REASONS, RECONCILIATION_UNLATCH_STREAK,
    AccountAttributionLedger, CampaignBoundary, ReconciliationLatch,
    dual_reconciliation)

BASELINE_BEFORE_PROBE = 4997.64814916
EQUITY_AFTER_PROBE = 4996.30112853
PROBE_NET = -1.34702063


class ReconciliationLatchTests(unittest.TestCase):
    def test_the_latch_counts_but_never_unlocks_itself(self):
        """La racha es necesaria y no suficiente, así que la clase sólo cuenta.

        Cuando esta clase se desbloqueaba a sí misma, el runtime encontraba el
        bloqueo ya retirado y su comprobación de precondiciones -- unknowns,
        posición explicada, journal y checkpoint sanos -- no servía para nada.
        """
        latch = ReconciliationLatch()
        latch.latch("RECONCILIATION_FAILURE")
        for _ in range(10):
            latch.observe("PASS")
        self.assertEqual(
            latch.latched_reason, "RECONCILIATION_FAILURE",
            "sólo el runtime puede decidir el desbloqueo")
        self.assertTrue(latch.may_clear())

    def test_a_single_pass_does_not_permit_unlocking(self):
        latch = ReconciliationLatch()
        latch.latch("RECONCILIATION_FAILURE")
        result = latch.observe("PASS")
        self.assertFalse(result["may_clear"])
        self.assertFalse(result["streak_met"])
        self.assertIsNone(latch.clear())

    def test_three_consecutive_pass_permit_unlocking(self):
        latch = ReconciliationLatch()
        latch.latch("RECONCILIATION_FAILURE")
        for _ in range(RECONCILIATION_UNLATCH_STREAK - 1):
            latch.observe("PASS")
        final = latch.observe("PASS")
        self.assertTrue(final["may_clear"])
        self.assertEqual(latch.clear(), "RECONCILIATION_FAILURE")
        self.assertIsNone(latch.latched_reason)

    def test_a_failure_resets_the_streak(self):
        latch = ReconciliationLatch()
        latch.latch("RECONCILIATION_FAILURE")
        latch.observe("PASS")
        latch.observe("PASS")
        latch.observe("FAIL")
        self.assertEqual(latch.consecutive_pass, 0)
        result = latch.observe("PASS")
        self.assertFalse(
            result["may_clear"], "la racha debe empezar de nuevo tras un fallo")

    def test_it_never_clears_another_kill_switch(self):
        """Un fallo de reconciliación recuperado no dice nada sobre lo demás."""
        for reason in ("DRAWDOWN_KILL", "DAILY_LOSS_KILL",
                       "PROTECTIVE_COVERAGE_REPAIR", "PROTECTION_FAILURE",
                       "RESIZE_UNCONFIRMED"):
            with self.subTest(reason=reason):
                latch = ReconciliationLatch()
                latch.latch(reason)
                for _ in range(10):
                    latch.observe("PASS")
                self.assertFalse(latch.may_clear())
                self.assertIsNone(latch.clear())
                self.assertEqual(
                    latch.latched_reason, reason,
                    "este desbloqueo sólo puede levantar el suyo")

    def test_clearing_a_different_reason_is_refused(self):
        latch = ReconciliationLatch()
        latch.latch("RECONCILIATION_FAILURE")
        for _ in range(RECONCILIATION_UNLATCH_STREAK):
            latch.observe("PASS")
        self.assertIsNone(
            latch.clear(reason="DRAWDOWN_KILL"),
            "no se puede levantar un motivo distinto del vigente")
        self.assertEqual(latch.latched_reason, "RECONCILIATION_FAILURE")

    def test_the_unlatchable_reasons_are_frozen_and_narrow(self):
        self.assertIn("RECONCILIATION_FAILURE", RECONCILIATION_LATCH_REASONS)
        self.assertNotIn("DRAWDOWN_KILL", RECONCILIATION_LATCH_REASONS)
        self.assertNotIn("KILL_SWITCH", RECONCILIATION_LATCH_REASONS)

    def test_the_streak_survives_a_snapshot_round_trip(self):
        latch = ReconciliationLatch()
        latch.latch("RECONCILIATION_FAILURE")
        latch.observe("PASS")
        latch.observe("PASS")
        restored = ReconciliationLatch.restore(latch.snapshot())
        self.assertEqual(restored.consecutive_pass, 2)
        self.assertEqual(restored.latched_reason, "RECONCILIATION_FAILURE")
        self.assertTrue(
            restored.observe("PASS")["may_clear"],
            "un reinicio no puede perder la racha ya conseguida")


class CampaignBoundaryTests(unittest.TestCase):
    def test_the_baseline_is_sealed_after_the_probe_not_before(self):
        boundary = CampaignBoundary.seal(
            campaign_id="b21-3-3-campaign-1",
            exchange_equity=EQUITY_AFTER_PROBE, now_ms=1785192400000,
            after_probe="hold-probe-1785190292650",
            probe_net_before=PROBE_NET)
        self.assertAlmostEqual(
            boundary.baseline_equity, EQUITY_AFTER_PROBE, places=8)
        self.assertNotAlmostEqual(
            boundary.baseline_equity, BASELINE_BEFORE_PROBE, places=6,
            msg="usar el equity previo al probe fue el defecto de B21.3.2")

    def test_the_probe_loss_stays_outside_the_campaign(self):
        boundary = CampaignBoundary.seal(
            campaign_id="c1", exchange_equity=EQUITY_AFTER_PROBE,
            now_ms=1785192400000, probe_net_before=PROBE_NET)
        self.assertAlmostEqual(
            boundary.probe_net_before_boundary, PROBE_NET, places=8)
        self.assertFalse(
            boundary.contains(1785190292650),
            "un hecho anterior a la frontera no pertenece a la campaña")
        self.assertTrue(boundary.contains(1785192400001))

    def test_a_campaign_with_no_natural_activity_reconciles_at_zero(self):
        boundary = CampaignBoundary.seal(
            campaign_id="c1", exchange_equity=EQUITY_AFTER_PROBE,
            now_ms=1785192400000, probe_net_before=PROBE_NET)
        account = AccountAttributionLedger(
            baseline_equity=boundary.baseline_equity)
        report = account.reconcile(exchange_equity=EQUITY_AFTER_PROBE)
        dual = dual_reconciliation(
            account_report=report, strategy_net=0.0,
            strategy_closed_trades=0, natural_orders=0, natural_fills=0,
            boundary=boundary)
        self.assertEqual(dual["status"], "PASS")
        self.assertEqual(dual["strategy"]["status"], "PASS")
        self.assertAlmostEqual(dual["strategy"]["net_pnl"], 0.0, places=12)

    def test_the_boundary_survives_a_snapshot_round_trip(self):
        boundary = CampaignBoundary.seal(
            campaign_id="c1", exchange_equity=EQUITY_AFTER_PROBE,
            now_ms=1785192400000, after_probe="p", probe_net_before=PROBE_NET)
        restored = CampaignBoundary.restore(boundary.snapshot())
        self.assertEqual(restored.campaign_id, "c1")
        self.assertAlmostEqual(
            restored.baseline_equity, EQUITY_AFTER_PROBE, places=8)


class DualReconciliationTests(unittest.TestCase):
    def _account(self, *, buckets):
        ledger = AccountAttributionLedger(baseline_equity=BASELINE_BEFORE_PROBE)
        for bucket, amount in buckets:
            ledger.attribute(bucket, amount, reason="prueba")
        return ledger

    def test_the_observed_contamination_fails_the_strategy_side(self):
        """Reproduce el estado real de B21.3.2 y exige que se declare FAIL."""
        ledger = self._account(buckets=[("NATURAL_STRATEGY", PROBE_NET)])
        report = ledger.reconcile(exchange_equity=EQUITY_AFTER_PROBE)
        dual = dual_reconciliation(
            account_report=report, strategy_net=PROBE_NET,
            strategy_closed_trades=1, natural_orders=0, natural_fills=0)
        self.assertEqual(dual["status"], "FAIL")
        self.assertIn(
            "STRATEGY_TRADES_WITHOUT_NATURAL_ORDERS",
            dual["strategy"]["reasons"])
        self.assertIn(
            "STRATEGY_PNL_WITHOUT_NATURAL_ORDERS",
            dual["strategy"]["reasons"])

    def test_the_same_loss_attributed_to_the_probe_passes_both_sides(self):
        ledger = self._account(buckets=[("TECHNICAL_PROBE", PROBE_NET)])
        report = ledger.reconcile(exchange_equity=EQUITY_AFTER_PROBE)
        dual = dual_reconciliation(
            account_report=report, strategy_net=0.0,
            strategy_closed_trades=0, natural_orders=0, natural_fills=0)
        self.assertEqual(dual["status"], "PASS")
        self.assertAlmostEqual(
            dual["account"]["buckets"]["TECHNICAL_PROBE"], PROBE_NET, places=8)
        self.assertAlmostEqual(
            dual["account"]["buckets"]["NATURAL_STRATEGY"], 0.0, places=12)

    def test_an_unexplained_change_lands_in_unattributed_and_fails(self):
        ledger = self._account(buckets=[("TECHNICAL_PROBE", -0.67326566)])
        report = ledger.reconcile(exchange_equity=EQUITY_AFTER_PROBE)
        self.assertEqual(
            report["status"], "FAIL",
            "media posición sin explicar no puede pasar la reconciliación")
        self.assertAlmostEqual(
            report["unattributed"], -0.67375497, places=6)
        self.assertAlmostEqual(
            report["buckets"]["UNATTRIBUTED"], -0.67375497, places=6)

    def test_natural_activity_permits_a_non_zero_strategy_pnl(self):
        ledger = self._account(buckets=[("NATURAL_STRATEGY", -0.5)])
        report = ledger.reconcile(
            exchange_equity=BASELINE_BEFORE_PROBE - 0.5)
        dual = dual_reconciliation(
            account_report=report, strategy_net=-0.5,
            strategy_closed_trades=1, natural_orders=2, natural_fills=2)
        self.assertEqual(
            dual["status"], "PASS",
            "con actividad natural real el P&L estratégico es legítimo")


if __name__ == "__main__":
    unittest.main()
