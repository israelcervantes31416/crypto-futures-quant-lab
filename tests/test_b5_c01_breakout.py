from __future__ import annotations

import copy
import hashlib
import json
import shutil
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
                      drawdown: str = "0.01") -> dict:
    def item(net: str, dd: str = drawdown) -> dict:
        return {
            "entries": entries, "active_days": days, "net_return": net,
            "max_drawdown": dd, "overnight_positions": 0,
            "daily_limit_violations": 0, "causal_integrity_failures": 0,
        }
    return {"BASE": item(base_net), "ADVERSE": item(adverse_net), "STRESS": item(stress_net)}


def technical_rows(executions: list[int], *, start_ms: int = START_MS,
                   symbol: str = "BTCUSDT") -> tuple[list[dict], list[dict]]:
    requests = executions[1:] + [0]
    signals: list[dict] = []
    ledger: list[dict] = []
    previous = 0
    for index, (requested, executed) in enumerate(zip(requests, executions)):
        opened = start_ms + index * INTERVAL_MS
        forced = backtester.is_forced_flat_bar(opened)
        common = {
            "symbol": symbol,
            "bar_open_ms": str(opened),
            "decision_time_ms": str(opened + INTERVAL_MS),
            "requested_exposure": str(requested),
            "executed_exposure": str(executed),
            "forced_flat": "true" if forced else "false",
        }
        signals.append(dict(common))
        ledger.append({
            **common,
            "previous_exposure": str(previous),
            "split_label": "TRAIN",
        })
        previous = executed
    return signals, ledger


def context_from_rows(signals: list[dict], ledger: list[dict]) -> dict[str, int]:
    violations = c01.derive_technical_violations(signals, ledger, config())
    context = c01.clean_technical_context()
    for key in context:
        context[key] = violations[key]
    return context


def clean_runs(executions: list[int] | None = None) -> dict[str, dict[str, dict]]:
    executions = executions or [0, 1, 0]
    runs: dict[str, dict[str, dict]] = {}
    for symbol in c01.EXECUTION_ORDER:
        signals, ledger = technical_rows(executions, symbol=symbol)
        runs[symbol] = {
            scenario: {"signals": copy.deepcopy(signals), "ledger": copy.deepcopy(ledger)}
            for scenario in c01.SCENARIO_ORDER
        }
    return runs


def build_valid_bundle(parent: Path) -> Path:
    cfg = config()
    fingerprint = c01.candidate_fingerprint(
        cfg, cfg["data"]["analytic_dataset_id"], cfg["data"]["analytic_manifest_sha256"])
    directory = parent / c01.CANDIDATE_ID / fingerprint
    directory.mkdir(parents=True)
    artifacts: list[dict] = []

    def publish(relative: str, body: bytes) -> None:
        path = directory / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        artifacts.append({
            "relative_path": relative,
            "byte_size": len(body),
            "sha256": hashlib.sha256(body).hexdigest(),
        })

    publish("candidate_config.snapshot.json", b2art.canonical_json_bytes(cfg))
    source = {
        "schema": "track-b-b5-c01-source-reference-v1",
        "analytic_dataset_id": cfg["data"]["analytic_dataset_id"],
        "analytic_manifest_sha256": cfg["data"]["analytic_manifest_sha256"],
        "economic_split_consumed": "TRAIN",
        "train_start_ms": cfg["data"]["train_start_ms"],
        "train_end_ms_exclusive": cfg["data"]["train_end_ms_exclusive"],
        "train_bars_per_symbol": cfg["data"]["expected_train_bars_per_symbol"],
        "reserved_splits_structurally_verified": ["VALIDATION", "TEST"],
        "validation_consumed": False,
        "test_consumed": False,
    }
    publish("source_manifest_reference.json", b2art.canonical_json_bytes(source))

    runs: dict[str, dict[str, dict]] = {}
    summaries: dict[str, dict[str, dict]] = {}
    for symbol in c01.EXECUTION_ORDER:
        signals = []
        ledgers: dict[str, list[dict]] = {}
        for index in range(cfg["data"]["expected_train_bars_per_symbol"]):
            opened = cfg["data"]["train_start_ms"] + index * cfg["data"]["interval_ms"]
            forced = backtester.is_forced_flat_bar(opened)
            signals.append({
                "symbol": symbol, "bar_open_ms": opened,
                "decision_time_ms": opened + cfg["data"]["interval_ms"],
                "close": "100", "channel_upper": "", "channel_lower": "",
                "raw_signal": "NONE", "requested_exposure": 0,
                "executed_exposure": 0, "entry_count_day": 0, "bars_held": 0,
                "blocked_by_warmup": "false", "blocked_by_entry_window": "false",
                "blocked_by_daily_limit": "false", "structural_exit": "false",
                "time_stop": "false", "forced_flat": "true" if forced else "false",
                "reason": "FORCED_FLAT" if forced else "FLAT_NO_SIGNAL",
            })
        signal_body = analytic.csv_bytes(signals, c01.SIGNAL_COLUMNS)
        publish(f"signals/{symbol}.csv", signal_body)
        runs[symbol] = {}
        summaries[symbol] = {}
        for scenario in c01.SCENARIO_ORDER:
            ledger = []
            for signal in signals:
                ledger.append({
                    "symbol": symbol, "bar_open_ms": signal["bar_open_ms"],
                    "decision_time_ms": signal["decision_time_ms"],
                    "requested_exposure": 0, "executed_exposure": 0,
                    "previous_exposure": 0, "turnover": "0", "gross_return": "0",
                    "fee_cost": "0", "slippage_cost": "0", "funding_cashflow": "0",
                    "net_return": "0", "equity": "1",
                    "forced_flat": signal["forced_flat"], "split_label": "TRAIN",
                })
            ledger_body = analytic.csv_bytes(ledger, backtester.BACKTEST_COLUMNS)
            ledgers[scenario] = ledger
            publish(f"ledgers/{scenario}/{symbol}.csv", ledger_body)
            engine_summary = {
                "total_return_gross": "0", "total_fees": "0",
                "total_slippage": "0", "funding_net": "0", "total_return_net": "0",
                "final_equity": "1", "max_drawdown": "0", "turnover": "0",
                "overnight_positions": 0,
                "determinism_sha256": hashlib.sha256(ledger_body).hexdigest(),
            }
            signal_result = {"signals": signals, "entries_by_day": {}}
            summary = c01.summarize_result(
                scenario=scenario, symbol=symbol, signal_result=signal_result,
                engine_result={"rows": ledger, "summary": engine_summary}, config=cfg)
            publish(f"summaries/{scenario}/{symbol}.json", b2art.canonical_json_bytes(summary))
            summaries[symbol][scenario] = summary
            runs[symbol][scenario] = {"signals": signals, "ledger": ledger}

    technical = c01.derive_technical_context(
        runs=runs, config=cfg,
        candidate_fingerprints={symbol: fingerprint for symbol in c01.EXECUTION_ORDER},
        initial_config_sha256=hashlib.sha256(b2art.canonical_json_bytes(cfg)).hexdigest(),
        final_config_sha256=hashlib.sha256(b2art.canonical_json_bytes(cfg)).hexdigest(),
        validation_consumed=False, test_consumed=False)
    screen = c01.evaluate_train_screen(summaries["BTCUSDT"], cfg, technical)
    screen.update({
        "candidate_fingerprint": fingerprint,
        "replication_symbol": "ETHUSDT",
        "replication_mode": "LOCKED_FROM_BTC",
    })
    publish("train_screen.json", b2art.canonical_json_bytes(screen))
    manifest = {
        "schema": "track-b-b5-c01-candidate-manifest-v1", "state": "COMPLETE",
        "candidate_id": c01.CANDIDATE_ID, "candidate_fingerprint": fingerprint,
        "candidate_config_sha256": hashlib.sha256(b2art.canonical_json_bytes(cfg)).hexdigest(),
        "analytic_dataset_id": cfg["data"]["analytic_dataset_id"],
        "analytic_manifest_sha256": cfg["data"]["analytic_manifest_sha256"],
        "execution_order": list(c01.EXECUTION_ORDER), "scenarios": list(c01.SCENARIO_ORDER),
        "economic_split_consumed": "TRAIN", "validation_consumed": False,
        "test_consumed": False, "slot_consumed": True, "candidate_slot": "1/6",
        "momentum_15m_slot": "1/2", "train_screen_state": screen["state"],
        "artifacts": sorted(artifacts, key=lambda item: item["relative_path"]),
    }
    (directory / "candidate_manifest.json").write_bytes(b2art.canonical_json_bytes(manifest))
    return directory


def rewrite_json_artifact(directory: Path, relative: str, mutate) -> None:
    path = directory / relative
    value = json.loads(path.read_text(encoding="utf-8"))
    mutate(value)
    body = b2art.canonical_json_bytes(value)
    path.write_bytes(body)
    manifest_path = directory / "candidate_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entry = next(item for item in manifest["artifacts"] if item["relative_path"] == relative)
    entry["byte_size"] = len(body)
    entry["sha256"] = hashlib.sha256(body).hexdigest()
    manifest_path.write_bytes(b2art.canonical_json_bytes(manifest))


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
        self.assertEqual(c01.evaluate_train_screen(
            screen_summaries(), config(), c01.clean_technical_context())["state"],
            "TRAIN_SCREEN_PASS")

    def test_44_screen_fail(self) -> None:
        value = c01.evaluate_train_screen(
            screen_summaries(adverse_net="-0.001"), config(), c01.clean_technical_context())
        self.assertEqual(value["state"], "TRAIN_SCREEN_FAIL")

    def test_45_insufficient_entries(self) -> None:
        value = c01.evaluate_train_screen(
            screen_summaries(entries=9), config(), c01.clean_technical_context())
        self.assertEqual(value["state"], "TRAIN_INSUFFICIENT_ACTIVITY")

    def test_46_insufficient_days(self) -> None:
        value = c01.evaluate_train_screen(
            screen_summaries(days=4), config(), c01.clean_technical_context())
        self.assertEqual(value["state"], "TRAIN_INSUFFICIENT_ACTIVITY")

    def test_47_stress_does_not_change_pass(self) -> None:
        a = c01.evaluate_train_screen(
            screen_summaries(stress_net="1"), config(), c01.clean_technical_context())["state"]
        b = c01.evaluate_train_screen(
            screen_summaries(stress_net="-1"), config(), c01.clean_technical_context())["state"]
        self.assertEqual((a, b), ("TRAIN_SCREEN_PASS", "TRAIN_SCREEN_PASS"))

    def test_48_technical_invalid(self) -> None:
        context = c01.clean_technical_context()
        context["causal_or_integrity_failures"] = 1
        value = c01.evaluate_train_screen(screen_summaries(), config(), context)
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

    def test_52_complete_bundle_verifies(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = build_valid_bundle(Path(tmp))
            verified = c01.verify_candidate_manifest(directory, ROOT)
            self.assertEqual((verified["state"], verified["artifact_count"]), ("COMPLETE", 17))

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
        result = c01.evaluate_train_screen(
            screen_summaries(), config(), c01.clean_technical_context())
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


class TechnicalPrecedenceRegressionTests(unittest.TestCase):
    def assert_rows_invalid(self, signals: list[dict], ledger: list[dict]) -> dict[str, int]:
        context = context_from_rows(signals, ledger)
        state = c01.evaluate_train_screen(screen_summaries(), config(), context)["state"]
        self.assertEqual(state, "TECHNICALLY_INVALID")
        return context

    def test_holding_17_is_technically_invalid(self) -> None:
        signals, ledger = technical_rows([0] + [1] * 17 + [0])
        context = self.assert_rows_invalid(signals, ledger)
        self.assertEqual(context["maximum_holding_bars"], 17)

    def test_holding_25_is_technically_invalid(self) -> None:
        signals, ledger = technical_rows([0] + [1] * 25 + [0])
        context = self.assert_rows_invalid(signals, ledger)
        self.assertEqual(context["absolute_max_holding_bars"], 25)

    def test_entry_after_1945_is_technically_invalid(self) -> None:
        signals, ledger = technical_rows(
            [0, 1, 0], start_ms=START_MS + (19 * 60 + 45) * 60_000)
        context = self.assert_rows_invalid(signals, ledger)
        self.assertGreater(context["entry_window_violations"], 0)

    def test_more_than_four_entries_is_technically_invalid(self) -> None:
        signals, ledger = technical_rows([0, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0])
        context = self.assert_rows_invalid(signals, ledger)
        self.assertGreater(context["daily_limit_violations"], 0)

    def test_overnight_is_technically_invalid(self) -> None:
        signals, ledger = technical_rows(
            [0, 1, 0], start_ms=START_MS + (23 * 60 + 30) * 60_000)
        context = self.assert_rows_invalid(signals, ledger)
        self.assertGreater(context["overnight_positions"], 0)

    def test_causal_failure_is_technically_invalid(self) -> None:
        signals, ledger = technical_rows([0, 1, 0])
        ledger[1]["executed_exposure"] = "0"
        context = self.assert_rows_invalid(signals, ledger)
        self.assertGreater(context["causal_or_integrity_failures"], 0)

    def test_same_bar_fill_is_technically_invalid(self) -> None:
        signals, ledger = technical_rows([0, 1, 0], start_ms=START_MS + 15 * 60_000)
        signals[0]["executed_exposure"] = "1"
        ledger[0]["executed_exposure"] = "1"
        context = self.assert_rows_invalid(signals, ledger)
        self.assertGreater(context["same_bar_execution_violations"], 0)

    def test_forced_flat_violation_is_technically_invalid(self) -> None:
        signals, ledger = technical_rows(
            [1, 0], start_ms=START_MS + (23 * 60 + 45) * 60_000)
        context = self.assert_rows_invalid(signals, ledger)
        self.assertGreater(context["forced_flat_violations"], 0)

    def test_exposure_outside_domain_is_technically_invalid(self) -> None:
        signals, ledger = technical_rows([0, 1, 0])
        signals[1]["requested_exposure"] = "2"
        ledger[1]["requested_exposure"] = "2"
        context = self.assert_rows_invalid(signals, ledger)
        self.assertGreater(context["invalid_exposure_violations"], 0)

    def test_scenario_exposure_mismatch_is_technically_invalid(self) -> None:
        runs = clean_runs()
        runs["ETHUSDT"]["ADVERSE"]["ledger"][1]["executed_exposure"] = "0"
        context = c01.derive_technical_context(
            runs=runs, config=config(),
            candidate_fingerprints={symbol: "a" * 64 for symbol in c01.EXECUTION_ORDER},
            initial_config_sha256="a" * 64, final_config_sha256="a" * 64,
            validation_consumed=False, test_consumed=False)
        self.assertGreater(context["scenario_exposure_mismatches"], 0)
        self.assertEqual(c01.evaluate_train_screen(
            screen_summaries(), config(), context)["state"], "TECHNICALLY_INVALID")

    def test_validation_consumed_is_technically_invalid(self) -> None:
        context = c01.clean_technical_context()
        context["validation_consumed"] = 1
        self.assertEqual(c01.evaluate_train_screen(
            screen_summaries(), config(), context)["state"], "TECHNICALLY_INVALID")

    def test_test_consumed_is_technically_invalid(self) -> None:
        context = c01.clean_technical_context()
        context["test_consumed"] = 1
        self.assertEqual(c01.evaluate_train_screen(
            screen_summaries(), config(), context)["state"], "TECHNICALLY_INVALID")

    def test_positive_economics_never_override_technical_violation(self) -> None:
        context = c01.clean_technical_context()
        context["entry_window_violations"] = 1
        positive = screen_summaries(base_net="0.5", adverse_net="0.4", drawdown="0.001")
        self.assertEqual(c01.evaluate_train_screen(
            positive, config(), context)["state"], "TECHNICALLY_INVALID")

    def test_authoritative_current_metrics_remain_train_screen_fail(self) -> None:
        current = screen_summaries(
            entries=72, days=18,
            base_net="-0.0759326508290264920895715442",
            adverse_net="-0.1021912038012477454357938648",
            stress_net="-0.1646536160026746370710802189",
            drawdown="0.09500505396781135209312145324")
        self.assertEqual(c01.evaluate_train_screen(
            current, config(), c01.clean_technical_context())["state"], "TRAIN_SCREEN_FAIL")

    def test_insufficient_activity_without_violation_remains_insufficient(self) -> None:
        self.assertEqual(c01.evaluate_train_screen(
            screen_summaries(entries=9), config(), c01.clean_technical_context())["state"],
            "TRAIN_INSUFFICIENT_ACTIVITY")

    def test_clean_pass_fixture_remains_possible(self) -> None:
        self.assertEqual(c01.evaluate_train_screen(
            screen_summaries(), config(), c01.clean_technical_context())["state"],
            "TRAIN_SCREEN_PASS")

    def test_fingerprint_mismatch_is_technically_invalid(self) -> None:
        context = c01.derive_technical_context(
            runs=clean_runs(), config=config(),
            candidate_fingerprints={"BTCUSDT": "a" * 64, "ETHUSDT": "b" * 64},
            initial_config_sha256="a" * 64, final_config_sha256="a" * 64,
            validation_consumed=False, test_consumed=False)
        self.assertGreater(context["fingerprint_mismatches"], 0)
        self.assertEqual(c01.evaluate_train_screen(
            screen_summaries(), config(), context)["state"], "TECHNICALLY_INVALID")

    def test_retuning_is_technically_invalid(self) -> None:
        context = c01.derive_technical_context(
            runs=clean_runs(), config=config(),
            candidate_fingerprints={symbol: "a" * 64 for symbol in c01.EXECUTION_ORDER},
            initial_config_sha256="a" * 64, final_config_sha256="b" * 64,
            validation_consumed=False, test_consumed=False)
        self.assertEqual(c01.evaluate_train_screen(
            screen_summaries(), config(), context)["state"], "TECHNICALLY_INVALID")


class BundleIntegrityRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._source_tmp = tempfile.TemporaryDirectory()
        cls.source_bundle = build_valid_bundle(Path(cls._source_tmp.name))

    @classmethod
    def tearDownClass(cls) -> None:
        cls._source_tmp.cleanup()

    def copied_bundle(self, parent: Path) -> Path:
        target = parent / c01.CANDIDATE_ID / self.source_bundle.name
        target.parent.mkdir(parents=True)
        shutil.copytree(self.source_bundle, target)
        return target

    def assert_rejected(self, directory: Path) -> None:
        with self.assertRaises(c01.CandidateIntegrityError):
            c01.verify_candidate_manifest(directory, ROOT)

    @staticmethod
    def rewrite_manifest(directory: Path, mutate) -> None:
        path = directory / "candidate_manifest.json"
        value = json.loads(path.read_text(encoding="utf-8"))
        mutate(value)
        path.write_bytes(b2art.canonical_json_bytes(value))

    @staticmethod
    def remove_artifact(directory: Path, relative: str) -> None:
        (directory / relative).unlink()
        BundleIntegrityRegressionTests.rewrite_manifest(
            directory,
            lambda manifest: manifest["artifacts"].__setitem__(
                slice(None), [item for item in manifest["artifacts"]
                              if item["relative_path"] != relative]))

    def test_empty_artifacts_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            self.rewrite_manifest(directory, lambda value: value.__setitem__("artifacts", []))
            self.assert_rejected(directory)

    def test_one_file_bundle_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            for path in list(directory.rglob("*")):
                if path.is_file() and path.name not in {"candidate_manifest.json", "candidate_config.snapshot.json"}:
                    path.unlink()
            self.rewrite_manifest(
                directory,
                lambda value: value.__setitem__(
                    "artifacts", [item for item in value["artifacts"]
                                  if item["relative_path"] == "candidate_config.snapshot.json"]))
            self.assert_rejected(directory)

    def test_missing_signal_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            self.remove_artifact(directory, "signals/BTCUSDT.csv")
            self.assert_rejected(directory)

    def test_missing_ledger_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            self.remove_artifact(directory, "ledgers/BASE/BTCUSDT.csv")
            self.assert_rejected(directory)

    def test_missing_summary_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            self.remove_artifact(directory, "summaries/BASE/BTCUSDT.json")
            self.assert_rejected(directory)

    def test_missing_train_screen_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            self.remove_artifact(directory, "train_screen.json")
            self.assert_rejected(directory)

    def test_duplicate_artifact_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            self.rewrite_manifest(
                directory, lambda value: value["artifacts"].append(copy.deepcopy(value["artifacts"][0])))
            self.assert_rejected(directory)

    def test_duplicate_path_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            def duplicate(value) -> None:
                value["artifacts"][-1]["relative_path"] = value["artifacts"][0]["relative_path"]
            self.rewrite_manifest(directory, duplicate)
            self.assert_rejected(directory)

    def test_extra_physical_file_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            (directory / "temporary.tmp").write_text("orphan", encoding="utf-8")
            self.assert_rejected(directory)

    def test_listed_file_missing_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            (directory / "signals/ETHUSDT.csv").unlink()
            self.assert_rejected(directory)

    def test_wrong_hash_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            self.rewrite_manifest(
                directory, lambda value: value["artifacts"][0].__setitem__("sha256", "0" * 64))
            self.assert_rejected(directory)

    def test_wrong_size_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            self.rewrite_manifest(
                directory, lambda value: value["artifacts"][0].__setitem__("byte_size", 1))
            self.assert_rejected(directory)

    def test_wrong_candidate_id_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            self.rewrite_manifest(
                directory, lambda value: value.__setitem__("candidate_id", "WRONG"))
            self.assert_rejected(directory)

    def test_wrong_fingerprint_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            self.rewrite_manifest(
                directory, lambda value: value.__setitem__("candidate_fingerprint", "0" * 64))
            self.assert_rejected(directory)

    def test_symbol_incompatible_with_path_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            rewrite_json_artifact(
                directory, "summaries/BASE/BTCUSDT.json",
                lambda value: value.__setitem__("symbol", "ETHUSDT"))
            self.assert_rejected(directory)

    def test_scenario_incompatible_with_path_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            rewrite_json_artifact(
                directory, "summaries/BASE/BTCUSDT.json",
                lambda value: value.__setitem__("scenario", "ADVERSE"))
            self.assert_rejected(directory)

    def test_metadata_type_incompatible_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            self.rewrite_manifest(
                directory, lambda value: value.__setitem__("slot_consumed", "true"))
            self.assert_rejected(directory)

    def test_source_reference_incompatible_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            rewrite_json_artifact(
                directory, "source_manifest_reference.json",
                lambda value: value.__setitem__("analytic_dataset_id", "wrong"))
            self.assert_rejected(directory)

    def test_config_snapshot_incompatible_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            rewrite_json_artifact(
                directory, "candidate_config.snapshot.json",
                lambda value: value["strategy"].__setitem__("time_stop_bars", 17))
            self.assert_rejected(directory)

    def test_absolute_path_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            self.rewrite_manifest(
                directory,
                lambda value: value["artifacts"][0].__setitem__(
                    "relative_path", str((directory / "outside").resolve())))
            self.assert_rejected(directory)

    def test_path_traversal_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            self.rewrite_manifest(
                directory,
                lambda value: value["artifacts"][0].__setitem__(
                    "relative_path", "../candidate_config.snapshot.json"))
            self.assert_rejected(directory)

    def test_complete_bundle_has_exact_paths_and_clean_screen(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            verified = c01.verify_candidate_manifest(directory, ROOT)
            self.assertEqual(set(verified["artifact_paths"]), c01.EXPECTED_ARTIFACT_PATHS)
            self.assertEqual(verified["recalculated_train_screen"]["state"],
                             "TRAIN_INSUFFICIENT_ACTIVITY")
            self.assertEqual(verified["recalculated_train_screen"]["rule_violations"], 0)


if __name__ == "__main__":
    unittest.main()
