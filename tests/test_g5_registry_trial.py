"""G5: TrialRegistry N=1, technical retry gobernado y CLI sin escapes."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from g5eval import protocol
from g5eval.cli import ALLOWED_COMMANDS, parser
from g5eval.errors import G5Error, TrialBudgetExhausted
from g5eval.registry import G5TrialRegistry


def reserve_kwargs(trial_id="g5-sel-1", category="selection_trial",
                   parent=None, verdict="READY") -> dict:
    return dict(
        trial_id=trial_id, category=category, parent_trial_id=parent,
        authorization="docs/gates/g5/authorizations/G5_AUTHORIZATION_2026-07-15.md",
        protocol_hash=protocol.protocol_hash(),
        frozen_g2_hash=protocol.FROZEN_G2_SHA,
        g3_run_id="g3run-2026-07-15-376ec39840",
        g3_logical_hash="e" * 64, g4_config_hash="a" * 64,
        g5_config_hash="b" * 64, split_manifest_hash="c" * 64,
        allowed_partitions=("warmup", "development"),
        locked_partitions=("validation", "test"),
        code_commit="0" * 40, source_tree_hash="d" * 64,
        environment_hash="1" * 64, seed=protocol.bootstrap_seed(),
        generator=protocol.BOOTSTRAP_GENERATOR,
        created_at="2026-07-15T00:00:00Z", purpose="prueba sintetica",
        readiness_verdict=verdict)


class RegistryBudgetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.registry = G5TrialRegistry(Path(self.temp.name) / "g5_trials.jsonl")

    def tearDown(self):
        self.temp.cleanup()

    def test_blocked_verdict_cannot_reserve(self):
        with self.assertRaises(G5Error):
            self.registry.reserve(**reserve_kwargs(verdict="BLOCKED"))
        state = self.registry.selection_trial_state()
        self.assertFalse(state["reserved"])
        self.assertEqual(state["budget_remaining"], 1)

    def test_second_selection_trial_is_blocked(self):
        self.registry.reserve(**reserve_kwargs())
        with self.assertRaises(TrialBudgetExhausted):
            self.registry.reserve(**reserve_kwargs(trial_id="g5-sel-2"))

    def test_benchmark_and_scenarios_do_not_consume_selection_budget(self):
        self.registry.reserve(**reserve_kwargs())
        self.registry.reserve(**reserve_kwargs(
            trial_id="g5-rob-base", category="mandatory_robustness",
            parent="g5-sel-1"))
        self.registry.reserve(**reserve_kwargs(
            trial_id="g5-ctl-1", category="control_replica", parent="g5-sel-1"))
        state = self.registry.selection_trial_state()
        self.assertEqual(len(state["records"]), 1)
        self.assertEqual(state["budget_remaining"], 1,
                         "sin salida economica valida, N=1 sigue disponible")
        with self.assertRaises(TrialBudgetExhausted):
            self.registry.reserve(**reserve_kwargs(trial_id="g5-sel-3"))

    def test_valid_economic_output_consumes_budget_regardless_of_sign(self):
        self.registry.reserve(**reserve_kwargs())
        self.registry.transition("g5-sel-1", status="RUNNING",
                                 timestamp="2026-07-15T00:01:00Z")
        self.registry.transition("g5-sel-1", status="COMPLETED",
                                 timestamp="2026-07-15T00:02:00Z",
                                 economic_output_valid=True,
                                 classification_outcome=protocol.NEGATIVE)
        state = self.registry.selection_trial_state()
        self.assertTrue(state["consumed"])
        self.assertEqual(state["budget_remaining"], 0)

    def test_technical_retry_valid_after_failed_closed_without_output(self):
        self.registry.reserve(**reserve_kwargs())
        self.registry.transition("g5-sel-1", status="FAILED_CLOSED",
                                 timestamp="2026-07-15T00:01:00Z",
                                 error="fallo tecnico demostrado antes de metricas",
                                 economic_output_valid=False)
        record = self.registry.reserve(**reserve_kwargs(
            trial_id="g5-retry-1", category="technical_retry", parent="g5-sel-1"))
        self.assertEqual(record.category, "technical_retry")

    def test_technical_retry_invalid_without_parent_or_failure(self):
        with self.assertRaises(G5Error):
            self.registry.reserve(**reserve_kwargs(
                trial_id="g5-retry-x", category="technical_retry", parent=None))
        self.registry.reserve(**reserve_kwargs())
        with self.assertRaises(G5Error):
            self.registry.reserve(**reserve_kwargs(
                trial_id="g5-retry-y", category="technical_retry",
                parent="g5-sel-1"))   # parent RESERVED, sin fallo demostrado

    def test_negative_result_never_allows_retry(self):
        self.registry.reserve(**reserve_kwargs())
        self.registry.transition("g5-sel-1", status="RUNNING",
                                 timestamp="2026-07-15T00:01:00Z")
        self.registry.transition("g5-sel-1", status="COMPLETED",
                                 timestamp="2026-07-15T00:02:00Z",
                                 economic_output_valid=True,
                                 classification_outcome=protocol.NEGATIVE)
        with self.assertRaises(G5Error):
            self.registry.reserve(**reserve_kwargs(
                trial_id="g5-retry-neg", category="technical_retry",
                parent="g5-sel-1"))

    def test_inconclusive_result_never_allows_retry(self):
        self.registry.reserve(**reserve_kwargs())
        self.registry.transition("g5-sel-1", status="RUNNING",
                                 timestamp="2026-07-15T00:01:00Z")
        self.registry.transition("g5-sel-1", status="COMPLETED",
                                 timestamp="2026-07-15T00:02:00Z",
                                 economic_output_valid=True,
                                 classification_outcome=protocol.INCONCLUSIVE)
        with self.assertRaises(G5Error):
            self.registry.reserve(**reserve_kwargs(
                trial_id="g5-retry-inc", category="technical_retry",
                parent="g5-sel-1"))

    def test_append_only_hash_chain_detects_edit(self):
        self.registry.reserve(**reserve_kwargs())
        raw = self.registry.path.read_text(encoding="utf-8")
        self.registry.path.write_text(raw.replace("g5-sel-1", "g5-sel-X"),
                                      encoding="utf-8")
        with self.assertRaises(G5Error):
            self.registry.verify()

    def test_invalid_category_rejected(self):
        with self.assertRaises(G5Error):
            self.registry.reserve(**reserve_kwargs(category="optimization"))


class CliSurfaceTests(unittest.TestCase):
    def test_prohibited_commands_absent(self):
        prohibited = {"optimize", "tune", "grid-search", "try-again",
                      "rerun-selection", "change-lookback", "change-band",
                      "change-volatility", "change-universe", "open-validation",
                      "open-test", "run-g6", "connect-testnet", "send-order",
                      "live"}
        self.assertFalse(set(ALLOWED_COMMANDS) & prohibited)
        command_action = next(a for a in parser()._actions if a.dest == "command")
        self.assertFalse(set(command_action.choices) & prohibited)

    def test_no_parameter_changing_options(self):
        cli = parser()
        for name in ("--lookback", "--band", "--sigma", "--universe",
                     "--seed", "--block-length", "--replications"):
            with self.assertRaises(SystemExit):
                cli.parse_args(["preflight", name, "1"])

    def test_execute_requires_explicit_confirmation(self):
        import contextlib
        import io
        from g5eval.cli import main
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["execute-selection-trial"]), 4)
            self.assertEqual(main(["reserve-selection-trial"]), 4)
            self.assertEqual(main(["freeze-pretrial"]), 4)

    def test_execute_is_blocked_fail_closed_on_real_repo(self):
        import contextlib
        import io
        from g5eval.cli import main
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main(["execute-selection-trial",
                         "--yes-i-authorize-the-single-selection-trial"])
        self.assertEqual(code, 4, "preflight BLOCKED debe impedir la ejecución")
        self.assertIn("N=1 permanece intacto", buffer.getvalue())


if __name__ == "__main__":
    unittest.main()
