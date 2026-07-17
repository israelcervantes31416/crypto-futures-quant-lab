"""Fase A sintética: umbral de 12 bloques, gaps, marks tardíos y proxies."""
from __future__ import annotations

import unittest

from g5eval.errors import ProtocolViolation
from g6eval import protocol
from g6eval.evaluability import (MarkCoverageRecord, project_evaluable_blocks,
                                 usable_at, validate_record)

T0 = 1_600_000_000_000
H8 = 8 * 3_600_000
DIGEST = "ab" * 32


def mark(event_time: int, *, origin: str = protocol.ALLOWED_MARK_ORIGIN,
         available_delta: int = 0, provenance: str = "g3run-synthetic",
         digest: str = DIGEST) -> MarkCoverageRecord:
    return MarkCoverageRecord(
        symbol="BTCUSDT", event_time=event_time,
        available_time=event_time + available_delta, origin=origin,
        provenance_source=provenance, provenance_sha256=digest)


def continuous_marks(start: int, end: int) -> list[MarkCoverageRecord]:
    return [mark(t) for t in range(start, end, H8)]


class EvaluabilityThresholdTests(unittest.TestCase):
    def test_eleven_blocks_is_non_evaluable(self):
        end = T0 + 11 * protocol.BLOCK_MS
        report = project_evaluable_blocks(
            continuous_marks(T0, end), start_ms=T0, end_ms=end, interval_ms=H8)
        self.assertEqual(report.evaluable_blocks, 11)
        self.assertEqual(report.verdict, "NON_EVALUABLE")
        self.assertFalse(report.satisfied)

    def test_twelve_blocks_satisfies_evaluability(self):
        end = T0 + 12 * protocol.BLOCK_MS
        report = project_evaluable_blocks(
            continuous_marks(T0, end), start_ms=T0, end_ms=end, interval_ms=H8)
        self.assertEqual(report.evaluable_blocks, 12)
        self.assertTrue(report.satisfied)

    def test_gap_cannot_bridge_blocks(self):
        end = T0 + 12 * protocol.BLOCK_MS
        marks = continuous_marks(T0, end)
        # elimina una única observación a mitad del período: el segmento se
        # parte y un bloque completo se pierde.
        del marks[len(marks) // 2]
        report = project_evaluable_blocks(
            marks, start_ms=T0, end_ms=end, interval_ms=H8)
        self.assertLess(report.evaluable_blocks, 12)
        self.assertEqual(report.verdict, "NON_EVALUABLE")

    def test_below_threshold_blocks_economic_phases(self):
        from g6eval.classification import classify_g6
        end = T0 + 2 * protocol.BLOCK_MS
        report = project_evaluable_blocks(
            continuous_marks(T0, end), start_ms=T0, end_ms=end, interval_ms=H8)
        outcome = classify_g6(report)
        self.assertEqual(outcome.classification, "NON_EVALUABLE")
        self.assertFalse(outcome.test_opening_permitted)
        self.assertTrue(outcome.g7_blocked)


class MarkCausalityTests(unittest.TestCase):
    def test_late_mark_cannot_cover_retroactively(self):
        # retraso parcial: solo cubre desde available_time hacia adelante
        late = mark(T0, available_delta=H8 // 2)
        self.assertFalse(usable_at(late, T0))
        self.assertFalse(usable_at(late, T0 + H8 // 2 - 1))
        self.assertTrue(usable_at(late, T0 + H8 // 2))
        # retraso de un settlement completo: la ventana half-open queda vacía
        # y el mark es inutilizable en todo momento (elección restrictiva)
        very_late = mark(T0, available_delta=H8)
        for t in (T0, T0 + H8 - 1, T0 + H8, T0 + 2 * H8):
            self.assertFalse(usable_at(very_late, t))

    def test_acausal_record_rejected(self):
        with self.assertRaises(ProtocolViolation):
            validate_record(mark(T0, available_delta=-1))

    def test_proxy_and_backfill_rejected(self):
        for origin in ("mark_last_proxy", "last_price", "synthetic_backfill",
                       "favorable_reconstruction", "proxy"):
            with self.assertRaises(ProtocolViolation):
                validate_record(mark(T0, origin=origin))

    def test_missing_provenance_rejected(self):
        with self.assertRaises(ProtocolViolation):
            validate_record(mark(T0, provenance=""))
        with self.assertRaises(ProtocolViolation):
            validate_record(mark(T0, digest="not-a-hash"))


if __name__ == "__main__":
    unittest.main()
