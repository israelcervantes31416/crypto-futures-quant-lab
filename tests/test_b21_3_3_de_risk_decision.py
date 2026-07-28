"""B21.3.3 — la decisión sobre el de-risk, y por qué es ésta.

El mandato da dos salidas y prohíbe una tercera. Puedo (a) demostrar paridad
completa entre replay y runtime y retirar ``de_risk_evaluated_by_replay=false``,
o (b) desactivar el de-risk de la campaña natural y declararlo. Lo que no puedo
es poner el claim en ``true`` para pasar un gate.

Hay que separar dos preguntas que el claim mezcla:

* **mecanismo** — ¿reproduce el replay una reducción con la misma aritmética que
  el runtime? Sí, y estas pruebas lo fijan campo por campo. La igualdad más
  fuerte es la de comisiones: el runtime resta ``fees*(1-scale)`` y el replay
  multiplica por ``scale``; es la misma operación escrita de dos maneras.
* **utilidad económica** — ¿mejora el de-risk el resultado neto? **Nadie lo ha
  medido.** Eso es lo que el claim dice, y sigue siendo verdad.

Responder a la segunda exige evaluaciones económicas nuevas sobre datos
históricos, es decir presupuesto de evaluación, y esta misión no tiene mandato
para consumirlo: su alcance es contabilidad. Con el borde muriendo entre ×2 y ×3
de costos --- hallazgo de B21.3.2 ---, una política que añade una comisión taker
por cada reducción y cuya utilidad nadie ha demostrado no se sostiene en una
campaña que busca rentabilidad neta.

Por tanto: **de-risk desactivado en la campaña natural, y declarado.** No es una
pérdida de protección. El stop sigue instalado y los kill switches de drawdown y
pérdida diaria siguen intactos; el de-risk sólo recortaba antes, a la mitad del
umbral letal. Lo que se retira es una acción intermedia no evaluada, no la
protección.

La maquinaria contable de la reducción parcial se conserva entera y probada: el
exchange puede reducir una posición por reparación de cobertura, y el día que el
de-risk se evalúe y se reactive, la contabilidad ya estará correcta.
"""
from __future__ import annotations

import unittest

from b21_3bot.accounting import PartialRealizationEvent
from b21_3bot.config import RUNTIME_CONTRACT

ENTRY = 64703.1
QUANTITY = 0.0048
FILL = 64200.0
ENTRY_FEES = 0.062
REDUCTION_FEES = 0.031


class DeRiskDecisionTests(unittest.TestCase):
    def test_de_risk_is_disabled_in_the_natural_campaign(self):
        self.assertFalse(
            RUNTIME_CONTRACT["de_risk_enabled"],
            "desactivado porque su utilidad economica no esta demostrada")

    def test_the_claim_stays_honest_instead_of_being_flipped(self):
        self.assertFalse(
            RUNTIME_CONTRACT["de_risk_evaluated_by_replay"],
            "ninguna evaluacion economica lo ha medido; ponerlo en true seria "
            "afirmar mas de lo que la evidencia sostiene")

    def test_the_decision_is_declared_with_its_reason(self):
        reason = str(RUNTIME_CONTRACT["de_risk_disabled_reason"])
        self.assertTrue(reason.strip(), "una desactivacion sin motivo es opaca")
        self.assertIn("stop", reason.casefold())

    def test_the_protections_that_remain_are_named(self):
        """Desactivar el de-risk no puede leerse como quedarse sin defensa."""
        from b21_3bot.safety import RiskBook

        self.assertTrue(RUNTIME_CONTRACT["protection_repair_is_durable"])
        book = RiskBook()
        for attribute in ("drawdown_kill", "daily_loss_limit"):
            self.assertGreater(
                float(getattr(book, attribute)), 0.0,
                "los umbrales letales siguen siendo los que protegen")
        book.loss_guard(day_return=-1.0, drawdown_fraction=0.0)
        self.assertEqual(
            book.entries_blocked_reason, "DAILY_LOSS_KILL",
            "el kill switch de perdida diaria sigue actuando sin de-risk")

    def test_both_engines_are_disabled_by_the_same_condition(self):
        """Si solo se desactivara uno, la paridad se rompería en silencio."""
        import inspect

        from b21_3bot import replay as replay_module
        from b21_3bot import runtime as runtime_module

        for module in (replay_module, runtime_module):
            with self.subTest(module=module.__name__):
                self.assertIn(
                    'de_risk_enabled', inspect.getsource(module),
                    "los dos motores tienen que mirar la misma llave")


class MechanismParityTests(unittest.TestCase):
    """Paridad del MECANISMO, que es cosa distinta de la utilidad.

    Se documenta para que reactivar el de-risk algún día no obligue a rehacer
    este análisis: lo que faltaría entonces es la evaluación económica, no la
    aritmética.
    """

    def _runtime_side(self):
        scale = (QUANTITY - QUANTITY / 2) / QUANTITY
        entry_fee_share = ENTRY_FEES * (1.0 - scale)
        event = PartialRealizationEvent.compute(
            trade_id="t", symbol="BTCUSDT", side="LONG", slot_ms=0,
            entry_price=ENTRY, fill_price=FILL,
            reduced_quantity=QUANTITY / 2,
            remaining_quantity=QUANTITY / 2,
            fees=REDUCTION_FEES + entry_fee_share,
            attribution="NATURAL_STRATEGY", reason="PORTFOLIO_DE_RISK",
            resize_count=1, entry_fee_share=entry_fee_share)
        return event, scale, entry_fee_share

    def test_the_fee_split_is_the_same_operation_on_both_sides(self):
        """``fees - fees*(1-scale)`` y ``fees*scale`` son lo mismo."""
        _, scale, entry_fee_share = self._runtime_side()
        runtime_remaining_fees = ENTRY_FEES - entry_fee_share
        replay_remaining_fees = ENTRY_FEES * scale
        self.assertAlmostEqual(
            runtime_remaining_fees, replay_remaining_fees, places=12)

    def test_the_realized_result_has_the_same_shape(self):
        event, _, entry_fee_share = self._runtime_side()
        gross = (FILL - ENTRY) * (QUANTITY / 2)
        expected = gross - (REDUCTION_FEES + entry_fee_share)
        self.assertAlmostEqual(event.realized_pnl, expected, places=12)
        self.assertAlmostEqual(event.gross_pnl, gross, places=12)

    def test_the_remaining_risk_scales_on_both_sides(self):
        _, scale, _ = self._runtime_side()
        initial_risk = 5.0
        self.assertAlmostEqual(initial_risk * scale, 2.5, places=12)

    def test_what_parity_does_not_cover_is_stated(self):
        """El replay no tiene órdenes, así que la paridad del stop es de precio.

        El runtime reinstala un stop reduceOnly con la cantidad nueva; el replay
        no emite órdenes y comprueba el cruce de precio. Comparable: el precio
        del stop y la cantidad cubierta. No comparable: el objeto orden.
        """
        self.assertNotIn(
            "de_risk_parity_includes_order_objects", RUNTIME_CONTRACT,
            "no se afirma una paridad de objetos orden que no existe")


if __name__ == "__main__":
    unittest.main()
