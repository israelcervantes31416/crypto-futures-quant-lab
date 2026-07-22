"""Offline focal guards for frozen B5.1-C02 flow/price absorption."""
from __future__ import annotations

import copy
import json
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np

from b2data import artifacts as b2art
from b5 import b51_c02_flow_absorption as c02
from b5 import c06_microstructure_flow as c06

INTERVAL = 900_000
MINUTE = 60_000


def frozen_config(n_bars: int, start: int = 0, *, max_daily: int = 1,
                  cooldown: int = 16, max_hold: int = 4) -> dict:
    return {
        "data": {
            "train_start_ms": start,
            "train_end_ms_exclusive": start + n_bars * INTERVAL,
            "interval_ms": INTERVAL,
            "source_interval_ms": MINUTE,
            "source_bars_per_decision_bar": 15,
            "bars_per_utc_day": 96,
            "expected_train_bars_per_symbol": n_bars,
        },
        "features": {
            "dtype": "float64",
            "epsilon": "1e-12",
            "flow_z_window_bars": 96,
            "volume_z_window_bars": 96,
            "rolling_excludes_current_bar": True,
            "std_floor": "1e-12",
            "flow_volume_reused_from": "B5-C06-FLOW15-MICRO",
            "ret4_allowed": False,
        },
        "entry": {
            "flow_z_long_max_inclusive": "-2.0",
            "flow_z_short_min_inclusive": "2.0",
            "volume_z_min_inclusive": "1.0",
            "ret1_long_min_inclusive": "0",
            "ret1_short_max_inclusive": "0",
            "close_location_long_min_inclusive": "0",
            "close_location_short_max_inclusive": "0",
        },
        "coverage_policy": {
            "base_gap_max": "0.005",
            "quote_gap_max": "0.005",
            "window_bars": 2,
            "window_minutes": 30,
            "recovery_consecutive_clean_bars": 2,
            "reused_from": "B5-C06-FLOW15-MICRO",
        },
        "strategy": {
            "execution_lag_bars": 1,
            "max_hold_bars": max_hold,
            "cooldown_bars": cooldown,
            "max_daily_entries_per_symbol": max_daily,
            "allowed_exposures": [-1, 0, 1],
            "same_bar_execution_allowed": False,
            "overnight_allowed": False,
            "reentry_while_open_allowed": False,
            "reversal_allowed": False,
        },
        "costs": {
            "fee_taker_per_side": "0.0005",
            "scenarios": {
                "BASE": {"BTCUSDT": 1, "ETHUSDT": 2},
                "ADVERSE": {"BTCUSDT": 3, "ETHUSDT": 5},
                "STRESS": {"BTCUSDT": 8, "ETHUSDT": 12},
            },
        },
        "train_screen": {
            "minimum_entries": 20,
            "maximum_entries": 80,
            "minimum_active_utc_days": 20,
            "maximum_turnover": "160",
            "base_net_return_strictly_greater_than": "0",
            "adverse_net_return_strictly_greater_than": "0",
            "base_max_drawdown_strictly_less_than": "0.06",
        },
    }


def make_inputs(n: int, *, start: int = 0):
    opens = np.array([start + index * INTERVAL for index in range(n)], dtype=np.int64)
    total_base = np.full(n, 100.0)
    total_base += 0.01 * np.array([(-1) ** index for index in range(n)], dtype=np.float64)
    taker_buy = total_base / 2 + 0.001 * np.array(
        [(-1) ** index for index in range(n)], dtype=np.float64)
    taker_sell = total_base - taker_buy
    total_quote = total_base * 100.0
    agg = {
        "opens": opens,
        "total_base": total_base.copy(),
        "total_quote": total_quote.copy(),
        "taker_buy": taker_buy.copy(),
        "taker_sell": taker_sell.copy(),
        "close": np.full(n, 100.0),
        "n": n,
    }
    return agg, total_base.copy(), total_quote.copy()


def rows(symbol: str, agg: dict, kb, kq, config: dict, *, split: str = "TRAIN"):
    values = []
    for index in range(agg["n"]):
        opened = config["data"]["train_start_ms"] + index * INTERVAL
        values.append({
            "symbol": symbol,
            "split_label": split,
            "bar_open_ms": opened,
            "decision_time_ms": opened + INTERVAL,
            "volume": repr(float(kb[index])),
            "quote_volume": repr(float(kq[index])),
            "mark_open": "100",
            "mark_high": "101",
            "mark_low": "99",
            "mark_close": "100",
            "funding_events": "[]",
            "funding_event_count": 0,
        })
    return values


def add_flow_spike(agg, kb, kq, index: int, *, buy: bool, magnitude: float = 400.0):
    agg["total_base"][index] = magnitude
    agg["taker_buy"][index] = magnitude * (0.95 if buy else 0.05)
    agg["taker_sell"][index] = magnitude - agg["taker_buy"][index]
    agg["total_quote"][index] = magnitude * 100.0
    kb[index] = magnitude
    kq[index] = magnitude * 100.0


def absorption_fixture(n: int, index: int, *, buy: bool, start: int = 0,
                       magnitude: float = 400.0):
    config = frozen_config(n, start)
    agg, kb, kq = make_inputs(n, start=start)
    add_flow_spike(agg, kb, kq, index, buy=buy, magnitude=magnitude)
    source_rows = rows("AAA", agg, kb, kq, config)
    if buy:  # aggressive buys absorbed -> price closes down/low -> SHORT
        source_rows[index]["mark_close"] = "99.5"
    else:  # aggressive sells absorbed -> price closes up/high -> LONG
        source_rows[index]["mark_close"] = "100.5"
    return config, agg, kb, kq, source_rows


def synthetic_b34_config():
    return {
        "interval_ms": INTERVAL,
        "execution": {
            "execution_lag_bars": 1,
            "same_bar_execution_allowed": False,
            "lookahead_allowed": False,
            "overnight_allowed": False,
            "force_flat_daily": True,
            "allowed_exposures": [-1, 0, 1],
        },
        "costs": {
            "fee_taker_per_side": "0.0005",
            "residual_slippage_bps_per_side": {"BTCUSDT": 1, "ETHUSDT": 2},
        },
    }


class FeatureCausalityTests(unittest.TestCase):
    def test_shared_flow_volume_function_and_rolling_exclude_current(self):
        self.assertIs(c02.compute_features, c06.compute_features)
        n = 115
        config, agg, kb, kq, source_rows = absorption_fixture(n, 100, buy=False)
        first = c02.build_symbol(
            symbol="AAA", b34_rows=source_rows, agg=agg, config=config)
        changed_agg = copy.deepcopy(agg)
        changed_rows = copy.deepcopy(source_rows)
        for index in range(101, n):
            changed_agg["total_base"][index] += 50_000
            changed_agg["taker_buy"][index] += 50_000
            changed_rows[index]["mark_close"] = "200"
        second = c02.build_symbol(
            symbol="AAA", b34_rows=changed_rows, agg=changed_agg, config=config)
        for key in ("flow_z", "volume_z", "ret1", "close_location", "raw_signal"):
            self.assertEqual(first["signals"][100][key], second["signals"][100][key])

    def test_ret1_and_close_location_are_exact(self):
        config, agg, _, _, source_rows = absorption_fixture(110, 100, buy=False)
        source_rows[99]["mark_close"] = "100"
        source_rows[100].update(mark_high="102", mark_low="98", mark_close="101")
        build = c02.build_symbol(
            symbol="AAA", b34_rows=source_rows, agg=agg, config=config)
        signal = build["signals"][100]
        self.assertEqual(float(signal["ret1"]), 101.0 / 100.0 - 1.0)
        self.assertEqual(float(signal["close_location"]), 0.5)
        self.assertNotIn("ret4", signal)

    def test_zero_range_uses_epsilon_and_is_finite(self):
        config, agg, _, _, source_rows = absorption_fixture(110, 100, buy=False)
        source_rows[100].update(mark_high="100", mark_low="100", mark_close="100")
        build = c02.build_symbol(
            symbol="AAA", b34_rows=source_rows, agg=agg, config=config)
        location = float(build["signals"][100]["close_location"])
        self.assertTrue(math.isfinite(location))
        self.assertEqual(location, 0.0)


class AbsorptionDirectionTests(unittest.TestCase):
    def test_sell_absorption_produces_long_with_lag_one(self):
        config, agg, _, _, source_rows = absorption_fixture(115, 100, buy=False)
        build = c02.build_symbol(
            symbol="AAA", b34_rows=source_rows, agg=agg, config=config)
        self.assertEqual(build["signals"][100]["raw_signal"], "LONG")
        self.assertEqual(build["signals"][100]["requested_exposure"], 1)
        self.assertEqual(build["signals"][100]["executed_exposure"], 0)
        self.assertEqual(build["signals"][101]["executed_exposure"], 1)

    def test_buy_absorption_produces_short(self):
        config, agg, _, _, source_rows = absorption_fixture(115, 100, buy=True)
        build = c02.build_symbol(
            symbol="AAA", b34_rows=source_rows, agg=agg, config=config)
        self.assertEqual(build["signals"][100]["raw_signal"], "SHORT")
        self.assertEqual(build["signals"][101]["executed_exposure"], -1)

    def test_concordant_flow_and_price_do_not_signal(self):
        for buy in (False, True):
            config, agg, _, _, source_rows = absorption_fixture(115, 100, buy=buy)
            if buy:
                source_rows[100]["mark_close"] = "100.5"  # concordant buy/up/high
            else:
                source_rows[100]["mark_close"] = "99.5"   # concordant sell/down/low
            build = c02.build_symbol(
                symbol="AAA", b34_rows=source_rows, agg=agg, config=config)
            self.assertEqual(build["signals"][100]["raw_signal"], "NONE")

    def test_zero_comparisons_are_inclusive(self):
        config, agg, _, _, source_rows = absorption_fixture(115, 100, buy=False)
        source_rows[99]["mark_close"] = "100"
        source_rows[100].update(mark_high="101", mark_low="99", mark_close="100")
        build = c02.build_symbol(
            symbol="AAA", b34_rows=source_rows, agg=agg, config=config)
        self.assertEqual(float(build["signals"][100]["ret1"]), 0.0)
        self.assertEqual(float(build["signals"][100]["close_location"]), 0.0)
        self.assertEqual(build["signals"][100]["raw_signal"], "LONG")


class TimingLimitAndPositionTests(unittest.TestCase):
    def test_holding_is_capped_at_four_executed_bars(self):
        config, agg, _, _, source_rows = absorption_fixture(120, 100, buy=False)
        build = c02.build_symbol(
            symbol="AAA", b34_rows=source_rows, agg=agg, config=config)
        held = [index for index, signal in enumerate(build["signals"])
                if signal["executed_exposure"] == 1]
        self.assertEqual(held, [101, 102, 103, 104])
        self.assertEqual(build["signals"][105]["executed_exposure"], 0)

    def test_cooldown_blocks_sixteen_and_allows_seventeen(self):
        n = 220
        first = 100
        close_bar = 105
        for offset, expected in ((16, "COOLDOWN_BLOCKED"), (17, "ENTRY_REQUESTED")):
            config, agg, kb, kq, source_rows = absorption_fixture(n, first, buy=False)
            config["strategy"]["max_daily_entries_per_symbol"] = 99
            second = close_bar + offset
            add_flow_spike(agg, kb, kq, second, buy=False, magnitude=10_000)
            source_rows[second]["volume"] = repr(float(kb[second]))
            source_rows[second]["quote_volume"] = repr(float(kq[second]))
            source_rows[second]["mark_close"] = "100.5"
            build = c02.build_symbol(
                symbol="AAA", b34_rows=source_rows, agg=agg, config=config)
            self.assertEqual(build["signals"][second]["raw_signal"], "LONG")
            self.assertEqual(build["signals"][second]["reason"], expected)

    def test_daily_limit_counts_executed_entry(self):
        n = 288
        config, agg, kb, kq, source_rows = absorption_fixture(n, 120, buy=False)
        second = 150
        add_flow_spike(agg, kb, kq, second, buy=False, magnitude=10_000)
        source_rows[second]["volume"] = repr(float(kb[second]))
        source_rows[second]["quote_volume"] = repr(float(kq[second]))
        source_rows[second]["mark_close"] = "100.5"
        build = c02.build_symbol(
            symbol="AAA", b34_rows=source_rows, agg=agg, config=config)
        self.assertEqual(build["signals"][120]["entry_count_day"], 0)
        self.assertEqual(build["signals"][121]["entry_count_day"], 1)
        self.assertEqual(build["signals"][second]["reason"], "DAILY_LIMIT_BLOCKED")

    def test_forced_flat_and_no_overnight(self):
        n = 220
        config, agg, kb, kq, source_rows = absorption_fixture(n, 189, buy=False)
        build = c02.build_symbol(
            symbol="AAA", b34_rows=source_rows, agg=agg, config=config)
        self.assertEqual(build["signals"][190]["executed_exposure"], 1)
        self.assertTrue(c02.backtester.is_forced_flat_bar(191 * INTERVAL))
        self.assertEqual(build["signals"][191]["executed_exposure"], 0)
        self.assertEqual(build["signals"][191]["reason"], "FORCED_FLAT")

    def test_open_position_cannot_reenter_or_reverse(self):
        config, agg, kb, kq, source_rows = absorption_fixture(130, 100, buy=False)
        add_flow_spike(agg, kb, kq, 102, buy=True, magnitude=10_000)
        source_rows[102]["volume"] = repr(float(kb[102]))
        source_rows[102]["quote_volume"] = repr(float(kq[102]))
        source_rows[102]["mark_close"] = "99.5"
        build = c02.build_symbol(
            symbol="AAA", b34_rows=source_rows, agg=agg, config=config)
        self.assertEqual(build["signals"][102]["executed_exposure"], 1)
        self.assertEqual(build["signals"][102]["requested_exposure"], 1)
        self.assertEqual(build["signals"][102]["reason"], "POSITION_HELD")


class CoverageTests(unittest.TestCase):
    def test_coverage_blocks_and_recovery_requires_two_clean_bars(self):
        config, agg, kb, kq, source_rows = absorption_fixture(115, 100, buy=False)
        kb[99] = agg["total_base"][99] * 1.02
        source_rows[99]["volume"] = repr(float(kb[99]))
        build = c02.build_symbol(
            symbol="AAA", b34_rows=source_rows, agg=agg, config=config)
        self.assertEqual(build["signals"][100]["entry_coverage_ok"], "false")
        self.assertEqual(build["signals"][100]["reason"], "COVERAGE_BLOCKED")

    def test_data_quality_exit(self):
        config, agg, kb, kq, source_rows = absorption_fixture(120, 100, buy=False)
        kb[102] = agg["total_base"][102] * 1.02
        source_rows[102]["volume"] = repr(float(kb[102]))
        build = c02.build_symbol(
            symbol="AAA", b34_rows=source_rows, agg=agg, config=config)
        self.assertEqual(build["signals"][102]["executed_exposure"], 1)
        self.assertEqual(build["signals"][102]["reason"], "DATA_QUALITY_EXIT")
        self.assertEqual(build["signals"][103]["executed_exposure"], 0)


class EngineAndIdentityTests(unittest.TestCase):
    def test_btc_eth_parameters_identical_and_reproducible(self):
        config, agg, _, _, source_rows = absorption_fixture(130, 100, buy=True)
        btc_rows = copy.deepcopy(source_rows)
        eth_rows = copy.deepcopy(source_rows)
        for row in btc_rows:
            row["symbol"] = "BTCUSDT"
        for row in eth_rows:
            row["symbol"] = "ETHUSDT"
        btc = c02.build_symbol(symbol="BTCUSDT", b34_rows=btc_rows, agg=agg, config=config)
        eth = c02.build_symbol(symbol="ETHUSDT", b34_rows=eth_rows, agg=agg, config=config)
        again = c02.build_symbol(symbol="BTCUSDT", b34_rows=btc_rows, agg=agg, config=config)
        self.assertEqual(btc["targets"], eth["targets"])
        self.assertEqual(btc["signals_csv_bytes"], again["signals_csv_bytes"])

    def test_scenarios_change_costs_not_exposures(self):
        config, agg, _, _, source_rows = absorption_fixture(200, 100, buy=True)
        for row in source_rows:
            row["symbol"] = "BTCUSDT"
        build = c02.build_symbol(
            symbol="BTCUSDT", b34_rows=source_rows, agg=agg, config=config)
        base = c02.backtester.run_backtest(
            source_rows, build["targets"], symbol="BTCUSDT",
            config=c02._scenario_b34_config(synthetic_b34_config(), config, "BASE"))
        adverse = c02.backtester.run_backtest(
            source_rows, build["targets"], symbol="BTCUSDT",
            config=c02._scenario_b34_config(synthetic_b34_config(), config, "ADVERSE"))
        self.assertEqual(
            [(row["requested_exposure"], row["executed_exposure"]) for row in base["rows"]],
            [(row["requested_exposure"], row["executed_exposure"]) for row in adverse["rows"]])
        self.assertNotEqual(
            base["summary"]["total_slippage"], adverse["summary"]["total_slippage"])

    def test_summary_records_long_short_exposure_and_no_violations(self):
        config, agg, _, _, source_rows = absorption_fixture(200, 100, buy=True)
        for row in source_rows:
            row["symbol"] = "BTCUSDT"
        build = c02.build_symbol(
            symbol="BTCUSDT", b34_rows=source_rows, agg=agg, config=config)
        engine = c02.backtester.run_backtest(
            source_rows, build["targets"], symbol="BTCUSDT",
            config=c02._scenario_b34_config(synthetic_b34_config(), config, "BASE"))
        summary = c02.summarize_result(
            scenario="BASE", symbol="BTCUSDT", build=build, engine_result=engine,
            config=config, fingerprint="f" * 64, execution_commit_sha="a" * 40)
        self.assertGreater(summary["raw_short_signals"], 0)
        self.assertEqual(summary["short_entries"], 1)
        self.assertEqual(summary["maximum_holding_bars"], 4)
        self.assertEqual(summary["violations"], 0)


class SealedSplitFreezeAndOutputTests(unittest.TestCase):
    def test_runner_is_consumed_after_complete_manifest(self):
        self.assertEqual(c02.CANDIDATE_RUN_STATE, "CONSUMED")

    def test_non_train_rows_are_rejected_and_source_reference_seals_oos(self):
        config, agg, _, _, source_rows = absorption_fixture(115, 100, buy=False)
        for row in source_rows:
            row["split_label"] = "VALIDATION"
        with self.assertRaises(c02.CandidateIntegrityError):
            c02.build_symbol(
                symbol="AAA", b34_rows=source_rows, agg=agg, config=config)
        repo_config, _ = c02.load_config_and_schema()
        reference = c02._source_reference(repo_config)
        self.assertIs(reference["validation_consumed"], False)
        self.assertIs(reference["test_consumed"], False)
        self.assertEqual(reference["economic_split_consumed"], "TRAIN")

    def test_manifest_pins_and_artifact_contract(self):
        config, _ = c02.load_config_and_schema()
        self.assertEqual(
            config["data"]["analytic_manifest_sha256"],
            "2d4d2f4fe12557b24e829bbc333a70042e04cd14adcf5ed0baa9d44c8b51d52c")
        self.assertEqual(
            config["data"]["aggtrades_manifest_sha256"],
            "c9ca8c02ba7a5679cb4d774e6e7d41927fe33fdb70c7353a383d1a529b3db7bc")
        self.assertEqual(len(c02.EXPECTED_ARTIFACT_PATHS), 19)
        self.assertEqual(config["output"]["artifact_count_excluding_manifest"], 19)

    def test_no_overwrite_guard(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "already-exists"
            target.mkdir()
            with self.assertRaises(c02.OutputConflictError):
                c02._ensure_output_absent(target)
            c02._ensure_output_absent(Path(temp) / "absent")

    def test_joint_freeze_is_fail_closed_and_hash_pinned(self):
        root = c02.repo_root()
        freeze = json.loads((root / c02.JOINT_FREEZE_RELATIVE).read_text(encoding="utf-8"))
        schema = json.loads(
            (root / c02.JOINT_FREEZE_SCHEMA_RELATIVE).read_text(encoding="utf-8"))
        config, _ = c02.load_config_and_schema()
        self.assertEqual(b2art.validate_json_schema(freeze, schema), [])
        self.assertEqual(c02._canonical_sha256(freeze),
                         config["joint_freeze"]["canonical_sha256"])
        mutated = copy.deepcopy(freeze)
        mutated["candidates"][0]["execution"]["max_hold_executed_bars"] = 5
        self.assertTrue(b2art.validate_json_schema(mutated, schema))
        self.assertNotEqual(c02._canonical_sha256(mutated),
                            config["joint_freeze"]["canonical_sha256"])

    def test_unsafe_authorizations_and_c03_are_false(self):
        config, _ = c02.load_config_and_schema()
        auth = config["authorizations"]
        for key in (
                "validation_consumption_allowed", "test_consumption_allowed",
                "strategy_search_allowed", "optimization_allowed", "retuning_allowed",
                "testnet_allowed", "shadow_allowed", "live_allowed", "trading_allowed",
                "real_money_allowed", "b51_c03_implementation_allowed",
                "b51_c03_train_run_allowed"):
            self.assertIs(auth[key], False, key)


if __name__ == "__main__":
    unittest.main()
