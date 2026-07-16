from __future__ import annotations

import json
import re
import subprocess
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from g5eval.errors import ProtocolViolation
from g5eval.v2_1 import protocol
from g5eval.v2_1.canonical import CanonicalError, canonical_bytes
from g5eval.v2_1.engine import PortfolioEngine
from g5eval.v2_1.data_access import verify_input_bundle
from g5eval.errors import GateBlockedG5
from g5eval.v2_1.guards import (assert_execution_delta_permitted,
                               commit_tree_hash)

from tests.v21_fixtures import synthetic_bars, synthetic_funding

ROOT = Path(__file__).resolve().parents[1]


def validate_required_consts(instance: object, schema: dict, path: str = "$") -> None:
    if "const" in schema:
        if instance != schema["const"]:
            raise AssertionError(f"{path}: const mismatch")
    if "enum" in schema and instance not in schema["enum"]:
        raise AssertionError(f"{path}: enum mismatch")
    expected_type = schema.get("type")
    if expected_type is not None:
        names = expected_type if isinstance(expected_type, list) else [expected_type]
        checks = {
            "object": lambda value: isinstance(value, dict),
            "array": lambda value: isinstance(value, list),
            "string": lambda value: isinstance(value, str),
            "integer": lambda value: isinstance(value, int) and not isinstance(value, bool),
            "boolean": lambda value: isinstance(value, bool),
            "null": lambda value: value is None,
        }
        if not any(checks[name](instance) for name in names):
            raise AssertionError(f"{path}: type mismatch")
    if "pattern" in schema and isinstance(instance, str):
        if re.search(schema["pattern"], instance) is None:
            raise AssertionError(f"{path}: pattern mismatch")
    if isinstance(instance, dict):
        missing = set(schema.get("required", ())) - set(instance)
        if missing:
            raise AssertionError(f"{path}: missing {sorted(missing)}")
        for key, child in schema.get("properties", {}).items():
            if key in instance:
                validate_required_consts(instance[key], child, f"{path}.{key}")
        if schema.get("additionalProperties") is False:
            extra = set(instance) - set(schema.get("properties", {}))
            if extra:
                raise AssertionError(f"{path}: additional properties {sorted(extra)}")
    if isinstance(instance, list) and "items" in schema:
        for index, value in enumerate(instance):
            validate_required_consts(value, schema["items"], f"{path}[{index}]")


class FrozenSemanticsTests(unittest.TestCase):
    def test_candidate_is_d27_only_and_costs_exact(self):
        config = protocol.verify_candidate(ROOT)
        self.assertEqual(config["objective"]["authority"], "D-27_ONLY")
        self.assertEqual(config["objective"]["estimand"],
                         "arithmetic_mean_of_nonoverlapping_30d_simple_net_portfolio_returns_vs_FLAT_zero")
        self.assertEqual(config["costs"]["shortfall_one_way"],
                         {"base": "0.0003", "adverse": "0.0006", "stress": "0.0012"})
        self.assertTrue(config["costs"]["funding_same_series_all_scenarios"])
        self.assertFalse(config["costs"]["funding_stress"])

    def test_frozen_bundle_hashes_and_n1_are_exact(self):
        gate = json.loads((ROOT / "docs/gates/g5/G5_STATUS.json").read_text("utf-8"))
        if ("CORRECTED" in gate["status"] and
                "PENDING_REFREEZE" in gate["status"]):
            with self.assertRaises(ProtocolViolation):
                protocol.verify_frozen(ROOT)
            return
        status = protocol.verify_frozen(ROOT)
        self.assertEqual(status["frozen_sha256"],
                         "4cbe133b61fce33a64c7214596e931abf6ea9f9c647e5a8c7ffcd6d234576d08")
        self.assertEqual(status["final_config_sha256"],
                         "1cf974064b33d4b9d3e4bc7d930becd1a1214e1be7d98ae6f3bfc679db9fc830")
        self.assertEqual(status["selection_trial_budget_remaining"], 1)
        self.assertFalse(status["selection_trial_reserved"])

    def test_config_mismatch_fails_closed(self):
        config = protocol.load_config(ROOT, final=False)
        config["objective"]["authority"] = "BENCHMARK"
        with self.assertRaises(ProtocolViolation):
            protocol.verify_semantics(config, final=False)

    def test_all_v21_schemas_are_machine_readable_and_closed(self):
        schemas = sorted((ROOT / "schemas/g5").glob("g5_v2_1_*.schema.json"))
        self.assertGreaterEqual(len(schemas), 6)
        for path in schemas:
            schema = json.loads(path.read_text("utf-8"))
            self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
            self.assertEqual(schema.get("type"), "object")
        config_schema = json.loads((ROOT / protocol.CONFIG_SCHEMA_REL).read_text("utf-8"))
        validate_required_consts(protocol.load_config(ROOT, final=False), config_schema)
        validate_required_consts(protocol.load_config(ROOT, final=True), config_schema)
        input_schema = json.loads((ROOT / "schemas/g5/g5_v2_1_input_manifest.schema.json").read_text("utf-8"))
        input_manifest = json.loads((ROOT / protocol.SEALED_INPUT_MANIFEST_REL).read_text("ascii"))
        validate_required_consts(input_manifest, input_schema)
        policy_schema = json.loads((ROOT / "schemas/g5/g5_v2_1_partition_access_policy.schema.json").read_text("utf-8"))
        source_policy = json.loads((ROOT / protocol.SEALED_POLICY_REL).read_text("ascii"))
        validate_required_consts(source_policy, policy_schema)

    def test_float_persistence_is_forbidden(self):
        with self.assertRaises(CanonicalError):
            canonical_bytes({"metric": 0.1})

    def test_exact_physically_segregated_bundle_and_eligibility_are_sealed(self):
        self.assertEqual(verify_input_bundle(ROOT),
                         protocol.SEALED_POLICY_LOGICAL_SHA256)

    def test_decimal_canonicalization_removes_redundant_and_signed_zero(self):
        self.assertEqual(canonical_bytes({"a": Decimal("-0.00"),
                                          "b": Decimal("1.2300")}),
                         b'{"a":"0","b":"1.23"}\n')


class BenchmarkParityTests(unittest.TestCase):
    def test_strategy_and_benchmark_share_events_funding_and_cost_engine(self):
        bars = synthetic_bars(interval="4h", count=600, warmup_count=540)
        funding = synthetic_funding(count_4h=600)
        strategy = PortfolioEngine(variant="strategy", scenario="base", interval="4h",
                                   bars=bars, funding=funding, trial_id="p").run()
        benchmark = PortfolioEngine(variant="no_band_signal", scenario="base", interval="4h",
                                    bars=bars, funding=funding, trial_id="p").run()
        self.assertEqual(strategy.event_order_hash, benchmark.event_order_hash)
        self.assertEqual([item.record_id for item in strategy.funding],
                         [item.record_id for item in benchmark.funding])
        self.assertTrue(all(fill.scenario == "base" for fill in
                            (*strategy.fills, *benchmark.fills)))

    def test_absent_mark_never_scores_flat_as_valid_return(self):
        bars = synthetic_bars(interval="4h", count=600, warmup_count=540)
        funding = [item.__class__(item.symbol, item.event_time, item.available_time,
                                  item.rate, None, item.record_id, item.partition)
                   for item in synthetic_funding(count_4h=600)]
        result = PortfolioEngine(variant="strategy", scenario="base", interval="4h",
                                 bars=bars, funding=funding, trial_id="p").run()
        self.assertFalse(result.fills)
        self.assertFalse(result.returns)
        self.assertGreater(result.invalid_intervals, 0)


class SourceCommitHashTests(unittest.TestCase):
    def test_source_commit_tree_mismatch_is_detectable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.invalid"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True)
            (root / "source.py").write_text("VALUE = 1\n", encoding="utf-8")
            subprocess.run(["git", "add", "source.py"], cwd=root, check=True)
            subprocess.run(["git", "commit", "-qm", "one"], cwd=root, check=True)
            first = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root,
                                            text=True).strip()
            first_hash = commit_tree_hash(root, first)
            (root / "source.py").write_text("VALUE = 2\n", encoding="utf-8")
            subprocess.run(["git", "commit", "-qam", "two"], cwd=root, check=True)
            second = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root,
                                             text=True).strip()
            self.assertNotEqual(first_hash, commit_tree_hash(root, second))

    def test_only_pretrial_control_plane_may_change_after_source_commit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.invalid"],
                           cwd=root, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True)
            (root / "source.py").write_text("VALUE = 1\n", encoding="utf-8")
            subprocess.run(["git", "add", "source.py"], cwd=root, check=True)
            subprocess.run(["git", "commit", "-qm", "source"], cwd=root, check=True)
            source = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root,
                                             text=True).strip()
            pretrial = root / "docs/gates/g5/pretrial_v2_1/freeze.json"
            pretrial.parent.mkdir(parents=True)
            pretrial.write_text("{}\n", encoding="utf-8")
            subprocess.run(["git", "add", str(pretrial.relative_to(root))],
                           cwd=root, check=True)
            subprocess.run(["git", "commit", "-qm", "pretrial"], cwd=root, check=True)
            control_plane = subprocess.check_output(["git", "rev-parse", "HEAD"],
                                                    cwd=root, text=True).strip()
            assert_execution_delta_permitted(root, source, control_plane)
            (root / "source.py").write_text("VALUE = 2\n", encoding="utf-8")
            subprocess.run(["git", "commit", "-qam", "mutate source"], cwd=root,
                           check=True)
            mutated = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root,
                                              text=True).strip()
            with self.assertRaises(GateBlockedG5):
                assert_execution_delta_permitted(root, source, mutated)


if __name__ == "__main__":
    unittest.main()
