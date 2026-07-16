"""G5: particiones 60/20/20, barrera FAILED_CLOSED, access log y loader."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import g5_fixtures as fx

from g5eval import protocol
from g5eval.dataio import G3DataReader
from g5eval.errors import DataIntegrityError, PartitionLocked
from g5eval.partitions import (AccessLog, PartitionGuard, first_midnight_at_or_after,
                               materialize_partitions, timestamp_sequence_hash)

DAY = fx.DAY_MS


class MaterializationTests(unittest.TestCase):
    def test_boundaries_at_first_midnight_not_before_percentile(self):
        coverage_start = fx.T0
        cutoff = fx.T0 + 1000 * DAY + 16 * fx.HOUR_MS
        parts = materialize_partitions(coverage_start, cutoff)
        self.assertEqual(parts["warmup"].start_ms, coverage_start)
        self.assertEqual(parts["warmup"].end_ms, coverage_start + 90 * DAY)
        span = cutoff - parts["warmup"].end_ms
        dev_target = parts["warmup"].end_ms + int(span * Decimal("0.60"))
        self.assertEqual(parts["development"].end_ms,
                         first_midnight_at_or_after(dev_target))
        self.assertEqual(parts["development"].end_ms % DAY, 0)
        self.assertEqual(parts["validation"].end_ms % DAY, 0)
        self.assertEqual(parts["test"].end_ms, cutoff + 1)
        self.assertLess(parts["development"].end_ms, parts["validation"].end_ms)

    def test_short_coverage_fails_closed(self):
        with self.assertRaises(DataIntegrityError):
            materialize_partitions(fx.T0, fx.T0 + 89 * DAY)

    def test_misaligned_coverage_fails_closed(self):
        with self.assertRaises(DataIntegrityError):
            materialize_partitions(fx.T0 + 1, fx.T0 + 1000 * DAY)

    def test_timestamp_hash_uses_only_timestamps_and_ids(self):
        h1 = timestamp_sequence_hash((1, 2), ("a", "b"))
        h2 = timestamp_sequence_hash((1, 2), ("a", "b"))
        h3 = timestamp_sequence_hash((1, 3), ("a", "b"))
        self.assertEqual(h1, h2)
        self.assertNotEqual(h1, h3)


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.log = AccessLog(Path(self.temp.name) / "access.jsonl")
        self.parts = materialize_partitions(fx.T0, fx.T0 + 1000 * DAY)
        self.guard = PartitionGuard(self.parts, self.log, trial_id="fx-trial")

    def tearDown(self):
        self.temp.cleanup()

    def test_development_access_granted_and_logged(self):
        part = self.guard.authorize(partition="development", dataset="bars.4h",
                                    symbol="BTCUSDT", fields=("timestamps",),
                                    purpose="test")
        self.assertEqual(part.name, "development")
        self.assertEqual(self.log.verify(), 1)

    def test_locked_partition_fails_closed_and_is_logged(self):
        for name in ("validation", "test"):
            with self.assertRaises(PartitionLocked):
                self.guard.authorize(partition=name, dataset="bars.4h",
                                     symbol="BTCUSDT", fields=("ohlcv",),
                                     purpose="attempt")
        records = [json.loads(line) for line in
                   self.log.path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([r["result"] for r in records],
                         ["DENIED_FAILED_CLOSED", "DENIED_FAILED_CLOSED"])

    def test_event_outside_allowed_partitions_fails(self):
        inside_test = self.parts["test"].start_ms + DAY
        with self.assertRaises(PartitionLocked):
            self.guard.assert_within_allowed(inside_test)
        self.guard.assert_within_allowed(self.parts["development"].start_ms + DAY)

    def test_access_log_chain_detects_tampering(self):
        self.guard.authorize(partition="development", dataset="bars.4h",
                             symbol="BTCUSDT", fields=("timestamps",), purpose="x")
        self.guard.authorize(partition="warmup", dataset="bars.4h",
                             symbol="ETHUSDT", fields=("timestamps",), purpose="y")
        self.assertEqual(self.log.verify(), 2)
        raw = self.log.path.read_text(encoding="utf-8").replace("BTCUSDT", "XXXUSDT")
        self.log.path.write_text(raw, encoding="utf-8")
        with self.assertRaises(DataIntegrityError):
            self.log.verify()


class LoaderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.data_root = Path(self.temp.name)
        self.cutoff = fx.T0 + 200 * DAY
        self.records = [fx.bar_record("BTCUSDT", i, "100") for i in range(1200)]
        fx.write_artifact(self.data_root, venue="binance_usdm", dataset="bars",
                          symbol="BTCUSDT", leaf="4h", records=self.records)
        self.parts = materialize_partitions(fx.T0, self.cutoff)
        self.log = AccessLog(self.data_root / "access.jsonl")
        self.guard = PartitionGuard(self.parts, self.log)

    def tearDown(self):
        self.temp.cleanup()

    def _reader(self) -> G3DataReader:
        return G3DataReader(self.data_root, cutoff_ms=self.cutoff)

    def test_loader_returns_only_allowed_partitions(self):
        bars = self._reader().load_bars(self.guard, "BTCUSDT", "4h", purpose="t")
        dev_end = self.parts["development"].end_ms
        self.assertTrue(all(bar.event_time < dev_end for bar in bars))
        self.assertGreater(len(bars), 0)

    def test_bar_beyond_cutoff_fails_closed(self):
        records = self.records + [fx.bar_record("BTCUSDT", 1300, "100")]
        root = Path(self.temp.name) / "beyond"
        fx.write_artifact(root, venue="binance_usdm", dataset="bars",
                          symbol="BTCUSDT", leaf="4h", records=records)
        reader = G3DataReader(root, cutoff_ms=fx.T0 + 200 * DAY)
        with self.assertRaises(DataIntegrityError):
            reader.load_bars(self.guard, "BTCUSDT", "4h", purpose="t")

    def test_gap_is_never_filled(self):
        records = [r for r in self.records if r["interval_start"] != fx.T0 + 500 * fx.BAR_MS]
        root = Path(self.temp.name) / "gap"
        fx.write_artifact(root, venue="binance_usdm", dataset="bars",
                          symbol="BTCUSDT", leaf="4h", records=records)
        reader = G3DataReader(root, cutoff_ms=self.cutoff)
        with self.assertRaises(DataIntegrityError):
            reader.load_bars(self.guard, "BTCUSDT", "4h", purpose="t")

    def test_corrupted_artifact_fails_closed(self):
        path = (self.data_root / "normalized/binance_usdm/bars/BTCUSDT"
                / "BTCUSDT.4h.bars.jsonl")
        text = path.read_text(encoding="ascii").replace('"100"', '"999"', 1)
        path.write_text(text, encoding="ascii")
        with self.assertRaises(DataIntegrityError):
            self._reader().load_bars(self.guard, "BTCUSDT", "4h", purpose="t")

    def test_okx_venue_is_rejected_as_economic_input(self):
        records = [fx.bar_record("BTCUSDT", i, "100", venue="okx_swap")
                   for i in range(600)]
        root = Path(self.temp.name) / "okx"
        fx.write_artifact(root, venue="binance_usdm", dataset="bars",
                          symbol="BTCUSDT", leaf="4h", records=records)
        reader = G3DataReader(root, cutoff_ms=self.cutoff)
        with self.assertRaises(DataIntegrityError):
            reader.load_bars(self.guard, "BTCUSDT", "4h", purpose="t")

    def test_pinned_identity_mismatch_fails(self):
        reader = G3DataReader(self.data_root, cutoff_ms=self.cutoff,
                              expected_artifacts={
                                  "bars.BTCUSDT.4h": {
                                      "normalized_logical_hash": "0" * 64,
                                      "record_count": 1200}})
        with self.assertRaises(DataIntegrityError):
            reader.load_bars(self.guard, "BTCUSDT", "4h", purpose="t")


class RealSplitManifestTests(unittest.TestCase):
    """Integración de SOLO timestamps con el dataset real cerrado de G3."""

    MANIFEST = ROOT / "docs/gates/g5/pretrial/G5_SPLIT_MANIFEST.json"

    def test_split_manifest_exists_and_recomputes_identically(self):
        if not (ROOT / "data/normalized").exists():
            self.skipTest("dataset real G3 no presente en esta maquina")
        from g5eval.splitbuild import build_and_write_split_manifest
        manifest = json.loads(self.MANIFEST.read_text(encoding="utf-8"))
        rebuilt = build_and_write_split_manifest(ROOT)
        self.assertEqual(manifest["split_manifest_hash"],
                         rebuilt["split_manifest_hash"])
        self.assertEqual(manifest["generated_from"], "timestamps_and_indices_only")

    def test_split_manifest_contains_no_prices(self):
        text = self.MANIFEST.read_text(encoding="utf-8")
        for token in ("open", "high", "low", "close", "volume"):
            self.assertNotIn(f'"{token}"', text)

    def test_locked_partitions_are_validation_and_test(self):
        manifest = json.loads(self.MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual(manifest["locked_partitions_g5"], ["validation", "test"])
        self.assertEqual(manifest["allowed_partitions_g5"], ["warmup", "development"])

    def test_human_report_matches_machine_boundaries(self):
        manifest = json.loads(self.MANIFEST.read_text(encoding="utf-8"))
        report = (ROOT / "docs/gates/g5/G5_PARTITION_LOCK_REPORT.md").read_text(
            encoding="utf-8")
        for partition in ("warmup", "development", "validation", "test"):
            item = manifest["partitions"][partition]
            self.assertIn(f"`{item['start_ms_inclusive']}`", report)
            self.assertIn(f"`{item['end_ms_exclusive']}`", report)


if __name__ == "__main__":
    unittest.main()
