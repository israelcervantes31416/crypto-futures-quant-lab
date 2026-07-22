"""Runner determinista de escenarios de infraestructura B6.3 (no de alpha).

Ejecuta los diez escenarios obligatorios sobre replay local determinista,
barras públicas TRAIN y fixtures sintéticos, y produce la estructura de
evidencia por escenario. No hay
evaluación económica ni afirmación de rentabilidad; los escenarios prueban la
mecánica operativa (ingestión, órdenes/fills simulados, riesgo, journal,
checkpoint, kill switch, reconciliación, forced-flat y recuperación).
"""
from __future__ import annotations

import copy
from pathlib import Path

from b2data import artifacts as art

from . import config as cfg
from .checkpoint import CheckpointStore
from .engine import CrashInjected, PaperEngine
from .journal import Journal
from .public_train import load_public_train_window
from .replay import ReplayBarSource
from .strategy import SyntheticPulseStrategy, build_strategy, FLAT

INTERVAL = 900000
DAY_MS = 86400000
DAY0 = 1768780800000  # 2026-01-19T00:00:00Z
SYMBOLS = ("BTCUSDT", "ETHUSDT")

SCENARIOS = (
    "SCENARIO_FLAT_PUBLIC_REPLAY", "SCENARIO_SYNTHETIC_LIFECYCLE",
    "SCENARIO_DUPLICATE_EVENT", "SCENARIO_GAP_AND_OUT_OF_ORDER",
    "SCENARIO_CRASH_AFTER_ORDER_ACCEPTED", "SCENARIO_CRASH_AFTER_FILL",
    "SCENARIO_KILL_SWITCH", "SCENARIO_FORCED_FLAT",
    "SCENARIO_RECONCILIATION_FAILURE", "SCENARIO_DETERMINISM",
)

LIFECYCLE_PROGRAM = {
    "BTCUSDT": {1: 1, 2: 1, 3: 1, 4: 0, 6: -1, 7: -1, 8: -1, 9: 0},
    "ETHUSDT": {1: 1, 2: 1, 3: 1, 4: 0, 6: -1, 7: -1, 8: -1, 9: 0},
}


def _bar(symbol, bar_open_ms, open_=100, close=100):
    hi = max(open_, close) + 1
    lo = min(open_, close) - 1
    return {"symbol": symbol, "bar_open_ms": bar_open_ms, "open": str(open_),
            "high": str(hi), "low": str(lo), "close": str(close)}


def _contiguous(symbols, count, start=DAY0):
    records = []
    for index in range(count):
        for symbol in symbols:
            records.append(_bar(symbol, start + index * INTERVAL))
    return records


def synthetic_public_schema_window() -> list[dict]:
    """Fixture sintético interno con esquema público (8 barras por símbolo).

    Fixture de infraestructura con el esquema de barras públicas TRAIN (OHLC finito
    y positivo, timestamps UTC alineados a 15m, sin gaps). No es data de mercado en
    vivo ni evidencia económica. No es la fuente de
    ``SCENARIO_FLAT_PUBLIC_REPLAY``.
    """
    base_price = {"BTCUSDT": 40000, "ETHUSDT": 2500}
    step = {"BTCUSDT": 10, "ETHUSDT": 3}
    records = []
    for index in range(8):
        for symbol in SYMBOLS:
            open_ = base_price[symbol] + index * step[symbol]
            records.append({
                "symbol": symbol, "bar_open_ms": DAY0 + index * INTERVAL,
                "open": str(open_), "high": str(open_ + 20), "low": str(open_ - 20),
                "close": str(open_ + 5)})
    return records


def _source(records):
    return ReplayBarSource(list(records), symbols=list(SYMBOLS), interval_ms=INTERVAL,
                           gap_tolerance_intervals=0)


def _input_reference(records, kind):
    return {"schema": "track-b-b6-paper-input-reference-v1", "source_kind": kind,
            "source_relative": "scenario_fixture", "symbols": list(SYMBOLS),
            "input_content_sha256": _source(records).content_sha256()}


def _engine(config, run_id, runs_root, strategy, *, crash_after=None, allow_overwrite=False):
    return PaperEngine(config=config, run_id=run_id, runs_root=Path(runs_root),
                       strategy=strategy, crash_after=crash_after, allow_overwrite=allow_overwrite)


def _result(scenario, engine_result, input_sha, failures, *, input_reference=None):
    manifest_path = engine_result.run_dir / "run_manifest.json"
    output = {
        "scenario": scenario,
        "state": "PASS" if not failures else "FAIL",
        "input_content_sha256": input_sha,
        "event_count": engine_result.summary["total_events"],
        "order_count": engine_result.summary["order_count"],
        "fill_count": engine_result.summary["fill_count"],
        "duplicate_count": engine_result.summary["duplicate_count"],
        "final_positions": engine_result.summary["final_positions"],
        "overnight_positions": engine_result.summary["overnight_positions"],
        "kill_switch_state": engine_result.summary["kill_switch"],
        "reconciliation_state": engine_result.reconciliation_state,
        "artifact_manifest_sha256": art.sha256_file(manifest_path),
        "deterministic_content_sha256": engine_result.manifest["deterministic_content_sha256"],
        "failures": failures,
    }
    if input_reference is not None:
        output["input_reference"] = copy.deepcopy(input_reference)
    return output


# --------------------------------------------------------------------------- #
# Escenarios
# --------------------------------------------------------------------------- #
def _flat_public_replay(config, runs_root, root, b34_output_root):
    window = load_public_train_window(
        root=Path(root), b34_output_root=b34_output_root)
    source = window.source
    ref = window.input_reference
    engine = _engine(config, "b63-flat-public", runs_root, build_strategy(FLAT))
    result = engine.run(source, input_reference=ref)
    failures = []
    if result.state != "COMPLETE":
        failures.append(f"expected COMPLETE, got {result.state}")
    if result.summary["order_count"] != 0 or result.summary["fill_count"] != 0:
        failures.append("FLAT produced orders/fills")
    if any(v != 0 for v in result.summary["final_positions"].values()):
        failures.append("FLAT left a non-flat position")
    if result.summary["overnight_positions"] != 0:
        failures.append("overnight positions detected")
    if result.reconciliation_state != "RECONCILIATION_PASS":
        failures.append("reconciliation did not pass")
    return _result(
        "SCENARIO_FLAT_PUBLIC_REPLAY", result, ref["input_content_sha256"],
        failures, input_reference=ref)


def _synthetic_lifecycle(config, runs_root):
    records = _contiguous(SYMBOLS, 12)
    engine = _engine(config, "b63-lifecycle", runs_root, SyntheticPulseStrategy(program=copy.deepcopy(LIFECYCLE_PROGRAM)))
    result = engine.run(_source(records), input_reference=_input_reference(records, "SYNTHETIC_FIXTURE"))
    to_exposures = {f["to_exposure"] for f in result.fills}
    failures = []
    if result.state != "COMPLETE":
        failures.append(f"expected COMPLETE, got {result.state}")
    if 1 not in to_exposures or -1 not in to_exposures or 0 not in to_exposures:
        failures.append(f"lifecycle did not cover LONG/SHORT/flat fills: {sorted(to_exposures)}")
    if any(v != 0 for v in result.summary["final_positions"].values()):
        failures.append("lifecycle did not end flat")
    if result.reconciliation_state != "RECONCILIATION_PASS":
        failures.append("reconciliation did not pass")
    return _result("SCENARIO_SYNTHETIC_LIFECYCLE", result, _input_reference(records, "x")["input_content_sha256"], failures)


def _duplicate_event(config, runs_root):
    records = _contiguous(["BTCUSDT"], 12)
    with_dup = records[:5] + [dict(records[4])] + records[5:]
    baseline = _engine(config, "b63-dup-base", runs_root, SyntheticPulseStrategy(program=copy.deepcopy(LIFECYCLE_PROGRAM)))
    base_result = baseline.run(_source(records), input_reference=_input_reference(records, "SYNTHETIC_FIXTURE"))
    engine = _engine(config, "b63-dup", runs_root, SyntheticPulseStrategy(program=copy.deepcopy(LIFECYCLE_PROGRAM)))
    result = engine.run(_source(with_dup), input_reference=_input_reference(with_dup, "SYNTHETIC_FIXTURE"))
    failures = []
    if result.summary["duplicate_count"] < 1:
        failures.append("duplicate bar not detected")
    if result.summary["order_count"] != base_result.summary["order_count"]:
        failures.append("duplicate changed order count")
    if result.summary["fill_count"] != base_result.summary["fill_count"]:
        failures.append("duplicate changed fill count")
    return _result("SCENARIO_DUPLICATE_EVENT", result, _input_reference(with_dup, "x")["input_content_sha256"], failures)


def _gap_and_out_of_order(config, runs_root):
    gap_records = [_bar("BTCUSDT", DAY0), _bar("BTCUSDT", DAY0 + 3 * INTERVAL)]
    gap_result = _engine(config, "b63-gap", runs_root, build_strategy(FLAT)).run(
        _source(gap_records), input_reference=_input_reference(gap_records, "SYNTHETIC_FIXTURE"))
    ooo_records = _contiguous(["BTCUSDT"], 4) + [_bar("ETHUSDT", DAY0)]
    ooo_result = _engine(config, "b63-ooo", runs_root, build_strategy(FLAT)).run(
        _source(ooo_records), input_reference=_input_reference(ooo_records, "SYNTHETIC_FIXTURE"))
    failures = []
    if gap_result.state != "HALTED" or gap_result.halt_reason != "GAP":
        failures.append(f"gap did not halt fail-closed: {gap_result.state}/{gap_result.halt_reason}")
    if ooo_result.state != "HALTED" or ooo_result.halt_reason != "OUT_OF_ORDER":
        failures.append(f"out-of-order did not halt fail-closed: {ooo_result.state}/{ooo_result.halt_reason}")
    return _result("SCENARIO_GAP_AND_OUT_OF_ORDER", ooo_result,
                   _input_reference(ooo_records, "x")["input_content_sha256"], failures)


def _crash_after_order_accepted(config, runs_root):
    records = _contiguous(["BTCUSDT"], 12)
    ref = _input_reference(records, "SYNTHETIC_FIXTURE")
    crashed = False
    try:
        _engine(config, "b63-crash-order", runs_root,
                SyntheticPulseStrategy(program=copy.deepcopy(LIFECYCLE_PROGRAM)),
                crash_after=("ORDER_ACCEPTED", 1)).run(_source(records), input_reference=ref)
    except CrashInjected:
        crashed = True
    resumed = _engine(config, "b63-crash-order", runs_root,
                      SyntheticPulseStrategy(program=copy.deepcopy(LIFECYCLE_PROGRAM)),
                      allow_overwrite=True).resume(_source(records), input_reference=ref)
    fill_ids = [e["event"]["payload"]["fill_id"] for e in Journal.read_all(resumed.run_dir / "events.jsonl")
                if e["event"]["event_type"] == "FILL_CREATED"]
    failures = []
    if not crashed:
        failures.append("crash was not injected")
    if resumed.state != "COMPLETE":
        failures.append(f"resume did not complete: {resumed.state}")
    if len(fill_ids) != len(set(fill_ids)):
        failures.append("duplicate fill after resume")
    if resumed.reconciliation_state != "RECONCILIATION_PASS":
        failures.append("reconciliation did not pass after resume")
    return _result("SCENARIO_CRASH_AFTER_ORDER_ACCEPTED", resumed, ref["input_content_sha256"], failures)


def _crash_after_fill(config, runs_root):
    records = _contiguous(["BTCUSDT"], 12)
    ref = _input_reference(records, "SYNTHETIC_FIXTURE")
    baseline = _engine(config, "b63-fill-base", runs_root,
                       SyntheticPulseStrategy(program=copy.deepcopy(LIFECYCLE_PROGRAM))).run(
        _source(records), input_reference=ref)
    crashed = False
    try:
        _engine(config, "b63-crash-fill", runs_root,
                SyntheticPulseStrategy(program=copy.deepcopy(LIFECYCLE_PROGRAM)),
                crash_after=("FILL_CREATED", 1)).run(_source(records), input_reference=ref)
    except CrashInjected:
        crashed = True
    resumed = _engine(config, "b63-crash-fill", runs_root,
                      SyntheticPulseStrategy(program=copy.deepcopy(LIFECYCLE_PROGRAM)),
                      allow_overwrite=True).resume(_source(records), input_reference=ref)
    fill_ids = [e["event"]["payload"]["fill_id"] for e in Journal.read_all(resumed.run_dir / "events.jsonl")
                if e["event"]["event_type"] == "FILL_CREATED"]
    failures = []
    if not crashed:
        failures.append("crash was not injected")
    if len(fill_ids) != len(set(fill_ids)):
        failures.append("duplicate fill after resume")
    if resumed.summary["fill_count"] != baseline.summary["fill_count"]:
        failures.append("fill count diverged from uninterrupted run")
    return _result("SCENARIO_CRASH_AFTER_FILL", resumed, ref["input_content_sha256"], failures)


def _kill_switch(config, runs_root):
    records = [_bar("BTCUSDT", DAY0 + i * INTERVAL) for i in range(6)]
    records[2] = _bar("BTCUSDT", DAY0 + 2 * INTERVAL, open_=100, close=80)
    program = {"BTCUSDT": {1: 1, 4: 1}}
    result = _engine(config, "b63-kill", runs_root, SyntheticPulseStrategy(program=program)).run(
        _source(records), input_reference=_input_reference(records, "SYNTHETIC_FIXTURE"))
    events = [e["event"] for e in Journal.read_all(result.run_dir / "events.jsonl")]
    entries = [e for e in events if e["event_type"] == "ORDER_ACCEPTED"
               and abs(int(e["payload"]["to_exposure"])) > abs(int(e["payload"]["from_exposure"]))]
    failures = []
    if not result.kill_switch_active:
        failures.append("kill switch not active")
    if any(v != 0 for v in result.summary["final_positions"].values()):
        failures.append("position not flattened after kill switch")
    if len(entries) != 1:
        failures.append(f"kill switch did not block new entries: {len(entries)} entry orders")
    if not (result.run_dir / "kill_switch.flag").exists():
        failures.append("kill switch state not persisted")
    return _result("SCENARIO_KILL_SWITCH", result, _input_reference(records, "x")["input_content_sha256"], failures)


def _forced_flat(config, runs_root):
    base = DAY0 + 82800000  # 23:00 UTC
    records = [_bar("BTCUSDT", base + i * INTERVAL) for i in range(5)]  # 23:00..00:00 (siguiente día)
    program = {"BTCUSDT": {1: 1}}
    result = _engine(config, "b63-forced-flat", runs_root, SyntheticPulseStrategy(program=program)).run(
        _source(records), input_reference=_input_reference(records, "SYNTHETIC_FIXTURE"))
    events = [e["event"] for e in Journal.read_all(result.run_dir / "events.jsonl")]
    failures = []
    if result.summary["overnight_positions"] != 0:
        failures.append("overnight positions detected")
    if any(v != 0 for v in result.summary["final_positions"].values()):
        failures.append("position not flat at end of day")
    if not any(e["event_type"] == "FORCED_FLAT" for e in events):
        failures.append("no forced-flat event emitted")
    return _result("SCENARIO_FORCED_FLAT", result, _input_reference(records, "x")["input_content_sha256"], failures)


def _reconciliation_failure(config, runs_root):
    records = _contiguous(["BTCUSDT"], 12)
    ref = _input_reference(records, "SYNTHETIC_FIXTURE")
    crashed = False
    try:
        _engine(
            config, "b63-recon", runs_root,
            SyntheticPulseStrategy(program=copy.deepcopy(LIFECYCLE_PROGRAM)),
            crash_after=("CHECKPOINT_WRITTEN", len(records)),
        ).run(_source(records), input_reference=ref)
    except CrashInjected:
        crashed = True
    checkpoint_store = CheckpointStore(
        Path(runs_root) / "b63-recon" / "checkpoint.json")
    checkpoint = checkpoint_store.read()
    corrupt = copy.deepcopy(checkpoint)
    corrupt["positions"]["BTCUSDT"] = (
        1 if checkpoint["positions"]["BTCUSDT"] == 0 else 0)
    checkpoint_store.write(corrupt)
    result = _engine(
        config, "b63-recon", runs_root,
        SyntheticPulseStrategy(program=copy.deepcopy(LIFECYCLE_PROGRAM)),
        allow_overwrite=True,
    ).resume(_source(records), input_reference=ref)
    failures = []
    if not crashed:
        failures.append("pre-reconciliation crash was not injected")
    if result.state != "HALTED" or result.reconciliation_state != "RECONCILIATION_FAIL":
        failures.append("controlled reconciliation corruption did not halt fail-closed")
    if (not result.kill_switch_active
            or result.summary["kill_switch"]["reason"] != "RECONCILIATION_FAIL"):
        failures.append("reconciliation failure did not activate the kill switch")
    out = _result("SCENARIO_RECONCILIATION_FAILURE", result, ref["input_content_sha256"], failures)
    return out


def _determinism(config, runs_root):
    records = _contiguous(SYMBOLS, 12)
    ref = _input_reference(records, "SYNTHETIC_FIXTURE")
    first = _engine(config, "b63-determinism", Path(runs_root) / "det_a",
                    SyntheticPulseStrategy(program=copy.deepcopy(LIFECYCLE_PROGRAM))).run(_source(records), input_reference=ref)
    second = _engine(config, "b63-determinism", Path(runs_root) / "det_b",
                     SyntheticPulseStrategy(program=copy.deepcopy(LIFECYCLE_PROGRAM))).run(_source(records), input_reference=ref)
    failures = []
    if first.manifest["deterministic_content_sha256"] != second.manifest["deterministic_content_sha256"]:
        failures.append("deterministic content hashes differ")
    for name in ("events.jsonl", "orders.csv", "fills.csv", "positions.csv", "run_summary.json"):
        if (first.run_dir / name).read_bytes() != (second.run_dir / name).read_bytes():
            failures.append(f"artifact bytes differ: {name}")
    return _result("SCENARIO_DETERMINISM", first, ref["input_content_sha256"], failures)


def run_all_scenarios(*, runs_root: Path, b34_output_root: Path | None = None,
                      root: Path | None = None) -> dict:
    config = cfg.load_config(root)
    base = Path(root) if root is not None else cfg.repo_root()
    runs_root = Path(runs_root)
    results = [
        _flat_public_replay(config, runs_root, base, b34_output_root),
        _synthetic_lifecycle(config, runs_root),
        _duplicate_event(config, runs_root),
        _gap_and_out_of_order(config, runs_root),
        _crash_after_order_accepted(config, runs_root),
        _crash_after_fill(config, runs_root),
        _kill_switch(config, runs_root),
        _forced_flat(config, runs_root),
        _reconciliation_failure(config, runs_root),
        _determinism(config, runs_root),
    ]
    all_pass = all(item["state"] == "PASS" for item in results)
    return {"all_pass": all_pass, "scenarios": results}


def build_evidence(run_output: dict, *, result_id: str) -> dict:
    """Construye el documento de evidencia B6.3 (infraestructura, no rentabilidad)."""
    scenarios = run_output["scenarios"]
    covered = {item["scenario"] for item in scenarios}
    if covered != set(SCENARIOS):
        raise ValueError(f"scenario coverage incomplete: missing {set(SCENARIOS) - covered}")
    all_pass = run_output["all_pass"]
    flat = next(item for item in scenarios
                if item["scenario"] == "SCENARIO_FLAT_PUBLIC_REPLAY")
    public_reference = flat.get("input_reference", {})
    public_real_bars_used = public_reference.get("public_real_bars_used") is True
    builtin_fixture_used = public_reference.get("builtin_fixture_used") is not False
    if not public_real_bars_used or builtin_fixture_used:
        all_pass = False
    return {
        "schema": "track-b-b6-paper-local-v1-result",
        "state": "COMPLETE" if all_pass else "INCOMPLETE",
        "result_id": result_id,
        "system_id": "B6-PAPER-LOCAL-V1",
        "mode": "PAPER_LOCAL",
        "b61_foundation_complete": True,
        "b62_risk_reconciliation_complete": True,
        "b63_replay_e2e_complete": bool(all_pass),
        "economic_strategy_used": False,
        "economic_evaluation_performed": False,
        "public_real_bars_used": public_real_bars_used,
        "builtin_fixture_used": builtin_fixture_used,
        "validation_consumed": False,
        "test_consumed": False,
        "oos_consumed": False,
        "network_used": False,
        "testnet_used": False,
        "live_used": False,
        "real_orders_sent": False,
        "real_money_used": False,
        "all_scenarios_pass": bool(all_pass),
        "mandatory_scenarios": list(SCENARIOS),
        "scenarios": scenarios,
    }
