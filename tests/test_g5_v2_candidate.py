"""G5 v2 frozen protocol: offline contracts, no market/economic run."""
from __future__ import annotations

import ast
import hashlib
import json
import subprocess
import sys
import unittest
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from g4sim.types import Side
from g5eval.errors import GateBlockedG5, ProtocolViolation
from g5eval.v2 import protocol
from g5eval.v2.cli import ALLOWED_COMMANDS, main as cli_main
from g5eval.v2.continuous_execution import (ContinuousExecutionAdapter,
                                             plan_transition)
from g5eval.v2.costs import fill_price
from g5eval.v2.guards import (PROTECTED_ACTIONS, RatificationReadiness,
                              V2CandidateGuard)
from g5eval.v2.ratification import (validate_candidate_bundle,
                                    validate_final_bundle,
                                    validate_future_ratification,
                                    validate_ratification_record)


class V1IntegrityTests(unittest.TestCase):
    def setUp(self):
        self.status = json.loads((ROOT / "docs/gates/g5/v1/"
                                  "G5_V1_EXECUTABILITY_STATUS.json")
                                 .read_text(encoding="utf-8"))

    def test_frozen_v1_bytes_and_hash_intact(self):
        frozen = ROOT / self.status["frozen_path"]
        self.assertEqual(hashlib.sha256(frozen.read_bytes()).hexdigest(),
                         protocol.FROZEN_V1_SHA256)

    def test_frozen_v1_manifest_hash_intact(self):
        manifest = (ROOT / "docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.sha256")
        self.assertEqual(manifest.read_text(encoding="ascii").split()[0],
                         protocol.FROZEN_V1_SHA256)

    def test_closure_pins_unchanged_v1_config(self):
        path = ROOT / self.status["g5_v1_config_path"]
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),
                         self.status["g5_v1_config_sha256"])

    def test_v1_n1_is_intact(self):
        self.assertFalse(self.status["trial_reserved"])
        self.assertFalse(self.status["trial_executed"])
        self.assertEqual(self.status["trial_budget_remaining"], 1)
        self.assertFalse(self.status["results_present"])

    def test_v1_closed_as_not_executable(self):
        self.assertEqual(self.status["status"],
                         "G5_V1_CLOSED_AS_NOT_EXECUTABLE_N1_UNCONSUMED")
        self.assertEqual(self.status["metadata_evaluable_30d_blocks"], 0)
        self.assertIsNone(self.status["experimental_classification"])


class ProtocolPreservationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = protocol.load_final_config()
        protocol.assert_final_protocol_invariants(cls.config)

    def test_strategy_family_preserved(self):
        self.assertEqual(self.config["strategy_family"], "TSMOM_SIMPLE")

    def test_universe_preserved(self):
        self.assertEqual(self.config["symbols"], ["BTCUSDT", "ETHUSDT"])

    def test_frequencies_preserved(self):
        self.assertEqual((self.config["primary_interval"],
                          self.config["control_interval"]), ("4h", "1d"))

    def test_r90_preserved(self):
        self.assertEqual(self.config["direction_lookback"]["bars_4h"], 540)
        self.assertEqual(self.config["direction_lookback"]["days"], 90)

    def test_sigma30_preserved(self):
        self.assertEqual(self.config["volatility_lookback"]["bars_4h"], 180)
        self.assertEqual(self.config["volatility_lookback"]["days"], 30)

    def test_inverse_vol_preserved(self):
        self.assertEqual(self.config["portfolio_weights"],
                         "inverse_vol_identical_to_v1")

    def test_split_preserved(self):
        self.assertEqual(self.config["split"]["fractions"],
                         ["0.60", "0.20", "0.20"])
        self.assertEqual(self.config["split"]["locked"], ["validation", "test"])

    def test_benchmark_preserved(self):
        benchmark = self.config["benchmark"]
        self.assertFalse(benchmark["band"])
        self.assertEqual(benchmark["sizing"], "identical_to_strategy")

    def test_classification_preserved(self):
        self.assertEqual(self.config["classification"],
                         ["POSITIVE", "NEGATIVE", "INCONCLUSIVE"])


class CostModelTests(unittest.TestCase):
    def _fill(self, scenario="base", side=Side.BUY):
        leg = plan_transition(Decimal(0), Decimal("0.123456789"))[0]
        if side is Side.SELL:
            leg = replace(leg, side=Side.SELL)
        order = ContinuousExecutionAdapter().create_order(
            symbol="BTCUSDT", leg=leg, reference_price=Decimal("100"),
            decision_time=1000, latency_ms=1)
        return ContinuousExecutionAdapter().fill(
            order, fill_time=1001, scenario_name=scenario)

    def test_fee_is_exactly_00005(self):
        self.assertEqual(protocol.FEE_RATE, Decimal("0.0005"))
        self.assertEqual(self._fill().fill.fee_rate, Decimal("0.0005"))

    def test_fee_exact_once_manual_oracle(self):
        result = self._fill()
        expected = abs(result.fill.qty * result.fill.fill_price) * Decimal("0.0005")
        self.assertEqual(result.fee, expected)

    def test_fee_not_embedded_in_shortfall(self):
        price, _, _ = fill_price(Decimal("100"), Side.BUY, "base")
        self.assertEqual(price, Decimal("100.03"))
        self.assertNotEqual(price, Decimal("100.08"))

    def test_funding_is_separate(self):
        costs = protocol.load_final_cost_config()
        self.assertFalse(costs["funding"]["included_in_shortfall"])
        self.assertEqual(costs["funding"]["applied"], "separate_exactly_once")

    def test_base_positive(self):
        self.assertGreater(protocol.SHORTFALLS["base"], 0)

    def test_adverse_greater_than_base(self):
        self.assertGreater(protocol.SHORTFALLS["adverse"],
                           protocol.SHORTFALLS["base"])

    def test_stress_greater_than_adverse(self):
        self.assertGreater(protocol.SHORTFALLS["stress"],
                           protocol.SHORTFALLS["adverse"])

    def test_buy_shortfall_is_adverse(self):
        price, _, _ = fill_price(Decimal("100"), Side.BUY, "adverse")
        self.assertEqual(price, Decimal("100.06"))

    def test_sell_shortfall_is_adverse(self):
        price, _, _ = fill_price(Decimal("100"), Side.SELL, "adverse")
        self.assertEqual(price, Decimal("99.94"))

    def test_no_double_counting_manual_oracle(self):
        result = self._fill("adverse")
        self.assertEqual(result.fill.fill_price, Decimal("100.06"))
        expected_fee = result.fill.qty * Decimal("100.06") * Decimal("0.0005")
        self.assertEqual(result.fee, expected_fee)
        self.assertEqual(result.fill.shortfall, Decimal("0.06"))


class ContinuousExecutionTests(unittest.TestCase):
    def setUp(self):
        self.adapter = ContinuousExecutionAdapter()

    def _execute(self, leg, fraction=Decimal(1)):
        order = self.adapter.create_order(
            symbol="ETHUSDT", leg=leg, reference_price=Decimal("3210.125"),
            decision_time=10, latency_ms=7)
        return self.adapter.fill(order, fill_time=17, scenario_name="base",
                                 partial_fraction=fraction)

    def test_partial_close_continuous(self):
        leg = plan_transition(Decimal("1.25"), Decimal("0.75"))[0]
        self.assertEqual((leg.kind, leg.side, leg.qty),
                         ("PARTIAL_CLOSE", Side.SELL, Decimal("0.50")))
        result = self._execute(leg, Decimal("0.333333333333333333"))
        self.assertEqual(result.fill.qty,
                         Decimal("0.50") * Decimal("0.333333333333333333"))

    def test_full_close(self):
        leg = plan_transition(Decimal("-1.125"), Decimal(0))[0]
        self.assertEqual((leg.kind, leg.side, leg.qty),
                         ("FULL_CLOSE", Side.BUY, Decimal("1.125")))

    def test_flip_is_two_legs(self):
        legs = plan_transition(Decimal("1.2"), Decimal("-0.7"))
        self.assertEqual([(x.kind, x.side, x.qty) for x in legs], [
            ("FULL_CLOSE", Side.SELL, Decimal("1.2")),
            ("ENTRY", Side.SELL, Decimal("0.7")),
        ])
        fills = [self._execute(leg) for leg in legs]
        self.assertEqual(len({fill.fill.fill_id for fill in fills}), 2)

    def test_quantity_is_continuous_decimal(self):
        qty = Decimal("0.1234567890123456789012345678")
        result = self._execute(plan_transition(Decimal(0), qty)[0])
        self.assertEqual(result.fill.qty, qty)

    def test_no_historical_rounding(self):
        qty = Decimal("0.000000000000000000123")
        result = self._execute(plan_transition(Decimal(0), qty)[0])
        self.assertEqual(result.fill.qty, qty)

    def test_liquidation_forces_stress(self):
        leg = plan_transition(Decimal("1"), Decimal(0))[0]
        order = self.adapter.create_order(
            symbol="BTCUSDT", leg=leg, reference_price=Decimal("100"),
            decision_time=1, latency_ms=1)
        result = self.adapter.fill(order, fill_time=2, scenario_name="base",
                                   liquidation=True)
        self.assertEqual(result.scenario, "stress")
        self.assertEqual(result.fill.fill_price, Decimal("99.88"))

    def test_causal_lag_is_mandatory(self):
        leg = plan_transition(Decimal(0), Decimal(1))[0]
        with self.assertRaises(ProtocolViolation):
            self.adapter.create_order(symbol="BTCUSDT", leg=leg,
                                      reference_price=Decimal("100"),
                                      decision_time=1, latency_ms=0)


class ProfileBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.research = json.loads((ROOT / protocol.FINAL_RESEARCH_PROFILE_REL)
                                  .read_text(encoding="utf-8"))
        cls.venue = json.loads((ROOT / protocol.VENUE_BOUNDARY_REL)
                               .read_text(encoding="utf-8"))

    def test_no_historical_min_qty(self):
        self.assertEqual(self.research["historical_min_qty"], "not_used")

    def test_no_historical_min_notional(self):
        self.assertEqual(self.research["historical_min_notional"], "not_used")

    def test_research_profile_does_not_import_g7_specs(self):
        source = (ROOT / "g5eval/v2/continuous_execution.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported = {node.module for node in ast.walk(tree)
                    if isinstance(node, ast.ImportFrom) and node.module}
        self.assertFalse(any("g7" in name or "sizing" in name for name in imported))
        self.assertNotIn("InstrumentSpec", source)

    def test_g7_profile_blocked(self):
        self.assertFalse(self.venue["allowed_in_g5"])
        self.assertFalse(self.venue["allowed_in_g6"])
        self.assertFalse(self.venue["executable"])
        self.assertEqual(self.venue["minimum_gate"], "G7")


class CandidateGuardTests(unittest.TestCase):
    def setUp(self):
        self.guard = V2CandidateGuard()

    def assert_blocked(self, action):
        with self.assertRaises(GateBlockedG5):
            self.guard.assert_action_allowed(action)

    def test_freeze_pretrial_blocked(self): self.assert_blocked("freeze-pretrial")
    def test_reserve_selection_trial_blocked(self): self.assert_blocked("reserve-selection-trial")
    def test_execute_selection_trial_blocked(self): self.assert_blocked("execute-selection-trial")
    def test_validation_blocked(self): self.assert_blocked("open-validation")
    def test_test_blocked(self): self.assert_blocked("open-test")
    def test_g6_blocked(self): self.assert_blocked("run-g6")

    def test_testnet_and_live_blocked(self):
        self.assert_blocked("connect-testnet")
        self.assert_blocked("live")

    def test_ratification_is_versioned_and_recognized(self):
        self.assertNotIn("human_ratification", self.guard.missing_requirements())

    def test_frozen_hash_is_versioned_and_recognized(self):
        self.assertNotIn("frozen_v2_hash", self.guard.missing_requirements())

    def test_missing_independent_audit_fails_closed(self):
        self.assertIn("independent_audit_failed", self.guard.missing_requirements())
        self.assertIn("new_protocol_version", self.guard.missing_requirements())
        self.assertNotIn("tests_and_validators", self.guard.missing_requirements())
        self.assertIn("separate_trial_authorization", self.guard.missing_requirements())

    def test_config_mismatch_fails_closed(self):
        readiness = RatificationReadiness(True, True, True, "0" * 64, True)
        self.assertIn("final_config_match", self.guard.missing_requirements(readiness))

    def test_all_required_actions_are_guarded(self):
        self.assertEqual(len(PROTECTED_ACTIONS), 8)
        self.assertTrue(self.guard.verify_all_blocked()["all_blocked"])


class CandidateCliTests(unittest.TestCase):
    def test_no_shortfall_change_options(self):
        prohibited = {"ratify-v2", "freeze-v2", "freeze-pretrial",
                      "reserve-selection-trial", "execute-selection-trial",
                      "optimize", "tune", "change-shortfall", "open-validation",
                      "open-test", "run-g6", "connect-testnet", "live"}
        self.assertFalse(set(ALLOWED_COMMANDS) & prohibited)
        with self.assertRaises(SystemExit):
            cli_main(["show-shortfall-candidate", "--base", "0.1"])

    def test_only_one_executable_candidate_config(self):
        configs = sorted((ROOT / "configs/g5/v2").glob("*evaluation*v2*candidate.json"))
        self.assertEqual([p.name for p in configs], ["g5_evaluation_v2_candidate.json"])
        finals = sorted((ROOT / "configs/g5/v2").glob("*evaluation*v2*final.json"))
        self.assertEqual([p.name for p in finals], ["g5_evaluation_v2_final.json"])
        costs = protocol.load_final_cost_config()
        self.assertEqual(costs["alternative_executable_sets"], [])

    def test_no_grid_search(self):
        for source in (ROOT / "g5eval/v2").glob("*.py"):
            text = source.read_text(encoding="utf-8").lower()
            self.assertNotIn("grid_search", text)
            self.assertNotIn("parameter_grid", text)

    def test_read_only_commands_self_check(self):
        self.assertEqual(cli_main(["verify-v2-config"]), 0)
        self.assertEqual(cli_main(["verify-ratification-guard"]), 0)


class SafetyBoundaryTests(unittest.TestCase):
    def test_no_real_signal_surface(self):
        for source in (ROOT / "g5eval/v2").glob("*.py"):
            tree = ast.parse(source.read_text(encoding="utf-8"))
            names = {node.name.lower() for node in ast.walk(tree)
                     if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
            self.assertFalse({n for n in names if "signal" in n or "r90" in n})

    def test_no_pnl_surface(self):
        for source in (ROOT / "g5eval/v2").glob("*.py"):
            tree = ast.parse(source.read_text(encoding="utf-8"))
            names = {node.name.lower() for node in ast.walk(tree)
                     if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
            self.assertFalse({n for n in names if "pnl" in n or "backtest" in n})

    def test_no_trial_registry(self):
        self.assertFalse((ROOT / "artifacts/g5/registry/g5_trials.jsonl").exists())
        sources = "\n".join(p.read_text(encoding="utf-8")
                            for p in (ROOT / "g5eval/v2").glob("*.py"))
        self.assertNotIn("G5TrialRegistry", sources)


class GitIntegrityTests(unittest.TestCase):
    PR6_HEAD = "f5a416ab2757825814972b1e2962691c107c10d4"
    PR7_HEAD = "f3954d44857eb376a325885f28567b9d8ce63f34"
    G5_CLOSURE_MERGE = "a37d4b7310d09b6e1348c0cb8a8528f47f985786"

    def rev(self, ref):
        return subprocess.check_output(["git", "rev-parse", ref], cwd=ROOT,
                                       text=True).strip()

    def test_pr6_head_intact(self):
        self.assertEqual(self.rev(self.PR6_HEAD), self.PR6_HEAD)
        self.assertTrue(self._is_ancestor(self.PR6_HEAD, self.PR7_HEAD))
        self.assertTrue(self._is_ancestor(self.PR6_HEAD, self.G5_CLOSURE_MERGE))

    def test_pr7_head_intact(self):
        self.assertEqual(self.rev(self.PR7_HEAD), self.PR7_HEAD)
        self.assertTrue(self._is_ancestor(self.PR7_HEAD, self.G5_CLOSURE_MERGE))

    def _is_ancestor(self, ancestor, descendant):
        return subprocess.run(
            ["git", "merge-base", "--is-ancestor", ancestor, descendant],
            cwd=ROOT).returncode == 0

    def test_main_preserves_g5_closure(self):
        """Invariante estable: no fija un SHA de punta de main.

        Commits de mantenimiento legitimos pueden avanzar main; lo que nunca
        puede perderse es el linaje del merge de cierre G5, los frozen
        protegidos, el cierre del gate y el consumo de N=1.
        """
        for ref in ("main", "origin/main", "HEAD"):
            self.assertTrue(self._is_ancestor(self.G5_CLOSURE_MERGE, ref),
                            f"cierre G5 no es ancestro de {ref}")
        protected = {
            "docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.md":
                "4164934b91fa0bd42ba8b1d7698cdd34b6f746b4c1aaece6e52c4ad6e5c1db3b",
            "docs/gates/g2/frozen/G2_PREREGISTRATION_v2.0.md":
                "2ce3b43a942cd9b467daf4c3351579068ec3a487f061dfe510de0a880de8b73c",
            "configs/g4/g4_simulation_profile_v1.json":
                "05b9112f26e4ad075dca4433466a26f15b8af78b31fb91b8458e409341c73a20",
        }
        for rel, expected in protected.items():
            observed = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
            self.assertEqual(observed, expected, rel)
        status = json.loads((ROOT / "docs/gates/g5/G5_STATUS.json")
                            .read_text(encoding="utf-8"))
        self.assertTrue(status["g5_closed"])
        self.assertTrue(status["selection_trial_reserved"])
        self.assertTrue(status["selection_trial_executed"])
        self.assertEqual(status["selection_trial_budget_remaining"], 0)
        self.assertFalse(status["g6_authorized"])
        self.assertIsNone(status["next_allowed_gate"])


class SchemaAndDeterminismTests(unittest.TestCase):
    def test_candidate_hash_and_fill_are_deterministic(self):
        first = validate_candidate_bundle()
        second = validate_candidate_bundle()
        self.assertEqual(first, second)
        self.assertEqual(validate_final_bundle(), validate_final_bundle())
        leg = plan_transition(Decimal(0), Decimal("0.123456789"))[0]
        adapter = ContinuousExecutionAdapter()
        order1 = adapter.create_order(symbol="BTCUSDT", leg=leg,
                                      reference_price=Decimal("100"),
                                      decision_time=1, latency_ms=1)
        order2 = adapter.create_order(symbol="BTCUSDT", leg=leg,
                                      reference_price=Decimal("100"),
                                      decision_time=1, latency_ms=1)
        fill1 = adapter.fill(order1, fill_time=2, scenario_name="base")
        fill2 = adapter.fill(order2, fill_time=2, scenario_name="base")
        self.assertEqual(fill1, fill2)

    def test_both_schemas_validate(self):
        validate_candidate_bundle()
        validate_final_bundle()
        record = validate_ratification_record()
        validate_future_ratification(record)
        bad = dict(record, shortfall_base="0.1")
        with self.assertRaises(ProtocolViolation):
            validate_future_ratification(bad)

    def test_requirement_matrix_is_complete(self):
        mapping = json.loads((ROOT / "configs/g5/v2/g5_v2_requirement_test_map.json")
                             .read_text(encoding="utf-8"))["requirements"]
        self.assertEqual(set(mapping), {f"V2-C{i:02d}" for i in range(1, 57)})
        self.assertEqual(len(set(mapping.values())), 56)


if __name__ == "__main__":
    unittest.main()
