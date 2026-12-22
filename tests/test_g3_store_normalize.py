"""Raw store inmutable, normalización determinista, dedup/conflicto y lineage."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))


import json
import tempfile
import unittest
from pathlib import Path

from g3data import canonical
from g3data.lineage import reconcile
from g3data.normalize import (NormalizationConflictError, VenueMixError,
                              finalize_dataset, normalize_binance_klines,
                              write_normalized)
from g3data.pathsafe import resolve_under
from g3data.rawstore import RawStore, SnapshotConflictError
import g3_fixtures as fx


def _snapshot(store: RawStore, payload: bytes, disc="d1", symbol="BTCUSDT"):
    return store.write_snapshot(
        venue="binance_usdm", dataset_type="klines_4h", symbol=symbol,
        discriminator=disc, payload=payload, payload_name="p.bin",
        source_url="https://data.binance.vision/fixture", request_params={},
        http_status=200, retrieved_at_ms=fx.T0, run_id="run-test",
        requested_start=None, requested_end=None, actual_min_time=None,
        actual_max_time=None, record_count=1, schema_version="v1",
        adapter_version="test/1")


class RawStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.store = RawStore(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_write_verify_and_idempotent_rewrite(self):
        ref = _snapshot(self.store, b"payload-1")
        count, errors = self.store.verify_all()
        self.assertEqual((count, errors), (1, []))
        ref2 = _snapshot(self.store, b"payload-1")  # reintento idempotente
        self.assertEqual(ref.snapshot_id, ref2.snapshot_id)
        self.assertEqual(self.store.verify_all()[0], 1)

    def test_no_overwrite_on_conflict(self):
        _snapshot(self.store, b"payload-1")
        # mismo discriminador, bytes distintos => snapshot NUEVO (content-addressed),
        # jamás sobrescritura del anterior
        ref2 = _snapshot(self.store, b"payload-2")
        manifests = self.store.iter_manifests()
        self.assertEqual(len(manifests), 2)
        self.assertNotEqual(manifests[0]["source_byte_hash"], manifests[1]["source_byte_hash"])

    def test_corruption_detected(self):
        ref = _snapshot(self.store, b"payload-1")
        resolve_under(self.root, ref.payload_path).write_bytes(b"payload-X")  # mismo tamaño, bytes distintos
        count, errors = self.store.verify_all()
        self.assertTrue(errors)
        self.assertIn("hash mismatch", errors[0])

    def test_idempotent_retry_rejects_corrupted_existing_payload(self):
        ref = _snapshot(self.store, b"payload-1")
        resolve_under(self.root, ref.payload_path).write_bytes(b"payload-X")
        with self.assertRaises(SnapshotConflictError):
            _snapshot(self.store, b"payload-1")

    def test_snapshot_references_use_portable_relative_paths(self):
        ref = _snapshot(self.store, b"payload-1")
        self.assertFalse(Path(ref.payload_path).is_absolute())
        self.assertNotIn("\\", ref.payload_path)

    def test_atomic_no_partial_files(self):
        _snapshot(self.store, b"payload-1")
        self.assertEqual(list(self.root.rglob("*.part")), [])


class NormalizeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_binance_klines_normalization(self):
        rows = [fx.native_kline_row(fx.T0), fx.native_kline_row(fx.T0 + 4 * 3600 * 1000)]
        recs = normalize_binance_klines("BTCUSDT", "4h", rows, "snap-1",
                                        "https://x", 120_000, fx.ING)
        self.assertEqual(len(recs), 2)
        self.assertEqual(recs[0]["event_time"], recs[0]["interval_end"])
        self.assertEqual(recs[0]["available_time"], recs[0]["interval_end"] + 120_000)

    def test_exact_duplicate_deduplicated_and_counted(self):
        a = fx.bar("BTCUSDT", fx.T0)
        result = finalize_dataset("bars", [a, dict(a)])
        self.assertEqual(len(result.records), 1)
        self.assertEqual(result.exact_duplicates_dropped, 1)

    def test_conflicting_duplicate_quarantined_and_fails(self):
        a = fx.bar("BTCUSDT", fx.T0)
        b = dict(a, close="999")  # misma clave lógica, payload distinto
        result = finalize_dataset("bars", [a, b])
        self.assertEqual(len(result.conflicts), 1)
        with self.assertRaises(NormalizationConflictError):
            write_normalized(self.root, result, "run-test")
        qfiles = list(self.root.rglob("*.conflicts.json"))
        self.assertEqual(len(qfiles), 1)

    def test_venue_mix_rejected(self):
        a = fx.bar("BTCUSDT", fx.T0)
        b = fx.bar("BTCUSDT", fx.T0 + 4 * 3600 * 1000, venue="okx_swap")
        with self.assertRaises(VenueMixError):
            finalize_dataset("bars", [a, b])

    def test_write_idempotent_same_logical_hash(self):
        result = finalize_dataset("bars", fx.bars_series("BTCUSDT", 5))
        m1 = write_normalized(self.root, result, "run-a")
        m2 = write_normalized(self.root, result, "run-b")  # reejecución
        self.assertEqual(m1["normalized_logical_hash"], m2["normalized_logical_hash"])
        self.assertEqual(m1["artifact_byte_hash"], m2["artifact_byte_hash"])

    def test_revision_requires_new_version(self):
        result = finalize_dataset("bars", fx.bars_series("BTCUSDT", 5))
        write_normalized(self.root, result, "run-a")
        revised = finalize_dataset("bars", fx.bars_series("BTCUSDT", 6))
        with self.assertRaises(FileExistsError):
            write_normalized(self.root, revised, "run-b")

    def test_idempotent_reuse_rejects_corrupted_artifact(self):
        result = finalize_dataset("bars", fx.bars_series("BTCUSDT", 5))
        manifest = write_normalized(self.root, result, "run-a")
        path = resolve_under(self.root, manifest["path"])
        path.write_text(path.read_text(encoding="ascii").replace("100", "101", 1),
                        encoding="ascii")
        with self.assertRaises((ValueError, FileExistsError)):
            write_normalized(self.root, result, "run-b")

    def test_no_synthetic_bars_for_gaps(self):
        """Un hueco en el input permanece hueco: la normalización jamás inventa filas (no ffill)."""
        series = fx.bars_series("BTCUSDT", 5)
        with_gap = [series[0], series[1], series[3], series[4]]
        result = finalize_dataset("bars", with_gap)
        self.assertEqual(len(result.records), 4)
        starts = [r["interval_start"] for r in result.records]
        self.assertNotIn(series[2]["interval_start"], starts)

    def test_prefix_stability(self):
        """Añadir datos futuros no cambia la línea canónica de registros pasados."""
        base = fx.bars_series("BTCUSDT", 5)
        extended = fx.bars_series("BTCUSDT", 8)
        r1 = finalize_dataset("bars", base).records
        r2 = finalize_dataset("bars", extended).records[:5]
        l1 = [canonical.canonical_record_line(r) for r in r1]
        l2 = [canonical.canonical_record_line(r) for r in r2]
        self.assertEqual(l1, l2)


class LineageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.store = RawStore(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def _normalized_with_snapshot(self):
        ref = _snapshot(self.store, b"payload-1")
        recs = fx.bars_series("BTCUSDT", 3, snapshot=ref.snapshot_id)
        result = finalize_dataset("bars", recs)
        manifest = write_normalized(self.root, result, "run-test")
        return ref, manifest

    def test_reconcile_ok(self):
        self._normalized_with_snapshot()
        report = reconcile(self.root, allow_fixture_sources=True)
        self.assertTrue(report["ok"], report["errors"])

    def test_normalized_without_raw_fails(self):
        recs = fx.bars_series("BTCUSDT", 3, snapshot="snap-inexistente")
        write_normalized(self.root, finalize_dataset("bars", recs), "run-test")
        report = reconcile(self.root, allow_fixture_sources=True)
        self.assertFalse(report["ok"])
        self.assertTrue(any("unknown snapshot" in e for e in report["errors"]))

    def test_artifact_tamper_detected(self):
        _, manifest = self._normalized_with_snapshot()
        path = resolve_under(self.root, manifest["path"])
        path.write_text(path.read_text(encoding="ascii").replace("100", "101"),
                        encoding="ascii")
        report = reconcile(self.root, allow_fixture_sources=True)
        self.assertFalse(report["ok"])

    def test_orphan_payload_detected(self):
        ref, _ = self._normalized_with_snapshot()
        orphan = resolve_under(self.root, ref.payload_path).parent.parent / "orphan-snap" / "data.bin"
        orphan.parent.mkdir(parents=True)
        orphan.write_bytes(b"orphan")
        report = reconcile(self.root, allow_fixture_sources=True)
        self.assertFalse(report["ok"])
        self.assertTrue(any("without manifest" in e for e in report["errors"]))

    def test_stale_partial_file_detected(self):
        self._normalized_with_snapshot()
        partial = self.root / "raw" / "stale.part"
        partial.parent.mkdir(parents=True, exist_ok=True)
        partial.write_bytes(b"partial")
        report = reconcile(self.root, allow_fixture_sources=True)
        self.assertFalse(report["ok"])
        self.assertTrue(any("stale partial" in e for e in report["errors"]))


if __name__ == "__main__":
    unittest.main()
