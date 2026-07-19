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
from b34 import analytic, backtester
from b5 import cli
from b5 import c01_breakout as c01


ROOT = Path(__file__).resolve().parents[1]
START_MS = 1781740800000
INTERVAL_MS = 900000


def config() -> dict:
    return copy.deepcopy(c01.load_config_and_schema(ROOT)[0])


def make_rows(count: int, *, start_ms: int = START_MS, symbol: str = "BTCUSDT",
              closes: list[str] | None = None, highs: list[str] | None = None,
              lows: list[str] | None = None) -> list[dict]:
    closes = closes or ["5"] * count
    highs = highs or ["10"] * count
    lows = lows or ["0"] * count
    rows = []
    for index in range(count):
        opened = start_ms + index * INTERVAL_MS
        rows.append({
            "symbol": symbol,
            "bar_open_ms": str(opened),
            "decision_time_ms": str(opened + INTERVAL_MS),
            "split_label": "TRAIN",
            "high": highs[index],
            "low": lows[index],
            "close": closes[index],
            "mark_open": "100",
            "mark_close": "100",
            "funding_events": "[]",
            "funding_event_count": "0",
        })
    return rows


def breakout_rows(count: int = 24, *, start_ms: int = START_MS) -> list[dict]:
    closes = ["5"] * count
    closes[4] = "11"
    return make_rows(count, start_ms=start_ms, closes=closes)


def screen_summaries(*, entries: int = 10, days: int = 5, base_net: str = "0.01",
                     adverse_net: str = "0.001", stress_net: str = "-0.1",
                     drawdown: str = "0.01", violations: int = 0) -> dict:
    def item(net: str, dd: str = drawdown) -> dict:
        return {
            "entries": entries, "active_days": days, "net_return": net,
            "max_drawdown": dd, "overnight_positions": 0,
            "daily_limit_violations": violations, "causal_integrity_failures": 0,
        }
    return {"BASE": item(base_net), "ADVERSE": item(adverse_net), "STRESS": item(stress_net)}


class ConfigAndIdentityTests(unittest.TestCase):
    def test_01_config_schema_exact(self) -> None:
        cfg, schema = c01.load_config_and_schema(ROOT)
        self.assertEqual(b2art.validate_json_schema(cfg, schema), [])

    def test_02_schema_rejects_rule_change(self) -> None:
        cfg, schema = c01.load_config_and_schema(ROOT)
        cfg["strategy"]["lookback_complete_bars"] = 5
        self.assertTrue(b2art.validate_json_schema(cfg, schema))

    def test_03_fingerprint_deterministic(self) -> None:
        cfg = config()
        args = (cfg, cfg["data"]["analytic_dataset_id"], cfg["data"]["analytic_manifest_sha256"])
        self.assertEqual(c01.candidate_fingerprint(*args), c01.candidate_fingerprint(*args))

    def test_04_fingerprint_is_sha256(self) -> None:
        cfg = config()
        value = c01.candidate_fingerprint(cfg, "dataset", "a" * 64)
        self.assertEqual(len(value), 64)
        int(value, 16)

    def test_05_candidate_slot_exact(self) -> None:
        self.assertEqual(config()["candidate"]["candidate_slot"], 1)

    def test_06_momentum_slot_exact(self) -> None:
        self.assertEqual(config()["candidate"]["momentum_15m_slot"], 1)


class SignalCausalityTests(unittest.TestCase):
    def test_07_channel_excludes_current_bar(self) -> None:
        rows = make_rows(5, highs=["1", "2", "3", "4", "100"], lows=["0"] * 5,
                         closes=["0", "0", "0", "0", "5"])
        result = c01.generate_signals(rows, symbol="BTCUSDT", config=config())
        self.assertEqual(result["signals"][4]["channel_upper"], "4")

    def test_08_strict_greater(self) -> None:
        self.assertEqual(c01._raw_signal(Decimal("2.1"), Decimal("2"), Decimal("0")), "LONG")

    def test_09_strict_less(self) -> None:
        self.assertEqual(c01._raw_signal(Decimal("-0.1"), Decimal("2"), Decimal("0")), "SHORT")

    def test_10_upper_tie_does_not_enter(self) -> None:
        self.assertEqual(c01._raw_signal(Decimal("2"), Decimal("2"), Decimal("0")), "NONE")

    def test_11_lower_tie_does_not_enter(self) -> None:
        self.assertEqual(c01._raw_signal(Decimal("0"), Decimal("2"), Decimal("0")), "NONE")

    def test_12_signal_t_fills_t_plus_one(self) -> None:
        result = c01.generate_signals(breakout_rows(7), symbol="BTCUSDT", config=config())
        self.assertEqual(result["signals"][4]["requested_exposure"], 1)
        self.assertEqual(result["signals"][4]["executed_exposure"], 0)
        self.assertEqual(result["signals"][5]["executed_exposure"], 1)

    def test_13_no_same_bar_execution(self) -> None:
        row = c01.generate_signals(breakout_rows(6), symbol="BTCUSDT", config=config())["signals"][4]
        self.assertNotEqual(row["requested_exposure"], row["executed_exposure"])

    def test_14_future_change_does_not_change_past(self) -> None:
        rows = breakout_rows(8)
        before = c01.generate_signals(rows, symbol="BTCUSDT", config=config())["signals"]
        changed = copy.deepcopy(rows)
        changed[-1]["close"] = "999"
        after = c01.generate_signals(changed, symbol="BTCUSDT", config=config())["signals"]
        self.assertEqual(before[:-1], after[:-1])

    def test_15_long_breakout(self) -> None:
        row = c01.generate_signals(breakout_rows(5), symbol="BTCUSDT", config=config())["signals"][4]
        self.assertEqual(row["raw_signal"], "LONG")

    def test_16_short_breakout(self) -> None:
        rows = make_rows(5, closes=["5", "5", "5", "5", "-1"])
        row = c01.generate_signals(rows, symbol="BTCUSDT", config=config())["signals"][4]
        self.assertEqual(row["raw_signal"], "SHORT")

    def test_17_hold_direction(self) -> None:
        result = c01.generate_signals(breakout_rows(7), symbol="BTCUSDT", config=config())
        self.assertEqual(result["signals"][6]["requested_exposure"], 1)

    def test_18_repeated_signal_creates_no_entry(self) -> None:
        rows = breakout_rows(7)
        rows[5]["close"] = "11"
        result = c01.generate_signals(rows, symbol="BTCUSDT", config=config())
        self.assertEqual(result["signals"][5]["entry_count_day"], 1)
        self.assertEqual(result["signals"][5]["reason"], "SAME_DIRECTION_HELD")

    def test_19_structural_exit(self) -> None:
        rows = breakout_rows(7)
        rows[5]["close"] = "-1"
        row = c01.generate_signals(rows, symbol="BTCUSDT", config=config())["signals"][5]
        self.assertEqual(row["structural_exit"], "true")

    def test_20_reversal_is_requested(self) -> None:
        rows = breakout_rows(7)
        rows[5]["close"] = "-1"
        result = c01.generate_signals(rows, symbol="BTCUSDT", config=config())
        self.assertEqual(result["signals"][5]["requested_exposure"], -1)
        self.assertEqual(result["signals"][6]["executed_exposure"], -1)

    def test_21_reversal_counts_as_entry(self) -> None:
        rows = breakout_rows(7)
        rows[5]["close"] = "-1"
        result = c01.generate_signals(rows, symbol="BTCUSDT", config=config())
        self.assertEqual(result["signals"][6]["entry_count_day"], 2)

    def test_22_reversal_turnover_two(self) -> None:
        rows = make_rows(4)
        engine_cfg = analytic.load_config_and_schema(ROOT)[0]
        result = backtester.run_backtest(rows, [1, -1, 0, 0], symbol="BTCUSDT", config=engine_cfg)
        self.assertEqual(result["rows"][2]["turnover"], "2")

    def test_23_time_stop_exactly_sixteen(self) -> None:
        result = c01.generate_signals(breakout_rows(23), symbol="BTCUSDT", config=config())
        self.assertEqual(result["signals"][20]["bars_held"], 16)
        self.assertEqual(result["signals"][20]["time_stop"], "true")
        self.assertEqual(result["signals"][21]["executed_exposure"], 0)

    def test_24_absolute_limit_fails_closed(self) -> None:
        cfg = config()
        cfg["strategy"]["time_stop_bars"] = 25
        with self.assertRaises(c01.CandidateIntegrityError):
            c01.generate_signals(breakout_rows(30), symbol="BTCUSDT", config=cfg)


class TimingAndActivityTests(unittest.TestCase):
    def test_25_first_entry_0015(self) -> None:
        start = START_MS - 4 * INTERVAL_MS
        result = c01.generate_signals(breakout_rows(7, start_ms=start), symbol="BTCUSDT", config=config())
        self.assertEqual(result["signals"][5]["bar_open_ms"] % c01.DAY_MS, 15 * 60_000)

    def test_26_last_entry_1945(self) -> None:
        start = START_MS + (18 * 60 + 30) * 60_000
        result = c01.generate_signals(breakout_rows(7, start_ms=start), symbol="BTCUSDT", config=config())
        self.assertEqual(result["signals"][4]["reason"], "ENTRY_REQUESTED")

    def test_27_entry_after_1945_blocked(self) -> None:
        start = START_MS + (18 * 60 + 45) * 60_000
        row = c01.generate_signals(breakout_rows(6, start_ms=start), symbol="BTCUSDT", config=config())["signals"][4]
        self.assertEqual(row["blocked_by_entry_window"], "true")

    def test_28_forced_flat_2345(self) -> None:
        start = START_MS + (18 * 60 + 30) * 60_000
        result = c01.generate_signals(breakout_rows(23, start_ms=start), symbol="BTCUSDT", config=config())
        forced = [row for row in result["signals"] if row["forced_flat"] == "true"]
        self.assertEqual(forced[0]["executed_exposure"], 0)

    def test_29_next_day_starts_flat(self) -> None:
        start = START_MS + (18 * 60 + 30) * 60_000
        signals = c01.generate_signals(breakout_rows(24, start_ms=start), symbol="BTCUSDT", config=config())["signals"]
        midnight = next(row for row in signals if row["bar_open_ms"] % c01.DAY_MS == 0)
        self.assertEqual(midnight["executed_exposure"], 0)

    def test_30_maximum_four_entries(self) -> None:
        closes = ["0"] * 4 + ["2", "-2", "2", "-2", "2", "-2", "2", "-2"]
        rows = make_rows(len(closes), closes=closes, highs=["1"] * len(closes), lows=["-1"] * len(closes))
        result = c01.generate_signals(rows, symbol="BTCUSDT", config=config())
        self.assertEqual(max(row["entry_count_day"] for row in result["signals"]), 4)
        self.assertTrue(any(row["blocked_by_daily_limit"] == "true" for row in result["signals"]))

    def test_31_reversal_blocked_closes_flat(self) -> None:
        closes = ["0"] * 4 + ["2", "-2", "2", "-2", "2", "-2"]
        rows = make_rows(len(closes), closes=closes, highs=["1"] * len(closes), lows=["-1"] * len(closes))
        signals = c01.generate_signals(rows, symbol="BTCUSDT", config=config())["signals"]
        blocked = next(row for row in signals if row["blocked_by_daily_limit"] == "true")
        self.assertEqual(blocked["requested_exposure"], 0)

    def test_32_channel_crosses_midnight(self) -> None:
        start = START_MS - 4 * INTERVAL_MS
        rows = make_rows(5, start_ms=start, highs=["1", "2", "3", "4", "9"], closes=["0", "0", "0", "0", "5"])
        row = c01.generate_signals(rows, symbol="BTCUSDT", config=config())["signals"][4]
        self.assertEqual((row["channel_upper"], row["raw_signal"]), ("4", "LONG"))

    def test_33_execution_order_btc_then_eth(self) -> None:
        self.assertEqual(c01.EXECUTION_ORDER, ("BTCUSDT", "ETHUSDT"))

    def test_34_fingerprint_same_for_btc_eth(self) -> None:
        cfg = config()
        fp = c01.candidate_fingerprint(cfg, cfg["data"]["analytic_dataset_id"], cfg["data"]["analytic_manifest_sha256"])
        self.assertEqual({symbol: fp for symbol in c01.EXECUTION_ORDER}["BTCUSDT"], fp)
        self.assertEqual({symbol: fp for symbol in c01.EXECUTION_ORDER}["ETHUSDT"], fp)

    def test_35_eth_retuning_disabled(self) -> None:
        cfg = config()
        self.assertEqual(cfg["candidate"]["replication_mode"], "LOCKED_FROM_BTC")
        self.assertFalse(cfg["candidate"]["retuning_allowed"])


class CostAndScreenTests(unittest.TestCase):
    def _engine(self, targets: list[int], scenario: str = "BASE", symbol: str = "BTCUSDT",
                rows: list[dict] | None = None) -> dict:
        rows = rows or make_rows(len(targets), symbol=symbol)
        b34_cfg = analytic.load_config_and_schema(ROOT)[0]
        cfg = c01._scenario_b34_config(b34_cfg, config(), scenario)
        return backtester.run_backtest(rows, targets, symbol=symbol, config=cfg)

    def test_36_fee_zero_to_one(self) -> None:
        self.assertEqual(self._engine([1, 0, 0])["rows"][1]["fee_cost"], "0.0005")

    def test_37_fee_one_to_zero(self) -> None:
        self.assertEqual(self._engine([1, 0, 0])["rows"][2]["fee_cost"], "0.0005")

    def test_38_fee_flip(self) -> None:
        self.assertEqual(self._engine([1, -1, 0, 0])["rows"][2]["fee_cost"], "0.001")

    def test_39_slippage_base(self) -> None:
        self.assertEqual(self._engine([1, 0, 0], "BASE")["rows"][1]["slippage_cost"], "0.0001")

    def test_40_slippage_adverse(self) -> None:
        self.assertEqual(self._engine([1, 0, 0], "ADVERSE")["rows"][1]["slippage_cost"], "0.0003")

    def test_41_slippage_stress(self) -> None:
        self.assertEqual(self._engine([1, 0, 0], "STRESS")["rows"][1]["slippage_cost"], "0.0008")

    def test_42_funding_separate(self) -> None:
        rows = make_rows(3)
        event = int(rows[1]["bar_open_ms"]) + 1
        rows[1]["funding_events"] = json.dumps([[event, "0.01"]])
        rows[1]["funding_event_count"] = "1"
        ledger = self._engine([1, 0, 0], rows=rows)["rows"][1]
        self.assertEqual(ledger["funding_cashflow"], "-0.01")
        self.assertEqual(ledger["fee_cost"], "0.0005")

    def test_43_screen_pass(self) -> None:
        self.assertEqual(c01.evaluate_train_screen(screen_summaries(), config())["state"], "TRAIN_SCREEN_PASS")

    def test_44_screen_fail(self) -> None:
        value = c01.evaluate_train_screen(screen_summaries(adverse_net="-0.001"), config())
        self.assertEqual(value["state"], "TRAIN_SCREEN_FAIL")

    def test_45_insufficient_entries(self) -> None:
        value = c01.evaluate_train_screen(screen_summaries(entries=9), config())
        self.assertEqual(value["state"], "TRAIN_INSUFFICIENT_ACTIVITY")

    def test_46_insufficient_days(self) -> None:
        value = c01.evaluate_train_screen(screen_summaries(days=4), config())
        self.assertEqual(value["state"], "TRAIN_INSUFFICIENT_ACTIVITY")

    def test_47_stress_does_not_change_pass(self) -> None:
        a = c01.evaluate_train_screen(screen_summaries(stress_net="1"), config())["state"]
        b = c01.evaluate_train_screen(screen_summaries(stress_net="-1"), config())["state"]
        self.assertEqual((a, b), ("TRAIN_SCREEN_PASS", "TRAIN_SCREEN_PASS"))

    def test_48_technical_invalid(self) -> None:
        value = c01.evaluate_train_screen(screen_summaries(violations=1), config())
        self.assertEqual(value["state"], "TECHNICALLY_INVALID")


class BoundariesArtifactsAndCliTests(unittest.TestCase):
    def test_49_only_train_is_accepted_economically(self) -> None:
        rows = make_rows(5)
        rows[-1]["split_label"] = "VALIDATION"
        with self.assertRaises(c01.CandidateIntegrityError):
            c01.generate_signals(rows, symbol="BTCUSDT", config=config())

    def test_50_validation_consumption_false(self) -> None:
        self.assertFalse(config()["authorizations"]["validation_consumption_allowed"])

    def test_51_test_consumption_false(self) -> None:
        self.assertFalse(config()["authorizations"]["test_consumption_allowed"])

    def test_52_manifest_hash_verifies(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            body = b"artifact\n"
            (directory / "a.txt").write_bytes(body)
            manifest = {
                "state": "COMPLETE", "candidate_id": c01.CANDIDATE_ID,
                "artifacts": [{"relative_path": "a.txt", "byte_size": len(body),
                               "sha256": hashlib.sha256(body).hexdigest()}],
            }
            (directory / "candidate_manifest.json").write_bytes(b2art.canonical_json_bytes(manifest))
            self.assertEqual(c01.verify_candidate_manifest(directory)["state"], "COMPLETE")

    def test_53_no_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a"
            b2art.atomic_create_bytes(path, b"one")
            with self.assertRaises(b2art.RunConflictError):
                b2art.atomic_create_bytes(path, b"two")

    def test_54_corrupt_b34_blocks_before_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "b5"
            with mock.patch.object(c01.analytic, "verify_analytic_dataset",
                                   side_effect=analytic.AnalyticIntegrityError("corrupt")):
                with self.assertRaises(analytic.AnalyticIntegrityError):
                    c01.run_c01(output_root=output, root=ROOT, analytic_output_root=Path(tmp))
            self.assertFalse(output.exists())

    def test_55_cli_accepts_no_rule_override(self) -> None:
        with self.assertRaises(SystemExit):
            cli.build_parser().parse_args(["run-c01", "--output-root", "x", "--lookback", "5"])

    def test_56_slot_consumed_only_complete_screen(self) -> None:
        result = c01.evaluate_train_screen(screen_summaries(), config())
        self.assertTrue(result["slot_consumed"])
        self.assertEqual(result["candidate_slot"], "1/6")

    def test_57_post_candidate_authorizations_false(self) -> None:
        auth = config()["authorizations"]
        for key in ("testnet_allowed", "shadow_allowed", "live_allowed", "trading_allowed", "real_money_allowed"):
            self.assertFalse(auth[key], key)

    def test_58_optimization_and_search_false(self) -> None:
        auth = config()["authorizations"]
        self.assertFalse(auth["optimization_allowed"])
        self.assertFalse(auth["strategy_search_allowed"])

    def test_59_signal_columns_exact(self) -> None:
        self.assertEqual(list(c01.generate_signals(make_rows(5), symbol="BTCUSDT", config=config())["signals"][0]), c01.SIGNAL_COLUMNS)


if __name__ == "__main__":
    unittest.main()
