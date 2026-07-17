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
        # hueco REAL sostenido en BTC (varios settlements omitidos > guarda de
        # staleness): el segmento común se parte y un bloque se pierde para
        # todo el universo. El carry-forward tolera jitter, no huecos reales.
        mid = len(btc) // 2
        del btc[mid:mid + 4]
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

    def test_disjoint_symbol_coverage_yields_zero_common_blocks(self):
        # Cobertura temporalmente disjunta: BTC solo en la primera mitad, ETH
        # solo en la segunda. La intersección por símbolo es vacía y ningún
        # préstamo entre símbolos puede completar un bloque común (G6E-M01),
        # independientemente de la ventana de carry-forward.
        half = T0 + 6 * protocol.BLOCK_MS
        records = (self.btc(half) +
                   [mark(t, symbol="ETHUSDT") for t in range(half, self.END12, H8)])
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

    def test_single_symbol_real_gap_invalidates_block_for_whole_universe(self):
        # Un hueco REAL sostenido (varios settlements omitidos, > guarda de
        # staleness) rompe el bloque común; el jitter de ms de un solo
        # settlement NO (test específico en JitterCausalCoverageTests).
        eth = self.eth(self.END12)
        mid = len(eth) // 2
        del eth[mid:mid + 4]  # ~32h sin cobertura ETH > 1.5 periodos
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


class JitterCausalCoverageTests(unittest.TestCase):
    """Corrección G6R-M01: carry-forward causal D-35 robusto al jitter de ms."""

    def _blocks(self, records):
        return project_evaluable_blocks(
            records, start_ms=T0, end_ms=T0 + 12 * protocol.BLOCK_MS,
            interval_ms=H8).evaluable_blocks

    def test_1_ms_offset_covers_next_slot_not_before(self):
        # event_time +1ms, available_time igual (delay 0): cubre desde su
        # disponibilidad hacia adelante, nunca el slot anterior.
        m = mark(T0 + 1)  # avail = event = T0+1
        self.assertFalse(usable_at(m, T0))          # anterior a la disponibilidad
        self.assertTrue(usable_at(m, T0 + 1))
        self.assertTrue(usable_at(m, T0 + H8))      # +1ms no rompe el siguiente slot

    def test_varied_ms_offsets_do_not_zero_coverage(self):
        # Rejilla densa con offsets de ms (como el venue real): 12 bloques.
        recs = []
        for i in range(12 * protocol.BLOCK_MS // H8):
            off = (i % 5) - 2  # -2..+2 ms
            for sym in protocol.UNIVERSE:
                recs.append(mark(T0 + i * H8 + off, symbol=sym))
        self.assertEqual(self._blocks(recs), 12)

    def test_future_mark_never_covers_earlier_slot(self):
        m = mark(T0 + H8, symbol="BTCUSDT")
        self.assertFalse(usable_at(m, T0))
        self.assertFalse(usable_at(m, T0 + H8 - 1))
        self.assertTrue(usable_at(m, T0 + H8))

    def test_available_after_decision_rejects_mark(self):
        m = mark(T0, available_delta=1)  # avail = T0+1 > T0
        self.assertFalse(usable_at(m, T0))
        self.assertTrue(usable_at(m, T0 + 1))

    def test_causal_carry_forward_until_next_valid_mark(self):
        # Un mark arrastra su cobertura hacia adelante dentro de la guarda.
        m = mark(T0, symbol="BTCUSDT")
        self.assertTrue(usable_at(m, T0))
        self.assertTrue(usable_at(m, T0 + H8))          # ~1 periodo
        self.assertFalse(usable_at(m, T0 + 2 * H8))     # > 1.5 periodos: stale

    def test_stale_mark_beyond_guard_not_reused(self):
        from g6eval.evaluability import MARK_STALENESS_GUARD_MS
        m = mark(T0, symbol="BTCUSDT")
        self.assertTrue(usable_at(m, T0 + MARK_STALENESS_GUARD_MS))
        self.assertFalse(usable_at(m, T0 + MARK_STALENESS_GUARD_MS + 1))

    def test_lf_crlf_and_order_invariant(self):
        recs = [mark(T0 + i * H8 + ((i % 3) - 1), symbol=sym)
                for i in range(12 * protocol.BLOCK_MS // H8)
                for sym in protocol.UNIVERSE]
        self.assertEqual(self._blocks(recs), self._blocks(list(reversed(recs))))

    def test_incident_reproduction_old_zero_new_fifteen(self):
        # Reproducción OFFLINE del incidente sobre los marks reales congelados
        # (metadata de funding G3, byte-hash pinado; sin economía, sin reserva,
        # sin abrir test). Semántica exact-grid antigua -> 0; D-35 corregida ->
        # 15 bloques comunes.
        import json
        from pathlib import Path
        from g5eval.v2_1 import protocol as v21
        from g5eval.v2_1.canonical import sha256_file
        V0, V1 = 1704758400000, 1744502400000
        root = Path(__file__).resolve().parents[1]
        per_symbol_events = {}
        recs = []
        for sym in protocol.UNIVERSE:
            name = f"funding_settlement.{sym}"
            rel = f"data/normalized/binance_usdm/funding_settlement/{sym}/{sym}.na.funding_settlement.jsonl"
            self.assertEqual(sha256_file(root / rel),
                             v21.G3_EXPECTED_ARTIFACTS[name][2])
            events = []
            digest = v21.G3_EXPECTED_ARTIFACTS[name][2]
            for line in (root / rel).read_text("ascii").splitlines():
                r = json.loads(line)
                if r.get("mark_price") is None or not (V0 <= r["event_time"] < V1):
                    continue
                events.append(r["event_time"])
                recs.append(MarkCoverageRecord(
                    sym, r["event_time"], r["available_time"],
                    protocol.ALLOWED_MARK_ORIGIN, f"g3:{rel}", digest))
            per_symbol_events[sym] = sorted(events)
        # Semántica antigua (half-open exact-grid [event, event+8h)): 0 comunes
        import bisect

        def old_common_blocks():
            times = range(V0, V1, H8)
            cov = []
            for t in times:
                ok = True
                for sym in protocol.UNIVERSE:
                    ev = per_symbol_events[sym]
                    # mark cuyo event_time+8h cubre t de forma half-open exacta
                    j = bisect.bisect_right(ev, t) - 1
                    ok = ok and j >= 0 and ev[j] <= t < ev[j] + H8
                cov.append(ok)
            blocks = run = 0
            for c in cov:
                run = run + 1 if c else 0
                if run == 90:
                    blocks += 1; run = 0
            return blocks

        self.assertEqual(old_common_blocks(), 0)
        report = project_evaluable_blocks(recs, start_ms=V0, end_ms=V1,
                                          interval_ms=H8)
        self.assertEqual(report.evaluable_blocks, 15)
        self.assertEqual(report.covered_intervals, 1379)
        self.assertEqual(report.verdict, "EVALUABILITY_SATISFIED")


class MarkCausalityTests(unittest.TestCase):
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
