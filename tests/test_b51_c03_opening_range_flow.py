"""Offline focal guards for frozen B5.1-C03 opening-range flow breakout."""
from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from b2data import artifacts as b2art
from b5 import b51_c03_opening_range_flow as c03
from b5 import c06_microstructure_flow as c06

INTERVAL = 900_000
MINUTE = 60_000


def frozen_config(n_bars: int, start: int = 0, *, max_daily: int = 1,
                  max_hold: int = 8) -> dict:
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
            "dtype": "float64", "epsilon": "1e-12",
            "flow_z_window_bars": 96, "volume_z_window_bars": 96,
            "rolling_excludes_current_bar": True, "std_floor": "1e-12",
            "flow_volume_reused_from": "B5-C06-FLOW15-MICRO",
        },
        "entry": {
            "flow_z_long_min_inclusive": "1.5",
            "flow_z_short_max_inclusive": "-1.5",
            "volume_z_min_inclusive": "0.5",
        },
        "coverage_policy": {
            "base_gap_max": "0.005", "quote_gap_max": "0.005",
            "window_bars": 2, "window_minutes": 30,
            "recovery_consecutive_clean_bars": 2,
            "reused_from": "B5-C06-FLOW15-MICRO",
        },
        "strategy": {
            "execution_lag_bars": 1, "max_hold_bars": max_hold,
            "cooldown_bars": 0, "max_daily_entries_per_symbol": max_daily,
            "allowed_exposures": [-1, 0, 1],
            "same_bar_execution_allowed": False, "overnight_allowed": False,
            "reentry_while_open_allowed": False, "reversal_allowed": False,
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
            "minimum_entries": 20, "maximum_entries": 80,
            "minimum_active_utc_days": 20, "maximum_turnover": "160",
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
    return {
        "opens": opens,
        "total_base": total_base.copy(),
        "total_quote": total_base.copy() * 100.0,
        "taker_buy": taker_buy.copy(),
        "taker_sell": total_base.copy() - taker_buy,
        "close": np.full(n, 100.0),
        "n": n,
    }, total_base.copy(), total_base.copy() * 100.0


def rows(symbol: str, agg: dict, kb, kq, config: dict, *, split: str = "TRAIN"):
    result = []
    for index in range(agg["n"]):
        opened = config["data"]["train_start_ms"] + index * INTERVAL
        result.append({
            "symbol": symbol, "split_label": split,
            "bar_open_ms": opened, "decision_time_ms": opened + INTERVAL,
            "volume": repr(float(kb[index])), "quote_volume": repr(float(kq[index])),
            "mark_open": "100", "mark_high": "101", "mark_low": "99",
            "mark_close": "100", "funding_events": "[]", "funding_event_count": 0,
        })
    return result


def add_flow_spike(agg, kb, kq, index: int, *, buy: bool, magnitude: float = 400.0):
    agg["total_base"][index] = magnitude
    agg["taker_buy"][index] = magnitude * (0.95 if buy else 0.05)
    agg["taker_sell"][index] = magnitude - agg["taker_buy"][index]
    agg["total_quote"][index] = magnitude * 100.0
    kb[index] = magnitude
    kq[index] = magnitude * 100.0


def breakout_fixture(index: int, *, long: bool, n: int = 288, max_hold: int = 8):
    config = frozen_config(n, max_hold=max_hold)
    agg, kb, kq = make_inputs(n)
    add_flow_spike(agg, kb, kq, index, buy=long)
    source = rows("AAA", agg, kb, kq, config)
    source[index]["mark_close"] = "102" if long else "98"
    source[index]["mark_high"] = "102.5" if long else "101"
    source[index]["mark_low"] = "99" if long else "97.5"
    return config, agg, kb, kq, source


def add_breakout(agg, kb, kq, source, index: int, *, long: bool, magnitude=5000.0):
    add_flow_spike(agg, kb, kq, index, buy=long, magnitude=magnitude)
    source[index]["volume"] = repr(float(kb[index]))
    source[index]["quote_volume"] = repr(float(kq[index]))
    source[index]["mark_close"] = "102" if long else "98"
    source[index]["mark_high"] = "102.5" if long else "101"
    source[index]["mark_low"] = "99" if long else "97.5"


def synthetic_b34_config():
    return {
        "interval_ms": INTERVAL,
        "execution": {
            "execution_lag_bars": 1, "same_bar_execution_allowed": False,
            "lookahead_allowed": False, "overnight_allowed": False,
            "force_flat_daily": True, "allowed_exposures": [-1, 0, 1],
        },
        "costs": {
            "fee_taker_per_side": "0.0005",
            "residual_slippage_bps_per_side": {"BTCUSDT": 1, "ETHUSDT": 2},
        },
    }


class OpeningRangeAndCausalityTests(unittest.TestCase):
    def test_opening_range_uses_exact_sixteen_mark_bars(self):
        config, agg, _, _, source = breakout_fixture(112, long=True)
        source[100]["mark_high"] = "105"
        source[107]["mark_low"] = "95"
        ranges = c03.compute_opening_ranges(source)
        self.assertTrue(ranges[1]["valid"])
        self.assertEqual(ranges[1]["high"], 105.0)
        self.assertEqual(ranges[1]["low"], 95.0)

    def test_incomplete_opening_day_invalidates_range(self):
        _, _, _, _, source = breakout_fixture(112, long=True)
        del source[100]
        ranges = c03.compute_opening_ranges(source)
        self.assertFalse(ranges[1]["valid"])
        self.assertEqual(ranges[1]["bars"], 15)

    def test_ret4_mark_is_exact_and_future_mutation_is_causal(self):
        config, agg, _, _, source = breakout_fixture(112, long=True)
        source[108]["mark_close"] = "100"
        first = c03.build_symbol(symbol="AAA", b34_rows=source, agg=agg, config=config)
        self.assertAlmostEqual(float(first["signals"][112]["ret4_mark"]), 0.02)
        changed_agg = copy.deepcopy(agg)
        changed_source = copy.deepcopy(source)
        for index in range(113, len(source)):
            changed_agg["total_base"][index] += 50_000
            changed_agg["taker_buy"][index] += 50_000
            changed_source[index]["mark_close"] = "200"
        second = c03.build_symbol(
            symbol="AAA", b34_rows=changed_source, agg=changed_agg, config=config)
        for key in ("flow_z", "volume_z", "ret4_mark", "raw_signal"):
            self.assertEqual(first["signals"][112][key], second["signals"][112][key])

    def test_shared_flow_volume_implementation(self):
        self.assertIs(c03.compute_features, c06.compute_features)


class DirectionAndWindowTests(unittest.TestCase):
    def test_long_and_short_breakouts_execute_with_lag_one(self):
        for long, expected in ((True, 1), (False, -1)):
            config, agg, _, _, source = breakout_fixture(112, long=long)
            build = c03.build_symbol(symbol="AAA", b34_rows=source, agg=agg, config=config)
            self.assertEqual(build["signals"][112]["raw_signal"],
                             "LONG" if long else "SHORT")
            self.assertEqual(build["signals"][112]["executed_exposure"], 0)
            self.assertEqual(build["signals"][113]["executed_exposure"], expected)

    def test_strict_break_means_equality_does_not_enter(self):
        for long, close in ((True, "101"), (False, "99")):
            config, agg, _, _, source = breakout_fixture(112, long=long)
            source[112]["mark_close"] = close
            build = c03.build_symbol(symbol="AAA", b34_rows=source, agg=agg, config=config)
            self.assertEqual(build["signals"][112]["raw_signal"], "NONE")

    def test_flow_must_be_concordant_and_volume_abnormal(self):
        config, agg, kb, kq, source = breakout_fixture(112, long=True)
        add_flow_spike(agg, kb, kq, 112, buy=False)
        build = c03.build_symbol(symbol="AAA", b34_rows=source, agg=agg, config=config)
        self.assertEqual(build["signals"][112]["raw_signal"], "NONE")
        config, agg, kb, kq = frozen_config(288), *make_inputs(288)
        source = rows("AAA", agg, kb, kq, config)
        source[112].update(mark_close="102", mark_high="102.5")
        build = c03.build_symbol(symbol="AAA", b34_rows=source, agg=agg, config=config)
        self.assertEqual(build["signals"][112]["raw_signal"], "NONE")

    def test_eligible_window_boundaries_are_exact(self):
        config, agg, kb, kq, source = breakout_fixture(112, long=True)
        for index in (111, 176, 177):
            add_breakout(agg, kb, kq, source, index, long=True)
        build = c03.build_symbol(symbol="AAA", b34_rows=source, agg=agg, config=config)
        self.assertEqual(build["signals"][111]["eligible_decision_window"], "false")
        self.assertEqual(build["signals"][112]["eligible_decision_window"], "true")
        self.assertEqual(build["signals"][176]["eligible_decision_window"], "true")
        self.assertEqual(build["signals"][177]["eligible_decision_window"], "false")
        config, agg, _, _, source = breakout_fixture(177, long=True)
        build = c03.build_symbol(symbol="AAA", b34_rows=source, agg=agg, config=config)
        self.assertEqual(build["signals"][177]["reason"], "OUTSIDE_ELIGIBLE_WINDOW")


class TimingLimitAndCoverageTests(unittest.TestCase):
    def test_holding_is_capped_at_eight_executed_bars(self):
        config, agg, _, _, source = breakout_fixture(112, long=True)
        build = c03.build_symbol(symbol="AAA", b34_rows=source, agg=agg, config=config)
        held = [i for i, row in enumerate(build["signals"])
                if row["executed_exposure"] == 1]
        self.assertEqual(held, list(range(113, 121)))
        self.assertEqual(build["signals"][121]["executed_exposure"], 0)

    def test_daily_limit_is_consumed_only_by_execution(self):
        config, agg, kb, kq, source = breakout_fixture(112, long=True)
        add_breakout(agg, kb, kq, source, 130, long=True)
        build = c03.build_symbol(symbol="AAA", b34_rows=source, agg=agg, config=config)
        self.assertEqual(build["signals"][112]["entry_count_day"], 0)
        self.assertEqual(build["signals"][113]["entry_count_day"], 1)
        self.assertEqual(build["signals"][130]["reason"], "DAILY_LIMIT_BLOCKED")

    def test_open_position_cannot_reenter_or_reverse(self):
        config, agg, kb, kq, source = breakout_fixture(112, long=True)
        add_breakout(agg, kb, kq, source, 114, long=False)
        build = c03.build_symbol(symbol="AAA", b34_rows=source, agg=agg, config=config)
        self.assertEqual(build["signals"][114]["executed_exposure"], 1)
        self.assertEqual(build["signals"][114]["requested_exposure"], 1)
        self.assertEqual(build["signals"][114]["reason"], "POSITION_HELD")

    def test_forced_flat_prevents_overnight(self):
        config, agg, _, _, source = breakout_fixture(176, long=True, max_hold=99)
        build = c03.build_symbol(symbol="AAA", b34_rows=source, agg=agg, config=config)
        self.assertEqual(build["signals"][177]["executed_exposure"], 1)
        self.assertEqual(build["signals"][191]["executed_exposure"], 0)
        self.assertEqual(build["signals"][191]["reason"], "FORCED_FLAT")

    def test_coverage_block_recovery_and_data_quality_exit(self):
        config, agg, kb, kq, source = breakout_fixture(112, long=True)
        kb[111] = agg["total_base"][111] * 1.02
        source[111]["volume"] = repr(float(kb[111]))
        build = c03.build_symbol(symbol="AAA", b34_rows=source, agg=agg, config=config)
        self.assertEqual(build["signals"][112]["reason"], "COVERAGE_BLOCKED")
        config, agg, kb, kq, source = breakout_fixture(112, long=True)
        kb[114] = agg["total_base"][114] * 1.02
        source[114]["volume"] = repr(float(kb[114]))
        build = c03.build_symbol(symbol="AAA", b34_rows=source, agg=agg, config=config)
        self.assertEqual(build["signals"][114]["reason"], "DATA_QUALITY_EXIT")
        self.assertEqual(build["signals"][115]["executed_exposure"], 0)


class EngineFreezeAndOutputTests(unittest.TestCase):
    def test_scenarios_change_costs_not_exposures_and_summary_is_valid(self):
        config, agg, _, _, source = breakout_fixture(112, long=False)
        for row in source:
            row["symbol"] = "BTCUSDT"
        build = c03.build_symbol(symbol="BTCUSDT", b34_rows=source, agg=agg, config=config)
        runs = {}
        for scenario in ("BASE", "ADVERSE"):
            runs[scenario] = c03.backtester.run_backtest(
                source, build["targets"], symbol="BTCUSDT",
                config=c03._scenario_b34_config(synthetic_b34_config(), config, scenario))
        self.assertEqual(
            [(r["requested_exposure"], r["executed_exposure"]) for r in runs["BASE"]["rows"]],
            [(r["requested_exposure"], r["executed_exposure"]) for r in runs["ADVERSE"]["rows"]])
        self.assertNotEqual(runs["BASE"]["summary"]["total_slippage"],
                            runs["ADVERSE"]["summary"]["total_slippage"])
        summary = c03.summarize_result(
            scenario="BASE", symbol="BTCUSDT", build=build, engine_result=runs["BASE"],
            config=config, fingerprint="f" * 64, execution_commit_sha="a" * 40)
        self.assertEqual(summary["short_entries"], 1)
        self.assertEqual(summary["maximum_holding_bars"], 8)
        self.assertEqual(summary["violations"], 0)

    def test_runner_is_authorized_once_before_execution(self):
        self.assertEqual(c03.CANDIDATE_RUN_STATE, "AUTHORIZED_ONCE")

    def test_non_train_rejected_and_oos_remains_sealed(self):
        config, agg, _, _, source = breakout_fixture(112, long=True)
        for row in source:
            row["split_label"] = "VALIDATION"
        with self.assertRaises(c03.CandidateIntegrityError):
            c03.build_symbol(symbol="AAA", b34_rows=source, agg=agg, config=config)
        repo_config, _ = c03.load_config_and_schema()
        reference = c03._source_reference(repo_config)
        self.assertFalse(reference["validation_consumed"])
        self.assertFalse(reference["test_consumed"])

    def test_manifest_artifacts_freeze_and_authorizations(self):
        config, _ = c03.load_config_and_schema()
        self.assertEqual(len(c03.EXPECTED_ARTIFACT_PATHS), 19)
        self.assertEqual(config["output"]["artifact_count_excluding_manifest"], 19)
        root = c03.repo_root()
        freeze = json.loads((root / c03.JOINT_FREEZE_RELATIVE).read_text(encoding="utf-8"))
        schema = json.loads((root / c03.JOINT_FREEZE_SCHEMA_RELATIVE).read_text(encoding="utf-8"))
        self.assertEqual(b2art.validate_json_schema(freeze, schema), [])
        self.assertEqual(c03._canonical_sha256(freeze),
                         config["joint_freeze"]["canonical_sha256"])
        self.assertTrue(config["authorizations"]["b51_c03_implementation_allowed"])
        self.assertTrue(config["authorizations"]["b51_c03_train_run_allowed"])
        self.assertFalse(freeze["candidates"][1]["implementation_authorized"])
        self.assertFalse(freeze["candidates"][1]["single_train_run_authorized"])

    def test_no_overwrite_guard(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "exists"
            target.mkdir()
            with self.assertRaises(c03.OutputConflictError):
                c03._ensure_output_absent(target)


if __name__ == "__main__":
    unittest.main()
