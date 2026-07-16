from __future__ import annotations

import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from g5eval.errors import ProtocolViolation
from g5eval.v2_1.canonical import canonical_bytes, logical_hash, sha256_bytes
from g5eval.v2_1.data_access import (AccessRecorder, PartitionAccessDenied,
                                    PartitionAccessPolicy, PhysicalPartitionLoader)
from g5eval.v2_1.engine import PortfolioEngine

from tests.v21_fixtures import synthetic_bars, synthetic_funding


def manifest_for(relative_path: str, data: bytes) -> dict:
    core = {
        "schema_version": "g5.v2_1.input_manifest.v1",
        "g3_logical_summary_sha256": "e128b8b9968d73b3d689fea4b026b761fcdadc3f608ca492731a6bd5dfa0f2fe",
        "split_manifest_logical_sha256": "14c0b35a1759d70be08b5f4bb29a25253379f645dad7c30f8b56de75c50c33e5",
        "partitions": ["warmup", "development"],
        "artifacts": [{"relative_path": relative_path,
                       "sha256": sha256_bytes(data), "record_count": 1,
                       "min_event_time": 1, "max_event_time": 1}],
        "construction": "synthetic_test_oracle",
    }
    return {**core, "input_id": logical_hash(core)}


class PhysicalPartitionBarrierTests(unittest.TestCase):
    def test_forbidden_open_is_denied_before_filesystem_call(self):
        data = canonical_bytes({"event_time": 1})
        policy = manifest_for("development/allowed.jsonl", data)
        loader = PhysicalPartitionLoader(Path("unused"), policy)
        with patch.object(Path, "open", side_effect=AssertionError("filesystem touched")):
            with self.assertRaises(PartitionAccessDenied):
                loader.forbidden_probe("open", "validation/sentinel.jsonl")
        self.assertEqual(loader.recorder.records[-1].decision, "DENY")

    def test_list_stat_map_and_read_are_not_caller_expandable(self):
        data = canonical_bytes({"event_time": 1})
        loader = PhysicalPartitionLoader(Path("unused"),
                                         manifest_for("warmup/allowed.jsonl", data))
        for operation in ("list", "stat", "map", "read"):
            with self.subTest(operation=operation), self.assertRaises(PartitionAccessDenied):
                loader.forbidden_probe(operation, "test/sentinel.jsonl")

    def test_manifest_cannot_smuggle_locked_path(self):
        data = canonical_bytes({"event_time": 1})
        with self.assertRaises(ProtocolViolation):
            PartitionAccessPolicy(manifest_for("validation/leak.jsonl", data))

    def test_hash_corruption_fails_after_stream(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rel = "development/allowed.jsonl"
            path = root / rel
            path.parent.mkdir(parents=True)
            data = canonical_bytes({"event_time": 1})
            path.write_bytes(data + b" ")
            loader = PhysicalPartitionLoader(root, manifest_for(rel, data))
            with self.assertRaises(ProtocolViolation):
                loader.read_all(rel)


class CausalPrefixOracleTests(unittest.TestCase):
    def _run(self, bars):
        return PortfolioEngine(
            variant="strategy", scenario="base", interval="4h", bars=bars,
            funding=synthetic_funding(count_4h=600), trial_id="synthetic").run()

    def test_future_price_mutation_cannot_change_prior_decisions(self):
        baseline = self._run(synthetic_bars(interval="4h", count=600,
                                            warmup_count=540))
        mutated = self._run(synthetic_bars(interval="4h", count=600,
                                           warmup_count=540,
                                           future_mutation_from=580))
        boundary = 1_600_000_000_000 + 581 * 14_400_000
        left = [(item.timestamp, item.states, item.weights)
                for item in baseline.decisions if item.timestamp < boundary]
        right = [(item.timestamp, item.states, item.weights)
                 for item in mutated.decisions if item.timestamp < boundary]
        self.assertEqual(left, right)

    def test_input_permutation_does_not_change_global_event_order(self):
        bars = synthetic_bars(interval="4h", count=600, warmup_count=540)
        first = self._run(bars)
        second = self._run(list(reversed(bars)))
        self.assertEqual(first.event_order_hash, second.event_order_hash)
        self.assertEqual(first.decisions, second.decisions)

    def test_every_fill_uses_strictly_later_price_event(self):
        result = self._run(synthetic_bars(interval="4h", count=600,
                                          warmup_count=540))
        self.assertTrue(result.fills)
        for fill in result.fills:
            self.assertGreater(fill.reference_event_time, fill.decision_time)
            self.assertGreaterEqual(fill.fill_time, fill.reference_event_time)


if __name__ == "__main__":
    unittest.main()
