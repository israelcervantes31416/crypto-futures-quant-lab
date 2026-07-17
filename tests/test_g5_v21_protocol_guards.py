from __future__ import annotations

import json
import importlib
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
                               commit_tree_hash, git_output,
                               _new_readiness_access_recorder)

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
                         "2c85d00b582b84793b82f82d4be53cba68ee0255adeade4cf7a46f8185f58a58")
        self.assertEqual(status["final_config_sha256"],
                         "7a02fea915b38539b454d132426f5319e43a83dd8e75782acaefe2bb219ac387")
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
        ratification_schema = json.loads((
            ROOT / "schemas/g5/g5_v2_1_ratification.schema.json").read_text("utf-8"))
        ratification = json.loads((ROOT / protocol.RATIFICATION_REL).read_text("utf-8"))
        validate_required_consts(ratification, ratification_schema)

    def test_schema_bundle_is_line_ending_independent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            schema_dir = root / "schemas/g5"
            schema_dir.mkdir(parents=True)
            path = schema_dir / "g5_v2_1_demo.schema.json"
            path.write_bytes(b'{\n  "type": "object"\n}\n')
            first = protocol.schema_bundle(root)[1]
            path.write_bytes(b'{\r\n  "type": "object"\r\n}\r\n')
            self.assertEqual(first, protocol.schema_bundle(root)[1])

    def test_requirement_map_references_existing_tests(self):
        mapping = json.loads((
            ROOT / "configs/g5/v2.1/g5_v2_1_requirement_test_map.json"
        ).read_text("utf-8"))["requirements"]
        for requirement, references in mapping.items():
            for reference in references:
                parts = reference.split(".")
                target = importlib.import_module(f"tests.{parts[0]}")
                for part in parts[1:]:
                    target = getattr(target, part)
                self.assertIsNotNone(target, requirement)

    def test_audit_rounds_are_in_both_canonical_routers(self):
        index = (ROOT / "docs/DOCS_INDEX.md").read_text("utf-8")
        manifest = json.loads((ROOT / "docs/CANONICAL_DOCS.json").read_text(
            "utf-8"))
        canonical_paths = {item["path"] for item in manifest["documents"]}
        for round_number in range(1, 5):
            rel = ("docs/audits/"
                   f"G2_V2_1_INDEPENDENT_AUDIT_ROUND{round_number}.md")
            self.assertIn(rel, canonical_paths)
            self.assertIn(rel.removeprefix("docs/"), index)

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
    def test_readiness_access_recorder_is_always_persistent(self):
        with tempfile.TemporaryDirectory() as tmp:
            recorder = _new_readiness_access_recorder(Path(tmp))
            self.assertIsNotNone(recorder.path)
            recorder.record("read", "sealed/input_manifest.json", "ALLOW",
                            "synthetic readiness fixture")
            self.assertTrue(recorder.path.is_file())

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

    def test_source_tree_hash_includes_nested_implementation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.invalid"],
                           cwd=root, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=root,
                           check=True)
            nested = root / "g5eval/v2_1/source.py"
            nested.parent.mkdir(parents=True)
            nested.write_text("VALUE = 1\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            subprocess.run(["git", "commit", "-qm", "nested one"], cwd=root,
                           check=True)
            first = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root,
                                            text=True).strip()
            first_hash = commit_tree_hash(root, first)
            nested.write_text("VALUE = 2\n", encoding="utf-8")
            subprocess.run(["git", "commit", "-qam", "nested two"], cwd=root,
                           check=True)
            second = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root,
                                             text=True).strip()
            self.assertNotEqual(first_hash, commit_tree_hash(root, second))

    @staticmethod
    def _init_repo(root: Path) -> None:
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.invalid"],
                       cwd=root, check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=root,
                       check=True)
        subprocess.run(["git", "config", "core.autocrlf", "false"], cwd=root,
                       check=True)

    def test_git_output_preserves_porcelain_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._init_repo(root)
            (root / "a.txt").write_text("uno\n", encoding="utf-8")
            subprocess.run(["git", "add", "a.txt"], cwd=root, check=True)
            subprocess.run(["git", "commit", "-qm", "base"], cwd=root, check=True)
            # salida vacia: arbol limpio
            self.assertEqual(git_output(root, "status", "--porcelain"), "")
            # espacio inicial significativo (' M') tras modificar sin stagear
            (root / "a.txt").write_text("dos\n", encoding="utf-8")
            self.assertEqual(git_output(root, "status", "--porcelain"),
                             " M a.txt")
            # untracked '??' junto al ' M' previo, sin mutilar columnas
            (root / "b.txt").write_text("nuevo\n", encoding="utf-8")
            lines = git_output(root, "status", "--porcelain").splitlines()
            self.assertEqual(sorted(lines), [" M a.txt", "?? b.txt"])
            self.assertTrue(all(line[3:] in {"a.txt", "b.txt"}
                                for line in lines))
            # rename staged conserva su estado 'R ' y la flecha completa
            subprocess.run(["git", "add", "-A"], cwd=root, check=True)
            subprocess.run(["git", "commit", "-qm", "second"], cwd=root,
                           check=True)
            subprocess.run(["git", "mv", "a.txt", "c.txt"], cwd=root, check=True)
            self.assertEqual(git_output(root, "status", "--porcelain"),
                             "R  a.txt -> c.txt")

    def test_git_output_line_endings_and_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._init_repo(root)
            (root / "a.txt").write_text("uno\n", encoding="utf-8")
            subprocess.run(["git", "add", "a.txt"], cwd=root, check=True)
            subprocess.run(["git", "commit", "-qm", "base"], cwd=root, check=True)
            head = git_output(root, "rev-parse", "HEAD")
            # solo se remueven terminadores CR/LF finales (LF o CRLF)
            self.assertRegex(head, r"^[0-9a-f]{40}$")
            self.assertFalse(head.endswith(("\n", "\r")))
            self.assertNotIn("\r", git_output(root, "log", "--format=%H"))
            # codigo de salida distinto de cero: CalledProcessError con stderr
            with self.assertRaises(subprocess.CalledProcessError) as ctx:
                git_output(root, "rev-parse", "--verify", "no-existe")
            self.assertNotEqual(ctx.exception.returncode, 0)
            self.assertTrue(ctx.exception.stderr)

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
            open_decisions = root / "docs/core/OPEN_DECISIONS.md"
            transitions = (root /
                           "docs/gates/g2/frozen/G2_PREREGISTRATION_v2.1_TRANSITIONS.jsonl")
            open_decisions.parent.mkdir(parents=True, exist_ok=True)
            transitions.parent.mkdir(parents=True, exist_ok=True)
            open_decisions.write_text("refreeze state\n", encoding="utf-8")
            transitions.write_text("{}\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            subprocess.run(["git", "commit", "-qm", "refreeze metadata"], cwd=root,
                           check=True)
            refreeze = subprocess.check_output(["git", "rev-parse", "HEAD"],
                                               cwd=root, text=True).strip()
            assert_execution_delta_permitted(root, source, refreeze)
            (root / "source.py").write_text("VALUE = 2\n", encoding="utf-8")
            subprocess.run(["git", "commit", "-qam", "mutate source"], cwd=root,
                           check=True)
            mutated = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root,
                                              text=True).strip()
            with self.assertRaises(GateBlockedG5):
                assert_execution_delta_permitted(root, source, mutated)


if __name__ == "__main__":
    unittest.main()
