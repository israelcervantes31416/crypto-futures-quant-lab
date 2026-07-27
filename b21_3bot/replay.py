"""B21.3.1 offline lifecycle replay, driving the very same decision code.

The replay does not reimplement the strategy or the lifecycle: it instantiates
``FrozenChampion``, ``IntentResolver`` and ``PositionBook`` — the same classes
the live Demo runtime uses — and steps them over a slot sequence.  A divergence
between this replay and the runtime therefore means the runtime is applying
logic that lives outside the shared, testable core, which is exactly what the
premature-exit P0 was.

Scope, stated honestly: this establishes parity of *decisions and lifecycle
transitions* given identical inputs (records, entry signals, marks, safety and
portfolio context).  It does not by itself establish economic parity, because
fees, funding, slippage and partial fills come from the exchange; that is what
the Demo probe and campaign measure.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict

from .config import RUNTIME_CONTRACT_VERSION, canonical_json_bytes
from .intent import (
    DEFAULT_HORIZONS, EXIT_ACTIONS, HoldingHorizons, IntentResolver,
    PositionBook, PositionRecord, SafetyContext)
from .strategy import FrozenChampion

M15_MS = 900_000


def plan_fingerprint(plan) -> dict:
    """The lifecycle-relevant fields compared for parity, in a stable form."""
    payload = plan if isinstance(plan, dict) else plan.payload()
    return {
        "symbol": payload["symbol"],
        "action": payload["action"],
        "slot_ms": int(payload["slot_ms"]),
        "reason": payload["reason"],
        "exit_reason": payload["exit_reason"],
        "side": payload["side"],
        "target_quantity": payload["target_quantity"],
        "target_notional_fraction": payload["target_notional_fraction"],
        "leverage_level": payload["leverage_level"],
        "leverage": payload["leverage"],
        "risk_fraction": payload["risk_fraction"],
        "held_ms": payload["held_ms"],
        "blocks": list(payload["blocks"] or ()),
    }


def fingerprint_hash(rows) -> str:
    return hashlib.sha256(canonical_json_bytes(list(rows))).hexdigest()


class LifecycleReplay:
    """Steps the shared decision core over a slot sequence."""

    def __init__(self, *, symbols, horizons: HoldingHorizons = DEFAULT_HORIZONS,
                 resize_up_authorized: bool = False,
                 maximum_positions: int = 3) -> None:
        self.symbols = tuple(sorted(symbols))
        self.champion = FrozenChampion(
            maximum_positions=maximum_positions, symbol_order=self.symbols)
        self.resolver = IntentResolver(
            horizons=horizons, resize_up_authorized=resize_up_authorized)
        self.book = PositionBook(horizons=horizons)
        self.events: list[dict] = []
        self.trades: list[dict] = []

    # ------------------------------------------------------------ helpers
    def _marks(self, latest: dict) -> dict:
        marks = {}
        for symbol in self.book.records:
            row = latest.get(symbol) or {}
            price = (
                row.get("mark_price") or row.get("bid_price")
                or self.book.records[symbol].average_entry_price)
            marks[symbol] = float(price)
        return marks

    def _open_from_plan(self, plan, *, latest: dict, slot_ms: int,
                        equity: float) -> None:
        """Deterministic simulated entry: filled at this slot's mark."""
        row = latest.get(plan.symbol) or {}
        price = float(
            row.get("ask_price" if plan.side == "LONG" else "bid_price")
            or row.get("mark_price") or 0.0)
        if price <= 0:
            return
        fraction = float(plan.target_notional_fraction or 0.0)
        notional = equity * fraction
        quantity = notional / price if price > 0 else 0.0
        if quantity <= 0:
            return
        record = PositionRecord(
            trade_id=f"replay-{plan.symbol}-{slot_ms}",
            symbol=plan.symbol, side=plan.side,
            entry_intent_slot=slot_ms,
            first_fill_ms=slot_ms,
            last_fill_ms=slot_ms,
            average_entry_price=price,
            original_quantity=quantity,
            current_quantity=quantity,
            isolated_margin=notional / max(int(plan.leverage or 1), 1),
            leverage=int(plan.leverage or 1),
            leverage_level=int(plan.leverage_level or 0),
            initial_risk_fraction=float(plan.risk_fraction or 0.0),
            current_risk_fraction=float(plan.risk_fraction or 0.0),
            entry_regime="REPLAY",
            lifecycle_state="HELD",
            last_action=plan.action)
        self.book.open(record)
        self.champion.mark_entered(plan.symbol, slot_ms)

    # --------------------------------------------------------------- step
    def step(self, *, slot_ms: int, histories: dict, latest: dict,
             eligible_symbols=None, portfolio_context: dict | None = None,
             safety: SafetyContext | None = None,
             equity: float = 5_000.0) -> dict:
        decision = self.champion.evaluate(
            histories, latest, slot_ms,
            eligible_symbols=(
                set(eligible_symbols) if eligible_symbols is not None
                else set(histories)),
            portfolio_context=portfolio_context)
        forced_flat = (
            decision.abstention_reason == "HISTORICAL_FORCED_FLAT")
        intent = self.resolver.resolve(
            slot_ms=slot_ms,
            records=self.book.records,
            entry_signals=decision.entry_signals,
            entry_candidates=decision.entry_candidates,
            forced_flat=forced_flat,
            marks=self._marks(latest),
            safety=safety)
        for symbol, plan in sorted(intent.plans.items()):
            self.events.append(plan_fingerprint(plan))
            self.book.apply_plan(plan)
        # exits settle immediately in the replay; the runtime settles them
        # through the exchange, which is why economic parity needs the probe
        for plan in intent.exits():
            if plan.symbol in self.book.records:
                record = self.book.close(
                    plan.symbol, exit_reason=plan.exit_reason)
                self.trades.append({
                    "symbol": record.symbol,
                    "side": record.side,
                    "trade_id": record.trade_id,
                    "first_fill_ms": record.first_fill_ms,
                    "exit_slot_ms": plan.slot_ms,
                    "held_ms": plan.held_ms,
                    "exit_reason": plan.exit_reason,
                    "leverage": record.leverage,
                    "leverage_level": record.leverage_level,
                    "quantity": record.original_quantity,
                })
        for symbol in intent.new_entries:
            plan = intent.plans[symbol]
            self._open_from_plan(
                plan, latest=latest, slot_ms=slot_ms, equity=equity)
        return {
            "slot_ms": slot_ms,
            "decision": decision,
            "intent": intent,
            "open_symbols": sorted(self.book.records),
        }

    # ------------------------------------------------------------ reports
    def event_matrix(self) -> list[dict]:
        return list(self.events)

    def trade_matrix(self) -> list[dict]:
        return list(self.trades)

    def report(self) -> dict:
        actions: dict[str, int] = {}
        for row in self.events:
            actions[row["action"]] = actions.get(row["action"], 0) + 1
        exits = [row for row in self.events if row["action"] in EXIT_ACTIONS]
        return {
            "schema": "b21-3-1-lifecycle-replay-v1",
            "runtime_contract_version": RUNTIME_CONTRACT_VERSION,
            "slots": len({row["slot_ms"] for row in self.events}),
            "events": len(self.events),
            "actions": dict(sorted(actions.items())),
            "exit_reasons": dict(sorted({
                reason: sum(
                    1 for row in exits if row["exit_reason"] == reason)
                for reason in {row["exit_reason"] for row in exits}
            }.items())),
            "round_trips": len(self.trades),
            "event_matrix_sha256": fingerprint_hash(self.events),
            "trade_matrix_sha256": fingerprint_hash(self.trades),
            "economic_parity_established": False,
            "economic_parity_note": (
                "decision and lifecycle parity only; fees, funding, slippage "
                "and partial fills come from the exchange and are measured by "
                "the Demo probe and campaign"),
        }


def compare_matrices(runtime_rows, replay_rows) -> dict:
    """Field-by-field lifecycle comparison; no tolerance for differences."""
    differences = []
    for index, (left, right) in enumerate(
            zip(runtime_rows, replay_rows)):
        for field in sorted(set(left) | set(right)):
            if left.get(field) != right.get(field):
                differences.append({
                    "index": index,
                    "slot_ms": left.get("slot_ms", right.get("slot_ms")),
                    "symbol": left.get("symbol", right.get("symbol")),
                    "field": field,
                    "runtime": left.get(field),
                    "replay": right.get(field),
                })
    return {
        "schema": "b21-3-1-replay-parity-v1",
        "runtime_events": len(runtime_rows),
        "replay_events": len(replay_rows),
        "length_match": len(runtime_rows) == len(replay_rows),
        "differences": differences[:50],
        "difference_count": len(differences),
        "status": (
            "PASS" if not differences
            and len(runtime_rows) == len(replay_rows) else "FAIL"),
        "runtime_sha256": fingerprint_hash(runtime_rows),
        "replay_sha256": fingerprint_hash(replay_rows),
    }


def main(argv=None) -> int:  # pragma: no cover - operator convenience
    import argparse

    parser = argparse.ArgumentParser(prog="b21-3-1-replay")
    parser.add_argument("--report", action="store_true")
    args = parser.parse_args(argv)
    if args.report:
        print(json.dumps({
            "runtime_contract_version": RUNTIME_CONTRACT_VERSION,
            "horizons": asdict(DEFAULT_HORIZONS),
        }, indent=2, sort_keys=True))
    return 0
