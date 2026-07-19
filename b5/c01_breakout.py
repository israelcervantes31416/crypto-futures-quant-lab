"""Frozen TRAIN-only implementation of B5-C01 Donchian breakout."""

from __future__ import annotations

import copy
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

from b2data import artifacts as b2art
from b34 import analytic, backtester


CANDIDATE_ID = "B5-C01-MOM15-DONCHIAN4"
EXECUTION_ORDER = ("BTCUSDT", "ETHUSDT")
SCENARIO_ORDER = ("BASE", "ADVERSE", "STRESS")
CONFIG_RELATIVE = Path("configs/track_b/b5_c01_v1.0.json")
SCHEMA_RELATIVE = Path("schemas/track_b_b5_c01.schema.json")
EVIDENCE_RELATIVE = Path("docs/gates/b5/evidence/B5_C01_TRAIN_RESULT_2026-07-18.md")
DAY_MS = 86_400_000
SIGNAL_COLUMNS = [
    "symbol", "bar_open_ms", "decision_time_ms", "close", "channel_upper",
    "channel_lower", "raw_signal", "requested_exposure", "executed_exposure",
    "entry_count_day", "bars_held", "blocked_by_warmup",
    "blocked_by_entry_window", "blocked_by_daily_limit", "structural_exit",
    "time_stop", "forced_flat", "reason",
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
    config = _load_object(base / CONFIG_RELATIVE, "B5 C01 config")
    schema = _load_object(base / SCHEMA_RELATIVE, "B5 C01 schema")
    errors = b2art.validate_json_schema(config, schema)
    if errors:
        raise ConfigError("B5 C01 config/schema mismatch: " + "; ".join(errors))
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


def _raw_signal(close: Decimal, upper: Decimal, lower: Decimal) -> str:
    if close > upper:
        return "LONG"
    if close < lower:
        return "SHORT"
    return "NONE"


def generate_signals(rows: list[dict], *, symbol: str, config: dict) -> dict:
    """Create causal one-bar-lag targets; no P&L is calculated here."""
    if not rows:
        raise CandidateIntegrityError("TRAIN rows are empty")
    rule = config["strategy"]
    lookback = rule["lookback_complete_bars"]
    earliest = 15
    last = 19 * 60 + 45
    if (lookback != 4 or rule["execution_lag_bars"] != 1
            or rule["earliest_entry_utc"] != "00:15"
            or rule["last_entry_utc"] != "19:45"
            or rule["forced_flat_utc"] != "23:45"):
        raise ConfigError("frozen C01 timing/rules incompatible")

    pending = 0
    previous_exposure = 0
    prior_held = 0
    prior_open: int | None = None
    entries_by_day: defaultdict[int, int] = defaultdict(int)
    targets: list[int] = []
    signals: list[dict] = []

    for index, row in enumerate(rows):
        if row.get("symbol") != symbol or row.get("split_label") != "TRAIN":
            raise CandidateIntegrityError("signals may consume homogeneous TRAIN rows only")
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
            if minute < earliest or minute > last:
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
        upper: Decimal | None = None
        lower: Decimal | None = None
        raw = "NONE"
        if not warmup:
            prior = rows[index - lookback:index]
            upper = max(analytic._decimal(item["high"], "high") for item in prior)
            lower = min(analytic._decimal(item["low"], "low") for item in prior)
            raw = _raw_signal(analytic._decimal(row["close"], "close"), upper, lower)

        requested = executed
        blocked_window = False
        blocked_daily = False
        structural_exit = False
        time_stop = False
        reason = "HOLD" if executed else "FLAT_NO_SIGNAL"

        def request_entry(desired: int) -> tuple[int, str]:
            nonlocal blocked_window, blocked_daily
            minute = _minute_offset(decision)
            if minute < earliest or minute > last:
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
        elif executed != 0 and bars_held == rule["time_stop_bars"]:
            requested, time_stop, reason = 0, True, "TIME_STOP"
        elif executed == 1 and raw == "SHORT":
            structural_exit = True
            requested, reason = request_entry(-1)
            if requested == 0 and (blocked_window or blocked_daily):
                reason += "_EXIT_TO_FLAT"
        elif executed == -1 and raw == "LONG":
            structural_exit = True
            requested, reason = request_entry(1)
            if requested == 0 and (blocked_window or blocked_daily):
                reason += "_EXIT_TO_FLAT"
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
            "close": row["close"],
            "channel_upper": "" if upper is None else analytic.decimal_text(upper),
            "channel_lower": "" if lower is None else analytic.decimal_text(lower),
            "raw_signal": raw,
            "requested_exposure": requested,
            "executed_exposure": executed,
            "entry_count_day": entries_by_day[execution_day],
            "bars_held": bars_held,
            "blocked_by_warmup": _flag(warmup),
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


def _scenario_b34_config(b34_config: dict, candidate_config: dict,
                         scenario: str) -> dict:
    result = copy.deepcopy(b34_config)
    if result["costs"]["fee_taker_per_side"] != candidate_config["costs"]["fee_taker_per_side"]:
        raise CandidateIntegrityError("B34 fee differs from frozen C01 fee")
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
        "absolute_max_holding_bars": 0,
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
            earliest = 15
            latest = 19 * 60 + 45
            result["entry_window_violations"] += int(minute < earliest or minute > latest)
        executions.append(executed)
        previous_requested = requested
        previous_executed = executed

    limit = strategy["max_daily_entries_per_symbol"]
    result["daily_limit_violations"] = sum(max(0, value - limit)
                                             for value in entries_by_day.values())
    holdings = _holding_lengths(executions)
    maximum_holding = max(holdings, default=0)
    result["maximum_holding_bars"] = maximum_holding
    result["absolute_max_holding_bars"] = maximum_holding
    result["holding_limit_violations"] = sum(
        value > strategy["time_stop_bars"] for value in holdings)

    for index, exposure in enumerate(executions[:-1]):
        try:
            current_day = int(ledger[index]["bar_open_ms"]) // DAY_MS
            next_day = int(ledger[index + 1]["bar_open_ms"]) // DAY_MS
        except (KeyError, TypeError, ValueError):
            result["causal_or_integrity_failures"] += 1
            continue
        result["overnight_positions"] += int(current_day != next_day and exposure != 0)
    if executions and executions[-1] != 0:
        result["causal_or_integrity_failures"] += 1
    return result


def derive_technical_context(*, runs: dict[str, dict[str, dict]], config: dict,
                             candidate_fingerprints: dict[str, str],
                             initial_config_sha256: str,
                             final_config_sha256: str,
                             validation_consumed: bool,
                             test_consumed: bool) -> dict[str, int]:
    """Aggregate row-derived violations and cross-symbol/scenario invariants."""
    context = clean_technical_context()
    expected_runs = {(symbol, scenario) for symbol in EXECUTION_ORDER
                     for scenario in SCENARIO_ORDER}
    actual_runs = {(symbol, scenario) for symbol, scenarios in runs.items()
                   for scenario in scenarios}
    context["causal_or_integrity_failures"] += len(expected_runs ^ actual_runs)

    for symbol, scenario in sorted(expected_runs & actual_runs):
        item = runs[symbol][scenario]
        violations = derive_technical_violations(
            item.get("signals", []), item.get("ledger", []), config)
        for field in TECHNICAL_COUNT_FIELDS[:8]:
            context[field] = max(context[field], violations[field])
        context["maximum_holding_bars"] = max(
            context["maximum_holding_bars"], violations["maximum_holding_bars"])
        context["absolute_max_holding_bars"] = max(
            context["absolute_max_holding_bars"], violations["absolute_max_holding_bars"])

    for symbol in EXECUTION_ORDER:
        if symbol not in runs or "BASE" not in runs[symbol]:
            continue
        base_rows = runs[symbol]["BASE"].get("ledger", [])
        base_signature = tuple((row.get("requested_exposure"), row.get("executed_exposure"))
                               for row in base_rows)
        for scenario in SCENARIO_ORDER[1:]:
            scenario_rows = runs[symbol].get(scenario, {}).get("ledger", [])
            signature = tuple((row.get("requested_exposure"), row.get("executed_exposure"))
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
                     engine_result: dict, config: dict) -> dict:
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
    summary = {
        "candidate_id": CANDIDATE_ID,
        "scenario": scenario,
        "symbol": symbol,
        "bars": len(ledger),
        "active_days": active_days,
        "entries": entries,
        "reversals": reversals,
        "forced_flats": sum(row["forced_flat"] == "true" and int(row["previous_exposure"]) != 0 for row in ledger),
        "time_stops": sum(row["time_stop"] == "true" for row in signals),
        "structural_exits": sum(row["structural_exit"] == "true" for row in signals),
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
        "daily_limit_violations": technical["daily_limit_violations"],
        "causal_integrity_failures": technical["causal_or_integrity_failures"],
    }
    summary["deterministic_hash"] = hashlib.sha256(
        b2art.canonical_json_bytes({"summary": summary, "ledger_hash": engine["determinism_sha256"]})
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
    violations += int(
        technical_context["maximum_holding_bars"] > config["strategy"]["time_stop_bars"])
    violations += int(
        technical_context["absolute_max_holding_bars"] > config["strategy"]["absolute_max_hold_bars"])
    if violations:
        state = "TECHNICALLY_INVALID"
    elif (base["entries"] < screen["minimum_entries"]
          or base["active_days"] < screen["minimum_active_utc_days"]):
        state = "TRAIN_INSUFFICIENT_ACTIVITY"
    elif (Decimal(base["net_return"]) > Decimal(screen["base_net_return_strictly_greater_than"])
          and Decimal(adverse["net_return"]) > Decimal(screen["adverse_net_return_strictly_greater_than"])
          and Decimal(base["max_drawdown"]) < Decimal(screen["base_max_drawdown_strictly_less_than"])):
        state = "TRAIN_SCREEN_PASS"
    else:
        state = "TRAIN_SCREEN_FAIL"
    return {
        "schema": "track-b-b5-c01-train-screen-v1",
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
        "candidate_slot": "1/6",
        "momentum_15m_slot": "1/2",
    }


def _render_evidence(result: dict) -> bytes:
    screen = result["train_screen"]
    lines = [
        "# Resultado TRAIN B5-C01",
        "",
        "**Estado:** ACTIVE_CANONICAL",
        "**Canónico para:** resultado completo de la corrida real única TRAIN del candidato B5-C01",
        "**Autoridad:** acto USER 2026-07-18, config congelado y manifest local C01",
        "**Última revisión:** 2026-07-18",
        "**Sustituye:** evidencia PENDING del mismo incremento antes de la corrida",
        "**No contiene:** VALIDATION, TEST, clasificación OOS ni autorización de ejecución",
        "",
        "## Identidad y alcance",
        "",
        f"- candidato: `{CANDIDATE_ID}`; fingerprint `{result['candidate_fingerprint']}`;",
        f"- fuente: `{result['analytic_dataset_id']}`; split económico exclusivo `TRAIN`;",
        "- BTCUSDT discovery se ejecutó primero; ETHUSDT fue replicación `LOCKED_FROM_BTC`;",
        "- slot C01 consumido `1/6`; slot momentum 15m consumido `1/2`; cero retuning;",
        "- VALIDATION y TEST permanecieron sellados y no consumidos.",
        "",
        "## Resultados por escenario",
        "",
        "| Símbolo/escenario | Entradas | Días activos | Neto | Equity | MaxDD | Turnover | Fees | Slippage | Funding |",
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
        f"- holding BTC medio/máximo: {btc['average_holding_bars']}/{btc['maximum_holding_bars']} barras;",
        f"- holding ETH medio/máximo: {eth['average_holding_bars']}/{eth['maximum_holding_bars']} barras;",
        "- overnight, infracciones diarias y fallos causal/integridad: 0;",
        "- fee, slippage y funding permanecieron separados;",
        f"- candidate manifest SHA-256: `{result['candidate_manifest_sha256']}`.",
        "",
        "Un PASS solo permite proponer un acto humano posterior para VALIDATION. Un FAIL o actividad",
        "insuficiente mantiene C01 consumido y exige un candidato distinto mediante acto separado.",
        "Testnet, shadow, live, trading y dinero real continúan bloqueados.",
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
        rows = list(reader)
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise CandidateIntegrityError(f"invalid {label}: {exc}") from None
    return rows


def _valid_sha256(value: object) -> bool:
    if not isinstance(value, str) or len(value) != 64:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def verify_candidate_manifest(candidate_dir: Path, root: Path | None = None) -> dict:
    """Fail-closed verification of the complete, exact C01 candidate bundle."""
    candidate_dir = Path(candidate_dir).resolve()
    manifest_path = candidate_dir / "candidate_manifest.json"
    manifest = _candidate_json(manifest_path, "candidate manifest")
    manifest_keys = {
        "schema", "state", "candidate_id", "candidate_fingerprint",
        "candidate_config_sha256", "analytic_dataset_id",
        "analytic_manifest_sha256", "execution_order", "scenarios",
        "economic_split_consumed", "validation_consumed", "test_consumed",
        "slot_consumed", "candidate_slot", "momentum_15m_slot",
        "train_screen_state", "artifacts",
    }
    if set(manifest) != manifest_keys:
        raise CandidateIntegrityError("candidate manifest metadata/type invalid")
    listed = manifest["artifacts"]
    if not isinstance(listed, list) or not listed or len(listed) != 17:
        raise CandidateIntegrityError("candidate manifest must list exactly 17 artifacts")

    manifest_paths: list[str] = []
    targets: dict[str, Path] = {}
    for item in listed:
        if not isinstance(item, dict) or set(item) != {"relative_path", "byte_size", "sha256"}:
            raise CandidateIntegrityError("candidate artifact entry metadata/type invalid")
        relative = item["relative_path"]
        if (not isinstance(relative, str)
                or isinstance(item["byte_size"], bool)
                or not isinstance(item["byte_size"], int)
                or item["byte_size"] < 0
                or not _valid_sha256(item["sha256"])):
            raise CandidateIntegrityError("candidate artifact entry metadata/type invalid")
        try:
            target = analytic._safe_relative(candidate_dir, relative)
        except analytic.SourceIntegrityError as exc:
            raise CandidateIntegrityError(str(exc)) from None
        manifest_paths.append(relative)
        targets[relative] = target
    if len(set(manifest_paths)) != len(manifest_paths):
        raise CandidateIntegrityError("candidate manifest contains duplicate artifact paths")
    if set(manifest_paths) != EXPECTED_ARTIFACT_PATHS:
        raise CandidateIntegrityError("candidate manifest differs from the exact 17-artifact contract")
    if manifest_paths != sorted(manifest_paths):
        raise CandidateIntegrityError("candidate manifest artifact order is not canonical")

    actual_paths = {
        path.relative_to(candidate_dir).as_posix()
        for path in candidate_dir.rglob("*") if path.is_file()
    }
    expected_filesystem = EXPECTED_ARTIFACT_PATHS | {"candidate_manifest.json"}
    if actual_paths != expected_filesystem:
        raise CandidateIntegrityError("candidate filesystem differs from the exact bundle contract")
    entries_by_path = {item["relative_path"]: item for item in listed}
    for relative in sorted(EXPECTED_ARTIFACT_PATHS):
        target = targets[relative]
        item = entries_by_path[relative]
        if not target.is_file():
            raise CandidateIntegrityError(f"candidate artifact missing: {relative}")
        if (target.stat().st_size != item["byte_size"]
                or b2art.sha256_file(target) != item["sha256"]):
            raise CandidateIntegrityError(f"candidate artifact hash/size mismatch: {relative}")

    frozen_config, _ = load_config_and_schema(root)
    config_path = targets["candidate_config.snapshot.json"]
    config_snapshot = _candidate_json(config_path, "candidate config snapshot")
    canonical_config = b2art.canonical_json_bytes(frozen_config)
    if config_snapshot != frozen_config or config_path.read_bytes() != canonical_config:
        raise CandidateIntegrityError("candidate config snapshot differs from frozen config")
    config_sha = hashlib.sha256(canonical_config).hexdigest()

    source_path = targets["source_manifest_reference.json"]
    source_reference = _candidate_json(source_path, "candidate source reference")
    expected_source = {
        "schema": "track-b-b5-c01-source-reference-v1",
        "analytic_dataset_id": frozen_config["data"]["analytic_dataset_id"],
        "analytic_manifest_sha256": frozen_config["data"]["analytic_manifest_sha256"],
        "economic_split_consumed": "TRAIN",
        "train_start_ms": frozen_config["data"]["train_start_ms"],
        "train_end_ms_exclusive": frozen_config["data"]["train_end_ms_exclusive"],
        "train_bars_per_symbol": frozen_config["data"]["expected_train_bars_per_symbol"],
        "reserved_splits_structurally_verified": ["VALIDATION", "TEST"],
        "validation_consumed": False,
        "test_consumed": False,
    }
    if (source_reference != expected_source
            or source_path.read_bytes() != b2art.canonical_json_bytes(expected_source)):
        raise CandidateIntegrityError("candidate source manifest reference differs from freeze")

    fingerprint = candidate_fingerprint(
        frozen_config, expected_source["analytic_dataset_id"],
        expected_source["analytic_manifest_sha256"])
    expected_manifest_metadata = {
        "schema": "track-b-b5-c01-candidate-manifest-v1",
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
        "candidate_slot": "1/6",
        "momentum_15m_slot": "1/2",
    }
    for key, expected_value in expected_manifest_metadata.items():
        if manifest[key] != expected_value or type(manifest[key]) is not type(expected_value):
            raise CandidateIntegrityError(f"candidate manifest metadata invalid: {key}")
    if (manifest["train_screen_state"] not in frozen_config["train_screen"]["allowed_states"]
            or candidate_dir.name != fingerprint
            or candidate_dir.parent.name != CANDIDATE_ID):
        raise CandidateIntegrityError("candidate manifest fingerprint/path/state invalid")

    expected_rows = frozen_config["data"]["expected_train_bars_per_symbol"]
    interval = frozen_config["data"]["interval_ms"]
    start = frozen_config["data"]["train_start_ms"]
    signals_by_symbol: dict[str, list[dict]] = {}
    for symbol in EXECUTION_ORDER:
        rows = _candidate_csv(targets[f"signals/{symbol}.csv"],
                              f"signals {symbol}", SIGNAL_COLUMNS)
        if len(rows) != expected_rows:
            raise CandidateIntegrityError(f"signals {symbol} row count invalid")
        for index, row in enumerate(rows):
            if (row.get("symbol") != symbol
                    or row.get("bar_open_ms") != str(start + index * interval)
                    or row.get("decision_time_ms") != str(start + (index + 1) * interval)):
                raise CandidateIntegrityError(f"signals {symbol} metadata/path mismatch")
        signals_by_symbol[symbol] = rows

    runs: dict[str, dict[str, dict]] = {symbol: {} for symbol in EXECUTION_ORDER}
    summaries: dict[str, dict[str, dict]] = {symbol: {} for symbol in EXECUTION_ORDER}
    summary_keys = {
        "candidate_id", "scenario", "symbol", "bars", "active_days", "entries",
        "reversals", "forced_flats", "time_stops", "structural_exits",
        "long_bars", "short_bars", "flat_bars", "gross_return", "fees",
        "slippage", "funding", "net_return", "final_equity", "max_drawdown",
        "turnover", "average_holding_bars", "maximum_holding_bars",
        "overnight_positions", "daily_limit_violations",
        "causal_integrity_failures", "deterministic_hash",
    }
    summary_ints = {
        "bars", "active_days", "entries", "reversals", "forced_flats",
        "time_stops", "structural_exits", "long_bars", "short_bars",
        "flat_bars", "maximum_holding_bars", "overnight_positions",
        "daily_limit_violations", "causal_integrity_failures",
    }
    summary_decimals = {
        "gross_return", "fees", "slippage", "funding", "net_return",
        "final_equity", "max_drawdown", "turnover", "average_holding_bars",
    }
    for symbol in EXECUTION_ORDER:
        for scenario in SCENARIO_ORDER:
            ledger = _candidate_csv(targets[f"ledgers/{scenario}/{symbol}.csv"],
                                    f"ledger {scenario}/{symbol}", backtester.BACKTEST_COLUMNS)
            if len(ledger) != expected_rows:
                raise CandidateIntegrityError(f"ledger {scenario}/{symbol} row count invalid")
            for index, row in enumerate(ledger):
                if (row.get("symbol") != symbol or row.get("split_label") != "TRAIN"
                        or row.get("bar_open_ms") != str(start + index * interval)
                        or row.get("decision_time_ms") != str(start + (index + 1) * interval)):
                    raise CandidateIntegrityError(
                        f"ledger {scenario}/{symbol} metadata/path mismatch")
            summary = _candidate_json(
                targets[f"summaries/{scenario}/{symbol}.json"],
                f"summary {scenario}/{symbol}")
            if (set(summary) != summary_keys
                    or summary.get("candidate_id") != CANDIDATE_ID
                    or summary.get("scenario") != scenario
                    or summary.get("symbol") != symbol):
                raise CandidateIntegrityError(
                    f"summary {scenario}/{symbol} metadata/path mismatch")
            if any(isinstance(summary[key], bool) or not isinstance(summary[key], int)
                   or summary[key] < 0 for key in summary_ints):
                raise CandidateIntegrityError(f"summary {scenario}/{symbol} integer type invalid")
            if (summary["bars"] != expected_rows
                    or summary["long_bars"] + summary["short_bars"] + summary["flat_bars"] != expected_rows
                    or not _valid_sha256(summary["deterministic_hash"])):
                raise CandidateIntegrityError(f"summary {scenario}/{symbol} counts/hash invalid")
            try:
                if (any(not isinstance(summary[key], str) for key in summary_decimals)
                        or any(not Decimal(summary[key]).is_finite() for key in summary_decimals)):
                    raise ValueError
            except (TypeError, ValueError):
                raise CandidateIntegrityError(
                    f"summary {scenario}/{symbol} decimal type invalid") from None
            try:
                gross = sum((Decimal(row["gross_return"]) for row in ledger), Decimal("0"))
                fees = sum((Decimal(row["fee_cost"]) for row in ledger), Decimal("0"))
                slippage = sum((Decimal(row["slippage_cost"]) for row in ledger), Decimal("0"))
                funding = sum((Decimal(row["funding_cashflow"]) for row in ledger), Decimal("0"))
                turnover = sum((Decimal(row["turnover"]) for row in ledger), Decimal("0"))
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
                "determinism_sha256": b2art.sha256_file(
                    targets[f"ledgers/{scenario}/{symbol}.csv"]),
            }
            recalculated_summary = summarize_result(
                scenario=scenario, symbol=symbol,
                signal_result={"signals": signals_by_symbol[symbol], "entries_by_day": {}},
                engine_result={"rows": ledger, "summary": engine_summary},
                config=frozen_config)
            if summary != recalculated_summary:
                raise CandidateIntegrityError(
                    f"summary {scenario}/{symbol} differs from signals/ledger")
            summaries[symbol][scenario] = summary
            runs[symbol][scenario] = {"signals": signals_by_symbol[symbol], "ledger": ledger}

    screen_path = targets["train_screen.json"]
    saved_screen = _candidate_json(screen_path, "candidate train screen")
    screen_keys = {
        "schema", "candidate_id", "state", "discovery_symbol", "entries",
        "active_utc_days", "base_net_return", "adverse_net_return",
        "stress_net_return_diagnostic_only", "base_max_drawdown",
        "overnight_positions", "rule_violations", "stress_part_of_pass",
        "classification_is_out_of_sample", "validation_consumed",
        "test_consumed", "slot_consumed", "candidate_slot",
        "momentum_15m_slot", "candidate_fingerprint", "replication_symbol",
        "replication_mode",
    }
    if set(saved_screen) != screen_keys:
        raise CandidateIntegrityError("candidate train screen metadata/type invalid")
    expected_screen_metadata = {
        "schema": "track-b-b5-c01-train-screen-v1",
        "candidate_id": CANDIDATE_ID,
        "discovery_symbol": "BTCUSDT",
        "stress_part_of_pass": False,
        "classification_is_out_of_sample": False,
        "slot_consumed": True,
        "candidate_slot": "1/6",
        "momentum_15m_slot": "1/2",
        "candidate_fingerprint": fingerprint,
        "replication_symbol": "ETHUSDT",
        "replication_mode": "LOCKED_FROM_BTC",
    }
    if any(saved_screen.get(key) != value or type(saved_screen.get(key)) is not type(value)
           for key, value in expected_screen_metadata.items()):
        raise CandidateIntegrityError("candidate train screen identity/type invalid")
    for key in ("entries", "active_utc_days", "overnight_positions", "rule_violations"):
        if (isinstance(saved_screen.get(key), bool) or not isinstance(saved_screen.get(key), int)
                or saved_screen[key] < 0):
            raise CandidateIntegrityError("candidate train screen integer type invalid")

    technical_context = derive_technical_context(
        runs=runs, config=frozen_config,
        candidate_fingerprints={symbol: fingerprint for symbol in EXECUTION_ORDER},
        initial_config_sha256=config_sha, final_config_sha256=config_sha,
        validation_consumed=bool(manifest["validation_consumed"]
                                 or source_reference["validation_consumed"]
                                 or saved_screen["validation_consumed"]),
        test_consumed=bool(manifest["test_consumed"]
                           or source_reference["test_consumed"]
                           or saved_screen["test_consumed"]),
    )
    recalculated_screen = evaluate_train_screen(
        summaries["BTCUSDT"], frozen_config, technical_context)
    recalculated_screen.update({
        "candidate_fingerprint": fingerprint,
        "replication_symbol": "ETHUSDT",
        "replication_mode": "LOCKED_FROM_BTC",
    })
    if saved_screen != recalculated_screen or manifest["train_screen_state"] != saved_screen["state"]:
        raise CandidateIntegrityError("candidate train screen differs from row-derived recalculation")
    return {
        "state": manifest["state"],
        "manifest": manifest,
        "artifact_count": len(EXPECTED_ARTIFACT_PATHS),
        "artifact_paths": sorted(EXPECTED_ARTIFACT_PATHS),
        "technical_context": technical_context,
        "recalculated_train_screen": recalculated_screen,
        "summaries": summaries,
    }


def run_c01(*, output_root: Path, root: Path | None = None,
            analytic_output_root: Path | None = None, write_evidence: bool = True) -> dict:
    base = (root or repo_root()).resolve()
    config, _ = load_config_and_schema(base)
    if (config["authorizations"]["validation_consumption_allowed"]
            or config["authorizations"]["test_consumption_allowed"]
            or config["authorizations"]["optimization_allowed"]
            or config["authorizations"]["retuning_allowed"]):
        raise ConfigError("unsafe B5 authorization enabled")
    b34_root = (analytic_output_root or (base / "data/track_b/b34")).resolve()
    verified = analytic.verify_analytic_dataset(output_root=b34_root, root=base)
    if (verified["analytic_dataset_id"] != config["data"]["analytic_dataset_id"]
            or verified["manifest_sha256"] != config["data"]["analytic_manifest_sha256"]):
        raise CandidateIntegrityError("B34 dataset identity/hash differs from frozen C01")
    b34_config, _ = analytic.load_config_and_schema(base)
    fingerprint = candidate_fingerprint(config, verified["analytic_dataset_id"], verified["manifest_sha256"])
    output_base = Path(output_root).resolve()
    candidate_dir = output_base / "candidates" / CANDIDATE_ID / fingerprint
    if candidate_dir.exists():
        raise OutputConflictError(f"candidate output exists; overwrite forbidden: {fingerprint}")

    train_rows: dict[str, list[dict]] = {}
    expected_order = (config["candidate"]["discovery_symbol"], config["candidate"]["replication_symbol"])
    if expected_order != EXECUTION_ORDER:
        raise ConfigError("discovery/replication execution order differs from freeze")
    for symbol in EXECUTION_ORDER:
        rows = [row for row in verified["rows_by_symbol"][symbol] if row["split_label"] == "TRAIN"]
        if (len(rows) != config["data"]["expected_train_bars_per_symbol"]
                or int(rows[0]["bar_open_ms"]) != config["data"]["train_start_ms"]
                or int(rows[-1]["decision_time_ms"]) != config["data"]["train_end_ms_exclusive"]):
            raise CandidateIntegrityError(f"TRAIN boundaries/count differ for {symbol}")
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
        "schema": "track-b-b5-c01-source-reference-v1",
        "analytic_dataset_id": verified["analytic_dataset_id"],
        "analytic_manifest_sha256": verified["manifest_sha256"],
        "economic_split_consumed": "TRAIN",
        "train_start_ms": config["data"]["train_start_ms"],
        "train_end_ms_exclusive": config["data"]["train_end_ms_exclusive"],
        "train_bars_per_symbol": config["data"]["expected_train_bars_per_symbol"],
        "reserved_splits_structurally_verified": ["VALIDATION", "TEST"],
        "validation_consumed": False,
        "test_consumed": False,
    }
    publish("source_manifest_reference.json", b2art.canonical_json_bytes(source_reference))

    frozen_config_sha = hashlib.sha256(b2art.canonical_json_bytes(config)).hexdigest()
    summaries: dict[str, dict[str, dict]] = {}
    technical_runs: dict[str, dict[str, dict]] = {}
    for symbol in EXECUTION_ORDER:
        signal_result = generate_signals(train_rows[symbol], symbol=symbol, config=config)
        publish(f"signals/{symbol}.csv", signal_result["csv_bytes"])
        summaries[symbol] = {}
        technical_runs[symbol] = {}
        for scenario in SCENARIO_ORDER:
            engine_config = _scenario_b34_config(b34_config, config, scenario)
            engine_result = backtester.run_backtest(
                train_rows[symbol], signal_result["targets"], symbol=symbol, config=engine_config)
            summary = summarize_result(
                scenario=scenario, symbol=symbol, signal_result=signal_result,
                engine_result=engine_result, config=config)
            publish(f"ledgers/{scenario}/{symbol}.csv", engine_result["csv_bytes"])
            publish(f"summaries/{scenario}/{symbol}.json", b2art.canonical_json_bytes(summary))
            summaries[symbol][scenario] = summary
            technical_runs[symbol][scenario] = {
                "signals": signal_result["signals"],
                "ledger": engine_result["rows"],
            }
        if hashlib.sha256(b2art.canonical_json_bytes(config)).hexdigest() != frozen_config_sha:
            raise CandidateIntegrityError("candidate config mutated between symbols/scenarios")

    technical_context = derive_technical_context(
        runs=technical_runs, config=config,
        candidate_fingerprints={symbol: fingerprint for symbol in EXECUTION_ORDER},
        initial_config_sha256=frozen_config_sha,
        final_config_sha256=hashlib.sha256(b2art.canonical_json_bytes(config)).hexdigest(),
        validation_consumed=False, test_consumed=False)
    screen = evaluate_train_screen(summaries["BTCUSDT"], config, technical_context)
    screen["candidate_fingerprint"] = fingerprint
    screen["replication_symbol"] = "ETHUSDT"
    screen["replication_mode"] = "LOCKED_FROM_BTC"
    publish("train_screen.json", b2art.canonical_json_bytes(screen))
    manifest = {
        "schema": "track-b-b5-c01-candidate-manifest-v1",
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
        "candidate_slot": "1/6",
        "momentum_15m_slot": "1/2",
        "train_screen_state": screen["state"],
        "artifacts": sorted(artifact_entries, key=lambda item: item["relative_path"]),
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
    if write_evidence:
        b2art.atomic_write_bytes(base / EVIDENCE_RELATIVE, _render_evidence(result))
    b2art.atomic_create_bytes(candidate_dir / "candidate_manifest.json", manifest_body)
    verify_candidate_manifest(candidate_dir, base)
    return result
