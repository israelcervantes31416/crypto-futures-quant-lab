"""Offline checks for the candidate, human ratification and frozen v2 chain."""
from __future__ import annotations

import json
import re
from pathlib import Path

from g5eval.errors import ProtocolViolation

from . import protocol


def _type_matches(value, expected: str) -> bool:
    return {
        "object": isinstance(value, dict),
        "array": isinstance(value, list),
        "string": isinstance(value, str),
        "integer": isinstance(value, int) and not isinstance(value, bool),
        "boolean": isinstance(value, bool),
    }.get(expected, False)


def validate_top_level_schema(instance: dict, schema: dict) -> None:
    """Validate the deliberately closed top-level subset used by both schemas."""
    required = set(schema.get("required", []))
    missing = sorted(required - set(instance))
    if missing:
        raise ProtocolViolation(f"schema required fields missing: {missing}")
    properties = schema.get("properties", {})
    if schema.get("additionalProperties") is False:
        extra = sorted(set(instance) - set(properties))
        if extra:
            raise ProtocolViolation(f"schema additional properties: {extra}")
    for key, rules in properties.items():
        if key not in instance:
            continue
        value = instance[key]
        if "const" in rules and value != rules["const"]:
            raise ProtocolViolation(f"schema const mismatch: {key}")
        if "type" in rules and not _type_matches(value, rules["type"]):
            raise ProtocolViolation(f"schema type mismatch: {key}")
        if isinstance(value, str) and len(value) < rules.get("minLength", 0):
            raise ProtocolViolation(f"schema minLength mismatch: {key}")
        if "pattern" in rules and not re.fullmatch(rules["pattern"], value):
            raise ProtocolViolation(f"schema pattern mismatch: {key}")


def validate_candidate_bundle(root: Path = protocol.ROOT) -> dict:
    config = protocol.load_candidate_config(root)
    schema = json.loads((root / protocol.SCHEMA_REL).read_text(encoding="utf-8"))
    validate_top_level_schema(config, schema)
    protocol.assert_protocol_invariants(config)
    costs = protocol.load_cost_config(root)
    expected = {name: str(rate) for name, rate in protocol.SHORTFALLS.items()}
    if costs.get("shortfall", {}).get("scenarios") != expected:
        raise ProtocolViolation("cost/config shortfall mismatch")
    if costs.get("fee", {}).get("rate_per_side") != str(protocol.FEE_RATE):
        raise ProtocolViolation("cost/config fee mismatch")
    return {
        "verdict": "VALID_CANDIDATE_BLOCKED_PENDING_RATIFICATION",
        "candidate_config_sha256": protocol.candidate_config_sha256(root),
        "shortfalls": expected,
        "fee_rate_per_side": str(protocol.FEE_RATE),
    }


def validate_future_ratification(record: dict, root: Path = protocol.ROOT) -> None:
    schema = json.loads((root / protocol.RATIFICATION_SCHEMA_REL)
                        .read_text(encoding="utf-8"))
    validate_top_level_schema(record, schema)
    if record["candidate_config_sha256"] != protocol.candidate_config_sha256(root):
        raise ProtocolViolation("ratification does not bind the candidate config")


def validate_ratification_record(root: Path = protocol.ROOT) -> dict:
    record = json.loads((root / protocol.RATIFICATION_REL).read_text(encoding="utf-8"))
    validate_future_ratification(record, root)
    return record


def _verify_frozen_manifest(root: Path) -> str:
    manifest = (root / protocol.FROZEN_MANIFEST_REL).read_text(encoding="ascii")
    expected = (f"{protocol.FROZEN_V2_SHA256}  {protocol.FROZEN_REL}\n")
    if manifest != expected:
        raise ProtocolViolation("frozen v2 manifest is not canonical")
    actual = protocol.sha256_file(protocol.FROZEN_REL, root)
    if actual != protocol.FROZEN_V2_SHA256:
        raise ProtocolViolation("frozen v2 document hash mismatch")
    return actual


def validate_final_bundle(root: Path = protocol.ROOT) -> dict:
    validate_candidate_bundle(root)
    ratification = validate_ratification_record(root)
    config = protocol.load_final_config(root)
    schema = json.loads((root / protocol.FINAL_SCHEMA_REL).read_text(encoding="utf-8"))
    validate_top_level_schema(config, schema)
    protocol.assert_final_protocol_invariants(config)
    costs = protocol.load_final_cost_config(root)
    expected = {name: str(rate) for name, rate in protocol.SHORTFALLS.items()}
    if costs.get("shortfall", {}).get("scenarios") != expected:
        raise ProtocolViolation("final cost/config shortfall mismatch")
    if costs.get("fee", {}).get("rate_per_side") != str(protocol.FEE_RATE):
        raise ProtocolViolation("final cost/config fee mismatch")
    status = protocol.load_frozen_status(root)
    if status.get("status") not in {
            "G2_V2_RATIFIED_AND_FROZEN_PENDING_INDEPENDENT_AUDIT",
            "G2_V2_FROZEN_INDEPENDENT_AUDIT_FAILED_N1_INTACT"}:
        raise ProtocolViolation("frozen v2 status mismatch")
    if status.get("final_config_sha256") != protocol.final_config_sha256(root):
        raise ProtocolViolation("frozen status does not bind final config")
    if status.get("ratification_json_sha256") != protocol.sha256_file(
            protocol.RATIFICATION_REL, root):
        raise ProtocolViolation("frozen status does not bind ratification record")
    frozen_hash = _verify_frozen_manifest(root)
    if status.get("frozen_sha256") != frozen_hash:
        raise ProtocolViolation("frozen status does not bind frozen document")
    verdict = ("VALID_FROZEN_INDEPENDENT_AUDIT_FAILED_N1_INTACT"
               if status.get("independent_audit_verdict") == "FAIL"
               else "VALID_RATIFIED_FROZEN_PENDING_INDEPENDENT_AUDIT")
    return {
        "verdict": verdict,
        "source_candidate_config_sha256": ratification["candidate_config_sha256"],
        "final_config_sha256": protocol.final_config_sha256(root),
        "frozen_v2_sha256": frozen_hash,
        "shortfalls": expected,
        "fee_rate_per_side": str(protocol.FEE_RATE),
        "trial_authorized": False,
    }
