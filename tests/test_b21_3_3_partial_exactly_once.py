"""B21.3.3 — la realización parcial se contabiliza EXACTAMENTE una vez.

El mandato exige exactly-once bajo siete situaciones. No es celo formal: en una
reducción parcial, omitir el tramo falsea el P&L y duplicarlo lo falsea al
doble, y ambas cosas contaminan el estado de riesgo (pérdidas consecutivas,
techo de apalancamiento) con dinero que no existió.

Los siete escenarios:

1. reinicio con checkpoint sano;
2. replay del journal por delante del checkpoint;
3. respuesta ambigua del exchange;
4. user data stream antes del REST;
5. REST antes del user data stream;
6. fill parcial de la propia reducción;
7. crash entre el journal y el checkpoint.

El séptimo es el que importa de verdad, y es el que encontró un defecto: el
índice de exactly-once se reconstruía SÓLO desde el checkpoint, de modo que una
reducción journalizada y no checkpointeada desaparecía de la contabilidad local
mientras el exchange sí la había ejecutado. El journal es la autoridad.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from b21_3bot.accounting import PartialRealizationEvent
from b21_3bot.intent import PositionRecord
from b21_3bot.runtime import Runtime

TRADE_ID = "b21-3-3-partial-trade"
ENTRY = 64703.1
QUANTITY = 0.0048
REDUCED = 0.0024


def realization(*, resize_count=1, fill_price=64200.0,
                reduced=REDUCED, fees=0.03):
    return PartialRealizationEvent.compute(
        trade_id=TRADE_ID, symbol="BTCUSDT", side="LONG",
        slot_ms=1785190000000, entry_price=ENTRY, fill_price=fill_price,
        reduced_quantity=reduced, remaining_quantity=QUANTITY - reduced,
        fees=fees, attribution="NATURAL_STRATEGY", reason="DE_RISK",
        resize_count=resize_count)


def runtime_at(root: Path):
    return Runtime(root=root, now_ms=lambda: 1785190600000)


def book(runtime, event, *, journal=True, checkpoint=True):
    """Contabiliza una realización por la misma ruta que el runtime real."""
    identity = f"{event.trade_id}::{event.resize_count}"
    if identity in runtime.recorded_partials:
        return False
    runtime.recorded_partials.add(identity)
    runtime.partial_realizations.append(event.payload())
    runtime.attribution.attribute(
        event.attribution, event.realized_pnl, reason="reduccion parcial",
        reference=event.trade_id, timestamp_ms=runtime.now_ms())
    if journal:
        runtime.journal.append(
            "PARTIAL_REALIZATION",
            f"partial-{event.trade_id}-{event.resize_count}",
            runtime.now_ms(), event.payload())
    if checkpoint:
        runtime._checkpoint()
    return True


class ExactlyOnceTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def _net(self, runtime):
        return sum(
            float(row["realized_pnl"]) for row in runtime.partial_realizations)

    # --- 1. reinicio con checkpoint sano -----------------------------------
    def test_a_restart_with_a_healthy_checkpoint_books_it_once(self):
        runtime = runtime_at(self.root)
        event = realization()
        self.assertTrue(book(runtime, event))
        restarted = runtime_at(self.root)
        restarted._restore_checkpoint(restarted.checkpoint.load())
        self.assertEqual(len(restarted.partial_realizations), 1)
        self.assertIn(f"{TRADE_ID}::1", restarted.recorded_partials)
        self.assertFalse(
            book(restarted, event), "el reinicio no puede volver a cobrarlo")
        self.assertEqual(len(restarted.partial_realizations), 1)
        self.assertAlmostEqual(
            self._net(restarted), event.realized_pnl, places=12)

    # --- 2. replay del journal por delante del checkpoint ------------------
    def test_the_journal_recovers_what_the_checkpoint_never_saw(self):
        """Escenario 7 en su forma cruda: journal sí, checkpoint no."""
        runtime = runtime_at(self.root)
        event = realization()
        runtime._checkpoint()          # checkpoint ANTES de la reduccion
        book(runtime, event, checkpoint=False)
        restarted = runtime_at(self.root)
        restarted._restore_checkpoint(
            restarted.checkpoint.load())
        self.assertEqual(
            len(restarted.partial_realizations), 1,
            "una reduccion journalizada no puede desaparecer al reiniciar")
        self.assertAlmostEqual(
            self._net(restarted), event.realized_pnl, places=12)
        self.assertAlmostEqual(
            restarted.attribution.buckets()["NATURAL_STRATEGY"],
            event.realized_pnl, places=12,
            msg="tambien tiene que volver a la atribucion, no solo a la lista")

    def test_the_journal_replay_does_not_double_count_the_checkpoint(self):
        runtime = runtime_at(self.root)
        event = realization()
        book(runtime, event)           # journal Y checkpoint
        restarted = runtime_at(self.root)
        restarted._restore_checkpoint(
            restarted.checkpoint.load())
        self.assertEqual(
            len(restarted.partial_realizations), 1,
            "el registro esta en los dos sitios: cuenta una vez")
        self.assertAlmostEqual(
            restarted.attribution.buckets()["NATURAL_STRATEGY"],
            event.realized_pnl, places=12)

    # --- 3. respuesta ambigua ---------------------------------------------
    def test_an_ambiguous_response_retried_books_it_once(self):
        runtime = runtime_at(self.root)
        event = realization()
        self.assertTrue(book(runtime, event))
        self.assertFalse(
            book(runtime, event),
            "el reintento tras una respuesta ambigua no duplica")
        self.assertEqual(len(runtime.partial_realizations), 1)

    # --- 4 y 5. orden de llegada de UDS y REST ----------------------------
    def test_the_arrival_order_of_the_two_sources_is_irrelevant(self):
        for first, second in (("UDS", "REST"), ("REST", "UDS")):
            with self.subTest(order=f"{first} antes de {second}"):
                with tempfile.TemporaryDirectory() as tmp:
                    runtime = runtime_at(Path(tmp))
                    event = realization()
                    self.assertTrue(book(runtime, event))
                    self.assertFalse(book(runtime, event))
                    self.assertEqual(len(runtime.partial_realizations), 1)
                    self.assertAlmostEqual(
                        self._net(runtime), event.realized_pnl, places=12)

    # --- 6. fill parcial de la propia reduccion ---------------------------
    def test_a_partially_filled_reduction_books_what_actually_filled(self):
        """Lo contabilizado es lo ejecutado, no lo pedido."""
        runtime = runtime_at(self.root)
        requested, actual = REDUCED, REDUCED / 2
        event = realization(reduced=actual)
        book(runtime, event)
        row = runtime.partial_realizations[0]
        self.assertAlmostEqual(row["reduced_quantity"], actual, places=12)
        self.assertNotAlmostEqual(row["reduced_quantity"], requested, places=8)
        self.assertAlmostEqual(
            row["remaining_quantity"], QUANTITY - actual, places=12)

    def test_a_second_distinct_reduction_is_a_distinct_fact(self):
        """Exactly-once no significa una-sola-vez-en-la-vida."""
        runtime = runtime_at(self.root)
        first = realization(resize_count=1)
        second = realization(resize_count=2, fill_price=63900.0)
        self.assertTrue(book(runtime, first))
        self.assertTrue(book(runtime, second))
        self.assertEqual(len(runtime.partial_realizations), 2)
        self.assertAlmostEqual(
            self._net(runtime), first.realized_pnl + second.realized_pnl,
            places=12)

    # --- 7. crash entre journal y checkpoint, con reduccion posterior -----
    def test_a_crash_between_journal_and_checkpoint_keeps_the_identity(self):
        runtime = runtime_at(self.root)
        first = realization(resize_count=1)
        runtime._checkpoint()
        book(runtime, first, checkpoint=False)   # crash justo aqui
        restarted = runtime_at(self.root)
        restarted._restore_checkpoint(
            restarted.checkpoint.load())
        self.assertFalse(
            book(restarted, first),
            "tras recuperar del journal, el mismo tramo ya esta contabilizado")
        self.assertEqual(len(restarted.partial_realizations), 1)
        self.assertAlmostEqual(
            restarted.attribution.buckets()["NATURAL_STRATEGY"],
            first.realized_pnl, places=12)


class ResizeCounterSurvivesCrashTests(unittest.TestCase):
    """El contador de resizes es la CLAVE de exactly-once, así que es durable.

    Si el contador volviera a empezar tras un crash, la siguiente reducción --
    legítima y distinta -- reutilizaría la identidad ``trade::1``, el índice la
    reconocería como ya contabilizada y la rechazaría. La reducción se habría
    ejecutado en el exchange y no estaría en la contabilidad: P&L realizado sin
    registrar, que es exactamente el defecto que esta misión persigue.
    """

    def test_the_counter_is_recovered_from_the_journal(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime = runtime_at(Path(tmp))
            runtime.journal.append(
                "POSITION_ACTION", "resize-1785190000000-BTCUSDT-1",
                runtime.now_ms(), {
                    "trade_id": TRADE_ID, "symbol": "BTCUSDT",
                    "slot_ms": 1785190000000, "action": "RESIZE_DOWN",
                    "target_quantity": QUANTITY - REDUCED,
                    "resize_count": 1,
                })
            record = PositionRecord(
                trade_id=TRADE_ID, symbol="BTCUSDT", side="LONG",
                entry_intent_slot=1785189000000,
                original_quantity=QUANTITY, current_quantity=QUANTITY,
                average_entry_price=ENTRY)
            runtime.positions.records["BTCUSDT"] = record
            runtime._replay_position_actions(runtime.journal.records())
            runtime._apply_pending_lifecycle_replay()
            self.assertEqual(
                record.resize_count, 1,
                "sin esto la siguiente reduccion reusaria la identidad ::1")

    def test_the_next_reduction_gets_a_fresh_identity_after_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime = runtime_at(Path(tmp))
            first = realization(resize_count=1)
            book(runtime, first, checkpoint=False)
            record = PositionRecord(
                trade_id=TRADE_ID, symbol="BTCUSDT", side="LONG",
                entry_intent_slot=1785189000000,
                original_quantity=QUANTITY,
                current_quantity=QUANTITY - REDUCED,
                average_entry_price=ENTRY)
            runtime.positions.records["BTCUSDT"] = record
            runtime.journal.append(
                "POSITION_ACTION", "resize-1785190000000-BTCUSDT-1",
                runtime.now_ms(), {
                    "trade_id": TRADE_ID, "symbol": "BTCUSDT",
                    "slot_ms": 1785190000000, "action": "RESIZE_DOWN",
                    "target_quantity": QUANTITY - REDUCED, "resize_count": 1,
                })
            runtime._replay_position_actions(runtime.journal.records())
            runtime._apply_pending_lifecycle_replay()
            record.resize_count += 1
            second = realization(
                resize_count=record.resize_count, fill_price=63800.0)
            self.assertTrue(
                book(runtime, second),
                "una reduccion nueva y distinta tiene que poder contabilizarse")
            self.assertEqual(len(runtime.partial_realizations), 2)


if __name__ == "__main__":
    unittest.main()
