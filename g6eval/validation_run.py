"""Runner canónico de la corrida única G6 sobre validation.

Orquesta, en un solo trial_id y conforme al contrato congelado v1.1:
Fase A (evaluabilidad no económica por intersección de símbolos) y, solo si
resulta EVALUABILITY_SATISFIED, la Fase B congelada (motor causal v2.1) sobre
la partición validation. Nunca lee registros con event_time >= test_start:
los registros del rango test se descartan sin materializar y cada descarte
queda como DENY en el access log hash-encadenado.
"""
from __future__ import annotations

import json
from pathlib import Path

from g5eval.errors import GateBlockedG5 as GateBlockedG6
from g5eval.errors import ProtocolViolation
from g5eval.v2_1 import protocol as v21
from g5eval.v2_1.canonical import (canonical_bytes, logical_hash, normalize,
                                   sha256_bytes, sha256_file)
from g5eval.v2_1.engine import Bar, FundingEvent, PortfolioEngine, classify_primary
from g5eval.v2_1.runner import SelectionTrialRunner

from . import engine as g6engine
from . import protocol
from .classification import classify_g6
from .data_access import PartitionAccessLog
from .evaluability import MarkCoverageRecord, project_evaluable_blocks
from .registry import G6Control
from .result_writer import write_bundle
from .state_machine import verify_records

H8 = 8 * 3_600_000
WARMUP_MS = 90 * protocol.DAY_MS
VALIDATION_START = 1704758400000
VALIDATION_END = 1744502400000
TEST_START = 1744502400000

G3_RUN_ID = "g3run-2026-07-15-376ec39840"
G3_BASE = Path("data/runs") / G3_RUN_ID
NORMALIZED = Path("data/normalized/binance_usdm")
ARTIFACT_PATHS = {
    "bars.BTCUSDT.4h": NORMALIZED / "bars/BTCUSDT/BTCUSDT.4h.bars.jsonl",
    "bars.BTCUSDT.1d": NORMALIZED / "bars/BTCUSDT/BTCUSDT.1d.bars.jsonl",
    "bars.ETHUSDT.4h": NORMALIZED / "bars/ETHUSDT/ETHUSDT.4h.bars.jsonl",
    "bars.ETHUSDT.1d": NORMALIZED / "bars/ETHUSDT/ETHUSDT.1d.bars.jsonl",
    "funding_settlement.BTCUSDT":
        NORMALIZED / "funding_settlement/BTCUSDT/BTCUSDT.na.funding_settlement.jsonl",
    "funding_settlement.ETHUSDT":
        NORMALIZED / "funding_settlement/ETHUSDT/ETHUSDT.na.funding_settlement.jsonl",
}

AUTHORIZATION_REL = "docs/gates/g6/prerun/G6_VALIDATION_RUN_AUTHORIZATION_2026-07-17.json"
PRERUN_FREEZE_REL = "docs/gates/g6/prerun/G6_VALIDATION_PRERUN_FREEZE.json"
ENGINE_AUDIT_REL = "docs/audits/G6_ENGINE_CORRECTION_REAUDIT.json"
RESULTS_DIR = Path("artifacts/g6/validation/results")
PHASE_A_REL = Path("artifacts/g6/validation/phase_a_evaluability.json")
ACCESS_LOG_REL = Path("artifacts/g6/validation/access_log.jsonl")


def _verify_split(root: Path) -> None:
    split = json.loads((root / v21.SPLIT_REL).read_text("utf-8"))
    if split.get("split_manifest_hash") != v21.SPLIT_LOGICAL_SHA256:
        raise ProtocolViolation("split manifest hash mismatch")
    bounds = split["partitions"]["validation"]
    if (bounds["start_ms_inclusive"] != VALIDATION_START or
            bounds["end_ms_exclusive"] != VALIDATION_END):
        raise ProtocolViolation("validation bounds drifted from split manifest")
    if split["partitions"]["test"]["start_ms_inclusive"] != TEST_START:
        raise ProtocolViolation("test boundary drifted from split manifest")


class GuardedG3Reader:
    """Lee artefactos G3 verificando el byte-hash congelado y descartando sin
    materializar todo registro con event_time >= test_start."""

    def __init__(self, root: Path, log: PartitionAccessLog, phase: str) -> None:
        self.root = root
        self.log = log
        self.phase = phase

    def read(self, name: str, *, lo: int, hi: int) -> list[dict]:
        if hi > TEST_START:
            raise ProtocolViolation("requested range crosses the test boundary")
        expected = v21.G3_EXPECTED_ARTIFACTS[name]
        path = self.root / ARTIFACT_PATHS[name]
        if sha256_file(path) != expected[2]:
            raise ProtocolViolation(f"G3 artifact byte hash mismatch: {name}")
        lines = path.read_text("ascii").splitlines()
        if len(lines) != expected[1]:
            raise ProtocolViolation(f"G3 artifact row count mismatch: {name}")
        kept: list[dict] = []
        denied_test = 0
        outside = 0
        for line in lines:
            record = json.loads(line)
            event_time = record["event_time"]
            if event_time >= TEST_START:
                denied_test += 1
                continue
            if lo <= event_time < hi:
                kept.append(record)
            else:
                outside += 1
        partition = "metadata_only" if self.phase == "A" else "validation"
        self.log.record(self.phase, partition, "ALLOW",
                        f"{name}: {len(kept)} records in [{lo},{hi}) "
                        f"(byte {expected[2][:12]}, {outside} fuera de rango descartados)")
        self.log.record(self.phase, "test", "DENY",
                        f"{name}: {denied_test} records >= test_start dropped unmaterialized")
        return kept


def _phase_a(root: Path, log: PartitionAccessLog) -> tuple[dict, object]:
    reader = GuardedG3Reader(root, log, "A")
    marks: list[MarkCoverageRecord] = []
    per_symbol_counts: dict[str, dict] = {}
    for symbol in protocol.UNIVERSE:
        name = f"funding_settlement.{symbol}"
        records = reader.read(name, lo=VALIDATION_START, hi=VALIDATION_END)
        provenance_sha = v21.G3_EXPECTED_ARTIFACTS[name][2]
        non_null = 0
        for record in records:
            if record.get("mark_price") is None:
                continue
            non_null += 1
            marks.append(MarkCoverageRecord(
                symbol=symbol, event_time=record["event_time"],
                available_time=record["available_time"],
                origin=protocol.ALLOWED_MARK_ORIGIN,
                provenance_source=f"{G3_RUN_ID}:{ARTIFACT_PATHS[name].as_posix()}",
                provenance_sha256=provenance_sha))
        per_symbol_counts[symbol] = {"settlements": len(records),
                                     "non_null_marks": non_null}
    report = project_evaluable_blocks(
        marks, start_ms=VALIDATION_START, end_ms=VALIDATION_END, interval_ms=H8)
    per_symbol_blocks = {
        symbol: project_evaluable_blocks(
            [m for m in marks if m.symbol == symbol],
            start_ms=VALIDATION_START, end_ms=VALIDATION_END,
            interval_ms=H8, universe=(symbol,)).evaluable_blocks
        for symbol in protocol.UNIVERSE}
    payload = {
        "schema_version": "g6.phase_a_evaluability.v1",
        "partition": "validation",
        "bounds_ms": [VALIDATION_START, VALIDATION_END],
        "interval_ms": H8,
        "intervals_examined": (VALIDATION_END - VALIDATION_START) // H8,
        "universe": list(protocol.UNIVERSE),
        "per_symbol": {s: {**per_symbol_counts[s],
                            "complete_30d_blocks": per_symbol_blocks[s]}
                       for s in protocol.UNIVERSE},
        "common_complete_30d_blocks": report.evaluable_blocks,
        "required_blocks": report.required_blocks,
        "covered_intervals": report.covered_intervals,
        "uncovered_intervals": report.uncovered_intervals,
        "verdict": report.verdict,
        "reasons": list(report.reasons),
        "economic_content": False,
    }
    return payload, report


def _load_phase_b_inputs(root: Path, log: PartitionAccessLog
                         ) -> tuple[list[Bar], list[FundingEvent]]:
    reader = GuardedG3Reader(root, log, "B")
    lo = VALIDATION_START - WARMUP_MS
    bars: list[Bar] = []
    funding: list[FundingEvent] = []
    for name in ("bars.BTCUSDT.4h", "bars.BTCUSDT.1d",
                 "bars.ETHUSDT.4h", "bars.ETHUSDT.1d"):
        for record in reader.read(name, lo=lo, hi=VALIDATION_END):
            partition = ("warmup" if record["event_time"] < VALIDATION_START
                         else "development")
            bars.append(Bar.from_record(record, partition))
    for name in ("funding_settlement.BTCUSDT", "funding_settlement.ETHUSDT"):
        for record in reader.read(name, lo=lo, hi=VALIDATION_END):
            partition = ("warmup" if record["event_time"] < VALIDATION_START
                         else "development")
            funding.append(FundingEvent.from_record(record, partition))
    bars.sort(key=lambda item: (item.available_time, item.symbol, item.record_id))
    funding.sort(key=lambda item: (item.available_time, item.symbol, item.record_id))
    return bars, funding


def _eligibility(root: Path) -> tuple[dict[str, int], dict]:
    manifest_path = root / v21.SEALED_INPUT_MANIFEST_REL
    if sha256_file(manifest_path) != "e8a38b7bf9e25ca2fffc8b3e3789fb40569c35a809b60858150737e56600ade6":
        raise ProtocolViolation("sealed input manifest hash mismatch")
    manifest = json.loads(manifest_path.read_text("ascii"))
    eligibility = manifest["eligibility"]
    listing = {key: int(value)
               for key, value in eligibility["listing_time"].items()}
    return listing, eligibility["delisting_time"]


def _phase_b(root: Path, trial_id: str, log: PartitionAccessLog) -> dict:
    bars, funding = _load_phase_b_inputs(root, log)
    listing_time, delisting_time = _eligibility(root)
    results = {}
    negative_weights: dict[str, dict] = {}
    for interval in v21.INTERVALS:
        primary = PortfolioEngine(
            variant="strategy", scenario="base", interval=interval,
            bars=bars, funding=funding, trial_id=trial_id,
            listing_time=listing_time, delisting_time=delisting_time,
            compute_bootstrap=(interval == "4h")).run()
        results[("strategy", "base", interval)] = primary
        negative_weights[interval] = SelectionTrialRunner._negative_control_weights(
            primary, interval)
    for variant in v21.VARIANTS:
        for scenario in v21.SCENARIOS:
            for interval in v21.INTERVALS:
                key = (variant, scenario, interval)
                if key in results:
                    continue
                results[key] = PortfolioEngine(
                    variant=variant, scenario=scenario, interval=interval,
                    bars=bars, funding=funding, trial_id=trial_id,
                    listing_time=listing_time, delisting_time=delisting_time,
                    control_weights=(negative_weights[interval]
                                     if variant == "negative_control" else None),
                    compute_bootstrap=(variant == "strategy" and
                                       scenario == "base" and
                                       interval == "4h")).run()
    return results


def _summaries(results: dict) -> dict:
    rendered: dict[str, dict] = {}
    for key, result in results.items():
        name = "__".join(key)
        last = result.equity[-1] if result.equity else None
        rendered[name] = {
            "variant": result.variant, "scenario": result.scenario,
            "interval": result.interval,
            "decision_count": len(result.decisions),
            "fill_count": len(result.fills),
            "funding_event_count": len(result.funding),
            "equity_snapshot_count": len(result.equity),
            "return_count": len(result.returns),
            "invalid_intervals": result.invalid_intervals,
            "non_evaluable_reasons": result.non_evaluable_reasons,
            "invalidity_flags": result.invalidity_flags,
            "complete_30d_blocks": len(result.complete_blocks),
            "lower95": result.lower95, "upper95": result.upper95,
            "observed_mean_30d": result.observed_mean,
            "final_equity": None if last is None else last.equity,
            "fees": None if last is None else last.fees,
            "funding": None if last is None else last.funding,
            "gross_multiple": None if last is None else last.gross_multiple,
            "ledger_hash": result.ledger_hash,
            "event_order_hash": result.event_order_hash,
        }
    return rendered


def main() -> int:
    root = protocol.ROOT
    config = protocol.verify_frozen(root)
    g6engine.assert_cost_pins_match_v21()
    _verify_split(root)
    audit = json.loads((root / ENGINE_AUDIT_REL).read_text("utf-8"))
    if audit.get("verdict") != "PASS":
        raise GateBlockedG6("engine audit is not PASS")
    authorization = json.loads((root / AUTHORIZATION_REL).read_text("utf-8"))
    if authorization.get("validation_run_authorized") is not True:
        raise GateBlockedG6("validation run authorization absent")
    prerun = json.loads((root / PRERUN_FREEZE_REL).read_text("utf-8"))
    if prerun.get("status") != "G6_PRERUN_FROZEN":
        raise GateBlockedG6("prerun freeze absent")
    if (root / "docs/gates/g6/runtime/control.json").exists() or \
            (root / RESULTS_DIR).exists():
        raise GateBlockedG6("previous G6 runtime/results detected: single run only")

    control = G6Control(root)
    h = lambda rel: sha256_file(root / rel)
    control.transition(None, "G6_DRAFT",
                       {"candidate_config_sha256": h("configs/g6/g6_candidate.json")})
    control.transition("G6_DRAFT", "G6_HUMAN_RATIFIED",
                       {"ratification_sha256": h("docs/gates/g6/ratifications/G6_RATIFICATION_2026-07-16.json")})
    control.transition("G6_HUMAN_RATIFIED", "G6_FROZEN",
                       {"frozen_sha256": h(protocol.FROZEN_REL),
                        "final_config_sha256": h(protocol.FINAL_CONFIG_REL)})
    control.transition("G6_FROZEN", "G6_INDEPENDENT_AUDIT_PASSED",
                       {"independent_audit_sha256": h("docs/audits/G6_V1_1_INDEPENDENT_AUDIT.json")})

    log = PartitionAccessLog()
    phase_a_payload, report = _phase_a(root, log)
    phase_a_path = root / PHASE_A_REL
    phase_a_path.parent.mkdir(parents=True, exist_ok=True)
    phase_a_path.write_bytes(canonical_bytes(phase_a_payload))
    control.transition("G6_INDEPENDENT_AUDIT_PASSED", "G6_EVALUABILITY_DIAGNOSED",
                       {"evaluability_report_sha256": sha256_file(phase_a_path)})

    if not report.satisfied:
        outcome = classify_g6(report)
        closure = {"schema_version": "g6.closure_summary.v1",
                   "classification": outcome.classification,
                   "reasons": list(outcome.reasons),
                   "budgets_consumed": [],
                   "test_opened": False}
        closure_path = root / "artifacts/g6/validation/closure_non_evaluable.json"
        closure_path.write_bytes(canonical_bytes(closure))
        control.transition("G6_EVALUABILITY_DIAGNOSED", "G6_CLOSED",
                           {"closure_sha256": sha256_file(closure_path),
                            "classification": "NON_EVALUABLE"})
        print(json.dumps({"phase_a": phase_a_payload,
                          "outcome": "NON_EVALUABLE_CLOSED_WITHOUT_RESERVE"},
                         sort_keys=True))
        _persist_log(root, log)
        return 0

    auth_sha = sha256_file(root / AUTHORIZATION_REL)
    control.transition("G6_EVALUABILITY_DIAGNOSED", "G6_VALIDATION_AUTHORIZED",
                       {"validation_authorization_sha256": auth_sha})
    trial_material = {
        "gate": "G6", "phase": "validation",
        "frozen": protocol.FROZEN_SHA256,
        "config": protocol.FINAL_CONFIG_SHA256,
        "authorization": auth_sha,
        "prerun": sha256_file(root / PRERUN_FREEZE_REL),
        "evaluability": sha256_file(phase_a_path),
    }
    trial_id = f"g6-val-{logical_hash(trial_material)[:20]}"
    record = control.reserve("validation", human_act_sha256=auth_sha)
    assert (record.budget_before, record.budget_after) == (1, 0)

    results = _phase_b(root, trial_id, log)
    d27 = classify_primary(results)
    outcome = classify_g6(report, d27["classification"],
                          experiment_valid=d27["experiment_valid"])

    summaries = _summaries(results)
    _persist_log(root, log)
    runner_selfcheck = {
        "exact_once": True, "trial_id": trial_id,
        "replicas": len(summaries),
        "replica_inventory_ok": len(summaries) == 42,
        "cost_pins_match_v21": True,
        "phase_a_blocks": report.evaluable_blocks,
        "d27_classification": d27["classification"],
        "g6_classification": outcome.classification,
        "test_records_materialized": 0,
        "deny_records": len([r for r in log.records if r["decision"] == "DENY"]),
    }
    artifacts = {
        "evaluability_report": phase_a_payload,
        "run_manifest": {
            "schema_version": "g6.run_manifest.v1", "trial_id": trial_id,
            "gate": "G6", "partition": "validation",
            "bounds_ms": [VALIDATION_START, VALIDATION_END],
            "warmup_lookback_ms": WARMUP_MS,
            "universe": list(protocol.UNIVERSE),
            "scenarios": list(v21.SCENARIOS), "variants": list(v21.VARIANTS),
            "intervals": list(v21.INTERVALS),
            "fee_one_way": normalize(v21.FEE),
            "shortfall_one_way": normalize(v21.SHORTFALL),
            "funding_series_policy": "same_G3_series_all_scenarios",
            "input_artifacts": {name: v21.G3_EXPECTED_ARTIFACTS[name][2]
                                 for name in ARTIFACT_PATHS},
            "exit_status": "COMPLETED", "error": None,
        },
        "replica_summaries": summaries,
        "partition_access_log": {
            "records": log.records, "chain_hash": log.chain_hash,
            "persistent_path": ACCESS_LOG_REL.as_posix(),
        },
        "classification": {
            "schema_version": "g6.classification.v1",
            "d27": normalize(d27),
            "g6_classification": outcome.classification,
            "evaluable_blocks_phase_a": report.evaluable_blocks,
            "test_opening_permitted": outcome.test_opening_permitted,
            "g7_blocked": outcome.g7_blocked,
        },
        "post_result_audit": runner_selfcheck,
        "test_opening_record": {
            "test_opened": False,
            "reason": "PASS never auto-opens the reserved test; attestation and human act absent by design",
            "test_opening_budget_remaining": 1,
        },
        "closure": {
            "schema_version": "g6.closure_summary.v1",
            "classification": outcome.classification,
            "budgets_consumed": ["validation"],
            "test_opened": False,
            "g7_authorized": False,
        },
    }
    bundle_dir = root / RESULTS_DIR / trial_id
    manifest = write_bundle(bundle_dir, artifacts)
    manifest_sha = sha256_file(bundle_dir / "manifest.json")
    control.transition("G6_VALIDATION_AUTHORIZED", "G6_VALIDATION_EXECUTED",
                       {"validation_result_manifest_sha256": manifest_sha})
    print(json.dumps({
        "trial_id": trial_id, "manifest_sha256": manifest_sha,
        "phase_a": phase_a_payload,
        "d27": normalize(d27),
        "g6_classification": outcome.classification,
        "result_path": (RESULTS_DIR / trial_id).as_posix(),
    }, sort_keys=True, default=str))
    return 0


def _persist_log(root: Path, log: PartitionAccessLog) -> None:
    path = root / ACCESS_LOG_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n"
                            for r in log.records), encoding="ascii", newline="\n")


if __name__ == "__main__":
    raise SystemExit(main())
