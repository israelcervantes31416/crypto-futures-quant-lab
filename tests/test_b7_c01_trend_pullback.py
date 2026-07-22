from __future__ import annotations

import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from b2data import artifacts as b2art
from b34 import backtester
from b5 import b7_c01_trend_pullback as c01


ROOT = Path(__file__).resolve().parents[1]


def frozen_candidate_config() -> dict:
    config = json.loads((ROOT / c01.CONFIG_RELATIVE).read_text(encoding="utf-8"))
    schema = json.loads((ROOT / c01.SCHEMA_RELATIVE).read_text(encoding="utf-8"))
    if b2art.validate_json_schema(config, schema):
        raise AssertionError("frozen B7-C01 config no longer validates")
    return config


def recorded_metadata() -> dict:
    config = frozen_candidate_config()
    campaign = json.loads((ROOT / c01.CAMPAIGN_RELATIVE).read_text(encoding="utf-8"))
    result = json.loads((ROOT / "docs/gates/b7/evidence/B7_C01_TRAIN_RESULT_2026-07-22.json").read_text(encoding="utf-8"))
    freeze = json.loads((ROOT / "docs/gates/b7/evidence/B7_C01_EXECUTION_FREEZE_2026-07-22.json").read_text(encoding="utf-8"))
    artifacts = {f"bars/{symbol}_15m.csv": {
        "relative_path": f"bars/{symbol}_15m.csv",
        "byte_size": freeze["dataset_artifact_sizes"][symbol],
        "sha256": freeze["dataset_artifact_hashes_from_manifest"][symbol],
    } for symbol in c01.EXECUTION_ORDER}
    return {
        "config": config,
        "campaign": campaign,
        "config_file_sha256": result["candidate_config_file_sha256"],
        "config_canonical_sha256": result["candidate_config_canonical_sha256"],
        "campaign_file_sha256": result["campaign_config_file_sha256_at_execution"],
        "campaign_canonical_sha256": result["campaign_config_canonical_sha256_at_execution"],
        "dataset_id": result["dataset_id"],
        "analytic_manifest_sha256": result["dataset_manifest_sha256"],
        "artifact_inventory": artifacts,
        "train_start_ms": result["train_start_ms"],
        "train_end_ms_exclusive": result["train_end_ms_exclusive"],
        "train_bars_per_symbol": result["train_bars_per_symbol"],
    }


def synthetic_rows(*, symbol: str = "BTCUSDT", side: str = "LONG",
                   repeated: bool = False) -> list[dict]:
    count = 96
    start = 1_768_780_800_000  # 2026-01-19T00:00:00Z
    closes = [100.0] * count
    highs = [100.1] * count
    lows = [99.9] * count

    def long_setup(index: int, base_index: int, pullback_index: int) -> None:
        closes[base_index] = 100.0
        closes[pullback_index] = 103.0
        closes[index - 4] = 102.8
        closes[index - 3] = 102.6
        closes[index - 2] = 102.5
        closes[index - 1] = 102.4
        highs[index - 1] = 102.5
        lows[index - 1] = 102.2
        closes[index] = 103.0
        highs[index] = 103.1
        lows[index] = 102.8

    def short_setup(index: int, base_index: int, pullback_index: int) -> None:
        closes[base_index] = 100.0
        closes[pullback_index] = 97.0
        closes[index - 4] = 97.2
        closes[index - 3] = 97.4
        closes[index - 2] = 97.5
        closes[index - 1] = 97.6
        highs[index - 1] = 97.8
        lows[index - 1] = 97.5
        closes[index] = 96.8
        highs[index] = 97.0
        lows[index] = 96.7

    if side == "LONG":
        long_setup(32, 0, 27)
        for index in range(33, 41):
            closes[index] = 103.0
            highs[index] = 103.1
            lows[index] = 102.9
        if repeated:
            long_setup(60, 28, 55)
            long_setup(80, 48, 75)
    elif side == "SHORT":
        short_setup(32, 0, 27)
        for index in range(33, 41):
            closes[index] = 97.0
            highs[index] = 97.1
            lows[index] = 96.9
    elif side != "NONE":
        raise ValueError(side)

    rows = []
    for index, close in enumerate(closes):
        opened = start + index * c01.INTERVAL_MS
        mark_open = close
        funding_events = []
        if index == 35:
            funding_events = [[opened + 1, "0.0001"]]
        rows.append({
            "symbol": symbol,
            "bar_open_ms": str(opened),
            "bar_close_ms": str(opened + c01.INTERVAL_MS - 1),
            "decision_time_ms": str(opened + c01.INTERVAL_MS),
            "open": str(close),
            "high": str(highs[index]),
            "low": str(lows[index]),
            "close": str(close),
            "volume": "10",
            "quote_volume": "1000",
            "trade_count": "10",
            "mark_open": str(mark_open),
            "mark_high": str(highs[index]),
            "mark_low": str(lows[index]),
            "mark_close": str(close),
            "index_open": str(close),
            "index_high": str(highs[index]),
            "index_low": str(lows[index]),
            "index_close": str(close),
            "basis_close": "0",
            "funding_rate_applied": funding_events[0][1] if funding_events else "0",
            "funding_event_count": str(len(funding_events)),
            "funding_events": json.dumps(funding_events, separators=(",", ":")),
            "source_bar_count": "15",
            "is_complete": "true",
            "split_label": "TRAIN",
        })
    return rows


def screen_summaries(*, entries: int = 20, days: int = 20,
                     gross: str = "0.01", base_net: str = "0.005",
                     adverse_net: str = "0.003", stress_net: str = "-0.02",
                     turnover: str = "40", drawdown: str = "0.02") -> dict:
    common = {
        "entries": entries,
        "active_utc_days": days,
        "gross_return": gross,
        "turnover": turnover,
        "max_drawdown": drawdown,
    }
    return {
        "BASE": {**common, "net_return": base_net},
        "ADVERSE": {**common, "net_return": adverse_net},
        "STRESS": {**common, "net_return": stress_net},
    }


class FrozenInputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.config = frozen_candidate_config()
        cls.campaign = json.loads(
            (ROOT / c01.CAMPAIGN_RELATIVE).read_text(encoding="utf-8"))

    def test_01_config_validates_and_file_hash_matches_campaign(self) -> None:
        digest = hashlib.sha256((ROOT / c01.CONFIG_RELATIVE).read_bytes()).hexdigest()
        self.assertEqual(digest, c01.EXPECTED_CONFIG_FILE_SHA256)
        self.assertEqual(self.campaign["candidates"][0]["config_sha256"], digest)
        self.assertEqual(len(c01._canonical_sha256(self.config)), 64)

    def test_02_consumed_campaign_rejects_preflight_and_rearm(self) -> None:
        with self.assertRaises(c01.ConfigError):
            c01.verify_dataset_metadata(root=ROOT)

    def test_03_parameter_mutation_fails_closed(self) -> None:
        altered = copy.deepcopy(self.config)
        altered["frozen_parameters"]["slow_return_absolute_threshold"] = "0.019"
        with self.assertRaises(c01.ConfigError):
            c01._assert_frozen_contract(altered, self.campaign)

    def test_04_all_unsafe_authorizations_remain_false(self) -> None:
        auth = self.config["authorizations"]
        for name in ("validation_allowed", "test_allowed", "oos_allowed",
                     "testnet_allowed", "live_allowed", "real_orders_allowed",
                     "real_money_allowed"):
            self.assertFalse(auth[name])


class SignalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.config = frozen_candidate_config()

    def test_10_first_32_periods_remain_flat(self) -> None:
        result = c01.generate_targets(
            synthetic_rows(), symbol="BTCUSDT", config=self.config)
        self.assertEqual(result["targets"][:32], [0] * 32)
        self.assertTrue(all(row["features_ready"] == "false"
                            for row in result["signals"][:32]))

    def test_11_literal_long_formula_and_t_plus_one_fill(self) -> None:
        result = c01.generate_targets(
            synthetic_rows(side="LONG"), symbol="BTCUSDT", config=self.config)
        signal = result["signals"][32]
        self.assertEqual(signal["raw_signal"], "LONG")
        self.assertEqual(signal["requested_exposure"], 1)
        self.assertEqual(signal["executed_exposure"], 0)
        self.assertGreaterEqual(float(signal["slow_return"]), 0.020)
        self.assertLessEqual(float(signal["completed_pullback"]), -0.005)
        self.assertEqual(result["signals"][33]["executed_exposure"], 1)

    def test_12_literal_short_formula_is_symmetric(self) -> None:
        result = c01.generate_targets(
            synthetic_rows(side="SHORT"), symbol="BTCUSDT", config=self.config)
        signal = result["signals"][32]
        self.assertEqual(signal["raw_signal"], "SHORT")
        self.assertEqual(signal["requested_exposure"], -1)
        self.assertLessEqual(float(signal["slow_return"]), -0.020)
        self.assertGreaterEqual(float(signal["completed_pullback"]), 0.005)
        self.assertEqual(result["signals"][33]["executed_exposure"], -1)

    def test_13_holding_is_capped_at_eight_executed_bars(self) -> None:
        result = c01.generate_targets(
            synthetic_rows(), symbol="BTCUSDT", config=self.config)
        executed = [row["executed_exposure"] for row in result["signals"]]
        self.assertEqual(c01._holding_lengths(executed), [8])
        self.assertEqual(result["signals"][40]["reason"], "TIME_EXIT")
        self.assertEqual(result["signals"][41]["executed_exposure"], 0)

    def test_14_cooldown_32_and_one_entry_per_day(self) -> None:
        result = c01.generate_targets(
            synthetic_rows(repeated=True), symbol="BTCUSDT", config=self.config)
        self.assertEqual(result["signals"][60]["raw_signal"], "LONG")
        self.assertEqual(result["signals"][60]["reason"], "COOLDOWN_BLOCKED")
        self.assertEqual(result["signals"][80]["raw_signal"], "LONG")
        self.assertEqual(result["signals"][80]["reason"], "DAILY_LIMIT_BLOCKED")
        entries = sum(
            cur != 0 and prev == 0 for prev, cur in zip(
                [0] + [r["executed_exposure"] for r in result["signals"][:-1]],
                [r["executed_exposure"] for r in result["signals"]]))
        self.assertEqual(entries, 1)

    def test_15_no_flip_pyramid_or_addon(self) -> None:
        result = c01.generate_targets(
            synthetic_rows(), symbol="BTCUSDT", config=self.config)
        exposures = [row["executed_exposure"] for row in result["signals"]]
        self.assertTrue(set(exposures) <= {-1, 0, 1})
        self.assertFalse(any(prev * cur == -1
                             for prev, cur in zip(exposures, exposures[1:])))

    def test_16_forced_flat_at_2345_and_zero_overnight(self) -> None:
        result = c01.generate_targets(
            synthetic_rows(), symbol="BTCUSDT", config=self.config)
        final = result["signals"][95]
        self.assertTrue(backtester.is_forced_flat_bar(final["bar_open_ms"]))
        self.assertEqual(final["requested_exposure"], 0)
        self.assertEqual(final["executed_exposure"], 0)
        engine = backtester.run_backtest(
            synthetic_rows(), result["targets"], symbol="BTCUSDT",
            config=c01._scenario_engine_config(
                c01.b34ext.load_config_and_schema(ROOT)[0], self.config, "BASE"))
        self.assertEqual(engine["summary"]["overnight_positions"], 0)

    def test_17_btc_and_eth_use_identical_formula_and_parameters(self) -> None:
        btc = c01.generate_targets(
            synthetic_rows(symbol="BTCUSDT"), symbol="BTCUSDT", config=self.config)
        eth = c01.generate_targets(
            synthetic_rows(symbol="ETHUSDT"), symbol="ETHUSDT", config=self.config)
        self.assertEqual(btc["targets"], eth["targets"])
        self.assertEqual(
            [(r["raw_signal"], r["reason"]) for r in btc["signals"]],
            [(r["raw_signal"], r["reason"]) for r in eth["signals"]])

    def test_18_prefix_invariance_and_determinism(self) -> None:
        rows = synthetic_rows()
        full_a = c01.generate_targets(rows, symbol="BTCUSDT", config=self.config)
        full_b = c01.generate_targets(copy.deepcopy(rows), symbol="BTCUSDT",
                                      config=self.config)
        prefix = c01.generate_targets(rows[:64], symbol="BTCUSDT", config=self.config)
        self.assertEqual(full_a["targets"], full_b["targets"])
        self.assertEqual(full_a["csv_bytes"], full_b["csv_bytes"])
        self.assertEqual(full_a["targets"][:64], prefix["targets"])

    def test_19_non_train_rows_are_rejected(self) -> None:
        rows = synthetic_rows()
        rows[10]["split_label"] = "VALIDATION"
        with self.assertRaises(c01.IntegrityError):
            c01.generate_targets(rows, symbol="BTCUSDT", config=self.config)

    def test_20_feature_tampering_is_detected(self) -> None:
        rows = synthetic_rows()
        build = c01.generate_targets(rows, symbol="BTCUSDT", config=self.config)
        engine = backtester.run_backtest(
            rows, build["targets"], symbol="BTCUSDT",
            config=c01._scenario_engine_config(
                c01.b34ext.load_config_and_schema(ROOT)[0], self.config, "BASE"))
        build["signals"][32]["slow_return"] = "9"
        technical = c01.derive_technical_violations(
            build, engine["rows"], self.config)
        self.assertEqual(technical["feature_recomputation_violations"], 1)


class CostAndScreenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.config = frozen_candidate_config()
        cls.b34_config = c01.b34ext.load_config_and_schema(ROOT)[0]

    def test_30_frozen_cost_scenarios_preserve_targets(self) -> None:
        rows = synthetic_rows()
        build = c01.generate_targets(rows, symbol="BTCUSDT", config=self.config)
        results = {}
        for scenario in c01.SCENARIO_ORDER:
            results[scenario] = backtester.run_backtest(
                rows, build["targets"], symbol="BTCUSDT",
                config=c01._scenario_engine_config(
                    self.b34_config, self.config, scenario))
        vectors = [tuple(row["executed_exposure"] for row in results[s]["rows"])
                   for s in c01.SCENARIO_ORDER]
        self.assertEqual(vectors[0], vectors[1])
        self.assertEqual(vectors[0], vectors[2])
        self.assertGreater(
            float(results["BASE"]["summary"]["total_return_net"]),
            float(results["ADVERSE"]["summary"]["total_return_net"]))
        self.assertGreater(
            float(results["ADVERSE"]["summary"]["total_return_net"]),
            float(results["STRESS"]["summary"]["total_return_net"]))
        self.assertNotEqual(results["BASE"]["summary"]["funding_net"], "0")

    def test_31_technical_invalid_has_first_precedence(self) -> None:
        technical = c01.clean_technical_context()
        technical["causal_or_integrity_failures"] = 1
        screen = c01.evaluate_train_screen(
            screen_summaries(entries=0, days=0), self.config, technical, "a" * 40)
        self.assertEqual(screen["state"], "TECHNICALLY_INVALID")

    def test_32_insufficient_activity_has_second_precedence(self) -> None:
        screen = c01.evaluate_train_screen(
            screen_summaries(entries=19), self.config,
            c01.clean_technical_context(), "a" * 40)
        self.assertEqual(screen["state"], "TRAIN_INSUFFICIENT_ACTIVITY")

    def test_33_all_decisive_thresholds_pass(self) -> None:
        screen = c01.evaluate_train_screen(
            screen_summaries(), self.config, c01.clean_technical_context(), "a" * 40)
        self.assertEqual(screen["state"], "TRAIN_SCREEN_PASS")
        self.assertTrue(all(screen["threshold_evaluations"].values()))

    def test_34_gross_edge_is_required_and_stress_does_not_decide(self) -> None:
        fail = c01.evaluate_train_screen(
            screen_summaries(gross="-0.0001"), self.config,
            c01.clean_technical_context(), "a" * 40)
        self.assertEqual(fail["state"], "TRAIN_SCREEN_FAIL")
        passed = c01.evaluate_train_screen(
            screen_summaries(stress_net="-0.99"), self.config,
            c01.clean_technical_context(), "a" * 40)
        self.assertEqual(passed["state"], "TRAIN_SCREEN_PASS")

    def test_35_eth_cannot_change_btc_classification(self) -> None:
        btc = screen_summaries()
        result = c01.evaluate_train_screen(
            btc, self.config, c01.clean_technical_context(), "a" * 40)
        self.assertEqual(result["decisive_symbol"], "BTCUSDT")
        self.assertFalse(result["replication_decides"])


class ExactOnceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.metadata = recorded_metadata()

    def test_40_freeze_records_all_required_pins(self) -> None:
        freeze = c01.build_execution_freeze(
            self.metadata, "a" * 40, "2026-07-22T00:00:00Z")
        self.assertEqual(freeze["state"], "ARMED_NOT_EXECUTED")
        self.assertEqual(freeze["economic_split"], "TRAIN")
        self.assertEqual(freeze["symbols"], ["BTCUSDT", "ETHUSDT"])
        self.assertEqual(freeze["thresholds"], self.metadata["config"]["train_screen"])
        self.assertFalse(freeze["rerun_allowed"])

    def test_41_rearm_and_overwrite_are_rejected(self) -> None:
        freeze = c01.build_execution_freeze(
            self.metadata, "a" * 40, "2026-07-22T00:00:00Z")
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            first = c01.create_armed_runtime(output_root=output, freeze=freeze)
            self.assertEqual(first["control"]["state"], "ARMED_NOT_EXECUTED")
            with self.assertRaises(c01.ExactOnceError):
                c01.create_armed_runtime(output_root=output, freeze=freeze)

    def test_42_consumed_control_cannot_be_read_as_armed(self) -> None:
        freeze = c01.build_execution_freeze(
            self.metadata, "a" * 40, "2026-07-22T00:00:00Z")
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            value = c01.create_armed_runtime(output_root=output, freeze=freeze)
            control = copy.deepcopy(value["control"])
            control["state"] = "CONSUMED"
            b2art.atomic_replace_json(value["control_path"], control)
            with self.assertRaises(c01.ExactOnceError):
                c01._read_armed_runtime(output)


class ResultEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        evidence = ROOT / "docs/gates/b7/evidence"
        cls.result_path = evidence / "B7_C01_TRAIN_RESULT_2026-07-22.json"
        cls.freeze_path = evidence / "B7_C01_EXECUTION_FREEZE_2026-07-22.json"
        cls.ledger_path = evidence / "B7_C01_EXACT_ONCE_LEDGER_2026-07-22.json"
        cls.manifest_path = evidence / "B7_C01_CANDIDATE_MANIFEST_2026-07-22.json"
        cls.result = json.loads(cls.result_path.read_text(encoding="utf-8"))
        cls.freeze = json.loads(cls.freeze_path.read_text(encoding="utf-8"))
        cls.ledger = json.loads(cls.ledger_path.read_text(encoding="utf-8"))
        cls.manifest = json.loads(cls.manifest_path.read_text(encoding="utf-8"))

    def test_50_result_validates_against_fail_closed_schema(self) -> None:
        schema = json.loads((ROOT / c01.RESULT_SCHEMA_RELATIVE).read_text(encoding="utf-8"))
        self.assertEqual(b2art.validate_json_schema(self.result, schema), [])

    def test_51_exact_once_hash_chain_is_complete(self) -> None:
        self.assertEqual(self.ledger["state"], "CONSUMED")
        self.assertEqual(self.ledger["attempts_started"], 1)
        self.assertFalse(self.ledger["rerun_allowed"])
        self.assertEqual(self.ledger["execution_freeze_sha256"],
                         hashlib.sha256(self.freeze_path.read_bytes()).hexdigest())
        self.assertEqual(self.ledger["result_sha256"],
                         hashlib.sha256(self.result_path.read_bytes()).hexdigest())
        self.assertEqual(self.ledger["candidate_manifest_sha256"],
                         hashlib.sha256(self.manifest_path.read_bytes()).hexdigest())

    def test_52_result_is_the_single_failed_train_screen(self) -> None:
        self.assertEqual(self.result["final_state"], "TRAIN_SCREEN_FAIL")
        self.assertEqual(self.result["budget_consumed"], 1)
        self.assertEqual(self.result["next_authorized_scope"], "B7_C02_ONLY")
        self.assertTrue(self.result["threshold_evaluations"]["gross_return_gt_0"])
        self.assertTrue(self.result["threshold_evaluations"]["base_net_return_gt_0"])
        self.assertFalse(self.result["threshold_evaluations"]["adverse_net_return_gt_0"])
        self.assertEqual(self.result["reason_codes"], ["ADVERSE_NET_RETURN_GT_0"])

    def test_53_btc_decides_and_eth_cannot_rescue_or_reject(self) -> None:
        self.assertEqual(self.result["decisive_symbol"], "BTCUSDT")
        self.assertEqual(self.result["replication_symbol"], "ETHUSDT")
        self.assertFalse(self.result["replication_decides"])
        self.assertEqual(self.result["metrics"]["BTCUSDT"]["entries"], 30)
        self.assertEqual(self.result["metrics"]["ETHUSDT"]["entries"], 55)

    def test_54_reserved_and_external_scopes_remain_unconsumed(self) -> None:
        for key in ("validation_consumed", "test_consumed", "oos_consumed",
                    "testnet_used", "live_used", "real_orders_sent",
                    "real_money_used"):
            self.assertFalse(self.result[key])
        self.assertFalse(self.result["rerun_allowed"])
        self.assertFalse(self.result["overwrite_allowed"])

    def test_55_campaign_moves_only_to_c02_documentary_scope(self) -> None:
        campaign = json.loads((ROOT / c01.CAMPAIGN_RELATIVE).read_text(encoding="utf-8"))
        campaign_schema = json.loads((ROOT / c01.CAMPAIGN_SCHEMA_RELATIVE).read_text(encoding="utf-8"))
        self.assertEqual(b2art.validate_json_schema(campaign, campaign_schema), [])
        self.assertEqual(campaign["state"], "C01_CONSUMED_C02_ONLY")
        self.assertEqual(campaign["budget_consumed"], 1)
        self.assertEqual([item["execution_state"] for item in campaign["candidates"]],
                         ["CONSUMED_TRAIN_SCREEN_FAIL", "NOT_EXECUTED", "NOT_EXECUTED"])
        self.assertEqual(campaign["next_increment"]["next_authorized_scope"],
                         "B7_C02_ONLY")
        self.assertFalse((ROOT / "b5/b7_c02_shock_rejection.py").exists())
        self.assertFalse((ROOT / "b5/b7_c03_post_funding_unwind.py").exists())


if __name__ == "__main__":
    unittest.main()
