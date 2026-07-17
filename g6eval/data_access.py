"""Acceso a particiones G6: deny-by-default y fases explícitas (D-28/D-39)."""
from __future__ import annotations

from dataclasses import dataclass, field

from g5eval.errors import GateBlockedG5 as GateBlockedG6
from g5eval.v2_1.canonical import logical_hash

PHASE_ALLOWED = {
    "A": frozenset({"metadata_only"}),
    "B": frozenset({"validation"}),
    "C": frozenset({"test"}),
}


@dataclass
class PartitionAccessLog:
    """Registro hash-encadenado de decisiones de acceso."""
    records: list[dict] = field(default_factory=list)

    def record(self, phase: str, partition: str, decision: str,
               reason: str) -> None:
        previous = self.records[-1]["record_hash"] if self.records else None
        body = {"sequence": len(self.records), "phase": phase,
                "partition": partition, "decision": decision,
                "reason": reason, "previous_hash": previous}
        self.records.append({**body, "record_hash": logical_hash(body)})

    @property
    def chain_hash(self) -> str | None:
        return self.records[-1]["record_hash"] if self.records else None


class G6PartitionGuard:
    """Deny-by-default: sin fase activa nada es accesible; test exige la
    attestation canónica, verificada INTERNAMENTE (corrección G6E-m01): el
    guard nunca confía en un booleano del llamador.
    """

    def __init__(self, log: PartitionAccessLog | None = None) -> None:
        self.log = log or PartitionAccessLog()
        self._phase: str | None = None
        self._test_attested = False

    def enter_phase(self, phase: str, *, test_attestation=None) -> None:
        if phase not in PHASE_ALLOWED:
            raise GateBlockedG6(f"unknown G6 phase: {phase}")
        if phase == "C":
            from .guards import (TestOpeningAttestation,
                                 verify_test_opening_attestation)
            if not isinstance(test_attestation, TestOpeningAttestation):
                self.log.record(phase, "test", "DENY",
                                "phase C without canonical attestation")
                raise GateBlockedG6(
                    "test phase requires the canonical attestation object")
            try:
                verify_test_opening_attestation(test_attestation)
            except GateBlockedG6:
                self.log.record(phase, "test", "DENY",
                                "attestation failed internal verification")
                raise
        self._phase = phase
        self._test_attested = phase == "C"

    def check(self, partition: str) -> None:
        phase = self._phase
        if phase is None:
            self.log.record("none", partition, "DENY", "no active phase")
            raise GateBlockedG6("partition access without an active phase")
        if partition not in PHASE_ALLOWED[phase]:
            self.log.record(phase, partition, "DENY",
                            f"partition outside phase {phase}")
            raise GateBlockedG6(
                f"partition {partition} is not accessible in phase {phase}")
        if partition == "test" and not self._test_attested:
            self.log.record(phase, partition, "DENY", "attestation missing")
            raise GateBlockedG6("test partition requires attestation")
        self.log.record(phase, partition, "ALLOW", f"phase {phase}")
