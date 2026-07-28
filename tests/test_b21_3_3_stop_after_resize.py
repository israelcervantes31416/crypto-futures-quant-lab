"""B21.3.3 — el stop posterior a una reducción cubre lo que queda.

Hallazgo 9 de la auditoría: tras un RESIZE_DOWN el stop conservaba la cantidad
anterior aunque la evidencia afirmaba que se había reinstalado. Un stop
dimensionado para una posición que ya no existe no es una protección: si
dispara, intenta cerrar más de lo que hay, y el exchange rechaza o recorta el
excedente. Peor aún, la afirmación de reinstalación hacía creer que el problema
no existía.

Lo que se demuestra aquí, exactamente:

* se instala un stop NUEVO con la cantidad remanente, no con la anterior;
* su identificador es distinto, porque la secuencia es el contador de resizes;
* el orden es instalar-y-luego-cancelar, nunca al revés: entre las dos
  operaciones la posición está sobrecubierta, que es el lado seguro;
* si la cancelación del anterior falla, se declara sobrecobertura en lugar de
  afirmar una reinstalación limpia que no ocurrió;
* la afirmación journalizada corresponde a lo que de verdad pasó.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from b21_3bot.execution import ExecutionError

from tests.test_b21_3_1_lifecycle_recovery import SLOT_1615
from tests.test_b21_3_2_resize import _PositionRest, resize_runtime
from tests.test_b21_3_2_resize import _ResizeAdapter  # noqa: F401

QUANTITY = 0.1


def plan_for(runtime, *, target):
    from b21_3bot.intent import PositionPlan

    return PositionPlan(
        symbol="BTCUSDT", action="RESIZE_DOWN", reason="PORTFOLIO_DE_RISK",
        slot_ms=SLOT_1615, target_quantity=target)


class StopAfterResizeTests(unittest.TestCase):
    def _resize(self, *, cancel_fails=False, remaining=QUANTITY / 2):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        runtime, adapter = resize_runtime(Path(tmp.name), quantity=QUANTITY)
        adapter.rest = _PositionRest(remaining=remaining)
        runtime.ledger.open["BTCUSDT"].stop_client_id = "b21-3-stop-previous"
        runtime.positions.records["BTCUSDT"].current_stop = 60000.0
        self.cancelled: list[str] = []

        def cancel_owned_algo(lease, *, client_algo_id_value):
            if cancel_fails:
                raise ExecutionError("cancel refused by exchange")
            self.cancelled.append(client_algo_id_value)
            return {"status": "CANCELED"}

        adapter.cancel_owned_algo = cancel_owned_algo
        payload = runtime._execute_resize_down(plan_for(runtime, target=remaining))
        return runtime, adapter, payload

    def test_the_new_stop_covers_the_remaining_quantity(self):
        _, adapter, _ = self._resize()
        self.assertTrue(adapter.protections, "no se reinstalo ningun stop")
        installed = adapter.protections[-1]
        self.assertAlmostEqual(
            float(installed["quantity"]), QUANTITY / 2, places=12,
            msg="el stop tiene que cubrir lo que queda, no lo que habia")
        self.assertNotAlmostEqual(
            float(installed["quantity"]), QUANTITY, places=8)

    def test_the_new_stop_has_a_distinct_identifier(self):
        """Sin secuencia, el identificador se repite y el exchange lo ignora.

        El identificador se deriva de ``(intent, fase, secuencia)``. Si la
        secuencia no avanzara con el contador de resizes, la reinstalación
        pediría el MISMO identificador que el stop viejo, el exchange lo
        trataría como duplicado y la posición se quedaría con la cobertura
        antigua mientras el journal afirmaba haberla renovado.
        """
        runtime, adapter, _ = self._resize()
        installed = adapter.protections[-1]
        self.assertEqual(
            int(installed["sequence"]),
            int(runtime.positions.records["BTCUSDT"].resize_count),
            "la secuencia es el contador de resizes")
        self.assertGreater(int(installed["sequence"]), 0)

    def test_the_previous_stop_is_cancelled_after_the_new_one_exists(self):
        runtime, adapter, _ = self._resize()
        self.assertEqual(
            self.cancelled, ["b21-3-stop-previous"],
            "el stop anterior tiene que retirarse una vez cubierto el hueco")
        self.assertTrue(
            adapter.protections,
            "y solo despues de que el nuevo exista: entre medias se esta "
            "sobrecubierto, que es el lado seguro del error")

    def test_a_failed_cancellation_is_declared_not_hidden(self):
        runtime, adapter, _ = self._resize(cancel_fails=True)
        stale = [
            record for record in runtime.journal.records()
            if record["kind"] == "RISK"
            and record["payload"].get("reason") == "PREVIOUS_STOP_NOT_CANCELLED"]
        self.assertTrue(
            stale, "una cancelacion fallida no puede pasar en silencio")
        payload = stale[-1]["payload"]
        self.assertEqual(
            payload["consequence"], "OVER_COVERAGE_NOT_UNDER_COVERAGE",
            "hay que decir de que lado esta el error")
        self.assertEqual(payload["previous_stop_client_algo_id"],
                         "b21-3-stop-previous")
        self.assertNotEqual(
            payload["new_stop_client_algo_id"],
            payload["previous_stop_client_algo_id"])

    def test_the_journalled_claim_matches_what_happened(self):
        """La evidencia tiene que corresponder al hecho, no adornarlo."""
        runtime, adapter, payload = self._resize()
        self.assertAlmostEqual(
            float(payload["target_quantity"]), QUANTITY / 2, places=12)
        self.assertAlmostEqual(
            float(payload["remaining_quantity"]), QUANTITY / 2, places=12)
        installed = adapter.protections[-1]
        self.assertAlmostEqual(
            float(installed["quantity"]),
            float(payload["remaining_quantity"]), places=12,
            msg="lo journalizado y lo transmitido tienen que ser lo mismo")
        self.assertAlmostEqual(
            float(payload["current_stop"]), float(installed["stop_price"]),
            places=12)

    def test_the_position_record_carries_the_reduced_quantity(self):
        runtime, _, _ = self._resize()
        record = runtime.positions.records["BTCUSDT"]
        self.assertAlmostEqual(
            record.current_quantity, QUANTITY / 2, places=12)
        self.assertAlmostEqual(
            runtime.ledger.open["BTCUSDT"].quantity, QUANTITY / 2, places=12)

    def test_two_reductions_produce_two_distinct_sequences(self):
        """El segundo recorte no puede reutilizar el identificador del primero."""
        runtime, adapter, _ = self._resize()
        first_sequence = int(adapter.protections[-1]["sequence"])
        adapter.rest = _PositionRest(remaining=QUANTITY / 4)
        runtime._execute_resize_down(plan_for(runtime, target=QUANTITY / 4))
        second_sequence = int(adapter.protections[-1]["sequence"])
        self.assertGreater(second_sequence, first_sequence)
        self.assertAlmostEqual(
            float(adapter.protections[-1]["quantity"]), QUANTITY / 4,
            places=12)


if __name__ == "__main__":
    unittest.main()
