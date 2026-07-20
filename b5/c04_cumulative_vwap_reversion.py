"""Frozen TRAIN-only B5-C04 cumulative UTC VWAP reversion (180d extension)."""

from __future__ import annotations

import copy
import csv
import hashlib
import io
import json
import subprocess
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from b2data import artifacts as b2art
from b34 import analytic, backtester
from b34 import extension_180d as b34ext


CANDIDATE_ID = "B5-C04-MR15-CUMVWAP20"
CANDIDATE_RUN_STATE = "AUTHORIZED_ONCE"
EXECUTION_ORDER = ("BTCUSDT", "ETHUSDT")
SCENARIO_ORDER = ("BASE", "ADVERSE", "STRESS")
CONFIG_RELATIVE = Path("configs/track_b/b5_c04_v1.0.json")
SCHEMA_RELATIVE = Path("schemas/track_b_b5_c04.schema.json")
EVIDENCE_RELATIVE = Path(
    "docs/gates/b5/evidence/B5_C04_TRAIN_RESULT_2026-07-20.md")
DAY_MS = 86_400_000
SIGNAL_COLUMNS = [
    "symbol", "bar_open_ms", "decision_time_ms", "utc_day", "bar_index_in_day",
    "close", "volume", "quote_volume", "cumulative_volume",
    "cumulative_quote_volume", "vwap", "deviation", "previous_deviation",
    "raw_signal", "requested_exposure", "executed_exposure",
    "daily_entry_consumed", "entry_count_day", "bars_held",
    "blocked_by_warmup", "blocked_by_entry_window",
    "blocked_by_daily_entry_consumed", "structural_exit", "time_stop",
    "forced_flat", "reason",
]
EXPECTED_ARTIFACT_PATHS = frozenset({
    "candidate_config.snapshot.json",
    "source_manifest_reference.json",
    "train_screen.json",
    *(f"signals/{symbol}.csv" for symbol in EXECUTION_ORDER),
    *(f"ledgers/{scenario}/{symbol}.csv"
      for scenario in SCENARIO_ORDER for symbol in EXECUTION_ORDER),
    *(f"summaries/{scenario}/{symbol}.json"
      for scenario in SCENARIO_ORDER for symbol in EXECUTION_ORDER),
})
TECHNICAL_COUNT_FIELDS = (
    "causal_or_integrity_failures",
    "vwap_recomputation_violations",
    "entry_cross_violations",
    "same_bar_execution_violations",
    "invalid_exposure_violations",
    "flip_or_reversal_violations",
    "daily_limit_violations",
    "reentry_violations",
    "entry_window_violations",
    "daily_turnover_violations",
    "holding_limit_violations",
    "absolute_holding_limit_violations",
    "forced_flat_violations",
    "overnight_positions",
    "scenario_exposure_mismatches",
    "fingerprint_mismatches",
    "retuning_detected",
    "validation_consumed",
    "test_consumed",
)
FIRST_ENTRY_DECISION_MINUTE = 45
LAST_ENTRY_DECISION_MINUTE = 19 * 60 + 30
FIRST_ENTRY_EXECUTION_MINUTE = 60
LAST_ENTRY_EXECUTION_MINUTE = 19 * 60 + 45


class B5Error(RuntimeError):
    pass


class ConfigError(B5Error):
    pass


class CandidateIntegrityError(B5Error):
    pass


class OutputConflictError(B5Error):
    pass


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _load_object(path: Path, label: str) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise ConfigError(f"invalid {label}: {exc}") from None
    if not isinstance(value, dict):
        raise ConfigError(f"invalid {label}: expected object")
    return value


def load_config_and_schema(root: Path | None = None) -> tuple[dict, dict]:
    base = (root or repo_root()).resolve()
    config = _load_object(base / CONFIG_RELATIVE, "B5 C04 config")
    schema = _load_object(base / SCHEMA_RELATIVE, "B5 C04 schema")
    errors = b2art.validate_json_schema(config, schema)
    if errors:
        raise ConfigError("B5 C04 config/schema mismatch: " + "; ".join(errors))
    return config, schema


def candidate_fingerprint(config: dict, analytic_dataset_id: str,
                          analytic_manifest_sha256: str) -> str:
    payload = {
        "candidate_config": config,
        "analytic_dataset_id": analytic_dataset_id,
        "analytic_manifest_sha256": analytic_manifest_sha256,
    }
    return hashlib.sha256(b2art.canonical_json_bytes(payload)).hexdigest()


def _minute_offset(ms: int) -> int:
    return (ms % DAY_MS) // 60_000


def _utc_day(day_number: int) -> str:
    return datetime.fromtimestamp(
        day_number * DAY_MS / 1000, tz=timezone.utc).date().isoformat()


def _flag(value: bool) -> str:
    return "true" if value else "false"


def _frozen_rule(config: dict) -> dict:
    rule = config["strategy"]
    expected = {
        "signal_variables": ["bar_open_ms", "close", "volume", "quote_volume"],
        "vwap_reset": "UTC_DAY_START_00_00",
        "vwap_formula": "CUMULATIVE_QUOTE_VOLUME_OVER_CUMULATIVE_VOLUME",
        "deviation_formula": "CLOSE_OVER_VWAP_MINUS_ONE",
        "deviation_threshold": "0.0020",
        "entry_comparison": "STRICT",
        "minimum_completed_bars_per_day": 4,
        "requires_previous_deviation": True,
        "long_entry_rule": "PREV_DEV_GTE_MINUS_H_AND_DEV_LT_MINUS_H",
        "short_entry_rule": "PREV_DEV_LTE_H_AND_DEV_GT_H",
        "long_exit_rule": "DEV_GTE_ZERO",
        "short_exit_rule": "DEV_LTE_ZERO",
        "exit_window_unrestricted": True,
        "execution_lag_bars": 1,
        "same_bar_execution_allowed": False,
        "normalized_position_size": 1,
        "pyramiding_allowed": False,
        "addons_allowed": False,
        "reversal_allowed": False,
        "reentry_allowed": False,
        "time_stop_bars": 16,
        "absolute_max_hold_bars": 24,
        "first_entry_decision_utc": "00:45",
        "last_entry_decision_utc": "19:30",
        "first_entry_execution_utc": "01:00",
        "last_entry_execution_utc": "19:45",
        "forced_flat_utc": "23:45",
        "max_daily_entries_per_symbol": 1,
        "blocked_signal_deferred": False,
        "overnight_allowed": False,
    }
    if any(rule.get(key) != value or type(rule.get(key)) is not type(value)
           for key, value in expected.items()):
        raise ConfigError("frozen C04 VWAP/session/timing rules incompatible")
    return rule


def _raw_signal(deviation: Decimal, previous_deviation: Decimal | None,
                executed: int, threshold: Decimal) -> str:
    if executed == 1 and deviation >= 0:
        return "EXIT_LONG"
    if executed == -1 and deviation <= 0:
        return "EXIT_SHORT"
    if previous_deviation is None:
        return "NONE"
    if previous_deviation >= -threshold and deviation < -threshold:
        return "CROSS_DOWN"
    if previous_deviation <= threshold and deviation > threshold:
        return "CROSS_UP"
    return "NONE"


def generate_signals(rows: list[dict], *, symbol: str, config: dict) -> dict:
    """Create causal C04 targets from TRAIN close/volume; calculate no P&L."""
    rule = _frozen_rule(config)
    if not rows:
        raise CandidateIntegrityError("TRAIN rows are empty")
    interval = config["data"]["interval_ms"]
    threshold = analytic._decimal(
        rule["deviation_threshold"], "deviation threshold", positive=True)
    minimum_bar_index = rule["minimum_completed_bars_per_day"] - 1
    pending = 0
    previous_exposure = 0
    prior_held = 0
    entries_by_day: defaultdict[int, int] = defaultdict(int)
    targets: list[int] = []
    signals: list[dict] = []
    prior_open: int | None = None
    state_day: int | None = None
    cumulative_volume = Decimal("0")
    cumulative_quote = Decimal("0")
    previous_deviation: Decimal | None = None

    for row in rows:
        if row.get("symbol") != symbol or row.get("split_label") != "TRAIN":
            raise CandidateIntegrityError(
                "signals may consume homogeneous TRAIN rows only")
        try:
            opened = int(row["bar_open_ms"])
            decision = int(row["decision_time_ms"])
        except (KeyError, TypeError, ValueError):
            raise CandidateIntegrityError("invalid TRAIN timestamp") from None
        if decision != opened + interval:
            raise CandidateIntegrityError("decision timestamp incompatible")
        if prior_open is not None and opened != prior_open + interval:
            raise CandidateIntegrityError("TRAIN rows are not contiguous and ordered")
        prior_open = opened
        day = opened // DAY_MS
        minute = _minute_offset(opened)
        bar_index = minute // 15
        if day != state_day:
            if bar_index != 0:
                raise CandidateIntegrityError("UTC day does not start at 00:00")
            state_day = day
            cumulative_volume = Decimal("0")
            cumulative_quote = Decimal("0")
            previous_deviation = None
        prev_dev = previous_deviation

        close = analytic._decimal(row.get("close"), "close", positive=True)
        volume = analytic._decimal(row.get("volume"), "volume", positive=True)
        quote_volume = analytic._decimal(
            row.get("quote_volume"), "quote_volume", positive=True)
        cumulative_volume += volume
        cumulative_quote += quote_volume
        if cumulative_volume <= 0 or cumulative_quote <= 0:
            raise CandidateIntegrityError("cumulative VWAP denominator is not positive")
        vwap = cumulative_quote / cumulative_volume
        if not vwap.is_finite() or vwap <= 0:
            raise CandidateIntegrityError("VWAP is not finite/positive")
        deviation = close / vwap - Decimal("1")
        if not deviation.is_finite():
            raise CandidateIntegrityError("deviation is not finite")

        forced_flat = backtester.is_forced_flat_bar(opened)
        executed = 0 if forced_flat else pending

        if previous_exposure != 0 and executed not in {0, previous_exposure}:
            raise CandidateIntegrityError("direct flip/reversal is forbidden")
        if previous_exposure == 0 and executed != 0:
            entries_by_day[day] += 1
            if entries_by_day[day] > rule["max_daily_entries_per_symbol"]:
                raise CandidateIntegrityError("daily entry limit was violated")
            if (minute < FIRST_ENTRY_EXECUTION_MINUTE
                    or minute > LAST_ENTRY_EXECUTION_MINUTE):
                raise CandidateIntegrityError(
                    "executed entry outside frozen UTC window")

        if executed == 0:
            bars_held = 0
        elif executed == previous_exposure:
            bars_held = prior_held + 1
        else:
            bars_held = 1
        if bars_held > rule["absolute_max_hold_bars"]:
            raise CandidateIntegrityError("absolute maximum holding exceeded")

        raw = _raw_signal(deviation, prev_dev, executed, threshold)
        requested = executed
        blocked_warmup = False
        blocked_window = False
        blocked_daily = False
        structural_exit = False
        time_stop = False
        reason = "HOLD" if executed else "FLAT_NO_SIGNAL"

        if forced_flat:
            requested, reason = 0, "FORCED_FLAT"
        elif executed != 0 and bars_held == rule["time_stop_bars"]:
            requested, time_stop, reason = 0, True, "TIME_STOP"
        elif executed == 1 and raw == "EXIT_LONG":
            requested, structural_exit, reason = 0, True, "VWAP_REVERSION_EXIT_LONG"
        elif executed == -1 and raw == "EXIT_SHORT":
            requested, structural_exit, reason = 0, True, "VWAP_REVERSION_EXIT_SHORT"
        elif executed == 0 and raw in {"CROSS_DOWN", "CROSS_UP"}:
            if bar_index < minimum_bar_index or prev_dev is None:
                requested, blocked_warmup, reason = 0, True, "WARMUP_BLOCKED"
            elif (minute < FIRST_ENTRY_DECISION_MINUTE
                    or minute > LAST_ENTRY_DECISION_MINUTE):
                requested, blocked_window, reason = 0, True, "ENTRY_WINDOW_BLOCKED"
            elif entries_by_day[day] >= rule["max_daily_entries_per_symbol"]:
                requested, blocked_daily, reason = 0, True, "DAILY_ENTRY_CONSUMED"
            else:
                requested = 1 if raw == "CROSS_DOWN" else -1
                reason = "ENTRY_REQUESTED"
        elif executed != 0 and raw in {"CROSS_DOWN", "CROSS_UP"}:
            reason = "POSITION_HELD_NO_REVERSAL"

        if requested not in {-1, 0, 1}:
            raise CandidateIntegrityError("invalid requested exposure")
        targets.append(requested)
        signals.append({
            "symbol": symbol,
            "bar_open_ms": opened,
            "decision_time_ms": decision,
            "utc_day": _utc_day(day),
            "bar_index_in_day": bar_index,
            "close": analytic.decimal_text(close),
            "volume": analytic.decimal_text(volume),
            "quote_volume": analytic.decimal_text(quote_volume),
            "cumulative_volume": analytic.decimal_text(cumulative_volume),
            "cumulative_quote_volume": analytic.decimal_text(cumulative_quote),
            "vwap": analytic.decimal_text(vwap),
            "deviation": analytic.decimal_text(deviation),
            "previous_deviation": (
                "" if prev_dev is None else analytic.decimal_text(prev_dev)),
            "raw_signal": raw,
            "requested_exposure": requested,
            "executed_exposure": executed,
            "daily_entry_consumed": _flag(entries_by_day[day] >= 1),
            "entry_count_day": entries_by_day[day],
            "bars_held": bars_held,
            "blocked_by_warmup": _flag(blocked_warmup),
            "blocked_by_entry_window": _flag(blocked_window),
            "blocked_by_daily_entry_consumed": _flag(blocked_daily),
            "structural_exit": _flag(structural_exit),
            "time_stop": _flag(time_stop),
            "forced_flat": _flag(forced_flat),
            "reason": reason,
        })
        previous_exposure = executed
        prior_held = bars_held
        previous_deviation = deviation
        pending = 0 if forced_flat else requested

    return {
        "targets": targets,
        "signals": signals,
        "csv_bytes": analytic.csv_bytes(signals, SIGNAL_COLUMNS),
        "entries_by_day": dict(entries_by_day),
    }


def _scenario_b34_config(b34_config: dict, candidate_config: dict,
                         scenario: str) -> dict:
    if scenario not in SCENARIO_ORDER:
        raise ConfigError("unknown frozen C04 scenario")
    result = copy.deepcopy(b34_config)
    if (result["costs"]["fee_taker_per_side"] !=
            candidate_config["costs"]["fee_taker_per_side"]):
        raise CandidateIntegrityError("B34 fee differs from frozen C04 fee")
    result["costs"]["slippage_scenario"] = scenario
    result["costs"]["residual_slippage_bps_per_side"] = copy.deepcopy(
        candidate_config["costs"]["scenarios"][scenario])
    return result


def _holding_lengths(exposures: list[int]) -> list[int]:
    lengths: list[int] = []
    current = 0
    count = 0
    for exposure in exposures + [0]:
        if exposure != 0 and exposure == current:
            count += 1
        else:
            if current != 0:
                lengths.append(count)
            current = exposure
            count = 1 if exposure != 0 else 0
    return lengths


def clean_technical_context() -> dict[str, int]:
    return {
        **{field: 0 for field in TECHNICAL_COUNT_FIELDS},
        "maximum_holding_bars": 0,
    }


def derive_technical_violations(signals: list[dict], ledger: list[dict],
                                config: dict) -> dict[str, int]:
    """Recompute mechanical invariants from signals and ledgers."""
    result = clean_technical_context()
    allowed = set(config["strategy"]["allowed_exposures"])
    threshold = Decimal(config["strategy"]["deviation_threshold"])
    result["causal_or_integrity_failures"] += int(len(signals) != len(ledger))
    executions: list[int] = []
    entries_by_day: defaultdict[int, int] = defaultdict(int)
    turnover_by_day: defaultdict[int, Decimal] = defaultdict(Decimal)
    previous_requested = 0
    previous_executed = 0
    recompute_day: int | None = None
    cumulative_volume = Decimal("0")
    cumulative_quote = Decimal("0")
    prior_deviation_text = ""

    for index, (signal, row) in enumerate(zip(signals, ledger)):
        try:
            opened = int(row["bar_open_ms"])
            decision = int(row["decision_time_ms"])
            requested = int(row["requested_exposure"])
            executed = int(row["executed_exposure"])
            signal_requested = int(signal["requested_exposure"])
            signal_executed = int(signal["executed_exposure"])
            turnover = Decimal(row["turnover"])
        except (KeyError, TypeError, ValueError):
            result["causal_or_integrity_failures"] += 1
            continue
        if (row.get("symbol") != signal.get("symbol")
                or row.get("split_label") != "TRAIN"
                or int(signal.get("bar_open_ms", -1)) != opened
                or int(signal.get("decision_time_ms", -1)) != decision
                or decision != opened + config["data"]["interval_ms"]
                or requested != signal_requested
                or executed != signal_executed):
            result["causal_or_integrity_failures"] += 1
        result["invalid_exposure_violations"] += int(requested not in allowed)
        result["invalid_exposure_violations"] += int(executed not in allowed)

        try:
            close = analytic._decimal(signal.get("close"), "close", positive=True)
            volume = analytic._decimal(signal.get("volume"), "volume", positive=True)
            quote = analytic._decimal(
                signal.get("quote_volume"), "quote_volume", positive=True)
            day_number = opened // DAY_MS
            if day_number != recompute_day:
                recompute_day = day_number
                cumulative_volume = Decimal("0")
                cumulative_quote = Decimal("0")
                prior_deviation_text = ""
            cumulative_volume += volume
            cumulative_quote += quote
            vwap = cumulative_quote / cumulative_volume
            deviation = close / vwap - Decimal("1")
            if (signal.get("cumulative_volume") != analytic.decimal_text(cumulative_volume)
                    or signal.get("cumulative_quote_volume")
                    != analytic.decimal_text(cumulative_quote)
                    or signal.get("vwap") != analytic.decimal_text(vwap)
                    or signal.get("deviation") != analytic.decimal_text(deviation)
                    or signal.get("previous_deviation") != prior_deviation_text
                    or int(signal.get("bar_index_in_day", -1))
                    != _minute_offset(opened) // 15):
                result["vwap_recomputation_violations"] += 1
            prior_deviation_text = analytic.decimal_text(deviation)
        except (analytic.B34Error, TypeError, ValueError, ArithmeticError):
            result["vwap_recomputation_violations"] += 1

        forced = backtester.is_forced_flat_bar(opened)
        expected_execution = 0 if forced else previous_requested
        if executed != expected_execution:
            result["causal_or_integrity_failures"] += 1
            result["same_bar_execution_violations"] += int(
                executed == requested and requested != previous_requested)
        result["forced_flat_violations"] += int(
            forced and (executed != 0 or requested != 0))
        if ((row.get("forced_flat") == "true") != forced
                or (signal.get("forced_flat") == "true") != forced):
            result["causal_or_integrity_failures"] += 1
        if previous_executed != 0 and executed not in {0, previous_executed}:
            result["flip_or_reversal_violations"] += 1
        if previous_executed == 0 and executed != 0:
            day = opened // DAY_MS
            entries_by_day[day] += 1
            minute = _minute_offset(opened)
            result["entry_window_violations"] += int(
                minute < FIRST_ENTRY_EXECUTION_MINUTE
                or minute > LAST_ENTRY_EXECUTION_MINUTE)
            valid_cross = False
            if index > 0:
                prior_signal = signals[index - 1]
                try:
                    decision_minute = _minute_offset(
                        int(prior_signal["bar_open_ms"]))
                    previous_text = prior_signal.get("previous_deviation", "")
                    prior_dev = Decimal(prior_signal["deviation"])
                    prior_prev = (
                        Decimal(previous_text) if previous_text else None)
                    if (int(prior_signal.get("requested_exposure", 0)) == executed
                            and prior_prev is not None
                            and FIRST_ENTRY_DECISION_MINUTE <= decision_minute
                            <= LAST_ENTRY_DECISION_MINUTE):
                        if executed == 1:
                            valid_cross = (prior_prev >= -threshold
                                           and prior_dev < -threshold)
                        else:
                            valid_cross = (prior_prev <= threshold
                                           and prior_dev > threshold)
                except (KeyError, TypeError, ValueError, ArithmeticError):
                    valid_cross = False
            result["entry_cross_violations"] += int(not valid_cross)
        turnover_by_day[opened // DAY_MS] += turnover
        executions.append(executed)
        previous_requested = requested
        previous_executed = executed

    limit = config["strategy"]["max_daily_entries_per_symbol"]
    result["daily_limit_violations"] = sum(
        max(0, count - limit) for count in entries_by_day.values())
    result["reentry_violations"] = result["daily_limit_violations"]
    result["daily_turnover_violations"] = sum(
        turnover > Decimal("2") for turnover in turnover_by_day.values())
    holdings = _holding_lengths(executions)
    result["maximum_holding_bars"] = max(holdings, default=0)
    result["holding_limit_violations"] = sum(
        length > config["strategy"]["time_stop_bars"] for length in holdings)
    result["absolute_holding_limit_violations"] = sum(
        length > config["strategy"]["absolute_max_hold_bars"]
        for length in holdings)
    for index, exposure in enumerate(executions[:-1]):
        current_day = int(ledger[index]["bar_open_ms"]) // DAY_MS
        next_day = int(ledger[index + 1]["bar_open_ms"]) // DAY_MS
        result["overnight_positions"] += int(
            current_day != next_day and exposure != 0)
    if executions and executions[-1] != 0:
        result["causal_or_integrity_failures"] += 1
    return result


def derive_technical_context(*, runs: dict[str, dict[str, dict]], config: dict,
                             candidate_fingerprints: dict[str, str],
                             initial_config_sha256: str,
                             final_config_sha256: str,
                             validation_consumed: bool,
                             test_consumed: bool) -> dict[str, int]:
    context = clean_technical_context()
    expected = {(symbol, scenario) for symbol in EXECUTION_ORDER
                for scenario in SCENARIO_ORDER}
    actual = {(symbol, scenario) for symbol, scenarios in runs.items()
              for scenario in scenarios}
    context["causal_or_integrity_failures"] += len(expected ^ actual)
    per_run = TECHNICAL_COUNT_FIELDS[:14]
    for symbol, scenario in sorted(expected & actual):
        item = runs[symbol][scenario]
        violations = derive_technical_violations(
            item.get("signals", []), item.get("ledger", []), config)
        for field in per_run:
            context[field] = max(context[field], violations[field])
        context["maximum_holding_bars"] = max(
            context["maximum_holding_bars"],
            violations["maximum_holding_bars"])
    for symbol in EXECUTION_ORDER:
        base = runs.get(symbol, {}).get("BASE", {}).get("ledger", [])
        base_signature = tuple(
            (row.get("requested_exposure"), row.get("executed_exposure"))
            for row in base)
        for scenario in SCENARIO_ORDER[1:]:
            rows = runs.get(symbol, {}).get(scenario, {}).get("ledger", [])
            signature = tuple(
                (row.get("requested_exposure"), row.get("executed_exposure"))
                for row in rows)
            context["scenario_exposure_mismatches"] += int(
                signature != base_signature)
    if set(candidate_fingerprints) != set(EXECUTION_ORDER):
        context["fingerprint_mismatches"] += 1
    context["fingerprint_mismatches"] += int(
        len(set(candidate_fingerprints.values())) != 1)
    context["retuning_detected"] = int(
        initial_config_sha256 != final_config_sha256)
    context["validation_consumed"] = int(validation_consumed)
    context["test_consumed"] = int(test_consumed)
    return context


def summarize_result(*, scenario: str, symbol: str, signal_result: dict,
                     engine_result: dict, config: dict, fingerprint: str,
                     execution_commit_sha: str) -> dict:
    signals = signal_result["signals"]
    ledger = engine_result["rows"]
    technical = derive_technical_violations(signals, ledger, config)
    exposures = [int(row["executed_exposure"]) for row in ledger]
    entries = sum(
        exposure != 0 and previous == 0
        for previous, exposure in zip([0] + exposures[:-1], exposures))
    holdings = _holding_lengths(exposures)
    active_days = len({int(row["bar_open_ms"]) // DAY_MS for row in ledger
                       if int(row["executed_exposure"]) != 0})
    counts = Counter(exposures)
    engine = engine_result["summary"]
    violations = sum(technical[field] for field in TECHNICAL_COUNT_FIELDS[:14])
    summary = {
        "candidate_id": CANDIDATE_ID,
        "candidate_fingerprint": fingerprint,
        "execution_commit_sha": execution_commit_sha,
        "scenario": scenario,
        "symbol": symbol,
        "bars": len(ledger),
        "active_days": active_days,
        "entries": entries,
        "warmup_blocked_bars": sum(
            row["blocked_by_warmup"] == "true" for row in signals),
        "window_blocked_bars": sum(
            row["blocked_by_entry_window"] == "true" for row in signals),
        "blocked_reentries": sum(
            row["blocked_by_daily_entry_consumed"] == "true" for row in signals),
        "structural_exits": sum(
            row["structural_exit"] == "true" for row in signals),
        "time_stops": sum(row["time_stop"] == "true" for row in signals),
        "forced_flats": sum(
            row["forced_flat"] == "true" and int(row["previous_exposure"]) != 0
            for row in ledger),
        "long_bars": counts[1],
        "short_bars": counts[-1],
        "flat_bars": counts[0],
        "gross_return": engine["total_return_gross"],
        "fees": engine["total_fees"],
        "slippage": engine["total_slippage"],
        "funding": engine["funding_net"],
        "net_return": engine["total_return_net"],
        "final_equity": engine["final_equity"],
        "max_drawdown": engine["max_drawdown"],
        "turnover": engine["turnover"],
        "average_holding_bars": analytic.decimal_text(
            Decimal(sum(holdings)) / Decimal(len(holdings))) if holdings else "0",
        "maximum_holding_bars": technical["maximum_holding_bars"],
        "overnight_positions": technical["overnight_positions"],
        "violations": violations,
    }
    summary["deterministic_hash"] = hashlib.sha256(
        b2art.canonical_json_bytes({
            "summary": summary,
            "ledger_hash": engine["determinism_sha256"],
        })
    ).hexdigest()
    return summary


def evaluate_train_screen(summaries: dict[str, dict], config: dict,
                          technical_context: dict[str, int],
                          execution_commit_sha: str) -> dict:
    base = summaries["BASE"]
    adverse = summaries["ADVERSE"]
    stress = summaries["STRESS"]
    screen = config["train_screen"]
    if (set(technical_context) != set(clean_technical_context())
            or any(isinstance(value, bool) or not isinstance(value, int)
                   or value < 0 for value in technical_context.values())):
        raise CandidateIntegrityError("technical context is incomplete or invalid")
    violations = sum(technical_context[field]
                     for field in TECHNICAL_COUNT_FIELDS)
    if violations:
        state = "TECHNICALLY_INVALID"
    elif (base["entries"] < screen["minimum_entries"]
          or base["active_days"] < screen["minimum_active_utc_days"]):
        state = "TRAIN_INSUFFICIENT_ACTIVITY"
    elif (base["entries"] <= screen["maximum_entries"]
          and Decimal(base["turnover"]) <= Decimal(screen["maximum_turnover"])
          and Decimal(base["net_return"]) > Decimal(
              screen["base_net_return_strictly_greater_than"])
          and Decimal(adverse["net_return"]) > Decimal(
              screen["adverse_net_return_strictly_greater_than"])
          and Decimal(base["max_drawdown"]) < Decimal(
              screen["base_max_drawdown_strictly_less_than"])):
        state = "TRAIN_SCREEN_PASS"
    else:
        state = "TRAIN_SCREEN_FAIL"
    return {
        "schema": "track-b-b5-c04-train-screen-v1",
        "candidate_id": CANDIDATE_ID,
        "execution_commit_sha": execution_commit_sha,
        "state": state,
        "discovery_symbol": "BTCUSDT",
        "entries": base["entries"],
        "active_utc_days": base["active_days"],
        "base_turnover": base["turnover"],
        "base_net_return": base["net_return"],
        "adverse_net_return": adverse["net_return"],
        "stress_net_return_diagnostic_only": stress["net_return"],
        "base_max_drawdown": base["max_drawdown"],
        "overnight_positions": technical_context["overnight_positions"],
        "rule_violations": violations,
        "stress_part_of_pass": False,
        "classification_is_out_of_sample": False,
        "validation_consumed": bool(technical_context["validation_consumed"]),
        "test_consumed": bool(technical_context["test_consumed"]),
        "slot_consumed": True,
        "candidate_slot": "4/6",
        "vwap_mean_reversion_slot": "1/2",
    }


def _render_evidence(result: dict) -> bytes:
    screen = result["train_screen"]
    lines = [
        "# Resultado TRAIN B5-C04",
        "",
        "**Estado:** ACTIVE_CANONICAL",
        "**Canónico para:** resultado completo de la corrida real única TRAIN del candidato B5-C04",
        "**Autoridad:** acto USER 2026-07-20, config congelado y manifest local C04",
        "**Última revisión:** 2026-07-20",
        "**Sustituye:** evidencia PENDING del mismo incremento antes de la corrida",
        "**No contiene:** VALIDATION, TEST, clasificación OOS ni autorización de ejecución",
        "",
        "## Identidad y alcance",
        "",
        f"- candidato: `{CANDIDATE_ID}`; fingerprint `{result['candidate_fingerprint']}`;",
        f"- execution commit: `{result['execution_commit_sha']}`;",
        f"- fuente: `{result['analytic_dataset_id']}` (180d); split económico exclusivo `TRAIN` de 168 días;",
        "- BTCUSDT discovery se ejecutó primero; ETHUSDT fue replicación `LOCKED_FROM_BTC`;",
        "- C04 consumido `4/6`; VWAP_MEAN_REVERSION consumido `1/2`; cero retuning;",
        "- H = 0.0020 exacto (round trip ADVERSE ETH = 2 × (0.0005 + 0.0005));",
        "- máximo una entrada por símbolo/día; C01/C02/C03 intactos; VALIDATION/TEST sellados.",
        "",
        "## Resultados por escenario",
        "",
        "| Símbolo/escenario | Entradas | Días | Bruto | Fees | Slippage | Funding | Neto | Equity | MaxDD | Turnover |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for symbol in EXECUTION_ORDER:
        for scenario in SCENARIO_ORDER:
            item = result["summaries"][symbol][scenario]
            lines.append(
                f"| {symbol}/{scenario} | {item['entries']} | {item['active_days']} | "
                f"{item['gross_return']} | {item['fees']} | {item['slippage']} | "
                f"{item['funding']} | {item['net_return']} | {item['final_equity']} | "
                f"{item['max_drawdown']} | {item['turnover']} |")
    btc = result["summaries"]["BTCUSDT"]["BASE"]
    eth = result["summaries"]["ETHUSDT"]["BASE"]
    lines += [
        "",
        "## Pantalla y controles",
        "",
        f"- pantalla predefinida BTC: **{screen['state']}**; STRESS fue solo diagnóstico;",
        f"- actividad BTC: {btc['entries']} entradas en {btc['active_days']} días UTC; turnover {btc['turnover']};",
        f"- holding BTC medio/máximo: {btc['average_holding_bars']}/{btc['maximum_holding_bars']} barras;",
        f"- holding ETH medio/máximo: {eth['average_holding_bars']}/{eth['maximum_holding_bars']} barras;",
        f"- reentradas bloqueadas BTC/ETH: {btc['blocked_reentries']}/{eth['blocked_reentries']};",
        "- overnight, infracciones técnicas y consumo OOS: 0;",
        f"- candidate manifest SHA-256: `{result['candidate_manifest_sha256']}`.",
        "",
        "Un PASS solo permite proponer un acto humano posterior para abrir VALIDATION de C04.",
        "FAIL o actividad insuficiente mantienen C04 consumido; C05/C06 exigen actos separados.",
        "B6, testnet, shadow, live, trading y dinero real siguen bloqueados.",
        "",
    ]
    return ("\n".join(lines)).encode("utf-8")


def _candidate_json(path: Path, label: str) -> dict:
    try:
        return _load_object(path, label)
    except ConfigError as exc:
        raise CandidateIntegrityError(str(exc)) from None


def _candidate_csv(path: Path, label: str, columns: list[str]) -> list[dict]:
    try:
        content = path.read_text(encoding="utf-8")
        reader = csv.DictReader(io.StringIO(content, newline=""))
        if reader.fieldnames != columns:
            raise CandidateIntegrityError(f"{label} columns differ from contract")
        return list(reader)
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise CandidateIntegrityError(f"invalid {label}: {exc}") from None


def _valid_sha256(value: object, *, length: int = 64) -> bool:
    if not isinstance(value, str) or len(value) != length:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _engine_summary_from_ledger(ledger: list[dict], ledger_path: Path) -> dict:
    try:
        gross = sum((Decimal(row["gross_return"]) for row in ledger), Decimal("0"))
        fees = sum((Decimal(row["fee_cost"]) for row in ledger), Decimal("0"))
        slippage = sum(
            (Decimal(row["slippage_cost"]) for row in ledger), Decimal("0"))
        funding = sum(
            (Decimal(row["funding_cashflow"]) for row in ledger), Decimal("0"))
        turnover = sum((Decimal(row["turnover"]) for row in ledger), Decimal("0"))
        equities = [Decimal(row["equity"]) for row in ledger]
    except (KeyError, TypeError, ValueError):
        raise CandidateIntegrityError("ledger numeric metadata invalid") from None
    peak = Decimal("1")
    max_drawdown = Decimal("0")
    for equity in equities:
        if not equity.is_finite() or equity <= 0:
            raise CandidateIntegrityError("ledger equity invalid")
        peak = max(peak, equity)
        max_drawdown = max(max_drawdown, (peak - equity) / peak)
    final_equity = equities[-1]
    return {
        "total_return_gross": analytic.decimal_text(gross),
        "total_fees": analytic.decimal_text(fees),
        "total_slippage": analytic.decimal_text(slippage),
        "funding_net": analytic.decimal_text(funding),
        "total_return_net": analytic.decimal_text(final_equity - Decimal("1")),
        "final_equity": analytic.decimal_text(final_equity),
        "max_drawdown": analytic.decimal_text(max_drawdown),
        "turnover": analytic.decimal_text(turnover),
        "overnight_positions": 0,
        "determinism_sha256": b2art.sha256_file(ledger_path),
    }


def verify_candidate_manifest(candidate_dir: Path, root: Path | None = None,
                              *, verified_source: dict | None = None) -> dict:
    """Read-only, fail-closed verification of the exact complete C04 bundle."""
    candidate_dir = Path(candidate_dir).resolve()
    manifest = _candidate_json(
        candidate_dir / "candidate_manifest.json", "candidate manifest")
    manifest_keys = {
        "schema", "state", "execution_commit_sha", "candidate_id",
        "candidate_fingerprint", "candidate_config_sha256",
        "analytic_dataset_id", "analytic_manifest_sha256", "execution_order",
        "scenarios", "economic_split_consumed", "validation_consumed",
        "test_consumed", "slot_consumed", "candidate_slot",
        "vwap_mean_reversion_slot", "train_screen_state", "artifacts",
    }
    if set(manifest) != manifest_keys:
        raise CandidateIntegrityError("candidate manifest metadata/type invalid")
    listed = manifest["artifacts"]
    if not isinstance(listed, list) or len(listed) != 17:
        raise CandidateIntegrityError(
            "candidate manifest must list exactly 17 artifacts")
    paths: list[str] = []
    targets: dict[str, Path] = {}
    for item in listed:
        if not isinstance(item, dict) or set(item) != {
                "relative_path", "byte_size", "sha256"}:
            raise CandidateIntegrityError(
                "candidate artifact entry metadata/type invalid")
        relative = item["relative_path"]
        if (not isinstance(relative, str)
                or isinstance(item["byte_size"], bool)
                or not isinstance(item["byte_size"], int)
                or item["byte_size"] < 0
                or not _valid_sha256(item["sha256"])):
            raise CandidateIntegrityError(
                "candidate artifact entry metadata/type invalid")
        try:
            target = analytic._safe_relative(candidate_dir, relative)
        except analytic.SourceIntegrityError as exc:
            raise CandidateIntegrityError(str(exc)) from None
        paths.append(relative)
        targets[relative] = target
    if len(set(paths)) != len(paths):
        raise CandidateIntegrityError(
            "candidate manifest contains duplicate artifact paths")
    if set(paths) != EXPECTED_ARTIFACT_PATHS or paths != sorted(paths):
        raise CandidateIntegrityError(
            "candidate manifest differs from exact canonical artifact contract")
    actual = {path.relative_to(candidate_dir).as_posix()
              for path in candidate_dir.rglob("*") if path.is_file()}
    if actual != EXPECTED_ARTIFACT_PATHS | {"candidate_manifest.json"}:
        raise CandidateIntegrityError(
            "candidate filesystem differs from exact bundle contract")
    by_path = {item["relative_path"]: item for item in listed}
    for relative in sorted(EXPECTED_ARTIFACT_PATHS):
        target = targets[relative]
        item = by_path[relative]
        if (not target.is_file() or target.stat().st_size != item["byte_size"]
                or b2art.sha256_file(target) != item["sha256"]):
            raise CandidateIntegrityError(
                f"candidate artifact hash/size mismatch: {relative}")

    frozen_config, _ = load_config_and_schema(root)
    canonical_config = b2art.canonical_json_bytes(frozen_config)
    config_path = targets["candidate_config.snapshot.json"]
    if (config_path.read_bytes() != canonical_config
            or _candidate_json(config_path, "candidate config") != frozen_config):
        raise CandidateIntegrityError(
            "candidate config snapshot differs from frozen config")
    config_sha = hashlib.sha256(canonical_config).hexdigest()
    source_reference = _candidate_json(
        targets["source_manifest_reference.json"], "source reference")
    expected_source = {
        "schema": "track-b-b5-c04-source-reference-v1",
        "analytic_dataset_id": frozen_config["data"]["analytic_dataset_id"],
        "analytic_manifest_sha256": frozen_config["data"]["analytic_manifest_sha256"],
        "economic_split_consumed": "TRAIN",
        "train_start_ms": frozen_config["data"]["train_start_ms"],
        "train_end_ms_exclusive": frozen_config["data"]["train_end_ms_exclusive"],
        "train_bars_per_symbol": frozen_config["data"]["expected_train_bars_per_symbol"],
        "reserved_splits_structurally_verified": ["VALIDATION", "TEST"],
        "reserved_bar_counts_per_symbol": {"VALIDATION": 576, "TEST": 576},
        "validation_consumed": False,
        "test_consumed": False,
    }
    if (source_reference != expected_source
            or targets["source_manifest_reference.json"].read_bytes()
            != b2art.canonical_json_bytes(expected_source)):
        raise CandidateIntegrityError("candidate source reference differs from freeze")
    fingerprint = candidate_fingerprint(
        frozen_config, expected_source["analytic_dataset_id"],
        expected_source["analytic_manifest_sha256"])
    expected_manifest = {
        "schema": "track-b-b5-c04-candidate-manifest-v1",
        "state": "COMPLETE",
        "candidate_id": CANDIDATE_ID,
        "candidate_fingerprint": fingerprint,
        "candidate_config_sha256": config_sha,
        "analytic_dataset_id": expected_source["analytic_dataset_id"],
        "analytic_manifest_sha256": expected_source["analytic_manifest_sha256"],
        "execution_order": list(EXECUTION_ORDER),
        "scenarios": list(SCENARIO_ORDER),
        "economic_split_consumed": "TRAIN",
        "validation_consumed": False,
        "test_consumed": False,
        "slot_consumed": True,
        "candidate_slot": "4/6",
        "vwap_mean_reversion_slot": "1/2",
    }
    for key, value in expected_manifest.items():
        if manifest.get(key) != value or type(manifest.get(key)) is not type(value):
            raise CandidateIntegrityError(
                f"candidate manifest metadata invalid: {key}")
    execution_commit = manifest.get("execution_commit_sha")
    if (not _valid_sha256(execution_commit, length=40)
            or candidate_dir.name != fingerprint
            or candidate_dir.parent.name != CANDIDATE_ID
            or manifest["train_screen_state"] not in
            frozen_config["train_screen"]["allowed_states"]):
        raise CandidateIntegrityError(
            "candidate manifest commit/fingerprint/path/state invalid")

    expected_rows = frozen_config["data"]["expected_train_bars_per_symbol"]
    interval = frozen_config["data"]["interval_ms"]
    start = frozen_config["data"]["train_start_ms"]
    signals_by_symbol: dict[str, list[dict]] = {}
    for symbol in EXECUTION_ORDER:
        path = targets[f"signals/{symbol}.csv"]
        signals = _candidate_csv(path, f"signals {symbol}", SIGNAL_COLUMNS)
        if len(signals) != expected_rows:
            raise CandidateIntegrityError(f"signals {symbol} row count invalid")
        regeneration_rows: list[dict] = []
        for index, row in enumerate(signals):
            opened = start + index * interval
            if (row.get("symbol") != symbol
                    or row.get("bar_open_ms") != str(opened)
                    or row.get("decision_time_ms") != str(opened + interval)):
                raise CandidateIntegrityError(
                    f"signals {symbol} metadata/path mismatch")
            regeneration_rows.append({
                "symbol": symbol,
                "bar_open_ms": opened,
                "decision_time_ms": opened + interval,
                "split_label": "TRAIN",
                "close": row.get("close"),
                "volume": row.get("volume"),
                "quote_volume": row.get("quote_volume"),
            })
        regenerated = generate_signals(
            regeneration_rows, symbol=symbol, config=frozen_config)
        if path.read_bytes() != regenerated["csv_bytes"]:
            raise CandidateIntegrityError(
                f"signals {symbol} differ from causal VWAP regeneration")
        signals_by_symbol[symbol] = signals
    if verified_source is not None:
        if (verified_source.get("analytic_dataset_id") !=
                expected_source["analytic_dataset_id"]
                or verified_source.get("manifest_sha256") !=
                expected_source["analytic_manifest_sha256"]):
            raise CandidateIntegrityError(
                "verified B34 source identity differs from C04 freeze")
        for symbol in EXECUTION_ORDER:
            train = [row for row in verified_source["rows_by_symbol"][symbol]
                     if row["split_label"] == "TRAIN"]
            if ([(row["close"], row["volume"], row["quote_volume"])
                 for row in train]
                    != [(row["close"], row["volume"], row["quote_volume"])
                        for row in signals_by_symbol[symbol]]):
                raise CandidateIntegrityError(
                    f"signals {symbol} inputs differ from verified B34 TRAIN")

    summary_keys = {
        "candidate_id", "candidate_fingerprint", "execution_commit_sha",
        "scenario", "symbol", "bars", "active_days", "entries",
        "warmup_blocked_bars", "window_blocked_bars", "blocked_reentries",
        "structural_exits", "time_stops", "forced_flats", "long_bars",
        "short_bars", "flat_bars", "gross_return", "fees", "slippage",
        "funding", "net_return", "final_equity", "max_drawdown", "turnover",
        "average_holding_bars", "maximum_holding_bars", "overnight_positions",
        "violations", "deterministic_hash",
    }
    integer_keys = {
        "bars", "active_days", "entries", "warmup_blocked_bars",
        "window_blocked_bars", "blocked_reentries", "structural_exits",
        "time_stops", "forced_flats", "long_bars", "short_bars", "flat_bars",
        "maximum_holding_bars", "overnight_positions", "violations",
    }
    decimal_keys = {
        "gross_return", "fees", "slippage", "funding", "net_return",
        "final_equity", "max_drawdown", "turnover", "average_holding_bars",
    }
    runs: dict[str, dict[str, dict]] = {symbol: {} for symbol in EXECUTION_ORDER}
    summaries: dict[str, dict[str, dict]] = {
        symbol: {} for symbol in EXECUTION_ORDER}
    for symbol in EXECUTION_ORDER:
        for scenario in SCENARIO_ORDER:
            ledger_path = targets[f"ledgers/{scenario}/{symbol}.csv"]
            ledger = _candidate_csv(
                ledger_path, f"ledger {scenario}/{symbol}",
                backtester.BACKTEST_COLUMNS)
            if len(ledger) != expected_rows:
                raise CandidateIntegrityError(
                    f"ledger {scenario}/{symbol} row count invalid")
            summary = _candidate_json(
                targets[f"summaries/{scenario}/{symbol}.json"],
                f"summary {scenario}/{symbol}")
            if (set(summary) != summary_keys
                    or summary.get("candidate_id") != CANDIDATE_ID
                    or summary.get("candidate_fingerprint") != fingerprint
                    or summary.get("execution_commit_sha") != execution_commit
                    or summary.get("scenario") != scenario
                    or summary.get("symbol") != symbol):
                raise CandidateIntegrityError(
                    f"summary {scenario}/{symbol} metadata/path mismatch")
            if any(isinstance(summary[key], bool)
                   or not isinstance(summary[key], int) or summary[key] < 0
                   for key in integer_keys):
                raise CandidateIntegrityError(
                    f"summary {scenario}/{symbol} integer type invalid")
            try:
                if (any(not isinstance(summary[key], str) for key in decimal_keys)
                        or any(not Decimal(summary[key]).is_finite()
                               for key in decimal_keys)):
                    raise ValueError
            except (TypeError, ValueError):
                raise CandidateIntegrityError(
                    f"summary {scenario}/{symbol} decimal type invalid") from None
            recalculated = summarize_result(
                scenario=scenario, symbol=symbol,
                signal_result={"signals": signals_by_symbol[symbol]},
                engine_result={
                    "rows": ledger,
                    "summary": _engine_summary_from_ledger(ledger, ledger_path),
                },
                config=frozen_config, fingerprint=fingerprint,
                execution_commit_sha=execution_commit)
            if summary != recalculated:
                raise CandidateIntegrityError(
                    f"summary {scenario}/{symbol} differs from signals/ledger")
            summaries[symbol][scenario] = summary
            runs[symbol][scenario] = {
                "signals": signals_by_symbol[symbol], "ledger": ledger}

    saved_screen = _candidate_json(
        targets["train_screen.json"], "candidate train screen")
    technical = derive_technical_context(
        runs=runs, config=frozen_config,
        candidate_fingerprints={symbol: fingerprint for symbol in EXECUTION_ORDER},
        initial_config_sha256=config_sha, final_config_sha256=config_sha,
        validation_consumed=bool(
            manifest["validation_consumed"]
            or source_reference["validation_consumed"]
            or saved_screen.get("validation_consumed")),
        test_consumed=bool(
            manifest["test_consumed"] or source_reference["test_consumed"]
            or saved_screen.get("test_consumed")),
    )
    recalculated_screen = evaluate_train_screen(
        summaries["BTCUSDT"], frozen_config, technical, execution_commit)
    recalculated_screen.update({
        "candidate_fingerprint": fingerprint,
        "replication_symbol": "ETHUSDT",
        "replication_mode": "LOCKED_FROM_BTC",
    })
    if (saved_screen != recalculated_screen
            or manifest["train_screen_state"] != saved_screen["state"]):
        raise CandidateIntegrityError(
            "candidate train screen differs from row-derived recalculation")
    return {
        "state": manifest["state"],
        "manifest": manifest,
        "artifact_count": len(EXPECTED_ARTIFACT_PATHS),
        "artifact_paths": sorted(EXPECTED_ARTIFACT_PATHS),
        "technical_context": technical,
        "recalculated_train_screen": recalculated_screen,
        "summaries": summaries,
    }


def _execution_commit(root: Path) -> str:
    try:
        head = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        dirty = subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=root, text=True).strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ConfigError(f"cannot establish C04 execution commit: {exc}") from None
    if not _valid_sha256(head, length=40) or dirty:
        raise ConfigError("C04 execution requires a clean exact Git commit")
    return head


def run_c04(*, output_root: Path, root: Path | None = None,
            analytic_output_root: Path | None = None,
            write_evidence: bool = True) -> dict:
    if CANDIDATE_RUN_STATE == "CONSUMED":
        raise OutputConflictError(
            "B5-C04 is consumed; economic rerun is forbidden")
    if CANDIDATE_RUN_STATE != "AUTHORIZED_ONCE":
        raise CandidateIntegrityError("B5-C04 frozen run state is invalid")

    base = (root or repo_root()).resolve()
    config, _ = load_config_and_schema(base)
    auth = config["authorizations"]
    unsafe = (
        "validation_consumption_allowed", "test_consumption_allowed",
        "strategy_search_allowed", "optimization_allowed", "retuning_allowed",
        "testnet_allowed", "shadow_allowed", "live_allowed", "trading_allowed",
        "real_money_allowed",
    )
    if any(auth[key] for key in unsafe):
        raise ConfigError("unsafe B5 C04 authorization enabled")
    if (not auth["candidate_implementation_allowed"]
            or not auth["train_economic_run_allowed"]
            or config["candidate"]["economic_runs_authorized"] != 1):
        raise ConfigError("B5 C04 single TRAIN run is not authorized")
    execution_commit = _execution_commit(base)

    b34_root = (analytic_output_root or (base / "data/track_b/b34")).resolve()
    verified = b34ext.verify(output_root=b34_root, root=base)
    if (verified["analytic_dataset_id"] != config["data"]["analytic_dataset_id"]
            or verified["manifest_sha256"] !=
            config["data"]["analytic_manifest_sha256"]):
        raise CandidateIntegrityError(
            "B34 180d dataset identity/hash differs from frozen C04")
    b34_config, _ = b34ext.load_config_and_schema(base)
    fingerprint = candidate_fingerprint(
        config, verified["analytic_dataset_id"], verified["manifest_sha256"])
    output_base = Path(output_root).resolve()
    candidate_dir = output_base / "candidates" / CANDIDATE_ID / fingerprint
    if candidate_dir.exists():
        raise OutputConflictError(
            f"candidate output exists; overwrite forbidden: {fingerprint}")

    expected_order = (
        config["candidate"]["discovery_symbol"],
        config["candidate"]["replication_symbol"],
    )
    if expected_order != EXECUTION_ORDER:
        raise ConfigError("discovery/replication execution order differs from freeze")
    train_rows: dict[str, list[dict]] = {}
    for symbol in EXECUTION_ORDER:
        rows = [row for row in verified["rows_by_symbol"][symbol]
                if row["split_label"] == "TRAIN"]
        if (len(rows) != config["data"]["expected_train_bars_per_symbol"]
                or int(rows[0]["bar_open_ms"]) != config["data"]["train_start_ms"]
                or int(rows[-1]["decision_time_ms"]) !=
                config["data"]["train_end_ms_exclusive"]):
            raise CandidateIntegrityError(
                f"TRAIN boundaries/count differ for {symbol}")
        train_days = {int(row["bar_open_ms"]) // DAY_MS for row in rows}
        if len(train_days) != config["data"]["expected_train_utc_days"]:
            raise CandidateIntegrityError(
                f"TRAIN UTC-day count differs for {symbol}")
        train_rows[symbol] = rows

    candidate_dir.mkdir(parents=True, exist_ok=False)
    artifact_entries: list[dict] = []

    def publish(relative: str, body: bytes) -> None:
        target = analytic._safe_relative(candidate_dir, relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        b2art.atomic_create_bytes(target, body)
        artifact_entries.append({
            "relative_path": relative,
            "byte_size": len(body),
            "sha256": hashlib.sha256(body).hexdigest(),
        })

    publish("candidate_config.snapshot.json", b2art.canonical_json_bytes(config))
    source_reference = {
        "schema": "track-b-b5-c04-source-reference-v1",
        "analytic_dataset_id": verified["analytic_dataset_id"],
        "analytic_manifest_sha256": verified["manifest_sha256"],
        "economic_split_consumed": "TRAIN",
        "train_start_ms": config["data"]["train_start_ms"],
        "train_end_ms_exclusive": config["data"]["train_end_ms_exclusive"],
        "train_bars_per_symbol": config["data"]["expected_train_bars_per_symbol"],
        "reserved_splits_structurally_verified": ["VALIDATION", "TEST"],
        "reserved_bar_counts_per_symbol": {"VALIDATION": 576, "TEST": 576},
        "validation_consumed": False,
        "test_consumed": False,
    }
    publish("source_manifest_reference.json",
            b2art.canonical_json_bytes(source_reference))
    frozen_config_sha = hashlib.sha256(
        b2art.canonical_json_bytes(config)).hexdigest()
    summaries: dict[str, dict[str, dict]] = {}
    technical_runs: dict[str, dict[str, dict]] = {}
    for symbol in EXECUTION_ORDER:
        if hashlib.sha256(
                b2art.canonical_json_bytes(config)).hexdigest() != frozen_config_sha:
            raise CandidateIntegrityError(
                "candidate config mutated before symbol execution")
        signal_result = generate_signals(
            train_rows[symbol], symbol=symbol, config=config)
        publish(f"signals/{symbol}.csv", signal_result["csv_bytes"])
        summaries[symbol] = {}
        technical_runs[symbol] = {}
        for scenario in SCENARIO_ORDER:
            engine_config = _scenario_b34_config(
                b34_config, config, scenario)
            engine_result = backtester.run_backtest(
                train_rows[symbol], signal_result["targets"],
                symbol=symbol, config=engine_config)
            summary = summarize_result(
                scenario=scenario, symbol=symbol,
                signal_result=signal_result, engine_result=engine_result,
                config=config, fingerprint=fingerprint,
                execution_commit_sha=execution_commit)
            publish(f"ledgers/{scenario}/{symbol}.csv",
                    engine_result["csv_bytes"])
            publish(f"summaries/{scenario}/{symbol}.json",
                    b2art.canonical_json_bytes(summary))
            summaries[symbol][scenario] = summary
            technical_runs[symbol][scenario] = {
                "signals": signal_result["signals"],
                "ledger": engine_result["rows"],
            }
            if hashlib.sha256(
                    b2art.canonical_json_bytes(config)).hexdigest() != frozen_config_sha:
                raise CandidateIntegrityError(
                    "candidate config mutated between scenarios")

    final_config_sha = hashlib.sha256(
        b2art.canonical_json_bytes(config)).hexdigest()
    technical_context = derive_technical_context(
        runs=technical_runs, config=config,
        candidate_fingerprints={symbol: fingerprint for symbol in EXECUTION_ORDER},
        initial_config_sha256=frozen_config_sha,
        final_config_sha256=final_config_sha,
        validation_consumed=False, test_consumed=False)
    screen = evaluate_train_screen(
        summaries["BTCUSDT"], config, technical_context, execution_commit)
    screen.update({
        "candidate_fingerprint": fingerprint,
        "replication_symbol": "ETHUSDT",
        "replication_mode": "LOCKED_FROM_BTC",
    })
    publish("train_screen.json", b2art.canonical_json_bytes(screen))
    if ({item["relative_path"] for item in artifact_entries}
            != EXPECTED_ARTIFACT_PATHS or len(artifact_entries) != 17):
        raise CandidateIntegrityError(
            "published artifact set differs from exact C04 contract")

    manifest = {
        "schema": "track-b-b5-c04-candidate-manifest-v1",
        "state": "COMPLETE",
        "execution_commit_sha": execution_commit,
        "candidate_id": CANDIDATE_ID,
        "candidate_fingerprint": fingerprint,
        "candidate_config_sha256": frozen_config_sha,
        "analytic_dataset_id": verified["analytic_dataset_id"],
        "analytic_manifest_sha256": verified["manifest_sha256"],
        "execution_order": list(EXECUTION_ORDER),
        "scenarios": list(SCENARIO_ORDER),
        "economic_split_consumed": "TRAIN",
        "validation_consumed": False,
        "test_consumed": False,
        "slot_consumed": True,
        "candidate_slot": "4/6",
        "vwap_mean_reversion_slot": "1/2",
        "train_screen_state": screen["state"],
        "artifacts": sorted(
            artifact_entries, key=lambda item: item["relative_path"]),
    }
    manifest_body = b2art.canonical_json_bytes(manifest)
    result = {
        "candidate_dir": candidate_dir,
        "candidate_fingerprint": fingerprint,
        "execution_commit_sha": execution_commit,
        "analytic_dataset_id": verified["analytic_dataset_id"],
        "candidate_manifest_sha256": hashlib.sha256(manifest_body).hexdigest(),
        "train_screen": screen,
        "summaries": summaries,
    }
    b2art.atomic_create_bytes(
        candidate_dir / "candidate_manifest.json", manifest_body)
    result["verification"] = verify_candidate_manifest(
        candidate_dir, base, verified_source=verified)
    if write_evidence:
        b2art.atomic_write_bytes(
            base / EVIDENCE_RELATIVE, _render_evidence(result))
    return result
