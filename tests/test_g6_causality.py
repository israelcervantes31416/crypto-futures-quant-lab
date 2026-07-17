"""Causalidad G6: sin lookahead y mark estrictamente causal (D-35/D-38)."""
from __future__ import annotations

import unittest

from g6eval import protocol
from g6eval.evaluability import MarkCoverageRecord, usable_at

DIGEST = "ab" * 32
T0 = 1_600_000_000_000
H8 = 8 * 3_600_000


class CausalityTests(unittest.TestCase):
    def test_no_lookahead_and_causal_mark(self):
        from g6eval.evaluability import MARK_STALENESS_GUARD_MS
        record = MarkCoverageRecord(
            symbol="ETHUSDT", event_time=T0, available_time=T0 + 90_000,
            origin=protocol.ALLOWED_MARK_ORIGIN,
            provenance_source="g3run-synthetic", provenance_sha256=DIGEST)
        # antes de estar disponible: inutilizable (no lookahead)
        self.assertFalse(usable_at(record, T0))
        self.assertFalse(usable_at(record, T0 + 89_999))
        # disponible: carry-forward causal D-35 hasta la guarda de staleness
        self.assertTrue(usable_at(record, T0 + 90_000))
        self.assertTrue(usable_at(record, T0 + H8))          # jitter no rompe
        self.assertTrue(usable_at(record, T0 + MARK_STALENESS_GUARD_MS))
        self.assertFalse(usable_at(record, T0 + MARK_STALENESS_GUARD_MS + 1))

    def test_coverage_never_extends_backwards(self):
        record = MarkCoverageRecord(
            symbol="ETHUSDT", event_time=T0 + H8, available_time=T0 + H8,
            origin=protocol.ALLOWED_MARK_ORIGIN,
            provenance_source="g3run-synthetic", provenance_sha256=DIGEST)
        self.assertFalse(usable_at(record, T0))
        self.assertFalse(usable_at(record, T0 + H8 - 1))


if __name__ == "__main__":
    unittest.main()
