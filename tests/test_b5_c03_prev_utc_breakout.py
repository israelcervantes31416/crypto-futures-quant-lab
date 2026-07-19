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
from b34 import analytic, backtester
from b5 import cli
from b5 import c03_prev_utc_breakout as c03


ROOT = Path(__file__).resolve().parents[1]
START_MS = 1781740800000
INTERVAL_MS = 900000
EXECUTION_SHA = "a" * 40


def config() -> dict:
    return copy.deepcopy(c03.load_config_and_schema(ROOT)[0])


def make_rows(marks: list[Decimal | str], *, start_ms: int = START_MS,
              symbol: str = "BTCUSDT", split: str = "TRAIN") -> list[dict]:
    rows: list[dict] = []
    previous = Decimal(str(marks[0])) if marks else Decimal("1")
    for index, raw in enumerate(marks):
        mark = Decimal(str(raw))
        opened = start_ms + index * INTERVAL_MS
        rows.append({
            "symbol": symbol,
            "bar_open_ms": str(opened),
            "decision_time_ms": str(opened + INTERVAL_MS),
            "split_label": split,
            "mark_open": analytic.decimal_text(previous),
            "mark_close": analytic.decimal_text(mark),
            "funding_events": "[]",
            "funding_event_count": "0",
        })
        previous = mark
    return rows


def two_day_marks(day_one: list[Decimal | str] | None = None) -> list[Decimal]:
    prior = [Decimal("100")] * 96
    prior[20] = Decimal("101")
    prior[40] = Decimal("99")
    current = [Decimal("100")] * 96 if day_one is None else [
        Decimal(str(value)) for value in day_one]
    return prior + current


def signal_result(day_one: list[Decimal | str] | None = None,
                  *, symbol: str = "BTCUSDT") -> dict:
    return c03.generate_signals(
        make_rows(two_day_marks(day_one), symbol=symbol),
        symbol=symbol, config=config())


def screen_summaries(*, entries: int = 10, days: int = 5,
                     base_net: str = "0.01", adverse_net: str = "0.001",
                     stress_net: str = "-0.1",
                     drawdown: str = "0.01") -> dict:
    def item(net: str) -> dict:
        return {
            "entries": entries,
            "active_days": days,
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
    fingerprint = c03.candidate_fingerprint(
        cfg, cfg["data"]["analytic_dataset_id"],
        cfg["data"]["analytic_manifest_sha256"])
    directory = parent / c03.CANDIDATE_ID / fingerprint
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
        "schema": "track-b-b5-c03-source-reference-v1",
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
    b34_cfg = analytic.load_config_and_schema(ROOT)[0]
    rows = make_rows([Decimal("1")] * 1728)
    cfg_sha = hashlib.sha256(b2art.canonical_json_bytes(cfg)).hexdigest()
    runs: dict[str, dict[str, dict]] = {}
    summaries: dict[str, dict[str, dict]] = {}
    for symbol in c03.EXECUTION_ORDER:
        symbol_rows = copy.deepcopy(rows)
        for row in symbol_rows:
            row["symbol"] = symbol
        signals = c03.generate_signals(
            symbol_rows, symbol=symbol, config=cfg)
        publish(f"signals/{symbol}.csv", signals["csv_bytes"])
        runs[symbol] = {}
        summaries[symbol] = {}
        for scenario in c03.SCENARIO_ORDER:
            engine = backtester.run_backtest(
                symbol_rows, signals["targets"], symbol=symbol,
                config=c03._scenario_b34_config(b34_cfg, cfg, scenario))
            summary = c03.summarize_result(
                scenario=scenario, symbol=symbol, signal_result=signals,
                engine_result=engine, config=cfg, fingerprint=fingerprint,
                execution_commit_sha=EXECUTION_SHA)
            publish(f"ledgers/{scenario}/{symbol}.csv", engine["csv_bytes"])
            publish(f"summaries/{scenario}/{symbol}.json",
                    b2art.canonical_json_bytes(summary))
            summaries[symbol][scenario] = summary
            runs[symbol][scenario] = {
                "signals": signals["signals"], "ledger": engine["rows"]}
    technical = c03.derive_technical_context(
        runs=runs, config=cfg,
        candidate_fingerprints={symbol: fingerprint for symbol in c03.EXECUTION_ORDER},
        initial_config_sha256=cfg_sha, final_config_sha256=cfg_sha,
        validation_consumed=False, test_consumed=False)
    screen = c03.evaluate_train_screen(
        summaries["BTCUSDT"], cfg, technical, EXECUTION_SHA)
    screen.update({
        "candidate_fingerprint": fingerprint,
        "replication_symbol": "ETHUSDT",
        "replication_mode": "LOCKED_FROM_BTC",
    })
    publish("train_screen.json", b2art.canonical_json_bytes(screen))
    manifest = {
        "schema": "track-b-b5-c03-candidate-manifest-v1",
        "state": "COMPLETE",
        "execution_commit_sha": EXECUTION_SHA,
        "candidate_id": c03.CANDIDATE_ID,
        "candidate_fingerprint": fingerprint,
        "candidate_config_sha256": cfg_sha,
        "analytic_dataset_id": cfg["data"]["analytic_dataset_id"],
        "analytic_manifest_sha256": cfg["data"]["analytic_manifest_sha256"],
        "execution_order": list(c03.EXECUTION_ORDER),
        "scenarios": list(c03.SCENARIO_ORDER),
        "economic_split_consumed": "TRAIN",
        "validation_consumed": False,
        "test_consumed": False,
        "slot_consumed": True,
        "candidate_slot": "3/6",
        "session_breakout_15m_slot": "1/2",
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
        cfg, schema = c03.load_config_and_schema(ROOT)
        self.assertEqual(b2art.validate_json_schema(cfg, schema), [])

    def test_02_schema_rejects_parameter_change(self) -> None:
        cfg, schema = c03.load_config_and_schema(ROOT)
        cfg["strategy"]["max_daily_entries_per_symbol"] = 2
        self.assertTrue(b2art.validate_json_schema(cfg, schema))

    def test_03_fingerprint_is_deterministic(self) -> None:
        cfg = config()
        args = (cfg, cfg["data"]["analytic_dataset_id"],
                cfg["data"]["analytic_manifest_sha256"])
        self.assertEqual(c03.candidate_fingerprint(*args),
                         c03.candidate_fingerprint(*args))
        self.assertEqual(len(c03.candidate_fingerprint(*args)), 64)

    def test_04_candidate_and_family_slots(self) -> None:
        candidate = config()["candidate"]
        self.assertEqual((candidate["candidate_slot"],
                          candidate["candidate_slots_total"]), (3, 6))
        self.assertEqual((candidate["family"],
                          candidate["session_breakout_15m_slot"]),
                         ("SESSION_BREAKOUT", 1))

    def test_05_post_run_state_is_consumed(self) -> None:
        self.assertEqual(c03.CANDIDATE_RUN_STATE, "CONSUMED")

    def test_06_execution_order_is_btc_then_eth(self) -> None:
        self.assertEqual(c03.EXECUTION_ORDER, ("BTCUSDT", "ETHUSDT"))

    def test_07_train_only_is_enforced(self) -> None:
        rows = make_rows(two_day_marks(), split="VALIDATION")
        with self.assertRaises(c03.CandidateIntegrityError):
            c03.generate_signals(rows, symbol="BTCUSDT", config=config())


class PreviousUtcDayLevelTests(unittest.TestCase):
    def test_08_utc_day_has_96_bars(self) -> None:
        levels = c03.previous_day_levels(
            make_rows(two_day_marks()), symbol="BTCUSDT", config=config())
        second = levels[min(levels) + 1]
        self.assertEqual(second["previous_day_bar_count"], 96)
        self.assertTrue(second["previous_day_eligible"])

    def test_09_first_train_day_is_warmup(self) -> None:
        result = signal_result()
        self.assertTrue(all(row["blocked_by_previous_day_warmup"] == "true"
                            for row in result["signals"][:96]))

    def test_10_incomplete_previous_day_is_ineligible(self) -> None:
        marks = [Decimal("100")] * 95
        rows = make_rows(marks)
        rows += make_rows([Decimal("100")], start_ms=START_MS + c03.DAY_MS)
        levels = c03.previous_day_levels(
            rows, symbol="BTCUSDT", config=config())
        self.assertFalse(levels[START_MS // c03.DAY_MS + 1][
            "previous_day_eligible"])

    def test_11_duplicate_previous_bar_is_rejected(self) -> None:
        rows = make_rows(two_day_marks())
        rows.insert(20, copy.deepcopy(rows[20]))
        with self.assertRaises(c03.CandidateIntegrityError):
            c03.previous_day_levels(rows, symbol="BTCUSDT", config=config())

    def test_12_levels_use_only_previous_day(self) -> None:
        levels = c03.previous_day_levels(
            make_rows(two_day_marks()), symbol="BTCUSDT", config=config())
        second = levels[min(levels) + 1]
        self.assertEqual((second["previous_day_high_close"],
                          second["previous_day_low_close"]),
                         (Decimal("101"), Decimal("99")))

    def test_13_levels_are_constant_during_current_day(self) -> None:
        signals = signal_result([Decimal("100") + Decimal(i) / 100
                                 for i in range(96)])["signals"][96:]
        self.assertEqual(len({row["previous_day_high_close"] for row in signals}), 1)
        self.assertEqual(len({row["previous_day_low_close"] for row in signals}), 1)

    def test_14_current_bar_is_excluded_from_levels(self) -> None:
        current = [Decimal("100")] * 96
        current[0] = Decimal("1000")
        signals = signal_result(current)["signals"]
        self.assertEqual(signals[96]["previous_day_high_close"], "101")

    def test_15_future_change_does_not_alter_past(self) -> None:
        marks = two_day_marks()
        before = c03.generate_signals(
            make_rows(marks), symbol="BTCUSDT", config=config())["signals"]
        marks[-1] = Decimal("1000")
        after = c03.generate_signals(
            make_rows(marks), symbol="BTCUSDT", config=config())["signals"]
        self.assertEqual(before[:-1], after[:-1])


class SignalTimingAndActivityTests(unittest.TestCase):
    def test_16_strict_high_breakout_requests_long(self) -> None:
        current = [Decimal("100")] * 96
        current[0] = Decimal("102")
        self.assertEqual(signal_result(current)["signals"][96][
            "requested_exposure"], 1)

    def test_17_strict_low_breakout_requests_short(self) -> None:
        current = [Decimal("100")] * 96
        current[0] = Decimal("98")
        self.assertEqual(signal_result(current)["signals"][96][
            "requested_exposure"], -1)

    def test_18_equal_high_does_not_enter(self) -> None:
        current = [Decimal("100")] * 96
        current[0] = Decimal("101")
        self.assertEqual(signal_result(current)["signals"][96][
            "requested_exposure"], 0)

    def test_19_equal_low_does_not_enter(self) -> None:
        current = [Decimal("100")] * 96
        current[0] = Decimal("99")
        self.assertEqual(signal_result(current)["signals"][96][
            "requested_exposure"], 0)

    def test_20_long_exits_on_equal_high(self) -> None:
        current = [Decimal("100")] * 96
        current[:3] = [Decimal("102"), Decimal("102"), Decimal("101")]
        row = signal_result(current)["signals"][98]
        self.assertEqual((row["requested_exposure"], row["structural_exit"]),
                         (0, "true"))

    def test_21_short_exits_on_equal_low(self) -> None:
        current = [Decimal("100")] * 96
        current[:3] = [Decimal("98"), Decimal("98"), Decimal("99")]
        row = signal_result(current)["signals"][98]
        self.assertEqual((row["requested_exposure"], row["structural_exit"]),
                         (0, "true"))

    def test_22_lag_is_exactly_one_bar(self) -> None:
        current = [Decimal("100")] * 96
        current[0] = Decimal("102")
        rows = signal_result(current)["signals"]
        self.assertEqual(rows[96]["executed_exposure"], 0)
        self.assertEqual(rows[97]["executed_exposure"], 1)

    def test_23_no_same_bar_execution(self) -> None:
        current = [Decimal("100")] * 96
        current[0] = Decimal("98")
        row = signal_result(current)["signals"][96]
        self.assertNotEqual(row["requested_exposure"], row["executed_exposure"])

    def test_24_decision_0000_executes_0015(self) -> None:
        current = [Decimal("100")] * 96
        current[0] = Decimal("102")
        rows = signal_result(current)["signals"]
        self.assertEqual(c03._minute_offset(int(rows[96]["bar_open_ms"])), 0)
        self.assertEqual(c03._minute_offset(int(rows[97]["bar_open_ms"])), 15)
        self.assertEqual(rows[97]["executed_exposure"], 1)

    def test_25_decision_1930_executes_1945(self) -> None:
        current = [Decimal("100")] * 96
        current[78] = Decimal("102")
        rows = signal_result(current)["signals"]
        self.assertEqual(rows[96 + 78]["requested_exposure"], 1)
        self.assertEqual(rows[96 + 79]["executed_exposure"], 1)

    def test_26_decision_1945_is_blocked(self) -> None:
        current = [Decimal("100")] * 96
        current[79] = Decimal("102")
        row = signal_result(current)["signals"][96 + 79]
        self.assertEqual((row["requested_exposure"],
                          row["blocked_by_entry_window"]), (0, "true"))

    def test_27_only_one_entry_per_day(self) -> None:
        current = [Decimal("100")] * 96
        current[0:4] = [Decimal("102"), Decimal("102"),
                        Decimal("100"), Decimal("100")]
        current[10] = Decimal("102")
        result = signal_result(current)
        self.assertEqual(sum(result["entries_by_day"].values()), 1)

    def test_28_exit_does_not_restore_reentry(self) -> None:
        current = [Decimal("100")] * 96
        current[0:4] = [Decimal("102"), Decimal("102"),
                        Decimal("100"), Decimal("100")]
        current[10] = Decimal("102")
        row = signal_result(current)["signals"][106]
        self.assertEqual((row["requested_exposure"],
                          row["blocked_by_daily_entry_consumed"]), (0, "true"))

    def test_29_opposite_signal_only_requests_flat(self) -> None:
        current = [Decimal("100")] * 96
        current[:3] = [Decimal("102"), Decimal("102"), Decimal("98")]
        row = signal_result(current)["signals"][98]
        self.assertEqual((row["executed_exposure"], row["requested_exposure"]),
                         (1, 0))

    def test_30_no_direct_flip(self) -> None:
        current = [Decimal("100")] * 96
        current[:3] = [Decimal("102"), Decimal("102"), Decimal("98")]
        exposures = [row["executed_exposure"]
                     for row in signal_result(current)["signals"]]
        self.assertFalse(any(a * b == -1 for a, b in zip(exposures, exposures[1:])))

    def test_31_time_stop_is_exactly_16_bars(self) -> None:
        result = signal_result([Decimal("102")] * 96)
        lengths = c03._holding_lengths(
            [row["executed_exposure"] for row in result["signals"]])
        self.assertEqual(max(lengths), 16)
        self.assertEqual(sum(row["time_stop"] == "true"
                             for row in result["signals"]), 1)

    def test_32_absolute_limit_is_24(self) -> None:
        self.assertEqual(config()["strategy"]["absolute_max_hold_bars"], 24)

    def test_33_forced_flat_is_2345(self) -> None:
        row = signal_result()["signals"][-1]
        self.assertEqual((c03._minute_offset(int(row["bar_open_ms"])),
                          row["forced_flat"], row["requested_exposure"],
                          row["executed_exposure"]), (1425, "true", 0, 0))

    def test_34_overnight_is_zero(self) -> None:
        result = signal_result([Decimal("102")] * 96)
        rows = make_rows(two_day_marks([Decimal("102")] * 96))
        engine = backtester.run_backtest(
            rows, result["targets"], symbol="BTCUSDT",
            config=c03._scenario_b34_config(
                analytic.load_config_and_schema(ROOT)[0], config(), "BASE"))
        self.assertEqual(engine["summary"]["overnight_positions"], 0)


class CostsScenariosAndScreenTests(unittest.TestCase):
    def test_35_fee_is_exact(self) -> None:
        self.assertEqual(config()["costs"]["fee_taker_per_side"], "0.0005")

    def test_36_slippage_scenarios_are_exact(self) -> None:
        scenarios = config()["costs"]["scenarios"]
        self.assertEqual(scenarios["BASE"], {"BTCUSDT": 1, "ETHUSDT": 2})
        self.assertEqual(scenarios["ADVERSE"], {"BTCUSDT": 3, "ETHUSDT": 5})
        self.assertEqual(scenarios["STRESS"], {"BTCUSDT": 8, "ETHUSDT": 12})

    def test_37_funding_is_separate(self) -> None:
        self.assertTrue(config()["costs"]["funding_separate"])

    def test_38_scenarios_preserve_targets(self) -> None:
        result = signal_result([Decimal("102")] * 96)
        rows = make_rows(two_day_marks([Decimal("102")] * 96))
        b34_cfg = analytic.load_config_and_schema(ROOT)[0]
        signatures = []
        for scenario in c03.SCENARIO_ORDER:
            engine = backtester.run_backtest(
                rows, result["targets"], symbol="BTCUSDT",
                config=c03._scenario_b34_config(b34_cfg, config(), scenario))
            signatures.append([(row["requested_exposure"],
                                row["executed_exposure"])
                               for row in engine["rows"]])
        self.assertEqual(signatures[0], signatures[1])
        self.assertEqual(signatures[0], signatures[2])

    def test_39_screen_pass(self) -> None:
        state = c03.evaluate_train_screen(
            screen_summaries(), config(), c03.clean_technical_context(),
            EXECUTION_SHA)["state"]
        self.assertEqual(state, "TRAIN_SCREEN_PASS")

    def test_40_screen_fail(self) -> None:
        state = c03.evaluate_train_screen(
            screen_summaries(base_net="-0.01"), config(),
            c03.clean_technical_context(), EXECUTION_SHA)["state"]
        self.assertEqual(state, "TRAIN_SCREEN_FAIL")

    def test_41_screen_insufficient_entries(self) -> None:
        state = c03.evaluate_train_screen(
            screen_summaries(entries=9), config(),
            c03.clean_technical_context(), EXECUTION_SHA)["state"]
        self.assertEqual(state, "TRAIN_INSUFFICIENT_ACTIVITY")

    def test_42_screen_insufficient_days(self) -> None:
        state = c03.evaluate_train_screen(
            screen_summaries(days=4), config(),
            c03.clean_technical_context(), EXECUTION_SHA)["state"]
        self.assertEqual(state, "TRAIN_INSUFFICIENT_ACTIVITY")

    def test_43_technical_precedence(self) -> None:
        context = c03.clean_technical_context()
        context["flip_or_reversal_violations"] = 1
        state = c03.evaluate_train_screen(
            screen_summaries(), config(), context, EXECUTION_SHA)["state"]
        self.assertEqual(state, "TECHNICALLY_INVALID")

    def test_44_stress_is_diagnostic_only(self) -> None:
        first = c03.evaluate_train_screen(
            screen_summaries(stress_net="1"), config(),
            c03.clean_technical_context(), EXECUTION_SHA)["state"]
        second = c03.evaluate_train_screen(
            screen_summaries(stress_net="-1"), config(),
            c03.clean_technical_context(), EXECUTION_SHA)["state"]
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
        target = parent / c03.CANDIDATE_ID / self.bundle.name
        target.parent.mkdir(parents=True)
        shutil.copytree(self.bundle, target)
        return target

    def assert_consumed(self, output_root: Path) -> None:
        with self.assertRaises(c03.OutputConflictError) as caught:
            c03.run_c03(output_root=output_root, root=ROOT)
        self.assertEqual(
            str(caught.exception),
            "B5-C03 is consumed; economic rerun is forbidden")

    def test_45_exact_17_artifact_bundle_verifies(self) -> None:
        verified = c03.verify_candidate_manifest(self.bundle, ROOT)
        self.assertEqual((verified["state"], verified["artifact_count"]),
                         ("COMPLETE", 17))

    def test_46_missing_artifact_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copy_bundle(Path(tmp))
            (directory / "signals/BTCUSDT.csv").unlink()
            with self.assertRaises(c03.CandidateIntegrityError):
                c03.verify_candidate_manifest(directory, ROOT)

    def test_47_extra_artifact_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copy_bundle(Path(tmp))
            (directory / "extra.txt").write_text("extra", encoding="utf-8")
            with self.assertRaises(c03.CandidateIntegrityError):
                c03.verify_candidate_manifest(directory, ROOT)

    def test_48_corrupt_hash_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copy_bundle(Path(tmp))
            path = directory / "train_screen.json"
            path.write_bytes(path.read_bytes() + b" ")
            with self.assertRaises(c03.CandidateIntegrityError):
                c03.verify_candidate_manifest(directory, ROOT)

    def test_49_duplicate_manifest_path_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copy_bundle(Path(tmp))
            rewrite_manifest(directory, lambda value: value["artifacts"].append(
                copy.deepcopy(value["artifacts"][0])))
            with self.assertRaises(c03.CandidateIntegrityError):
                c03.verify_candidate_manifest(directory, ROOT)

    def test_50_unsafe_manifest_path_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copy_bundle(Path(tmp))
            rewrite_manifest(directory, lambda value: value["artifacts"][0].update(
                {"relative_path": "../escape"}))
            with self.assertRaises(c03.CandidateIntegrityError):
                c03.verify_candidate_manifest(directory, ROOT)

    def test_51_signal_regeneration_rejects_tampering(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copy_bundle(Path(tmp))
            path = directory / "signals/BTCUSDT.csv"
            rows = list(csv.DictReader(io.StringIO(
                path.read_text(encoding="utf-8"))))
            rows[96]["previous_day_high_close"] = "2"
            path.write_bytes(analytic.csv_bytes(rows, c03.SIGNAL_COLUMNS))
            rehash(directory, "signals/BTCUSDT.csv")
            with self.assertRaises(c03.CandidateIntegrityError):
                c03.verify_candidate_manifest(directory, ROOT)

    def test_52_summary_regeneration_rejects_tampering(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copy_bundle(Path(tmp))
            relative = "summaries/BASE/BTCUSDT.json"
            path = directory / relative
            value = json.loads(path.read_text(encoding="utf-8"))
            value["net_return"] = "1"
            path.write_bytes(b2art.canonical_json_bytes(value))
            rehash(directory, relative)
            with self.assertRaises(c03.CandidateIntegrityError):
                c03.verify_candidate_manifest(directory, ROOT)

    def test_53_no_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "artifact"
            b2art.atomic_create_bytes(path, b"one")
            with self.assertRaises(b2art.RunConflictError):
                b2art.atomic_create_bytes(path, b"two")

    def test_54_cli_accepts_run_c03_without_overrides(self) -> None:
        parsed = cli.build_parser().parse_args(
            ["run-c03", "--output-root", "data/track_b/b5"])
        self.assertEqual(parsed.command, "run-c03")
        with self.assertRaises(SystemExit):
            cli.build_parser().parse_args(
                ["run-c03", "--output-root", "x", "--buffer", "1"])

    def test_55_cli_preserves_c01_and_c02(self) -> None:
        self.assertEqual(cli.build_parser().parse_args(
            ["run-c01", "--output-root", "x"]).command, "run-c01")
        self.assertEqual(cli.build_parser().parse_args(
            ["run-c02", "--output-root", "x"]).command, "run-c02")

    def test_56_post_candidate_authorizations_false(self) -> None:
        auth = config()["authorizations"]
        for key in ("validation_consumption_allowed", "test_consumption_allowed",
                    "testnet_allowed", "shadow_allowed", "live_allowed",
                    "trading_allowed", "real_money_allowed",
                    "optimization_allowed", "strategy_search_allowed",
                    "retuning_allowed"):
            self.assertFalse(auth[key], key)

    def test_57_consumed_run_rejects_original_output_root(self) -> None:
        self.assert_consumed(ROOT / "data/track_b/b5")

    def test_58_consumed_run_rejects_empty_alternate_output_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "alternate-output-root"
            output.mkdir()
            self.assertEqual(list(output.iterdir()), [])
            self.assert_consumed(output)
            self.assertEqual(list(output.iterdir()), [])

    def test_59_consumed_run_rejects_simulated_other_drive(self) -> None:
        self.assert_consumed(Path("Z:/simulated-other-device/c03-output"))

    def test_60_consumed_run_blocks_before_b34(self) -> None:
        with mock.patch.object(
                c03.analytic, "verify_analytic_dataset") as verify_b34:
            self.assert_consumed(Path("Z:/never-resolved"))
        verify_b34.assert_not_called()

    def test_61_consumed_run_blocks_before_filesystem(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "missing" / "nested" / "output"
            self.assert_consumed(output)
            self.assertFalse(output.exists())

    def test_62_consumed_run_blocks_before_evidence_write(self) -> None:
        with mock.patch.object(c03, "_render_evidence") as render, \
                mock.patch.object(c03.b2art, "atomic_create_bytes") as create, \
                mock.patch.object(c03.b2art, "atomic_write_bytes") as write:
            self.assert_consumed(Path("Z:/no-output"))
        render.assert_not_called()
        create.assert_not_called()
        write.assert_not_called()

    def test_63_cli_returns_exit_2_for_consumed_candidate(self) -> None:
        stderr = io.StringIO()
        with mock.patch("sys.stderr", stderr):
            status = cli.main([
                "run-c03", "--output-root", "Z:/alternate-c03-output"])
        self.assertEqual(status, 2)
        self.assertIn(
            "B5 C03 FAIL: B5-C03 is consumed; economic rerun is forbidden",
            stderr.getvalue())

    def test_64_read_only_manifest_verifier_remains_operational(self) -> None:
        verified = c03.verify_candidate_manifest(self.bundle, ROOT)
        self.assertEqual((verified["state"], verified["artifact_count"]),
                         ("COMPLETE", 17))

    def test_65_consumed_run_leaves_existing_artifacts_intact(self) -> None:
        before = snapshot_tree(self.bundle)
        self.assert_consumed(ROOT / "data/track_b/b5")
        self.assertEqual(snapshot_tree(self.bundle), before)

    def test_66_consumed_slot_and_screen_remain_exact(self) -> None:
        evidence = (ROOT / c03.EVIDENCE_RELATIVE).read_text(encoding="utf-8")
        self.assertIn("C03 consumido `3/6`", evidence)
        self.assertIn("SESSION_BREAKOUT 15m consumido `1/2`", evidence)
        self.assertIn("**TRAIN_SCREEN_FAIL**", evidence)

    def test_67_validation_and_test_remain_unconsumed(self) -> None:
        verified = c03.verify_candidate_manifest(self.bundle, ROOT)
        self.assertFalse(verified["manifest"]["validation_consumed"])
        self.assertFalse(verified["manifest"]["test_consumed"])
        auth = config()["authorizations"]
        self.assertFalse(auth["validation_consumption_allowed"])
        self.assertFalse(auth["test_consumption_allowed"])


if __name__ == "__main__":
    unittest.main()
