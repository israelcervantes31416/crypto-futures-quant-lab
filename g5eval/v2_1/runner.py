"""Unique end-to-end v2.1 selection-trial runner.

There is no economic preview, dry-run, parameter override, or second-run path.
The registry is moved to RUNNING before the physically restricted loader opens
the first economic input.
"""
from __future__ import annotations

import json
from pathlib import Path, PurePosixPath

from g5eval.errors import ProtocolViolation
from g5eval.benchmark import circular_permutation_offset

from . import protocol
from .canonical import normalize, sha256_file
from .data_access import AccessRecorder, PhysicalPartitionLoader
from .engine import Bar, FundingEvent, PortfolioEngine, classify_primary
from .guards import PRETRIAL_REL, TrialReadinessVerifier
from .registry import V21TrialRegistry
from .result_writer import ResultWriter


def _replica_key(variant: str, scenario: str, interval: str) -> str:
    return f"{variant}__{scenario}__{interval}"


class SelectionTrialRunner:
    def __init__(self, root: Path = protocol.ROOT) -> None:
        self.root = root
        self.registry = V21TrialRegistry(root)

    def _load_inputs(self) -> tuple[list[Bar], list[FundingEvent], AccessRecorder,
                                    dict, str, str]:
        pretrial = json.loads((self.root / PRETRIAL_REL).read_text("utf-8"))
        manifest_path = self.root / pretrial["input_manifest_path"]
        manifest = json.loads(manifest_path.read_text("ascii"))
        recorder = AccessRecorder()
        loader = PhysicalPartitionLoader(manifest_path.parent, manifest, recorder)
        bars: list[Bar] = []
        funding: list[FundingEvent] = []
        for artifact in sorted(manifest["artifacts"],
                               key=lambda item: item["relative_path"]):
            rel = artifact["relative_path"]
            partition = PurePosixPath(rel).parts[0]
            records = loader.read_all(rel)
            name = PurePosixPath(rel).name
            if name.startswith("bars."):
                bars.extend(Bar.from_record(record, partition) for record in records)
            elif name.startswith("funding_settlement."):
                funding.extend(FundingEvent.from_record(record, partition)
                               for record in records)
            else:
                raise ProtocolViolation(f"unexpected selection input: {rel}")
        bars.sort(key=lambda item: (item.available_time, item.symbol, item.record_id))
        funding.sort(key=lambda item: (item.available_time, item.symbol, item.record_id))
        return (bars, funding, recorder, manifest, sha256_file(manifest_path),
                loader.policy.policy_hash)

    def execute(self) -> tuple[Path, dict]:
        state = self.registry.state()
        if state["status"] != "RESERVED":
            raise ProtocolViolation("exactly one RESERVED trial is required")
        attestation = TrialReadinessVerifier(self.root).verify(
            allow_reserved_runtime=True)
        if (attestation.attestation_hash != state["readiness_hash"] or
                attestation.trial_id != state["trial_id"] or
                attestation.execution_commit != state["execution_commit"]):
            raise ProtocolViolation("execution readiness changed after reservation")
        running = self.registry.transition("RUNNING")
        return self._run_reserved_attempt(running)

    def retry(self) -> tuple[Path, dict]:
        running = self.registry.retry()
        return self._run_reserved_attempt(running)

    def _run_reserved_attempt(self, running) -> tuple[Path, dict]:
        output_present = False
        try:
            (bars, funding, recorder, input_manifest, input_manifest_hash,
             policy_hash) = self._load_inputs()
            listing_time = {key: int(value) for key, value in
                            input_manifest["eligibility"]["listing_time"].items()}
            results = {}
            negative_states: dict[str, dict[int, dict[str, int]]] = {}
            for interval in protocol.INTERVALS:
                primary = PortfolioEngine(
                    variant="strategy", scenario="base", interval=interval,
                    bars=bars, funding=funding, trial_id=running.trial_id,
                    listing_time=listing_time).run()
                results[("strategy", "base", interval)] = primary
                block = protocol.BLOCK_LENGTH[interval]
                timestamps = [decision.timestamp for decision in primary.decisions]
                by_symbol: dict[str, list[int]] = {
                    symbol: [decision.states[symbol]
                             for decision in primary.decisions]
                    for symbol in protocol.SYMBOLS}
                permuted: dict[str, list[int]] = {}
                for symbol, values in by_symbol.items():
                    blocks = [values[start:start + block]
                              for start in range(0, len(values), block)]
                    if not blocks:
                        permuted[symbol] = []
                        continue
                    offset = circular_permutation_offset(symbol, len(blocks))
                    shifted = blocks[offset:] + blocks[:offset]
                    flattened = [value for group in shifted for value in group]
                    permuted[symbol] = flattened[:len(values)]
                negative_states[interval] = {
                    timestamp: {symbol: permuted[symbol][index]
                                for symbol in protocol.SYMBOLS}
                    for index, timestamp in enumerate(timestamps)}
            for variant in protocol.VARIANTS:
                for scenario in protocol.SCENARIOS:
                    for interval in protocol.INTERVALS:
                        key = (variant, scenario, interval)
                        if key in results:
                            continue
                        engine = PortfolioEngine(
                            variant=variant, scenario=scenario, interval=interval,
                            bars=bars, funding=funding, trial_id=running.trial_id,
                            listing_time=listing_time,
                            control_states=(negative_states[interval]
                                            if variant == "negative_control"
                                            else None),
                            compute_bootstrap=(variant == "strategy"))
                        results[key] = engine.run()
            classification = classify_primary(results)
            if not classification["experiment_valid"]:
                raise ProtocolViolation("trial produced an invalid experiment")
            summaries: dict[str, dict] = {}
            decisions: dict[str, object] = {}
            fills: dict[str, object] = {}
            funding_outputs: dict[str, object] = {}
            equity: dict[str, object] = {}
            for key, result in results.items():
                rendered = _replica_key(*key)
                last = result.equity[-1] if result.equity else None
                summaries[rendered] = {
                    "variant": result.variant,
                    "scenario": result.scenario,
                    "interval": result.interval,
                    "decision_count": len(result.decisions),
                    "fill_count": len(result.fills),
                    "funding_event_count": len(result.funding),
                    "equity_snapshot_count": len(result.equity),
                    "return_count": len(result.returns),
                    "invalid_intervals": result.invalid_intervals,
                    "complete_30d_blocks": len(result.complete_blocks),
                    "lower95": result.lower95,
                    "upper95": result.upper95,
                    "observed_mean_30d": result.observed_mean,
                    "final_equity": None if last is None else last.equity,
                    "realized_pnl": None if last is None else last.realized_pnl,
                    "unrealized_pnl": None if last is None else last.unrealized_pnl,
                    "fees": None if last is None else last.fees,
                    "funding": None if last is None else last.funding,
                    "gross_multiple": None if last is None else last.gross_multiple,
                    "ledger_hash": result.ledger_hash,
                    "event_order_hash": result.event_order_hash,
                }
                decisions[rendered] = result.decisions
                fills[rendered] = result.fills
                funding_outputs[rendered] = result.funding
                equity[rendered] = result.equity
            artifacts = {
                "run_manifest": {
                    "schema_version": "g5.v2_1.run_manifest.v1",
                    "trial_id": running.trial_id,
                    "protocol_version": "2.1",
                    "start_status": "RUNNING",
                    "registry_started_at_utc": running.timestamp_utc,
                    "input_id": input_manifest["input_id"],
                    "input_manifest_sha256": input_manifest_hash,
                    "partitions": ["warmup", "development"],
                    "locked_partitions": ["validation", "test"],
                    "scenarios": list(protocol.SCENARIOS),
                    "variants": list(protocol.VARIANTS),
                    "intervals": list(protocol.INTERVALS),
                    "fee_one_way": protocol.FEE,
                    "shortfall_one_way": protocol.SHORTFALL,
                    "funding_series_policy": "same_G3_series_all_scenarios",
                    "exit_status": "COMPLETED",
                    "error": None,
                },
                "classification": classification,
                "replica_summary": summaries,
                "decisions": decisions,
                "fills": fills,
                "funding": funding_outputs,
                "equity": equity,
                "partition_access_log": {
                    "policy_sha256": policy_hash,
                    "records": recorder.as_json(),
                    "forbidden_access_count": sum(
                        1 for record in recorder.records if record.decision == "DENY"),
                },
            }
            writer = ResultWriter(self.root / "artifacts/g5/v2_1/results")
            path, manifest, manifest_sha256 = writer.write(running.trial_id, artifacts)
            output_present = True
            self.registry.transition(
                "COMPLETED", economic_output_present=True,
                result_manifest_sha256=manifest_sha256,
                classification=classification["classification"])
            return path, {"manifest": manifest, "manifest_sha256": manifest_sha256,
                          "classification": normalize(classification),
                          "replica_summary": normalize(summaries)}
        except Exception as exc:
            current = self.registry.state()
            if current["status"] in {"RUNNING", "RETRY_RUNNING"}:
                self.registry.transition("FAILED_CLOSED",
                                         economic_output_present=output_present,
                                         retryable=(isinstance(exc, OSError)
                                                    and not output_present),
                                         error=f"{type(exc).__name__}: {exc}")
            raise
