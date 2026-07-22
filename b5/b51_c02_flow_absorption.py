"""Frozen TRAIN-only B5.1-C02 flow/price absorption candidate.

The candidate reuses the C06 aggTrades aggregation, causal flow/volume z-scores,
coverage policy, light manifest verification and the canonical B34 backtester.
Its distinct signal layer requires contemporaneous divergence: extreme taker
flow and abnormal volume without a same-direction mark-price response. C02 is
campaign slot 2/3 and may run once on TRAIN (BTC discovery, then ETH locked).
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from b2data import artifacts as b2art
from b34 import analytic, backtester
from b34 import extension_180d as b34ext
from b5 import b51_c01_flow_exhaustion as c01
from b5 import c06_microstructure_flow as c06

B5Error = c06.B5Error
ConfigError = c06.ConfigError
CandidateIntegrityError = c06.CandidateIntegrityError
OutputConflictError = c06.OutputConflictError
compute_features = c06.compute_features
load_aggtrades_15m = c06.load_aggtrades_15m
verify_aggtrades_manifest_light = c06.verify_aggtrades_manifest_light
candidate_fingerprint = c06.candidate_fingerprint
_scenario_b34_config = c06._scenario_b34_config
_holding_lengths = c06._holding_lengths
_f = c06._f
_flag = c06._flag
clean_technical_context = c01.clean_technical_context
derive_technical_violations = c01.derive_technical_violations
derive_technical_context = c01.derive_technical_context

CANDIDATE_ID = "B51-C02-FLOW-ABSORPTION"
CAMPAIGN_ID = "B5.1-RAPID-2026-01"
CANDIDATE_RUN_STATE = "AUTHORIZED_ONCE"
EXECUTION_ORDER = ("BTCUSDT", "ETHUSDT")
SCENARIO_ORDER = ("BASE", "ADVERSE", "STRESS")
CONFIG_RELATIVE = Path("configs/track_b/b5_1_c02_v1.0.json")
SCHEMA_RELATIVE = Path("schemas/track_b_b5_1_c02.schema.json")
JOINT_FREEZE_RELATIVE = Path("configs/track_b/b5_1_remaining_candidates_v1.0.json")
JOINT_FREEZE_SCHEMA_RELATIVE = Path("schemas/track_b_b5_1_remaining_candidates.schema.json")
EVIDENCE_RELATIVE = Path("docs/gates/b5/evidence/B5_1_C02_TRAIN_RESULT_2026-07-22.md")
DAY_MS = 86_400_000
SIGNAL_COLUMNS = [
    "symbol", "bar_open_ms", "decision_time_ms", "utc_day", "minute_of_day",
    "features_valid", "flow_ratio", "flow_z", "volume_z", "ret1", "close_location",
    "coverage_clean", "entry_coverage_ok", "cooldown_elapsed", "daily_entry_available",
    "raw_signal", "requested_exposure", "executed_exposure", "bars_held", "entry_count_day",
    "blocked_by_coverage", "blocked_by_daily_limit", "blocked_by_cooldown",
    "time_stop", "data_quality_exit", "forced_flat", "reason",
]
COVERAGE_COLUMNS = [
    "symbol", "bar_open_ms", "utc_day", "agg_base_30m", "kline_base_30m",
    "agg_quote_30m", "kline_quote_30m", "base_gap_30m", "quote_gap_30m",
    "coverage_clean",
]
EXPECTED_ARTIFACT_PATHS = frozenset({
    "candidate_config.snapshot.json",
    "source_manifest_reference.json",
    "train_screen.json",
    *(f"signals/{symbol}.csv" for symbol in EXECUTION_ORDER),
    *(f"coverage/{symbol}.json" for symbol in EXECUTION_ORDER),
    *(f"ledgers/{scenario}/{symbol}.csv"
      for scenario in SCENARIO_ORDER for symbol in EXECUTION_ORDER),
    *(f"summaries/{scenario}/{symbol}.json"
      for scenario in SCENARIO_ORDER for symbol in EXECUTION_ORDER),
})
TECHNICAL_COUNT_FIELDS = c01.TECHNICAL_COUNT_FIELDS
_PER_RUN_FIELDS = c01._PER_RUN_FIELDS


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _canonical_sha256(obj: object) -> str:
    return hashlib.sha256(b2art.canonical_json_bytes(obj)).hexdigest()


def load_config_and_schema(root: Path | None = None) -> tuple[dict, dict]:
    base = (root or repo_root()).resolve()
    config = c06._load_object(base / CONFIG_RELATIVE, "B5.1 C02 config")
    schema = c06._load_object(base / SCHEMA_RELATIVE, "B5.1 C02 schema")
    errors = b2art.validate_json_schema(config, schema)
    if errors:
        raise ConfigError("B5.1 C02 config/schema mismatch: " + "; ".join(errors))
    freeze = c06._load_object(base / JOINT_FREEZE_RELATIVE, "B5.1 C02/C03 joint freeze")
    freeze_schema = c06._load_object(
        base / JOINT_FREEZE_SCHEMA_RELATIVE, "B5.1 C02/C03 joint freeze schema")
    freeze_errors = b2art.validate_json_schema(freeze, freeze_schema)
    if freeze_errors:
        raise ConfigError("B5.1 joint freeze/schema mismatch: " + "; ".join(freeze_errors))
    expected_hash = config["joint_freeze"]["canonical_sha256"]
    if _canonical_sha256(freeze) != expected_hash:
        raise ConfigError("B5.1 C02/C03 joint freeze SHA-256 differs from C02 pin")
    _frozen_rule(config, freeze)
    return config, schema


def _frozen_rule(config: dict, freeze: dict) -> None:
    candidate = config["candidate"]
    campaign = config["campaign"]
    features = config["features"]
    entry = config["entry"]
    coverage = config["coverage_policy"]
    strategy = config["strategy"]
    frozen_c02, frozen_c03 = freeze["candidates"]
    checks = (
        campaign["campaign_id"] == CAMPAIGN_ID,
        campaign["campaign_slot"] == 2,
        campaign["campaign_slots_total"] == 3,
        campaign["independent_train_evidence"] is False,
        candidate["candidate_id"] == CANDIDATE_ID,
        candidate["candidate_slot"] == 2,
        candidate["family"] == "MICROSTRUCTURE_FLOW_ABSORPTION",
        candidate["family_slot"] == 1,
        candidate["family_slots_total"] == 1,
        candidate["economic_runs_authorized"] == 1,
        frozen_c02["candidate_id"] == CANDIDATE_ID,
        frozen_c02["implementation_authorized"] is True,
        frozen_c02["single_train_run_authorized"] is True,
        frozen_c03["candidate_id"] == "B51-C03-OPENING-RANGE-FLOW",
        frozen_c03["implementation_authorized"] is False,
        frozen_c03["single_train_run_authorized"] is False,
        features["flow_z_window_bars"] == 96,
        features["volume_z_window_bars"] == 96,
        features["rolling_excludes_current_bar"] is True,
        features["flow_volume_reused_from"] == c06.CANDIDATE_ID,
        features["ret4_allowed"] is False,
        entry["flow_z_long_max_inclusive"] == "-2.0",
        entry["flow_z_short_min_inclusive"] == "2.0",
        entry["volume_z_min_inclusive"] == "1.0",
        entry["ret1_long_min_inclusive"] == "0",
        entry["ret1_short_max_inclusive"] == "0",
        entry["close_location_long_min_inclusive"] == "0",
        entry["close_location_short_max_inclusive"] == "0",
        coverage["reused_from"] == c06.CANDIDATE_ID,
        coverage["base_gap_max"] == "0.005",
        coverage["quote_gap_max"] == "0.005",
        coverage["window_bars"] == 2,
        coverage["recovery_consecutive_clean_bars"] == 2,
        strategy["execution_lag_bars"] == 1,
        strategy["max_hold_bars"] == 4,
        strategy["cooldown_bars"] == 16,
        strategy["first_eligible_bar_after_close"] == 17,
        strategy["max_daily_entries_per_symbol"] == 1,
        strategy["daily_limit_consumed_on_executed_entry"] is True,
        strategy["same_bar_execution_allowed"] is False,
        strategy["overnight_allowed"] is False,
        strategy["reentry_while_open_allowed"] is False,
        strategy["reversal_allowed"] is False,
    )
    if not all(checks):
        raise ConfigError("frozen B5.1-C02 joint/config rules incompatible")


def _core_feature_config(config: dict) -> dict:
    """Adapt only the unused C06 return slot; C02 never reads or records ret4."""
    return {
        **config,
        "features": {**config["features"], "return_lookback_bars": 4},
    }


def build_symbol(*, symbol: str, b34_rows: list[dict], agg: dict, config: dict) -> dict:
    data = config["data"]
    start = data["train_start_ms"]
    interval = data["interval_ms"]
    bars_per_day = data["bars_per_utc_day"]
    n = data["expected_train_bars_per_symbol"]
    if len(b34_rows) != n:
        raise CandidateIntegrityError("TRAIN bar count differs from freeze")
    kline_base = np.empty(n, dtype=np.float64)
    kline_quote = np.empty(n, dtype=np.float64)
    mark_high = np.empty(n, dtype=np.float64)
    mark_low = np.empty(n, dtype=np.float64)
    mark_close = np.empty(n, dtype=np.float64)
    for index, row in enumerate(b34_rows):
        opened = int(row["bar_open_ms"])
        if (row.get("symbol") != symbol or row.get("split_label") != "TRAIN"
                or opened != start + index * interval
                or int(row["decision_time_ms"]) != opened + interval
                or opened != int(agg["opens"][index])):
            raise CandidateIntegrityError("B34/aggTrades TRAIN alignment mismatch")
        values = tuple(float(row[key]) for key in
                       ("volume", "quote_volume", "mark_high", "mark_low", "mark_close"))
        kb, kq, high, low, close = values
        if (not all(math.isfinite(value) for value in values)
                or kb < 0 or kq < 0 or high <= 0 or low <= 0 or close <= 0 or high < low):
            raise CandidateIntegrityError("B34 mark/volume fields invalid")
        kline_base[index] = kb
        kline_quote[index] = kq
        mark_high[index] = high
        mark_low[index] = low
        mark_close[index] = close
    # The shared function is the literal C06 implementation for flow/volume and coverage.
    core = compute_features(agg, kline_base, kline_quote, _core_feature_config(config))
    epsilon = float(config["features"]["epsilon"])
    ret1 = np.full(n, np.nan, dtype=np.float64)
    ret1[1:] = mark_close[1:] / mark_close[:-1] - 1.0
    close_location = ((2.0 * mark_close - mark_high - mark_low)
                      / np.maximum(mark_high - mark_low, epsilon))
    if not np.all(np.isfinite(close_location)):
        raise CandidateIntegrityError("close_location is not finite")

    flow_long_max = float(config["entry"]["flow_z_long_max_inclusive"])
    flow_short_min = float(config["entry"]["flow_z_short_min_inclusive"])
    volume_min = float(config["entry"]["volume_z_min_inclusive"])
    max_hold = int(config["strategy"]["max_hold_bars"])
    cooldown_bars = int(config["strategy"]["cooldown_bars"])
    max_daily = int(config["strategy"]["max_daily_entries_per_symbol"])

    signals: list[dict] = []
    targets: list[int] = []
    coverage_rows: list[dict] = []
    entries_by_day: defaultdict[int, int] = defaultdict(int)
    pending = 0
    previous_exposure = 0
    prior_held = 0
    last_flat_bar: int | None = None

    for index, row in enumerate(b34_rows):
        opened = int(row["bar_open_ms"])
        decision = opened + interval
        day = (opened - start) // interval // bars_per_day
        minute_of_day = (opened % DAY_MS) // 60_000
        forced_flat = backtester.is_forced_flat_bar(opened)
        executed = 0 if forced_flat else pending
        if previous_exposure != 0 and executed not in {0, previous_exposure}:
            raise CandidateIntegrityError("direct flip/reversal is forbidden")
        if executed == 0:
            bars_held = 0
        elif executed == previous_exposure:
            bars_held = prior_held + 1
        else:
            bars_held = 1
        if bars_held > max_hold:
            raise CandidateIntegrityError("maximum holding exceeded")
        if previous_exposure != 0 and executed == 0:
            last_flat_bar = index
        if previous_exposure == 0 and executed != 0:
            entries_by_day[day] += 1
            if entries_by_day[day] > max_daily:
                raise CandidateIntegrityError("daily executed-entry limit was violated")

        valid = bool(core["valid"][index] and math.isfinite(ret1[index]))
        clean = bool(core["clean"][index])
        entry_ok = bool(core["entry_ok"][index])
        flow_z = core["flow_z"][index]
        volume_z = core["volume_z"][index]
        raw = "NONE"
        if valid:
            if (flow_z <= flow_long_max and volume_z >= volume_min
                    and ret1[index] >= 0.0 and close_location[index] >= 0.0):
                raw = "LONG"
            elif (flow_z >= flow_short_min and volume_z >= volume_min
                  and ret1[index] <= 0.0 and close_location[index] <= 0.0):
                raw = "SHORT"
        cooldown_elapsed = last_flat_bar is None or (index - last_flat_bar) > cooldown_bars
        daily_available = entries_by_day[day] < max_daily

        requested = executed
        time_stop = data_quality_exit = blocked_coverage = False
        blocked_daily = blocked_cooldown = False
        reason = "HOLD" if executed else "FLAT_NO_SIGNAL"
        if forced_flat:
            requested, reason = 0, "FORCED_FLAT"
        elif executed != 0 and not clean:
            requested, data_quality_exit, reason = 0, True, "DATA_QUALITY_EXIT"
        elif executed != 0 and bars_held >= max_hold:
            requested, time_stop, reason = 0, True, "TIME_STOP"
        elif executed != 0:
            requested, reason = executed, "POSITION_HELD"
        elif raw in {"LONG", "SHORT"}:
            if not entry_ok:
                requested, blocked_coverage, reason = 0, True, "COVERAGE_BLOCKED"
            elif not daily_available:
                requested, blocked_daily, reason = 0, True, "DAILY_LIMIT_BLOCKED"
            elif not cooldown_elapsed:
                requested, blocked_cooldown, reason = 0, True, "COOLDOWN_BLOCKED"
            else:
                requested = 1 if raw == "LONG" else -1
                reason = "ENTRY_REQUESTED"
        if requested not in {-1, 0, 1}:
            raise CandidateIntegrityError("invalid requested exposure")
        targets.append(requested)
        signals.append({
            "symbol": symbol,
            "bar_open_ms": opened,
            "decision_time_ms": decision,
            "utc_day": int(day),
            "minute_of_day": int(minute_of_day),
            "features_valid": _flag(valid),
            "flow_ratio": _f(core["flow_ratio"][index]),
            "flow_z": _f(flow_z) if valid else "",
            "volume_z": _f(volume_z) if valid else "",
            "ret1": _f(ret1[index]) if valid else "",
            "close_location": _f(close_location[index]),
            "coverage_clean": _flag(clean),
            "entry_coverage_ok": _flag(entry_ok),
            "cooldown_elapsed": _flag(cooldown_elapsed),
            "daily_entry_available": _flag(daily_available),
            "raw_signal": raw,
            "requested_exposure": requested,
            "executed_exposure": executed,
            "bars_held": bars_held,
            "entry_count_day": int(entries_by_day[day]),
            "blocked_by_coverage": _flag(blocked_coverage),
            "blocked_by_daily_limit": _flag(blocked_daily),
            "blocked_by_cooldown": _flag(blocked_cooldown),
            "time_stop": _flag(time_stop),
            "data_quality_exit": _flag(data_quality_exit),
            "forced_flat": _flag(forced_flat),
            "reason": reason,
        })
        aggregate_base = core["agg_base_30"][index]
        coverage_rows.append({
            "symbol": symbol,
            "bar_open_ms": opened,
            "utc_day": int(day),
            "agg_base_30m": _f(aggregate_base) if not math.isnan(aggregate_base) else "",
            "kline_base_30m": _f(core["kln_base_30"][index])
                if not math.isnan(core["kln_base_30"][index]) else "",
            "agg_quote_30m": _f(core["agg_quote_30"][index])
                if not math.isnan(core["agg_quote_30"][index]) else "",
            "kline_quote_30m": _f(core["kln_quote_30"][index])
                if not math.isnan(core["kln_quote_30"][index]) else "",
            "base_gap_30m": _f(core["base_gap"][index])
                if not math.isnan(core["base_gap"][index]) else "",
            "quote_gap_30m": _f(core["quote_gap"][index])
                if not math.isnan(core["quote_gap"][index]) else "",
            "coverage_clean": _flag(clean),
        })
        previous_exposure = executed
        prior_held = bars_held
        pending = 0 if forced_flat else requested

    clean_count = int(np.sum(core["clean"]))
    coverage_summary = {
        "clean_bars": clean_count,
        "blocked_bars": int(n - clean_count),
        "entries_blocked_by_coverage": sum(
            row["blocked_by_coverage"] == "true" for row in signals),
        "entries_blocked_by_daily_limit": sum(
            row["blocked_by_daily_limit"] == "true" for row in signals),
        "entries_blocked_by_cooldown": sum(
            row["blocked_by_cooldown"] == "true" for row in signals),
        "data_quality_exits": sum(row["data_quality_exit"] == "true" for row in signals),
        "base_gap_max_observed": _f(float(np.nanmax(core["base_gap"]))),
        "quote_gap_max_observed": _f(float(np.nanmax(core["quote_gap"]))),
    }
    return {
        "signals": signals,
        "targets": targets,
        "coverage_rows": coverage_rows,
        "coverage_summary": coverage_summary,
        "signals_csv_bytes": analytic.csv_bytes(signals, SIGNAL_COLUMNS),
        "coverage_json_bytes": b2art.canonical_json_bytes({
            "schema": "track-b-b5-1-c02-coverage-v1",
            "symbol": symbol,
            "policy": {
                "base_gap_max": config["coverage_policy"]["base_gap_max"],
                "quote_gap_max": config["coverage_policy"]["quote_gap_max"],
                "window_minutes": config["coverage_policy"]["window_minutes"],
                "recovery_consecutive_clean_bars":
                    config["coverage_policy"]["recovery_consecutive_clean_bars"],
            },
            "summary": coverage_summary,
            "bars": coverage_rows,
        }),
    }


def summarize_result(*, scenario: str, symbol: str, build: dict, engine_result: dict,
                     config: dict, fingerprint: str, execution_commit_sha: str) -> dict:
    from decimal import Decimal
    ledger = engine_result["rows"]
    technical = derive_technical_violations(build, ledger, config)
    exposures = [int(row["executed_exposure"]) for row in ledger]
    entry_exposures = [
        exposure for previous, exposure in zip([0] + exposures[:-1], exposures)
        if exposure != 0 and previous == 0
    ]
    holdings = _holding_lengths(exposures)
    active_days = len({
        int(row["bar_open_ms"]) // DAY_MS for row in ledger
        if int(row["executed_exposure"]) != 0
    })
    counts = Counter(exposures)
    engine = engine_result["summary"]
    violations = sum(technical[field] for field in TECHNICAL_COUNT_FIELDS[:_PER_RUN_FIELDS])
    coverage = build["coverage_summary"]
    raw_long = sum(row["raw_signal"] == "LONG" for row in build["signals"])
    raw_short = sum(row["raw_signal"] == "SHORT" for row in build["signals"])
    exposure_bars = counts[1] + counts[-1]
    summary = {
        "candidate_id": CANDIDATE_ID,
        "campaign_id": CAMPAIGN_ID,
        "candidate_fingerprint": fingerprint,
        "execution_commit_sha": execution_commit_sha,
        "scenario": scenario,
        "symbol": symbol,
        "bars": len(ledger),
        "active_days": active_days,
        "raw_signals": raw_long + raw_short,
        "raw_long_signals": raw_long,
        "raw_short_signals": raw_short,
        "entries": len(entry_exposures),
        "long_entries": entry_exposures.count(1),
        "short_entries": entry_exposures.count(-1),
        "long_bars": counts[1],
        "short_bars": counts[-1],
        "flat_bars": counts[0],
        "exposure_bars": exposure_bars,
        "exposure_fraction": analytic.decimal_text(
            Decimal(exposure_bars) / Decimal(len(ledger))) if ledger else "0",
        "entries_blocked_by_coverage": coverage["entries_blocked_by_coverage"],
        "entries_blocked_by_daily_limit": coverage["entries_blocked_by_daily_limit"],
        "entries_blocked_by_cooldown": coverage["entries_blocked_by_cooldown"],
        "data_quality_exits": coverage["data_quality_exits"],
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
    summary["deterministic_hash"] = hashlib.sha256(b2art.canonical_json_bytes({
        "summary": summary,
        "ledger_hash": engine["determinism_sha256"],
    })).hexdigest()
    return summary


def evaluate_train_screen(summaries: dict, config: dict, technical: dict,
                          execution_commit_sha: str) -> dict:
    from decimal import Decimal
    base = summaries["BASE"]
    adverse = summaries["ADVERSE"]
    stress = summaries["STRESS"]
    screen = config["train_screen"]
    if (set(technical) != set(clean_technical_context())
            or any(isinstance(value, bool) or not isinstance(value, int) or value < 0
                   for value in technical.values())):
        raise CandidateIntegrityError("technical context incomplete or invalid")
    violations = sum(technical[field] for field in TECHNICAL_COUNT_FIELDS)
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
        "schema": "track-b-b5-1-c02-train-screen-v1",
        "candidate_id": CANDIDATE_ID,
        "campaign_id": CAMPAIGN_ID,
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
        "overnight_positions": technical["overnight_positions"],
        "rule_violations": violations,
        "stress_part_of_pass": False,
        "classification_is_out_of_sample": False,
        "independent_train_evidence": False,
        "validation_consumed": bool(technical["validation_consumed"]),
        "test_consumed": bool(technical["test_consumed"]),
        "slot_consumed": True,
        "candidate_slot": "2/3",
        "family_slot": "1/1",
    }


def _execution_commit(root: Path) -> str:
    try:
        head = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        dirty = subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=root, text=True).strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ConfigError(f"cannot establish C02 execution commit: {exc}") from None
    if len(head) != 40 or dirty:
        raise ConfigError("B5.1-C02 execution requires a clean exact Git commit")
    return head


def _source_reference(config: dict) -> dict:
    data = config["data"]
    return {
        "schema": "track-b-b5-1-c02-source-reference-v1",
        "joint_freeze_sha256": config["joint_freeze"]["canonical_sha256"],
        "analytic_dataset_id": data["analytic_dataset_id"],
        "analytic_manifest_sha256": data["analytic_manifest_sha256"],
        "aggtrades_dataset_id": data["aggtrades_dataset_id"],
        "aggtrades_manifest_sha256": data["aggtrades_manifest_sha256"],
        "economic_split_consumed": "TRAIN",
        "train_start_ms": data["train_start_ms"],
        "train_end_ms_exclusive": data["train_end_ms_exclusive"],
        "train_bars_per_symbol": data["expected_train_bars_per_symbol"],
        "reserved_splits_structurally_verified": ["VALIDATION", "TEST"],
        "reserved_bar_counts_per_symbol": {"VALIDATION": 576, "TEST": 576},
        "validation_consumed": False,
        "test_consumed": False,
    }


def _ensure_output_absent(candidate_dir: Path) -> None:
    if candidate_dir.exists():
        raise OutputConflictError(
            f"candidate output exists; overwrite forbidden: {candidate_dir.name}")


def run_c02(*, output_root: Path, aggtrades_root: Path, root: Path | None = None,
            b34_output_root: Path | None = None, write_evidence: bool = True) -> dict:
    if CANDIDATE_RUN_STATE == "CONSUMED":
        raise CandidateIntegrityError("B5.1-C02 is consumed and cannot be rerun")
    if CANDIDATE_RUN_STATE != "AUTHORIZED_ONCE":
        raise CandidateIntegrityError("B5.1-C02 frozen run state is invalid")
    base = (root or repo_root()).resolve()
    config, _ = load_config_and_schema(base)
    authorizations = config["authorizations"]
    unsafe = (
        "validation_consumption_allowed", "test_consumption_allowed",
        "strategy_search_allowed", "optimization_allowed", "retuning_allowed",
        "testnet_allowed", "shadow_allowed", "live_allowed", "trading_allowed",
        "real_money_allowed", "b51_c03_implementation_allowed",
        "b51_c03_train_run_allowed",
    )
    if any(authorizations[key] for key in unsafe):
        raise ConfigError("unsafe B5.1-C02/C03 authorization enabled")
    if (not authorizations["candidate_implementation_allowed"]
            or not authorizations["train_economic_run_allowed"]
            or config["candidate"]["economic_runs_authorized"] != 1):
        raise ConfigError("B5.1-C02 single TRAIN run is not authorized")
    execution_commit = _execution_commit(base)
    b34_root = (Path(b34_output_root) if b34_output_root
                else base / "data/track_b/b34").resolve()
    verified = b34ext.verify(output_root=b34_root, root=base)
    if (verified["analytic_dataset_id"] != config["data"]["analytic_dataset_id"]
            or verified["manifest_sha256"] != config["data"]["analytic_manifest_sha256"]):
        raise CandidateIntegrityError("B34 dataset identity/hash differs from frozen B5.1-C02")
    b34_config, _ = b34ext.load_config_and_schema(base)
    agg_dir = verify_aggtrades_manifest_light(config, Path(aggtrades_root).resolve())
    fingerprint = candidate_fingerprint(config)
    config_sha = _canonical_sha256(config)
    candidate_dir = Path(output_root).resolve() / "candidates" / CANDIDATE_ID / fingerprint
    _ensure_output_absent(candidate_dir)
    if ((config["candidate"]["discovery_symbol"], config["candidate"]["replication_symbol"])
            != EXECUTION_ORDER):
        raise ConfigError("discovery/replication order differs from freeze")

    train_rows: dict[str, list[dict]] = {}
    for symbol in EXECUTION_ORDER:
        rows = [row for row in verified["rows_by_symbol"][symbol]
                if row["split_label"] == "TRAIN"]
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
    publish("source_manifest_reference.json", b2art.canonical_json_bytes(
        _source_reference(config)))
    builds: dict[str, dict] = {}
    summaries: dict[str, dict] = {symbol: {} for symbol in EXECUTION_ORDER}
    runs: dict[str, dict] = {symbol: {} for symbol in EXECUTION_ORDER}
    for symbol in EXECUTION_ORDER:
        if _canonical_sha256(config) != config_sha:
            raise CandidateIntegrityError("candidate config mutated before symbol execution")
        agg = load_aggtrades_15m(symbol, agg_dir, config)
        build = build_symbol(
            symbol=symbol, b34_rows=train_rows[symbol], agg=agg, config=config)
        builds[symbol] = build
        publish(f"signals/{symbol}.csv", build["signals_csv_bytes"])
        publish(f"coverage/{symbol}.json", build["coverage_json_bytes"])
        for scenario in SCENARIO_ORDER:
            engine = backtester.run_backtest(
                train_rows[symbol], build["targets"], symbol=symbol,
                config=_scenario_b34_config(b34_config, config, scenario))
            summary = summarize_result(
                scenario=scenario, symbol=symbol, build=build, engine_result=engine,
                config=config, fingerprint=fingerprint,
                execution_commit_sha=execution_commit)
            publish(f"ledgers/{scenario}/{symbol}.csv", engine["csv_bytes"])
            publish(f"summaries/{scenario}/{symbol}.json",
                    b2art.canonical_json_bytes(summary))
            summaries[symbol][scenario] = summary
            runs[symbol][scenario] = {"ledger": engine["rows"]}

    technical = derive_technical_context(
        builds=builds, runs=runs, config=config, fingerprint=fingerprint,
        initial_sha=config_sha, final_sha=_canonical_sha256(config))
    screen = evaluate_train_screen(
        summaries["BTCUSDT"], config, technical, execution_commit)
    screen.update({
        "candidate_fingerprint": fingerprint,
        "replication_symbol": "ETHUSDT",
        "replication_mode": "LOCKED_PARAMETERS_FROM_BTC",
        "joint_freeze_sha256": config["joint_freeze"]["canonical_sha256"],
    })
    publish("train_screen.json", b2art.canonical_json_bytes(screen))
    if ({entry["relative_path"] for entry in artifact_entries} != EXPECTED_ARTIFACT_PATHS
            or len(artifact_entries) != config["output"]["artifact_count_excluding_manifest"]):
        raise CandidateIntegrityError("published artifact set differs from B5.1-C02 contract")

    manifest = {
        "schema": "track-b-b5-1-c02-candidate-manifest-v1",
        "state": "COMPLETE",
        "execution_commit_sha": execution_commit,
        "candidate_id": CANDIDATE_ID,
        "campaign_id": CAMPAIGN_ID,
        "candidate_fingerprint": fingerprint,
        "candidate_config_sha256": config_sha,
        "joint_freeze_sha256": config["joint_freeze"]["canonical_sha256"],
        "analytic_dataset_id": verified["analytic_dataset_id"],
        "analytic_manifest_sha256": verified["manifest_sha256"],
        "aggtrades_dataset_id": config["data"]["aggtrades_dataset_id"],
        "aggtrades_manifest_sha256": config["data"]["aggtrades_manifest_sha256"],
        "execution_order": list(EXECUTION_ORDER),
        "scenarios": list(SCENARIO_ORDER),
        "economic_split_consumed": "TRAIN",
        "validation_consumed": False,
        "test_consumed": False,
        "slot_consumed": True,
        "candidate_slot": "2/3",
        "family_slot": "1/1",
        "independent_train_evidence": False,
        "train_screen_state": screen["state"],
        "artifacts": sorted(artifact_entries, key=lambda item: item["relative_path"]),
    }
    manifest_body = b2art.canonical_json_bytes(manifest)
    b2art.atomic_create_bytes(candidate_dir / "candidate_manifest.json", manifest_body)
    result = {
        "candidate_dir": candidate_dir,
        "candidate_fingerprint": fingerprint,
        "execution_commit_sha": execution_commit,
        "candidate_manifest_sha256": hashlib.sha256(manifest_body).hexdigest(),
        "train_screen": screen,
        "summaries": summaries,
        "technical_context": technical,
        "coverage": {
            symbol: builds[symbol]["coverage_summary"] for symbol in EXECUTION_ORDER
        },
    }
    if write_evidence:
        b2art.atomic_write_bytes(base / EVIDENCE_RELATIVE, _render_evidence(result, config))
    return result


def _render_evidence(result: dict, config: dict) -> bytes:
    screen = result["train_screen"]
    lines = [
        "# Resultado TRAIN B5.1-C02",
        "",
        "**Estado:** ACTIVE_CANONICAL",
        "**Canónico para:** resultado completo de la corrida real única TRAIN de B5.1-C02 (slot 2/3)",
        "**Autoridad:** acto USER 2026-07-22, freeze conjunto y manifests locales B34/aggTrades",
        "**Última revisión:** 2026-07-22",
        "**Sustituye:** evidencia PENDING del mismo incremento",
        "**No contiene:** VALIDATION, TEST, clasificación OOS ni autorización posterior",
        "",
        "## Identidad y alcance",
        "",
        f"- candidato `{CANDIDATE_ID}`; campaña `{CAMPAIGN_ID}`; fingerprint `{result['candidate_fingerprint']}`;",
        f"- execution commit `{result['execution_commit_sha']}`; freeze conjunto SHA-256 "
        f"`{config['joint_freeze']['canonical_sha256']}`;",
        f"- fuentes B34 `{config['data']['analytic_dataset_id']}` y aggTrades "
        f"`{config['data']['aggtrades_dataset_id']}`; solo TRAIN 168 días;",
        "- absorción LONG: flow_z<=-2, volume_z>=1, ret1>=0, close_location>=0; "
        "SHORT simétrico con flow_z>=2, ret1<=0 y close_location<=0;",
        "- holding máximo 4; cooldown 16 y primera elegible +17; máximo una entrada ejecutada/día;",
        "- BTC discovery decide; ETH `LOCKED_PARAMETERS_FROM_BTC`; B5.1 no aporta evidencia TRAIN independiente;",
        "- consumo B5.1 2/3; C03 permanece congelado, no implementado y no ejecutado; OOS sellado.",
        "",
        "## Resultados por símbolo y escenario",
        "",
        "| Símbolo/escenario | Señales L/S | Entradas L/S | Días | Exposición | Hold med/max | Turnover | Bruto | Fees | Slippage | Funding | Neto | Equity | MaxDD |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for symbol in EXECUTION_ORDER:
        for scenario in SCENARIO_ORDER:
            item = result["summaries"][symbol][scenario]
            lines.append(
                f"| {symbol}/{scenario} | {item['raw_long_signals']}/{item['raw_short_signals']} | "
                f"{item['long_entries']}/{item['short_entries']} | {item['active_days']} | "
                f"{item['exposure_bars']} ({item['exposure_fraction']}) | "
                f"{item['average_holding_bars']}/{item['maximum_holding_bars']} | "
                f"{item['turnover']} | {item['gross_return']} | {item['fees']} | "
                f"{item['slippage']} | {item['funding']} | {item['net_return']} | "
                f"{item['final_equity']} | {item['max_drawdown']} |")
    lines += ["", "## Pantalla, bloqueos y controles", ""]
    for symbol in EXECUTION_ORDER:
        item = result["summaries"][symbol]["BASE"]
        coverage = result["coverage"][symbol]
        lines.append(
            f"- {symbol}: señales {item['raw_signals']} (L/S "
            f"{item['raw_long_signals']}/{item['raw_short_signals']}), entradas {item['entries']} "
            f"(L/S {item['long_entries']}/{item['short_entries']}), días {item['active_days']}; "
            f"bloqueos coverage/daily/cooldown "
            f"{item['entries_blocked_by_coverage']}/{item['entries_blocked_by_daily_limit']}/"
            f"{item['entries_blocked_by_cooldown']}; DATA_QUALITY_EXIT "
            f"{item['data_quality_exits']}; coverage limpia/bloqueada "
            f"{coverage['clean_bars']}/{coverage['blocked_bars']}.")
    lines += [
        f"- dictamen BTC: **{screen['state']}**; STRESS diagnóstico; ETH no decide;",
        f"- overnight/infracciones: {screen['overnight_positions']}/{screen['rule_violations']};",
        f"- candidate manifest SHA-256: `{result['candidate_manifest_sha256']}`;",
        "- VALIDATION/TEST/OOS consumidos: `false/false/false`.",
        "",
        "Un PASS no abre VALIDATION y exige revisión humana más acto separado para OOS estricto. "
        "FAIL o actividad insuficiente no activan C03. Testnet, live, órdenes y dinero real siguen bloqueados.",
        "",
    ]
    return ("\n".join(lines)).encode("utf-8")


def main(argv: list[str] | None = None) -> int:
    import argparse
    parser = argparse.ArgumentParser(
        prog="b5.b51_c02_flow_absorption",
        description="B5.1-C02 flow/price absorption (TRAIN only)")
    parser.add_argument("--output-root", default=None)
    parser.add_argument("--aggtrades-root", default=None)
    parser.add_argument("--b34-output-root", default=None)
    args = parser.parse_args(argv)
    base = repo_root()
    output_root = (args.output_root or os.environ.get("B5_DATA_ROOT")
                   or str(base / "data/track_b/b5"))
    aggtrades_root = args.aggtrades_root or os.environ.get("AGGTRADES_DATA_ROOT")
    if not aggtrades_root:
        print("B5.1-C02 requires --aggtrades-root or AGGTRADES_DATA_ROOT", flush=True)
        return 2
    try:
        result = run_c02(
            output_root=Path(output_root), aggtrades_root=Path(aggtrades_root),
            root=base, b34_output_root=args.b34_output_root)
    except B5Error as exc:
        print(f"B5.1-C02 run failed: {type(exc).__name__}: {exc}", flush=True)
        return 1
    print(
        f"B5.1-C02 state={result['train_screen']['state']} "
        f"fingerprint={result['candidate_fingerprint']} "
        f"manifest_sha256={result['candidate_manifest_sha256']}",
        flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
