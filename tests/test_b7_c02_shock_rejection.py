from __future__ import annotations

import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from b2data import artifacts as b2art
from b34 import backtester
from b5 import b7_c02_shock_rejection as c02


ROOT = Path(__file__).resolve().parents[1]
START_MS = 1_768_780_800_000  # 2026-01-19T00:00:00Z, TRAIN, not a forced-flat bar


def frozen_candidate_config() -> dict:
    config = json.loads((ROOT / c02.CONFIG_RELATIVE).read_text(encoding="utf-8"))
    schema = json.loads((ROOT / c02.SCHEMA_RELATIVE).read_text(encoding="utf-8"))
    if b2art.validate_json_schema(config, schema):
        raise AssertionError("frozen B7-C02 config no longer validates")
    return config


def synthetic_metadata() -> dict:
    """Metadata shaped for freeze construction without touching market rows."""
    config = frozen_candidate_config()
    return {
        "config": config,
        "config_file_sha256": "b" * 64,
        "config_canonical_sha256": "c" * 64,
        "campaign_file_sha256": "d" * 64,
        "campaign_canonical_sha256": "e" * 64,
        "dataset_id": "b34_analytic_d2c50179e5ff5fcf61fa",
        "analytic_manifest_sha256": c02.EXPECTED_ANALYTIC_MANIFEST_SHA256,
        "artifact_inventory": {
            f"bars/{symbol}_15m.csv": {
                "relative_path": f"bars/{symbol}_15m.csv",
                "byte_size": 100,
                "sha256": "a" * 64,
            } for symbol in c02.EXECUTION_ORDER},
        "train_start_ms": 1_768_780_800_000,
        "train_end_ms_exclusive": 1_783_296_000_000,
        "train_bars_per_symbol": 16128,
    }


def _row(symbol: str, opened: int, o: str, h: str, l: str, c: str, v: str,
         funding: str | None = None) -> dict:
    events = [] if funding is None else [[opened + 1, funding]]
    return {
        "symbol": symbol,
        "bar_open_ms": str(opened),
        "bar_close_ms": str(opened + c02.INTERVAL_MS - 1),
        "decision_time_ms": str(opened + c02.INTERVAL_MS),
        "open": o,
        "high": h,
        "low": l,
        "close": c,
        "volume": v,
        "quote_volume": "1000",
        "trade_count": "10",
        "mark_open": o,
        "mark_high": h,
        "mark_low": l,
        "mark_close": c,
        "index_open": o,
        "index_high": h,
        "index_low": l,
        "index_close": c,
        "basis_close": "0",
        "funding_rate_applied": funding if funding is not None else "0",
        "funding_event_count": str(len(events)),
        "funding_events": json.dumps(events, separators=(",", ":")),
        "source_bar_count": "15",
        "is_complete": "true",
        "split_label": "TRAIN",
    }


# A liquidity-shock long candle: large range, sweeps below the recent low, deep
# lower wick, close near the high, volume above the prior median.
LONG_SHOCK = {"o": "100", "h": "100.2", "l": "98", "c": "100.1", "v": "20"}
# A short candle: large range, sweeps above the recent high, deep upper wick,
# close near the low, volume above the prior median.
SHORT_SHOCK = {"o": "100", "h": "102", "l": "99.9", "c": "99.95", "v": "20"}
BASE_BAR = {"o": "100", "h": "100.1", "l": "99.9", "c": "100", "v": "10"}


def series(*, symbol: str = "BTCUSDT", side: str = "LONG",
           repeated: bool = False) -> list[dict]:
    """96 contiguous TRAIN bars in one UTC day (index 95 == 23:45 forced flat)."""
    shocks: dict[int, dict] = {}
    template = LONG_SHOCK if side == "LONG" else SHORT_SHOCK if side == "SHORT" else None
    if template is not None:
        shocks[32] = template
        if repeated:
            shocks[45] = template
            shocks[60] = template
    elif side != "NONE":
        raise ValueError(side)
    rows = []
    for index in range(96):
        opened = START_MS + index * c02.INTERVAL_MS
        bar = shocks.get(index, BASE_BAR)
        funding = "0.0001" if index == 34 else None
        rows.append(_row(symbol, opened, bar["o"], bar["h"], bar["l"], bar["c"],
                         bar["v"], funding))
    return rows


def shock_case(*, symbol: str = "BTCUSDT", count: int = 40, shock_index: int = 32,
               base: dict | None = None, shock: dict | None = None,
               overrides: dict[int, dict] | None = None) -> list[dict]:
    base = {**BASE_BAR, **(base or {})}
    shock = {**LONG_SHOCK, **(shock or {})}
    overrides = overrides or {}
    rows = []
    for index in range(count):
        opened = START_MS + index * c02.INTERVAL_MS
        if index in overrides:
            bar = {**base, **overrides[index]}
        elif index == shock_index:
            bar = shock
        else:
            bar = base
        rows.append(_row(symbol, opened, bar["o"], bar["h"], bar["l"], bar["c"],
                         bar["v"]))
    return rows


def raw_at(rows: list[dict], index: int = 32, symbol: str = "BTCUSDT") -> str:
    build = c02.generate_targets(rows, symbol=symbol, config=frozen_candidate_config())
    return build["signals"][index]["raw_signal"]


def screen_summaries(*, entries: int = 20, days: int = 20, gross: str = "0.01",
                     base_net: str = "0.005", adverse_net: str = "0.003",
                     stress_net: str = "-0.02", turnover: str = "40",
                     drawdown: str = "0.02") -> dict:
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
            (ROOT / c02.CAMPAIGN_RELATIVE).read_text(encoding="utf-8"))

    def test_01_config_validates_and_file_hash_matches_campaign(self) -> None:
        digest = hashlib.sha256((ROOT / c02.CONFIG_RELATIVE).read_bytes()).hexdigest()
        self.assertEqual(digest, c02.EXPECTED_CONFIG_FILE_SHA256)
        by_id = {item["candidate_id"]: item for item in self.campaign["candidates"]}
        self.assertEqual(by_id["B7-C02"]["config_sha256"], digest)
        self.assertEqual(len(c02._canonical_sha256(self.config)), 64)

    def test_02_frozen_inputs_gate_tracks_campaign_state(self) -> None:
        # Robust across the C02-authorized and the C02-consumed campaign states.
        if self.campaign["state"] == "C01_CONSUMED_C02_ONLY":
            meta = c02.load_frozen_inputs(root=ROOT)
            self.assertEqual(meta["config_file_sha256"], c02.EXPECTED_CONFIG_FILE_SHA256)
        else:
            with self.assertRaises(c02.ConfigError):
                c02.load_frozen_inputs(root=ROOT)

    def test_03_parameter_mutation_fails_closed(self) -> None:
        altered = copy.deepcopy(self.config)
        altered["frozen_parameters"]["range_expansion_multiple"] = "2.4"
        with self.assertRaises(c02.ConfigError):
            c02._assert_frozen_contract(altered, self.campaign)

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

    def test_10_warmup_window_remains_flat(self) -> None:
        result = c02.generate_targets(series(), symbol="BTCUSDT", config=self.config)
        self.assertEqual(result["targets"][:32], [0] * 32)
        self.assertTrue(all(row["features_ready"] == "false"
                            for row in result["signals"][:32]))

    def test_11_literal_long_shock_and_t_plus_one_fill(self) -> None:
        result = c02.generate_targets(series(side="LONG"), symbol="BTCUSDT",
                                      config=self.config)
        signal = result["signals"][32]
        self.assertEqual(signal["raw_signal"], "LONG")
        self.assertEqual(signal["requested_exposure"], 1)
        self.assertEqual(signal["executed_exposure"], 0)
        self.assertEqual(signal["range_expansion_ok"], "true")
        self.assertEqual(signal["swept_low"], "true")
        self.assertGreaterEqual(float(signal["lower_wick_ratio"]), 0.60)
        self.assertGreaterEqual(float(signal["close_location"]), 0.75)
        self.assertEqual(signal["volume_ok"], "true")
        self.assertEqual(result["signals"][33]["executed_exposure"], 1)

    def test_12_literal_short_shock_is_symmetric(self) -> None:
        result = c02.generate_targets(series(side="SHORT"), symbol="BTCUSDT",
                                      config=self.config)
        signal = result["signals"][32]
        self.assertEqual(signal["raw_signal"], "SHORT")
        self.assertEqual(signal["requested_exposure"], -1)
        self.assertEqual(signal["swept_high"], "true")
        self.assertGreaterEqual(float(signal["upper_wick_ratio"]), 0.60)
        self.assertLessEqual(float(signal["close_location"]), 0.25)
        self.assertEqual(result["signals"][33]["executed_exposure"], -1)

    def test_13_range_expansion_is_required(self) -> None:
        # Raise the baseline range so 2.5x median exceeds the shock range fraction.
        self.assertEqual(
            raw_at(shock_case(base={"h": "101", "l": "99"})), "NONE")

    def test_14_downside_sweep_is_causal_over_recent_four_bars(self) -> None:
        # A deeper low one bar earlier removes the new-low sweep at t.
        rows = shock_case(overrides={31: {"h": "100.1", "l": "97", "c": "100"}})
        self.assertEqual(raw_at(rows, 32), "NONE")
        self.assertEqual(raw_at(shock_case(), 32), "LONG")

    def test_15_rejection_wick_is_required(self) -> None:
        # Body sits near the low: sweep and close location hold, wick fails.
        self.assertEqual(
            raw_at(shock_case(shock={"o": "98.5", "h": "100.2", "l": "98",
                                     "c": "100.1", "v": "20"})), "NONE")

    def test_16_close_location_is_required(self) -> None:
        # Deep lower wick but close only mid-range fails the long close rule.
        self.assertEqual(
            raw_at(shock_case(shock={"o": "100", "h": "100.2", "l": "98",
                                     "c": "99.5", "v": "20"})), "NONE")

    def test_17_volume_condition_is_causal(self) -> None:
        # Volume below the prior 32-bar median rejects the shock.
        self.assertEqual(raw_at(shock_case(shock={**LONG_SHOCK, "v": "5"})), "NONE")
        self.assertEqual(
            raw_at(shock_case(base={"v": "100"}, shock={**LONG_SHOCK, "v": "20"})),
            "NONE")

    def test_18_holding_is_capped_at_two_executed_bars(self) -> None:
        result = c02.generate_targets(series(), symbol="BTCUSDT", config=self.config)
        executed = [row["executed_exposure"] for row in result["signals"]]
        self.assertEqual(c02._holding_lengths(executed), [2])
        self.assertEqual(result["signals"][34]["reason"], "TIME_EXIT")
        self.assertEqual(result["signals"][35]["executed_exposure"], 0)

    def test_19_cooldown_16_and_one_entry_per_day(self) -> None:
        result = c02.generate_targets(series(repeated=True), symbol="BTCUSDT",
                                      config=self.config)
        self.assertEqual(result["signals"][45]["raw_signal"], "LONG")
        self.assertEqual(result["signals"][45]["reason"], "COOLDOWN_BLOCKED")
        self.assertEqual(result["signals"][60]["raw_signal"], "LONG")
        self.assertEqual(result["signals"][60]["reason"], "DAILY_LIMIT_BLOCKED")
        entries = sum(
            cur != 0 and prev == 0 for prev, cur in zip(
                [0] + [r["executed_exposure"] for r in result["signals"][:-1]],
                [r["executed_exposure"] for r in result["signals"]]))
        self.assertEqual(entries, 1)

    def test_20_no_flip_pyramid_or_addon(self) -> None:
        result = c02.generate_targets(series(), symbol="BTCUSDT", config=self.config)
        exposures = [row["executed_exposure"] for row in result["signals"]]
        self.assertTrue(set(exposures) <= {-1, 0, 1})
        self.assertFalse(any(prev * cur == -1
                             for prev, cur in zip(exposures, exposures[1:])))

    def test_21_forced_flat_at_2345_and_zero_overnight(self) -> None:
        result = c02.generate_targets(series(), symbol="BTCUSDT", config=self.config)
        final = result["signals"][95]
        self.assertTrue(backtester.is_forced_flat_bar(final["bar_open_ms"]))
        self.assertEqual(final["requested_exposure"], 0)
        self.assertEqual(final["executed_exposure"], 0)
        engine = backtester.run_backtest(
            series(), result["targets"], symbol="BTCUSDT",
            config=c02._scenario_engine_config(
                c02.b34ext.load_config_and_schema(ROOT)[0], self.config, "BASE"))
        self.assertEqual(engine["summary"]["overnight_positions"], 0)

    def test_22_btc_and_eth_use_identical_formula_and_parameters(self) -> None:
        btc = c02.generate_targets(series(symbol="BTCUSDT"), symbol="BTCUSDT",
                                   config=self.config)
        eth = c02.generate_targets(series(symbol="ETHUSDT"), symbol="ETHUSDT",
                                   config=self.config)
        self.assertEqual(btc["targets"], eth["targets"])
        self.assertEqual(
            [(r["raw_signal"], r["reason"]) for r in btc["signals"]],
            [(r["raw_signal"], r["reason"]) for r in eth["signals"]])

    def test_23_prefix_invariance_and_determinism(self) -> None:
        rows = series()
        full_a = c02.generate_targets(rows, symbol="BTCUSDT", config=self.config)
        full_b = c02.generate_targets(copy.deepcopy(rows), symbol="BTCUSDT",
                                      config=self.config)
        prefix = c02.generate_targets(rows[:64], symbol="BTCUSDT", config=self.config)
        self.assertEqual(full_a["targets"], full_b["targets"])
        self.assertEqual(full_a["csv_bytes"], full_b["csv_bytes"])
        self.assertEqual(full_a["targets"][:64], prefix["targets"])

    def test_24_non_train_rows_are_rejected(self) -> None:
        rows = series()
        rows[10]["split_label"] = "VALIDATION"
        with self.assertRaises(c02.IntegrityError):
            c02.generate_targets(rows, symbol="BTCUSDT", config=self.config)

    def test_25_feature_tampering_is_detected(self) -> None:
        rows = series()
        build = c02.generate_targets(rows, symbol="BTCUSDT", config=self.config)
        engine = backtester.run_backtest(
            rows, build["targets"], symbol="BTCUSDT",
            config=c02._scenario_engine_config(
                c02.b34ext.load_config_and_schema(ROOT)[0], self.config, "BASE"))
        build["signals"][32]["close_location"] = "9"
        technical = c02.derive_technical_violations(build, engine["rows"], self.config)
        self.assertEqual(technical["feature_recomputation_violations"], 1)

    def test_26_zero_range_bar_is_neutral(self) -> None:
        # A flat candle (range zero) can never be a shock.
        rows = shock_case(shock={"o": "100", "h": "100", "l": "100",
                                 "c": "100", "v": "20"})
        signal = c02.generate_targets(
            rows, symbol="BTCUSDT", config=self.config)["signals"][32]
        self.assertEqual(signal["raw_signal"], "NONE")
        self.assertEqual(signal["lower_wick_ratio"], "")


class CostAndScreenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.config = frozen_candidate_config()
        cls.b34_config = c02.b34ext.load_config_and_schema(ROOT)[0]

    def test_30_frozen_cost_scenarios_preserve_targets(self) -> None:
        rows = series()
        build = c02.generate_targets(rows, symbol="BTCUSDT", config=self.config)
        results = {}
        for scenario in c02.SCENARIO_ORDER:
            results[scenario] = backtester.run_backtest(
                rows, build["targets"], symbol="BTCUSDT",
                config=c02._scenario_engine_config(
                    self.b34_config, self.config, scenario))
        vectors = [tuple(row["executed_exposure"] for row in results[s]["rows"])
                   for s in c02.SCENARIO_ORDER]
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
        technical = c02.clean_technical_context()
        technical["causal_or_integrity_failures"] = 1
        screen = c02.evaluate_train_screen(
            screen_summaries(entries=0, days=0), self.config, technical, "a" * 40)
        self.assertEqual(screen["state"], "TECHNICALLY_INVALID")

    def test_32_insufficient_activity_has_second_precedence(self) -> None:
        screen = c02.evaluate_train_screen(
            screen_summaries(entries=19), self.config,
            c02.clean_technical_context(), "a" * 40)
        self.assertEqual(screen["state"], "TRAIN_INSUFFICIENT_ACTIVITY")

    def test_33_all_decisive_thresholds_pass(self) -> None:
        screen = c02.evaluate_train_screen(
            screen_summaries(), self.config, c02.clean_technical_context(), "a" * 40)
        self.assertEqual(screen["state"], "TRAIN_SCREEN_PASS")
        self.assertTrue(all(screen["threshold_evaluations"].values()))

    def test_34_gross_edge_is_required_and_stress_does_not_decide(self) -> None:
        fail = c02.evaluate_train_screen(
            screen_summaries(gross="-0.0001"), self.config,
            c02.clean_technical_context(), "a" * 40)
        self.assertEqual(fail["state"], "TRAIN_SCREEN_FAIL")
        passed = c02.evaluate_train_screen(
            screen_summaries(stress_net="-0.99"), self.config,
            c02.clean_technical_context(), "a" * 40)
        self.assertEqual(passed["state"], "TRAIN_SCREEN_PASS")

    def test_35_next_scope_maps_state_without_opening_validation(self) -> None:
        self.assertEqual(c02._next_authorized_scope("TRAIN_SCREEN_PASS"),
                         "HUMAN_REVIEW_BEFORE_VALIDATION")
        self.assertEqual(c02._next_authorized_scope("TRAIN_SCREEN_FAIL"), "B7_C03_ONLY")
        self.assertEqual(c02._next_authorized_scope("TRAIN_INSUFFICIENT_ACTIVITY"),
                         "B7_C03_ONLY")
        self.assertEqual(c02._next_authorized_scope("TECHNICALLY_INVALID"),
                         "HUMAN_REVIEW_TECHNICALLY_INVALID")


class ExactOnceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.metadata = synthetic_metadata()

    def test_40_freeze_records_all_required_pins(self) -> None:
        freeze = c02.build_execution_freeze(
            self.metadata, "a" * 40, "2026-07-22T00:00:00Z")
        self.assertEqual(freeze["state"], "ARMED_NOT_EXECUTED")
        self.assertEqual(freeze["slot"], "2/3")
        self.assertEqual(freeze["economic_split"], "TRAIN")
        self.assertEqual(freeze["symbols"], ["BTCUSDT", "ETHUSDT"])
        self.assertEqual(freeze["thresholds"], self.metadata["config"]["train_screen"])
        self.assertFalse(freeze["rerun_allowed"])

    def test_41_rearm_and_overwrite_are_rejected(self) -> None:
        freeze = c02.build_execution_freeze(
            self.metadata, "a" * 40, "2026-07-22T00:00:00Z")
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            first = c02.create_armed_runtime(output_root=output, freeze=freeze)
            self.assertEqual(first["control"]["state"], "ARMED_NOT_EXECUTED")
            with self.assertRaises(c02.ExactOnceError):
                c02.create_armed_runtime(output_root=output, freeze=freeze)

    def test_42_consumed_control_cannot_be_read_as_armed(self) -> None:
        freeze = c02.build_execution_freeze(
            self.metadata, "a" * 40, "2026-07-22T00:00:00Z")
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            value = c02.create_armed_runtime(output_root=output, freeze=freeze)
            control = copy.deepcopy(value["control"])
            control["state"] = "CONSUMED"
            b2art.atomic_replace_json(value["control_path"], control)
            with self.assertRaises(c02.ExactOnceError):
                c02._read_armed_runtime(output)


class ResultEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        evidence = ROOT / "docs/gates/b7/evidence"
        cls.result_path = evidence / "B7_C02_TRAIN_RESULT_2026-07-22.json"
        cls.freeze_path = evidence / "B7_C02_EXECUTION_FREEZE_2026-07-22.json"
        cls.ledger_path = evidence / "B7_C02_EXACT_ONCE_LEDGER_2026-07-22.json"
        cls.manifest_path = evidence / "B7_C02_CANDIDATE_MANIFEST_2026-07-22.json"
        cls.result = json.loads(cls.result_path.read_text(encoding="utf-8"))
        cls.ledger = json.loads(cls.ledger_path.read_text(encoding="utf-8"))
        cls.manifest = json.loads(cls.manifest_path.read_text(encoding="utf-8"))

    def test_50_result_validates_against_fail_closed_schema(self) -> None:
        schema = json.loads((ROOT / c02.RESULT_SCHEMA_RELATIVE).read_text(encoding="utf-8"))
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
        self.assertEqual(self.result["slot"], "2/3")
        self.assertEqual(self.result["budget_consumed"], 2)
        self.assertEqual(self.result["next_authorized_scope"], "B7_C03_ONLY")
        self.assertEqual(self.result["execution_commit_sha"],
                         "5d14b212ecae02d109a561baab9258b374b1cab7")
        self.assertTrue(self.result["threshold_evaluations"]["gross_return_gt_0"])
        self.assertFalse(self.result["threshold_evaluations"]["base_net_return_gt_0"])
        self.assertFalse(self.result["threshold_evaluations"]["adverse_net_return_gt_0"])
        self.assertEqual(self.result["reason_codes"],
                         ["BASE_NET_RETURN_GT_0", "ADVERSE_NET_RETURN_GT_0"])

    def test_53_btc_decides_and_eth_cannot_rescue_or_reject(self) -> None:
        self.assertEqual(self.result["decisive_symbol"], "BTCUSDT")
        self.assertEqual(self.result["replication_symbol"], "ETHUSDT")
        self.assertFalse(self.result["replication_decides"])
        self.assertEqual(self.result["metrics"]["BTCUSDT"]["entries"], 42)
        self.assertEqual(self.result["metrics"]["ETHUSDT"]["entries"], 43)
        self.assertEqual(self.result["metrics"]["BTCUSDT"]["maximum_holding_bars"], 2)

    def test_54_reserved_and_external_scopes_remain_unconsumed(self) -> None:
        for key in ("validation_consumed", "test_consumed", "oos_consumed",
                    "testnet_used", "live_used", "real_orders_sent",
                    "real_money_used"):
            self.assertFalse(self.result[key])
        self.assertFalse(self.result["rerun_allowed"])
        self.assertFalse(self.result["overwrite_allowed"])

    def test_55_c02_remains_consumed_train_screen_fail_in_campaign(self) -> None:
        # C02 is slot 2 of a campaign that later consumed C03 and closed; this
        # guard asserts C02's own frozen consumption, not the transient post-C02
        # campaign scope (which has since advanced/closed).
        campaign = json.loads((ROOT / c02.CAMPAIGN_RELATIVE).read_text(encoding="utf-8"))
        campaign_schema = json.loads(
            (ROOT / c02.CAMPAIGN_SCHEMA_RELATIVE).read_text(encoding="utf-8"))
        self.assertEqual(b2art.validate_json_schema(campaign, campaign_schema), [])
        by_id = {item["candidate_id"]: item for item in campaign["candidates"]}
        self.assertEqual(by_id["B7-C02"]["execution_state"], "CONSUMED_TRAIN_SCREEN_FAIL")
        self.assertGreaterEqual(campaign["budget_consumed"], 2)
        self.assertEqual(self.manifest["train_screen_state"], "TRAIN_SCREEN_FAIL")


if __name__ == "__main__":
    unittest.main()
