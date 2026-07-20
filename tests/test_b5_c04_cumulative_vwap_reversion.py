from __future__ import annotations

import copy
import csv
import hashlib
import io
import json
import shutil
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest import mock

from b2data import artifacts as b2art
from b34 import backtester
from b34 import analytic
from b34 import extension_180d as b34ext
from b5 import cli
from b5 import c04_cumulative_vwap_reversion as c04


ROOT = Path(__file__).resolve().parents[1]
START_MS = 1768780800000
INTERVAL_MS = 900000
EXECUTION_SHA = "a" * 40
H = Decimal("0.0020")


def config() -> dict:
    return copy.deepcopy(c04.load_config_and_schema(ROOT)[0])


def make_rows(closes: list[Decimal | str], *, start_ms: int = START_MS,
              symbol: str = "BTCUSDT", split: str = "TRAIN",
              volumes: list[Decimal | str] | None = None,
              quote_volumes: list[Decimal | str] | None = None) -> list[dict]:
    rows: list[dict] = []
    previous = Decimal(str(closes[0])) if closes else Decimal("100")
    for index, raw in enumerate(closes):
        close = Decimal(str(raw))
        opened = start_ms + index * INTERVAL_MS
        volume = Decimal(str(volumes[index])) if volumes else Decimal("1")
        quote = (Decimal(str(quote_volumes[index]))
                 if quote_volumes else Decimal("100"))
        rows.append({
            "symbol": symbol,
            "bar_open_ms": str(opened),
            "decision_time_ms": str(opened + INTERVAL_MS),
            "split_label": split,
            "close": analytic.decimal_text(close),
            "volume": analytic.decimal_text(volume),
            "quote_volume": analytic.decimal_text(quote),
            "mark_open": analytic.decimal_text(previous),
            "mark_close": analytic.decimal_text(close),
            "funding_events": "[]",
            "funding_event_count": "0",
        })
        previous = close
    return rows


def day_closes(overrides: dict[int, Decimal | str] | None = None) -> list[Decimal]:
    """One UTC day of 96 closes at 100; with volume 1/quote 100 the VWAP is
    exactly 100 and deviation_t = close_t/100 - 1."""
    closes = [Decimal("100")] * 96
    for index, value in (overrides or {}).items():
        closes[index] = Decimal(str(value))
    return closes


def signal_result(overrides: dict[int, Decimal | str] | None = None,
                  *, days: int = 1, symbol: str = "BTCUSDT") -> dict:
    closes: list[Decimal] = []
    for _ in range(days):
        closes += day_closes()
    for index, value in (overrides or {}).items():
        closes[index] = Decimal(str(value))
    return c04.generate_signals(
        make_rows(closes, symbol=symbol), symbol=symbol, config=config())


def screen_summaries(*, entries: int = 40, days: int = 35,
                     turnover: str = "80", base_net: str = "0.01",
                     adverse_net: str = "0.001", stress_net: str = "-0.1",
                     drawdown: str = "0.01") -> dict:
    def item(net: str) -> dict:
        return {
            "entries": entries,
            "active_days": days,
            "turnover": turnover,
            "net_return": net,
            "max_drawdown": drawdown,
        }
    return {
        "BASE": item(base_net),
        "ADVERSE": item(adverse_net),
        "STRESS": item(stress_net),
    }


def build_valid_bundle(parent: Path) -> Path:
    cfg = config()
    fingerprint = c04.candidate_fingerprint(
        cfg, cfg["data"]["analytic_dataset_id"],
        cfg["data"]["analytic_manifest_sha256"])
    directory = parent / c04.CANDIDATE_ID / fingerprint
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
        "schema": "track-b-b5-c04-source-reference-v1",
        "analytic_dataset_id": cfg["data"]["analytic_dataset_id"],
        "analytic_manifest_sha256": cfg["data"]["analytic_manifest_sha256"],
        "economic_split_consumed": "TRAIN",
        "train_start_ms": cfg["data"]["train_start_ms"],
        "train_end_ms_exclusive": cfg["data"]["train_end_ms_exclusive"],
        "train_bars_per_symbol": cfg["data"]["expected_train_bars_per_symbol"],
        "reserved_splits_structurally_verified": ["VALIDATION", "TEST"],
        "reserved_bar_counts_per_symbol": {"VALIDATION": 576, "TEST": 576},
        "validation_consumed": False,
        "test_consumed": False,
    }
    publish("source_manifest_reference.json", b2art.canonical_json_bytes(source))
    b34_cfg = b34ext.load_config_and_schema(ROOT)[0]
    rows = make_rows([Decimal("100")] * 16128)
    cfg_sha = hashlib.sha256(b2art.canonical_json_bytes(cfg)).hexdigest()
    runs: dict[str, dict[str, dict]] = {}
    summaries: dict[str, dict[str, dict]] = {}
    for symbol in c04.EXECUTION_ORDER:
        symbol_rows = copy.deepcopy(rows)
        for row in symbol_rows:
            row["symbol"] = symbol
        signals = c04.generate_signals(
            symbol_rows, symbol=symbol, config=cfg)
        publish(f"signals/{symbol}.csv", signals["csv_bytes"])
        runs[symbol] = {}
        summaries[symbol] = {}
        for scenario in c04.SCENARIO_ORDER:
            engine = backtester.run_backtest(
                symbol_rows, signals["targets"], symbol=symbol,
                config=c04._scenario_b34_config(b34_cfg, cfg, scenario))
            summary = c04.summarize_result(
                scenario=scenario, symbol=symbol, signal_result=signals,
                engine_result=engine, config=cfg, fingerprint=fingerprint,
                execution_commit_sha=EXECUTION_SHA)
            publish(f"ledgers/{scenario}/{symbol}.csv", engine["csv_bytes"])
            publish(f"summaries/{scenario}/{symbol}.json",
                    b2art.canonical_json_bytes(summary))
            summaries[symbol][scenario] = summary
            runs[symbol][scenario] = {
                "signals": signals["signals"], "ledger": engine["rows"]}
    technical = c04.derive_technical_context(
        runs=runs, config=cfg,
        candidate_fingerprints={symbol: fingerprint for symbol in c04.EXECUTION_ORDER},
        initial_config_sha256=cfg_sha, final_config_sha256=cfg_sha,
        validation_consumed=False, test_consumed=False)
    screen = c04.evaluate_train_screen(
        summaries["BTCUSDT"], cfg, technical, EXECUTION_SHA)
    screen.update({
        "candidate_fingerprint": fingerprint,
        "replication_symbol": "ETHUSDT",
        "replication_mode": "LOCKED_FROM_BTC",
    })
    publish("train_screen.json", b2art.canonical_json_bytes(screen))
    manifest = {
        "schema": "track-b-b5-c04-candidate-manifest-v1",
        "state": "COMPLETE",
        "execution_commit_sha": EXECUTION_SHA,
        "candidate_id": c04.CANDIDATE_ID,
        "candidate_fingerprint": fingerprint,
        "candidate_config_sha256": cfg_sha,
        "analytic_dataset_id": cfg["data"]["analytic_dataset_id"],
        "analytic_manifest_sha256": cfg["data"]["analytic_manifest_sha256"],
        "execution_order": list(c04.EXECUTION_ORDER),
        "scenarios": list(c04.SCENARIO_ORDER),
        "economic_split_consumed": "TRAIN",
        "validation_consumed": False,
        "test_consumed": False,
        "slot_consumed": True,
        "candidate_slot": "4/6",
        "vwap_mean_reversion_slot": "1/2",
        "train_screen_state": screen["state"],
        "artifacts": sorted(artifacts, key=lambda item: item["relative_path"]),
    }
    (directory / "candidate_manifest.json").write_bytes(
        b2art.canonical_json_bytes(manifest))
    return directory


def rewrite_manifest(directory: Path, mutate) -> None:
    path = directory / "candidate_manifest.json"
    value = json.loads(path.read_text(encoding="utf-8"))
    mutate(value)
    path.write_bytes(b2art.canonical_json_bytes(value))


def rehash(directory: Path, relative: str) -> None:
    path = directory / relative
    manifest_path = directory / "candidate_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entry = next(item for item in manifest["artifacts"]
                 if item["relative_path"] == relative)
    entry["byte_size"] = path.stat().st_size
    entry["sha256"] = b2art.sha256_file(path)
    manifest_path.write_bytes(b2art.canonical_json_bytes(manifest))


def snapshot_tree(directory: Path) -> dict[str, tuple[int, str]]:
    return {
        path.relative_to(directory).as_posix(): (
            path.stat().st_size, b2art.sha256_file(path))
        for path in sorted(directory.rglob("*")) if path.is_file()
    }


class ConfigAndIdentityTests(unittest.TestCase):
    def test_01_config_schema_exact(self) -> None:
        cfg, schema = c04.load_config_and_schema(ROOT)
        self.assertEqual(b2art.validate_json_schema(cfg, schema), [])

    def test_02_schema_rejects_parameter_change(self) -> None:
        cfg, schema = c04.load_config_and_schema(ROOT)
        cfg["strategy"]["deviation_threshold"] = "0.0010"
        self.assertTrue(b2art.validate_json_schema(cfg, schema))

    def test_03_fingerprint_is_deterministic(self) -> None:
        cfg = config()
        args = (cfg, cfg["data"]["analytic_dataset_id"],
                cfg["data"]["analytic_manifest_sha256"])
        self.assertEqual(c04.candidate_fingerprint(*args),
                         c04.candidate_fingerprint(*args))
        self.assertEqual(len(c04.candidate_fingerprint(*args)), 64)

    def test_04_candidate_and_family_slots(self) -> None:
        candidate = config()["candidate"]
        self.assertEqual((candidate["candidate_slot"],
                          candidate["candidate_slots_total"]), (4, 6))
        self.assertEqual((candidate["family"],
                          candidate["vwap_mean_reversion_slot"]),
                         ("VWAP_MEAN_REVERSION", 1))

    def test_05_run_state_is_frozen_value(self) -> None:
        self.assertIn(c04.CANDIDATE_RUN_STATE,
                      {"AUTHORIZED_ONCE", "CONSUMED"})

    def test_06_execution_order_is_btc_then_eth(self) -> None:
        self.assertEqual(c04.EXECUTION_ORDER, ("BTCUSDT", "ETHUSDT"))

    def test_07_train_only_is_enforced(self) -> None:
        rows = make_rows(day_closes(), split="VALIDATION")
        with self.assertRaises(c04.CandidateIntegrityError):
            c04.generate_signals(rows, symbol="BTCUSDT", config=config())

    def test_08_source_is_180d_dataset(self) -> None:
        data = config()["data"]
        self.assertEqual(data["analytic_dataset_id"],
                         "b34_analytic_d2c50179e5ff5fcf61fa")
        self.assertEqual(
            data["analytic_manifest_sha256"],
            "2d4d2f4fe12557b24e829bbc333a70042e04cd14adcf5ed0baa9d44c8b51d52c")
        self.assertEqual(data["expected_train_bars_per_symbol"], 16128)
        self.assertEqual(data["expected_train_utc_days"], 168)


class VwapFormulaTests(unittest.TestCase):
    def test_09_vwap_is_cumulative_quote_over_volume(self) -> None:
        rows = make_rows(["100", "100"], volumes=["1", "3"],
                         quote_volumes=["100", "320"])
        signals = c04.generate_signals(
            rows, symbol="BTCUSDT", config=config())["signals"]
        self.assertEqual(signals[0]["vwap"], "100")
        self.assertEqual(signals[1]["cumulative_volume"], "4")
        self.assertEqual(signals[1]["cumulative_quote_volume"], "420")
        self.assertEqual(signals[1]["vwap"], "105")
        expected = analytic.decimal_text(
            Decimal("100") / Decimal("105") - Decimal("1"))
        self.assertEqual(signals[1]["deviation"], expected)

    def test_10_current_bar_is_included(self) -> None:
        rows = make_rows(["100", "110"], volumes=["1", "1"],
                         quote_volumes=["100", "110"])
        signals = c04.generate_signals(
            rows, symbol="BTCUSDT", config=config())["signals"]
        self.assertEqual(signals[1]["vwap"], "105")

    def test_11_cumulative_resets_at_utc_day_start(self) -> None:
        result = signal_result(days=2)
        signals = result["signals"]
        self.assertEqual(signals[96]["bar_index_in_day"], 0)
        self.assertEqual(signals[96]["cumulative_volume"], "1")
        self.assertEqual(signals[96]["previous_deviation"], "")
        self.assertNotEqual(signals[95]["utc_day"], signals[96]["utc_day"])

    def test_12_previous_deviation_chains_within_day(self) -> None:
        signals = signal_result()["signals"]
        self.assertEqual(signals[0]["previous_deviation"], "")
        self.assertEqual(signals[1]["previous_deviation"],
                         signals[0]["deviation"])

    def test_13_zero_volume_fails_closed(self) -> None:
        rows = make_rows(["100", "100"], volumes=["1", "0"])
        with self.assertRaises(analytic.B34Error):
            c04.generate_signals(rows, symbol="BTCUSDT", config=config())

    def test_14_negative_quote_volume_fails_closed(self) -> None:
        rows = make_rows(["100", "100"], quote_volumes=["100", "-1"])
        with self.assertRaises(analytic.B34Error):
            c04.generate_signals(rows, symbol="BTCUSDT", config=config())

    def test_15_non_positive_close_fails_closed(self) -> None:
        rows = make_rows(["100", "0"])
        with self.assertRaises(analytic.B34Error):
            c04.generate_signals(rows, symbol="BTCUSDT", config=config())

    def test_16_non_finite_value_fails_closed(self) -> None:
        rows = make_rows(["100", "100"])
        rows[1]["quote_volume"] = "NaN"
        with self.assertRaises(analytic.B34Error):
            c04.generate_signals(rows, symbol="BTCUSDT", config=config())

    def test_17_day_must_start_at_0000(self) -> None:
        rows = make_rows(["100"] * 4, start_ms=START_MS + INTERVAL_MS)
        with self.assertRaises(c04.CandidateIntegrityError):
            c04.generate_signals(rows, symbol="BTCUSDT", config=config())

    def test_18_gap_is_rejected(self) -> None:
        rows = make_rows(day_closes())
        rows[10]["bar_open_ms"] = str(int(rows[10]["bar_open_ms"]) + INTERVAL_MS)
        rows[10]["decision_time_ms"] = str(
            int(rows[10]["decision_time_ms"]) + INTERVAL_MS)
        with self.assertRaises(c04.CandidateIntegrityError):
            c04.generate_signals(rows, symbol="BTCUSDT", config=config())

    def test_19_future_change_does_not_alter_past(self) -> None:
        closes = day_closes()
        before = c04.generate_signals(
            make_rows(closes), symbol="BTCUSDT", config=config())["signals"]
        closes[-1] = Decimal("1000")
        after = c04.generate_signals(
            make_rows(closes), symbol="BTCUSDT", config=config())["signals"]
        self.assertEqual(before[:-1], after[:-1])


class SignalTimingAndActivityTests(unittest.TestCase):
    def test_20_down_cross_requests_long(self) -> None:
        row = signal_result({3: "99.7"})["signals"][3]
        self.assertEqual((row["raw_signal"], row["requested_exposure"]),
                         ("CROSS_DOWN", 1))

    def test_21_up_cross_requests_short(self) -> None:
        row = signal_result({3: "100.3"})["signals"][3]
        self.assertEqual((row["raw_signal"], row["requested_exposure"]),
                         ("CROSS_UP", -1))

    def test_22_equality_with_threshold_does_not_enter(self) -> None:
        long_row = signal_result({3: "99.8"})["signals"][3]
        short_row = signal_result({3: "100.2"})["signals"][3]
        self.assertEqual(long_row["requested_exposure"], 0)
        self.assertEqual(short_row["requested_exposure"], 0)

    def test_23_cross_is_required_not_level(self) -> None:
        result = signal_result({2: "99.7", 3: "99.7"})
        signals = result["signals"]
        self.assertEqual(signals[2]["blocked_by_warmup"], "true")
        self.assertEqual(signals[3]["raw_signal"], "NONE")
        self.assertEqual(signals[3]["requested_exposure"], 0)
        self.assertEqual(sum(result["entries_by_day"].values()), 0)

    def test_24_lag_is_exactly_one_bar(self) -> None:
        signals = signal_result({3: "99.7"})["signals"]
        self.assertEqual(signals[3]["executed_exposure"], 0)
        self.assertEqual(signals[4]["executed_exposure"], 1)

    def test_25_first_decision_0045_executes_0100(self) -> None:
        signals = signal_result({3: "99.7"})["signals"]
        self.assertEqual(c04._minute_offset(int(signals[3]["bar_open_ms"])), 45)
        self.assertEqual(c04._minute_offset(int(signals[4]["bar_open_ms"])), 60)
        self.assertEqual(signals[4]["executed_exposure"], 1)

    def test_26_warmup_blocks_earlier_decisions(self) -> None:
        row = signal_result({1: "99.7"})["signals"][1]
        self.assertEqual((row["requested_exposure"], row["blocked_by_warmup"]),
                         (0, "true"))

    def test_27_last_decision_1930_executes_1945(self) -> None:
        signals = signal_result({78: "99.7"})["signals"]
        self.assertEqual(signals[78]["requested_exposure"], 1)
        self.assertEqual(signals[79]["executed_exposure"], 1)

    def test_28_decision_1945_is_blocked(self) -> None:
        row = signal_result({79: "99.7"})["signals"][79]
        self.assertEqual((row["requested_exposure"],
                          row["blocked_by_entry_window"]), (0, "true"))

    def test_29_long_exits_when_deviation_reaches_zero(self) -> None:
        signals = signal_result({3: "99.7", 4: "99.7", 5: "100"})["signals"]
        row = signals[5]
        self.assertEqual((row["requested_exposure"], row["structural_exit"],
                          row["reason"]),
                         (0, "true", "VWAP_REVERSION_EXIT_LONG"))
        self.assertEqual(signals[6]["executed_exposure"], 0)

    def test_30_short_exits_when_deviation_reaches_zero(self) -> None:
        signals = signal_result({3: "100.3", 4: "100.3", 5: "100"})["signals"]
        row = signals[5]
        self.assertEqual((row["requested_exposure"], row["structural_exit"],
                          row["reason"]),
                         (0, "true", "VWAP_REVERSION_EXIT_SHORT"))

    def test_31_only_one_entry_per_day(self) -> None:
        overrides = {index: "99.7" for index in range(3, 20)}
        overrides[20] = "100.1"
        overrides[21] = "100"
        overrides[25] = "99.7"
        result = signal_result(overrides)
        self.assertEqual(sum(result["entries_by_day"].values()), 1)

    def test_32_exit_does_not_restore_reentry(self) -> None:
        overrides = {3: "99.7", 4: "99.7", 5: "100", 8: "99.7"}
        row = signal_result(overrides)["signals"][8]
        self.assertEqual((row["requested_exposure"],
                          row["blocked_by_daily_entry_consumed"]), (0, "true"))

    def test_33_no_direct_flip(self) -> None:
        overrides = {3: "99.7", 4: "100.5", 5: "100.5"}
        exposures = [row["executed_exposure"]
                     for row in signal_result(overrides)["signals"]]
        self.assertFalse(any(a * b == -1 for a, b in zip(exposures, exposures[1:])))

    def test_34_time_stop_is_exactly_16_bars(self) -> None:
        overrides = {index: "99.7" for index in range(3, 96)}
        result = signal_result(overrides)
        lengths = c04._holding_lengths(
            [row["executed_exposure"] for row in result["signals"]])
        self.assertEqual(max(lengths), 16)
        self.assertEqual(sum(row["time_stop"] == "true"
                             for row in result["signals"]), 1)

    def test_35_absolute_limit_is_24(self) -> None:
        self.assertEqual(config()["strategy"]["absolute_max_hold_bars"], 24)

    def test_36_forced_flat_is_2345(self) -> None:
        row = signal_result()["signals"][-1]
        self.assertEqual((c04._minute_offset(int(row["bar_open_ms"])),
                          row["forced_flat"], row["requested_exposure"],
                          row["executed_exposure"]), (1425, "true", 0, 0))

    def test_37_overnight_is_zero(self) -> None:
        overrides = {index: "99.7" for index in range(3, 96)}
        result = signal_result(overrides, days=2)
        closes: list[Decimal] = day_closes() + day_closes()
        for index, value in overrides.items():
            closes[index] = Decimal(str(value))
        rows = make_rows(closes)
        engine = backtester.run_backtest(
            rows, result["targets"], symbol="BTCUSDT",
            config=c04._scenario_b34_config(
                b34ext.load_config_and_schema(ROOT)[0], config(), "BASE"))
        self.assertEqual(engine["summary"]["overnight_positions"], 0)


class CostsScenariosAndScreenTests(unittest.TestCase):
    def test_38_fee_is_exact(self) -> None:
        self.assertEqual(config()["costs"]["fee_taker_per_side"], "0.0005")

    def test_39_slippage_scenarios_are_exact(self) -> None:
        scenarios = config()["costs"]["scenarios"]
        self.assertEqual(scenarios["BASE"], {"BTCUSDT": 1, "ETHUSDT": 2})
        self.assertEqual(scenarios["ADVERSE"], {"BTCUSDT": 3, "ETHUSDT": 5})
        self.assertEqual(scenarios["STRESS"], {"BTCUSDT": 8, "ETHUSDT": 12})

    def test_40_threshold_is_eth_adverse_round_trip(self) -> None:
        strategy = config()["strategy"]
        self.assertEqual(strategy["deviation_threshold"], "0.0020")
        eth_adverse = config()["costs"]["scenarios"]["ADVERSE"]["ETHUSDT"]
        fee = Decimal(config()["costs"]["fee_taker_per_side"])
        self.assertEqual(
            Decimal(strategy["deviation_threshold"]),
            2 * (fee + Decimal(5) / Decimal(10000)))
        self.assertEqual(eth_adverse, 5)

    def test_41_scenarios_preserve_targets(self) -> None:
        overrides = {index: "99.7" for index in range(3, 96)}
        result = signal_result(overrides)
        closes = day_closes(overrides)
        rows = make_rows(closes)
        b34_cfg = b34ext.load_config_and_schema(ROOT)[0]
        signatures = []
        for scenario in c04.SCENARIO_ORDER:
            engine = backtester.run_backtest(
                rows, result["targets"], symbol="BTCUSDT",
                config=c04._scenario_b34_config(b34_cfg, config(), scenario))
            signatures.append([(row["requested_exposure"],
                                row["executed_exposure"])
                               for row in engine["rows"]])
        self.assertEqual(signatures[0], signatures[1])
        self.assertEqual(signatures[0], signatures[2])

    def test_42_screen_pass(self) -> None:
        state = c04.evaluate_train_screen(
            screen_summaries(), config(), c04.clean_technical_context(),
            EXECUTION_SHA)["state"]
        self.assertEqual(state, "TRAIN_SCREEN_PASS")

    def test_43_screen_fail_on_negative_net(self) -> None:
        state = c04.evaluate_train_screen(
            screen_summaries(base_net="-0.01"), config(),
            c04.clean_technical_context(), EXECUTION_SHA)["state"]
        self.assertEqual(state, "TRAIN_SCREEN_FAIL")

    def test_44_screen_insufficient_entries(self) -> None:
        state = c04.evaluate_train_screen(
            screen_summaries(entries=29), config(),
            c04.clean_technical_context(), EXECUTION_SHA)["state"]
        self.assertEqual(state, "TRAIN_INSUFFICIENT_ACTIVITY")

    def test_45_screen_insufficient_days(self) -> None:
        state = c04.evaluate_train_screen(
            screen_summaries(days=29), config(),
            c04.clean_technical_context(), EXECUTION_SHA)["state"]
        self.assertEqual(state, "TRAIN_INSUFFICIENT_ACTIVITY")

    def test_46_more_than_60_entries_is_fail_not_invalid(self) -> None:
        state = c04.evaluate_train_screen(
            screen_summaries(entries=61), config(),
            c04.clean_technical_context(), EXECUTION_SHA)["state"]
        self.assertEqual(state, "TRAIN_SCREEN_FAIL")

    def test_47_turnover_above_120_is_fail(self) -> None:
        state = c04.evaluate_train_screen(
            screen_summaries(turnover="120.5"), config(),
            c04.clean_technical_context(), EXECUTION_SHA)["state"]
        self.assertEqual(state, "TRAIN_SCREEN_FAIL")

    def test_48_technical_precedence(self) -> None:
        context = c04.clean_technical_context()
        context["flip_or_reversal_violations"] = 1
        state = c04.evaluate_train_screen(
            screen_summaries(), config(), context, EXECUTION_SHA)["state"]
        self.assertEqual(state, "TECHNICALLY_INVALID")

    def test_49_stress_is_diagnostic_only(self) -> None:
        first = c04.evaluate_train_screen(
            screen_summaries(stress_net="1"), config(),
            c04.clean_technical_context(), EXECUTION_SHA)["state"]
        second = c04.evaluate_train_screen(
            screen_summaries(stress_net="-1"), config(),
            c04.clean_technical_context(), EXECUTION_SHA)["state"]
        self.assertEqual((first, second),
                         ("TRAIN_SCREEN_PASS", "TRAIN_SCREEN_PASS"))


class BundleAndCliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.bundle = build_valid_bundle(Path(cls._tmp.name))

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def copy_bundle(self, parent: Path) -> Path:
        target = parent / c04.CANDIDATE_ID / self.bundle.name
        target.parent.mkdir(parents=True)
        shutil.copytree(self.bundle, target)
        return target

    def assert_consumed(self, output_root: Path) -> None:
        with mock.patch.object(c04, "CANDIDATE_RUN_STATE", "CONSUMED"):
            with self.assertRaises(c04.OutputConflictError) as caught:
                c04.run_c04(output_root=output_root, root=ROOT)
        self.assertEqual(
            str(caught.exception),
            "B5-C04 is consumed; economic rerun is forbidden")

    def test_50_exact_17_artifact_bundle_verifies(self) -> None:
        verified = c04.verify_candidate_manifest(self.bundle, ROOT)
        self.assertEqual((verified["state"], verified["artifact_count"]),
                         ("COMPLETE", 17))

    def test_51_missing_artifact_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copy_bundle(Path(tmp))
            (directory / "signals/BTCUSDT.csv").unlink()
            with self.assertRaises(c04.CandidateIntegrityError):
                c04.verify_candidate_manifest(directory, ROOT)

    def test_52_extra_artifact_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copy_bundle(Path(tmp))
            (directory / "extra.txt").write_text("extra", encoding="utf-8")
            with self.assertRaises(c04.CandidateIntegrityError):
                c04.verify_candidate_manifest(directory, ROOT)

    def test_53_corrupt_hash_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copy_bundle(Path(tmp))
            path = directory / "train_screen.json"
            path.write_bytes(path.read_bytes() + b" ")
            with self.assertRaises(c04.CandidateIntegrityError):
                c04.verify_candidate_manifest(directory, ROOT)

    def test_54_duplicate_manifest_path_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copy_bundle(Path(tmp))
            rewrite_manifest(directory, lambda value: value["artifacts"].append(
                copy.deepcopy(value["artifacts"][0])))
            with self.assertRaises(c04.CandidateIntegrityError):
                c04.verify_candidate_manifest(directory, ROOT)

    def test_55_unsafe_manifest_path_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copy_bundle(Path(tmp))
            rewrite_manifest(directory, lambda value: value["artifacts"][0].update(
                {"relative_path": "../escape"}))
            with self.assertRaises(c04.CandidateIntegrityError):
                c04.verify_candidate_manifest(directory, ROOT)

    def test_56_signal_regeneration_rejects_tampering(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copy_bundle(Path(tmp))
            path = directory / "signals/BTCUSDT.csv"
            rows = list(csv.DictReader(io.StringIO(
                path.read_text(encoding="utf-8"))))
            rows[10]["deviation"] = "-0.01"
            path.write_bytes(analytic.csv_bytes(rows, c04.SIGNAL_COLUMNS))
            rehash(directory, "signals/BTCUSDT.csv")
            with self.assertRaises(c04.CandidateIntegrityError):
                c04.verify_candidate_manifest(directory, ROOT)

    def test_57_summary_regeneration_rejects_tampering(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copy_bundle(Path(tmp))
            relative = "summaries/BASE/BTCUSDT.json"
            path = directory / relative
            value = json.loads(path.read_text(encoding="utf-8"))
            value["net_return"] = "1"
            path.write_bytes(b2art.canonical_json_bytes(value))
            rehash(directory, relative)
            with self.assertRaises(c04.CandidateIntegrityError):
                c04.verify_candidate_manifest(directory, ROOT)

    def test_58_wrong_slot_metadata_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copy_bundle(Path(tmp))
            rewrite_manifest(directory, lambda value: value.update(
                {"candidate_slot": "3/6"}))
            with self.assertRaises(c04.CandidateIntegrityError):
                c04.verify_candidate_manifest(directory, ROOT)

    def test_59_no_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "artifact"
            b2art.atomic_create_bytes(path, b"one")
            with self.assertRaises(b2art.RunConflictError):
                b2art.atomic_create_bytes(path, b"two")

    def test_60_cli_accepts_run_c04_without_overrides(self) -> None:
        parsed = cli.build_parser().parse_args(
            ["run-c04", "--output-root", "data/track_b/b5"])
        self.assertEqual(parsed.command, "run-c04")
        with self.assertRaises(SystemExit):
            cli.build_parser().parse_args(
                ["run-c04", "--output-root", "x", "--threshold", "0"])

    def test_61_cli_preserves_c01_c02_c03(self) -> None:
        for command in ("run-c01", "run-c02", "run-c03"):
            self.assertEqual(cli.build_parser().parse_args(
                [command, "--output-root", "x"]).command, command)

    def test_62_post_candidate_authorizations_false(self) -> None:
        auth = config()["authorizations"]
        for key in ("validation_consumption_allowed", "test_consumption_allowed",
                    "testnet_allowed", "shadow_allowed", "live_allowed",
                    "trading_allowed", "real_money_allowed",
                    "optimization_allowed", "strategy_search_allowed",
                    "retuning_allowed"):
            self.assertFalse(auth[key], key)

    def test_63_consumed_run_rejects_original_output_root(self) -> None:
        self.assert_consumed(ROOT / "data/track_b/b5")

    def test_64_consumed_run_rejects_empty_alternate_output_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "alternate-output-root"
            output.mkdir()
            self.assertEqual(list(output.iterdir()), [])
            self.assert_consumed(output)
            self.assertEqual(list(output.iterdir()), [])

    def test_65_consumed_run_rejects_simulated_other_drive(self) -> None:
        self.assert_consumed(Path("Z:/simulated-other-device/c04-output"))

    def test_66_consumed_run_blocks_before_b34(self) -> None:
        with mock.patch.object(c04, "CANDIDATE_RUN_STATE", "CONSUMED"), \
                mock.patch.object(c04.b34ext, "verify") as verify_b34:
            with self.assertRaises(c04.OutputConflictError):
                c04.run_c04(output_root=Path("Z:/never-resolved"), root=ROOT)
        verify_b34.assert_not_called()

    def test_67_consumed_run_blocks_before_filesystem(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "missing" / "nested" / "output"
            self.assert_consumed(output)
            self.assertFalse(output.exists())

    def test_68_consumed_run_blocks_before_evidence_write(self) -> None:
        with mock.patch.object(c04, "CANDIDATE_RUN_STATE", "CONSUMED"), \
                mock.patch.object(c04, "_render_evidence") as render, \
                mock.patch.object(c04.b2art, "atomic_create_bytes") as create, \
                mock.patch.object(c04.b2art, "atomic_write_bytes") as write:
            with self.assertRaises(c04.OutputConflictError):
                c04.run_c04(output_root=Path("Z:/no-output"), root=ROOT)
        render.assert_not_called()
        create.assert_not_called()
        write.assert_not_called()

    def test_69_cli_returns_exit_2_for_consumed_candidate(self) -> None:
        stderr = io.StringIO()
        with mock.patch.object(c04, "CANDIDATE_RUN_STATE", "CONSUMED"), \
                mock.patch("sys.stderr", stderr):
            status = cli.main([
                "run-c04", "--output-root", "Z:/alternate-c04-output"])
        self.assertEqual(status, 2)
        self.assertIn(
            "B5 C04 FAIL: B5-C04 is consumed; economic rerun is forbidden",
            stderr.getvalue())

    def test_70_read_only_manifest_verifier_remains_operational(self) -> None:
        verified = c04.verify_candidate_manifest(self.bundle, ROOT)
        self.assertEqual((verified["state"], verified["artifact_count"]),
                         ("COMPLETE", 17))

    def test_71_consumed_run_leaves_existing_artifacts_intact(self) -> None:
        before = snapshot_tree(self.bundle)
        self.assert_consumed(ROOT / "data/track_b/b5")
        self.assertEqual(snapshot_tree(self.bundle), before)

    def test_72_validation_and_test_remain_unconsumed(self) -> None:
        verified = c04.verify_candidate_manifest(self.bundle, ROOT)
        self.assertFalse(verified["manifest"]["validation_consumed"])
        self.assertFalse(verified["manifest"]["test_consumed"])
        auth = config()["authorizations"]
        self.assertFalse(auth["validation_consumption_allowed"])
        self.assertFalse(auth["test_consumption_allowed"])


if __name__ == "__main__":
    unittest.main()
