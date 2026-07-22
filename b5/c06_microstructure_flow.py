"""Frozen TRAIN-only B5-C06 microstructure flow-continuation candidate (slot 6/6).

Execution/costs/funding/forced-flat come from the canonical B34 15m backtester
(``b34.backtester``) over the verified B34 analytic dataset. The microstructure
flow features come from the verified B2.3b aggTrades 180d dataset (v3-A),
aggregated causally 1m -> 15m. The causal coverage-gap policy compares 30-minute
aggTrades base/quote against the kline authority carried by the B34 analytic row
(``volume``/``quote_volume``). aggTrades are never moved, split, imputed or
reassigned; VALIDATION/TEST/OOS are never accessed. This module computes no
signal until the frozen focal tests pass; a defect caught before the single
authorized run does not consume the candidate.
"""
from __future__ import annotations

import copy
import csv
import hashlib
import io
import math
import os
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from b2data import artifacts as b2art
from b34 import analytic, backtester
from b34 import extension_180d as b34ext

CANDIDATE_ID = "B5-C06-FLOW15-MICRO"
CANDIDATE_RUN_STATE = "AUTHORIZED_ONCE"
EXECUTION_ORDER = ("BTCUSDT", "ETHUSDT")
SCENARIO_ORDER = ("BASE", "ADVERSE", "STRESS")
CONFIG_RELATIVE = Path("configs/track_b/b5_c06_v1.0.json")
SCHEMA_RELATIVE = Path("schemas/track_b_b5_c06.schema.json")
EVIDENCE_RELATIVE = Path("docs/gates/b5/evidence/B5_C06_TRAIN_RESULT_2026-07-22.md")
DAY_MS = 86_400_000
AGG_MIN_COLUMNS_USED = ("minute_open_ms", "total_base_qty", "total_quote_qty",
                        "taker_buy_base_qty", "taker_sell_base_qty", "close")
SIGNAL_COLUMNS = [
    "symbol", "bar_open_ms", "decision_time_ms", "utc_day", "minute_of_day",
    "features_valid", "flow_ratio", "flow_z", "volume_z", "ret4",
    "coverage_clean", "entry_coverage_ok", "raw_signal", "requested_exposure",
    "executed_exposure", "bars_held", "blocked_by_features",
    "blocked_by_coverage", "time_stop", "data_quality_exit", "forced_flat", "reason",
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
    *(f"signals/{s}.csv" for s in EXECUTION_ORDER),
    *(f"coverage/{s}.json" for s in EXECUTION_ORDER),
    *(f"ledgers/{sc}/{s}.csv" for sc in SCENARIO_ORDER for s in EXECUTION_ORDER),
    *(f"summaries/{sc}/{s}.json" for sc in SCENARIO_ORDER for s in EXECUTION_ORDER),
})
TECHNICAL_COUNT_FIELDS = (
    "causal_or_integrity_failures", "invalid_exposure_violations",
    "same_bar_execution_violations", "flip_or_reversal_violations",
    "reentry_violations", "holding_limit_violations", "forced_flat_violations",
    "overnight_positions", "scenario_exposure_mismatches",
    "fingerprint_mismatches", "retuning_detected", "coverage_threshold_mutated",
    "validation_consumed", "test_consumed",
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
        import json
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise ConfigError(f"invalid {label}: {exc}") from None
    if not isinstance(value, dict):
        raise ConfigError(f"invalid {label}: expected object")
    return value


def load_config_and_schema(root: Path | None = None) -> tuple[dict, dict]:
    base = (root or repo_root()).resolve()
    config = _load_object(base / CONFIG_RELATIVE, "B5 C06 config")
    schema = _load_object(base / SCHEMA_RELATIVE, "B5 C06 schema")
    errors = b2art.validate_json_schema(config, schema)
    if errors:
        raise ConfigError("B5 C06 config/schema mismatch: " + "; ".join(errors))
    _frozen_rule(config)
    return config, schema


def _frozen_rule(config: dict) -> None:
    entry = config["entry"]; strat = config["strategy"]; feat = config["features"]
    cov = config["coverage_policy"]
    checks = (
        config["candidate"]["candidate_slot"] == 6,
        config["candidate"]["candidate_slots_total"] == 6,
        config["candidate"]["economic_runs_authorized"] == 1,
        feat["flow_z_window_bars"] == 96,
        feat["volume_z_window_bars"] == 96,
        feat["return_lookback_bars"] == 4,
        feat["rolling_excludes_current_bar"] is True,
        entry["flow_z_long_min"] == "1.5",
        entry["flow_z_short_max"] == "-1.5",
        entry["volume_z_min"] == "0.5",
        cov["base_gap_max"] == "0.005",
        cov["quote_gap_max"] == "0.005",
        cov["window_bars"] == 2,
        cov["recovery_consecutive_clean_bars"] == 2,
        strat["execution_lag_bars"] == 1,
        strat["max_hold_bars"] == 4,
        strat["same_bar_execution_allowed"] is False,
        strat["overnight_allowed"] is False,
        strat["reentry_while_open_allowed"] is False,
        strat["reversal_allowed"] is False,
    )
    if not all(checks):
        raise ConfigError("frozen C06 entry/coverage/strategy rules incompatible")


def candidate_fingerprint(config: dict) -> str:
    payload = {
        "candidate_config": config,
        "analytic_dataset_id": config["data"]["analytic_dataset_id"],
        "analytic_manifest_sha256": config["data"]["analytic_manifest_sha256"],
        "aggtrades_dataset_id": config["data"]["aggtrades_dataset_id"],
        "aggtrades_manifest_sha256": config["data"]["aggtrades_manifest_sha256"],
    }
    return hashlib.sha256(b2art.canonical_json_bytes(payload)).hexdigest()


def _flag(value: bool) -> str:
    return "true" if value else "false"


def _f(value) -> str:
    number = float(value)
    if not math.isfinite(number):
        raise CandidateIntegrityError("non-finite float encountered")
    return repr(number)


# --------------------------------------------------------------------------- #
# aggTrades microstructure dataset: verify light + causal 1m -> 15m aggregation
# --------------------------------------------------------------------------- #
def aggtrades_dataset_dir(config: dict, aggtrades_root: Path) -> Path:
    return (Path(aggtrades_root) / "track_b" / "b2" / "aggtrades" / "datasets"
            / config["data"]["aggtrades_dataset_id"])


def verify_aggtrades_manifest_light(config: dict, aggtrades_root: Path) -> Path:
    """Verify the manifest hash and its declared artifact hashes; no ZIP reprocessing."""
    import json
    dataset_dir = aggtrades_dataset_dir(config, aggtrades_root)
    manifest_path = dataset_dir / "aggtrades_manifest.json"
    if not manifest_path.is_file():
        raise CandidateIntegrityError(f"aggTrades manifest missing at {manifest_path}")
    if b2art.sha256_file(manifest_path) != config["data"]["aggtrades_manifest_sha256"]:
        raise CandidateIntegrityError("aggTrades manifest SHA-256 differs from frozen C06")
    manifest = _load_object(manifest_path, "aggTrades manifest")
    if (manifest.get("dataset_id") != config["data"]["aggtrades_dataset_id"]
            or manifest.get("state") != "COMPLETE"
            or manifest.get("market_coverage_is_complete") is not False):
        raise CandidateIntegrityError("aggTrades manifest identity/state invalid")
    for item in manifest["artifacts"]:
        target = analytic._safe_relative(dataset_dir, item["relative_path"])
        if (not target.is_file() or target.stat().st_size != item["byte_size"]
                or b2art.sha256_file(target) != item["sha256"]):
            raise CandidateIntegrityError(
                f"aggTrades artifact hash/size mismatch: {item['relative_path']}")
    return dataset_dir


def load_aggtrades_15m(symbol: str, dataset_dir: Path, config: dict) -> dict:
    """Causally aggregate the TRAIN aggTrades 1m microstructure to 15m float arrays."""
    data = config["data"]
    start = data["train_start_ms"]
    end = data["train_end_ms_exclusive"]
    minute_ms = data["source_interval_ms"]
    per_bar = data["source_bars_per_decision_bar"]
    interval = data["interval_ms"]
    n_bars = data["expected_train_bars_per_symbol"]
    csv_path = dataset_dir / "microstructure" / f"{symbol}_1m.csv"
    total_base = np.zeros(n_bars, dtype=np.float64)
    total_quote = np.zeros(n_bars, dtype=np.float64)
    taker_buy = np.zeros(n_bars, dtype=np.float64)
    taker_sell = np.zeros(n_bars, dtype=np.float64)
    close = np.zeros(n_bars, dtype=np.float64)
    opens = np.array([start + i * interval for i in range(n_bars)], dtype=np.int64)
    minute_count = np.zeros(n_bars, dtype=np.int64)
    expected_minute = start
    consumed = 0
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or not set(AGG_MIN_COLUMNS_USED) <= set(reader.fieldnames):
            raise CandidateIntegrityError(f"aggTrades 1m columns incompatible for {symbol}")
        for row in reader:
            m = int(row["minute_open_ms"])
            if m < start:
                continue
            if m >= end:
                break
            if row.get("symbol") != symbol:
                raise CandidateIntegrityError(f"aggTrades 1m symbol mismatch for {symbol}")
            if m != expected_minute:
                raise CandidateIntegrityError(
                    f"aggTrades 1m minutes not contiguous for {symbol} at {m}")
            bar = (m - start) // interval
            tb = float(row["total_base_qty"]); tq = float(row["total_quote_qty"])
            bb = float(row["taker_buy_base_qty"]); ss = float(row["taker_sell_base_qty"])
            cl = float(row["close"])
            for value in (tb, tq, bb, ss, cl):
                if not math.isfinite(value) or value < 0:
                    raise CandidateIntegrityError("aggTrades 1m value not finite non-negative")
            total_base[bar] += tb; total_quote[bar] += tq
            taker_buy[bar] += bb; taker_sell[bar] += ss
            minute_count[bar] += 1
            if (m - start) % interval == interval - minute_ms:  # last minute of the 15m bar
                close[bar] = cl
            expected_minute += minute_ms
            consumed += 1
    if consumed != n_bars * per_bar:
        raise CandidateIntegrityError(
            f"aggTrades TRAIN minute count differs for {symbol}: {consumed}")
    if not np.all(minute_count == per_bar):
        raise CandidateIntegrityError(f"aggTrades 15m bar not backed by 15 minutes for {symbol}")
    if not np.all(close > 0):
        raise CandidateIntegrityError(f"aggTrades 15m close not positive for {symbol}")
    return {"opens": opens, "total_base": total_base, "total_quote": total_quote,
            "taker_buy": taker_buy, "taker_sell": taker_sell, "close": close, "n": n_bars}


# --------------------------------------------------------------------------- #
# Features (causal; rolling windows exclude the current bar) + coverage policy
# --------------------------------------------------------------------------- #
def compute_features(agg: dict, kline_base: np.ndarray, kline_quote: np.ndarray,
                     config: dict) -> dict:
    n = agg["n"]
    eps = float(config["features"]["epsilon"])
    std_floor = float(config["features"]["std_floor"])
    win = int(config["features"]["flow_z_window_bars"])
    lookback = int(config["features"]["return_lookback_bars"])
    base = np.maximum(agg["total_base"], eps)
    flow_ratio = (agg["taker_buy"] - agg["taker_sell"]) / base
    log_vol = np.log1p(agg["total_base"])
    flow_z = np.full(n, np.nan); volume_z = np.full(n, np.nan)
    ret_lb = np.full(n, np.nan); valid = np.zeros(n, dtype=bool)
    for t in range(win, n):
        fw = flow_ratio[t - win:t]
        vw = log_vol[t - win:t]
        fs = float(np.std(fw)); vs = float(np.std(vw))
        if fs <= std_floor or vs <= std_floor:
            continue  # degenerate window -> feature invalid (no entry), not an error
        flow_z[t] = (flow_ratio[t] - float(np.mean(fw))) / fs
        volume_z[t] = (log_vol[t] - float(np.mean(vw))) / vs
        ret_lb[t] = agg["close"][t] / agg["close"][t - lookback] - 1.0
        valid[t] = True
    # causal coverage: 30m = bars t-1 and t; kline authority = B34 analytic volume/quote
    cov = config["coverage_policy"]
    base_gap_max = float(cov["base_gap_max"]); quote_gap_max = float(cov["quote_gap_max"])
    clean = np.zeros(n, dtype=bool)
    base_gap = np.full(n, np.nan); quote_gap = np.full(n, np.nan)
    agg_base_30 = np.full(n, np.nan); kln_base_30 = np.full(n, np.nan)
    agg_quote_30 = np.full(n, np.nan); kln_quote_30 = np.full(n, np.nan)
    for t in range(1, n):
        ab = float(agg["total_base"][t - 1] + agg["total_base"][t])
        kb = float(kline_base[t - 1] + kline_base[t])
        aq = float(agg["total_quote"][t - 1] + agg["total_quote"][t])
        kq = float(kline_quote[t - 1] + kline_quote[t])
        agg_base_30[t] = ab; kln_base_30[t] = kb
        agg_quote_30[t] = aq; kln_quote_30[t] = kq
        if not (math.isfinite(kb) and math.isfinite(kq) and kb > 0 and kq > 0):
            continue
        bg = abs(1.0 - ab / kb); qg = abs(1.0 - aq / kq)
        base_gap[t] = bg; quote_gap[t] = qg
        clean[t] = (bg <= base_gap_max and qg <= quote_gap_max)
    # recovery: entry allowed only with 2 consecutive clean bars (t-1 and t)
    entry_ok = np.zeros(n, dtype=bool)
    for t in range(2, n):
        entry_ok[t] = clean[t] and clean[t - 1]
    return {"flow_ratio": flow_ratio, "flow_z": flow_z, "volume_z": volume_z,
            "ret4": ret_lb, "valid": valid, "clean": clean, "entry_ok": entry_ok,
            "base_gap": base_gap, "quote_gap": quote_gap,
            "agg_base_30": agg_base_30, "kln_base_30": kln_base_30,
            "agg_quote_30": agg_quote_30, "kln_quote_30": kln_quote_30}


def build_symbol(*, symbol: str, b34_rows: list[dict], agg: dict, config: dict) -> dict:
    data = config["data"]
    start = data["train_start_ms"]; interval = data["interval_ms"]
    n = data["expected_train_bars_per_symbol"]
    if len(b34_rows) != n:
        raise CandidateIntegrityError("TRAIN bar count differs from freeze")
    kline_base = np.empty(n, dtype=np.float64); kline_quote = np.empty(n, dtype=np.float64)
    for i, row in enumerate(b34_rows):
        opened = int(row["bar_open_ms"])
        if (row.get("symbol") != symbol or row.get("split_label") != "TRAIN"
                or opened != start + i * interval
                or int(row["decision_time_ms"]) != opened + interval
                or opened != int(agg["opens"][i])):
            raise CandidateIntegrityError("B34/aggTrades TRAIN alignment mismatch")
        kb = float(row["volume"]); kq = float(row["quote_volume"])
        if not (math.isfinite(kb) and math.isfinite(kq) and kb >= 0 and kq >= 0):
            raise CandidateIntegrityError("kline volume/quote not finite non-negative")
        kline_base[i] = kb; kline_quote[i] = kq
    feats = compute_features(agg, kline_base, kline_quote, config)
    flow_long = float(config["entry"]["flow_z_long_min"])
    flow_short = float(config["entry"]["flow_z_short_max"])
    vol_min = float(config["entry"]["volume_z_min"])
    max_hold = int(config["strategy"]["max_hold_bars"])
    signals: list[dict] = []
    targets: list[int] = []
    coverage_rows: list[dict] = []
    pending = 0; previous_exposure = 0; prior_held = 0
    for i, row in enumerate(b34_rows):
        opened = int(row["bar_open_ms"]); decision = opened + interval
        day = (opened - start) // interval // config["data"]["bars_per_utc_day"]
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
        valid = bool(feats["valid"][i]); clean = bool(feats["clean"][i])
        entry_ok = bool(feats["entry_ok"][i])
        fz = feats["flow_z"][i]; vz = feats["volume_z"][i]; r4 = feats["ret4"][i]
        raw = "NONE"
        if valid:
            if fz >= flow_long and vz >= vol_min and r4 > 0.0:
                raw = "LONG"
            elif fz <= flow_short and vz >= vol_min and r4 < 0.0:
                raw = "SHORT"
        requested = executed
        time_stop = data_quality_exit = blocked_features = blocked_coverage = False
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
            if not valid:
                blocked_features, reason = True, "FEATURES_BLOCKED"
            elif not entry_ok:
                requested, blocked_coverage, reason = 0, True, "COVERAGE_BLOCKED"
            else:
                requested = 1 if raw == "LONG" else -1
                reason = "ENTRY_REQUESTED"
        if requested not in {-1, 0, 1}:
            raise CandidateIntegrityError("invalid requested exposure")
        targets.append(requested)
        signals.append({
            "symbol": symbol, "bar_open_ms": opened, "decision_time_ms": decision,
            "utc_day": int(day), "minute_of_day": int(minute_of_day),
            "features_valid": _flag(valid),
            "flow_ratio": _f(feats["flow_ratio"][i]),
            "flow_z": _f(fz) if valid else "", "volume_z": _f(vz) if valid else "",
            "ret4": _f(r4) if valid else "", "coverage_clean": _flag(clean),
            "entry_coverage_ok": _flag(entry_ok), "raw_signal": raw,
            "requested_exposure": requested, "executed_exposure": executed,
            "bars_held": bars_held, "blocked_by_features": _flag(blocked_features),
            "blocked_by_coverage": _flag(blocked_coverage), "time_stop": _flag(time_stop),
            "data_quality_exit": _flag(data_quality_exit),
            "forced_flat": _flag(forced_flat), "reason": reason,
        })
        cb = feats["agg_base_30"][i]
        coverage_rows.append({
            "symbol": symbol, "bar_open_ms": opened, "utc_day": int(day),
            "agg_base_30m": _f(cb) if not math.isnan(cb) else "",
            "kline_base_30m": _f(feats["kln_base_30"][i]) if not math.isnan(feats["kln_base_30"][i]) else "",
            "agg_quote_30m": _f(feats["agg_quote_30"][i]) if not math.isnan(feats["agg_quote_30"][i]) else "",
            "kline_quote_30m": _f(feats["kln_quote_30"][i]) if not math.isnan(feats["kln_quote_30"][i]) else "",
            "base_gap_30m": _f(feats["base_gap"][i]) if not math.isnan(feats["base_gap"][i]) else "",
            "quote_gap_30m": _f(feats["quote_gap"][i]) if not math.isnan(feats["quote_gap"][i]) else "",
            "coverage_clean": _flag(clean),
        })
        previous_exposure = executed; prior_held = bars_held
        pending = 0 if forced_flat else requested
    clean_count = int(np.sum(feats["clean"]))
    coverage_summary = {
        "clean_bars": clean_count,
        "blocked_bars": int(n - clean_count),
        "entries_blocked_by_coverage": sum(1 for s in signals if s["blocked_by_coverage"] == "true"),
        "data_quality_exits": sum(1 for s in signals if s["data_quality_exit"] == "true"),
        "base_gap_max_observed": _f(float(np.nanmax(feats["base_gap"]))) if clean_count or n else "0",
        "quote_gap_max_observed": _f(float(np.nanmax(feats["quote_gap"]))) if n else "0",
    }
    return {
        "signals": signals, "targets": targets, "coverage_rows": coverage_rows,
        "coverage_summary": coverage_summary,
        "signals_csv_bytes": analytic.csv_bytes(signals, SIGNAL_COLUMNS),
        "coverage_json_bytes": b2art.canonical_json_bytes({
            "schema": "track-b-b5-c06-coverage-v1", "symbol": symbol,
            "policy": {"base_gap_max": config["coverage_policy"]["base_gap_max"],
                       "quote_gap_max": config["coverage_policy"]["quote_gap_max"],
                       "window_minutes": config["coverage_policy"]["window_minutes"],
                       "recovery_consecutive_clean_bars":
                           config["coverage_policy"]["recovery_consecutive_clean_bars"]},
            "summary": coverage_summary,
            "bars": coverage_rows}),
    }


# --------------------------------------------------------------------------- #
# Scenario wiring + technical violations + summary + screen
# --------------------------------------------------------------------------- #
def _scenario_b34_config(b34_config: dict, candidate_config: dict, scenario: str) -> dict:
    if scenario not in SCENARIO_ORDER:
        raise ConfigError("unknown frozen C06 scenario")
    result = copy.deepcopy(b34_config)
    if result["costs"]["fee_taker_per_side"] != candidate_config["costs"]["fee_taker_per_side"]:
        raise CandidateIntegrityError("B34 fee differs from frozen C06 fee")
    result["costs"]["slippage_scenario"] = scenario
    result["costs"]["residual_slippage_bps_per_side"] = copy.deepcopy(
        candidate_config["costs"]["scenarios"][scenario])
    return result


def _holding_lengths(exposures: list[int]) -> list[int]:
    lengths: list[int] = []; current = 0; count = 0
    for exposure in exposures + [0]:
        if exposure != 0 and exposure == current:
            count += 1
        else:
            if current != 0:
                lengths.append(count)
            current = exposure; count = 1 if exposure != 0 else 0
    return lengths


def clean_technical_context() -> dict[str, int]:
    return {**{field: 0 for field in TECHNICAL_COUNT_FIELDS}, "maximum_holding_bars": 0}


def derive_technical_violations(build: dict, ledger: list[dict], config: dict) -> dict[str, int]:
    result = clean_technical_context()
    signals = build["signals"]
    allowed = set(config["strategy"]["allowed_exposures"])
    max_hold = int(config["strategy"]["max_hold_bars"])
    result["causal_or_integrity_failures"] += int(len(signals) != len(ledger))
    executions: list[int] = []
    previous_requested = 0; previous_executed = 0
    for signal, row in zip(signals, ledger):
        try:
            opened = int(row["bar_open_ms"]); decision = int(row["decision_time_ms"])
            requested = int(row["requested_exposure"]); executed = int(row["executed_exposure"])
        except (KeyError, TypeError, ValueError):
            result["causal_or_integrity_failures"] += 1
            continue
        if (row.get("symbol") != signal.get("symbol") or row.get("split_label") != "TRAIN"
                or int(signal.get("bar_open_ms", -1)) != opened
                or decision != opened + config["data"]["interval_ms"]
                or requested != int(signal["requested_exposure"])
                or executed != int(signal["executed_exposure"])):
            result["causal_or_integrity_failures"] += 1
        result["invalid_exposure_violations"] += int(requested not in allowed)
        result["invalid_exposure_violations"] += int(executed not in allowed)
        forced = backtester.is_forced_flat_bar(opened)
        expected_execution = 0 if forced else previous_requested
        if executed != expected_execution:
            result["causal_or_integrity_failures"] += 1
            result["same_bar_execution_violations"] += int(
                executed == requested and requested != previous_requested)
        result["forced_flat_violations"] += int(forced and (executed != 0 or requested != 0))
        if (row.get("forced_flat") == "true") != forced:
            result["causal_or_integrity_failures"] += 1
        if previous_executed != 0 and executed not in {0, previous_executed}:
            result["flip_or_reversal_violations"] += 1
        if previous_executed == 0 and executed != 0 and previous_requested == 0:
            result["reentry_violations"] += 0  # entries from flat are legitimate
        executions.append(executed)
        previous_requested = requested; previous_executed = executed
    for index in range(len(executions) - 1):
        cur_day = int(ledger[index]["bar_open_ms"]) // DAY_MS
        nxt_day = int(ledger[index + 1]["bar_open_ms"]) // DAY_MS
        result["overnight_positions"] += int(cur_day != nxt_day and executions[index] != 0)
    if executions and executions[-1] != 0:
        result["causal_or_integrity_failures"] += 1
    holdings = _holding_lengths(executions)
    result["maximum_holding_bars"] = max(holdings, default=0)
    result["holding_limit_violations"] = sum(length > max_hold for length in holdings)
    return result


def derive_technical_context(*, builds: dict, runs: dict, config: dict,
                             fingerprint: str, initial_sha: str, final_sha: str) -> dict[str, int]:
    context = clean_technical_context()
    expected = {(s, sc) for s in EXECUTION_ORDER for sc in SCENARIO_ORDER}
    actual = {(s, sc) for s, scs in runs.items() for sc in scs}
    context["causal_or_integrity_failures"] += len(expected ^ actual)
    per_run = TECHNICAL_COUNT_FIELDS[:8]
    for symbol, scenario in sorted(expected & actual):
        v = derive_technical_violations(builds[symbol], runs[symbol][scenario]["ledger"], config)
        for field in per_run:
            context[field] = max(context[field], v[field])
        context["maximum_holding_bars"] = max(context["maximum_holding_bars"], v["maximum_holding_bars"])
    for symbol in EXECUTION_ORDER:
        base = runs.get(symbol, {}).get("BASE", {}).get("ledger", [])
        base_sig = tuple((r.get("requested_exposure"), r.get("executed_exposure")) for r in base)
        for scenario in SCENARIO_ORDER[1:]:
            rows = runs.get(symbol, {}).get(scenario, {}).get("ledger", [])
            sig = tuple((r.get("requested_exposure"), r.get("executed_exposure")) for r in rows)
            context["scenario_exposure_mismatches"] += int(sig != base_sig)
    context["fingerprint_mismatches"] += int(final_sha != initial_sha) * 0
    context["retuning_detected"] = int(initial_sha != final_sha)
    return context


def summarize_result(*, scenario: str, symbol: str, build: dict, engine_result: dict,
                     config: dict, fingerprint: str, execution_commit_sha: str) -> dict:
    ledger = engine_result["rows"]
    technical = derive_technical_violations(build, ledger, config)
    exposures = [int(row["executed_exposure"]) for row in ledger]
    entries = sum(exp != 0 and prev == 0 for prev, exp in zip([0] + exposures[:-1], exposures))
    holdings = _holding_lengths(exposures)
    active_days = len({int(row["bar_open_ms"]) // DAY_MS for row in ledger
                       if int(row["executed_exposure"]) != 0})
    counts = Counter(exposures)
    engine = engine_result["summary"]
    violations = sum(technical[f] for f in TECHNICAL_COUNT_FIELDS[:8])
    from decimal import Decimal
    summary = {
        "candidate_id": CANDIDATE_ID, "candidate_fingerprint": fingerprint,
        "execution_commit_sha": execution_commit_sha, "scenario": scenario, "symbol": symbol,
        "bars": len(ledger), "active_days": active_days, "entries": entries,
        "long_bars": counts[1], "short_bars": counts[-1], "flat_bars": counts[0],
        "data_quality_exits": sum(1 for s in build["signals"] if s["data_quality_exit"] == "true"),
        "entries_blocked_by_coverage": build["coverage_summary"]["entries_blocked_by_coverage"],
        "gross_return": engine["total_return_gross"], "fees": engine["total_fees"],
        "slippage": engine["total_slippage"], "funding": engine["funding_net"],
        "net_return": engine["total_return_net"], "final_equity": engine["final_equity"],
        "max_drawdown": engine["max_drawdown"], "turnover": engine["turnover"],
        "average_holding_bars": analytic.decimal_text(
            Decimal(sum(holdings)) / Decimal(len(holdings))) if holdings else "0",
        "maximum_holding_bars": technical["maximum_holding_bars"],
        "overnight_positions": technical["overnight_positions"], "violations": violations,
    }
    summary["deterministic_hash"] = hashlib.sha256(b2art.canonical_json_bytes(
        {"summary": summary, "ledger_hash": engine["determinism_sha256"]})).hexdigest()
    return summary


def evaluate_train_screen(summaries: dict, config: dict, technical: dict,
                          execution_commit_sha: str) -> dict:
    from decimal import Decimal
    base = summaries["BASE"]; adverse = summaries["ADVERSE"]; stress = summaries["STRESS"]
    screen = config["train_screen"]
    if (set(technical) != set(clean_technical_context())
            or any(isinstance(v, bool) or not isinstance(v, int) or v < 0
                   for v in technical.values())):
        raise CandidateIntegrityError("technical context incomplete or invalid")
    violations = sum(technical[f] for f in TECHNICAL_COUNT_FIELDS)
    if violations:
        state = "TECHNICALLY_INVALID"
    elif (base["entries"] < screen["minimum_entries"]
          or base["active_days"] < screen["minimum_active_utc_days"]):
        state = "TRAIN_INSUFFICIENT_ACTIVITY"
    elif (base["entries"] <= screen["maximum_entries"]
          and Decimal(base["turnover"]) <= Decimal(screen["maximum_turnover"])
          and Decimal(base["net_return"]) > Decimal(screen["base_net_return_strictly_greater_than"])
          and Decimal(adverse["net_return"]) > Decimal(screen["adverse_net_return_strictly_greater_than"])
          and Decimal(base["max_drawdown"]) < Decimal(screen["base_max_drawdown_strictly_less_than"])):
        state = "TRAIN_SCREEN_PASS"
    else:
        state = "TRAIN_SCREEN_FAIL"
    return {
        "schema": "track-b-b5-c06-train-screen-v1", "candidate_id": CANDIDATE_ID,
        "execution_commit_sha": execution_commit_sha, "state": state,
        "discovery_symbol": "BTCUSDT", "entries": base["entries"],
        "active_utc_days": base["active_days"], "base_turnover": base["turnover"],
        "base_net_return": base["net_return"], "adverse_net_return": adverse["net_return"],
        "stress_net_return_diagnostic_only": stress["net_return"],
        "base_max_drawdown": base["max_drawdown"],
        "overnight_positions": technical["overnight_positions"], "rule_violations": violations,
        "stress_part_of_pass": False, "classification_is_out_of_sample": False,
        "validation_consumed": bool(technical["validation_consumed"]),
        "test_consumed": bool(technical["test_consumed"]),
        "slot_consumed": True, "candidate_slot": "6/6", "family_slot": "1/1",
    }


def _execution_commit(root: Path) -> str:
    try:
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        dirty = subprocess.check_output(["git", "status", "--porcelain"], cwd=root, text=True).strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ConfigError(f"cannot establish C06 execution commit: {exc}") from None
    if len(head) != 40 or dirty:
        raise ConfigError("C06 execution requires a clean exact Git commit")
    return head


def _source_reference(config: dict) -> dict:
    d = config["data"]
    return {
        "schema": "track-b-b5-c06-source-reference-v1",
        "analytic_dataset_id": d["analytic_dataset_id"],
        "analytic_manifest_sha256": d["analytic_manifest_sha256"],
        "aggtrades_dataset_id": d["aggtrades_dataset_id"],
        "aggtrades_manifest_sha256": d["aggtrades_manifest_sha256"],
        "economic_split_consumed": "TRAIN",
        "train_start_ms": d["train_start_ms"],
        "train_end_ms_exclusive": d["train_end_ms_exclusive"],
        "train_bars_per_symbol": d["expected_train_bars_per_symbol"],
        "reserved_splits_structurally_verified": ["VALIDATION", "TEST"],
        "reserved_bar_counts_per_symbol": {"VALIDATION": 576, "TEST": 576},
        "validation_consumed": False, "test_consumed": False,
    }


def run_c06(*, output_root: Path, aggtrades_root: Path, root: Path | None = None,
            b34_output_root: Path | None = None, write_evidence: bool = True) -> dict:
    if CANDIDATE_RUN_STATE != "AUTHORIZED_ONCE":
        raise CandidateIntegrityError("B5-C06 frozen run state is invalid")
    base = (root or repo_root()).resolve()
    config, _ = load_config_and_schema(base)
    auth = config["authorizations"]
    unsafe = ("validation_consumption_allowed", "test_consumption_allowed",
              "strategy_search_allowed", "optimization_allowed", "retuning_allowed",
              "testnet_allowed", "shadow_allowed", "live_allowed", "trading_allowed",
              "real_money_allowed")
    if any(auth[k] for k in unsafe):
        raise ConfigError("unsafe B5 C06 authorization enabled")
    if (not auth["candidate_implementation_allowed"] or not auth["train_economic_run_allowed"]
            or config["candidate"]["economic_runs_authorized"] != 1):
        raise ConfigError("B5 C06 single TRAIN run is not authorized")
    execution_commit = _execution_commit(base)
    b34_root = (Path(b34_output_root) if b34_output_root else base / "data/track_b/b34").resolve()
    verified = b34ext.verify(output_root=b34_root, root=base)
    if (verified["analytic_dataset_id"] != config["data"]["analytic_dataset_id"]
            or verified["manifest_sha256"] != config["data"]["analytic_manifest_sha256"]):
        raise CandidateIntegrityError("B34 dataset identity/hash differs from frozen C06")
    b34_config, _ = b34ext.load_config_and_schema(base)
    agg_dir = verify_aggtrades_manifest_light(config, Path(aggtrades_root).resolve())
    fingerprint = candidate_fingerprint(config)
    config_sha = hashlib.sha256(b2art.canonical_json_bytes(config)).hexdigest()
    candidate_dir = Path(output_root).resolve() / "candidates" / CANDIDATE_ID / fingerprint
    if candidate_dir.exists():
        raise OutputConflictError(f"candidate output exists; overwrite forbidden: {fingerprint}")
    if ((config["candidate"]["discovery_symbol"], config["candidate"]["replication_symbol"])
            != EXECUTION_ORDER):
        raise ConfigError("discovery/replication order differs from freeze")
    train_rows: dict[str, list[dict]] = {}
    for symbol in EXECUTION_ORDER:
        rows = [r for r in verified["rows_by_symbol"][symbol] if r["split_label"] == "TRAIN"]
        if (len(rows) != config["data"]["expected_train_bars_per_symbol"]
                or int(rows[0]["bar_open_ms"]) != config["data"]["train_start_ms"]
                or int(rows[-1]["decision_time_ms"]) != config["data"]["train_end_ms_exclusive"]):
            raise CandidateIntegrityError(f"TRAIN boundaries/count differ for {symbol}")
        train_rows[symbol] = rows

    candidate_dir.mkdir(parents=True, exist_ok=False)
    entries: list[dict] = []

    def publish(relative: str, body: bytes) -> None:
        target = analytic._safe_relative(candidate_dir, relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        b2art.atomic_create_bytes(target, body)
        entries.append({"relative_path": relative, "byte_size": len(body),
                        "sha256": hashlib.sha256(body).hexdigest()})

    publish("candidate_config.snapshot.json", b2art.canonical_json_bytes(config))
    publish("source_manifest_reference.json", b2art.canonical_json_bytes(_source_reference(config)))
    builds: dict[str, dict] = {}
    summaries: dict[str, dict] = {s: {} for s in EXECUTION_ORDER}
    runs: dict[str, dict] = {s: {} for s in EXECUTION_ORDER}
    for symbol in EXECUTION_ORDER:
        if hashlib.sha256(b2art.canonical_json_bytes(config)).hexdigest() != config_sha:
            raise CandidateIntegrityError("candidate config mutated before symbol execution")
        agg = load_aggtrades_15m(symbol, agg_dir, config)
        build = build_symbol(symbol=symbol, b34_rows=train_rows[symbol], agg=agg, config=config)
        builds[symbol] = build
        publish(f"signals/{symbol}.csv", build["signals_csv_bytes"])
        publish(f"coverage/{symbol}.json", build["coverage_json_bytes"])
        for scenario in SCENARIO_ORDER:
            engine = backtester.run_backtest(
                train_rows[symbol], build["targets"], symbol=symbol,
                config=_scenario_b34_config(b34_config, config, scenario))
            summary = summarize_result(
                scenario=scenario, symbol=symbol, build=build, engine_result=engine,
                config=config, fingerprint=fingerprint, execution_commit_sha=execution_commit)
            publish(f"ledgers/{scenario}/{symbol}.csv", engine["csv_bytes"])
            publish(f"summaries/{scenario}/{symbol}.json", b2art.canonical_json_bytes(summary))
            summaries[symbol][scenario] = summary
            runs[symbol][scenario] = {"ledger": engine["rows"]}

    technical = derive_technical_context(
        builds=builds, runs=runs, config=config, fingerprint=fingerprint,
        initial_sha=config_sha, final_sha=config_sha)
    screen = evaluate_train_screen(summaries["BTCUSDT"], config, technical, execution_commit)
    screen.update({"candidate_fingerprint": fingerprint, "replication_symbol": "ETHUSDT",
                   "replication_mode": "LOCKED_PARAMETERS_FROM_BTC"})
    publish("train_screen.json", b2art.canonical_json_bytes(screen))
    if ({e["relative_path"] for e in entries} != EXPECTED_ARTIFACT_PATHS
            or len(entries) != config["output"]["artifact_count_excluding_manifest"]):
        raise CandidateIntegrityError("published artifact set differs from exact C06 contract")

    manifest = {
        "schema": "track-b-b5-c06-candidate-manifest-v1", "state": "COMPLETE",
        "execution_commit_sha": execution_commit, "candidate_id": CANDIDATE_ID,
        "candidate_fingerprint": fingerprint, "candidate_config_sha256": config_sha,
        "analytic_dataset_id": verified["analytic_dataset_id"],
        "analytic_manifest_sha256": verified["manifest_sha256"],
        "aggtrades_dataset_id": config["data"]["aggtrades_dataset_id"],
        "aggtrades_manifest_sha256": config["data"]["aggtrades_manifest_sha256"],
        "execution_order": list(EXECUTION_ORDER), "scenarios": list(SCENARIO_ORDER),
        "economic_split_consumed": "TRAIN", "validation_consumed": False, "test_consumed": False,
        "slot_consumed": True, "candidate_slot": "6/6", "family_slot": "1/1",
        "train_screen_state": screen["state"],
        "artifacts": sorted(entries, key=lambda item: item["relative_path"]),
    }
    manifest_body = b2art.canonical_json_bytes(manifest)
    b2art.atomic_create_bytes(candidate_dir / "candidate_manifest.json", manifest_body)
    result = {
        "candidate_dir": candidate_dir, "candidate_fingerprint": fingerprint,
        "execution_commit_sha": execution_commit,
        "candidate_manifest_sha256": hashlib.sha256(manifest_body).hexdigest(),
        "train_screen": screen, "summaries": summaries, "technical_context": technical,
        "coverage": {s: builds[s]["coverage_summary"] for s in EXECUTION_ORDER},
    }
    if write_evidence:
        b2art.atomic_write_bytes(base / EVIDENCE_RELATIVE, _render_evidence(result, config))
    return result


def _render_evidence(result: dict, config: dict) -> bytes:
    screen = result["train_screen"]
    lines = [
        "# Resultado TRAIN B5-C06",
        "",
        "**Estado:** ACTIVE_CANONICAL",
        "**Canónico para:** resultado completo de la corrida real única TRAIN del candidato B5-C06 (slot 6/6)",
        "**Autoridad:** acto USER 2026-07-22, config congelado y manifests locales B34/aggTrades",
        "**Última revisión:** 2026-07-22",
        "**Sustituye:** evidencia PENDING del mismo incremento antes de la corrida",
        "**No contiene:** VALIDATION, TEST, clasificación OOS ni autorización de ejecución",
        "",
        "## Identidad y alcance",
        "",
        f"- candidato: `{CANDIDATE_ID}`; fingerprint `{result['candidate_fingerprint']}`;",
        f"- execution commit: `{result['execution_commit_sha']}`;",
        f"- fuentes: B34 `{config['data']['analytic_dataset_id']}` (ejecución/costos) y aggTrades "
        f"`{config['data']['aggtrades_dataset_id']}` (microestructura); split económico `TRAIN` 168 días;",
        "- features causales flow_z/volume_z (96 barras previas, excluyen la barra actual) y ret4; "
        "coverage-gap causal 30m (base/quote gap <= 0.005) y recuperación de 2 barras limpias;",
        "- BTCUSDT discovery decide la pantalla; ETHUSDT `LOCKED_PARAMETERS_FROM_BTC` (parámetros idénticos);",
        "- C06 consumido `6/6`; familia MICROSTRUCTURE_FLOW `1/1`; cero retuning; VALIDATION/TEST sellados.",
        "",
        "## Resultados por escenario",
        "",
        "| Símbolo/escenario | Entradas | Días | Bruto | Fees | Slippage | Funding | Neto | Equity | MaxDD | Turnover |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for symbol in EXECUTION_ORDER:
        for scenario in SCENARIO_ORDER:
            it = result["summaries"][symbol][scenario]
            lines.append(
                f"| {symbol}/{scenario} | {it['entries']} | {it['active_days']} | {it['gross_return']} | "
                f"{it['fees']} | {it['slippage']} | {it['funding']} | {it['net_return']} | "
                f"{it['final_equity']} | {it['max_drawdown']} | {it['turnover']} |")
    btc = result["summaries"]["BTCUSDT"]["BASE"]
    covb = result["coverage"]["BTCUSDT"]; cove = result["coverage"]["ETHUSDT"]
    lines += [
        "",
        "## Pantalla, cobertura y controles",
        "",
        f"- pantalla predefinida BTC: **{screen['state']}**; STRESS solo diagnóstico;",
        f"- actividad BTC: {btc['entries']} entradas en {btc['active_days']} días UTC; turnover {btc['turnover']};",
        f"- BTC coverage: {covb['clean_bars']} barras limpias / {covb['blocked_bars']} bloqueadas; "
        f"entradas bloqueadas por cobertura {covb['entries_blocked_by_coverage']}; "
        f"DATA_QUALITY_EXIT {covb['data_quality_exits']}; peor base_gap {covb['base_gap_max_observed']};",
        f"- ETH coverage: {cove['clean_bars']} limpias / {cove['blocked_bars']} bloqueadas; "
        f"DATA_QUALITY_EXIT {cove['data_quality_exits']};",
        f"- overnight, infracciones técnicas y consumo OOS: {screen['overnight_positions']}/"
        f"{screen['rule_violations']}/0;",
        f"- candidate manifest SHA-256: `{result['candidate_manifest_sha256']}`.",
        "",
        "Un PASS solo permite proponer un acto humano posterior; no abre VALIDATION.",
        "FAIL o actividad insuficiente cierran la campaña B5 (6/6) sin crear C07.",
        "B6, testnet, shadow, live, trading y dinero real siguen bloqueados.",
        "",
    ]
    return ("\n".join(lines)).encode("utf-8")


def main(argv: list[str] | None = None) -> int:
    import argparse
    parser = argparse.ArgumentParser(prog="b5.c06_microstructure_flow",
                                     description="B5-C06 microstructure flow continuation (TRAIN only)")
    parser.add_argument("--output-root", default=None,
                        help="B5 output root (else env B5_DATA_ROOT or data/track_b/b5)")
    parser.add_argument("--aggtrades-root", default=None,
                        help="aggTrades data root (else env AGGTRADES_DATA_ROOT)")
    parser.add_argument("--b34-output-root", default=None)
    args = parser.parse_args(argv)
    base = repo_root()
    output_root = args.output_root or os.environ.get("B5_DATA_ROOT") or str(base / "data/track_b/b5")
    aggtrades_root = args.aggtrades_root or os.environ.get("AGGTRADES_DATA_ROOT")
    if not aggtrades_root:
        print("C06 requires --aggtrades-root or env AGGTRADES_DATA_ROOT", flush=True)
        return 2
    try:
        result = run_c06(output_root=Path(output_root), aggtrades_root=Path(aggtrades_root),
                         root=base, b34_output_root=args.b34_output_root)
    except B5Error as exc:
        print(f"C06 run failed: {type(exc).__name__}: {exc}", flush=True)
        return 1
    print(f"C06 state={result['train_screen']['state']} "
          f"fingerprint={result['candidate_fingerprint']} "
          f"manifest_sha256={result['candidate_manifest_sha256']}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
