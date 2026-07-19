"""Deterministic one-bar-lag engineering backtester for B34 analytic bars."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

from b2data import artifacts as b2art

from . import analytic


BACKTEST_COLUMNS = [
    "symbol", "bar_open_ms", "decision_time_ms", "requested_exposure",
    "executed_exposure", "previous_exposure", "turnover", "gross_return",
    "fee_cost", "slippage_cost", "funding_cashflow", "net_return", "equity",
    "forced_flat", "split_label",
]

DAY_MS = 86_400_000
FLAT_BAR_OPEN_OFFSET_MS = (23 * 60 + 45) * 60_000


class BacktestError(analytic.B34Error):
    pass


def _target_values(targets, rows: list[dict]) -> list[int]:
    if isinstance(targets, dict):
        values = []
        expected_keys = {int(row["decision_time_ms"]) for row in rows}
        if set(targets) != expected_keys:
            raise BacktestError("target decision set differs from analytic bars")
        for row in rows:
            values.append(targets[int(row["decision_time_ms"])])
        return values
    values = list(targets)
    if len(values) != len(rows):
        raise BacktestError("target exposure count differs from analytic bars")
    return values


def _validate_exposure(value, allowed: set[int]) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value not in allowed:
        raise BacktestError(f"invalid target exposure: {value!r}")
    return value


def _events(row: dict) -> list[tuple[int, Decimal]]:
    try:
        raw = json.loads(row["funding_events"])
    except (KeyError, TypeError, ValueError):
        raise BacktestError("funding_events is invalid JSON") from None
    if not isinstance(raw, list) or len(raw) != int(row["funding_event_count"]):
        raise BacktestError("funding event count mismatch")
    events: list[tuple[int, Decimal]] = []
    prior: int | None = None
    bar_open = int(row["bar_open_ms"])
    decision = int(row["decision_time_ms"])
    for item in raw:
        if not isinstance(item, list) or len(item) != 2 or not isinstance(item[0], int):
            raise BacktestError("funding event entry invalid")
        timestamp = item[0]
        rate = analytic._decimal(item[1], "funding rate")
        if not bar_open <= timestamp < decision:
            raise BacktestError("funding event outside bar interval")
        if prior is not None and timestamp <= prior:
            raise BacktestError("funding events not strictly ordered")
        prior = timestamp
        events.append((timestamp, rate))
    return events


def is_forced_flat_bar(bar_open_ms: int) -> bool:
    return bar_open_ms % DAY_MS == FLAT_BAR_OPEN_OFFSET_MS


def run_backtest(rows: list[dict], targets, *, symbol: str, config: dict) -> dict:
    if not rows:
        raise BacktestError("backtest requires at least one bar")
    execution = config["execution"]
    if (execution["execution_lag_bars"] != 1
            or execution["same_bar_execution_allowed"]
            or execution["lookahead_allowed"]
            or execution["overnight_allowed"]
            or not execution["force_flat_daily"]):
        raise BacktestError("unsafe execution configuration")
    allowed = set(execution["allowed_exposures"])
    values = [_validate_exposure(value, allowed) for value in _target_values(targets, rows)]
    fee_rate = analytic._decimal(config["costs"]["fee_taker_per_side"], "fee", nonnegative=True)
    slippage_rate = Decimal(config["costs"]["residual_slippage_bps_per_side"][symbol]) / Decimal("10000")
    previous_exposure = 0
    pending_exposure = 0
    equity = Decimal("1")
    peak = equity
    max_drawdown = Decimal("0")
    output: list[dict] = []
    gross_sum = Decimal("0")
    fee_sum = Decimal("0")
    slippage_sum = Decimal("0")
    funding_sum = Decimal("0")
    net_sum = Decimal("0")
    turnover_sum = Decimal("0")
    position_changes = 0
    overnight_positions = 0
    exposure_sum = Decimal("0")
    bars_by_exposure: Counter[int] = Counter()
    prior_open: int | None = None

    for index, (row, requested) in enumerate(zip(rows, values)):
        if row["symbol"] != symbol:
            raise BacktestError("mixed symbol rows")
        bar_open = int(row["bar_open_ms"])
        decision_time = int(row["decision_time_ms"])
        if decision_time != bar_open + config["interval_ms"]:
            raise BacktestError("decision timestamp incompatible")
        if prior_open is not None and bar_open != prior_open + config["interval_ms"]:
            raise BacktestError("backtest rows are not contiguous/ordered")
        prior_open = bar_open
        forced_flat = is_forced_flat_bar(bar_open)
        executed = 0 if forced_flat else pending_exposure
        turnover = Decimal(abs(executed - previous_exposure))
        fee_cost = turnover * fee_rate
        slippage_cost = turnover * slippage_rate
        mark_open = analytic._decimal(row["mark_open"], "mark_open", positive=True)
        mark_close = analytic._decimal(row["mark_close"], "mark_close", positive=True)
        gross_return = Decimal(executed) * (mark_close / mark_open - Decimal("1"))
        funding_cashflow = Decimal("0")
        for event_time, rate in _events(row):
            held = previous_exposure if event_time == bar_open else executed
            funding_cashflow += -Decimal(held) * rate
        net_return = gross_return - fee_cost - slippage_cost + funding_cashflow
        for label, value in (("gross", gross_return), ("fee", fee_cost),
                             ("slippage", slippage_cost), ("funding", funding_cashflow),
                             ("net", net_return)):
            if not value.is_finite():
                raise BacktestError(f"non-finite {label} return")
        equity *= Decimal("1") + net_return
        if not equity.is_finite() or equity <= 0:
            raise BacktestError("equity is non-finite or non-positive")
        peak = max(peak, equity)
        max_drawdown = max(max_drawdown, (peak - equity) / peak)
        if turnover:
            position_changes += 1
        if forced_flat and executed != 0:
            raise BacktestError("forced-flat bar retained exposure")
        if forced_flat and previous_exposure != 0 and executed == 0:
            pass
        if index + 1 < len(rows):
            next_open = int(rows[index + 1]["bar_open_ms"])
            if next_open // DAY_MS != bar_open // DAY_MS and executed != 0:
                overnight_positions += 1
        output.append({
            "symbol": symbol,
            "bar_open_ms": bar_open,
            "decision_time_ms": decision_time,
            "requested_exposure": requested,
            "executed_exposure": executed,
            "previous_exposure": previous_exposure,
            "turnover": analytic.decimal_text(turnover),
            "gross_return": analytic.decimal_text(gross_return),
            "fee_cost": analytic.decimal_text(fee_cost),
            "slippage_cost": analytic.decimal_text(slippage_cost),
            "funding_cashflow": analytic.decimal_text(funding_cashflow),
            "net_return": analytic.decimal_text(net_return),
            "equity": analytic.decimal_text(equity),
            "forced_flat": "true" if forced_flat else "false",
            "split_label": row["split_label"],
        })
        gross_sum += gross_return
        fee_sum += fee_cost
        slippage_sum += slippage_cost
        funding_sum += funding_cashflow
        net_sum += net_return
        turnover_sum += turnover
        exposure_sum += abs(Decimal(executed))
        bars_by_exposure[executed] += 1
        previous_exposure = executed
        pending_exposure = 0 if forced_flat else requested

    if previous_exposure != 0:
        raise BacktestError("backtest does not terminate flat")
    if overnight_positions:
        raise BacktestError("overnight position detected")
    body = analytic.csv_bytes(output, BACKTEST_COLUMNS)
    summary = {
        "symbol": symbol,
        "split_label": rows[0]["split_label"],
        "bar_count": len(output),
        "total_return_gross": analytic.decimal_text(gross_sum),
        "total_fees": analytic.decimal_text(fee_sum),
        "total_slippage": analytic.decimal_text(slippage_sum),
        "funding_net": analytic.decimal_text(funding_sum),
        "sum_net_return": analytic.decimal_text(net_sum),
        "total_return_net": analytic.decimal_text(equity - Decimal("1")),
        "final_equity": analytic.decimal_text(equity),
        "position_changes": position_changes,
        "turnover": analytic.decimal_text(turnover_sum),
        "mean_absolute_exposure": analytic.decimal_text(exposure_sum / Decimal(len(output))),
        "max_drawdown": analytic.decimal_text(max_drawdown),
        "bars_long": bars_by_exposure[1],
        "bars_short": bars_by_exposure[-1],
        "bars_flat": bars_by_exposure[0],
        "overnight_positions": overnight_positions,
        "first_decision_time_ms": int(rows[0]["decision_time_ms"]),
        "last_decision_time_ms": int(rows[-1]["decision_time_ms"]),
        "determinism_sha256": hashlib.sha256(body).hexdigest(),
    }
    return {"rows": output, "csv_bytes": body, "summary": summary}


def benchmark_targets(name: str, rows: list[dict]) -> list[int]:
    if name == "FLAT":
        return [0] * len(rows)
    if name == "LONG_INTRADAY":
        return [1] * len(rows)
    raise BacktestError(f"real benchmark is not authorized: {name}")


def run_engineering_benchmarks(*, output_root: Path, root: Path | None = None) -> dict:
    base = (root or analytic.repo_root()).resolve()
    config, _ = analytic.load_config_and_schema(base)
    if config["benchmarks"]["economic_split"] != "TRAIN":
        raise BacktestError("engineering benchmarks may consume TRAIN only")
    if config["authorizations"]["out_of_sample_consumption_allowed"]:
        raise BacktestError("out-of-sample consumption must remain disabled")
    verified = analytic.verify_analytic_dataset(output_root=output_root, root=base)
    dataset_id = verified["analytic_dataset_id"]
    benchmark_dir = Path(output_root).resolve() / "benchmarks" / dataset_id
    if benchmark_dir.exists():
        raise analytic.OutputConflictError(
            f"benchmark output exists; overwrite forbidden: {dataset_id}")
    benchmark_dir.mkdir(parents=True, exist_ok=False)
    artifact_entries: list[dict] = []
    summaries: dict[str, dict] = {}

    def publish(relative: str, body: bytes) -> None:
        target = analytic._safe_relative(benchmark_dir, relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        b2art.atomic_create_bytes(target, body)
        artifact_entries.append({
            "relative_path": relative,
            "byte_size": len(body),
            "sha256": hashlib.sha256(body).hexdigest(),
        })

    for name in config["benchmarks"]["real_allowed"]:
        per_symbol = {}
        for symbol in config["symbols"]:
            rows = [row for row in verified["rows_by_symbol"][symbol]
                    if row["split_label"] == "TRAIN"]
            if len(rows) != 1728:
                raise BacktestError(f"TRAIN count is not exact for {symbol}")
            result = run_backtest(rows, benchmark_targets(name, rows), symbol=symbol, config=config)
            if name == "FLAT" and not (
                    result["summary"]["total_return_gross"] == "0"
                    and result["summary"]["total_fees"] == "0"
                    and result["summary"]["total_slippage"] == "0"
                    and result["summary"]["funding_net"] == "0"
                    and result["summary"]["total_return_net"] == "0"
                    and result["summary"]["final_equity"] == "1"):
                raise BacktestError(f"FLAT identity failed for {symbol}")
            if result["summary"]["overnight_positions"] != 0:
                raise BacktestError(f"overnight invariant failed for {name}/{symbol}")
            publish(f"{name}/{symbol}.csv", result["csv_bytes"])
            per_symbol[symbol] = result["summary"]
        summaries[name] = per_symbol

    summary = {
        "schema": "track-b-b34-benchmark-summary-v1",
        "state": "COMPLETE",
        "analytic_dataset_id": dataset_id,
        "analytic_manifest_sha256": verified["manifest_sha256"],
        "economic_split_consumed": "TRAIN",
        "validation_consumed": False,
        "test_consumed": False,
        "reserved_bar_counts_excluded": {"VALIDATION": 1152, "TEST": 1152},
        "benchmarks": summaries,
        "interpretation": "ENGINEERING_ONLY_NOT_ALPHA_EVIDENCE",
    }
    publish("benchmark_summary.json", b2art.canonical_json_bytes(summary))
    manifest = {
        "schema": "track-b-b34-benchmark-manifest-v1",
        "state": "COMPLETE",
        "analytic_dataset_id": dataset_id,
        "analytic_manifest_sha256": verified["manifest_sha256"],
        "split": "TRAIN",
        "artifacts": sorted(artifact_entries, key=lambda item: item["relative_path"]),
    }
    b2art.atomic_create_bytes(
        benchmark_dir / "benchmark_manifest.json", b2art.canonical_json_bytes(manifest))
    return {
        "benchmark_dir": benchmark_dir,
        "summary": summary,
        "manifest": manifest,
        "manifest_sha256": b2art.sha256_file(benchmark_dir / "benchmark_manifest.json"),
    }
