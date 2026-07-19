"""Frozen TRAIN-only implementation of B5-C02 basis mean reversion."""

from __future__ import annotations

import copy
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from pathlib import Path

from b2data import artifacts as b2art
from b34 import analytic, backtester


CANDIDATE_ID = "B5-C02-MR15-BASISZ32"
CANDIDATE_RUN_STATE = "CONSUMED"
EXECUTION_ORDER = ("BTCUSDT", "ETHUSDT")
SCENARIO_ORDER = ("BASE", "ADVERSE", "STRESS")
CONFIG_RELATIVE = Path("configs/track_b/b5_c02_v1.0.json")
SCHEMA_RELATIVE = Path("schemas/track_b_b5_c02.schema.json")
EVIDENCE_RELATIVE = Path("docs/gates/b5/evidence/B5_C02_TRAIN_RESULT_2026-07-18.md")
DAY_MS = 86_400_000
SIGNAL_COLUMNS = [
    "symbol", "bar_open_ms", "decision_time_ms", "basis_close",
    "basis_mean_previous_32", "basis_sigma_previous_32", "basis_zscore",
    "raw_signal", "requested_exposure", "executed_exposure",
    "entry_count_day", "bars_held", "blocked_by_warmup",
    "blocked_by_zero_sigma", "blocked_by_entry_window",
    "blocked_by_daily_limit", "structural_exit", "time_stop",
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
    "overnight_positions",
    "daily_limit_violations",
    "entry_window_violations",
    "holding_limit_violations",
    "absolute_holding_limit_violations",
    "invalid_exposure_violations",
    "same_bar_execution_violations",
    "forced_flat_violations",
    "retuning_detected",
    "scenario_exposure_mismatches",
    "fingerprint_mismatches",
    "validation_consumed",
    "test_consumed",
)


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
    config = _load_object(base / CONFIG_RELATIVE, "B5 C02 config")
    schema = _load_object(base / SCHEMA_RELATIVE, "B5 C02 schema")
    errors = b2art.validate_json_schema(config, schema)
    if errors:
        raise ConfigError("B5 C02 config/schema mismatch: " + "; ".join(errors))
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


def _flag(value: bool) -> str:
    return "true" if value else "false"


def _frozen_rule(config: dict) -> dict:
    rule = config["strategy"]
    expected = {
        "lookback_complete_bars": 32,
        "variance": "POPULATION",
        "variance_divisor": 32,
        "entry_z": "1.5",
        "exit_z": "0",
        "execution_lag_bars": 1,
        "same_bar_execution_allowed": False,
        "time_stop_bars": 8,
        "absolute_max_hold_bars": 16,
        "earliest_entry_utc": "00:15",
        "last_entry_utc": "19:45",
        "forced_flat_utc": "23:45",
        "max_daily_entries_per_symbol": 4,
        "decimal_precision": 50,
        "decimal_rounding": "ROUND_HALF_EVEN",
    }
    if any(rule.get(key) != value or type(rule.get(key)) is not type(value)
           for key, value in expected.items()):
        raise ConfigError("frozen C02 timing/statistical rules incompatible")
    return rule


def _basis_from_row(row: dict) -> Decimal:
    stored = analytic._decimal(row.get("basis_close"), "basis_close")
    mark = analytic._decimal(row.get("mark_close"), "mark_close", positive=True)
    index = analytic._decimal(row.get("index_close"), "index_close", positive=True)
    with localcontext() as context:
        context.prec = 28
        context.rounding = ROUND_HALF_EVEN
        calculated = mark / index - Decimal("1")
    if analytic.decimal_text(stored) != analytic.decimal_text(calculated):
        raise CandidateIntegrityError("basis_close differs from mark_close/index_close-1")
    return stored


def rolling_statistics(previous: list[Decimal], current: Decimal,
                       config: dict) -> tuple[Decimal, Decimal, Decimal | None]:
    """Return deterministic population mean, sigma and z for exactly 32 priors."""
    rule = _frozen_rule(config)
    if len(previous) != rule["lookback_complete_bars"]:
        raise CandidateIntegrityError("basis window must contain exactly 32 prior bars")
    with localcontext() as context:
        context.prec = rule["decimal_precision"]
        context.rounding = ROUND_HALF_EVEN
        divisor = Decimal(rule["variance_divisor"])
        mean = sum(previous, Decimal("0")) / divisor
        variance = sum(((value - mean) * (value - mean) for value in previous),
                       Decimal("0")) / divisor
        if variance < 0:
            raise CandidateIntegrityError("basis population variance is negative")
        sigma = variance.sqrt()
        zscore = None if sigma == 0 else (current - mean) / sigma
    return mean, sigma, zscore


def _raw_signal(zscore: Decimal | None, executed: int,
                config: dict) -> str:
    if zscore is None:
        return "NONE"
    entry = Decimal(config["strategy"]["entry_z"])
    exit_z = Decimal(config["strategy"]["exit_z"])
    if zscore < -entry:
        return "LONG"
    if zscore > entry:
        return "SHORT"
    if executed == 1 and zscore >= exit_z:
        return "EXIT_LONG"
    if executed == -1 and zscore <= exit_z:
        return "EXIT_SHORT"
    return "NONE"


def _generate_from_basis(rows: list[dict], basis_values: list[Decimal], *,
                         symbol: str, config: dict) -> dict:
    if not rows or len(rows) != len(basis_values):
        raise CandidateIntegrityError("TRAIN basis rows are empty or misaligned")
    rule = _frozen_rule(config)
    lookback = rule["lookback_complete_bars"]
    earliest = 15
    latest = 19 * 60 + 45
    pending = 0
    previous_exposure = 0
    prior_held = 0
    prior_open: int | None = None
    entries_by_day: defaultdict[int, int] = defaultdict(int)
    targets: list[int] = []
    signals: list[dict] = []

    for index, (row, basis) in enumerate(zip(rows, basis_values)):
        if row.get("symbol") != symbol or row.get("split_label") != "TRAIN":
            raise CandidateIntegrityError(
                "signals may consume homogeneous TRAIN rows only")
        bar_open = int(row["bar_open_ms"])
        decision = int(row["decision_time_ms"])
        if decision != bar_open + config["data"]["interval_ms"]:
            raise CandidateIntegrityError("decision timestamp incompatible")
        if prior_open is not None and bar_open != prior_open + config["data"]["interval_ms"]:
            raise CandidateIntegrityError("TRAIN rows are not contiguous and ordered")
        prior_open = bar_open

        forced_flat = backtester.is_forced_flat_bar(bar_open)
        executed = 0 if forced_flat else pending
        execution_day = bar_open // DAY_MS
        if executed != 0 and executed != previous_exposure:
            entries_by_day[execution_day] += 1
            if entries_by_day[execution_day] > rule["max_daily_entries_per_symbol"]:
                raise CandidateIntegrityError("daily entry limit was violated")
            minute = _minute_offset(bar_open)
            if minute < earliest or minute > latest:
                raise CandidateIntegrityError("executed entry outside frozen UTC window")

        if executed == 0:
            bars_held = 0
        elif executed == previous_exposure:
            bars_held = prior_held + 1
        else:
            bars_held = 1
        if bars_held > rule["absolute_max_hold_bars"]:
            raise CandidateIntegrityError("absolute maximum holding exceeded")

        warmup = index < lookback
        mean: Decimal | None = None
        sigma: Decimal | None = None
        zscore: Decimal | None = None
        if not warmup:
            mean, sigma, zscore = rolling_statistics(
                basis_values[index - lookback:index], basis, config)
        zero_sigma = not warmup and sigma == 0
        raw = _raw_signal(zscore, executed, config)

        requested = executed
        blocked_window = False
        blocked_daily = False
        structural_exit = False
        time_stop = False
        reason = "HOLD" if executed else "FLAT_NO_SIGNAL"

        def request_entry(desired: int) -> tuple[int, str]:
            nonlocal blocked_window, blocked_daily
            minute = _minute_offset(decision)
            if minute < earliest or minute > latest:
                blocked_window = True
                return 0, "ENTRY_WINDOW_BLOCKED"
            decision_day = decision // DAY_MS
            if entries_by_day[decision_day] >= rule["max_daily_entries_per_symbol"]:
                blocked_daily = True
                return 0, "DAILY_LIMIT_BLOCKED"
            return desired, "REVERSAL_REQUESTED" if executed else "ENTRY_REQUESTED"

        if forced_flat:
            requested, reason = 0, "FORCED_FLAT"
        elif warmup:
            requested, reason = 0, "WARMUP"
        elif zero_sigma:
            requested, reason = executed, "ZERO_SIGMA_HOLD" if executed else "ZERO_SIGMA"
        elif executed != 0 and bars_held == rule["time_stop_bars"]:
            requested, time_stop, reason = 0, True, "TIME_STOP"
        elif executed == 1 and raw in {"EXIT_LONG", "SHORT"}:
            structural_exit = True
            if raw == "SHORT":
                requested, reason = request_entry(-1)
                if requested == 0 and (blocked_window or blocked_daily):
                    reason += "_EXIT_TO_FLAT"
            else:
                requested, reason = 0, "MEAN_EXIT_LONG"
        elif executed == -1 and raw in {"EXIT_SHORT", "LONG"}:
            structural_exit = True
            if raw == "LONG":
                requested, reason = request_entry(1)
                if requested == 0 and (blocked_window or blocked_daily):
                    reason += "_EXIT_TO_FLAT"
            else:
                requested, reason = 0, "MEAN_EXIT_SHORT"
        elif executed == 0 and raw in {"LONG", "SHORT"}:
            requested, reason = request_entry(1 if raw == "LONG" else -1)
        elif (executed == 1 and raw == "LONG") or (executed == -1 and raw == "SHORT"):
            reason = "SAME_DIRECTION_HELD"

        if requested not in {-1, 0, 1}:
            raise CandidateIntegrityError("invalid requested exposure")
        targets.append(requested)
        signals.append({
            "symbol": symbol,
            "bar_open_ms": bar_open,
            "decision_time_ms": decision,
            "basis_close": analytic.decimal_text(basis),
            "basis_mean_previous_32": "" if mean is None else analytic.decimal_text(mean),
            "basis_sigma_previous_32": "" if sigma is None else analytic.decimal_text(sigma),
            "basis_zscore": "" if zscore is None else analytic.decimal_text(zscore),
            "raw_signal": raw,
            "requested_exposure": requested,
            "executed_exposure": executed,
            "entry_count_day": entries_by_day[execution_day],
            "bars_held": bars_held,
            "blocked_by_warmup": _flag(warmup),
            "blocked_by_zero_sigma": _flag(zero_sigma),
            "blocked_by_entry_window": _flag(blocked_window),
            "blocked_by_daily_limit": _flag(blocked_daily),
            "structural_exit": _flag(structural_exit),
            "time_stop": _flag(time_stop),
            "forced_flat": _flag(forced_flat),
            "reason": reason,
        })
        previous_exposure = executed
        prior_held = bars_held
        pending = 0 if forced_flat else requested

    return {
        "targets": targets,
        "signals": signals,
        "csv_bytes": analytic.csv_bytes(signals, SIGNAL_COLUMNS),
        "entries_by_day": dict(entries_by_day),
    }


def generate_signals(rows: list[dict], *, symbol: str, config: dict) -> dict:
    """Create causal targets from verified basis bars; calculate no P&L here."""
    basis_values = [_basis_from_row(row) for row in rows]
    return _generate_from_basis(rows, basis_values, symbol=symbol, config=config)


def _scenario_b34_config(b34_config: dict, candidate_config: dict,
                         scenario: str) -> dict:
    if scenario not in SCENARIO_ORDER:
        raise ConfigError("unknown frozen C02 scenario")
    result = copy.deepcopy(b34_config)
    if result["costs"]["fee_taker_per_side"] != candidate_config["costs"]["fee_taker_per_side"]:
        raise CandidateIntegrityError("B34 fee differs from frozen C02 fee")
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
    """Recompute technical invariants from rows instead of trusting summaries."""
    result = clean_technical_context()
    strategy = config["strategy"]
    allowed = set(strategy["allowed_exposures"])
    result["causal_or_integrity_failures"] += int(len(signals) != len(ledger))
    executions: list[int] = []
    entries_by_day: defaultdict[int, int] = defaultdict(int)
    previous_requested = 0
    previous_executed = 0

    for signal, row in zip(signals, ledger):
        try:
            bar_open = int(row["bar_open_ms"])
            decision_time = int(row["decision_time_ms"])
            requested = int(row["requested_exposure"])
            executed = int(row["executed_exposure"])
            signal_requested = int(signal["requested_exposure"])
            signal_executed = int(signal["executed_exposure"])
            signal_open = int(signal["bar_open_ms"])
            signal_decision = int(signal["decision_time_ms"])
        except (KeyError, TypeError, ValueError):
            result["causal_or_integrity_failures"] += 1
            continue

        if (row.get("symbol") != signal.get("symbol")
                or row.get("split_label") != "TRAIN"
                or bar_open != signal_open
                or decision_time != signal_decision
                or decision_time != bar_open + config["data"]["interval_ms"]
                or requested != signal_requested
                or executed != signal_executed):
            result["causal_or_integrity_failures"] += 1
        result["invalid_exposure_violations"] += int(requested not in allowed)
        result["invalid_exposure_violations"] += int(executed not in allowed)

        forced_flat = backtester.is_forced_flat_bar(bar_open)
        expected_execution = 0 if forced_flat else previous_requested
        if executed != expected_execution:
            result["causal_or_integrity_failures"] += 1
            if executed == requested and requested != previous_requested:
                result["same_bar_execution_violations"] += 1
        if forced_flat and (executed != 0 or requested != 0):
            result["forced_flat_violations"] += 1
        if ((row.get("forced_flat") == "true") != forced_flat
                or (signal.get("forced_flat") == "true") != forced_flat):
            result["causal_or_integrity_failures"] += 1

        if executed != 0 and executed != previous_executed:
            entries_by_day[bar_open // DAY_MS] += 1
            minute = _minute_offset(bar_open)
            result["entry_window_violations"] += int(
                minute < 15 or minute > 19 * 60 + 45)
        executions.append(executed)
        previous_requested = requested
        previous_executed = executed

    limit = strategy["max_daily_entries_per_symbol"]
    result["daily_limit_violations"] = sum(
        max(0, value - limit) for value in entries_by_day.values())
    holdings = _holding_lengths(executions)
    maximum_holding = max(holdings, default=0)
    result["maximum_holding_bars"] = maximum_holding
    result["holding_limit_violations"] = sum(
        value > strategy["time_stop_bars"] for value in holdings)
    result["absolute_holding_limit_violations"] = sum(
        value > strategy["absolute_max_hold_bars"] for value in holdings)

    for index, exposure in enumerate(executions[:-1]):
        try:
            current_day = int(ledger[index]["bar_open_ms"]) // DAY_MS
            next_day = int(ledger[index + 1]["bar_open_ms"]) // DAY_MS
        except (KeyError, TypeError, ValueError):
            result["causal_or_integrity_failures"] += 1
            continue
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
    expected_runs = {(symbol, scenario) for symbol in EXECUTION_ORDER
                     for scenario in SCENARIO_ORDER}
    actual_runs = {(symbol, scenario) for symbol, scenarios in runs.items()
                   for scenario in scenarios}
    context["causal_or_integrity_failures"] += len(expected_runs ^ actual_runs)

    per_run_fields = TECHNICAL_COUNT_FIELDS[:9]
    for symbol, scenario in sorted(expected_runs & actual_runs):
        item = runs[symbol][scenario]
        violations = derive_technical_violations(
            item.get("signals", []), item.get("ledger", []), config)
        for field in per_run_fields:
            context[field] = max(context[field], violations[field])
        context["maximum_holding_bars"] = max(
            context["maximum_holding_bars"], violations["maximum_holding_bars"])

    for symbol in EXECUTION_ORDER:
        if symbol not in runs or "BASE" not in runs[symbol]:
            continue
        base_rows = runs[symbol]["BASE"].get("ledger", [])
        base_signature = tuple(
            (row.get("requested_exposure"), row.get("executed_exposure"))
            for row in base_rows)
        for scenario in SCENARIO_ORDER[1:]:
            scenario_rows = runs[symbol].get(scenario, {}).get("ledger", [])
            signature = tuple(
                (row.get("requested_exposure"), row.get("executed_exposure"))
                for row in scenario_rows)
            context["scenario_exposure_mismatches"] += int(signature != base_signature)

    if set(candidate_fingerprints) != set(EXECUTION_ORDER):
        context["fingerprint_mismatches"] += 1
    context["fingerprint_mismatches"] += int(
        len(set(candidate_fingerprints.values())) != 1)
    context["retuning_detected"] = int(initial_config_sha256 != final_config_sha256)
    context["validation_consumed"] = int(validation_consumed)
    context["test_consumed"] = int(test_consumed)
    return context


def summarize_result(*, scenario: str, symbol: str, signal_result: dict,
                     engine_result: dict, config: dict,
                     fingerprint: str) -> dict:
    signals = signal_result["signals"]
    ledger = engine_result["rows"]
    technical = derive_technical_violations(signals, ledger, config)
    exposures = [int(row["executed_exposure"]) for row in ledger]
    entries = 0
    reversals = 0
    prior = 0
    for exposure in exposures:
        if exposure != 0 and exposure != prior:
            entries += 1
            reversals += int(prior != 0)
        prior = exposure
    holdings = _holding_lengths(exposures)
    active_days = len({int(row["bar_open_ms"]) // DAY_MS for row in ledger
                       if int(row["executed_exposure"]) != 0})
    counts = Counter(exposures)
    engine = engine_result["summary"]
    violations = sum(technical[field] for field in TECHNICAL_COUNT_FIELDS[:9])
    summary = {
        "candidate_id": CANDIDATE_ID,
        "candidate_fingerprint": fingerprint,
        "scenario": scenario,
        "symbol": symbol,
        "bars": len(ledger),
        "warmup_bars": sum(row["blocked_by_warmup"] == "true" for row in signals),
        "zero_sigma_bars": sum(row["blocked_by_zero_sigma"] == "true" for row in signals),
        "active_days": active_days,
        "entries": entries,
        "reversals": reversals,
        "structural_exits": sum(row["structural_exit"] == "true" for row in signals),
        "time_stops": sum(row["time_stop"] == "true" for row in signals),
        "forced_flats": sum(row["forced_flat"] == "true"
                            and int(row["previous_exposure"]) != 0 for row in ledger),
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
                          technical_context: dict[str, int]) -> dict:
    base = summaries["BASE"]
    adverse = summaries["ADVERSE"]
    stress = summaries["STRESS"]
    screen = config["train_screen"]
    expected_context = set(clean_technical_context())
    if (set(technical_context) != expected_context
            or any(isinstance(value, bool) or not isinstance(value, int) or value < 0
                   for value in technical_context.values())):
        raise CandidateIntegrityError("technical context is incomplete or invalid")
    violations = sum(technical_context[field] for field in TECHNICAL_COUNT_FIELDS)
    if violations:
        state = "TECHNICALLY_INVALID"
    elif (base["entries"] < screen["minimum_entries"]
          or base["active_days"] < screen["minimum_active_utc_days"]):
        state = "TRAIN_INSUFFICIENT_ACTIVITY"
    elif (Decimal(base["net_return"]) > Decimal(
            screen["base_net_return_strictly_greater_than"])
          and Decimal(adverse["net_return"]) > Decimal(
              screen["adverse_net_return_strictly_greater_than"])
          and Decimal(base["max_drawdown"]) < Decimal(
              screen["base_max_drawdown_strictly_less_than"])):
        state = "TRAIN_SCREEN_PASS"
    else:
        state = "TRAIN_SCREEN_FAIL"
    return {
        "schema": "track-b-b5-c02-train-screen-v1",
        "candidate_id": CANDIDATE_ID,
        "state": state,
        "discovery_symbol": "BTCUSDT",
        "entries": base["entries"],
        "active_utc_days": base["active_days"],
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
        "candidate_slot": "2/6",
        "basis_mean_reversion_15m_slot": "1/2",
    }


def _render_evidence(result: dict) -> bytes:
    screen = result["train_screen"]
    lines = [
        "# Resultado TRAIN B5-C02",
        "",
        "**Estado:** ACTIVE_CANONICAL",
        "**Canónico para:** resultado completo de la corrida real única TRAIN del candidato B5-C02",
        "**Autoridad:** acto USER 2026-07-18, config congelado y manifest local C02",
        "**Última revisión:** 2026-07-18",
        "**Sustituye:** evidencia PENDING del mismo incremento antes de la corrida",
        "**No contiene:** VALIDATION, TEST, clasificación OOS ni autorización de ejecución",
        "",
        "## Identidad y alcance",
        "",
        f"- candidato: `{CANDIDATE_ID}`; fingerprint `{result['candidate_fingerprint']}`;",
        f"- fuente: `{result['analytic_dataset_id']}`; split económico exclusivo `TRAIN`;",
        "- BTCUSDT discovery se ejecutó primero; ETHUSDT fue replicación `LOCKED_FROM_BTC`;",
        "- C02 consumido `2/6`; basis mean reversion 15m consumido `1/2`; cero retuning;",
        "- C01 quedó intacto; VALIDATION y TEST permanecieron sellados y no consumidos.",
        "",
        "## Resultados por escenario",
        "",
        "| Símbolo/escenario | Entradas | Días | Neto | Equity | MaxDD | Turnover | Fees | Slippage | Funding |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for symbol in EXECUTION_ORDER:
        for scenario in SCENARIO_ORDER:
            item = result["summaries"][symbol][scenario]
            lines.append(
                f"| {symbol}/{scenario} | {item['entries']} | {item['active_days']} | "
                f"{item['net_return']} | {item['final_equity']} | {item['max_drawdown']} | "
                f"{item['turnover']} | {item['fees']} | {item['slippage']} | {item['funding']} |")
    btc = result["summaries"]["BTCUSDT"]["BASE"]
    eth = result["summaries"]["ETHUSDT"]["BASE"]
    lines += [
        "",
        "## Pantalla y controles",
        "",
        f"- pantalla predefinida BTC: **{screen['state']}**; STRESS fue solo diagnóstico;",
        f"- actividad BTC: {btc['entries']} entradas en {btc['active_days']} días UTC;",
        f"- holding BTC medio/máximo: {btc['average_holding_bars']}/{btc['maximum_holding_bars']} barras;",
        f"- holding ETH medio/máximo: {eth['average_holding_bars']}/{eth['maximum_holding_bars']} barras;",
        "- overnight, infracciones técnicas y consumo OOS: 0;",
        "- fee, slippage y funding permanecieron separados;",
        f"- candidate manifest SHA-256: `{result['candidate_manifest_sha256']}`.",
        "",
        "Un PASS solo permite proponer un acto humano posterior para abrir VALIDATION de C02.",
        "Un FAIL o actividad insuficiente mantiene C02 consumido y exige un candidato distinto",
        "mediante acto separado. B6, testnet, shadow, live, trading y dinero real siguen bloqueados.",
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


def _valid_sha256(value: object) -> bool:
    if not isinstance(value, str) or len(value) != 64:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def verify_candidate_manifest(candidate_dir: Path, root: Path | None = None,
                              *, verified_source: dict | None = None) -> dict:
    """Fail-closed verification of the complete, exact C02 candidate bundle."""
    candidate_dir = Path(candidate_dir).resolve()
    manifest_path = candidate_dir / "candidate_manifest.json"
    manifest = _candidate_json(manifest_path, "candidate manifest")
    manifest_keys = {
        "schema", "state", "candidate_id", "candidate_fingerprint",
        "candidate_config_sha256", "analytic_dataset_id",
        "analytic_manifest_sha256", "execution_order", "scenarios",
        "economic_split_consumed", "validation_consumed", "test_consumed",
        "slot_consumed", "candidate_slot", "basis_mean_reversion_15m_slot",
        "train_screen_state", "artifacts",
    }
    if set(manifest) != manifest_keys:
        raise CandidateIntegrityError("candidate manifest metadata/type invalid")
    listed = manifest["artifacts"]
    if not isinstance(listed, list) or len(listed) != 17:
        raise CandidateIntegrityError("candidate manifest must list exactly 17 artifacts")

    manifest_paths: list[str] = []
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
        manifest_paths.append(relative)
        targets[relative] = target
    if len(set(manifest_paths)) != len(manifest_paths):
        raise CandidateIntegrityError(
            "candidate manifest contains duplicate artifact paths")
    if set(manifest_paths) != EXPECTED_ARTIFACT_PATHS:
        raise CandidateIntegrityError(
            "candidate manifest differs from exact 17-artifact contract")
    if manifest_paths != sorted(manifest_paths):
        raise CandidateIntegrityError(
            "candidate manifest artifact order is not canonical")

    actual_paths = {
        path.relative_to(candidate_dir).as_posix()
        for path in candidate_dir.rglob("*") if path.is_file()
    }
    expected_filesystem = EXPECTED_ARTIFACT_PATHS | {"candidate_manifest.json"}
    if actual_paths != expected_filesystem:
        raise CandidateIntegrityError(
            "candidate filesystem differs from exact bundle contract")
    entries_by_path = {item["relative_path"]: item for item in listed}
    for relative in sorted(EXPECTED_ARTIFACT_PATHS):
        target = targets[relative]
        item = entries_by_path[relative]
        if not target.is_file():
            raise CandidateIntegrityError(f"candidate artifact missing: {relative}")
        if (target.stat().st_size != item["byte_size"]
                or b2art.sha256_file(target) != item["sha256"]):
            raise CandidateIntegrityError(
                f"candidate artifact hash/size mismatch: {relative}")

    frozen_config, _ = load_config_and_schema(root)
    config_path = targets["candidate_config.snapshot.json"]
    config_snapshot = _candidate_json(config_path, "candidate config snapshot")
    canonical_config = b2art.canonical_json_bytes(frozen_config)
    if (config_snapshot != frozen_config
            or config_path.read_bytes() != canonical_config):
        raise CandidateIntegrityError(
            "candidate config snapshot differs from frozen config")
    config_sha = hashlib.sha256(canonical_config).hexdigest()

    source_path = targets["source_manifest_reference.json"]
    source_reference = _candidate_json(source_path, "candidate source reference")
    expected_source = {
        "schema": "track-b-b5-c02-source-reference-v1",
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
            or source_path.read_bytes() != b2art.canonical_json_bytes(expected_source)):
        raise CandidateIntegrityError(
            "candidate source manifest reference differs from freeze")

    fingerprint = candidate_fingerprint(
        frozen_config, expected_source["analytic_dataset_id"],
        expected_source["analytic_manifest_sha256"])
    expected_manifest_metadata = {
        "schema": "track-b-b5-c02-candidate-manifest-v1",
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
        "candidate_slot": "2/6",
        "basis_mean_reversion_15m_slot": "1/2",
    }
    for key, expected_value in expected_manifest_metadata.items():
        if (manifest.get(key) != expected_value
                or type(manifest.get(key)) is not type(expected_value)):
            raise CandidateIntegrityError(
                f"candidate manifest metadata invalid: {key}")
    if (manifest["train_screen_state"] not in
            frozen_config["train_screen"]["allowed_states"]
            or candidate_dir.name != fingerprint
            or candidate_dir.parent.name != CANDIDATE_ID):
        raise CandidateIntegrityError(
            "candidate manifest fingerprint/path/state invalid")

    expected_rows = frozen_config["data"]["expected_train_bars_per_symbol"]
    interval = frozen_config["data"]["interval_ms"]
    start = frozen_config["data"]["train_start_ms"]
    signals_by_symbol: dict[str, list[dict]] = {}
    for symbol in EXECUTION_ORDER:
        path = targets[f"signals/{symbol}.csv"]
        rows = _candidate_csv(path, f"signals {symbol}", SIGNAL_COLUMNS)
        if len(rows) != expected_rows:
            raise CandidateIntegrityError(
                f"signals {symbol} row count invalid")
        basis_values: list[Decimal] = []
        regeneration_rows: list[dict] = []
        for index, row in enumerate(rows):
            expected_open = start + index * interval
            if (row.get("symbol") != symbol
                    or row.get("bar_open_ms") != str(expected_open)
                    or row.get("decision_time_ms") != str(expected_open + interval)):
                raise CandidateIntegrityError(
                    f"signals {symbol} metadata/path mismatch")
            try:
                basis = Decimal(row["basis_close"])
            except (KeyError, ValueError):
                raise CandidateIntegrityError(
                    f"signals {symbol} basis invalid") from None
            if not basis.is_finite():
                raise CandidateIntegrityError(
                    f"signals {symbol} basis invalid")
            basis_values.append(basis)
            regeneration_rows.append({
                "symbol": symbol,
                "bar_open_ms": expected_open,
                "decision_time_ms": expected_open + interval,
                "split_label": "TRAIN",
            })
        regenerated = _generate_from_basis(
            regeneration_rows, basis_values, symbol=symbol, config=frozen_config)
        if path.read_bytes() != regenerated["csv_bytes"]:
            raise CandidateIntegrityError(
                f"signals {symbol} differ from row-derived causal regeneration")
        signals_by_symbol[symbol] = rows

    if verified_source is not None:
        if (verified_source.get("analytic_dataset_id") !=
                expected_source["analytic_dataset_id"]
                or verified_source.get("manifest_sha256") !=
                expected_source["analytic_manifest_sha256"]):
            raise CandidateIntegrityError(
                "verified B34 source identity differs from C02 freeze")
        for symbol in EXECUTION_ORDER:
            source_train = [
                row for row in verified_source["rows_by_symbol"][symbol]
                if row["split_label"] == "TRAIN"
            ]
            saved_basis = [row["basis_close"] for row in signals_by_symbol[symbol]]
            source_basis = [row["basis_close"] for row in source_train]
            if saved_basis != source_basis:
                raise CandidateIntegrityError(
                    f"signals {symbol} basis differs from verified B34 TRAIN")

    summary_keys = {
        "candidate_id", "candidate_fingerprint", "scenario", "symbol",
        "bars", "warmup_bars", "zero_sigma_bars", "active_days", "entries",
        "reversals", "structural_exits", "time_stops", "forced_flats",
        "long_bars", "short_bars", "flat_bars", "gross_return", "fees",
        "slippage", "funding", "net_return", "final_equity", "max_drawdown",
        "turnover", "average_holding_bars", "maximum_holding_bars",
        "overnight_positions", "violations", "deterministic_hash",
    }
    summary_ints = {
        "bars", "warmup_bars", "zero_sigma_bars", "active_days", "entries",
        "reversals", "structural_exits", "time_stops", "forced_flats",
        "long_bars", "short_bars", "flat_bars", "maximum_holding_bars",
        "overnight_positions", "violations",
    }
    summary_decimals = {
        "gross_return", "fees", "slippage", "funding", "net_return",
        "final_equity", "max_drawdown", "turnover", "average_holding_bars",
    }
    runs: dict[str, dict[str, dict]] = {symbol: {} for symbol in EXECUTION_ORDER}
    summaries: dict[str, dict[str, dict]] = {symbol: {} for symbol in EXECUTION_ORDER}
    for symbol in EXECUTION_ORDER:
        for scenario in SCENARIO_ORDER:
            ledger_path = targets[f"ledgers/{scenario}/{symbol}.csv"]
            ledger = _candidate_csv(
                ledger_path, f"ledger {scenario}/{symbol}",
                backtester.BACKTEST_COLUMNS)
            if len(ledger) != expected_rows:
                raise CandidateIntegrityError(
                    f"ledger {scenario}/{symbol} row count invalid")
            for index, row in enumerate(ledger):
                expected_open = start + index * interval
                if (row.get("symbol") != symbol
                        or row.get("split_label") != "TRAIN"
                        or row.get("bar_open_ms") != str(expected_open)
                        or row.get("decision_time_ms") != str(expected_open + interval)):
                    raise CandidateIntegrityError(
                        f"ledger {scenario}/{symbol} metadata/path mismatch")

            summary = _candidate_json(
                targets[f"summaries/{scenario}/{symbol}.json"],
                f"summary {scenario}/{symbol}")
            if (set(summary) != summary_keys
                    or summary.get("candidate_id") != CANDIDATE_ID
                    or summary.get("candidate_fingerprint") != fingerprint
                    or summary.get("scenario") != scenario
                    or summary.get("symbol") != symbol):
                raise CandidateIntegrityError(
                    f"summary {scenario}/{symbol} metadata/path mismatch")
            if any(isinstance(summary[key], bool)
                   or not isinstance(summary[key], int) or summary[key] < 0
                   for key in summary_ints):
                raise CandidateIntegrityError(
                    f"summary {scenario}/{symbol} integer type invalid")
            if (summary["bars"] != expected_rows
                    or summary["long_bars"] + summary["short_bars"]
                    + summary["flat_bars"] != expected_rows
                    or not _valid_sha256(summary["deterministic_hash"])):
                raise CandidateIntegrityError(
                    f"summary {scenario}/{symbol} counts/hash invalid")
            try:
                if (any(not isinstance(summary[key], str)
                        for key in summary_decimals)
                        or any(not Decimal(summary[key]).is_finite()
                               for key in summary_decimals)):
                    raise ValueError
            except (TypeError, ValueError):
                raise CandidateIntegrityError(
                    f"summary {scenario}/{symbol} decimal type invalid") from None

            try:
                gross = sum((Decimal(row["gross_return"]) for row in ledger),
                            Decimal("0"))
                fees = sum((Decimal(row["fee_cost"]) for row in ledger),
                           Decimal("0"))
                slippage = sum((Decimal(row["slippage_cost"]) for row in ledger),
                               Decimal("0"))
                funding = sum((Decimal(row["funding_cashflow"]) for row in ledger),
                              Decimal("0"))
                turnover = sum((Decimal(row["turnover"]) for row in ledger),
                               Decimal("0"))
                equity_values = [Decimal(row["equity"]) for row in ledger]
            except (KeyError, TypeError, ValueError):
                raise CandidateIntegrityError(
                    f"ledger {scenario}/{symbol} numeric metadata invalid") from None
            peak = Decimal("1")
            max_drawdown = Decimal("0")
            for equity in equity_values:
                if not equity.is_finite() or equity <= 0:
                    raise CandidateIntegrityError(
                        f"ledger {scenario}/{symbol} equity invalid")
                peak = max(peak, equity)
                max_drawdown = max(max_drawdown, (peak - equity) / peak)
            final_equity = equity_values[-1]
            engine_summary = {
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
            recalculated = summarize_result(
                scenario=scenario, symbol=symbol,
                signal_result={"signals": signals_by_symbol[symbol]},
                engine_result={"rows": ledger, "summary": engine_summary},
                config=frozen_config, fingerprint=fingerprint)
            if summary != recalculated:
                raise CandidateIntegrityError(
                    f"summary {scenario}/{symbol} differs from signals/ledger")
            summaries[symbol][scenario] = summary
            runs[symbol][scenario] = {
                "signals": signals_by_symbol[symbol], "ledger": ledger}

    saved_screen = _candidate_json(
        targets["train_screen.json"], "candidate train screen")
    screen_keys = {
        "schema", "candidate_id", "state", "discovery_symbol", "entries",
        "active_utc_days", "base_net_return", "adverse_net_return",
        "stress_net_return_diagnostic_only", "base_max_drawdown",
        "overnight_positions", "rule_violations", "stress_part_of_pass",
        "classification_is_out_of_sample", "validation_consumed",
        "test_consumed", "slot_consumed", "candidate_slot",
        "basis_mean_reversion_15m_slot", "candidate_fingerprint",
        "replication_symbol", "replication_mode",
    }
    if set(saved_screen) != screen_keys:
        raise CandidateIntegrityError(
            "candidate train screen metadata/type invalid")
    expected_screen_metadata = {
        "schema": "track-b-b5-c02-train-screen-v1",
        "candidate_id": CANDIDATE_ID,
        "discovery_symbol": "BTCUSDT",
        "stress_part_of_pass": False,
        "classification_is_out_of_sample": False,
        "slot_consumed": True,
        "candidate_slot": "2/6",
        "basis_mean_reversion_15m_slot": "1/2",
        "candidate_fingerprint": fingerprint,
        "replication_symbol": "ETHUSDT",
        "replication_mode": "LOCKED_FROM_BTC",
    }
    if any(saved_screen.get(key) != value
           or type(saved_screen.get(key)) is not type(value)
           for key, value in expected_screen_metadata.items()):
        raise CandidateIntegrityError(
            "candidate train screen identity/type invalid")
    for key in ("entries", "active_utc_days", "overnight_positions",
                "rule_violations"):
        if (isinstance(saved_screen.get(key), bool)
                or not isinstance(saved_screen.get(key), int)
                or saved_screen[key] < 0):
            raise CandidateIntegrityError(
                "candidate train screen integer type invalid")

    technical_context = derive_technical_context(
        runs=runs, config=frozen_config,
        candidate_fingerprints={symbol: fingerprint for symbol in EXECUTION_ORDER},
        initial_config_sha256=config_sha, final_config_sha256=config_sha,
        validation_consumed=bool(
            manifest["validation_consumed"]
            or source_reference["validation_consumed"]
            or saved_screen["validation_consumed"]),
        test_consumed=bool(
            manifest["test_consumed"] or source_reference["test_consumed"]
            or saved_screen["test_consumed"]),
    )
    recalculated_screen = evaluate_train_screen(
        summaries["BTCUSDT"], frozen_config, technical_context)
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
        "technical_context": technical_context,
        "recalculated_train_screen": recalculated_screen,
        "summaries": summaries,
    }


def run_c02(*, output_root: Path, root: Path | None = None,
            analytic_output_root: Path | None = None,
            write_evidence: bool = True) -> dict:
    if CANDIDATE_RUN_STATE != "CONSUMED":
        raise CandidateIntegrityError("B5-C02 frozen run state is invalid")
    raise OutputConflictError(
        "B5-C02 is consumed; economic rerun is forbidden")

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
        raise ConfigError("unsafe B5 C02 authorization enabled")
    if (not auth["candidate_implementation_allowed"]
            or not auth["train_economic_run_allowed"]):
        raise ConfigError("B5 C02 TRAIN run is not authorized")

    b34_root = (analytic_output_root or (base / "data/track_b/b34")).resolve()
    verified = analytic.verify_analytic_dataset(output_root=b34_root, root=base)
    if (verified["analytic_dataset_id"] != config["data"]["analytic_dataset_id"]
            or verified["manifest_sha256"] !=
            config["data"]["analytic_manifest_sha256"]):
        raise CandidateIntegrityError(
            "B34 dataset identity/hash differs from frozen C02")
    b34_config, _ = analytic.load_config_and_schema(base)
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
        raise ConfigError(
            "discovery/replication execution order differs from freeze")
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
        "schema": "track-b-b5-c02-source-reference-v1",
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
        if hashlib.sha256(b2art.canonical_json_bytes(config)).hexdigest() != frozen_config_sha:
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
                config=config, fingerprint=fingerprint)
            publish(f"ledgers/{scenario}/{symbol}.csv",
                    engine_result["csv_bytes"])
            publish(f"summaries/{scenario}/{symbol}.json",
                    b2art.canonical_json_bytes(summary))
            summaries[symbol][scenario] = summary
            technical_runs[symbol][scenario] = {
                "signals": signal_result["signals"],
                "ledger": engine_result["rows"],
            }
            if hashlib.sha256(b2art.canonical_json_bytes(config)).hexdigest() != frozen_config_sha:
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
        summaries["BTCUSDT"], config, technical_context)
    screen.update({
        "candidate_fingerprint": fingerprint,
        "replication_symbol": "ETHUSDT",
        "replication_mode": "LOCKED_FROM_BTC",
    })
    publish("train_screen.json", b2art.canonical_json_bytes(screen))
    if ({item["relative_path"] for item in artifact_entries}
            != EXPECTED_ARTIFACT_PATHS or len(artifact_entries) != 17):
        raise CandidateIntegrityError(
            "published artifact set differs from exact C02 contract")

    manifest = {
        "schema": "track-b-b5-c02-candidate-manifest-v1",
        "state": "COMPLETE",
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
        "candidate_slot": "2/6",
        "basis_mean_reversion_15m_slot": "1/2",
        "train_screen_state": screen["state"],
        "artifacts": sorted(
            artifact_entries, key=lambda item: item["relative_path"]),
    }
    manifest_body = b2art.canonical_json_bytes(manifest)
    result = {
        "candidate_dir": candidate_dir,
        "candidate_fingerprint": fingerprint,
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
