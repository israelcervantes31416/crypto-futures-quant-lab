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


def mark(event_time: int, *, symbol: str = "BTCUSDT",
         origin: str = protocol.ALLOWED_MARK_ORIGIN,
         available_delta: int = 0, provenance: str = "g3run-synthetic",
         digest: str = DIGEST) -> MarkCoverageRecord:
    return MarkCoverageRecord(
        symbol=symbol, event_time=event_time,
        available_time=event_time + available_delta, origin=origin,
        provenance_source=provenance, provenance_sha256=digest)


def continuous_marks(start: int, end: int,
                     symbols: tuple[str, ...] = protocol.UNIVERSE
                     ) -> list[MarkCoverageRecord]:
    """Cobertura completa para TODOS los símbolos del universo congelado."""
    return [mark(t, symbol=symbol)
            for symbol in symbols for t in range(start, end, H8)]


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
        btc = [mark(t, symbol="BTCUSDT") for t in range(T0, end, H8)]
        eth = [mark(t, symbol="ETHUSDT") for t in range(T0, end, H8)]
        # elimina una única observación BTC a mitad del período: el segmento
        # común se parte y un bloque completo se pierde para todo el universo.
        del btc[len(btc) // 2]
        report = project_evaluable_blocks(
            btc + eth, start_ms=T0, end_ms=end, interval_ms=H8)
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


class CrossSymbolIntersectionTests(unittest.TestCase):
    """Sondas adversariales G6E-M01: intersección estricta por símbolo."""

    END12 = T0 + 12 * protocol.BLOCK_MS

    def btc(self, end: int) -> list[MarkCoverageRecord]:
        return [mark(t, symbol="BTCUSDT") for t in range(T0, end, H8)]

    def eth(self, end: int) -> list[MarkCoverageRecord]:
        return [mark(t, symbol="ETHUSDT") for t in range(T0, end, H8)]

    def project(self, records):
        return project_evaluable_blocks(
            records, start_ms=T0, end_ms=self.END12, interval_ms=H8)

    def test_btc_full_eth_absent_is_non_evaluable(self):
        report = self.project(self.btc(self.END12))
        self.assertEqual(report.evaluable_blocks, 0)
        self.assertEqual(report.verdict, "NON_EVALUABLE")

    def test_alternating_coverage_yields_zero_common_blocks(self):
        records = [mark(T0 + i * H8,
                        symbol="BTCUSDT" if i % 2 == 0 else "ETHUSDT")
                   for i in range(12 * protocol.BLOCK_MS // H8)]
        report = self.project(records)
        self.assertEqual(report.evaluable_blocks, 0)
        self.assertEqual(report.verdict, "NON_EVALUABLE")

    def test_btc_twelve_eth_eleven_gives_exactly_eleven(self):
        eth_end = T0 + 11 * protocol.BLOCK_MS
        report = self.project(self.btc(self.END12) + self.eth(eth_end))
        self.assertEqual(report.evaluable_blocks, 11)
        self.assertEqual(report.verdict, "NON_EVALUABLE")

    def test_both_symbols_twelve_blocks_satisfied(self):
        report = self.project(self.btc(self.END12) + self.eth(self.END12))
        self.assertEqual(report.evaluable_blocks, 12)
        self.assertEqual(report.verdict, "EVALUABILITY_SATISFIED")

    def test_single_symbol_gap_invalidates_block_for_whole_universe(self):
        eth = self.eth(self.END12)
        del eth[len(eth) // 2]
        report = self.project(self.btc(self.END12) + eth)
        self.assertLess(report.evaluable_blocks, 12)
        self.assertEqual(report.verdict, "NON_EVALUABLE")

    def test_input_order_does_not_change_result(self):
        records = self.btc(self.END12) + self.eth(self.END12)
        forward = self.project(records)
        backward = self.project(list(reversed(records)))
        self.assertEqual(forward, backward)

    def test_undeclared_symbol_cannot_substitute_frozen_symbol(self):
        sol = [mark(t, symbol="SOLUSDT") for t in range(T0, self.END12, H8)]
        report = self.project(self.btc(self.END12) + sol)
        self.assertEqual(report.evaluable_blocks, 0)
        self.assertEqual(report.verdict, "NON_EVALUABLE")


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
