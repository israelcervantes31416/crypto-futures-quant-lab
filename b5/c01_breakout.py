"""Frozen TRAIN-only implementation of B5-C01 Donchian breakout."""

from __future__ import annotations

import copy
import hashlib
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


def summarize_result(*, scenario: str, symbol: str, signal_result: dict,
                     engine_result: dict) -> dict:
    signals = signal_result["signals"]
    ledger = engine_result["rows"]
    if len(signals) != len(ledger):
        raise CandidateIntegrityError("signal/ledger length mismatch")
    for signal, row in zip(signals, ledger):
        if (signal["requested_exposure"] != row["requested_exposure"]
                or signal["executed_exposure"] != row["executed_exposure"]):
            raise CandidateIntegrityError("signal and B34 ledger exposures diverge")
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
        "maximum_holding_bars": max(holdings, default=0),
        "overnight_positions": engine["overnight_positions"],
        "daily_limit_violations": sum(value > 4 for value in signal_result["entries_by_day"].values()),
        "causal_integrity_failures": 0,
    }
    summary["deterministic_hash"] = hashlib.sha256(
        b2art.canonical_json_bytes({"summary": summary, "ledger_hash": engine["determinism_sha256"]})
    ).hexdigest()
    return summary


def evaluate_train_screen(summaries: dict[str, dict], config: dict) -> dict:
    base = summaries["BASE"]
    adverse = summaries["ADVERSE"]
    stress = summaries["STRESS"]
    screen = config["train_screen"]
    violations = (base["overnight_positions"] + base["daily_limit_violations"]
                  + base["causal_integrity_failures"])
    if violations:
        state = "TECHNICALLY_INVALID"
    elif (base["entries"] < screen["minimum_entries"]
          or base["active_days"] < screen["minimum_active_utc_days"]):
        state = "TRAIN_INSUFFICIENT_ACTIVITY"
    elif (Decimal(base["net_return"]) > Decimal("0")
          and Decimal(adverse["net_return"]) > Decimal("0")
          and Decimal(base["max_drawdown"]) < Decimal("0.06")):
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
        "overnight_positions": base["overnight_positions"],
        "rule_violations": violations,
        "stress_part_of_pass": False,
        "classification_is_out_of_sample": False,
        "validation_consumed": False,
        "test_consumed": False,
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


def verify_candidate_manifest(candidate_dir: Path) -> dict:
    manifest_path = candidate_dir / "candidate_manifest.json"
    manifest = _load_object(manifest_path, "candidate manifest")
    if manifest.get("state") != "COMPLETE" or manifest.get("candidate_id") != CANDIDATE_ID:
        raise CandidateIntegrityError("candidate manifest state/identity invalid")
    listed = manifest.get("artifacts")
    if not isinstance(listed, list):
        raise CandidateIntegrityError("candidate manifest artifacts invalid")
    expected: set[str] = set()
    for item in listed:
        if not isinstance(item, dict) or set(item) != {"relative_path", "byte_size", "sha256"}:
            raise CandidateIntegrityError("candidate artifact entry invalid")
        relative = item["relative_path"]
        target = analytic._safe_relative(candidate_dir, relative)
        if relative in expected or not target.is_file():
            raise CandidateIntegrityError(f"candidate artifact missing/duplicate: {relative}")
        expected.add(relative)
        if target.stat().st_size != item["byte_size"] or b2art.sha256_file(target) != item["sha256"]:
            raise CandidateIntegrityError(f"candidate artifact hash/size mismatch: {relative}")
    actual = {path.relative_to(candidate_dir).as_posix() for path in candidate_dir.rglob("*") if path.is_file()}
    if actual != expected | {"candidate_manifest.json"}:
        raise CandidateIntegrityError("candidate artifact set differs from manifest")
    return manifest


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
    for symbol in EXECUTION_ORDER:
        signal_result = generate_signals(train_rows[symbol], symbol=symbol, config=config)
        publish(f"signals/{symbol}.csv", signal_result["csv_bytes"])
        summaries[symbol] = {}
        for scenario in SCENARIO_ORDER:
            engine_config = _scenario_b34_config(b34_config, config, scenario)
            engine_result = backtester.run_backtest(
                train_rows[symbol], signal_result["targets"], symbol=symbol, config=engine_config)
            summary = summarize_result(
                scenario=scenario, symbol=symbol, signal_result=signal_result,
                engine_result=engine_result)
            publish(f"ledgers/{scenario}/{symbol}.csv", engine_result["csv_bytes"])
            publish(f"summaries/{scenario}/{symbol}.json", b2art.canonical_json_bytes(summary))
            summaries[symbol][scenario] = summary
        if hashlib.sha256(b2art.canonical_json_bytes(config)).hexdigest() != frozen_config_sha:
            raise CandidateIntegrityError("candidate config mutated between symbols/scenarios")

    screen = evaluate_train_screen(summaries["BTCUSDT"], config)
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
    verify_candidate_manifest(candidate_dir)
    return result
