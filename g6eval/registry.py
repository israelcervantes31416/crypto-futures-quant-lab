"""Control atómico G6: máquina de estados + presupuestos independientes.

Presupuestos `validation` y `test_opening` (total=1 cada uno) viven en un
único documento atómico. El control REAL solo puede operarse si el status
canónico declara `g6_authorized=true`; con G6 no autorizado, toda operación
sobre la raíz real es rechazada fail-closed, de modo que las pruebas
sintéticas jamás pueden decrementar presupuestos reales.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from g5eval.errors import GateBlockedG5 as GateBlockedG6
from g5eval.errors import ProtocolViolation
from g5eval.v2_1.canonical import atomic_write, canonical_bytes, logical_hash
from g5eval.v2_1.registry import FileLock

from . import protocol, state_machine

CONTROL_REL = "docs/gates/g6/runtime/control.json"
SCHEMA_VERSION = "g6.runtime_control.v1"

_RESERVE_GATE_STATE = {
    "validation": "G6_VALIDATION_AUTHORIZED",
    "test_opening": "G6_TEST_OPEN_AUTHORIZED",
}


def empty_control() -> dict:
    return {"schema_version": SCHEMA_VERSION, "state_records": [],
            "budget_records": {name: [] for name in protocol.BUDGETS}}


@dataclass(frozen=True)
class BudgetRecord:
    budget: str
    revision: int
    action: str
    budget_before: int
    budget_after: int
    human_act_sha256: str
    previous_hash: str | None
    record_hash: str


def _budget_body(record: BudgetRecord) -> dict:
    return {"budget": record.budget, "revision": record.revision,
            "action": record.action, "budget_before": record.budget_before,
            "budget_after": record.budget_after,
            "human_act_sha256": record.human_act_sha256,
            "previous_hash": record.previous_hash}


class G6Control:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.path = root / CONTROL_REL
        self.lock_path = self.path.with_suffix(".lock")
        self._assert_operable()

    def _assert_operable(self) -> None:
        status_path = self.root / protocol.STATUS_REL
        if status_path.is_file():
            status = json.loads(status_path.read_text("utf-8"))
            if status.get("g6_authorized") is not True:
                raise GateBlockedG6(
                    "G6 is not authorized: real control plane is fail-closed; "
                    "synthetic tests must use an isolated root")

    def _load(self) -> dict:
        if not self.path.exists():
            return empty_control()
        document = json.loads(self.path.read_text("ascii"))
        if (set(document) != {"schema_version", "state_records",
                              "budget_records"} or
                document.get("schema_version") != SCHEMA_VERSION or
                set(document.get("budget_records", {})) != set(protocol.BUDGETS)):
            raise ProtocolViolation("G6 runtime control schema mismatch")
        return document

    def verify(self) -> dict:
        document = self._load()
        state_machine.verify_records(document["state_records"])
        for name in protocol.BUDGETS:
            self._verify_budget(document, name)
        return document

    def _verify_budget(self, document: dict, name: str) -> list[BudgetRecord]:
        records: list[BudgetRecord] = []
        previous: str | None = None
        remaining = 1
        for revision, item in enumerate(document["budget_records"][name]):
            record = BudgetRecord(**item)
            if (record.budget != name or record.revision != revision or
                    record.previous_hash != previous or
                    logical_hash(_budget_body(record)) != record.record_hash):
                raise ProtocolViolation(f"G6 budget chain mismatch: {name}")
            if record.action != "RESERVE":
                raise ProtocolViolation(f"G6 budget action invalid: {name}")
            if record.budget_before != remaining or record.budget_after != remaining - 1:
                raise ProtocolViolation(f"G6 budget arithmetic mismatch: {name}")
            remaining = record.budget_after
            previous = record.record_hash
            records.append(record)
        if remaining < 0:
            raise ProtocolViolation(f"G6 budget overdrawn: {name}")
        return records

    def budget_remaining(self, name: str) -> int:
        if name not in protocol.BUDGETS:
            raise ProtocolViolation(f"unknown G6 budget: {name}")
        document = self.verify()
        return 1 - len(document["budget_records"][name])

    def state(self) -> str | None:
        document = self.verify()
        records = state_machine.verify_records(document["state_records"])
        return records[-1].to_state if records else None

    def transition(self, expected_state: str | None, to_state: str,
                   evidence: dict[str, str]) -> None:
        with FileLock(self.lock_path):
            document = self.verify()
            state_machine.append(document["state_records"], expected_state,
                                 to_state, evidence)
            self._replace(document)

    def reserve(self, name: str, *, human_act_sha256: str) -> BudgetRecord:
        """Reserva atómica 1→0; una segunda reserva es imposible."""
        if name not in protocol.BUDGETS:
            raise ProtocolViolation(f"unknown G6 budget: {name}")
        import re
        if re.fullmatch(r"[0-9a-f]{64}", human_act_sha256 or "") is None:
            raise ProtocolViolation("budget reserve requires a human act hash")
        with FileLock(self.lock_path):
            document = self.verify()
            records = state_machine.verify_records(document["state_records"])
            current = records[-1].to_state if records else None
            if current != _RESERVE_GATE_STATE[name]:
                raise GateBlockedG6(
                    f"budget {name} requires state {_RESERVE_GATE_STATE[name]}")
            existing = document["budget_records"][name]
            if existing:
                raise ProtocolViolation(
                    f"G6 budget already reserved or consumed: {name}")
            body = {"budget": name, "revision": 0, "action": "RESERVE",
                    "budget_before": 1, "budget_after": 0,
                    "human_act_sha256": human_act_sha256,
                    "previous_hash": None}
            record = BudgetRecord(**body, record_hash=logical_hash(body))
            existing.append(record.__dict__)
            self.verify()
            self._replace(document)
            return record

    def _replace(self, document: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(self.path, canonical_bytes(document))
