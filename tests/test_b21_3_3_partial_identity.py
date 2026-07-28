"""B21.3.3 — la identidad de la realización parcial, con comisiones incluidas.

    partial_realized_net + final_close_net = trade_total_net

Y las comisiones deben sumar exactamente las del exchange, ni una más ni una
menos. Auditando mi propio trabajo encontré que el cierre final calculaba
``exit_fees = all_fees - trade.fees`` sobre TODAS las comisiones desde la
entrada, de modo que la comisión del resize -- ya incluida en la realización
parcial -- se cobraba **por segunda vez** y rompía esta identidad.
"""
from __future__ import annotations

import unittest

from b21_3bot.accounting import PartialRealizationEvent
from b21_3bot.telemetry import EconomicLedger, OpenTrade

SLOT = 1785190000000
HOUR = 3_600_000
ENTRY = 100.0
QUANTITY = 1.0
ENTRY_FEE = 0.05
RESIZE_FEE = 0.025
EXIT_FEE = 0.025


def natural_trade(quantity=QUANTITY, entry_price=ENTRY, fees=ENTRY_FEE):
    return OpenTrade(
        trade_id="b21-3-trade-identity", signal_event_id="s",
        decision_id="b21-3-decision-identity", symbol="BTCUSDT", side="LONG",
        engine="B21_3_OPERATIONAL_CHAMPION", entry_regime="DIRECTIONAL",
        entry_time_ms=SLOT, entry_price=entry_price, quantity=quantity,
        initial_risk_usdt=quantity * entry_price * 0.03,
        leverage_level=3, leverage=4, risk_fraction=0.01,
        maximum_notional_fraction=0.2,
        initial_margin_usdt=quantity * entry_price / 4, fees=fees)


class PartialPlusFinalIdentityTests(unittest.TestCase):
    """Reduce la mitad, cierra el resto y comprueba que todo cuadra."""

    RESIZE_PRICE = 110.0
    EXIT_PRICE = 120.0

    def _run(self):
        ledger = EconomicLedger()
        trade = natural_trade()
        ledger.open_trade(trade)

        # --- reducción de la mitad, con su parte de la comisión de entrada ---
        reduced = 0.5
        remaining = QUANTITY - reduced
        scale = remaining / QUANTITY
        entry_fee_share = trade.fees * (1.0 - scale)
        realization_fees = RESIZE_FEE + entry_fee_share
        partial = PartialRealizationEvent.compute(
            trade_id=trade.trade_id, symbol="BTCUSDT", side="LONG",
            slot_ms=SLOT + HOUR, entry_price=ENTRY,
            fill_price=self.RESIZE_PRICE, reduced_quantity=reduced,
            remaining_quantity=remaining, fees=realization_fees,
            attribution="NATURAL_STRATEGY", reason="DE_RISK", resize_count=1)
        trade.quantity = remaining
        trade.realized_partial_pnl = partial.realized_pnl
        trade.fees_booked = realization_fees
        trade.fees = trade.fees - entry_fee_share

        # --- cierre final del remanente ---
        all_fees = ENTRY_FEE + RESIZE_FEE + EXIT_FEE
        exit_fees = max(0.0, all_fees - trade.fees - trade.fees_booked)
        closed = ledger.close_trade(
            "BTCUSDT", exit_time_ms=SLOT + 4 * HOUR,
            exit_price=self.EXIT_PRICE, exit_regime="DIRECTIONAL",
            exit_reason="EXIT_MAX_HORIZON", fees=exit_fees)
        return partial, closed, all_fees, exit_fees

    def test_the_exit_fee_is_only_the_exit_fee(self):
        _, _, _, exit_fees = self._run()
        self.assertAlmostEqual(
            exit_fees, EXIT_FEE, places=12,
            msg="la comision del resize no puede volver a cobrarse al cerrar")

    def test_the_fees_sum_exactly_to_the_exchange_total(self):
        partial, closed, all_fees, _ = self._run()
        self.assertAlmostEqual(
            partial.fees + closed.fees, all_fees, places=12,
            msg="ni una comision de mas ni una de menos")

    def test_partial_plus_final_equals_the_whole_trade(self):
        partial, closed, all_fees, _ = self._run()
        gross_total = (self.RESIZE_PRICE - ENTRY) * 0.5 + (
            self.EXIT_PRICE - ENTRY) * 0.5
        expected_total = gross_total - all_fees
        self.assertAlmostEqual(
            partial.realized_pnl + closed.net_pnl, expected_total, places=12,
            msg="partial + final debe ser exactamente el total del trade")

    def test_the_remaining_quantity_is_what_closes(self):
        partial, closed, _, _ = self._run()
        self.assertAlmostEqual(partial.remaining_quantity, 0.5, places=12)
        self.assertAlmostEqual(closed.quantity, 0.5, places=12)

    def test_the_identity_holds_for_a_losing_reduction(self):
        self.RESIZE_PRICE = 90.0
        self.EXIT_PRICE = 95.0
        partial, closed, all_fees, _ = self._run()
        gross_total = (90.0 - ENTRY) * 0.5 + (95.0 - ENTRY) * 0.5
        self.assertLess(partial.realized_pnl, 0.0)
        self.assertAlmostEqual(
            partial.realized_pnl + closed.net_pnl, gross_total - all_fees,
            places=12)

    def test_the_identity_holds_for_a_short(self):
        ledger = EconomicLedger()
        trade = natural_trade()
        trade.side = "SHORT"
        ledger.open_trade(trade)
        reduced, remaining = 0.5, 0.5
        entry_fee_share = trade.fees * 0.5
        realization_fees = RESIZE_FEE + entry_fee_share
        partial = PartialRealizationEvent.compute(
            trade_id=trade.trade_id, symbol="BTCUSDT", side="SHORT",
            slot_ms=SLOT + HOUR, entry_price=ENTRY, fill_price=90.0,
            reduced_quantity=reduced, remaining_quantity=remaining,
            fees=realization_fees, attribution="NATURAL_STRATEGY",
            reason="DE_RISK", resize_count=1)
        self.assertGreater(
            partial.realized_pnl, 0.0,
            "un short reducido mas abajo gana, no pierde")
        trade.quantity = remaining
        trade.fees_booked = realization_fees
        trade.fees = trade.fees - entry_fee_share
        all_fees = ENTRY_FEE + RESIZE_FEE + EXIT_FEE
        exit_fees = max(0.0, all_fees - trade.fees - trade.fees_booked)
        closed = ledger.close_trade(
            "BTCUSDT", exit_time_ms=SLOT + 4 * HOUR, exit_price=80.0,
            exit_regime="DIRECTIONAL", exit_reason="EXIT_MAX_HORIZON",
            fees=exit_fees)
        gross_total = (ENTRY - 90.0) * 0.5 + (ENTRY - 80.0) * 0.5
        self.assertAlmostEqual(
            partial.realized_pnl + closed.net_pnl, gross_total - all_fees,
            places=12)


class FeeAccountingRegressionTests(unittest.TestCase):
    """Fija el defecto exacto que la auditoría encontró."""

    def test_ignoring_fees_booked_would_double_charge_the_resize(self):
        all_fees = ENTRY_FEE + RESIZE_FEE + EXIT_FEE
        remaining_entry_fee = ENTRY_FEE * 0.5
        fees_booked = RESIZE_FEE + ENTRY_FEE * 0.5
        naive = max(0.0, all_fees - remaining_entry_fee)
        correct = max(0.0, all_fees - remaining_entry_fee - fees_booked)
        self.assertAlmostEqual(correct, EXIT_FEE, places=12)
        self.assertGreater(
            naive, correct,
            "la version ingenua cobra mas de lo que el exchange cobro")
        self.assertAlmostEqual(
            naive - correct, fees_booked, places=12,
            msg="el exceso es exactamente lo ya contabilizado en el parcial")

    def test_the_trade_carries_the_booked_fees_field(self):
        trade = natural_trade()
        self.assertEqual(trade.fees_booked, 0.0)
        self.assertEqual(trade.realized_partial_pnl, 0.0)


if __name__ == "__main__":
    unittest.main()
