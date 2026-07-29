"""B21.3.3 — la identidad recorriendo la RUTA REAL del runtime.

Tres mutaciones sobrevivieron a la suite y las tres apuntaban al mismo problema
de método: mis pruebas de identidad reimplementaban la aritmética en el propio
test, de modo que verificaban mi fórmula pero no la línea que ejecuta el bot.
Una prueba que reimplementa lo que debe vigilar no vigila nada. Las mutaciones
que sobrevivían eran:

* la reducción no registra su P&L realizado;
* se omite la parte de la comisión de entrada del tramo cerrado;
* la comisión del resize se cobra otra vez en el cierre final.

Aquí se conduce ``_execute_resize_down`` de verdad y después el cierre real por
algo protector, y se exige sobre el resultado:

    partial_realized_net + final_close_net = trade_total_net
    partial_fees        + final_fees       = comisiones del exchange
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tests.test_b21_3_1_lifecycle_recovery import SLOT_1615
from tests.test_b21_3_2_resize import resize_runtime

QUANTITY = 0.1
ENTRY_FEE = 0.05
RESIZE_FEE = 0.02
EXIT_FEE = 0.015


class _EconomicRest:
    """Vista del exchange con user trades reales: entrada, reducción y salida."""

    base_url = "https://demo-fapi.binance.com"

    def __init__(self, *, entry_price, resize_price, exit_price, remaining):
        self.entry_price = entry_price
        self.resize_price = resize_price
        self.exit_price = exit_price
        self.remaining = remaining
        self.closed = False
        #: El exchange devuelve los fills de la orden que se le envio, asi que
        #: el doble tiene que hacerlo tambien: si el identificador no coincide,
        #: el runtime cae al camino ESTIMADO y la prueba no estaria midiendo la
        #: ruta que importa.
        self.resize_order_id = None
        self.resize_client_id = None

    def user_trades(self, symbol, since_ms=0):
        rows = [
            {"orderId": 1, "clientOrderId": "b21-3-entry", "side": "BUY",
             "qty": str(QUANTITY), "price": str(self.entry_price),
             "commission": str(ENTRY_FEE)},
            {"orderId": self.resize_order_id or 2,
             "clientOrderId": self.resize_client_id or "b21-3-resize",
             "side": "SELL",
             "qty": str(QUANTITY / 2), "price": str(self.resize_price),
             "commission": str(RESIZE_FEE)},
        ]
        if self.closed:
            rows.append(
                {"orderId": 3, "clientOrderId": "b21-3-stop-1", "side": "SELL",
                 "qty": str(QUANTITY / 2), "price": str(self.exit_price),
                 "commission": str(EXIT_FEE)})
        return rows

    def positions(self, *_args, **_kwargs):
        if self.closed or self.remaining is None:
            return []
        return [{"symbol": "BTCUSDT", "positionAmt": str(self.remaining)}]

    def open_orders(self, symbol=None):
        return []

    def open_algo_orders(self, symbol=None):
        return []

    def query_order(self, symbol, client_id):
        return {"status": "FILLED", "executedQty": str(QUANTITY / 2)}


def plan_for(target):
    from b21_3bot.intent import PositionPlan

    return PositionPlan(
        symbol="BTCUSDT", action="RESIZE_DOWN", reason="PORTFOLIO_DE_RISK",
        slot_ms=SLOT_1615, target_quantity=target)


class RealPathIdentityTests(unittest.TestCase):
    def _run_full_lifecycle(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        runtime, adapter = resize_runtime(Path(tmp.name), quantity=QUANTITY)
        trade = runtime.ledger.open["BTCUSDT"]
        trade.fees = ENTRY_FEE
        entry_price = float(trade.entry_price)
        rest = _EconomicRest(
            entry_price=entry_price, resize_price=entry_price * 1.01,
            exit_price=entry_price * 1.02, remaining=QUANTITY / 2)
        adapter.rest = rest
        adapter.funding_cost = lambda *a, **k: 0.0
        adapter.cancel_owned_algo = lambda *a, **k: {"status": "CANCELED"}
        runtime.positions.records["BTCUSDT"].current_stop = entry_price * 0.97

        # El doble del exchange responde a la orden que realmente se envio.
        original_send = adapter.send

        def send(lease, **kwargs):
            response = original_send(lease, **kwargs)
            rest.resize_client_id = response["clientOrderId"]
            response["orderId"] = 2
            return response

        adapter.send = send
        runtime._execute_resize_down(plan_for(QUANTITY / 2))
        self.assertTrue(
            runtime.partial_realizations,
            "la ruta real tiene que registrar el hecho economico parcial")
        partial = runtime.partial_realizations[-1]

        rest.closed = True
        runtime._finalize_exchange_protective_close(
            "BTCUSDT", {"event_id": "algo-1"})
        self.assertFalse(
            runtime.ledger.open,
            "la posicion tiene que quedar cerrada en el ledger")
        closed = runtime.ledger.closed[-1]
        return runtime, partial, closed, rest, entry_price

    def test_the_partial_records_a_real_fill_price_and_fees(self):
        _, partial, _, rest, _ = self._run_full_lifecycle()
        self.assertAlmostEqual(
            float(partial["fill_price"]), rest.resize_price, places=8,
            msg="el precio sale de los user trades, no de una estimacion")
        self.assertGreater(
            float(partial["fees"]), RESIZE_FEE,
            "las comisiones del parcial incluyen su parte de la de entrada")
        self.assertAlmostEqual(
            float(partial["entry_fee_share"]), ENTRY_FEE / 2, places=12,
            msg="la mitad cerrada se lleva la mitad de la comision de entrada")

    def test_the_economics_are_measured_not_estimated(self):
        """Y se dice cuál de las dos cosas fue."""
        _, partial, _, _, _ = self._run_full_lifecycle()
        self.assertEqual(partial["economics_source"], "USER_TRADES")
        self.assertTrue(partial["measured_by_exchange"])

    def test_the_fees_sum_exactly_to_what_the_exchange_charged(self):
        _, partial, closed, _, _ = self._run_full_lifecycle()
        exchange_total = ENTRY_FEE + RESIZE_FEE + EXIT_FEE
        self.assertAlmostEqual(
            float(partial["fees"]) + float(closed.fees), exchange_total,
            places=12,
            msg="ni una comision de mas ni una de menos, por la ruta real")

    def test_the_closing_tranche_pays_its_own_fees_and_no_others(self):
        """El trade cerrado lleva su parte de la entrada más la salida.

        No lleva la comisión del resize: ésa ya se pagó en el parcial. La suma
        de las dos es lo que cobró el exchange, ni más ni menos.
        """
        _, _, closed, _, _ = self._run_full_lifecycle()
        self.assertAlmostEqual(
            float(closed.fees), ENTRY_FEE / 2 + EXIT_FEE, places=12,
            msg="si vale mas, la del resize se esta cobrando dos veces")

    def test_the_exit_price_is_not_averaged_with_the_reduction(self):
        """El fill de la reducción no puede contaminar el precio de salida.

        Sumar todos los fills del lado de salida desde la entrada metía la
        reducción reduceOnly en el promedio, y el tramo remanente se cerraba a
        un precio al que nadie operó nunca.
        """
        _, _, closed, rest, _ = self._run_full_lifecycle()
        self.assertAlmostEqual(
            float(closed.exit_price), rest.exit_price, places=8,
            msg="el precio de salida es el de la salida, no una media")
        self.assertNotAlmostEqual(
            float(closed.exit_price),
            (rest.resize_price + rest.exit_price) / 2, places=6)

    def test_partial_plus_final_equals_the_whole_trade(self):
        _, partial, closed, rest, entry = self._run_full_lifecycle()
        gross_total = (
            (rest.resize_price - entry) * (QUANTITY / 2)
            + (rest.exit_price - entry) * (QUANTITY / 2))
        expected = gross_total - (ENTRY_FEE + RESIZE_FEE + EXIT_FEE)
        self.assertAlmostEqual(
            float(partial["realized_pnl"]) + float(closed.net_pnl),
            expected, places=10,
            msg="la identidad exigida, medida sobre lo que el runtime produjo")

    def test_the_closed_trade_only_covers_the_remaining_tranche(self):
        _, _, closed, _, _ = self._run_full_lifecycle()
        self.assertAlmostEqual(closed.quantity, QUANTITY / 2, places=12)

    def test_the_partial_is_attributed_to_the_strategy_bucket(self):
        runtime, partial, _, _, _ = self._run_full_lifecycle()
        self.assertEqual(partial["attribution"], "NATURAL_STRATEGY")
        buckets = runtime.attribution.buckets()
        self.assertAlmostEqual(
            buckets["NATURAL_STRATEGY"],
            float(partial["realized_pnl"]) + float(
                runtime.ledger.closed[-1].net_pnl),
            places=10,
            msg="la cuenta ve el trade completo: parcial mas cierre")
        self.assertAlmostEqual(buckets["TECHNICAL_PROBE"], 0.0, places=12)


if __name__ == "__main__":
    unittest.main()
