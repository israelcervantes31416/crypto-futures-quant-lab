from __future__ import annotations

import copy
import csv
import hashlib
import io
import json
import shutil
import tempfile
import unittest
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from pathlib import Path
from unittest import mock

from b2data import artifacts as b2art
from b34 import analytic, backtester
from b5 import cli
from b5 import c02_basis_mean_reversion as c02


ROOT = Path(__file__).resolve().parents[1]
START_MS = 1781740800000
INTERVAL_MS = 900000


def config() -> dict:
    return copy.deepcopy(c02.load_config_and_schema(ROOT)[0])


def seed_basis() -> list[Decimal]:
    return [Decimal("-0.001"), Decimal("0.001")] * 16


def append_z(values: list[Decimal], zscore: str) -> None:
    cfg = config()
    mean, sigma, _ = c02.rolling_statistics(
        values[-32:], Decimal("0"), cfg)
    with localcontext() as context:
        context.prec = 50
        context.rounding = ROUND_HALF_EVEN
        values.append(mean + Decimal(zscore) * sigma)


def basis_for_zscores(zscores: list[str]) -> list[Decimal]:
    values = seed_basis()
    for zscore in zscores:
        append_z(values, zscore)
    return values


def make_rows(values: list[Decimal | str], *, start_ms: int = START_MS,
              symbol: str = "BTCUSDT", split: str = "TRAIN") -> list[dict]:
    rows: list[dict] = []
    for index, raw_basis in enumerate(values):
        with localcontext() as context:
            context.prec = 28
            context.rounding = ROUND_HALF_EVEN
            mark = Decimal("1") + Decimal(raw_basis)
            basis = mark / Decimal("1") - Decimal("1")
        opened = start_ms + index * INTERVAL_MS
        rows.append({
            "symbol": symbol,
            "bar_open_ms": str(opened),
            "decision_time_ms": str(opened + INTERVAL_MS),
            "split_label": split,
            "basis_close": analytic.decimal_text(basis),
            "mark_open": "1",
            "mark_close": analytic.decimal_text(mark),
            "index_close": "1",
            "funding_events": "[]",
            "funding_event_count": "0",
        })
    return rows


def signals_for(zscores: list[str], *, start_ms: int = START_MS,
                symbol: str = "BTCUSDT") -> dict:
    return c02.generate_signals(
        make_rows(basis_for_zscores(zscores), start_ms=start_ms, symbol=symbol),
        symbol=symbol, config=config())


def screen_summaries(*, entries: int = 10, days: int = 5,
                     base_net: str = "0.01", adverse_net: str = "0.001",
                     stress_net: str = "-0.1",
                     drawdown: str = "0.01") -> dict:
    def item(net: str, dd: str = drawdown) -> dict:
        return {
            "entries": entries,
            "active_days": days,
            "net_return": net,
            "max_drawdown": dd,
        }
    return {
        "BASE": item(base_net),
        "ADVERSE": item(adverse_net),
        "STRESS": item(stress_net),
    }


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


def clean_runs(executions: list[int] | None = None) -> dict[str, dict[str, dict]]:
    executions = executions or [0, 1, 0]
    runs: dict[str, dict[str, dict]] = {}
    for symbol in c02.EXECUTION_ORDER:
        signals, ledger = technical_rows(executions, symbol=symbol)
        runs[symbol] = {
            scenario: {
                "signals": copy.deepcopy(signals),
                "ledger": copy.deepcopy(ledger),
            }
            for scenario in c02.SCENARIO_ORDER
        }
    return runs


def build_valid_bundle(parent: Path) -> Path:
    cfg = config()
    fingerprint = c02.candidate_fingerprint(
        cfg, cfg["data"]["analytic_dataset_id"],
        cfg["data"]["analytic_manifest_sha256"])
    directory = parent / c02.CANDIDATE_ID / fingerprint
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
        "schema": "track-b-b5-c02-source-reference-v1",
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

    runs: dict[str, dict[str, dict]] = {}
    summaries: dict[str, dict[str, dict]] = {}
    flat_values = [Decimal("0")] * cfg["data"]["expected_train_bars_per_symbol"]
    b34_cfg = analytic.load_config_and_schema(ROOT)[0]
    for symbol in c02.EXECUTION_ORDER:
        rows = make_rows(flat_values, symbol=symbol)
        signal_result = c02.generate_signals(rows, symbol=symbol, config=cfg)
        publish(f"signals/{symbol}.csv", signal_result["csv_bytes"])
        runs[symbol] = {}
        summaries[symbol] = {}
        for scenario in c02.SCENARIO_ORDER:
            engine_cfg = c02._scenario_b34_config(b34_cfg, cfg, scenario)
            engine = backtester.run_backtest(
                rows, signal_result["targets"], symbol=symbol, config=engine_cfg)
            summary = c02.summarize_result(
                scenario=scenario, symbol=symbol, signal_result=signal_result,
                engine_result=engine, config=cfg, fingerprint=fingerprint)
            publish(f"ledgers/{scenario}/{symbol}.csv", engine["csv_bytes"])
            publish(f"summaries/{scenario}/{symbol}.json",
                    b2art.canonical_json_bytes(summary))
            summaries[symbol][scenario] = summary
            runs[symbol][scenario] = {
                "signals": signal_result["signals"],
                "ledger": engine["rows"],
            }

    cfg_sha = hashlib.sha256(b2art.canonical_json_bytes(cfg)).hexdigest()
    technical = c02.derive_technical_context(
        runs=runs, config=cfg,
        candidate_fingerprints={symbol: fingerprint for symbol in c02.EXECUTION_ORDER},
        initial_config_sha256=cfg_sha, final_config_sha256=cfg_sha,
        validation_consumed=False, test_consumed=False)
    screen = c02.evaluate_train_screen(summaries["BTCUSDT"], cfg, technical)
    screen.update({
        "candidate_fingerprint": fingerprint,
        "replication_symbol": "ETHUSDT",
        "replication_mode": "LOCKED_FROM_BTC",
    })
    publish("train_screen.json", b2art.canonical_json_bytes(screen))
    manifest = {
        "schema": "track-b-b5-c02-candidate-manifest-v1",
        "state": "COMPLETE",
        "candidate_id": c02.CANDIDATE_ID,
        "candidate_fingerprint": fingerprint,
        "candidate_config_sha256": cfg_sha,
        "analytic_dataset_id": cfg["data"]["analytic_dataset_id"],
        "analytic_manifest_sha256": cfg["data"]["analytic_manifest_sha256"],
        "execution_order": list(c02.EXECUTION_ORDER),
        "scenarios": list(c02.SCENARIO_ORDER),
        "economic_split_consumed": "TRAIN",
        "validation_consumed": False,
        "test_consumed": False,
        "slot_consumed": True,
        "candidate_slot": "2/6",
        "basis_mean_reversion_15m_slot": "1/2",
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


def rehash_artifact(directory: Path, relative: str) -> None:
    path = directory / relative
    body = path.read_bytes()
    manifest_path = directory / "candidate_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entry = next(item for item in manifest["artifacts"]
                 if item["relative_path"] == relative)
    entry["byte_size"] = len(body)
    entry["sha256"] = hashlib.sha256(body).hexdigest()
    manifest_path.write_bytes(b2art.canonical_json_bytes(manifest))


def snapshot_tree(directory: Path) -> dict[str, tuple[int, str]]:
    return {
        path.relative_to(directory).as_posix(): (
            path.stat().st_size, b2art.sha256_file(path))
        for path in sorted(directory.rglob("*")) if path.is_file()
    }


class ConfigIdentityAndCausalityTests(unittest.TestCase):
    def test_01_config_schema_exact(self) -> None:
        cfg, schema = c02.load_config_and_schema(ROOT)
        self.assertEqual(b2art.validate_json_schema(cfg, schema), [])

    def test_02_schema_rejects_parameter_change(self) -> None:
        cfg, schema = c02.load_config_and_schema(ROOT)
        cfg["strategy"]["lookback_complete_bars"] = 31
        self.assertTrue(b2art.validate_json_schema(cfg, schema))

    def test_03_fingerprint_is_deterministic_sha256(self) -> None:
        cfg = config()
        args = (cfg, cfg["data"]["analytic_dataset_id"],
                cfg["data"]["analytic_manifest_sha256"])
        first = c02.candidate_fingerprint(*args)
        self.assertEqual(first, c02.candidate_fingerprint(*args))
        self.assertEqual(len(first), 64)
        int(first, 16)

    def test_04_candidate_and_family_slots_exact(self) -> None:
        candidate = config()["candidate"]
        self.assertEqual(candidate["candidate_slot"], 2)
        self.assertEqual(candidate["basis_mean_reversion_15m_slot"], 1)
        self.assertEqual(candidate["family"], "BASIS_MEAN_REVERSION")

    def test_05_basis_definition_is_enforced(self) -> None:
        rows = make_rows([Decimal("0")] * 33)
        rows[-1]["basis_close"] = "0.1"
        with self.assertRaises(c02.CandidateIntegrityError):
            c02.generate_signals(rows, symbol="BTCUSDT", config=config())

    def test_06_only_train_is_economic_input(self) -> None:
        rows = make_rows(seed_basis() + [Decimal("-0.01")])
        rows[-1]["split_label"] = "VALIDATION"
        with self.assertRaises(c02.CandidateIntegrityError):
            c02.generate_signals(rows, symbol="BTCUSDT", config=config())

    def test_07_future_change_does_not_alter_past(self) -> None:
        rows = make_rows(basis_for_zscores(["-2", "0.5", "2"]))
        before = c02.generate_signals(
            rows, symbol="BTCUSDT", config=config())["signals"]
        changed = copy.deepcopy(rows)
        changed[-1] = make_rows(
            [Decimal("0.5")], start_ms=int(rows[-1]["bar_open_ms"]))[0]
        after = c02.generate_signals(
            changed, symbol="BTCUSDT", config=config())["signals"]
        self.assertEqual(before[:-1], after[:-1])

    def test_08_signal_columns_are_exact(self) -> None:
        row = signals_for(["0"])["signals"][0]
        self.assertEqual(list(row), c02.SIGNAL_COLUMNS)


class RollingStatisticsTests(unittest.TestCase):
    def test_09_window_uses_exactly_32_previous(self) -> None:
        prior = seed_basis()
        mean, sigma, zscore = c02.rolling_statistics(
            prior, Decimal("0.002"), config())
        self.assertEqual(mean, Decimal("0"))
        self.assertEqual(sigma, Decimal("0.001"))
        self.assertEqual(zscore, Decimal("2"))

    def test_10_current_bar_is_excluded(self) -> None:
        values = seed_basis() + [Decimal("0.9")]
        result = c02.generate_signals(
            make_rows(values), symbol="BTCUSDT", config=config())
        self.assertEqual(result["signals"][32]["basis_mean_previous_32"], "0")

    def test_11_population_variance_divides_by_32(self) -> None:
        mean, sigma, _ = c02.rolling_statistics(
            seed_basis(), Decimal("0"), config())
        variance = sigma * sigma
        expected = sum(((item - mean) ** 2 for item in seed_basis()),
                       Decimal("0")) / Decimal("32")
        self.assertEqual(variance, expected)

    def test_12_population_sigma_is_square_root(self) -> None:
        _, sigma, _ = c02.rolling_statistics(
            seed_basis(), Decimal("0"), config())
        self.assertEqual(sigma, Decimal("0.001"))

    def test_13_zero_sigma_blocks_signal(self) -> None:
        result = c02.generate_signals(
            make_rows([Decimal("0")] * 33), symbol="BTCUSDT", config=config())
        row = result["signals"][32]
        self.assertEqual(row["blocked_by_zero_sigma"], "true")
        self.assertEqual(row["requested_exposure"], 0)

    def test_14_warmup_is_exactly_32(self) -> None:
        rows = signals_for(["-2"])["signals"]
        self.assertEqual(sum(row["blocked_by_warmup"] == "true" for row in rows), 32)
        self.assertEqual(rows[32]["blocked_by_warmup"], "false")

    def test_15_window_crosses_midnight(self) -> None:
        start = START_MS - 8 * 60 * 60_000
        rows = signals_for(["-2"], start_ms=start)["signals"]
        self.assertEqual(rows[32]["bar_open_ms"] % c02.DAY_MS, 0)
        self.assertNotEqual(rows[32]["basis_sigma_previous_32"], "")

    def test_16_wrong_window_length_rejected(self) -> None:
        with self.assertRaises(c02.CandidateIntegrityError):
            c02.rolling_statistics(seed_basis()[:-1], Decimal("0"), config())


class SignalStateTests(unittest.TestCase):
    def test_17_strict_long_entry(self) -> None:
        self.assertEqual(c02._raw_signal(Decimal("-1.5001"), 0, config()), "LONG")

    def test_18_negative_threshold_equality_does_not_enter(self) -> None:
        self.assertEqual(c02._raw_signal(Decimal("-1.5"), 0, config()), "NONE")

    def test_19_strict_short_entry(self) -> None:
        self.assertEqual(c02._raw_signal(Decimal("1.5001"), 0, config()), "SHORT")

    def test_20_positive_threshold_equality_does_not_enter(self) -> None:
        self.assertEqual(c02._raw_signal(Decimal("1.5"), 0, config()), "NONE")

    def test_21_long_exits_at_zero(self) -> None:
        self.assertEqual(c02._raw_signal(Decimal("0"), 1, config()), "EXIT_LONG")

    def test_22_short_exits_at_zero(self) -> None:
        self.assertEqual(c02._raw_signal(Decimal("0"), -1, config()), "EXIT_SHORT")

    def test_23_signal_fills_with_one_bar_lag(self) -> None:
        rows = signals_for(["-2", "-0.5"])["signals"]
        self.assertEqual(rows[32]["requested_exposure"], 1)
        self.assertEqual(rows[32]["executed_exposure"], 0)
        self.assertEqual(rows[33]["executed_exposure"], 1)

    def test_24_no_same_bar_execution(self) -> None:
        row = signals_for(["-2"])["signals"][32]
        self.assertNotEqual(row["requested_exposure"], row["executed_exposure"])

    def test_25_repeated_signal_creates_no_new_entry(self) -> None:
        rows = signals_for(["-2", "-2"])["signals"]
        self.assertEqual(rows[33]["entry_count_day"], 1)
        self.assertEqual(rows[33]["reason"], "SAME_DIRECTION_HELD")

    def test_26_opposite_extreme_requests_reversal(self) -> None:
        rows = signals_for(["-2", "2", "0.5"])["signals"]
        self.assertEqual(rows[33]["requested_exposure"], -1)
        self.assertEqual(rows[34]["executed_exposure"], -1)

    def test_27_reversal_turnover_is_two(self) -> None:
        rows = make_rows(basis_for_zscores(["-2", "2", "-0.5", "0"]))
        targets = c02.generate_signals(
            rows, symbol="BTCUSDT", config=config())["targets"]
        engine_cfg = c02._scenario_b34_config(
            analytic.load_config_and_schema(ROOT)[0], config(), "BASE")
        ledger = backtester.run_backtest(
            rows, targets, symbol="BTCUSDT", config=engine_cfg)["rows"]
        self.assertEqual(ledger[34]["turnover"], "2")

    def test_28_exit_to_flat_does_not_count_as_entry(self) -> None:
        rows = signals_for(["-2", "0", "0.5"])["signals"]
        self.assertEqual(rows[34]["executed_exposure"], 0)
        self.assertEqual(rows[34]["entry_count_day"], 1)

    def test_29_exposure_domain_is_bounded(self) -> None:
        rows = signals_for(["-2", "2", "-2", "2"])["signals"]
        self.assertLessEqual(
            {int(row["executed_exposure"]) for row in rows}, {-1, 0, 1})


class TimingHoldingAndActivityTests(unittest.TestCase):
    def test_30_daily_limit_is_four_entries(self) -> None:
        rows = signals_for(["-2", "2", "-2", "2", "-2", "2"])["signals"]
        self.assertEqual(max(row["entry_count_day"] for row in rows), 4)
        self.assertTrue(any(row["blocked_by_daily_limit"] == "true" for row in rows))

    def test_31_blocked_reversal_closes_flat(self) -> None:
        rows = signals_for(["-2", "2", "-2", "2", "-2"])["signals"]
        blocked = next(row for row in rows
                       if row["blocked_by_daily_limit"] == "true")
        self.assertEqual(blocked["requested_exposure"], 0)

    def test_32_time_stop_after_exactly_eight_bars(self) -> None:
        rows = signals_for(["-2"] + ["-0.5"] * 10)["signals"]
        stop = next(row for row in rows if row["time_stop"] == "true")
        self.assertEqual(stop["bars_held"], 8)
        self.assertEqual(rows[rows.index(stop) + 1]["executed_exposure"], 0)

    def test_33_absolute_sixteen_violation_is_detected(self) -> None:
        signals, ledger = technical_rows([0] + [1] * 17 + [0])
        context = c02.derive_technical_violations(signals, ledger, config())
        self.assertGreater(context["absolute_holding_limit_violations"], 0)

    def test_34_first_entry_executes_at_0015(self) -> None:
        start = START_MS - 8 * 60 * 60_000
        rows = signals_for(["-2", "-0.5"], start_ms=start)["signals"]
        self.assertEqual(rows[33]["bar_open_ms"] % c02.DAY_MS, 15 * 60_000)

    def test_35_last_entry_1945_is_allowed(self) -> None:
        start = START_MS + (11 * 60 + 30) * 60_000
        row = signals_for(["-2"], start_ms=start)["signals"][32]
        self.assertEqual(row["reason"], "ENTRY_REQUESTED")

    def test_36_entry_after_1945_is_blocked(self) -> None:
        start = START_MS + (11 * 60 + 45) * 60_000
        row = signals_for(["-2"], start_ms=start)["signals"][32]
        self.assertEqual(row["blocked_by_entry_window"], "true")

    def test_37_forced_flat_bar_is_zero(self) -> None:
        rows = c02.generate_signals(
            make_rows([Decimal("0")] * 96), symbol="BTCUSDT",
            config=config())["signals"]
        forced = next(row for row in rows if row["forced_flat"] == "true")
        self.assertEqual((forced["requested_exposure"], forced["executed_exposure"]), (0, 0))

    def test_38_overnight_violation_is_detected(self) -> None:
        signals, ledger = technical_rows(
            [1, 1, 0], start_ms=START_MS + (23 * 60 + 30) * 60_000)
        context = c02.derive_technical_violations(signals, ledger, config())
        self.assertGreater(
            context["forced_flat_violations"] + context["overnight_positions"], 0)


class CostsScenariosAndScreenTests(unittest.TestCase):
    def _engine(self, targets: list[int], scenario: str = "BASE",
                symbol: str = "BTCUSDT", rows: list[dict] | None = None) -> dict:
        rows = rows or make_rows([Decimal("0")] * len(targets), symbol=symbol)
        engine_cfg = c02._scenario_b34_config(
            analytic.load_config_and_schema(ROOT)[0], config(), scenario)
        return backtester.run_backtest(
            rows, targets, symbol=symbol, config=engine_cfg)

    def test_39_fee_per_side_and_flip(self) -> None:
        rows = self._engine([1, -1, 0, 0])["rows"]
        self.assertEqual(rows[1]["fee_cost"], "0.0005")
        self.assertEqual(rows[2]["fee_cost"], "0.001")

    def test_40_three_slippage_scenarios(self) -> None:
        values = [
            self._engine([1, 0, 0], scenario)["rows"][1]["slippage_cost"]
            for scenario in c02.SCENARIO_ORDER
        ]
        self.assertEqual(values, ["0.0001", "0.0003", "0.0008"])

    def test_41_eth_slippage_is_locked(self) -> None:
        values = [
            self._engine([1, 0, 0], scenario, "ETHUSDT")["rows"][1]["slippage_cost"]
            for scenario in c02.SCENARIO_ORDER
        ]
        self.assertEqual(values, ["0.0002", "0.0005", "0.0012"])

    def test_42_funding_is_separate(self) -> None:
        rows = make_rows([Decimal("0")] * 3)
        event = int(rows[1]["bar_open_ms"]) + 1
        rows[1]["funding_events"] = json.dumps([[event, "0.01"]])
        rows[1]["funding_event_count"] = "1"
        ledger = self._engine([1, 0, 0], rows=rows)["rows"][1]
        self.assertEqual(ledger["funding_cashflow"], "-0.01")
        self.assertEqual(ledger["fee_cost"], "0.0005")

    def test_43_scenario_exposures_must_match(self) -> None:
        runs = clean_runs()
        runs["ETHUSDT"]["ADVERSE"]["ledger"][1]["executed_exposure"] = "0"
        context = c02.derive_technical_context(
            runs=runs, config=config(),
            candidate_fingerprints={symbol: "a" * 64 for symbol in c02.EXECUTION_ORDER},
            initial_config_sha256="a" * 64, final_config_sha256="a" * 64,
            validation_consumed=False, test_consumed=False)
        self.assertGreater(context["scenario_exposure_mismatches"], 0)

    def test_44_btc_executes_before_eth(self) -> None:
        self.assertEqual(c02.EXECUTION_ORDER, ("BTCUSDT", "ETHUSDT"))

    def test_45_eth_is_locked_without_retuning(self) -> None:
        candidate = config()["candidate"]
        self.assertEqual(candidate["replication_mode"], "LOCKED_FROM_BTC")
        self.assertFalse(candidate["retuning_allowed"])

    def test_46_screen_pass(self) -> None:
        state = c02.evaluate_train_screen(
            screen_summaries(), config(), c02.clean_technical_context())["state"]
        self.assertEqual(state, "TRAIN_SCREEN_PASS")

    def test_47_screen_fail(self) -> None:
        state = c02.evaluate_train_screen(
            screen_summaries(adverse_net="-0.001"), config(),
            c02.clean_technical_context())["state"]
        self.assertEqual(state, "TRAIN_SCREEN_FAIL")

    def test_48_insufficient_entries(self) -> None:
        state = c02.evaluate_train_screen(
            screen_summaries(entries=9), config(),
            c02.clean_technical_context())["state"]
        self.assertEqual(state, "TRAIN_INSUFFICIENT_ACTIVITY")

    def test_49_insufficient_days(self) -> None:
        state = c02.evaluate_train_screen(
            screen_summaries(days=4), config(),
            c02.clean_technical_context())["state"]
        self.assertEqual(state, "TRAIN_INSUFFICIENT_ACTIVITY")

    def test_50_technical_precedence(self) -> None:
        context = c02.clean_technical_context()
        context["causal_or_integrity_failures"] = 1
        state = c02.evaluate_train_screen(
            screen_summaries(base_net="1", adverse_net="1"), config(), context)["state"]
        self.assertEqual(state, "TECHNICALLY_INVALID")

    def test_51_stress_is_diagnostic_only(self) -> None:
        positive = c02.evaluate_train_screen(
            screen_summaries(stress_net="1"), config(),
            c02.clean_technical_context())["state"]
        negative = c02.evaluate_train_screen(
            screen_summaries(stress_net="-1"), config(),
            c02.clean_technical_context())["state"]
        self.assertEqual((positive, negative),
                         ("TRAIN_SCREEN_PASS", "TRAIN_SCREEN_PASS"))

    def test_52_fingerprint_mismatch_is_technical(self) -> None:
        context = c02.derive_technical_context(
            runs=clean_runs(), config=config(),
            candidate_fingerprints={"BTCUSDT": "a" * 64, "ETHUSDT": "b" * 64},
            initial_config_sha256="a" * 64, final_config_sha256="a" * 64,
            validation_consumed=False, test_consumed=False)
        self.assertGreater(context["fingerprint_mismatches"], 0)

    def test_53_retuning_is_technical(self) -> None:
        context = c02.derive_technical_context(
            runs=clean_runs(), config=config(),
            candidate_fingerprints={symbol: "a" * 64 for symbol in c02.EXECUTION_ORDER},
            initial_config_sha256="a" * 64, final_config_sha256="b" * 64,
            validation_consumed=False, test_consumed=False)
        self.assertEqual(context["retuning_detected"], 1)

    def test_54_reserved_splits_are_sealed(self) -> None:
        auth = config()["authorizations"]
        self.assertFalse(auth["validation_consumption_allowed"])
        self.assertFalse(auth["test_consumption_allowed"])


class BundleAndCliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._source_tmp = tempfile.TemporaryDirectory()
        cls.source_bundle = build_valid_bundle(Path(cls._source_tmp.name))

    @classmethod
    def tearDownClass(cls) -> None:
        cls._source_tmp.cleanup()

    def copied_bundle(self, parent: Path) -> Path:
        target = parent / c02.CANDIDATE_ID / self.source_bundle.name
        target.parent.mkdir(parents=True)
        shutil.copytree(self.source_bundle, target)
        return target

    def assert_rejected(self, directory: Path) -> None:
        with self.assertRaises(c02.CandidateIntegrityError):
            c02.verify_candidate_manifest(directory, ROOT)

    def assert_consumed(self, output_root: Path) -> None:
        with self.assertRaises(c02.OutputConflictError) as caught:
            c02.run_c02(output_root=output_root, root=ROOT)
        self.assertEqual(
            str(caught.exception),
            "B5-C02 is consumed; economic rerun is forbidden")

    def test_55_complete_exact_bundle_verifies(self) -> None:
        verified = c02.verify_candidate_manifest(self.source_bundle, ROOT)
        self.assertEqual((verified["state"], verified["artifact_count"]),
                         ("COMPLETE", 17))

    def test_56_missing_artifact_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            (directory / "signals/BTCUSDT.csv").unlink()
            self.assert_rejected(directory)

    def test_57_extra_artifact_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            (directory / "extra.txt").write_text("extra", encoding="utf-8")
            self.assert_rejected(directory)

    def test_58_corrupt_hash_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            path = directory / "train_screen.json"
            path.write_bytes(path.read_bytes() + b" ")
            self.assert_rejected(directory)

    def test_59_duplicate_manifest_path_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            rewrite_manifest(directory, lambda value: value["artifacts"].append(
                copy.deepcopy(value["artifacts"][0])))
            self.assert_rejected(directory)

    def test_60_signal_recalculation_rejects_tampering(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            path = directory / "signals/BTCUSDT.csv"
            rows = list(csv.DictReader(io.StringIO(path.read_text(encoding="utf-8"))))
            rows[32]["basis_mean_previous_32"] = "123"
            path.write_bytes(analytic.csv_bytes(rows, c02.SIGNAL_COLUMNS))
            rehash_artifact(directory, "signals/BTCUSDT.csv")
            self.assert_rejected(directory)

    def test_61_summary_recalculation_rejects_tampering(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            directory = self.copied_bundle(Path(tmp))
            relative = "summaries/BASE/BTCUSDT.json"
            path = directory / relative
            value = json.loads(path.read_text(encoding="utf-8"))
            value["net_return"] = "1"
            path.write_bytes(b2art.canonical_json_bytes(value))
            rehash_artifact(directory, relative)
            self.assert_rejected(directory)

    def test_62_no_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "artifact"
            b2art.atomic_create_bytes(path, b"one")
            with self.assertRaises(b2art.RunConflictError):
                b2art.atomic_create_bytes(path, b"two")

    def test_63_cli_accepts_no_candidate_override(self) -> None:
        with self.assertRaises(SystemExit):
            cli.build_parser().parse_args(
                ["run-c02", "--output-root", "x", "--lookback", "31"])

    def test_64_cli_preserves_run_c01(self) -> None:
        parsed = cli.build_parser().parse_args(
            ["run-c01", "--output-root", "x"])
        self.assertEqual(parsed.command, "run-c01")

    def test_65_consumed_run_rejects_original_output_root(self) -> None:
        self.assertEqual(c02.CANDIDATE_RUN_STATE, "CONSUMED")
        self.assert_consumed(ROOT / "data/track_b/b5")

    def test_66_consumed_run_rejects_empty_alternate_output_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "alternate-output-root"
            output.mkdir()
            self.assertEqual(list(output.iterdir()), [])
            self.assert_consumed(output)
            self.assertEqual(list(output.iterdir()), [])

    def test_67_consumed_run_rejects_simulated_other_drive(self) -> None:
        self.assert_consumed(Path("Z:/simulated-other-device/c02-output"))

    def test_68_consumed_run_blocks_before_b34_verification(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(
                    c02.analytic, "verify_analytic_dataset") as verify_b34:
                self.assert_consumed(Path(tmp) / "output")
            verify_b34.assert_not_called()

    def test_69_consumed_run_blocks_before_directory_creation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "missing" / "nested" / "output"
            self.assert_consumed(output)
            self.assertFalse(output.exists())

    def test_70_consumed_run_blocks_before_artifact_or_evidence_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(
                c02, "_render_evidence") as render_evidence, mock.patch.object(
                c02.b2art, "atomic_create_bytes") as create_bytes, mock.patch.object(
                c02.b2art, "atomic_write_bytes") as write_bytes:
            self.assert_consumed(Path(tmp) / "output")
        render_evidence.assert_not_called()
        create_bytes.assert_not_called()
        write_bytes.assert_not_called()

    def test_71_cli_reports_consumed_candidate(self) -> None:
        stderr = io.StringIO()
        with mock.patch("sys.stderr", stderr):
            status = cli.main([
                "run-c02", "--output-root", "Z:/alternate-c02-output"])
        self.assertEqual(status, 2)
        self.assertIn(
            "B5 C02 FAIL: B5-C02 is consumed; economic rerun is forbidden",
            stderr.getvalue())

    def test_72_read_only_manifest_verifier_remains_operational(self) -> None:
        verified = c02.verify_candidate_manifest(self.source_bundle, ROOT)
        self.assertEqual(verified["state"], "COMPLETE")
        self.assertEqual(verified["artifact_count"], 17)

    def test_73_consumed_run_leaves_existing_artifacts_and_evidence_intact(self) -> None:
        evidence_path = ROOT / c02.EVIDENCE_RELATIVE
        bundle_before = snapshot_tree(self.source_bundle)
        evidence_before = evidence_path.read_bytes()
        self.assert_consumed(ROOT / "data/track_b/b5")
        self.assertEqual(snapshot_tree(self.source_bundle), bundle_before)
        self.assertEqual(evidence_path.read_bytes(), evidence_before)

    def test_74_consumed_slot_and_train_result_remain_exact(self) -> None:
        cfg = config()["candidate"]
        evidence = (ROOT / c02.EVIDENCE_RELATIVE).read_text(encoding="utf-8")
        self.assertEqual(
            (cfg["candidate_slot"], cfg["candidate_slots_total"]), (2, 6))
        self.assertIn("C02 consumido `2/6`", evidence)
        self.assertIn("**TRAIN_SCREEN_FAIL**", evidence)

    def test_75_validation_and_test_remain_unconsumed(self) -> None:
        verified = c02.verify_candidate_manifest(self.source_bundle, ROOT)
        auth = config()["authorizations"]
        self.assertFalse(verified["manifest"]["validation_consumed"])
        self.assertFalse(verified["manifest"]["test_consumed"])
        self.assertFalse(auth["validation_consumption_allowed"])
        self.assertFalse(auth["test_consumption_allowed"])

    def test_76_post_candidate_authorizations_false(self) -> None:
        auth = config()["authorizations"]
        for key in ("testnet_allowed", "shadow_allowed", "live_allowed",
                    "trading_allowed", "real_money_allowed",
                    "optimization_allowed", "strategy_search_allowed"):
            self.assertFalse(auth[key], key)

    def test_77_validation_consumption_is_technical(self) -> None:
        context = c02.clean_technical_context()
        context["validation_consumed"] = 1
        state = c02.evaluate_train_screen(
            screen_summaries(), config(), context)["state"]
        self.assertEqual(state, "TECHNICALLY_INVALID")

    def test_78_test_consumption_is_technical(self) -> None:
        context = c02.clean_technical_context()
        context["test_consumed"] = 1
        state = c02.evaluate_train_screen(
            screen_summaries(), config(), context)["state"]
        self.assertEqual(state, "TECHNICALLY_INVALID")


if __name__ == "__main__":
    unittest.main()
