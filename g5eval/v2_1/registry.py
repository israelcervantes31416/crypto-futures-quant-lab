"""Atomic v2.1 control: state chain and N=1 registry in one file."""
from __future__ import annotations

import json
import os
import re
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from g5eval.classification import ClassificationInput, classify
from g5eval.errors import ProtocolViolation

from . import protocol
from .canonical import (atomic_write, canonical_bytes, fsync_directory,
                        logical_hash, normalize, sha256_file)
from .guards import TrialReadinessVerifier


class FileLock(AbstractContextManager["FileLock"]):
    def __init__(self, path: Path) -> None:
        self.path = path
        self.fd: int | None = None

    def __enter__(self) -> "FileLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(self.fd, str(os.getpid()).encode("ascii"))
            os.fsync(self.fd)
            fsync_directory(self.path.parent)
        except FileExistsError as exc:
            raise ProtocolViolation("runtime control lock is already held") from exc
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        if self.fd is not None:
            os.close(self.fd)
        try:
            self.path.unlink()
            fsync_directory(self.path.parent)
        except FileNotFoundError:
            pass


@dataclass(frozen=True)
class TrialRecord:
    revision: int
    trial_id: str
    status: str
    attempt: int
    budget_before: int
    budget_after: int
    timestamp_utc: str
    readiness_hash: str
    execution_commit: str
    input_manifest_sha256: str
    partition_policy_sha256: str
    source_policy_sha256: str
    eligibility_sha256: str
    readiness_access_log_sha256: str
    economic_output_present: bool
    result_manifest_sha256: str | None
    classification: str | None
    error: str | None
    failure_kind: str | None
    retryable: bool
    previous_hash: str | None
    record_hash: str


def _body(record: TrialRecord) -> dict:
    value = record.__dict__.copy()
    value.pop("record_hash")
    return value


class V21TrialRegistry:
    CONTROL_REL = "docs/gates/g5/runtime_v2_1/control.json"
    REGISTRY_REL = CONTROL_REL
    STATE_REL = CONTROL_REL

    def __init__(self, root: Path) -> None:
        self.root = root
        self.path = root / self.CONTROL_REL
        self.lock_path = self.path.with_suffix(".lock")
        self.state_path = self.path

    def _load(self) -> dict:
        from .state_machine import V21StateMachine
        return V21StateMachine(self.path).load_document()

    @staticmethod
    def _decimal_or_none(value: object, field: str) -> Decimal | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ProtocolViolation(f"result decimal field is not canonical: {field}")
        try:
            rendered = Decimal(value)
        except InvalidOperation as exc:
            raise ProtocolViolation(f"invalid result decimal: {field}") from exc
        if not rendered.is_finite():
            raise ProtocolViolation(f"non-finite result decimal: {field}")
        return rendered

    def _verify_access_log(self, artifact: object, record: TrialRecord) -> None:
        if not isinstance(artifact, dict) or set(artifact) != {
                "policy_sha256", "persistent_path", "persistent_sha256",
                "chain_hash", "records", "forbidden_access_count"}:
            raise ProtocolViolation("partition access result fields mismatch")
        expected_rel = ("artifacts/g5/v2_1/access/"
                        f"{record.trial_id}.attempt-{record.attempt}.jsonl")
        if (artifact["policy_sha256"] != record.partition_policy_sha256 or
                artifact["persistent_path"] != expected_rel or
                artifact["forbidden_access_count"] != 0 or
                not isinstance(artifact["records"], list) or
                not artifact["records"]):
            raise ProtocolViolation("partition access result identity mismatch")
        path = self.root / expected_rel
        if (not path.is_file() or
                sha256_file(path) != artifact["persistent_sha256"]):
            raise ProtocolViolation("persistent partition access log mismatch")
        lines = path.read_bytes().splitlines(keepends=True)
        if len(lines) != len(artifact["records"]):
            raise ProtocolViolation("partition access log length mismatch")
        previous: str | None = None
        for sequence, (line, item) in enumerate(zip(lines, artifact["records"])):
            if (not isinstance(item, dict) or set(item) != {
                    "sequence", "operation", "relative_path", "decision",
                    "reason", "previous_hash", "record_hash"} or
                    canonical_bytes(item) != line or
                    item["sequence"] != sequence or
                    item["previous_hash"] != previous or
                    item["decision"] != "ALLOW"):
                raise ProtocolViolation("partition access log record mismatch")
            body = {key: item[key] for key in (
                "sequence", "operation", "relative_path", "decision", "reason",
                "previous_hash")}
            if logical_hash(body) != item["record_hash"]:
                raise ProtocolViolation("partition access log chain mismatch")
            previous = item["record_hash"]
        if artifact["records"] != [json.loads(line) for line in lines]:
            raise ProtocolViolation("embedded partition access log differs from disk")
        if artifact["chain_hash"] != previous:
            raise ProtocolViolation("partition access terminal hash mismatch")

    def _verify_completed_result(self, record: TrialRecord,
                                 prior: TrialRecord) -> None:
        from .result_writer import ResultWriter
        result_path = self.root / "artifacts/g5/v2_1/results" / record.trial_id
        manifest = ResultWriter.verify(result_path)
        if (sha256_file(result_path / "manifest.json") !=
                record.result_manifest_sha256 or
                manifest.get("trial_id") != record.trial_id):
            raise ProtocolViolation("completed trial result manifest artifact mismatch")
        descriptors = {item["name"]: item for item in manifest["artifacts"]}
        if (len(descriptors) != len(manifest["artifacts"]) or
                set(descriptors) != set(protocol.RESULT_ARTIFACTS) or
                len(manifest["artifacts"]) != len(protocol.RESULT_ARTIFACTS)):
            raise ProtocolViolation("completed trial result inventory mismatch")
        artifacts = {
            name: json.loads((result_path / item["path"]).read_text("ascii"))
            for name, item in descriptors.items()
        }

        expected_run_manifest = {
            "schema_version": "g5.v2_1.run_manifest.v1",
            "trial_id": record.trial_id,
            "protocol_version": "2.1",
            "start_status": prior.status,
            "registry_started_at_utc": prior.timestamp_utc,
            "input_id": protocol.SEALED_INPUT_ID,
            "input_manifest_sha256": record.input_manifest_sha256,
            "partitions": ["warmup", "development"],
            "locked_partitions": ["validation", "test"],
            "scenarios": list(protocol.SCENARIOS),
            "variants": list(protocol.VARIANTS),
            "intervals": list(protocol.INTERVALS),
            "fee_one_way": normalize(protocol.FEE),
            "shortfall_one_way": normalize(protocol.SHORTFALL),
            "funding_series_policy": "same_G3_series_all_scenarios",
            "exit_status": "COMPLETED",
            "error": None,
        }
        if artifacts["run_manifest"] != expected_run_manifest:
            raise ProtocolViolation("completed trial run manifest mismatch")

        expected_keys = set(protocol.REPLICA_KEYS)
        summaries = artifacts["replica_summary"]
        output_names = ("decisions", "fills", "funding", "equity")
        if (not isinstance(summaries, dict) or set(summaries) != expected_keys or
                any(not isinstance(artifacts[name], dict) or
                    set(artifacts[name]) != expected_keys for name in output_names)):
            raise ProtocolViolation("completed trial does not contain 42 exact replicas")
        summary_fields = {
            "variant", "scenario", "interval", "decision_count", "fill_count",
            "funding_event_count", "equity_snapshot_count", "return_count",
            "return_timestamps", "invalid_intervals", "non_evaluable_reasons",
            "invalidity_flags", "complete_30d_blocks", "lower95", "upper95",
            "observed_mean_30d", "final_equity", "realized_pnl",
            "unrealized_pnl", "fees", "funding", "gross_multiple",
            "ledger_hash", "event_order_hash",
        }
        for key in protocol.REPLICA_KEYS:
            summary = summaries[key]
            if not isinstance(summary, dict) or set(summary) != summary_fields:
                raise ProtocolViolation(f"replica summary fields mismatch: {key}")
            variant, scenario, interval = key.split("__")
            if (summary["variant"], summary["scenario"], summary["interval"]) != (
                    variant, scenario, interval):
                raise ProtocolViolation(f"replica summary identity mismatch: {key}")
            if any(not isinstance(artifacts[name][key], list)
                   for name in output_names):
                raise ProtocolViolation(f"replica output type mismatch: {key}")
            expected_counts = {
                "decision_count": len(artifacts["decisions"][key]),
                "fill_count": len(artifacts["fills"][key]),
                "funding_event_count": len(artifacts["funding"][key]),
                "equity_snapshot_count": len(artifacts["equity"][key]),
            }
            if (any(summary[field] != value
                        for field, value in expected_counts.items()) or
                    not isinstance(summary["return_count"], int) or
                    summary["return_count"] < 0 or
                    not isinstance(summary["return_timestamps"], list) or
                    len(summary["return_timestamps"]) != summary["return_count"] or
                    not isinstance(summary["invalid_intervals"], int) or
                    summary["invalid_intervals"] < 0 or
                    not isinstance(summary["non_evaluable_reasons"], dict) or
                    not isinstance(summary["invalidity_flags"], list) or
                    not isinstance(summary["complete_30d_blocks"], int) or
                    summary["complete_30d_blocks"] < 0 or
                    not isinstance(summary["ledger_hash"], str) or
                    not isinstance(summary["event_order_hash"], str) or
                    re.fullmatch(r"[0-9a-f]{64}", summary["ledger_hash"]) is None or
                    re.fullmatch(r"[0-9a-f]{64}", summary["event_order_hash"]) is None):
                raise ProtocolViolation(f"replica output/count mismatch: {key}")

        base = summaries["strategy__base__4h"]
        adverse = summaries["strategy__adverse__4h"]
        if (not isinstance(base["invalidity_flags"], list) or
                not all(isinstance(item, str) for item in base["invalidity_flags"])):
            raise ProtocolViolation("base invalidity flags are malformed")
        complete_blocks = base["complete_30d_blocks"]
        classification = classify(ClassificationInput(
            lower95_base=self._decimal_or_none(base["lower95"], "lower95"),
            upper95_base=self._decimal_or_none(base["upper95"], "upper95"),
            observed_mean_base=self._decimal_or_none(
                base["observed_mean_30d"], "observed_mean_30d"),
            mean_delta_k=protocol.BAND if complete_blocks else None,
            adverse_mean=self._decimal_or_none(
                adverse["observed_mean_30d"], "adverse observed_mean_30d"),
            evaluable_blocks=complete_blocks,
            fee_backfill_turnover_fraction=Decimal(0),
            invalidity_flags=tuple(base["invalidity_flags"])))
        expected_classification = normalize({
            "experiment_valid": classification.experiment_valid,
            "classification": classification.classification,
            "reasons": classification.reasons,
            "objective_authority": "D-27_ONLY",
            "complete_blocks": complete_blocks,
            "lower95_base": base["lower95"],
            "upper95_base": base["upper95"],
            "observed_mean_base": base["observed_mean_30d"],
            "mean_delta_k": protocol.BAND if complete_blocks else None,
            "adverse_mean": adverse["observed_mean_30d"],
            "non_evaluable_intervals": base["invalid_intervals"],
            "non_evaluable_reasons": base["non_evaluable_reasons"],
            "invalidity_flags": base["invalidity_flags"],
        })
        if (expected_classification["experiment_valid"] is not True or
                artifacts["classification"] != expected_classification or
                expected_classification["classification"] != record.classification):
            raise ProtocolViolation("registry classification was not independently reproduced")
        self._verify_access_log(artifacts["partition_access_log"], record)

    def verify_document(self, document: dict, *, verify_artifacts: bool = True
                        ) -> tuple[TrialRecord, ...]:
        from .state_machine import V21StateMachine
        V21StateMachine.verify_records(
            document["state_records"],
            root=self.root if verify_artifacts else None,
            trial_records=document["trial_records"])
        records: list[TrialRecord] = []
        previous: str | None = None
        allowed = {"RESERVED": {"RUNNING", "FAILED_CLOSED"},
                   "RUNNING": {"COMPLETED", "FAILED_CLOSED"},
                   "FAILED_CLOSED": {"RETRY_RUNNING"},
                   "RETRY_RUNNING": {"COMPLETED", "FAILED_CLOSED"}}
        for revision, item in enumerate(document["trial_records"]):
            record = TrialRecord(**item)
            if record.revision != revision or record.previous_hash != previous:
                raise ProtocolViolation("trial registry chain/order mismatch")
            hashes = (record.readiness_hash, record.input_manifest_sha256,
                      record.partition_policy_sha256, record.source_policy_sha256,
                      record.eligibility_sha256,
                      record.readiness_access_log_sha256)
            if (re.fullmatch(r"[0-9a-f]{40}", record.execution_commit) is None or
                    any(re.fullmatch(r"[0-9a-f]{64}", value) is None for value in hashes)):
                raise ProtocolViolation("trial registry evidence hash format mismatch")
            if revision == 0:
                if (record.status != "RESERVED" or record.attempt != 0 or
                        record.budget_before != 1 or record.budget_after != 0):
                    raise ProtocolViolation("first record is not the N=1 reservation")
            else:
                prior = records[-1]
                if (record.trial_id != prior.trial_id or
                        record.status not in allowed.get(prior.status, set())):
                    raise ProtocolViolation("invalid trial registry transition")
                if record.budget_before != 0 or record.budget_after != 0:
                    raise ProtocolViolation("consumed budget changed")
                pinned = ("readiness_hash", "execution_commit", "input_manifest_sha256",
                          "partition_policy_sha256", "source_policy_sha256",
                          "eligibility_sha256", "readiness_access_log_sha256")
                if any(getattr(record, key) != getattr(prior, key) for key in pinned):
                    raise ProtocolViolation("trial evidence changed after reservation")
                if record.status == "RETRY_RUNNING":
                    if (prior.status != "FAILED_CLOSED" or prior.economic_output_present or
                            not prior.retryable or prior.attempt != 0 or record.attempt != 1):
                        raise ProtocolViolation("technical retry policy violated")
                elif record.attempt != prior.attempt:
                    raise ProtocolViolation("unexpected attempt counter change")
            if logical_hash(_body(record)) != record.record_hash:
                raise ProtocolViolation("trial registry hash mismatch")
            if record.status == "FAILED_CLOSED":
                if (not record.error or record.failure_kind not in {
                        "RESULT_STORE_TECHNICAL_FAILURE",
                        "NONRETRYABLE_PROTOCOL_FAILURE"} or
                        record.retryable != (
                            record.failure_kind == "RESULT_STORE_TECHNICAL_FAILURE" and
                            not record.economic_output_present)):
                    raise ProtocolViolation("failed record classification mismatch")
            elif record.failure_kind is not None or record.retryable:
                raise ProtocolViolation("non-failure record carries retry classification")
            if record.status == "COMPLETED" and verify_artifacts:
                self._verify_completed_result(record, records[-1])
            records.append(record)
            previous = record.record_hash
        return tuple(records)

    def verify(self) -> tuple[TrialRecord, ...]:
        return self.verify_document(self._load())

    def _replace(self, document: dict) -> None:
        atomic_write(self.path, canonical_bytes(document))

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    def reserve(self) -> TrialRecord:
        """Derive readiness before and inside the ignored exclusive lock."""
        first = TrialReadinessVerifier(self.root).verify()
        with FileLock(self.lock_path):
            second = TrialReadinessVerifier(self.root).verify()
            if first != second:
                raise ProtocolViolation("readiness changed while acquiring reservation lock")
            document = self._load()
            records = self.verify_document(document)
            if records:
                raise ProtocolViolation("N=1 is already reserved or consumed")
            from .state_machine import V21StateMachine
            states = V21StateMachine.verify_records(
                document["state_records"], root=self.root,
                trial_records=document["trial_records"])
            if not states or states[-1].to_state != "V2_1_TRIAL_AUTHORIZED":
                raise ProtocolViolation("protocol state is not TRIAL_AUTHORIZED")
            body = {
                "revision": 0, "trial_id": second.trial_id,
                "status": "RESERVED", "attempt": 0,
                "budget_before": 1, "budget_after": 0,
                "timestamp_utc": self._now(),
                "readiness_hash": second.attestation_hash,
                "execution_commit": second.execution_commit,
                "input_manifest_sha256": second.input_manifest_sha256,
                "partition_policy_sha256": second.partition_policy_sha256,
                "source_policy_sha256": second.source_policy_sha256,
                "eligibility_sha256": second.eligibility_sha256,
                "readiness_access_log_sha256":
                    second.readiness_access_log_sha256,
                "economic_output_present": False,
                "result_manifest_sha256": None, "classification": None,
                "error": None, "failure_kind": None,
                "retryable": False, "previous_hash": None,
            }
            record = TrialRecord(**body, record_hash=logical_hash(body))
            document["trial_records"].append(record.__dict__)
            V21StateMachine.append_to_document(
                document, "V2_1_TRIAL_AUTHORIZED", "V2_1_N1_RESERVED",
                {"trial_record_sha256": record.record_hash})
            self.verify_document(document)
            self._replace(document)
            return record

    def transition(self, status: str, *, economic_output_present: bool = False,
                   result_manifest_sha256: str | None = None,
                   classification: str | None = None,
                   error: str | None = None,
                   failure_kind: str | None = None,
                   retryable: bool = False) -> TrialRecord:
        with FileLock(self.lock_path):
            document = self._load()
            records = self.verify_document(document)
            if not records:
                raise ProtocolViolation("trial must be reserved first")
            prior = records[-1]
            allowed = {"RESERVED": {"RUNNING", "FAILED_CLOSED"},
                       "RUNNING": {"COMPLETED", "FAILED_CLOSED"},
                       "RETRY_RUNNING": {"COMPLETED", "FAILED_CLOSED"}}
            if status not in allowed.get(prior.status, set()):
                raise ProtocolViolation("invalid or repeated trial transition")
            if status == "COMPLETED" and (
                    not economic_output_present or
                    re.fullmatch(r"[0-9a-f]{64}", result_manifest_sha256 or "") is None or
                    classification not in {"POSITIVE", "NEGATIVE", "INCONCLUSIVE"}):
                raise ProtocolViolation("completed trial requires final economic result")
            if retryable and (status != "FAILED_CLOSED" or
                              economic_output_present or not error or
                              failure_kind != "RESULT_STORE_TECHNICAL_FAILURE"):
                raise ProtocolViolation("retryable requires zero-output technical failure")
            if failure_kind is not None and (
                    status != "FAILED_CLOSED" or
                    failure_kind not in {"RESULT_STORE_TECHNICAL_FAILURE",
                                         "NONRETRYABLE_PROTOCOL_FAILURE"}):
                raise ProtocolViolation("invalid failure classification")
            body = {
                "revision": len(records), "trial_id": prior.trial_id,
                "status": status, "attempt": prior.attempt,
                "budget_before": 0, "budget_after": 0,
                "timestamp_utc": self._now(),
                "readiness_hash": prior.readiness_hash,
                "execution_commit": prior.execution_commit,
                "input_manifest_sha256": prior.input_manifest_sha256,
                "partition_policy_sha256": prior.partition_policy_sha256,
                "source_policy_sha256": prior.source_policy_sha256,
                "eligibility_sha256": prior.eligibility_sha256,
                "readiness_access_log_sha256":
                    prior.readiness_access_log_sha256,
                "economic_output_present": economic_output_present,
                "result_manifest_sha256": result_manifest_sha256,
                "classification": classification, "error": error,
                "failure_kind": failure_kind, "retryable": retryable,
                "previous_hash": prior.record_hash,
            }
            record = TrialRecord(**body, record_hash=logical_hash(body))
            document["trial_records"].append(record.__dict__)
            if status == "COMPLETED":
                from .state_machine import V21StateMachine
                V21StateMachine.append_to_document(
                    document, "V2_1_N1_RESERVED", "V2_1_TRIAL_EXECUTED",
                    {"result_manifest_sha256": result_manifest_sha256 or ""})
            self.verify_document(document)
            self._replace(document)
            return record

    def retry(self) -> TrialRecord:
        with FileLock(self.lock_path):
            document = self._load()
            records = self.verify_document(document)
            if not records or records[-1].status != "FAILED_CLOSED":
                raise ProtocolViolation("technical retry requires FAILED_CLOSED")
            prior = records[-1]
            if prior.economic_output_present or not prior.retryable or prior.attempt != 0:
                raise ProtocolViolation("technical retry budget exhausted or output exists")
            attestation = TrialReadinessVerifier(self.root).verify(
                allow_reserved_runtime=True)
            if (attestation.attestation_hash != prior.readiness_hash or
                    attestation.execution_commit != prior.execution_commit or
                    attestation.trial_id != prior.trial_id or
                    attestation.input_manifest_sha256 != prior.input_manifest_sha256 or
                    attestation.partition_policy_sha256 != prior.partition_policy_sha256 or
                    attestation.source_policy_sha256 != prior.source_policy_sha256 or
                    attestation.eligibility_sha256 != prior.eligibility_sha256 or
                    attestation.readiness_access_log_sha256 !=
                    prior.readiness_access_log_sha256):
                raise ProtocolViolation("technical retry readiness/source changed")
            result_path = self.root / "artifacts/g5/v2_1/results" / prior.trial_id
            if result_path.exists():
                raise ProtocolViolation("technical retry prohibited after result artifact")
            body = {
                **{key: getattr(prior, key) for key in (
                     "trial_id", "readiness_hash", "execution_commit",
                     "input_manifest_sha256", "partition_policy_sha256",
                     "source_policy_sha256", "eligibility_sha256",
                     "readiness_access_log_sha256")},
                "revision": len(records), "status": "RETRY_RUNNING", "attempt": 1,
                "budget_before": 0, "budget_after": 0,
                "timestamp_utc": self._now(), "economic_output_present": False,
                "result_manifest_sha256": None, "classification": None,
                "error": None, "failure_kind": None, "retryable": False,
                "previous_hash": prior.record_hash,
            }
            record = TrialRecord(**body, record_hash=logical_hash(body))
            document["trial_records"].append(record.__dict__)
            self.verify_document(document)
            self._replace(document)
            return record

    def state(self) -> dict:
        records = self.verify()
        if not records:
            return {"reserved": False, "executed": False, "budget_remaining": 1,
                    "results_present": False, "status": "UNRESERVED"}
        last = records[-1]
        return {"reserved": True, "executed": last.status == "COMPLETED",
                "budget_remaining": 0,
                "results_present": any(record.economic_output_present for record in records),
                "status": last.status, "trial_id": last.trial_id,
                "readiness_hash": last.readiness_hash,
                "execution_commit": last.execution_commit,
                "input_manifest_sha256": last.input_manifest_sha256,
                "partition_policy_sha256": last.partition_policy_sha256,
                "source_policy_sha256": last.source_policy_sha256,
                "eligibility_sha256": last.eligibility_sha256,
                "readiness_access_log_sha256":
                    last.readiness_access_log_sha256,
                "control_sha256": sha256_file(self.path)}
