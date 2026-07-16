from __future__ import annotations

import json
import tempfile
import unittest
from contextlib import ExitStack
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from g5eval.errors import ProtocolViolation
from g5eval.v2_1 import data_access, protocol
from g5eval.v2_1.canonical import canonical_bytes, logical_hash, sha256_bytes
from g5eval.v2_1.data_access import (AccessRecorder, PartitionAccessDenied,
                                    PartitionAccessPolicy, PhysicalPartitionLoader)
from g5eval.v2_1.engine import PortfolioEngine

from tests.v21_fixtures import synthetic_bars, synthetic_funding


def manifest_for(relative_path: str, data: bytes) -> dict:
    partition = relative_path.split("/", 1)[0]
    event_time = protocol.PARTITION_BOUNDS.get(
        partition, protocol.PARTITION_BOUNDS["development"])[0]
    logical = logical_hash([json.loads(data)])
    core = {
        "schema_version": "g5.v2_1.input_manifest.v1",
        "g3_logical_summary_sha256": "e128b8b9968d73b3d689fea4b026b761fcdadc3f608ca492731a6bd5dfa0f2fe",
        "g3_run_manifest_sha256": protocol.G3_RUN_MANIFEST_SHA256,
        "split_manifest_logical_sha256": "14c0b35a1759d70be08b5f4bb29a25253379f645dad7c30f8b56de75c50c33e5",
        "partitions": ["warmup", "development"],
        "partition_bounds": {
            name: {"start_ms_inclusive": bounds[0], "end_ms_exclusive": bounds[1]}
            for name, bounds in protocol.PARTITION_BOUNDS.items()},
        "eligibility": {
            "listing_time": {"BTCUSDT": 0, "ETHUSDT": 0},
            "delisting_time": {"BTCUSDT": None, "ETHUSDT": None},
            "continuous_research_profile": True,
            "exact_exchange_specs_deferred_to": "G7",
        },
        "artifacts": [{"relative_path": relative_path,
                       "sha256": sha256_bytes(data), "record_count": 1,
                       "logical_sha256": logical,
                       "min_event_time": event_time,
                       "max_event_time": event_time,
                       "partition": partition, "dataset": "bars",
                       "symbol": "BTCUSDT", "interval": "4h"}],
        "construction": "unbuffered_exact_stop_at_frozen_last_development_event",
    }
    return {**core, "input_id": logical_hash(core)}


def pins_for(manifest: dict) -> dict:
    return {
        item["relative_path"]: (
            item["sha256"], item["logical_sha256"], item["record_count"],
            item["min_event_time"], item["max_event_time"])
        for item in manifest["artifacts"]}


def patched_policy(manifest: dict, input_root: Path) -> ExitStack:
    policy_core = {
        "schema_version": "g5.v2_1.partition_access_policy.v1",
        "input_id": manifest["input_id"],
        "eligibility": manifest["eligibility"],
        "allowed_artifacts": sorted(manifest["artifacts"],
                                    key=lambda item: item["relative_path"]),
        "locked_prefixes": ["validation", "test"],
        "deny_operations": ["open", "list", "stat", "map", "read"],
    }
    stack = ExitStack()
    stack.enter_context(patch.multiple(
        protocol, PREFIX_PARTITION_PINS=pins_for(manifest),
        SEALED_INPUT_ID=manifest["input_id"],
        SEALED_ELIGIBILITY=manifest["eligibility"],
        SEALED_POLICY_LOGICAL_SHA256=logical_hash(policy_core),
        ROOT=input_root, SEALED_INPUT_ROOT_REL="."))
    return stack


class PhysicalPartitionBarrierTests(unittest.TestCase):
    def test_forbidden_open_is_denied_before_filesystem_call(self):
        data = canonical_bytes({"event_time": 1})
        policy = manifest_for("development/allowed.jsonl", data)
        with patched_policy(policy, Path("unused")):
            loader = PhysicalPartitionLoader(Path("unused"), policy)
            with patch.object(Path, "open", side_effect=AssertionError("filesystem touched")):
                with self.assertRaises(PartitionAccessDenied):
                    loader.forbidden_probe("open", "validation/sentinel.jsonl")
        self.assertEqual(loader.recorder.records[-1].decision, "DENY")

    def test_list_stat_map_and_read_are_not_caller_expandable(self):
        data = canonical_bytes({"event_time": 1})
        manifest = manifest_for("warmup/allowed.jsonl", data)
        with patched_policy(manifest, Path("unused")):
            loader = PhysicalPartitionLoader(Path("unused"), manifest)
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
            manifest = manifest_for(rel, data)
            with patched_policy(manifest, root):
                loader = PhysicalPartitionLoader(root, manifest)
                with self.assertRaises(ProtocolViolation):
                    loader.read_all(rel)

    def test_symlink_or_junction_is_denied_before_target_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "validation" / "sentinel.jsonl"
            target.parent.mkdir()
            target.write_bytes(b"LOCKED")
            link = root / "development" / "allowed.jsonl"
            link.parent.mkdir()
            try:
                link.symlink_to(target)
            except OSError as exc:
                self.skipTest(f"symlink unavailable: {exc}")
            data = canonical_bytes({"event_time": 1})
            manifest = manifest_for("development/allowed.jsonl", data)
            with patched_policy(manifest, root):
                loader = PhysicalPartitionLoader(root, manifest)
                with self.assertRaises(PartitionAccessDenied):
                    loader.read_all("development/allowed.jsonl")
            self.assertEqual(loader.recorder.records[-1].decision, "DENY")

    def test_no_monolithic_materializer_is_executable(self):
        self.assertFalse(hasattr(data_access, "build_partition_inputs"))
        self.assertFalse(hasattr(data_access, "_stream_prefix"))
        source = Path(data_access.__file__).read_text("utf-8")
        self.assertNotIn("G3_RUN_MANIFEST_REL", source)

    def test_denial_is_persisted_before_exception_returns(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = canonical_bytes({"event_time": 1})
            manifest = manifest_for("development/allowed.jsonl", data)
            recorder = AccessRecorder(root / "access.jsonl")
            with patched_policy(manifest, root):
                loader = PhysicalPartitionLoader(root, manifest, recorder)
                with self.assertRaises(PartitionAccessDenied):
                    loader.forbidden_probe("open", "validation/sentinel.jsonl")
            persisted = [json.loads(line) for line in
                         recorder.path.read_text("ascii").splitlines()]
            self.assertEqual(persisted[-1]["decision"], "DENY")
            self.assertEqual(persisted[-1]["record_hash"], recorder.chain_hash)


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

    def test_future_volume_mutation_cannot_change_prior_decisions(self):
        bars = synthetic_bars(interval="4h", count=600, warmup_count=540)
        mutation_time = 1_600_000_000_000 + 581 * 14_400_000
        mutated = [replace(bar, quote_volume=Decimal("1"))
                   if bar.event_time >= mutation_time else bar for bar in bars]
        baseline = self._run(bars)
        changed = self._run(mutated)
        left = [(item.timestamp, item.states, item.weights, item.targets)
                for item in baseline.decisions if item.timestamp < mutation_time]
        right = [(item.timestamp, item.states, item.weights, item.targets)
                 for item in changed.decisions if item.timestamp < mutation_time]
        self.assertEqual(left, right)

    def test_input_permutation_does_not_change_global_event_order(self):
        bars = synthetic_bars(interval="4h", count=600, warmup_count=540)
        first = self._run(bars)
        second = self._run(list(reversed(bars)))
        self.assertEqual(first.event_order_hash, second.event_order_hash)
        self.assertEqual(first.decisions, second.decisions)

    def test_same_timestamp_priority_is_mark_then_funding_then_bar(self):
        bars = synthetic_bars(interval="4h", count=600, warmup_count=540)
        funding = synthetic_funding(count_4h=600)
        first_bar_time = min(bar.available_time for bar in bars)
        funding = [replace(item, available_time=first_bar_time)
                   if item.event_time == funding[0].event_time else item
                   for item in funding]
        engine = PortfolioEngine(
            variant="strategy", scenario="base", interval="4h", bars=bars,
            funding=funding, trial_id="priority")
        priorities_by_time: dict[int, list[int]] = {}
        for timestamp, priority, _symbol, _record, _payload in engine._events():
            priorities_by_time.setdefault(timestamp, []).append(priority)
        self.assertTrue(any(sorted(set(values)) == [10, 20, 30]
                            for values in priorities_by_time.values()
                            if len(values) >= 3))

    def test_every_fill_uses_strictly_later_price_event(self):
        result = self._run(synthetic_bars(interval="4h", count=600,
                                          warmup_count=540))
        self.assertTrue(result.fills)
        for fill in result.fills:
            self.assertGreater(fill.reference_event_time, fill.decision_time)
            self.assertGreaterEqual(fill.fill_time, fill.reference_event_time)


if __name__ == "__main__":
    unittest.main()
