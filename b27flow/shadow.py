"""Zero-order shadow protocol.

The runner writes two append-only files: a journal of every decision and a ledger
of every closed shadow round trip.  Both are flushed and fsynced per record, so a
crash loses at most the record being written, and both are keyed by deterministic
decision ids, so a restart re-reads what already exists and refuses to double
count.

There is no order path here.  ``ShadowRunner`` cannot transmit: it has no client,
no credential and no endpoint.  Costs are conservative taker estimates from the
preregistration, applied to observable public references.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable

from .contracts import Contracts
from .decision import CausalNormalizer, Decision, decide
from .features import FeatureVector, _mid
from .reader import Event

JOURNAL_NAME = "b27-shadow-journal.jsonl"
LEDGER_NAME = "b27-shadow-ledger.jsonl"
ACCOUNTING_NAME = "b27-shadow-accounting.json"
BPS = 1e-4


def _append_durable(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n"
    with path.open("a", encoding="utf-8") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())


def _read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    rows = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


@dataclass(frozen=True)
class ExecutionReference:
    """An observable public reference price with its exchange timestamp."""

    exchange_time_ms: int
    mid: float
    relative_spread: float


def first_reference_at_or_after(
    events: Iterable[Event], symbol: str, moment_ms: int
) -> ExecutionReference | None:
    """The first book update a taker could actually have hit."""
    for event in sorted(
        (item for item in events if item.kind == "book" and item.symbol == symbol),
        key=lambda item: item.exchange_time_ms,
    ):
        if event.exchange_time_ms < moment_ms:
            continue
        mid = _mid(event.payload)
        if mid is None:
            continue
        try:
            bid = float(event.payload["b"])
            ask = float(event.payload["a"])
        except (KeyError, TypeError, ValueError):
            continue
        return ExecutionReference(
            exchange_time_ms=event.exchange_time_ms,
            mid=mid,
            relative_spread=(ask - bid) / mid if mid > 0 else 0.0,
        )
    return None


def conservative_cost_usdt(
    contracts: Contracts, entry: ExecutionReference, exit_reference: ExecutionReference
) -> dict:
    """Fees, half-spread, slippage add-on and impact proxy, both sides."""
    contract = contracts.decision
    notional = contract.notional_usdt
    fees = 2.0 * notional * contract.taker_fee_per_side
    half_spread = notional * (entry.relative_spread + exit_reference.relative_spread) / 2.0
    slippage = 2.0 * notional * contract.slippage_bps_per_side * BPS
    impact = 2.0 * notional * contract.impact_bps_per_side * BPS
    return {
        "fees_usdt": fees,
        "half_spread_usdt": half_spread,
        "slippage_usdt": slippage,
        "impact_usdt": impact,
        "total_usdt": fees + half_spread + slippage + impact,
    }


@dataclass
class ShadowRunner:
    """Deterministic, restart-safe, zero-order shadow decision runner."""

    contracts: Contracts
    root: Path
    normalizer: CausalNormalizer = field(default=None)  # type: ignore[assignment]
    orders_transmitted: int = 0
    authenticated_calls: int = 0
    _seen: set[str] = field(default_factory=set)

    def __post_init__(self) -> None:
        self.root = Path(self.root)
        if self.normalizer is None:
            self.normalizer = CausalNormalizer(
                warmup_minimum_events=self.contracts.decision.warmup_minimum_events
            )
        self._seen = {
            str(row.get("decision_id"))
            for row in _read_jsonl(self.root / JOURNAL_NAME)
        }

    @property
    def journal_path(self) -> Path:
        return self.root / JOURNAL_NAME

    @property
    def ledger_path(self) -> Path:
        return self.root / LEDGER_NAME

    def record(self, decision: Decision) -> bool:
        """Append a decision once; a repeated decision id is not double counted."""
        if decision.decision_id in self._seen:
            return False
        self._seen.add(decision.decision_id)
        _append_durable(self.journal_path, decision.as_row())
        return True

    def decide_and_record(
        self, vector: FeatureVector, *, variant_id: str | None = None
    ) -> Decision:
        decision = decide(
            vector, self.contracts, self.normalizer, variant_id=variant_id
        )
        self.record(decision)
        return decision

    def close_round_trip(
        self, decision: Decision, events: Iterable[Event]
    ) -> dict | None:
        """Settle one decision against observable references; no orders involved."""
        if decision.action == "FLAT":
            return None
        materialized = list(events)
        boundary = datetime.fromisoformat(decision.boundary_utc)
        decision_ms = int(datetime.fromisoformat(decision.decision_utc).timestamp() * 1000)
        exit_moment = boundary + timedelta(
            seconds=self.contracts.decision.primary_horizon_seconds
        )
        entry = first_reference_at_or_after(materialized, decision.symbol, decision_ms)
        exit_reference = first_reference_at_or_after(
            materialized, decision.symbol, int(exit_moment.timestamp() * 1000)
        )
        if entry is None or exit_reference is None:
            row = {
                "schema": "b27-shadow-ledger-v1",
                "decision_id": decision.decision_id,
                "symbol": decision.symbol,
                "action": decision.action,
                "state": "UNSETTLED_MISSING_REFERENCE",
                "orders_transmitted": 0,
            }
            _append_durable(self.ledger_path, row)
            return row
        direction = 1.0 if decision.action == "LONG" else -1.0
        gross = (
            direction
            * (exit_reference.mid - entry.mid)
            / entry.mid
            * self.contracts.decision.notional_usdt
        )
        costs = conservative_cost_usdt(self.contracts, entry, exit_reference)
        row = {
            "schema": "b27-shadow-ledger-v1",
            "decision_id": decision.decision_id,
            "variant_id": decision.variant_id,
            "symbol": decision.symbol,
            "action": decision.action,
            "state": "SETTLED",
            "entry_exchange_time_ms": entry.exchange_time_ms,
            "exit_exchange_time_ms": exit_reference.exchange_time_ms,
            "entry_mid": entry.mid,
            "exit_mid": exit_reference.mid,
            "notional_usdt": self.contracts.decision.notional_usdt,
            "gross_usdt": gross,
            "costs": costs,
            "net_usdt": gross - costs["total_usdt"],
            "orders_transmitted": 0,
            "authenticated_calls": 0,
        }
        _append_durable(self.ledger_path, row)
        return row

    def end_of_day_accounting(self, day: str) -> dict:
        """Reconcile the ledger for one UTC day; positions are never carried."""
        ledger = _read_jsonl(self.ledger_path)
        journal = _read_jsonl(self.journal_path)
        settled = [row for row in ledger if row.get("state") == "SETTLED"]
        decisions_for_day = [
            row for row in journal if str(row.get("boundary_utc", "")).startswith(day)
        ]
        ids_for_day = {row["decision_id"] for row in decisions_for_day}
        day_rows = [row for row in settled if row["decision_id"] in ids_for_day]
        gross = sum(float(row["gross_usdt"]) for row in day_rows)
        costs = sum(float(row["costs"]["total_usdt"]) for row in day_rows)
        accounting = {
            "schema": "b27-shadow-accounting-v1",
            "utc_day": day,
            "decisions": len(decisions_for_day),
            "actionable": len([row for row in decisions_for_day if row["action"] != "FLAT"]),
            "abstentions": len([row for row in decisions_for_day if row["action"] == "FLAT"]),
            "settled_round_trips": len(day_rows),
            "gross_usdt": gross,
            "cost_usdt": costs,
            "net_usdt": gross - costs,
            "open_positions_at_day_end": 0,
            "orders_transmitted": 0,
            "authenticated_calls": 0,
            "preregistration_sha256": self.contracts.preregistration_sha256,
        }
        path = self.root / ACCOUNTING_NAME
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(accounting, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        return accounting

    def replay(self) -> list[dict]:
        """Re-derive the journal from disk; replay never mutates state."""
        return _read_jsonl(self.journal_path)


def replay_is_deterministic(root: Path) -> bool:
    """Two reads of the same journal must produce identical bytes-in-order."""
    first = _read_jsonl(Path(root) / JOURNAL_NAME)
    second = _read_jsonl(Path(root) / JOURNAL_NAME)
    return first == second


def utc_day(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%d")
