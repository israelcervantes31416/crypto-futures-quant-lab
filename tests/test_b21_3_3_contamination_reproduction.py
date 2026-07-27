"""B21.3.3 — reproducción exacta de la contaminación económica de B21.3.2.

Estas pruebas se escriben ANTES de corregir y afirman la conducta correcta, de
modo que fallan en el HEAD base con las cifras reales observadas en la cuenta
Demo y pasan sólo cuando la contabilidad queda separada por construcción.

Cifras congeladas del estado real, antes de cualquier corrección
(`docs/gates/b21_3_3/evidence/B21_3_3_CONTAMINATION_REPRODUCTION.json`):

    exchange_equity_change   = -1.34702063
    strategy_local_net_pnl   = -0.67326566
    difference               = -0.67375497

La diferencia no es ruido de redondeo: es **exactamente** la mitad que
`RESIZE_DOWN` redujo en el exchange y nunca contabilizó, porque registra
cantidad, riesgo y margen pero no precio de fill, fees ni P&L realizado parcial.
"""
from __future__ import annotations

import unittest

from b21_3bot.telemetry import EconomicLedger, OpenTrade

#: Cambio real de equity en el exchange entre el baseline de campaña y el cierre.
EXCHANGE_EQUITY_CHANGE = -1.34702063
#: Lo único que el ledger de estrategia llegó a contabilizar: la mitad remanente.
STRATEGY_LOCAL_NET_PNL = -0.67326566
#: La mitad omitida por el resize, idéntica a la diferencia de reconciliación.
RECONCILIATION_DIFFERENCE = -0.67375497

PROBE_ENGINE = "B21_3_2_TECHNICAL_PROBE"
PROBE_REGIME = "TECHNICAL_HOLD_PROBE"
PROBE_TRADE_ID = "hold-probe-1785190292650"
SLOT = 1785190292650
HOUR = 3_600_000


def probe_trade(*, quantity=0.0024, entry_price=64703.1) -> OpenTrade:
    """El trade tal como el probe real lo insertó en el ledger de estrategia."""
    return OpenTrade(
        trade_id=PROBE_TRADE_ID,
        signal_event_id=f"{PROBE_TRADE_ID}-signal",
        decision_id="B21-3-2-HOLDPROBE-1785190292650",
        symbol="BTCUSDT", side="LONG",
        engine=PROBE_ENGINE, entry_regime=PROBE_REGIME,
        entry_time_ms=SLOT, entry_price=entry_price, quantity=quantity,
        initial_risk_usdt=quantity * entry_price * 0.03,
        leverage_level=1, leverage=2, risk_fraction=0.0,
        maximum_notional_fraction=0.0,
        initial_margin_usdt=quantity * entry_price / 2)


class ExactArithmeticTests(unittest.TestCase):
    """La identidad que prueba que la diferencia es la mitad omitida."""

    def test_the_booked_half_plus_the_omitted_half_is_the_exchange_change(self):
        self.assertAlmostEqual(
            STRATEGY_LOCAL_NET_PNL + RECONCILIATION_DIFFERENCE,
            EXCHANGE_EQUITY_CHANGE, places=8,
            msg="si esto no cierra, la diferencia no es la mitad omitida")

    def test_the_two_halves_are_almost_equal_because_the_resize_was_half(self):
        self.assertAlmostEqual(
            STRATEGY_LOCAL_NET_PNL, RECONCILIATION_DIFFERENCE, places=3,
            msg="el resize redujo exactamente la mitad de la posición")

    def test_the_omitted_half_is_not_rounding_noise(self):
        self.assertGreater(
            abs(RECONCILIATION_DIFFERENCE), 0.5,
            "una diferencia de medio USDT no puede atribuirse a redondeo")


class StrategyLedgerIsolationTests(unittest.TestCase):
    """Un probe técnico no puede convertirse en un trade estratégico.

    Reproduce el hallazgo 1, 2 y 3: el probe se inserta en el MISMO
    ``EconomicLedger`` de la estrategia, `strategy_pnl_credit=false` no es
    vinculante, y el probe aparece como trade cerrado estratégico aunque existen
    cero órdenes y cero fills naturales.
    """

    def _closed_probe(self):
        ledger = EconomicLedger()
        ledger.initial_equity = 4997.64814916
        ledger.current_equity = 4997.64814916
        ledger.peak_equity = 4997.64814916
        ledger.open_trade(probe_trade(quantity=0.0012))
        ledger.close_trade(
            "BTCUSDT", exit_time_ms=SLOT + 2 * HOUR, exit_price=64703.1 - 500.0,
            exit_regime="UNCLASSIFIED", exit_reason="EXCHANGE_PROTECTIVE_ALGO",
            fees=0.06162566)
        return ledger

    def test_a_technical_probe_never_becomes_a_strategic_closed_trade(self):
        ledger = self._closed_probe()
        strategic = [
            row for row in ledger.closed
            if row.engine == PROBE_ENGINE or row.entry_regime == PROBE_REGIME]
        self.assertEqual(
            strategic, [],
            "un probe tecnico jamas debe figurar como trade estrategico; "
            "observado en la cuenta real: 1 trade cerrado con engine "
            f"{PROBE_ENGINE}")

    def test_zero_natural_orders_implies_zero_strategic_trades(self):
        ledger = self._closed_probe()
        natural_orders = 0
        natural_fills = 0
        self.assertEqual((natural_orders, natural_fills), (0, 0))
        self.assertEqual(
            len(ledger.closed), 0,
            "cero ordenes y cero fills naturales obligan a cero trades "
            "estrategicos")

    def test_zero_natural_orders_implies_zero_strategic_pnl(self):
        ledger = self._closed_probe()
        self.assertAlmostEqual(
            sum(row.net_pnl for row in ledger.closed), 0.0, places=12,
            msg="el P&L estrategico debe ser cero sin actividad natural")

    def test_zero_natural_orders_implies_zero_consecutive_losses(self):
        ledger = self._closed_probe()
        losses = 0
        for row in ledger.closed:
            losses = losses + 1 if row.net_pnl < 0 else 0
        self.assertEqual(
            losses, 0,
            "una perdida tecnica no puede contar como perdida consecutiva "
            "estrategica, porque bajaria el techo de apalancamiento real")


class ResizeAccountingTests(unittest.TestCase):
    """El resize debe dejar un hecho económico durable, no sólo cantidades.

    Reproduce los hallazgos 4 y 5: `RESIZE_DOWN` reduce cantidad, riesgo y
    margen, pero no registra precio de fill, fees ni P&L realizado parcial, y
    por eso la mitad reducida desaparece de la contabilidad.
    """

    REQUIRED_FIELDS = (
        "fill_price", "fees", "realized_pnl", "reduced_quantity",
        "remaining_quantity", "attribution",
    )

    def test_the_journalled_resize_carries_the_realised_economics(self):
        from b21_3bot.runtime import RESIZE_ECONOMIC_FIELDS

        for field in self.REQUIRED_FIELDS:
            self.assertIn(
                field, RESIZE_ECONOMIC_FIELDS,
                f"un RESIZE_DOWN sin {field} deja dinero real sin contabilizar")

    def test_the_observed_resize_record_lacked_every_economic_field(self):
        """Lo que realmente se journalizó en la cuenta Demo, como referencia."""
        observed = {
            "action": "RESIZE_DOWN", "reduced_by": 0.0012,
            "target_quantity": 0.0012, "current_stop": 62762.007,
            "resize_count": 1, "symbol": "BTCUSDT",
            "slot_ms": 1785192300000, "exit_reason": None,
        }
        for field in ("fill_price", "fees", "realized_pnl"):
            self.assertNotIn(
                field, observed,
                "registro observado en B21.3.2: sin economia realizada")


class AttributionIdentityTests(unittest.TestCase):
    """La variación completa de equity debe quedar explicada por buckets."""

    def test_the_attribution_buckets_exist_and_cover_every_source(self):
        from b21_3bot.accounting import ATTRIBUTION_BUCKETS

        for bucket in ("NATURAL_STRATEGY", "TECHNICAL_PROBE", "REMEDIATION",
                       "FEES", "FUNDING", "ACCOUNT_ADJUSTMENT",
                       "UNATTRIBUTED"):
            self.assertIn(bucket, ATTRIBUTION_BUCKETS)

    def test_the_observed_change_is_fully_attributable_to_the_probe(self):
        from b21_3bot.accounting import AccountAttributionLedger

        ledger = AccountAttributionLedger(baseline_equity=4997.64814916)
        ledger.attribute(
            "TECHNICAL_PROBE", STRATEGY_LOCAL_NET_PNL,
            reason="mitad remanente cerrada por el algo protector",
            reference=PROBE_TRADE_ID)
        ledger.attribute(
            "TECHNICAL_PROBE", RECONCILIATION_DIFFERENCE,
            reason="mitad reducida por RESIZE_DOWN",
            reference=PROBE_TRADE_ID)
        report = ledger.reconcile(exchange_equity=4996.30112853)
        self.assertEqual(report["status"], "PASS")
        self.assertAlmostEqual(
            report["buckets"]["TECHNICAL_PROBE"], EXCHANGE_EQUITY_CHANGE,
            places=8)
        self.assertAlmostEqual(report["buckets"]["NATURAL_STRATEGY"], 0.0,
                               places=12)
        self.assertAlmostEqual(report["unattributed"], 0.0, places=8)


if __name__ == "__main__":
    unittest.main()
