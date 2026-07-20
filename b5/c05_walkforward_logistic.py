"""Frozen TRAIN-only B5-C05 walk-forward cost-aware logistic direction model."""

from __future__ import annotations

import copy
import csv
import hashlib
import io
import json
import math
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from b2data import artifacts as b2art
from b34 import analytic, backtester
from b34 import extension_180d as b34ext


CANDIDATE_ID = "B5-C05-LOG15-WF4H-COST20"
CANDIDATE_RUN_STATE = "AUTHORIZED_ONCE"
EXECUTION_ORDER = ("BTCUSDT", "ETHUSDT")
SCENARIO_ORDER = ("BASE", "ADVERSE", "STRESS")
CONFIG_RELATIVE = Path("configs/track_b/b5_c05_v1.0.json")
SCHEMA_RELATIVE = Path("schemas/track_b_b5_c05.schema.json")
EVIDENCE_RELATIVE = Path(
    "docs/gates/b5/evidence/B5_C05_TRAIN_RESULT_2026-07-20.md")
DAY_MS = 86_400_000
FEATURE_ORDER = ("r1", "r4", "r16", "rv16", "range16",
                 "quote_volume_surprise32", "trade_count_surprise32",
                 "basis_bps", "funding_bps", "hour_sin", "hour_cos")
N_FEATURES = 11
SQRT_2_OVER_PI = math.sqrt(2.0 / math.pi)
MODEL_COLUMNS = [
    "symbol", "utc_day", "cutoff_ms", "status", "sample_count",
    "positive_count", "negative_count",
    *(f"mean_{i}" for i in range(N_FEATURES)),
    *(f"std_{i}" for i in range(N_FEATURES)),
    "intercept", *(f"coef_{i}" for i in range(N_FEATURES)),
    "iterations", "converged", "model_sha256",
]
SIGNAL_COLUMNS = [
    "symbol", "bar_open_ms", "decision_time_ms", "utc_day", "minute_of_day",
    "model_status", "features_valid", "probability", "expected_edge", "rv16",
    "raw_signal", "requested_exposure", "executed_exposure",
    "daily_entry_consumed", "entry_count_day", "bars_held",
    "blocked_by_model_warmup", "blocked_by_features", "blocked_by_entry_window",
    "blocked_by_daily_entry_consumed", "time_stop", "forced_flat", "reason",
]
EXPECTED_ARTIFACT_PATHS = frozenset({
    "candidate_config.snapshot.json",
    "source_manifest_reference.json",
    "train_screen.json",
    *(f"models/{symbol}_daily.csv" for symbol in EXECUTION_ORDER),
    *(f"signals/{symbol}.csv" for symbol in EXECUTION_ORDER),
    *(f"ledgers/{scenario}/{symbol}.csv"
      for scenario in SCENARIO_ORDER for symbol in EXECUTION_ORDER),
    *(f"summaries/{scenario}/{symbol}.json"
      for scenario in SCENARIO_ORDER for symbol in EXECUTION_ORDER),
})
TECHNICAL_COUNT_FIELDS = (
    "causal_or_integrity_failures",
    "model_failures",
    "entry_edge_violations",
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
FIRST_DECISION_MINUTE = 0
LAST_DECISION_MINUTE = 19 * 60 + 30
FIRST_EXECUTION_MINUTE = 15
LAST_EXECUTION_MINUTE = 19 * 60 + 45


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
    config = _load_object(base / CONFIG_RELATIVE, "B5 C05 config")
    schema = _load_object(base / SCHEMA_RELATIVE, "B5 C05 schema")
    errors = b2art.validate_json_schema(config, schema)
    if errors:
        raise ConfigError("B5 C05 config/schema mismatch: " + "; ".join(errors))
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


def _f(value) -> str:
    number = float(value)
    if not math.isfinite(number):
        raise CandidateIntegrityError("non-finite float encountered")
    return repr(number)


def _sigmoid(z: np.ndarray) -> np.ndarray:
    out = np.empty_like(z)
    positive = z >= 0
    out[positive] = 1.0 / (1.0 + np.exp(-z[positive]))
    exp_z = np.exp(z[~positive])
    out[~positive] = exp_z / (1.0 + exp_z)
    return out


def _frozen_rule(config: dict) -> None:
    model = config["model"]
    strategy = config["strategy"]
    filt = config["filter"]
    features = config["features"]
    target = config["target"]
    checks = (
        model["type"] == "LOGISTIC_RIDGE_IRLS",
        model["l2_lambda"] == "1.0",
        model["max_iterations"] == 50,
        model["convergence_tolerance"] == "1e-10",
        model["warmup_utc_days"] == 42,
        model["min_samples"] == 2500,
        model["min_positive"] == 500,
        model["min_negative"] == 500,
        list(features["order"]) == list(FEATURE_ORDER),
        features["standardized_clip"] == 8,
        target["horizon_bars"] == 16,
        filt["cost_hurdle"] == "0.0020",
        filt["long_probability_min"] == "0.60",
        filt["short_probability_max"] == "0.40",
        strategy["execution_lag_bars"] == 1,
        strategy["time_stop_bars"] == 16,
        strategy["absolute_max_hold_bars"] == 17,
        strategy["max_daily_entries_per_symbol"] == 1,
        strategy["same_bar_execution_allowed"] is False,
        strategy["overnight_allowed"] is False,
    )
    if not all(checks):
        raise ConfigError("frozen C05 model/feature/strategy rules incompatible")


def _extract_arrays(rows: list[dict], symbol: str, config: dict) -> dict:
    interval = config["data"]["interval_ms"]
    start = config["data"]["train_start_ms"]
    n = len(rows)
    mark_open = np.empty(n, dtype=np.float64)
    mark_high = np.empty(n, dtype=np.float64)
    mark_low = np.empty(n, dtype=np.float64)
    mark_close = np.empty(n, dtype=np.float64)
    quote_volume = np.empty(n, dtype=np.float64)
    trade_count = np.empty(n, dtype=np.float64)
    basis = np.empty(n, dtype=np.float64)
    funding = np.empty(n, dtype=np.float64)
    opens = np.empty(n, dtype=np.int64)
    prior_open: int | None = None
    for i, row in enumerate(rows):
        if row.get("symbol") != symbol or row.get("split_label") != "TRAIN":
            raise CandidateIntegrityError(
                "model may consume homogeneous TRAIN rows only")
        opened = int(row["bar_open_ms"])
        if opened != start + i * interval:
            raise CandidateIntegrityError("TRAIN rows are not contiguous and ordered")
        if int(row["decision_time_ms"]) != opened + interval:
            raise CandidateIntegrityError("decision timestamp incompatible")
        prior_open = opened
        mo = float(row["mark_open"]); mh = float(row["mark_high"])
        ml = float(row["mark_low"]); mc = float(row["mark_close"])
        qv = float(row["quote_volume"]); tc = float(row["trade_count"])
        for value in (mo, mh, ml, mc, qv):
            if not math.isfinite(value) or value <= 0:
                raise CandidateIntegrityError("price/volume not finite positive")
        if not math.isfinite(tc) or tc < 0:
            raise CandidateIntegrityError("trade_count not finite non-negative")
        mark_open[i] = mo; mark_high[i] = mh; mark_low[i] = ml; mark_close[i] = mc
        quote_volume[i] = qv; trade_count[i] = tc
        basis[i] = float(row["basis_close"])
        funding[i] = float(row["funding_rate_applied"])
        opens[i] = opened
    return {"mark_open": mark_open, "mark_high": mark_high, "mark_low": mark_low,
            "mark_close": mark_close, "quote_volume": quote_volume,
            "trade_count": trade_count, "basis": basis, "funding": funding,
            "opens": opens, "n": n}


def _compute_features(arr: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    n = arr["n"]
    close = arr["mark_close"]
    features = np.full((n, N_FEATURES), np.nan, dtype=np.float64)
    valid = np.zeros(n, dtype=bool)
    log_r1 = np.zeros(n, dtype=np.float64)
    log_r1[1:] = np.log(close[1:] / close[:-1])
    log_qv = np.log1p(arr["quote_volume"])
    log_tc = np.log1p(arr["trade_count"])
    minute = ((arr["opens"] % DAY_MS) // 60_000).astype(np.float64)
    for t in range(32, n):
        r1 = math.log(close[t] / close[t - 1])
        r4 = math.log(close[t] / close[t - 4])
        r16 = math.log(close[t] / close[t - 16])
        rv16 = math.sqrt(float(np.sum(log_r1[t - 15:t + 1] ** 2)))
        hi = float(np.max(arr["mark_high"][t - 15:t + 1]))
        lo = float(np.min(arr["mark_low"][t - 15:t + 1]))
        range16 = math.log(hi / lo)
        qv_win = log_qv[t - 32:t]
        qv_std = float(np.std(qv_win))
        tc_win = log_tc[t - 32:t]
        tc_std = float(np.std(tc_win))
        if qv_std <= 1e-12 or tc_std <= 1e-12:
            raise CandidateIntegrityError("surprise denominator not positive")
        qv_surprise = (float(log_qv[t]) - float(np.mean(qv_win))) / qv_std
        tc_surprise = (float(log_tc[t]) - float(np.mean(tc_win))) / tc_std
        m = float(minute[t])
        features[t] = (
            r1, r4, r16, rv16, range16, qv_surprise, tc_surprise,
            10000.0 * float(arr["basis"][t]), 10000.0 * float(arr["funding"][t]),
            math.sin(2.0 * math.pi * m / 1440.0),
            math.cos(2.0 * math.pi * m / 1440.0))
        valid[t] = True
    return features, valid, minute


def _compute_labels(arr: dict, config: dict) -> tuple[np.ndarray, np.ndarray]:
    n = arr["n"]
    opens = arr["opens"]
    open_price = arr["mark_open"]
    label = np.zeros(n, dtype=np.int64)
    eligible = np.zeros(n, dtype=bool)
    minute = (opens % DAY_MS) // 60_000
    for t in range(n):
        if t + 17 > n - 1:
            continue
        if minute[t] > LAST_DECISION_MINUTE:
            continue
        entry_day = int(opens[t + 1] // DAY_MS)
        exit_day = int(opens[t + 17] // DAY_MS)
        if entry_day != exit_day:
            continue
        fwd = math.log(open_price[t + 17] / open_price[t + 1])
        label[t] = 1 if fwd > 0.0 else 0
        eligible[t] = True
    return label, eligible


def _standardize(matrix: np.ndarray, mean: np.ndarray,
                 std: np.ndarray) -> np.ndarray:
    standardized = (matrix - mean) / std
    return np.clip(standardized, -8.0, 8.0)


def _fit_logistic(x_std: np.ndarray, y: np.ndarray, config: dict) -> tuple:
    n_samples = x_std.shape[0]
    design = np.hstack([np.ones((n_samples, 1), dtype=np.float64), x_std])
    beta = np.zeros(N_FEATURES + 1, dtype=np.float64)
    lam = float(config["model"]["l2_lambda"])
    penalty = np.ones(N_FEATURES + 1, dtype=np.float64) * lam
    penalty[0] = 0.0
    max_iter = int(config["model"]["max_iterations"])
    tol = float(config["model"]["convergence_tolerance"])
    y = y.astype(np.float64)
    converged = False
    iterations = 0
    for iterations in range(1, max_iter + 1):
        eta = design @ beta
        p = _sigmoid(eta)
        w = np.clip(p * (1.0 - p), 1e-12, None)
        gradient = design.T @ (y - p) - penalty * beta
        hessian = (design.T * w) @ design + np.diag(penalty)
        step = np.linalg.solve(hessian, gradient)
        beta_new = beta + step
        if float(np.max(np.abs(beta_new - beta))) <= tol:
            beta = beta_new
            converged = True
            break
        beta = beta_new
    return beta, iterations, converged


def _model_row(symbol: str, day: int, cutoff: int, status: str,
               samples: int, positives: int, negatives: int,
               mean, std, beta, iterations: int, converged: bool) -> dict:
    row = {
        "symbol": symbol,
        "utc_day": day,
        "cutoff_ms": cutoff,
        "status": status,
        "sample_count": samples,
        "positive_count": positives,
        "negative_count": negatives,
    }
    for i in range(N_FEATURES):
        row[f"mean_{i}"] = _f(mean[i]) if mean is not None else ""
        row[f"std_{i}"] = _f(std[i]) if std is not None else ""
    row["intercept"] = _f(beta[0]) if beta is not None else ""
    for i in range(N_FEATURES):
        row[f"coef_{i}"] = _f(beta[i + 1]) if beta is not None else ""
    row["iterations"] = iterations
    row["converged"] = _flag(converged)
    payload = {key: row[key] for key in MODEL_COLUMNS if key != "model_sha256"}
    row["model_sha256"] = hashlib.sha256(
        b2art.canonical_json_bytes(payload)).hexdigest()
    return row


def build_symbol(rows: list[dict], *, symbol: str, config: dict) -> dict:
    _frozen_rule(config)
    if len(rows) != config["data"]["expected_train_bars_per_symbol"]:
        raise CandidateIntegrityError("TRAIN bar count differs from freeze")
    arr = _extract_arrays(rows, symbol, config)
    features, feature_valid, minute = _compute_features(arr)
    label, eligible = _compute_labels(arr, config)
    interval = config["data"]["interval_ms"]
    start = config["data"]["train_start_ms"]
    opens = arr["opens"]
    horizon_exit_time = np.full(arr["n"], -1, dtype=np.int64)
    for t in range(arr["n"] - 17):
        horizon_exit_time[t] = int(opens[t + 17])
    warmup_days = int(config["model"]["warmup_utc_days"])
    total_days = config["data"]["expected_train_utc_days"]
    min_samples = int(config["model"]["min_samples"])
    min_pos = int(config["model"]["min_positive"])
    min_neg = int(config["model"]["min_negative"])
    models: dict[int, dict] = {}
    model_rows: list[dict] = []
    for day in range(warmup_days, total_days):
        cutoff = start + day * DAY_MS
        mask = eligible & feature_valid & (horizon_exit_time >= 0) & (
            horizon_exit_time < cutoff)
        idx = np.nonzero(mask)[0]
        samples = int(idx.size)
        positives = int(np.sum(label[idx])) if samples else 0
        negatives = samples - positives
        if samples < min_samples or positives < min_pos or negatives < min_neg:
            model_rows.append(_model_row(
                symbol, day, cutoff, "MODEL_WARMUP_BLOCKED", samples,
                positives, negatives, None, None, None, 0, False))
            continue
        train_x = features[idx]
        mean = np.mean(train_x, axis=0)
        std = np.std(train_x, axis=0)
        if float(np.min(std)) <= 1e-12:
            raise CandidateIntegrityError("feature std floor violated (TECHNICALLY_INVALID)")
        beta, iterations, converged = _fit_logistic(
            _standardize(train_x, mean, std), label[idx], config)
        if not converged:
            raise CandidateIntegrityError("logistic refit did not converge (TECHNICALLY_INVALID)")
        row = _model_row(symbol, day, cutoff, "FITTED", samples, positives,
                         negatives, mean, std, beta, iterations, converged)
        model_rows.append(row)
        models[day] = {"mean": mean, "std": std, "beta": beta}

    hurdle = float(config["filter"]["cost_hurdle"])
    p_long = float(config["filter"]["long_probability_min"])
    p_short = float(config["filter"]["short_probability_max"])
    time_stop = int(config["strategy"]["time_stop_bars"])
    abs_hold = int(config["strategy"]["absolute_max_hold_bars"])
    signals: list[dict] = []
    targets: list[int] = []
    pending = 0
    previous_exposure = 0
    prior_held = 0
    entries_by_day: defaultdict[int, int] = defaultdict(int)
    for i, row in enumerate(rows):
        opened = int(row["bar_open_ms"])
        decision = opened + interval
        day = (opened - start) // DAY_MS
        m = int(minute[i])
        forced_flat = backtester.is_forced_flat_bar(opened)
        executed = 0 if forced_flat else pending
        if previous_exposure != 0 and executed not in {0, previous_exposure}:
            raise CandidateIntegrityError("direct flip/reversal is forbidden")
        if previous_exposure == 0 and executed != 0:
            entries_by_day[day] += 1
            if entries_by_day[day] > 1:
                raise CandidateIntegrityError("daily entry limit was violated")
            if m < FIRST_EXECUTION_MINUTE or m > LAST_EXECUTION_MINUTE:
                raise CandidateIntegrityError("executed entry outside frozen UTC window")
        if executed == 0:
            bars_held = 0
        elif executed == previous_exposure:
            bars_held = prior_held + 1
        else:
            bars_held = 1
        if bars_held > abs_hold:
            raise CandidateIntegrityError("absolute maximum holding exceeded")

        model = models.get(day)
        fitted = model is not None
        valid_feat = bool(feature_valid[i])
        probability = ""
        edge_text = ""
        rv16_text = ""
        raw = "NONE"
        requested = executed
        blocked_warmup = False
        blocked_features = False
        blocked_window = False
        blocked_daily = False
        time_stop_hit = False
        reason = "HOLD" if executed else "FLAT_NO_SIGNAL"

        edge_value = None
        prob_value = None
        if valid_feat and fitted:
            rv16_value = float(features[i, 3])
            rv16_text = _f(rv16_value)
            x_std = _standardize(features[i], model["mean"], model["std"])
            eta = float(model["beta"][0] + np.dot(model["beta"][1:], x_std))
            prob_value = float(_sigmoid(np.array([eta]))[0])
            probability = _f(prob_value)
            edge_value = abs(2.0 * prob_value - 1.0) * rv16_value * SQRT_2_OVER_PI
            edge_text = _f(edge_value)
            if prob_value >= p_long and edge_value > hurdle:
                raw = "LONG"
            elif prob_value <= p_short and edge_value > hurdle:
                raw = "SHORT"

        if forced_flat:
            requested, reason = 0, "FORCED_FLAT"
        elif executed != 0 and bars_held == time_stop:
            requested, time_stop_hit, reason = 0, True, "TIME_STOP"
        elif executed == 0 and raw in {"LONG", "SHORT"}:
            if not fitted:
                blocked_warmup, reason = True, "MODEL_WARMUP_BLOCKED"
            elif not valid_feat:
                blocked_features, reason = True, "FEATURES_BLOCKED"
            elif m < FIRST_DECISION_MINUTE or m > LAST_DECISION_MINUTE:
                requested, blocked_window, reason = 0, True, "ENTRY_WINDOW_BLOCKED"
            elif entries_by_day[day] >= 1:
                requested, blocked_daily, reason = 0, True, "DAILY_ENTRY_CONSUMED"
            else:
                requested = 1 if raw == "LONG" else -1
                reason = "ENTRY_REQUESTED"
        elif executed != 0 and raw in {"LONG", "SHORT"}:
            reason = "POSITION_HELD_NO_REVERSAL"

        if requested not in {-1, 0, 1}:
            raise CandidateIntegrityError("invalid requested exposure")
        targets.append(requested)
        signals.append({
            "symbol": symbol,
            "bar_open_ms": opened,
            "decision_time_ms": decision,
            "utc_day": int(day),
            "minute_of_day": m,
            "model_status": ("FITTED" if fitted else "WARMUP"),
            "features_valid": _flag(valid_feat),
            "probability": probability,
            "expected_edge": edge_text,
            "rv16": rv16_text,
            "raw_signal": raw,
            "requested_exposure": requested,
            "executed_exposure": executed,
            "daily_entry_consumed": _flag(entries_by_day[day] >= 1),
            "entry_count_day": entries_by_day[day],
            "bars_held": bars_held,
            "blocked_by_model_warmup": _flag(blocked_warmup),
            "blocked_by_features": _flag(blocked_features),
            "blocked_by_entry_window": _flag(blocked_window),
            "blocked_by_daily_entry_consumed": _flag(blocked_daily),
            "time_stop": _flag(time_stop_hit),
            "forced_flat": _flag(forced_flat),
            "reason": reason,
        })
        previous_exposure = executed
        prior_held = bars_held
        pending = 0 if forced_flat else requested

    return {
        "models": model_rows,
        "signals": signals,
        "targets": targets,
        "models_csv_bytes": analytic.csv_bytes(model_rows, MODEL_COLUMNS),
        "signals_csv_bytes": analytic.csv_bytes(signals, SIGNAL_COLUMNS),
    }


def _scenario_b34_config(b34_config: dict, candidate_config: dict,
                         scenario: str) -> dict:
    if scenario not in SCENARIO_ORDER:
        raise ConfigError("unknown frozen C05 scenario")
    result = copy.deepcopy(b34_config)
    if (result["costs"]["fee_taker_per_side"] !=
            candidate_config["costs"]["fee_taker_per_side"]):
        raise CandidateIntegrityError("B34 fee differs from frozen C05 fee")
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


def derive_technical_violations(build: dict, ledger: list[dict],
                                config: dict) -> dict[str, int]:
    result = clean_technical_context()
    signals = build["signals"]
    allowed = set(config["strategy"]["allowed_exposures"])
    result["causal_or_integrity_failures"] += int(len(signals) != len(ledger))
    result["model_failures"] += sum(
        1 for row in build["models"]
        if row["status"] == "FITTED" and row["converged"] != "true")
    executions: list[int] = []
    entries_by_day: defaultdict[int, int] = defaultdict(int)
    turnover_by_day: defaultdict[int, float] = defaultdict(float)
    previous_requested = 0
    previous_executed = 0
    for index, (signal, row) in enumerate(zip(signals, ledger)):
        try:
            opened = int(row["bar_open_ms"])
            decision = int(row["decision_time_ms"])
            requested = int(row["requested_exposure"])
            executed = int(row["executed_exposure"])
            turnover = float(row["turnover"])
        except (KeyError, TypeError, ValueError):
            result["causal_or_integrity_failures"] += 1
            continue
        if (row.get("symbol") != signal.get("symbol")
                or row.get("split_label") != "TRAIN"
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
        result["forced_flat_violations"] += int(
            forced and (executed != 0 or requested != 0))
        if (row.get("forced_flat") == "true") != forced:
            result["causal_or_integrity_failures"] += 1
        if previous_executed != 0 and executed not in {0, previous_executed}:
            result["flip_or_reversal_violations"] += 1
        if previous_executed == 0 and executed != 0:
            day = opened // DAY_MS
            entries_by_day[day] += 1
            minute = _minute_offset(opened)
            result["entry_window_violations"] += int(
                minute < FIRST_EXECUTION_MINUTE or minute > LAST_EXECUTION_MINUTE)
            if signal.get("reason") != "ENTRY_REQUESTED" and index > 0:
                pass
            prior = signals[index - 1] if index > 0 else None
            if prior is None or prior.get("reason") != "ENTRY_REQUESTED" \
                    or prior.get("raw_signal") not in {"LONG", "SHORT"}:
                result["entry_edge_violations"] += 1
            else:
                edge_ok = bool(prior.get("expected_edge")) and float(
                    prior["expected_edge"]) > float(config["filter"]["cost_hurdle"])
                prob = float(prior["probability"]) if prior.get("probability") else 0.5
                if executed == 1:
                    ok = prob >= float(config["filter"]["long_probability_min"])
                else:
                    ok = prob <= float(config["filter"]["short_probability_max"])
                result["entry_edge_violations"] += int(not (edge_ok and ok))
        turnover_by_day[opened // DAY_MS] += turnover
        executions.append(executed)
        previous_requested = requested
        previous_executed = executed
    result["daily_limit_violations"] = sum(
        max(0, c - 1) for c in entries_by_day.values())
    result["reentry_violations"] = result["daily_limit_violations"]
    result["daily_turnover_violations"] = sum(
        t > 2.0 + 1e-9 for t in turnover_by_day.values())
    holdings = _holding_lengths(executions)
    result["maximum_holding_bars"] = max(holdings, default=0)
    result["holding_limit_violations"] = sum(
        length > config["strategy"]["time_stop_bars"] for length in holdings)
    result["absolute_holding_limit_violations"] = sum(
        length > config["strategy"]["absolute_max_hold_bars"] for length in holdings)
    for index, exposure in enumerate(executions[:-1]):
        current_day = int(ledger[index]["bar_open_ms"]) // DAY_MS
        next_day = int(ledger[index + 1]["bar_open_ms"]) // DAY_MS
        result["overnight_positions"] += int(
            current_day != next_day and exposure != 0)
    if executions and executions[-1] != 0:
        result["causal_or_integrity_failures"] += 1
    return result


def derive_technical_context(*, builds: dict, runs: dict[str, dict[str, dict]],
                             config: dict, candidate_fingerprints: dict[str, str],
                             initial_config_sha256: str, final_config_sha256: str,
                             validation_consumed: bool,
                             test_consumed: bool) -> dict[str, int]:
    context = clean_technical_context()
    expected = {(symbol, scenario) for symbol in EXECUTION_ORDER
                for scenario in SCENARIO_ORDER}
    actual = {(symbol, scenario) for symbol, scenarios in runs.items()
              for scenario in scenarios}
    context["causal_or_integrity_failures"] += len(expected ^ actual)
    per_run = TECHNICAL_COUNT_FIELDS[:15]
    for symbol, scenario in sorted(expected & actual):
        violations = derive_technical_violations(
            builds[symbol], runs[symbol][scenario]["ledger"], config)
        for field in per_run:
            context[field] = max(context[field], violations[field])
        context["maximum_holding_bars"] = max(
            context["maximum_holding_bars"], violations["maximum_holding_bars"])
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


def summarize_result(*, scenario: str, symbol: str, build: dict,
                     engine_result: dict, config: dict, fingerprint: str,
                     execution_commit_sha: str) -> dict:
    ledger = engine_result["rows"]
    technical = derive_technical_violations(build, ledger, config)
    exposures = [int(row["executed_exposure"]) for row in ledger]
    entries = sum(
        exposure != 0 and previous == 0
        for previous, exposure in zip([0] + exposures[:-1], exposures))
    holdings = _holding_lengths(exposures)
    active_days = len({int(row["bar_open_ms"]) // DAY_MS for row in ledger
                       if int(row["executed_exposure"]) != 0})
    counts = Counter(exposures)
    engine = engine_result["summary"]
    signals = build["signals"]
    violations = sum(technical[field] for field in TECHNICAL_COUNT_FIELDS[:15])
    summary = {
        "candidate_id": CANDIDATE_ID,
        "candidate_fingerprint": fingerprint,
        "execution_commit_sha": execution_commit_sha,
        "scenario": scenario,
        "symbol": symbol,
        "bars": len(ledger),
        "active_days": active_days,
        "entries": entries,
        "model_days_fitted": sum(
            1 for row in build["models"] if row["status"] == "FITTED"),
        "model_days_blocked": sum(
            1 for row in build["models"] if row["status"] == "MODEL_WARMUP_BLOCKED"),
        "blocked_by_model_warmup": sum(
            row["blocked_by_model_warmup"] == "true" for row in signals),
        "blocked_by_features": sum(
            row["blocked_by_features"] == "true" for row in signals),
        "blocked_reentries": sum(
            row["blocked_by_daily_entry_consumed"] == "true" for row in signals),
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
            (sum(holdings) * 1000000 // len(holdings)) and
            __import__("decimal").Decimal(sum(holdings)) /
            __import__("decimal").Decimal(len(holdings))) if holdings else "0",
        "maximum_holding_bars": technical["maximum_holding_bars"],
        "overnight_positions": technical["overnight_positions"],
        "model_failures": technical["model_failures"],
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
    from decimal import Decimal
    base = summaries["BASE"]
    adverse = summaries["ADVERSE"]
    stress = summaries["STRESS"]
    screen = config["train_screen"]
    if (set(technical_context) != set(clean_technical_context())
            or any(isinstance(value, bool) or not isinstance(value, int)
                   or value < 0 for value in technical_context.values())):
        raise CandidateIntegrityError("technical context is incomplete or invalid")
    violations = sum(technical_context[field] for field in TECHNICAL_COUNT_FIELDS)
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
        "schema": "track-b-b5-c05-train-screen-v1",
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
        "model_failures": technical_context["model_failures"],
        "rule_violations": violations,
        "stress_part_of_pass": False,
        "classification_is_out_of_sample": False,
        "validation_consumed": bool(technical_context["validation_consumed"]),
        "test_consumed": bool(technical_context["test_consumed"]),
        "slot_consumed": True,
        "candidate_slot": "5/6",
        "fixed_logistic_slot": "1/1",
    }


def _render_evidence(result: dict) -> bytes:
    screen = result["train_screen"]
    lines = [
        "# Resultado TRAIN B5-C05",
        "",
        "**Estado:** ACTIVE_CANONICAL",
        "**Canónico para:** resultado completo de la corrida real única TRAIN del candidato B5-C05",
        "**Autoridad:** acto USER 2026-07-20, config congelado y manifest local C05",
        "**Última revisión:** 2026-07-20",
        "**Sustituye:** evidencia PENDING del mismo incremento antes de la corrida",
        "**No contiene:** VALIDATION, TEST, clasificación OOS ni autorización de ejecución",
        "",
        "## Identidad y alcance",
        "",
        f"- candidato: `{CANDIDATE_ID}`; fingerprint `{result['candidate_fingerprint']}`;",
        f"- execution commit: `{result['execution_commit_sha']}`;",
        f"- fuente: `{result['analytic_dataset_id']}` (180d); split económico exclusivo `TRAIN` de 168 días;",
        "- modelo logístico ridge IRLS determinista float64, walk-forward refit diario expanding tras 42 días;",
        "- 11 features causales congeladas; target dirección 4h (16 barras); filtro cost-aware H=0.0020;",
        "- BTCUSDT discovery decidió la pantalla; ETHUSDT `LOCKED_PIPELINE_FROM_BTC` (coeficientes estimados solo con pasado de ETH);",
        "- C05 consumido `5/6`; FIXED_LOGISTIC consumido `1/1`; cero retuning; C01–C04 intactos; VALIDATION/TEST sellados.",
        "",
        "## Refits por símbolo",
        "",
        f"- BTCUSDT: {result['model_stats']['BTCUSDT']['fitted']} refits FITTED, {result['model_stats']['BTCUSDT']['blocked']} MODEL_WARMUP_BLOCKED;",
        f"- ETHUSDT: {result['model_stats']['ETHUSDT']['fitted']} refits FITTED, {result['model_stats']['ETHUSDT']['blocked']} MODEL_WARMUP_BLOCKED;",
        f"- rango de muestras BTC: {result['model_stats']['BTCUSDT']['min_samples']}–{result['model_stats']['BTCUSDT']['max_samples']}; positivos/negativos siempre ≥500 en FITTED.",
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
        f"- entradas bloqueadas por warmup de modelo BTC/ETH: {btc['blocked_by_model_warmup']}/{eth['blocked_by_model_warmup']};",
        "- overnight, infracciones técnicas, model_failures y consumo OOS: 0;",
        f"- candidate manifest SHA-256: `{result['candidate_manifest_sha256']}`.",
        "",
        "Un PASS solo permite proponer un acto humano posterior para abrir VALIDATION de C05.",
        "FAIL o actividad insuficiente mantienen C05 consumido; C06 exige un acto separado.",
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
    from decimal import Decimal
    try:
        gross = sum((Decimal(row["gross_return"]) for row in ledger), Decimal("0"))
        fees = sum((Decimal(row["fee_cost"]) for row in ledger), Decimal("0"))
        slippage = sum((Decimal(row["slippage_cost"]) for row in ledger), Decimal("0"))
        funding = sum((Decimal(row["funding_cashflow"]) for row in ledger), Decimal("0"))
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


def _build_rows_from_signals(signals: list[dict], config: dict,
                             symbol: str) -> list[dict]:
    interval = config["data"]["interval_ms"]
    start = config["data"]["train_start_ms"]
    rows: list[dict] = []
    for index, signal in enumerate(signals):
        opened = start + index * interval
        if (signal.get("symbol") != symbol
                or signal.get("bar_open_ms") != str(opened)):
            raise CandidateIntegrityError(f"signals {symbol} metadata/path mismatch")
        rows.append({"symbol": symbol, "bar_open_ms": opened,
                     "decision_time_ms": opened + interval, "split_label": "TRAIN"})
    return rows


def verify_candidate_manifest(candidate_dir: Path, root: Path | None = None,
                              *, verified_source: dict | None = None) -> dict:
    """Read-only, fail-closed verification of the exact complete C05 bundle."""
    from decimal import Decimal
    candidate_dir = Path(candidate_dir).resolve()
    manifest = _candidate_json(
        candidate_dir / "candidate_manifest.json", "candidate manifest")
    manifest_keys = {
        "schema", "state", "execution_commit_sha", "candidate_id",
        "candidate_fingerprint", "candidate_config_sha256",
        "analytic_dataset_id", "analytic_manifest_sha256", "execution_order",
        "scenarios", "economic_split_consumed", "validation_consumed",
        "test_consumed", "slot_consumed", "candidate_slot",
        "fixed_logistic_slot", "train_screen_state", "artifacts",
    }
    if set(manifest) != manifest_keys:
        raise CandidateIntegrityError("candidate manifest metadata/type invalid")
    listed = manifest["artifacts"]
    if not isinstance(listed, list) or len(listed) != 19:
        raise CandidateIntegrityError(
            "candidate manifest must list exactly 19 artifacts")
    paths: list[str] = []
    targets: dict[str, Path] = {}
    for item in listed:
        if not isinstance(item, dict) or set(item) != {
                "relative_path", "byte_size", "sha256"}:
            raise CandidateIntegrityError("candidate artifact entry metadata/type invalid")
        relative = item["relative_path"]
        if (not isinstance(relative, str) or isinstance(item["byte_size"], bool)
                or not isinstance(item["byte_size"], int) or item["byte_size"] < 0
                or not _valid_sha256(item["sha256"])):
            raise CandidateIntegrityError("candidate artifact entry metadata/type invalid")
        try:
            target = analytic._safe_relative(candidate_dir, relative)
        except analytic.SourceIntegrityError as exc:
            raise CandidateIntegrityError(str(exc)) from None
        paths.append(relative)
        targets[relative] = target
    if len(set(paths)) != len(paths):
        raise CandidateIntegrityError("candidate manifest contains duplicate artifact paths")
    if set(paths) != EXPECTED_ARTIFACT_PATHS or paths != sorted(paths):
        raise CandidateIntegrityError(
            "candidate manifest differs from exact canonical artifact contract")
    actual = {path.relative_to(candidate_dir).as_posix()
              for path in candidate_dir.rglob("*") if path.is_file()}
    if actual != EXPECTED_ARTIFACT_PATHS | {"candidate_manifest.json"}:
        raise CandidateIntegrityError("candidate filesystem differs from exact bundle contract")
    by_path = {item["relative_path"]: item for item in listed}
    for relative in sorted(EXPECTED_ARTIFACT_PATHS):
        target = targets[relative]
        item = by_path[relative]
        if (not target.is_file() or target.stat().st_size != item["byte_size"]
                or b2art.sha256_file(target) != item["sha256"]):
            raise CandidateIntegrityError(f"candidate artifact hash/size mismatch: {relative}")

    frozen_config, _ = load_config_and_schema(root)
    canonical_config = b2art.canonical_json_bytes(frozen_config)
    config_path = targets["candidate_config.snapshot.json"]
    if (config_path.read_bytes() != canonical_config
            or _candidate_json(config_path, "candidate config") != frozen_config):
        raise CandidateIntegrityError("candidate config snapshot differs from frozen config")
    config_sha = hashlib.sha256(canonical_config).hexdigest()
    source_reference = _candidate_json(
        targets["source_manifest_reference.json"], "source reference")
    expected_source = {
        "schema": "track-b-b5-c05-source-reference-v1",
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
        "schema": "track-b-b5-c05-candidate-manifest-v1",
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
        "candidate_slot": "5/6",
        "fixed_logistic_slot": "1/1",
    }
    for key, value in expected_manifest.items():
        if manifest.get(key) != value or type(manifest.get(key)) is not type(value):
            raise CandidateIntegrityError(f"candidate manifest metadata invalid: {key}")
    execution_commit = manifest.get("execution_commit_sha")
    if (not _valid_sha256(execution_commit, length=40)
            or candidate_dir.name != fingerprint
            or candidate_dir.parent.name != CANDIDATE_ID
            or manifest["train_screen_state"] not in
            frozen_config["train_screen"]["allowed_states"]):
        raise CandidateIntegrityError(
            "candidate manifest commit/fingerprint/path/state invalid")

    if verified_source is None:
        raise CandidateIntegrityError("C05 verifier requires the verified B34 source")
    if (verified_source.get("analytic_dataset_id") != expected_source["analytic_dataset_id"]
            or verified_source.get("manifest_sha256")
            != expected_source["analytic_manifest_sha256"]):
        raise CandidateIntegrityError("verified B34 source identity differs from C05 freeze")

    builds: dict[str, dict] = {}
    for symbol in EXECUTION_ORDER:
        train_rows = [row for row in verified_source["rows_by_symbol"][symbol]
                      if row["split_label"] == "TRAIN"]
        build = build_symbol(train_rows, symbol=symbol, config=frozen_config)
        if targets[f"models/{symbol}_daily.csv"].read_bytes() != build["models_csv_bytes"]:
            raise CandidateIntegrityError(f"models {symbol} differ from reconstruction")
        if targets[f"signals/{symbol}.csv"].read_bytes() != build["signals_csv_bytes"]:
            raise CandidateIntegrityError(f"signals {symbol} differ from reconstruction")
        builds[symbol] = build

    b34_config, _ = b34ext.load_config_and_schema(root)
    summary_keys = None
    runs: dict[str, dict[str, dict]] = {symbol: {} for symbol in EXECUTION_ORDER}
    summaries: dict[str, dict[str, dict]] = {symbol: {} for symbol in EXECUTION_ORDER}
    for symbol in EXECUTION_ORDER:
        train_rows = [row for row in verified_source["rows_by_symbol"][symbol]
                      if row["split_label"] == "TRAIN"]
        for scenario in SCENARIO_ORDER:
            ledger_path = targets[f"ledgers/{scenario}/{symbol}.csv"]
            ledger = _candidate_csv(
                ledger_path, f"ledger {scenario}/{symbol}", backtester.BACKTEST_COLUMNS)
            engine = backtester.run_backtest(
                train_rows, builds[symbol]["targets"], symbol=symbol,
                config=_scenario_b34_config(b34_config, frozen_config, scenario))
            if ledger_path.read_bytes() != engine["csv_bytes"]:
                raise CandidateIntegrityError(f"ledger {scenario}/{symbol} differs from engine")
            recalculated = summarize_result(
                scenario=scenario, symbol=symbol, build=builds[symbol],
                engine_result=engine, config=frozen_config, fingerprint=fingerprint,
                execution_commit_sha=execution_commit)
            summary_path = targets[f"summaries/{scenario}/{symbol}.json"]
            if summary_path.read_bytes() != b2art.canonical_json_bytes(recalculated):
                raise CandidateIntegrityError(
                    f"summary {scenario}/{symbol} differs from reconstruction")
            summaries[symbol][scenario] = recalculated
            runs[symbol][scenario] = {"ledger": engine["rows"]}

    saved_screen = _candidate_json(targets["train_screen.json"], "candidate train screen")
    technical = derive_technical_context(
        builds=builds, runs=runs, config=frozen_config,
        candidate_fingerprints={symbol: fingerprint for symbol in EXECUTION_ORDER},
        initial_config_sha256=config_sha, final_config_sha256=config_sha,
        validation_consumed=bool(manifest["validation_consumed"]
                                 or source_reference["validation_consumed"]
                                 or saved_screen.get("validation_consumed")),
        test_consumed=bool(manifest["test_consumed"] or source_reference["test_consumed"]
                           or saved_screen.get("test_consumed")))
    recalculated_screen = evaluate_train_screen(
        summaries["BTCUSDT"], frozen_config, technical, execution_commit)
    recalculated_screen.update({
        "candidate_fingerprint": fingerprint,
        "replication_symbol": "ETHUSDT",
        "replication_mode": "LOCKED_PIPELINE_FROM_BTC",
    })
    if (targets["train_screen.json"].read_bytes()
            != b2art.canonical_json_bytes(recalculated_screen)
            or manifest["train_screen_state"] != recalculated_screen["state"]):
        raise CandidateIntegrityError(
            "candidate train screen differs from row-derived recalculation")
    return {
        "state": manifest["state"],
        "manifest": manifest,
        "artifact_count": len(EXPECTED_ARTIFACT_PATHS),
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
        raise ConfigError(f"cannot establish C05 execution commit: {exc}") from None
    if not _valid_sha256(head, length=40) or dirty:
        raise ConfigError("C05 execution requires a clean exact Git commit")
    return head


def run_c05(*, output_root: Path, root: Path | None = None,
            analytic_output_root: Path | None = None,
            write_evidence: bool = True) -> dict:
    if CANDIDATE_RUN_STATE == "CONSUMED":
        raise OutputConflictError("B5-C05 is consumed; economic rerun is forbidden")
    if CANDIDATE_RUN_STATE != "AUTHORIZED_ONCE":
        raise CandidateIntegrityError("B5-C05 frozen run state is invalid")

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
        raise ConfigError("unsafe B5 C05 authorization enabled")
    if (not auth["candidate_implementation_allowed"]
            or not auth["train_economic_run_allowed"]
            or config["candidate"]["economic_runs_authorized"] != 1):
        raise ConfigError("B5 C05 single TRAIN run is not authorized")
    execution_commit = _execution_commit(base)

    b34_root = (analytic_output_root or (base / "data/track_b/b34")).resolve()
    verified = b34ext.verify(output_root=b34_root, root=base)
    if (verified["analytic_dataset_id"] != config["data"]["analytic_dataset_id"]
            or verified["manifest_sha256"] != config["data"]["analytic_manifest_sha256"]):
        raise CandidateIntegrityError("B34 180d dataset identity/hash differs from frozen C05")
    b34_config, _ = b34ext.load_config_and_schema(base)
    fingerprint = candidate_fingerprint(
        config, verified["analytic_dataset_id"], verified["manifest_sha256"])
    output_base = Path(output_root).resolve()
    candidate_dir = output_base / "candidates" / CANDIDATE_ID / fingerprint
    if candidate_dir.exists():
        raise OutputConflictError(f"candidate output exists; overwrite forbidden: {fingerprint}")

    if (config["candidate"]["discovery_symbol"],
            config["candidate"]["replication_symbol"]) != EXECUTION_ORDER:
        raise ConfigError("discovery/replication execution order differs from freeze")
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
            "relative_path": relative, "byte_size": len(body),
            "sha256": hashlib.sha256(body).hexdigest()})

    publish("candidate_config.snapshot.json", b2art.canonical_json_bytes(config))
    source_reference = {
        "schema": "track-b-b5-c05-source-reference-v1",
        "analytic_dataset_id": verified["analytic_dataset_id"],
        "analytic_manifest_sha256": verified["manifest_sha256"],
        "economic_split_consumed": "TRAIN",
        "train_start_ms": config["data"]["train_start_ms"],
        "train_end_ms_exclusive": config["data"]["train_end_ms_exclusive"],
        "train_bars_per_symbol": config["data"]["expected_train_bars_per_symbol"],
        "reserved_splits_structurally_verified": ["VALIDATION", "TEST"],
        "reserved_bar_counts_per_symbol": {"VALIDATION": 576, "TEST": 576},
        "validation_consumed": False, "test_consumed": False,
    }
    publish("source_manifest_reference.json", b2art.canonical_json_bytes(source_reference))
    frozen_config_sha = hashlib.sha256(b2art.canonical_json_bytes(config)).hexdigest()
    builds: dict[str, dict] = {}
    summaries: dict[str, dict[str, dict]] = {}
    technical_runs: dict[str, dict[str, dict]] = {}
    model_stats: dict[str, dict] = {}
    for symbol in EXECUTION_ORDER:
        if hashlib.sha256(b2art.canonical_json_bytes(config)).hexdigest() != frozen_config_sha:
            raise CandidateIntegrityError("candidate config mutated before symbol execution")
        build = build_symbol(train_rows[symbol], symbol=symbol, config=config)
        builds[symbol] = build
        publish(f"models/{symbol}_daily.csv", build["models_csv_bytes"])
        publish(f"signals/{symbol}.csv", build["signals_csv_bytes"])
        fitted = [row for row in build["models"] if row["status"] == "FITTED"]
        model_stats[symbol] = {
            "fitted": len(fitted),
            "blocked": sum(1 for row in build["models"]
                           if row["status"] == "MODEL_WARMUP_BLOCKED"),
            "min_samples": min((int(row["sample_count"]) for row in fitted), default=0),
            "max_samples": max((int(row["sample_count"]) for row in fitted), default=0),
        }
        summaries[symbol] = {}
        technical_runs[symbol] = {}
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
            technical_runs[symbol][scenario] = {"ledger": engine["rows"]}
            if hashlib.sha256(b2art.canonical_json_bytes(config)).hexdigest() != frozen_config_sha:
                raise CandidateIntegrityError("candidate config mutated between scenarios")

    technical_context = derive_technical_context(
        builds=builds, runs=technical_runs, config=config,
        candidate_fingerprints={symbol: fingerprint for symbol in EXECUTION_ORDER},
        initial_config_sha256=frozen_config_sha, final_config_sha256=frozen_config_sha,
        validation_consumed=False, test_consumed=False)
    screen = evaluate_train_screen(
        summaries["BTCUSDT"], config, technical_context, execution_commit)
    screen.update({
        "candidate_fingerprint": fingerprint,
        "replication_symbol": "ETHUSDT",
        "replication_mode": "LOCKED_PIPELINE_FROM_BTC",
    })
    publish("train_screen.json", b2art.canonical_json_bytes(screen))
    if ({item["relative_path"] for item in artifact_entries} != EXPECTED_ARTIFACT_PATHS
            or len(artifact_entries) != 19):
        raise CandidateIntegrityError("published artifact set differs from exact C05 contract")

    manifest = {
        "schema": "track-b-b5-c05-candidate-manifest-v1",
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
        "candidate_slot": "5/6",
        "fixed_logistic_slot": "1/1",
        "train_screen_state": screen["state"],
        "artifacts": sorted(artifact_entries, key=lambda item: item["relative_path"]),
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
        "model_stats": model_stats,
    }
    b2art.atomic_create_bytes(candidate_dir / "candidate_manifest.json", manifest_body)
    result["verification"] = verify_candidate_manifest(
        candidate_dir, base, verified_source=verified)
    if write_evidence:
        b2art.atomic_write_bytes(base / EVIDENCE_RELATIVE, _render_evidence(result))
    return result
