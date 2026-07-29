from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from b26engine.acquisition import (
    ArchiveJob,
    B26AcquisitionError,
    _optional_float,
    build_jobs,
    load_config,
)
from b26engine.collector import (
    B26CollectorError,
    MicrostructureCollector,
    ProcessLock,
    SegmentWriter,
    public_get,
)
from b26engine.paths import (
    B26_DATA_ROOT,
    B26_DEMO_ROOT,
    B26_RESEARCH_ROOT,
    B26_SHADOW_ROOT,
)


class B26DataContractTests(unittest.TestCase):
    def test_official_empty_metric_is_preserved_as_missing(self):
        self.assertIsNone(_optional_float(""))
        self.assertIsNone(_optional_float("  "))
        self.assertEqual(_optional_float("1.25"), 1.25)

    def test_roots_are_exact_and_separate(self):
        self.assertEqual(B26_DATA_ROOT.name, "b26")
        self.assertEqual(B26_RESEARCH_ROOT.name, "b26_research")
        self.assertEqual(B26_SHADOW_ROOT.name, "b26_shadow")
        self.assertEqual(B26_DEMO_ROOT.name, "b26_demo")
        self.assertEqual(
            len(
                {
                    B26_DATA_ROOT,
                    B26_RESEARCH_ROOT,
                    B26_SHADOW_ROOT,
                    B26_DEMO_ROOT,
                }
            ),
            4,
        )

    def test_config_is_public_train_only_and_splits_are_sealed(self):
        value = load_config()
        self.assertTrue(value["public_only"])
        self.assertFalse(value["credentials_allowed"])
        self.assertEqual(value["split_scope"], "TRAIN_ONLY")
        self.assertEqual(value["sealed_splits_opened"], [])
        self.assertEqual(set(value["sealed_splits"]), {"VALIDATION", "TEST"})

    def test_archive_url_cannot_escape_allowlist(self):
        job = ArchiveJob("FUTURES_UM_METRICS", "BTCUSDT", "2020-09-01")
        self.assertTrue(job.url.startswith("https://data.binance.vision/data/"))
        with self.assertRaises(B26AcquisitionError):
            ArchiveJob("PRIVATE", "BTCUSDT", "2020-09-01").url

    def test_job_registry_is_unique(self):
        jobs = build_jobs()
        self.assertEqual(len(jobs), len({job.key for job in jobs}))


class B26CollectorTests(unittest.TestCase):
    def test_restart_in_same_bucket_never_overwrites_a_closed_segment(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            receive = 1_800_000_000_000_000_000
            row = {"receive_time_ns": receive, "value": 1}
            first = SegmentWriter(root, segment_seconds=3600)
            first.append(row)
            one = first.close()
            second = SegmentWriter(root, segment_seconds=3600)
            second.append({**row, "value": 2})
            two = second.close()
            self.assertNotEqual(one["path"], two["path"])
            self.assertTrue((root / one["path"]).is_file())
            self.assertTrue((root / two["path"]).is_file())
            self.assertEqual(len(list((root / "segments").glob("*.partial"))), 0)
            self.assertEqual(
                len((root / "manifest.jsonl").read_text().splitlines()), 2
            )

    def test_stream_surface_is_public_market_data_only(self):
        with tempfile.TemporaryDirectory() as directory:
            collector = MicrostructureCollector(
                root=Path(directory), symbols=("btcusdt",)
            )
            url = collector.stream_url()
            self.assertTrue(url.startswith("wss://fstream.binance.com/stream?"))
            for name in ("aggTrade", "bookTicker", "depth20", "forceOrder", "markPrice"):
                self.assertIn(name, url)
            forbidden = ("order", "listenKey", "apiKey", "signature")
            self.assertFalse(any(value in url for value in forbidden))

    def test_non_allowlisted_rest_path_is_rejected_before_network(self):
        with self.assertRaises(Exception):
            public_get("/fapi/v1/order")

    def test_dedup_and_depth_gap_are_durable(self):
        with tempfile.TemporaryDirectory() as directory:
            collector = MicrostructureCollector(
                root=Path(directory), symbols=("btcusdt",), segment_seconds=60
            )
            first = {
                "e": "depthUpdate",
                "E": 1000,
                "s": "BTCUSDT",
                "U": 10,
                "u": 12,
                "pu": 9,
            }
            collector._record("btcusdt@depth20@100ms", first, source="TEST")
            collector._record("btcusdt@depth20@100ms", first, source="TEST")
            second = {
                "e": "depthUpdate",
                "E": 2000,
                "s": "BTCUSDT",
                "U": 20,
                "u": 22,
                "pu": 19,
            }
            collector._record("btcusdt@depth20@100ms", second, source="TEST")
            collector.writer.close()
            self.assertEqual(collector.counters["duplicates"], 1)
            self.assertEqual(collector.counters["depth_gaps"], 1)
            self.assertTrue((Path(directory) / "gaps.jsonl").is_file())
            manifest = (
                Path(directory) / "manifest.jsonl"
            ).read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(manifest), 1)
            self.assertEqual(json.loads(manifest[0])["records"], 2)

    def test_no_credential_or_order_api_in_collector_source(self):
        source = Path("b26engine/collector.py").read_text(encoding="utf-8")
        for token in ("BINANCE_API_KEY", "BINANCE_API_SECRET", "/fapi/v1/order"):
            self.assertNotIn(token, source)

    def test_process_lock_rejects_a_second_instance_and_releases(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "collector.lock"
            first = ProcessLock(path, {"pid": 1})
            second = ProcessLock(path, {"pid": 2})
            first.acquire()
            try:
                with self.assertRaises(B26CollectorError):
                    second.acquire()
            finally:
                first.release()
            second.acquire()
            second.release()

    def test_initial_snapshot_resync_is_public_and_durable(self):
        with tempfile.TemporaryDirectory() as directory:
            collector = MicrostructureCollector(
                root=Path(directory),
                symbols=("btcusdt",),
                code_commit="a" * 40,
            )
            snapshot = {
                "lastUpdateId": 123,
                "bids": [["100", "1"]],
                "asks": [["101", "1"]],
            }
            with patch(
                "b26engine.collector.public_get", return_value=snapshot
            ) as request:
                collector._resync_symbol(
                    "btcusdt", reason="INITIAL_SNAPSHOT"
                )
            request.assert_called_once_with(
                "/fapi/v1/depth", {"symbol": "BTCUSDT", "limit": 1000}
            )
            self.assertEqual(collector.depth_last["BTCUSDT"], 123)
            event = json.loads(
                (Path(directory) / "resync.jsonl").read_text().strip()
            )
            self.assertEqual(event["classification"], "recovered_by_snapshot")
            self.assertTrue(event["public_get"])

    def test_depth_gap_requests_resync_and_is_classified(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            collector = MicrostructureCollector(
                root=root,
                symbols=("btcusdt",),
                code_commit="b" * 40,
            )
            collector.depth_last["BTCUSDT"] = 12
            collector._record(
                "btcusdt@depth20@100ms",
                {
                    "e": "depthUpdate",
                    "E": 1000,
                    "s": "BTCUSDT",
                    "U": 20,
                    "u": 22,
                    "pu": 19,
                },
                source="TEST",
            )
            collector.writer.close()
            gap = json.loads((root / "gaps.jsonl").read_text().strip())
            self.assertEqual(gap["classification"], "unknown")
            self.assertTrue(gap["resync_requested"])
            self.assertIn("BTCUSDT", collector._resync_required)

    def test_segment_manifest_is_attributable_to_commit(self):
        with tempfile.TemporaryDirectory() as directory:
            writer = SegmentWriter(
                Path(directory),
                segment_seconds=60,
                code_commit="c" * 40,
            )
            writer.append({"receive_time_ns": 1_800_000_000_000_000_000})
            record = writer.close()
            self.assertEqual(record["collector_commit"], "c" * 40)
            self.assertTrue(record["collector_run_id"])

    def test_stop_request_closes_the_active_socket(self):
        with tempfile.TemporaryDirectory() as directory:
            collector = MicrostructureCollector(
                root=Path(directory),
                symbols=("btcusdt",),
                code_commit="d" * 40,
            )
            socket = unittest.mock.Mock()
            with collector._socket_lock:
                collector._active_socket = socket
            collector.request_stop()
            self.assertTrue(collector.stop_event.is_set())
            socket.close.assert_called_once_with()

    def test_quality_snapshot_is_atomically_published(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            collector = MicrostructureCollector(
                root=root,
                symbols=("btcusdt",),
                code_commit="e" * 40,
            )
            collector._write_quality_snapshot()
            value = json.loads(
                (root / "quality-current.json").read_text(encoding="utf-8")
            )
            self.assertEqual(value["collector_commit"], "e" * 40)
            self.assertFalse(list(root.glob("*.tmp")))


if __name__ == "__main__":
    unittest.main()
