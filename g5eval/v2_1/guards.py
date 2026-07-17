"""Non-forgeable, artifact-derived trial readiness verification."""
from __future__ import annotations

import json
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path

from g5eval.errors import GateBlockedG5, ProtocolViolation

from . import protocol
from .canonical import logical_hash, sha256_file
from .data_access import AccessRecorder, load_sealed_input_bundle

PRETRIAL_REL = "docs/gates/g5/pretrial_v2_1/G5_V2_1_PRETRIAL_FREEZE.json"
AUTHORIZATION_REL = "docs/gates/g5/authorizations/G5_V2_1_TRIAL_AUTHORIZATION_2026-07-16.json"
VALIDATION_REL = "docs/gates/g5/pretrial_v2_1/G5_V2_1_PRETRIAL_VALIDATION_REPORT.json"
EXECUTION_CONTROL_PLANE_EXACT = frozenset({
    "AGENTS.md",
    "docs/CANONICAL_DOCS.json",
    "docs/DOCS_INDEX.md",
    "docs/core/CURRENT_STATE.md",
    "docs/core/OPEN_DECISIONS.md",
    "docs/gates/g5/G5_STATUS.json",
    "docs/gates/g5/README.md",
    "docs/audits/G2_V2_1_INDEPENDENT_FINAL_AUDIT.md",
    "docs/audits/G2_V2_1_INDEPENDENT_FINAL_AUDIT.json",
    protocol.FROZEN_STATUS_REL,
    protocol.FROZEN_HASH_REL,
    "docs/gates/g2/frozen/G2_PREREGISTRATION_v2.1_TRANSITIONS.jsonl",
    "docs/gates/g2/freezes/G2_V2_1_FREEZE_REPORT.md",
    "docs/audits/G2_V2_1_FREEZE_VALIDATION_REPORT.md",
    "docs/gates/g2/candidates/v2.1/G2_PREREGISTRATION_v2.1_STATUS.json",
    AUTHORIZATION_REL,
    "docs/gates/g5/runtime_v2_1/control.json",
    # Delta de certificación quinta ronda autorizado por acto USER 2026-07-16:
    # commit a274f1956684d80426a5277f675c705bab25f56a extendió únicamente el
    # meta-validador y los dos tests que fijan estados de gate, y este guard.
    # Ninguno es superficie económica/ejecutable del trial.
    "bibliografia/validate_research.py",
    "tests/test_g5_preflight_gates.py",
    "tests/test_g5e_evidence.py",
    "tests/test_g5_v2_candidate.py",
    "g5eval/v2_1/guards.py",
})
EXECUTION_CONTROL_PLANE_PREFIXES = ("docs/gates/g5/pretrial_v2_1/",)


def git_output(root: Path, *args: str) -> str:
    """Salida git con columnas porcelain intactas.

    Solo remueve terminadores CR/LF al final del stream: un strip() completo
    destruiria el espacio inicial significativo de lineas como ' M <ruta>'.
    check=True propaga codigo de salida distinto de cero como
    CalledProcessError con stderr capturado.
    """
    result = subprocess.run(["git", *args], cwd=root, check=True,
                            capture_output=True, text=True, encoding="utf-8")
    return result.stdout.rstrip("\r\n")


def commit_tree_hash(root: Path, commit: str) -> str:
    listing = subprocess.run(["git", "ls-tree", "-r", "-z", "--full-tree", commit],
                             cwd=root, check=True, capture_output=True).stdout
    records: list[tuple[str, str]] = []
    for raw in listing.split(b"\x00"):
        if not raw:
            continue
        metadata, name = raw.split(b"\t", 1)
        parts = metadata.decode("ascii").split()
        if parts[1] == "blob":
            records.append((name.decode("utf-8"), parts[2]))
    return logical_hash(records)


def assert_execution_delta_permitted(root: Path, source_commit: str,
                                     execution_commit: str) -> None:
    """Reject every post-source change outside the pretrial control plane."""
    result = subprocess.run(
        ["git", "diff", "--name-only", "-z", source_commit, execution_commit],
        cwd=root, check=True, capture_output=True)
    changed = [raw.decode("utf-8") for raw in result.stdout.split(b"\x00") if raw]
    prohibited = [
        rel for rel in changed
        if rel not in EXECUTION_CONTROL_PLANE_EXACT
        and not any(rel.startswith(prefix)
                    for prefix in EXECUTION_CONTROL_PLANE_PREFIXES)
    ]
    if prohibited:
        raise GateBlockedG5(
            "post-source economic or executable changes detected: "
            + ", ".join(sorted(prohibited)))


def _new_readiness_access_recorder(root: Path) -> AccessRecorder:
    path = (root / "artifacts/g5/v2_1/access/readiness" /
            f"readiness-{uuid.uuid4().hex}.jsonl")
    return AccessRecorder(path)


@dataclass(frozen=True)
class ReadinessAttestation:
    trial_id: str
    execution_commit: str
    source_commit: str
    source_tree_sha256: str
    frozen_sha256: str
    final_config_sha256: str
    ratification_sha256: str
    independent_audit_sha256: str
    pretrial_freeze_sha256: str
    trial_authorization_sha256: str
    input_manifest_sha256: str
    partition_policy_sha256: str
    source_policy_sha256: str
    eligibility_sha256: str
    validation_report_sha256: str
    readiness_access_log_sha256: str

    @property
    def attestation_hash(self) -> str:
        return logical_hash(self.__dict__)


class TrialReadinessVerifier:
    """Constructs readiness exclusively from current files and Git state."""

    def __init__(self, root: Path = protocol.ROOT) -> None:
        self.root = root

    def _json(self, rel: str) -> dict:
        path = self.root / rel
        if not path.is_file():
            raise GateBlockedG5(f"missing readiness artifact: {rel}")
        return json.loads(path.read_text("utf-8"))

    def verify(self, *, allow_reserved_runtime: bool = False) -> ReadinessAttestation:
        protocol.verify_frozen(self.root)
        config = protocol.load_config(self.root, final=True)
        protocol.verify_semantics(config, final=True, root=self.root)
        status = self._json(protocol.FROZEN_STATUS_REL)
        audit = self._json(protocol.AUDIT_REL)
        ratification = self._json(protocol.RATIFICATION_REL)
        pretrial = self._json(PRETRIAL_REL)
        authorization = self._json(AUTHORIZATION_REL)
        validation = self._json(VALIDATION_REL)
        if status.get("independent_audit_passed") is not True:
            raise GateBlockedG5("v2.1 independent audit has not passed")
        counts = audit.get("finding_counts", {})
        if audit.get("verdict") != "PASS" or counts.get("BLOCKER") != 0 or counts.get("MATERIAL") != 0:
            raise GateBlockedG5("independent audit is not zero-blocker/zero-material")
        if ratification.get("human_ratified") is not True:
            raise GateBlockedG5("human ratification is absent")
        if authorization.get("trial_authorized") is not True:
            raise GateBlockedG5("trial authorization is absent")
        if validation.get("verdict") != "PASS":
            raise GateBlockedG5("pretrial validation is not PASS")
        if pretrial.get("status") != "V2_1_PRETRIAL_FROZEN":
            raise GateBlockedG5("pretrial freeze state mismatch")
        if pretrial.get("selection_trial_budget_remaining") != 1:
            raise GateBlockedG5("N=1 is not intact")
        if pretrial.get("selection_trial_reserved") is not False:
            raise GateBlockedG5("selection trial already reserved")
        if pretrial.get("validation_open") is not False or pretrial.get("test_final_locked") is not True:
            raise GateBlockedG5("locked partitions/gates changed")
        frozen_hash = sha256_file(self.root / protocol.FROZEN_REL)
        config_hash = sha256_file(self.root / protocol.FINAL_CONFIG_REL)
        ratification_hash = sha256_file(self.root / protocol.RATIFICATION_REL)
        audit_hash = sha256_file(self.root / protocol.AUDIT_REL)
        expected = pretrial["hashes"]
        observed = {
            "frozen_v2_1_sha256": frozen_hash,
            "final_config_v2_1_sha256": config_hash,
            "ratification_v2_1_sha256": ratification_hash,
            "independent_audit_v2_1_sha256": audit_hash,
        }
        for key, value in observed.items():
            if expected.get(key) != value:
                raise GateBlockedG5(f"pretrial hash mismatch: {key}")
        source_commit = pretrial["source_commit"]
        source_tree = commit_tree_hash(self.root, source_commit)
        if source_tree != pretrial["source_tree_sha256"]:
            raise GateBlockedG5("source commit tree mismatch")
        implementation_commit = status.get("implementation_source_commit")
        implementation_tree = status.get("implementation_source_tree_sha256")
        if (not isinstance(implementation_commit, str) or
                not isinstance(implementation_tree, str) or
                commit_tree_hash(self.root, implementation_commit) != implementation_tree):
            raise GateBlockedG5("frozen implementation source pin mismatch")
        try:
            git_output(self.root, "merge-base", "--is-ancestor",
                       implementation_commit, source_commit)
        except subprocess.CalledProcessError as exc:
            raise GateBlockedG5(
                "audited refreeze is not descended from implementation source") from exc
        assert_execution_delta_permitted(self.root, implementation_commit,
                                         source_commit)
        if (audit.get("audited_commit") != source_commit or
                audit.get("audited_tree_sha256") != source_tree or
                audit.get("frozen_v2_1_sha256") != frozen_hash or
                audit.get("final_config_v2_1_sha256") != config_hash or
                audit.get("ratification_v2_1_sha256") != ratification_hash):
            raise GateBlockedG5("audit is not bound to the executable source/freeze")
        dirty = [line[3:].replace("\\", "/")
                 for line in git_output(self.root, "status", "--porcelain").splitlines()]
        runtime_allowed = {
            "docs/gates/g5/runtime_v2_1/control.json",
        } if allow_reserved_runtime else set()
        if any(path not in runtime_allowed for path in dirty):
            raise GateBlockedG5("working tree is not clean")
        execution_commit = git_output(self.root, "rev-parse", "HEAD")
        try:
            git_output(self.root, "merge-base", "--is-ancestor", source_commit,
                       execution_commit)
        except subprocess.CalledProcessError as exc:
            raise GateBlockedG5(
                "execution commit is not descended from audited refreeze") from exc
        assert_execution_delta_permitted(self.root, source_commit,
                                         execution_commit)
        input_rel = pretrial["input_manifest_path"]
        if input_rel != protocol.SEALED_INPUT_MANIFEST_REL:
            raise GateBlockedG5("pretrial does not name the single sealed input")
        recorder = _new_readiness_access_recorder(self.root)
        _input_root, manifest, policy_hash = load_sealed_input_bundle(
            self.root, recorder)
        input_manifest_path = self.root / protocol.SEALED_INPUT_MANIFEST_REL
        source_policy_path = self.root / protocol.SEALED_POLICY_REL
        if sha256_file(input_manifest_path) != pretrial["hashes"]["input_manifest_sha256"]:
            raise GateBlockedG5("input manifest byte hash mismatch")
        if policy_hash != pretrial["hashes"]["partition_access_policy_sha256"]:
            raise GateBlockedG5("partition access policy hash mismatch")
        if sha256_file(source_policy_path) != pretrial["hashes"]["source_policy_sha256"]:
            raise GateBlockedG5("source policy byte hash mismatch")
        eligibility_hash = logical_hash(manifest["eligibility"])
        if eligibility_hash != pretrial["hashes"]["eligibility_sha256"]:
            raise GateBlockedG5("D-25 eligibility hash mismatch")
        trial_material = {
            "protocol": "2.1", "source_commit": source_commit,
            "execution_commit": execution_commit,
            "frozen": frozen_hash, "config": config_hash,
            "ratification": ratification_hash, "audit": audit_hash,
            "pretrial": sha256_file(self.root / PRETRIAL_REL),
            "authorization": sha256_file(self.root / AUTHORIZATION_REL),
            "input": sha256_file(input_manifest_path),
        }
        trial_id = f"g5-v2.1-{logical_hash(trial_material)[:20]}"
        return ReadinessAttestation(
            trial_id=trial_id, execution_commit=execution_commit,
            source_commit=source_commit,
            source_tree_sha256=pretrial["source_tree_sha256"],
            frozen_sha256=frozen_hash, final_config_sha256=config_hash,
            ratification_sha256=ratification_hash,
            independent_audit_sha256=audit_hash,
            pretrial_freeze_sha256=sha256_file(self.root / PRETRIAL_REL),
            trial_authorization_sha256=sha256_file(self.root / AUTHORIZATION_REL),
            input_manifest_sha256=sha256_file(input_manifest_path),
            partition_policy_sha256=policy_hash,
            source_policy_sha256=sha256_file(source_policy_path),
            eligibility_sha256=eligibility_hash,
            validation_report_sha256=sha256_file(self.root / VALIDATION_REL),
            readiness_access_log_sha256=sha256_file(recorder.path))
