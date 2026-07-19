from __future__ import annotations

import copy
import hashlib
import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest import mock

from b2data import artifacts as b2art
from b34 import analytic, backtester, cli


ROOT = Path(__file__).resolve().parents[1]


def config() -> dict:
    return analytic.load_config_and_schema(ROOT)[0]


def mini_config(bars: int = 1) -> dict:
    value = copy.deepcopy(config())
    end = bars * 900_000
    value["window"] = {
        "start_utc": "1970-01-01T00:00:00Z",
        "end_utc_exclusive": "synthetic",
        "start_ms": 0,
        "end_ms_exclusive": end,
        "expected_source_bars_per_symbol": bars * 15,
        "expected_analytic_bars_per_symbol": bars,
        "expected_analytic_bars_total": bars * 2,
    }
    value["splits"] = [{
        "label": "TRAIN",
        "start_ms": 0,
        "end_ms_exclusive": end,
        "expected_bars_per_symbol": bars,
        "economic_consumption_allowed": True,
    }]
    return value


def source_rows(count: int = 15, *, base: str = "100", with_volume: bool = True) -> list[dict]:
    result = []
    initial = Decimal(base)
    for index in range(count):
        price = initial + Decimal(index)
        row = {
            "open_time": index * 60_000,
            "close_time": (index + 1) * 60_000 - 1,
            "open": price,
            "high": price + Decimal("2"),
            "low": price - Decimal("1"),
            "close": price + Decimal("1"),
        }
        if with_volume:
            row.update({
                "volume": Decimal("2"),
                "quote_volume": Decimal("200"),
                "trade_count": 3,
            })
        result.append(row)
    return result


def aggregate(bars: int = 1, funding: list[dict] | None = None) -> list[dict]:
    trade = source_rows(bars * 15)
    mark = source_rows(bars * 15, base="200", with_volume=False)
    index = source_rows(bars * 15, base="190", with_volume=False)
    return analytic.aggregate_symbol(
        "BTCUSDT", trade, mark, index, funding or [], mini_config(bars))


def analytic_rows(count: int = 3, *, start_ms: int = 0, symbol: str = "BTCUSDT",
                  closes: list[str] | None = None,
                  funding: dict[int, list[list]] | None = None) -> list[dict]:
    rows = []
    closes = closes or ["100"] * count
    funding = funding or {}
    for index in range(count):
        bar_open = start_ms + index * 900_000
        events = funding.get(index, [])
        rows.append({
            "symbol": symbol,
            "bar_open_ms": str(bar_open),
            "bar_close_ms": str(bar_open + 899_999),
            "decision_time_ms": str(bar_open + 900_000),
            "open": "100", "high": "110", "low": "90", "close": "100",
            "volume": "1", "quote_volume": "100", "trade_count": "1",
            "mark_open": "100", "mark_high": "110", "mark_low": "90",
            "mark_close": closes[index],
            "index_open": "100", "index_high": "110", "index_low": "90",
            "index_close": "100", "basis_close": "0",
            "funding_rate_applied": analytic.decimal_text(sum(
                (Decimal(str(event[1])) for event in events), Decimal("0"))),
            "funding_event_count": str(len(events)),
            "funding_events": json.dumps(events, separators=(",", ":")),
            "source_bar_count": "15", "is_complete": "true", "split_label": "TRAIN",
        })
    return rows


def zero_cost_config() -> dict:
    value = config()
    value["costs"]["fee_taker_per_side"] = "0"
    value["costs"]["residual_slippage_bps_per_side"] = {"BTCUSDT": 0, "ETHUSDT": 0}
    return value


class AIntegrityAggregationTests(unittest.TestCase):
    def _manifest_fixture(self, root: Path, dataset_id: str = "dataset") -> Path:
        payload = root / "payload.json"
        payload.write_bytes(b"{}\n")
        manifest = {
            "state": "COMPLETE",
            "dataset_id": dataset_id,
            "artifacts": [{
                "relative_path": "payload.json",
                "byte_size": payload.stat().st_size,
                "sha256": hashlib.sha256(payload.read_bytes()).hexdigest(),
            }],
        }
        path = root / "dataset_manifest.json"
        path.write_bytes(b2art.canonical_json_bytes(manifest))
        return path

    def test_01_rejects_corrupt_input_manifest_artifact(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = self._manifest_fixture(root)
            (root / "payload.json").write_bytes(b"corrupt")
            with self.assertRaises(analytic.SourceIntegrityError):
                analytic.verify_manifest_artifacts(manifest, "dataset")

    def test_02_rejects_wrong_dataset_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            manifest = self._manifest_fixture(Path(tmp))
            with self.assertRaises(analytic.SourceIntegrityError):
                analytic.verify_manifest_artifacts(manifest, "other")

    def test_03_ohlc_aggregation_is_exact(self) -> None:
        row = aggregate()[0]
        self.assertEqual((row["open"], row["high"], row["low"], row["close"]),
                         ("100", "116", "99", "115"))

    def test_04_volume_and_optional_trade_fields_sum(self) -> None:
        row = aggregate()[0]
        self.assertEqual(row["volume"], "30")
        self.assertEqual(row["quote_volume"], "3000")
        self.assertEqual(row["trade_count"], 45)

    def test_05_exactly_fifteen_source_bars_required(self) -> None:
        with self.assertRaisesRegex(analytic.AnalyticIntegrityError, "count mismatch"):
            analytic.aggregate_symbol(
                "BTCUSDT", source_rows(14), source_rows(15, with_volume=False),
                source_rows(15, with_volume=False), [], mini_config())

    def test_06_gap_is_rejected(self) -> None:
        trade = source_rows()
        trade[8]["open_time"] += 60_000
        trade[8]["close_time"] += 60_000
        with self.assertRaisesRegex(analytic.AnalyticIntegrityError, "gap/extra"):
            analytic.aggregate_symbol("BTCUSDT", trade, source_rows(with_volume=False),
                                      source_rows(with_volume=False), [], mini_config())

    def test_07_duplicate_is_rejected(self) -> None:
        trade = source_rows()
        trade[8]["open_time"] = trade[7]["open_time"]
        trade[8]["close_time"] = trade[7]["close_time"]
        with self.assertRaisesRegex(analytic.AnalyticIntegrityError, "duplicate"):
            analytic.aggregate_symbol("BTCUSDT", trade, source_rows(with_volume=False),
                                      source_rows(with_volume=False), [], mini_config())

    def test_08_disorder_is_rejected_without_sorting(self) -> None:
        trade = source_rows()
        trade[7], trade[8] = trade[8], trade[7]
        with self.assertRaisesRegex(analytic.AnalyticIntegrityError, "gap/extra|ordering"):
            analytic.aggregate_symbol("BTCUSDT", trade, source_rows(with_volume=False),
                                      source_rows(with_volume=False), [], mini_config())

    def test_09_missing_mark_source_is_rejected(self) -> None:
        with self.assertRaisesRegex(analytic.AnalyticIntegrityError, "mark_price count"):
            analytic.aggregate_symbol("BTCUSDT", source_rows(), [],
                                      source_rows(with_volume=False), [], mini_config())

    def test_10_missing_index_source_is_rejected(self) -> None:
        with self.assertRaisesRegex(analytic.AnalyticIntegrityError, "index_price count"):
            analytic.aggregate_symbol("BTCUSDT", source_rows(), source_rows(with_volume=False),
                                      [], [], mini_config())

    def test_11_incomplete_block_is_rejected(self) -> None:
        value = mini_config()
        value["aggregation"]["source_bars_per_decision_bar"] = 16
        with self.assertRaises(analytic.ConfigError):
            analytic.aggregate_symbol("BTCUSDT", source_rows(), source_rows(with_volume=False),
                                      source_rows(with_volume=False), [], value)

    def test_12_exact_2880_bars_per_symbol_is_fixed(self) -> None:
        value = config()
        self.assertEqual(value["window"]["expected_analytic_bars_per_symbol"], 2880)
        self.assertEqual(sum(item["expected_bars_per_symbol"] for item in value["splits"]), 2880)

    def test_13_exact_5760_total_bars_is_fixed(self) -> None:
        value = config()
        self.assertEqual(value["window"]["expected_analytic_bars_total"], 5760)
        self.assertEqual(value["window"]["expected_analytic_bars_per_symbol"] * len(value["symbols"]), 5760)

    def test_14_timestamps_and_decision_time_are_exact(self) -> None:
        row = aggregate()[0]
        self.assertEqual(row["bar_open_ms"], 0)
        self.assertEqual(row["bar_close_ms"], 899_999)
        self.assertEqual(row["decision_time_ms"], 900_000)

    def test_15_basis_is_mark_over_index_minus_one(self) -> None:
        row = aggregate()[0]
        expected = Decimal("215") / Decimal("205") - Decimal("1")
        self.assertEqual(row["basis_close"], analytic.decimal_text(expected))

    def test_16_output_serialization_and_identity_are_deterministic(self) -> None:
        rows = aggregate()
        self.assertEqual(analytic.csv_bytes(rows, analytic.ANALYTIC_COLUMNS),
                         analytic.csv_bytes(rows, analytic.ANALYTIC_COLUMNS))
        cfg, schema = analytic.load_config_and_schema(ROOT)
        self.assertEqual(analytic.analytic_dataset_id(cfg, schema),
                         analytic.analytic_dataset_id(cfg, schema))

    def test_17_hashes_use_relative_paths_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = self._manifest_fixture(root)
            loaded = analytic.verify_manifest_artifacts(manifest, "dataset")
            self.assertEqual(loaded["artifacts"][0]["relative_path"], "payload.json")
            loaded["artifacts"][0]["relative_path"] = "../payload.json"
            manifest.write_bytes(b2art.canonical_json_bytes(loaded))
            with self.assertRaises(analytic.SourceIntegrityError):
                analytic.verify_manifest_artifacts(manifest, "dataset")

    def test_18_existing_output_is_never_overwritten(self) -> None:
        cfg, schema = analytic.load_config_and_schema(ROOT)
        bundle = {name: {symbol: [] for symbol in cfg["symbols"]}
                  for name in ("trade", "mark", "index", "funding")}
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            (output / "analytic" / analytic.analytic_dataset_id(cfg, schema)).mkdir(parents=True)
            with mock.patch("b34.analytic.aggregate_symbol", return_value=[]):
                with self.assertRaises(analytic.OutputConflictError):
                    analytic.build_analytic_dataset(output_root=output, root=ROOT, source_bundle=bundle)


class BCausalityAndSplitsTests(unittest.TestCase):
    def test_19_no_observation_at_or_after_decision_time(self) -> None:
        rows = aggregate(2)
        for row in rows:
            events = json.loads(row["funding_events"])
            self.assertTrue(all(row["bar_open_ms"] <= event[0] < row["decision_time_ms"] for event in events))

    def test_20_decision_executes_on_next_bar(self) -> None:
        result = backtester.run_backtest(analytic_rows(), [1, 0, 0], symbol="BTCUSDT", config=config())
        self.assertEqual([row["executed_exposure"] for row in result["rows"]], [0, 1, 0])

    def test_21_same_bar_execution_configuration_is_rejected(self) -> None:
        value = config()
        value["execution"]["same_bar_execution_allowed"] = True
        with self.assertRaises(backtester.BacktestError):
            backtester.run_backtest(analytic_rows(), [0, 0, 0], symbol="BTCUSDT", config=value)

    def test_22_future_target_does_not_change_past_rows(self) -> None:
        rows = analytic_rows(5)
        first = backtester.run_backtest(rows, [1, 0, 0, 0, 0], symbol="BTCUSDT", config=config())
        second = backtester.run_backtest(rows, [1, 0, 1, 0, 0], symbol="BTCUSDT", config=config())
        self.assertEqual(first["rows"][:2], second["rows"][:2])

    def test_23_splits_have_no_overlap(self) -> None:
        splits = config()["splits"]
        self.assertTrue(all(left["end_ms_exclusive"] == right["start_ms"]
                            for left, right in zip(splits, splits[1:])))

    def test_24_split_order_is_chronological_without_shuffle(self) -> None:
        rows = aggregate(2)
        self.assertEqual([row["bar_open_ms"] for row in rows], sorted(row["bar_open_ms"] for row in rows))

    def test_25_out_of_sample_is_labeled_but_not_consumable(self) -> None:
        value = config()
        self.assertEqual(value["benchmarks"]["economic_split"], "TRAIN")
        self.assertFalse(value["authorizations"]["out_of_sample_consumption_allowed"])
        self.assertTrue(all(not item["economic_consumption_allowed"]
                            for item in value["splits"] if item["label"] != "TRAIN"))


class CFundingTests(unittest.TestCase):
    def test_26_event_inside_bar_is_applied(self) -> None:
        row = aggregate(funding=[{"timestamp": 300_000, "rate": Decimal("0.001")}])[0]
        self.assertEqual(row["funding_rate_applied"], "0.001")
        self.assertEqual(row["funding_event_count"], 1)

    def test_27_event_on_boundary_belongs_to_new_bar(self) -> None:
        rows = aggregate(2, funding=[{"timestamp": 900_000, "rate": Decimal("0.001")}])
        self.assertEqual(rows[0]["funding_event_count"], 0)
        self.assertEqual(rows[1]["funding_event_count"], 1)

    def test_28_positive_funding_long_pays(self) -> None:
        rows = analytic_rows(funding={1: [[900_001, "0.001"]]})
        result = backtester.run_backtest(rows, [1, 0, 0], symbol="BTCUSDT", config=zero_cost_config())
        self.assertEqual(result["rows"][1]["funding_cashflow"], "-0.001")

    def test_29_positive_funding_short_receives(self) -> None:
        rows = analytic_rows(funding={1: [[900_001, "0.001"]]})
        result = backtester.run_backtest(rows, [-1, 0, 0], symbol="BTCUSDT", config=zero_cost_config())
        self.assertEqual(result["rows"][1]["funding_cashflow"], "0.001")

    def test_30_negative_funding_reverses_signs(self) -> None:
        rows = analytic_rows(funding={1: [[900_001, "-0.001"]]})
        long = backtester.run_backtest(rows, [1, 0, 0], symbol="BTCUSDT", config=zero_cost_config())
        short = backtester.run_backtest(rows, [-1, 0, 0], symbol="BTCUSDT", config=zero_cost_config())
        self.assertEqual((long["rows"][1]["funding_cashflow"], short["rows"][1]["funding_cashflow"]),
                         ("0.001", "-0.001"))

    def test_31_multiple_events_are_summed(self) -> None:
        row = aggregate(funding=[
            {"timestamp": 100_000, "rate": Decimal("0.001")},
            {"timestamp": 700_000, "rate": Decimal("-0.0004")},
        ])[0]
        self.assertEqual((row["funding_event_count"], row["funding_rate_applied"]), (2, "0.0006"))

    def test_32_zero_events_is_exact_zero(self) -> None:
        row = aggregate()[0]
        self.assertEqual((row["funding_event_count"], row["funding_rate_applied"], row["funding_events"]),
                         (0, "0", "[]"))

    def test_33_irregular_funding_cadence_is_accepted(self) -> None:
        rows = aggregate(2, funding=[
            {"timestamp": 10_000, "rate": Decimal("0.001")},
            {"timestamp": 1_799_999, "rate": Decimal("0.002")},
        ])
        self.assertEqual([row["funding_event_count"] for row in rows], [1, 1])

    def test_boundary_event_uses_position_immediately_before_event(self) -> None:
        rows = analytic_rows(funding={1: [[900_000, "0.001"]]})
        result = backtester.run_backtest(rows, [1, 0, 0], symbol="BTCUSDT", config=zero_cost_config())
        self.assertEqual(result["rows"][1]["previous_exposure"], 0)
        self.assertEqual(result["rows"][1]["funding_cashflow"], "0")


class DBacktesterTests(unittest.TestCase):
    def test_34_flat_is_exactly_zero(self) -> None:
        result = backtester.run_backtest(analytic_rows(), [0, 0, 0], symbol="BTCUSDT", config=config())
        summary = result["summary"]
        self.assertEqual((summary["total_return_gross"], summary["total_fees"],
                          summary["total_slippage"], summary["funding_net"],
                          summary["total_return_net"], summary["final_equity"]),
                         ("0", "0", "0", "0", "0", "1"))

    def test_35_lag_is_exactly_one_bar(self) -> None:
        result = backtester.run_backtest(analytic_rows(4), [1, -1, 0, 0], symbol="BTCUSDT", config=config())
        self.assertEqual([row["executed_exposure"] for row in result["rows"]], [0, 1, -1, 0])

    def test_36_turnover_zero_to_one_is_one(self) -> None:
        result = backtester.run_backtest(analytic_rows(), [1, 0, 0], symbol="BTCUSDT", config=config())
        self.assertEqual(result["rows"][1]["turnover"], "1")

    def test_37_turnover_one_to_minus_one_is_two(self) -> None:
        result = backtester.run_backtest(analytic_rows(4), [1, -1, 0, 0], symbol="BTCUSDT", config=config())
        self.assertEqual(result["rows"][2]["turnover"], "2")

    def test_38_fee_is_turnover_times_five_bps(self) -> None:
        result = backtester.run_backtest(analytic_rows(), [1, 0, 0], symbol="BTCUSDT", config=config())
        self.assertEqual(result["rows"][1]["fee_cost"], "0.0005")
        self.assertEqual(result["summary"]["total_fees"], "0.001")

    def test_39_adverse_slippage_is_separate(self) -> None:
        result = backtester.run_backtest(analytic_rows(), [1, 0, 0], symbol="BTCUSDT", config=config())
        self.assertEqual(result["rows"][1]["slippage_cost"], "0.0001")
        self.assertEqual(result["rows"][1]["fee_cost"], "0.0005")

    def test_40_long_return_uses_mark(self) -> None:
        rows = analytic_rows(closes=["100", "110", "100"])
        result = backtester.run_backtest(rows, [1, 0, 0], symbol="BTCUSDT", config=zero_cost_config())
        self.assertEqual(result["rows"][1]["gross_return"], "0.1")

    def test_41_short_return_has_opposite_sign(self) -> None:
        rows = analytic_rows(closes=["100", "110", "100"])
        result = backtester.run_backtest(rows, [-1, 0, 0], symbol="BTCUSDT", config=zero_cost_config())
        self.assertEqual(result["rows"][1]["gross_return"], "-0.1")

    def test_42_funding_remains_separate_from_gross_and_costs(self) -> None:
        rows = analytic_rows(funding={1: [[900_001, "0.001"]]})
        result = backtester.run_backtest(rows, [1, 0, 0], symbol="BTCUSDT", config=zero_cost_config())
        row = result["rows"][1]
        self.assertEqual((row["gross_return"], row["fee_cost"], row["funding_cashflow"]),
                         ("0", "0", "-0.001"))

    def test_43_net_return_identity(self) -> None:
        rows = analytic_rows(closes=["100", "110", "100"], funding={1: [[900_001, "0.001"]]})
        result = backtester.run_backtest(rows, [1, 0, 0], symbol="BTCUSDT", config=config())
        row = result["rows"][1]
        expected = (Decimal(row["gross_return"]) - Decimal(row["fee_cost"])
                    - Decimal(row["slippage_cost"]) + Decimal(row["funding_cashflow"]))
        self.assertEqual(Decimal(row["net_return"]), expected)

    def test_44_equity_is_multiplicative(self) -> None:
        rows = analytic_rows(4, closes=["100", "110", "110", "100"])
        result = backtester.run_backtest(rows, [1, 1, 0, 0], symbol="BTCUSDT", config=zero_cost_config())
        self.assertEqual(result["rows"][2]["equity"], "1.21")

    def test_45_drawdown_is_peak_to_trough(self) -> None:
        rows = analytic_rows(closes=["100", "90", "100"])
        result = backtester.run_backtest(rows, [1, 0, 0], symbol="BTCUSDT", config=zero_cost_config())
        self.assertEqual(result["summary"]["max_drawdown"], "0.1")

    def test_46_invalid_exposure_is_rejected(self) -> None:
        with self.assertRaises(backtester.BacktestError):
            backtester.run_backtest(analytic_rows(), [2, 0, 0], symbol="BTCUSDT", config=config())

    def test_47_non_finite_value_is_rejected(self) -> None:
        rows = analytic_rows()
        rows[1]["mark_close"] = "NaN"
        with self.assertRaises(analytic.AnalyticIntegrityError):
            backtester.run_backtest(rows, [1, 0, 0], symbol="BTCUSDT", config=config())

    def test_48_forced_flat_at_2345_utc(self) -> None:
        start = (23 * 60 + 15) * 60_000
        result = backtester.run_backtest(analytic_rows(3, start_ms=start), [1, 1, 1],
                                         symbol="BTCUSDT", config=config())
        self.assertEqual(result["rows"][-1]["forced_flat"], "true")
        self.assertEqual(result["rows"][-1]["executed_exposure"], 0)

    def test_49_overnight_count_is_zero(self) -> None:
        start = (23 * 60 + 15) * 60_000
        result = backtester.run_backtest(analytic_rows(3, start_ms=start), [1, 1, 1],
                                         symbol="BTCUSDT", config=config())
        self.assertEqual(result["summary"]["overnight_positions"], 0)

    def test_50_result_hash_is_deterministic(self) -> None:
        rows = analytic_rows()
        first = backtester.run_backtest(rows, [1, 0, 0], symbol="BTCUSDT", config=config())
        second = backtester.run_backtest(rows, [1, 0, 0], symbol="BTCUSDT", config=config())
        self.assertEqual(first["summary"]["determinism_sha256"],
                         second["summary"]["determinism_sha256"])

    def test_51_cli_has_no_economic_overrides(self) -> None:
        parser = cli.build_parser()
        with self.assertRaises(SystemExit):
            parser.parse_args(["build", "--output-root", "x", "--fee", "0"])
        args = parser.parse_args(["benchmark", "--output-root", "x"])
        self.assertEqual(set(vars(args)), {"command", "output_root"})

    def test_52_later_authorizations_remain_false(self) -> None:
        auth = config()["authorizations"]
        for key in ("strategy_search_allowed", "optimization_allowed",
                    "out_of_sample_consumption_allowed", "strategy_implementation_allowed",
                    "testnet_allowed", "shadow_allowed", "live_allowed",
                    "trading_allowed", "real_money_allowed"):
            self.assertFalse(auth[key], key)

    def test_flip_fee_is_not_double_counted(self) -> None:
        result = backtester.run_backtest(analytic_rows(4), [1, -1, 0, 0], symbol="BTCUSDT", config=config())
        self.assertEqual(result["rows"][2]["fee_cost"], "0.001")

    def test_non_positive_equity_fails_closed(self) -> None:
        rows = analytic_rows(closes=["100", "300", "100"])
        with self.assertRaisesRegex(backtester.BacktestError, "non-positive"):
            backtester.run_backtest(rows, [-1, 0, 0], symbol="BTCUSDT", config=zero_cost_config())


class EConfigSchemaTests(unittest.TestCase):
    def test_schema_rejects_all_unsafe_overrides(self) -> None:
        original, schema = analytic.load_config_and_schema(ROOT)
        mutations = []
        for path, value in (
            (("venue",), "OTHER"),
            (("symbols",), ["BTCUSDT"]),
            (("decision_interval",), "5m"),
            (("source_datasets", "history_dataset_id"), "wrong"),
            (("execution", "same_bar_execution_allowed"), True),
            (("execution", "lookahead_allowed"), True),
            (("execution", "max_absolute_exposure"), 2),
            (("execution", "overnight_allowed"), True),
            (("authorizations", "optimization_allowed"), True),
            (("authorizations", "strategy_search_allowed"), True),
            (("authorizations", "out_of_sample_consumption_allowed"), True),
            (("authorizations", "testnet_allowed"), True),
            (("authorizations", "shadow_allowed"), True),
            (("authorizations", "live_allowed"), True),
            (("authorizations", "trading_allowed"), True),
            (("authorizations", "real_money_allowed"), True),
        ):
            changed = copy.deepcopy(original)
            target = changed
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
            mutations.append((".".join(path), changed))
        for name, changed in mutations:
            with self.subTest(name=name):
                self.assertTrue(b2art.validate_json_schema(changed, schema))


if __name__ == "__main__":
    unittest.main()
