"""Guards G6: attestation de apertura de test (D-39), gate de G7 (D-40) y
anti-tuning. Todo es fail-closed y ningún guard produce autorizaciones."""
from __future__ import annotations

import re
from dataclasses import dataclass

from g5eval.errors import GateBlockedG5 as GateBlockedG6
from g5eval.errors import ProtocolViolation

from . import protocol

_SHA256 = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class TestOpeningAttestation:
    """Precondiciones D-39 de la apertura única del test; todas obligatorias."""
    validation_classification: str
    evaluable_blocks: int
    frozen_sha256: str
    final_config_sha256: str
    audit_blocker_count: int
    audit_material_count: int
    early_test_access_count: int
    adaptive_tuning_detected: bool
    human_act_sha256: str
    timestamp_utc: str
    opening_log_path: str


def verify_test_opening_attestation(attestation: TestOpeningAttestation) -> None:
    """D-39: sin cada precondición exacta, la apertura es imposible."""
    if attestation.validation_classification != "PASS":
        raise GateBlockedG6("test opening requires validation PASS (POSITIVE)")
    if attestation.evaluable_blocks < protocol.MIN_COMPLETE_BLOCKS:
        raise GateBlockedG6("test opening requires >=12 evaluable blocks")
    if (attestation.frozen_sha256 != protocol.FROZEN_SHA256 or
            attestation.final_config_sha256 != protocol.FINAL_CONFIG_SHA256):
        raise GateBlockedG6("test opening requires identical frozen rules")
    if attestation.audit_blocker_count != 0 or attestation.audit_material_count != 0:
        raise GateBlockedG6("test opening requires audit BLOCKER=0/MATERIAL=0")
    if attestation.early_test_access_count != 0:
        raise GateBlockedG6("early test access detected: opening prohibited")
    if attestation.adaptive_tuning_detected:
        raise GateBlockedG6("adaptive tuning detected: opening prohibited")
    if _SHA256.fullmatch(attestation.human_act_sha256 or "") is None:
        raise GateBlockedG6("test opening requires a hashed human act")
    if not attestation.timestamp_utc or not attestation.opening_log_path:
        raise GateBlockedG6("test opening requires timestamp and log (D-28)")


def g7_remains_blocked(classification: str, *,
                       post_result_audit_valid: bool) -> bool:
    """D-40: FAIL/INCONCLUSIVE/NON_EVALUABLE bloquean; PASS auditado deja G7
    únicamente pendiente de un mandato humano nuevo. Nunca autoriza."""
    if classification not in protocol.CLASSIFICATIONS:
        raise ProtocolViolation("unknown G6 classification")
    if classification != "PASS":
        return True
    return not post_result_audit_valid


def assert_g7_never_auto(status: dict) -> None:
    if status.get("g7_authorized") is not False:
        raise GateBlockedG6("g7_authorized must remain false in every G6 state")


def assert_hard_blocks(status: dict) -> None:
    for key in ("testnet_authorized", "live_authorized",
                "real_money_authorized"):
        if status.get(key) is not False:
            raise GateBlockedG6(f"hard block violated: {key}")


def assert_no_adaptive_change(frozen_params: dict, runtime_params: dict) -> None:
    """Anti-tuning: cualquier divergencia paramétrica tras observación es
    fail-closed; el cambio legítimo exige nueva versión + refreeze + auditoría."""
    if frozen_params != runtime_params:
        raise GateBlockedG6(
            "parameter divergence from frozen contract: adaptive selection "
            "prohibited; requires new protocol version, refreeze and audit")


def verify_human_act(act: dict) -> str:
    """Un acto humano es un artefacto verificable: autoridad USER + hash."""
    if act.get("authority") != "USER":
        raise GateBlockedG6("human act must carry USER authority")
    digest = act.get("act_sha256", "")
    if _SHA256.fullmatch(digest) is None:
        raise GateBlockedG6("human act must be bound to a SHA-256 artifact")
    return digest
