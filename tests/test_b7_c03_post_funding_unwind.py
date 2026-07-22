from __future__ import annotations

import copy
import hashlib
import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from b2data import artifacts as b2art
from b34 import analytic, backtester
from b5 import b7_c03_post_funding_unwind as c03


ROOT = Path(__file__).resolve().parents[1]
START_MS = 1_768_780_800_000  # 2026-01-19T00:00:00Z, TRAIN, not a forced-flat bar


def frozen_candidate_config() -> dict:
    config = json.loads((ROOT / c03.CONFIG_RELATIVE).read_text(encoding="utf-8"))
    schema = json.loads((ROOT / c03.SCHEMA_RELATIVE).read_text(encoding="utf-8"))
    if b2art.validate_json_schema(config, schema):
        raise AssertionError("frozen B7-C03 config no longer validates")
    return config


def synthetic_metadata() -> dict:
    config = frozen_candidate_config()
    return {
        "config": config,
        "config_file_sha256": "b" * 64,
        "config_canonical_sha256": "c" * 64,
        "campaign_file_sha256": "d" * 64,
        "campaign_canonical_sha256": "e" * 64,
        "dataset_id": "b34_analytic_d2c50179e5ff5fcf61fa",
        "analytic_manifest_sha256": c03.EXPECTED_ANALYTIC_MANIFEST_SHA256,
        "artifact_inventory": {
            f"bars/{symbol}_15m.csv": {
                "relative_path": f"bars/{symbol}_15m.csv",
                "byte_size": 100,
                "sha256": "a" * 64,
            } for symbol in c03.EXECUTION_ORDER},
        "train_start_ms": 1_768_780_800_000,
        "train_end_ms_exclusive": 1_783_296_000_000,
        "train_bars_per_symbol": 16128,
    }


def _row(symbol: str, opened: int, *, basis: str = "0", event=None,
         mark_open: str = "100", mark_close: str = "100") -> dict:
    if event is None:
        events: list = []
    elif isinstance(event, str):
        events = [[opened + 1, event]]
    else:
        events = [[opened + 1 + k, rate] for k, rate in enumerate(event)]
    applied = analytic.decimal_text(
        sum((Decimal(pair[1]) for pair in events), Decimal("0")))
    return {
        "symbol": symbol,
        "bar_open_ms": str(opened),
        "bar_close_ms": str(opened + c03.INTERVAL_MS - 1),
        "decision_time_ms": str(opened + c03.INTERVAL_MS),
        "open": mark_open,
        "high": mark_open,
        "low": mark_open,
        "close": mark_close,
        "volume": "10",
        "quote_volume": "1000",
        "trade_count": "10",
        "mark_open": mark_open,
        "mark_high": mark_open,
        "mark_low": mark_close,
        "mark_close": mark_close,
        "index_open": "100",
        "index_high": "100",
        "index_low": "100",
        "index_close": "100",
        "basis_close": basis,
        "funding_rate_applied": applied,
        "funding_event_count": str(len(events)),
        "funding_events": json.dumps(events, separators=(",", ":")),
        "source_bar_count": "15",
        "is_complete": "true",
        "split_label": "TRAIN",
    }


def build_rows(n: int, *, events: dict | None = None, basis: dict | None = None,
               marks: dict | None = None, symbol: str = "BTCUSDT") -> list[dict]:
    events = events or {}
    basis = basis or {}
    marks = marks or {}
    rows = []
    for i in range(n):
        opened = START_MS + i * c03.INTERVAL_MS
        mo, mc = marks.get(i, ("100", "100"))
        rows.append(_row(symbol, opened, basis=basis.get(i, "0"),
                         event=events.get(i), mark_open=mo, mark_close=mc))
    return rows


def signal_case(*, test_rate: str, test_basis: str, warmup: list[str] | None = None,
                test_index: int = 32, symbol: str = "BTCUSDT") -> list[dict]:
    warmup = warmup if warmup is not None else ["0.001"] * 32
    events = {i: warmup[i] for i in range(len(warmup))}
    events[test_index] = test_rate
    basis = {test_index: test_basis}
    return build_rows(test_index + 1, events=events, basis=basis, symbol=symbol)


def raw_at(rows: list[dict], index: int, symbol: str = "BTCUSDT") -> str:
    build = c03.generate_targets(rows, symbol=symbol, config=frozen_candidate_config())
    return build["signals"][index]["raw_signal"]


def day_series(*, symbol: str = "BTCUSDT") -> list[dict]:
    """96 bars in one UTC day: one long entry, then blocked repeats."""
    events = {i: "0.001" for i in range(32)}          # warmup, basis 0
    events[32] = "-0.01"                               # extreme long trigger
    events[50] = "-0.01"                               # blocked by cooldown
    events[75] = "-0.01"                               # blocked by daily cap
    basis = {i: "-0.001" for i in range(32, 37)}       # entry + hold stay crowded
    basis[50] = "-0.001"
    basis[75] = "-0.001"
    return build_rows(96, events=events, basis=basis, symbol=symbol)


def cost_series(*, symbol: str = "BTCUSDT") -> list[dict]:
    events = {i: "0.001" for i in range(32)}
    events[32] = "-0.01"          # long trigger
    events[34] = "0.0001"         # small settlement during the hold -> funding cashflow
    basis = {i: "-0.001" for i in range(32, 37)}
    return build_rows(40, events=events, basis=basis, symbol=symbol)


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
            (ROOT / c03.CAMPAIGN_RELATIVE).read_text(encoding="utf-8"))

    def test_01_config_validates_and_file_hash_matches_campaign(self) -> None:
        digest = hashlib.sha256((ROOT / c03.CONFIG_RELATIVE).read_bytes()).hexdigest()
        self.assertEqual(digest, c03.EXPECTED_CONFIG_FILE_SHA256)
        by_id = {item["candidate_id"]: item for item in self.campaign["candidates"]}
        self.assertEqual(by_id["B7-C03"]["config_sha256"], digest)
        self.assertEqual(len(c03._canonical_sha256(self.config)), 64)

    def test_02_frozen_inputs_gate_tracks_campaign_state(self) -> None:
        if self.campaign["state"] == "C02_CONSUMED_C03_ONLY":
            meta = c03.load_frozen_inputs(root=ROOT)
            self.assertEqual(meta["config_file_sha256"], c03.EXPECTED_CONFIG_FILE_SHA256)
        else:
            with self.assertRaises(c03.ConfigError):
                c03.load_frozen_inputs(root=ROOT)

    def test_03_parameter_mutation_fails_closed(self) -> None:
        altered = copy.deepcopy(self.config)
        altered["frozen_parameters"]["tail_quantile"] = "0.89"
        with self.assertRaises(c03.ConfigError):
            c03._assert_frozen_contract(altered, self.campaign)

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

    def test_10_pre_history_bars_remain_flat(self) -> None:
        rows = signal_case(test_rate="-0.01", test_basis="-0.001")
        build = c03.generate_targets(rows, symbol="BTCUSDT", config=self.config)
        self.assertEqual(build["targets"][:32], [0] * 32)
        self.assertTrue(all(row["features_ready"] == "false"
                            for row in build["signals"][:32]))

    def test_11_literal_long_setup_and_t_plus_one_fill(self) -> None:
        events = {i: "0.001" for i in range(32)}
        events[32] = "-0.01"
        rows = build_rows(34, events=events, basis={32: "-0.001", 33: "-0.001"})
        build = c03.generate_targets(rows, symbol="BTCUSDT", config=self.config)
        signal = build["signals"][32]
        self.assertEqual(signal["raw_signal"], "LONG")
        self.assertEqual(signal["requested_exposure"], 1)
        self.assertEqual(signal["executed_exposure"], 0)
        self.assertEqual(signal["features_ready"], "true")
        self.assertEqual(signal["exceeds_tail"], "true")
        self.assertEqual(build["signals"][33]["executed_exposure"], 1)

    def test_12_literal_short_setup_is_symmetric(self) -> None:
        rows = signal_case(test_rate="0.01", test_basis="0.001")
        self.assertEqual(raw_at(rows, 32), "SHORT")

    def test_13_same_sign_basis_is_required(self) -> None:
        # Extreme negative rate but positive basis: signs disagree -> flat.
        self.assertEqual(raw_at(signal_case(test_rate="-0.01", test_basis="0.001"), 32),
                         "NONE")
        self.assertEqual(raw_at(signal_case(test_rate="0.01", test_basis="-0.001"), 32),
                         "NONE")
        self.assertEqual(raw_at(signal_case(test_rate="-0.01", test_basis="0"), 32),
                         "NONE")

    def test_14_strict_exceedance_over_tail(self) -> None:
        warmup = ["0.005"] * 32
        self.assertEqual(
            raw_at(signal_case(test_rate="-0.005", test_basis="-0.001", warmup=warmup), 32),
            "NONE")  # equal to tail is not strictly greater
        self.assertEqual(
            raw_at(signal_case(test_rate="-0.0051", test_basis="-0.001", warmup=warmup), 32),
            "LONG")

    def test_15_nearest_rank_ceil_uses_29th_of_32(self) -> None:
        warmup = [f"0.{i:03d}" for i in range(1, 33)]  # 0.001 .. 0.032, tail=0.029
        signal = c03.generate_targets(
            signal_case(test_rate="-0.030", test_basis="-0.001", warmup=warmup),
            symbol="BTCUSDT", config=self.config)["signals"][32]
        self.assertEqual(signal["tail_threshold"], "0.029")
        self.assertEqual(signal["raw_signal"], "LONG")
        self.assertEqual(
            raw_at(signal_case(test_rate="-0.029", test_basis="-0.001", warmup=warmup), 32),
            "NONE")
        self.assertEqual(
            raw_at(signal_case(test_rate="-0.028", test_basis="-0.001", warmup=warmup), 32),
            "NONE")

    def test_16_requires_exactly_32_prior_events(self) -> None:
        short = signal_case(test_rate="-0.01", test_basis="-0.001",
                            warmup=["0.001"] * 31, test_index=31)
        self.assertEqual(raw_at(short, 31), "NONE")  # only 31 prior events
        full = signal_case(test_rate="-0.01", test_basis="-0.001")
        self.assertEqual(raw_at(full, 32), "LONG")   # 32 prior events

    def test_17_only_single_event_bars_are_eligible(self) -> None:
        no_event = signal_case(test_rate="-0.01", test_basis="-0.001")
        no_event[32] = _row("BTCUSDT", START_MS + 32 * c03.INTERVAL_MS, basis="-0.001")
        self.assertEqual(raw_at(no_event, 32), "NONE")  # count == 0
        multi = signal_case(test_rate="-0.01", test_basis="-0.001")
        multi[32] = _row("BTCUSDT", START_MS + 32 * c03.INTERVAL_MS, basis="-0.001",
                         event=["-0.01", "-0.02"])
        self.assertEqual(raw_at(multi, 32), "NONE")     # count == 2

    def test_18_holding_is_capped_at_four_executed_bars(self) -> None:
        build = c03.generate_targets(day_series(), symbol="BTCUSDT", config=self.config)
        executed = [row["executed_exposure"] for row in build["signals"]]
        self.assertEqual(c03._holding_lengths(executed), [4])
        self.assertEqual(build["signals"][36]["reason"], "TIME_EXIT")
        self.assertEqual(build["signals"][37]["executed_exposure"], 0)

    def test_19_basis_convergence_exit(self) -> None:
        events = {i: "0.001" for i in range(32)}
        events[32] = "-0.01"
        basis = {32: "-0.001", 33: "-0.001", 34: "0.0005"}  # flips non-negative at 34
        rows = build_rows(40, events=events, basis=basis)
        build = c03.generate_targets(rows, symbol="BTCUSDT", config=self.config)
        self.assertEqual(build["signals"][34]["reason"], "BASIS_CONVERGENCE_EXIT")
        self.assertEqual(build["signals"][35]["executed_exposure"], 0)
        self.assertEqual(c03._holding_lengths(
            [r["executed_exposure"] for r in build["signals"]]), [2])

    def test_20_cooldown_32_and_one_entry_per_day(self) -> None:
        build = c03.generate_targets(day_series(), symbol="BTCUSDT", config=self.config)
        self.assertEqual(build["signals"][50]["raw_signal"], "LONG")
        self.assertEqual(build["signals"][50]["reason"], "COOLDOWN_BLOCKED")
        self.assertEqual(build["signals"][75]["raw_signal"], "LONG")
        self.assertEqual(build["signals"][75]["reason"], "DAILY_LIMIT_BLOCKED")
        entries = sum(
            cur != 0 and prev == 0 for prev, cur in zip(
                [0] + [r["executed_exposure"] for r in build["signals"][:-1]],
                [r["executed_exposure"] for r in build["signals"]]))
        self.assertEqual(entries, 1)

    def test_21_no_flip_pyramid_or_addon(self) -> None:
        exposures = [row["executed_exposure"] for row in c03.generate_targets(
            day_series(), symbol="BTCUSDT", config=self.config)["signals"]]
        self.assertTrue(set(exposures) <= {-1, 0, 1})
        self.assertFalse(any(prev * cur == -1
                             for prev, cur in zip(exposures, exposures[1:])))

    def test_22_forced_flat_at_2345_and_zero_overnight(self) -> None:
        build = c03.generate_targets(day_series(), symbol="BTCUSDT", config=self.config)
        final = build["signals"][95]
        self.assertTrue(backtester.is_forced_flat_bar(final["bar_open_ms"]))
        self.assertEqual(final["executed_exposure"], 0)
        engine = backtester.run_backtest(
            day_series(), build["targets"], symbol="BTCUSDT",
            config=c03._scenario_engine_config(
                c03.b34ext.load_config_and_schema(ROOT)[0], self.config, "BASE"))
        self.assertEqual(engine["summary"]["overnight_positions"], 0)

    def test_23_btc_and_eth_use_identical_formula_and_parameters(self) -> None:
        btc = c03.generate_targets(day_series(symbol="BTCUSDT"), symbol="BTCUSDT",
                                   config=self.config)
        eth = c03.generate_targets(day_series(symbol="ETHUSDT"), symbol="ETHUSDT",
                                   config=self.config)
        self.assertEqual(btc["targets"], eth["targets"])
        self.assertEqual([(r["raw_signal"], r["reason"]) for r in btc["signals"]],
                         [(r["raw_signal"], r["reason"]) for r in eth["signals"]])

    def test_24_prefix_invariance_and_determinism(self) -> None:
        rows = day_series()
        full_a = c03.generate_targets(rows, symbol="BTCUSDT", config=self.config)
        full_b = c03.generate_targets(copy.deepcopy(rows), symbol="BTCUSDT",
                                      config=self.config)
        prefix = c03.generate_targets(rows[:64], symbol="BTCUSDT", config=self.config)
        self.assertEqual(full_a["targets"], full_b["targets"])
        self.assertEqual(full_a["csv_bytes"], full_b["csv_bytes"])
        self.assertEqual(full_a["targets"][:64], prefix["targets"])

    def test_25_non_train_rows_are_rejected(self) -> None:
        rows = day_series()
        rows[10]["split_label"] = "VALIDATION"
        with self.assertRaises(c03.IntegrityError):
            c03.generate_targets(rows, symbol="BTCUSDT", config=self.config)

    def test_26_future_or_revised_settlement_is_not_readable(self) -> None:
        # A funding event stamped at/after decision time is not observable in-bar.
        rows = signal_case(test_rate="-0.01", test_basis="-0.001")
        opened = START_MS + 32 * c03.INTERVAL_MS
        rows[32]["funding_events"] = json.dumps(
            [[opened + c03.INTERVAL_MS, "-0.01"]], separators=(",", ":"))
        with self.assertRaises(c03.IntegrityError):
            c03.generate_targets(rows, symbol="BTCUSDT", config=self.config)

    def test_27_feature_tampering_is_detected(self) -> None:
        rows = day_series()
        build = c03.generate_targets(rows, symbol="BTCUSDT", config=self.config)
        engine = backtester.run_backtest(
            rows, build["targets"], symbol="BTCUSDT",
            config=c03._scenario_engine_config(
                c03.b34ext.load_config_and_schema(ROOT)[0], self.config, "BASE"))
        build["signals"][32]["tail_threshold"] = "9"
        technical = c03.derive_technical_violations(build, engine["rows"], self.config)
        self.assertEqual(technical["feature_recomputation_violations"], 1)


class CostAndScreenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.config = frozen_candidate_config()
        cls.b34_config = c03.b34ext.load_config_and_schema(ROOT)[0]

    def test_30_frozen_cost_scenarios_preserve_targets(self) -> None:
        rows = cost_series()
        build = c03.generate_targets(rows, symbol="BTCUSDT", config=self.config)
        results = {}
        for scenario in c03.SCENARIO_ORDER:
            results[scenario] = backtester.run_backtest(
                rows, build["targets"], symbol="BTCUSDT",
                config=c03._scenario_engine_config(self.b34_config, self.config, scenario))
        vectors = [tuple(row["executed_exposure"] for row in results[s]["rows"])
                   for s in c03.SCENARIO_ORDER]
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
        technical = c03.clean_technical_context()
        technical["causal_or_integrity_failures"] = 1
        screen = c03.evaluate_train_screen(
            screen_summaries(entries=0, days=0), self.config, technical, "a" * 40)
        self.assertEqual(screen["state"], "TECHNICALLY_INVALID")

    def test_32_insufficient_activity_has_second_precedence(self) -> None:
        screen = c03.evaluate_train_screen(
            screen_summaries(entries=19), self.config,
            c03.clean_technical_context(), "a" * 40)
        self.assertEqual(screen["state"], "TRAIN_INSUFFICIENT_ACTIVITY")

    def test_33_all_decisive_thresholds_pass(self) -> None:
        screen = c03.evaluate_train_screen(
            screen_summaries(), self.config, c03.clean_technical_context(), "a" * 40)
        self.assertEqual(screen["state"], "TRAIN_SCREEN_PASS")
        self.assertTrue(all(screen["threshold_evaluations"].values()))

    def test_34_gross_edge_is_required_and_stress_does_not_decide(self) -> None:
        fail = c03.evaluate_train_screen(
            screen_summaries(gross="-0.0001"), self.config,
            c03.clean_technical_context(), "a" * 40)
        self.assertEqual(fail["state"], "TRAIN_SCREEN_FAIL")
        passed = c03.evaluate_train_screen(
            screen_summaries(stress_net="-0.99"), self.config,
            c03.clean_technical_context(), "a" * 40)
        self.assertEqual(passed["state"], "TRAIN_SCREEN_PASS")

    def test_35_next_scope_closes_campaign_without_opening_validation(self) -> None:
        self.assertEqual(c03._next_authorized_scope("TRAIN_SCREEN_PASS"),
                         "HUMAN_REVIEW_BEFORE_VALIDATION")
        self.assertEqual(c03._next_authorized_scope("TRAIN_SCREEN_FAIL"), "NONE_B7_CLOSED")
        self.assertEqual(c03._next_authorized_scope("TRAIN_INSUFFICIENT_ACTIVITY"),
                         "NONE_B7_CLOSED")
        self.assertEqual(c03._next_authorized_scope("TECHNICALLY_INVALID"),
                         "HUMAN_REVIEW_TECHNICALLY_INVALID")


class ExactOnceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.metadata = synthetic_metadata()

    def test_40_freeze_records_all_required_pins(self) -> None:
        freeze = c03.build_execution_freeze(
            self.metadata, "a" * 40, "2026-07-22T00:00:00Z")
        self.assertEqual(freeze["state"], "ARMED_NOT_EXECUTED")
        self.assertEqual(freeze["slot"], "3/3")
        self.assertEqual(freeze["economic_split"], "TRAIN")
        self.assertEqual(freeze["symbols"], ["BTCUSDT", "ETHUSDT"])
        self.assertEqual(freeze["thresholds"], self.metadata["config"]["train_screen"])
        self.assertFalse(freeze["rerun_allowed"])

    def test_41_rearm_and_overwrite_are_rejected(self) -> None:
        freeze = c03.build_execution_freeze(
            self.metadata, "a" * 40, "2026-07-22T00:00:00Z")
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            first = c03.create_armed_runtime(output_root=output, freeze=freeze)
            self.assertEqual(first["control"]["state"], "ARMED_NOT_EXECUTED")
            with self.assertRaises(c03.ExactOnceError):
                c03.create_armed_runtime(output_root=output, freeze=freeze)

    def test_42_consumed_control_cannot_be_read_as_armed(self) -> None:
        freeze = c03.build_execution_freeze(
            self.metadata, "a" * 40, "2026-07-22T00:00:00Z")
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            value = c03.create_armed_runtime(output_root=output, freeze=freeze)
            control = copy.deepcopy(value["control"])
            control["state"] = "CONSUMED"
            b2art.atomic_replace_json(value["control_path"], control)
            with self.assertRaises(c03.ExactOnceError):
                c03._read_armed_runtime(output)


class ResultEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        evidence = ROOT / "docs/gates/b7/evidence"
        cls.result_path = evidence / "B7_C03_TRAIN_RESULT_2026-07-22.json"
        cls.freeze_path = evidence / "B7_C03_EXECUTION_FREEZE_2026-07-22.json"
        cls.ledger_path = evidence / "B7_C03_EXACT_ONCE_LEDGER_2026-07-22.json"
        cls.manifest_path = evidence / "B7_C03_CANDIDATE_MANIFEST_2026-07-22.json"
        cls.result = json.loads(cls.result_path.read_text(encoding="utf-8"))
        cls.ledger = json.loads(cls.ledger_path.read_text(encoding="utf-8"))
        cls.manifest = json.loads(cls.manifest_path.read_text(encoding="utf-8"))

    def test_50_result_validates_against_fail_closed_schema(self) -> None:
        schema = json.loads((ROOT / c03.RESULT_SCHEMA_RELATIVE).read_text(encoding="utf-8"))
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
        self.assertEqual(self.result["slot"], "3/3")
        self.assertEqual(self.result["budget_consumed"], 3)
        self.assertEqual(self.result["next_authorized_scope"], "NONE_B7_CLOSED")
        self.assertEqual(self.result["execution_commit_sha"],
                         "5a6f3133c308fd61bc50739ee0d7666827345a62")
        self.assertFalse(self.result["threshold_evaluations"]["gross_return_gt_0"])
        self.assertFalse(self.result["threshold_evaluations"]["base_net_return_gt_0"])
        self.assertFalse(self.result["threshold_evaluations"]["adverse_net_return_gt_0"])
        self.assertEqual(self.result["reason_codes"],
                         ["GROSS_RETURN_GT_0", "BASE_NET_RETURN_GT_0",
                          "ADVERSE_NET_RETURN_GT_0"])

    def test_53_btc_decides_and_eth_cannot_rescue_or_reject(self) -> None:
        self.assertEqual(self.result["decisive_symbol"], "BTCUSDT")
        self.assertFalse(self.result["replication_decides"])
        self.assertEqual(self.result["metrics"]["BTCUSDT"]["entries"], 24)
        self.assertEqual(self.result["metrics"]["ETHUSDT"]["entries"], 26)
        self.assertEqual(self.result["metrics"]["BTCUSDT"]["maximum_holding_bars"], 4)

    def test_54_reserved_and_external_scopes_remain_unconsumed(self) -> None:
        for key in ("validation_consumed", "test_consumed", "oos_consumed",
                    "testnet_used", "live_used", "real_orders_sent",
                    "real_money_used"):
            self.assertFalse(self.result[key])
        self.assertFalse(self.result["rerun_allowed"])
        self.assertFalse(self.result["overwrite_allowed"])

    def test_55_campaign_is_closed_no_pass(self) -> None:
        campaign = json.loads((ROOT / c03.CAMPAIGN_RELATIVE).read_text(encoding="utf-8"))
        campaign_schema = json.loads(
            (ROOT / c03.CAMPAIGN_SCHEMA_RELATIVE).read_text(encoding="utf-8"))
        self.assertEqual(b2art.validate_json_schema(campaign, campaign_schema), [])
        self.assertEqual(campaign["state"], "CLOSED_NO_PASS")
        self.assertEqual(campaign["budget_consumed"], 3)
        self.assertEqual([item["execution_state"] for item in campaign["candidates"]],
                         ["CONSUMED_TRAIN_SCREEN_FAIL", "CONSUMED_TRAIN_SCREEN_FAIL",
                          "CONSUMED_TRAIN_SCREEN_FAIL"])
        self.assertEqual(campaign["next_increment"]["next_authorized_scope"],
                         "NONE_B7_CLOSED")
        self.assertEqual(self.manifest["train_screen_state"], "TRAIN_SCREEN_FAIL")


if __name__ == "__main__":
    unittest.main()
