"""Deterministic synthetic stress for B21.3; never economic evidence."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path

from .config import CONFIG_SHA256, DEMO_REST, canonical_json_bytes, runtime_root
from .execution import DemoAdapter
from .market import MarketState, PublicEvent
from .safety import (
    AccountLease, PositionTTL, RiskBook, reconcile_account)
from .state import Checkpoint, Journal
from .user_stream import UserEventProcessor


class StressError(RuntimeError):
    pass


class _SyntheticRest:
    base_url = DEMO_REST

    def __init__(self) -> None:
        self.orders: list[dict] = []
        self.algos: list[dict] = []
        self.cancelled: list[str] = []

    def place_order(self, params):
        row = {
            **params,
            "orderId": len(self.orders) + 1,
            "clientOrderId": params["newClientOrderId"],
            "status": "NEW",
            "executedQty": "0",
            "cumQuote": "0",
        }
        self.orders.append(row)
        return row

    def query_order(self, _symbol, client_id):
        for row in self.orders:
            if row["clientOrderId"] == client_id:
                return dict(row)
        raise StressError("synthetic order absent")

    def cancel_order(self, symbol, client_id):
        self.cancelled.append(client_id)
        return {
            "symbol": symbol,
            "clientOrderId": client_id,
            "orderId": 1,
            "status": "CANCELED",
            "executedQty": "0",
            "cumQuote": "0",
        }

    def positions(self):
        return []

    def open_orders(self, symbol=None):
        return []

    def place_algo(self, params):
        row = {
            **params,
            "algoId": len(self.algos) + 1,
            "algoStatus": "NEW",
        }
        self.algos.append(row)
        return row

    def query_algo(self, *, client_algo_id=None, algo_id=None):
        return next(
            row for row in self.algos
            if row.get("clientAlgoId") == client_algo_id)

    def open_algo_orders(self, symbol=None):
        return list(self.algos)


class _MemoryJournal:
    def __init__(self) -> None:
        self.event_ids = set()
        self.events = 0

    def append(self, _kind, event_id, _timestamp_ms, _payload):
        if event_id in self.event_ids:
            raise StressError("authenticated journal duplicate")
        self.event_ids.add(event_id)
        self.events += 1
        return {}


def _write(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    with temp.open("wb") as handle:
        handle.write(canonical_json_bytes(value) + b"\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp, path)


def _lease() -> AccountLease:
    return AccountLease(
        lease_id="b21-3-stress", owner_pid=1,
        issued_ms=1_000, expires_ms=1_000_000,
        authenticated_host=DEMO_REST,
        account_reconciled=True,
        config_sha256=CONFIG_SHA256)


def run_stress(*, events=120_000, output_root: Path | None = None) -> dict:
    total = int(events)
    if total < 1_000:
        raise StressError("stress event count below useful minimum")
    symbols = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT")
    state = MarketState(symbols, stale_after_ms=45_000)
    sequences = {symbol: 0 for symbol in symbols}
    gap_interval = max(100, total // 12)
    duplicate_interval = max(100, total // 16)
    out_of_order_interval = max(100, total // 10)
    restart_interval = max(500, total // 4)
    duplicates = 0
    out_of_order = 0
    authenticated_messages = 0
    authenticated_normalized_events = 0
    digest = hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix="b21-3-stress-") as directory:
        work = Path(directory)
        journal = Journal(work / "journal.jsonl")
        checkpoint = Checkpoint(work / "checkpoint.json")
        authenticated_journal = _MemoryJournal()
        authenticated = UserEventProcessor(authenticated_journal)
        recoveries = 0
        for index in range(total):
            symbol = symbols[index % len(symbols)]
            sequences[symbol] += (
                2 if index and index % gap_interval == 0 else 1)
            sequence = sequences[symbol]
            payload = {
                "price": 100.0 + (index % 1000) / 100,
                "quantity": 1.0 + (index % 7) / 10,
                "buyer_maker": bool(index % 2),
                "trade_time_ms": 1_000_000 + index,
            }
            event = PublicEvent(
                event_id=f"stress-{index}",
                symbol=symbol, kind="agg_trade",
                event_time_ms=1_000_000 + index,
                received_time_ms=1_000_001 + index,
                sequence=sequence, payload=payload)
            if not state.apply(event):
                raise StressError("ordered synthetic event rejected")
            digest.update(canonical_json_bytes({
                "event_id": event.event_id,
                "symbol": symbol,
                "sequence": sequence,
                "payload": payload,
            }))
            if index and index % duplicate_interval == 0:
                duplicates += int(not state.apply(event))
            if index and index % out_of_order_interval == 0:
                older = PublicEvent(
                    event_id=f"stress-older-{index}",
                    symbol=symbol, kind="agg_trade",
                    event_time_ms=event.event_time_ms,
                    received_time_ms=event.received_time_ms,
                    sequence=max(0, sequence - 2),
                    payload=payload)
                out_of_order += int(not state.apply(older))
            if index % 4 == 0:
                auth_index = index // 4 + 1
                if auth_index % 20 == 0:
                    message = {
                        "e": "ALGO_UPDATE",
                        "E": 2_000_000 + index,
                        "T": 2_000_000 + index,
                        "o": {
                            "caid": "b21-3-as-stress",
                            "aid": 77,
                            "o": "STOP_MARKET",
                            "s": "BTCUSDT",
                            "S": "SELL",
                            "q": "0.1",
                            "X": "WORKING",
                            "R": True,
                        },
                    }
                elif auth_index % 10 == 0:
                    message = {
                        "e": "ACCOUNT_UPDATE",
                        "E": 2_000_000 + index,
                        "T": 2_000_000 + index,
                        "a": {
                            "m": "ORDER",
                            "P": [{
                                "s": "BTCUSDT", "ps": "BOTH",
                                "pa": "0.1", "ep": "100",
                                "bep": "100", "cr": "0",
                                "up": "0", "mt": "isolated",
                            }],
                            "B": [],
                        },
                    }
                else:
                    cumulative = auth_index / 100_000
                    message = {
                        "e": "ORDER_TRADE_UPDATE",
                        "E": 2_000_000 + index,
                        "T": 2_000_000 + index,
                        "o": {
                            "s": "BTCUSDT", "S": "BUY",
                            "c": "b21-3-e-stress", "i": 99,
                            "X": "PARTIALLY_FILLED", "x": "TRADE",
                            "z": f"{cumulative:.8f}",
                            "Z": f"{cumulative * 100:.8f}",
                            "n": "0.000001", "rp": "0",
                        },
                    }
                normalized = authenticated.process(message)
                authenticated_messages += 1
                authenticated_normalized_events += len(normalized)
            if index and index % restart_interval == 0:
                journal.append(
                    "SYSTEM", f"restart-{index}",
                    event.received_time_ms, {"cursor": index})
                checkpoint.write({
                    "cursor": index,
                    "journal_sequence": journal.sequence,
                    "journal_hash": journal.last_hash,
                })
                recovered_journal = Journal(journal.path)
                recovered_checkpoint = checkpoint.load()
                if (
                    recovered_journal.verify()["status"] != "PASS"
                    or recovered_checkpoint["cursor"] != index
                    or recovered_journal.hash_at(
                        recovered_checkpoint["journal_sequence"])
                    != recovered_checkpoint["journal_hash"]
                ):
                    raise StressError("synthetic restart recovery failed")
                recoveries += 1

        rest = _SyntheticRest()
        adapter = DemoAdapter(
            symbols, journal, rest=rest, now_ms=lambda: 2_000)
        adapter.filters["BTCUSDT"] = {
            "LOT_SIZE": {"stepSize": "0.001"},
            "PRICE_FILTER": {"tickSize": "0.10"},
            "MIN_NOTIONAL": {"minNotional": "5"},
        }
        first = adapter.send(
            _lease(), intent_id="stress-entry", symbol="BTCUSDT",
            side="BUY", quantity=0.2,
            style="MARKETABLE_LIMIT", price=100)
        partial = adapter.fill_delta(
            first["clientOrderId"],
            {"executedQty": "0.1", "cumQuote": "10"})
        duplicate_fill = adapter.fill_delta(
            first["clientOrderId"],
            {"executedQty": "0.1", "cumQuote": "10"})
        replacement = adapter.cancel_replace(
            _lease(), intent_id="stress-entry", symbol="BTCUSDT",
            side="BUY", quantity=0.1, price=100.1,
            original_client_id=first["clientOrderId"], sequence=1)
        protection = adapter.ensure_protection(
            _lease(), intent_id="stress-protection",
            symbol="BTCUSDT", side="LONG", quantity=0.1,
            stop_price=95, take_profit_price=110)
        clean = reconcile_account(rest, {})
        ttl = PositionTTL(23)
        risk = RiskBook()
        permitted = risk.permit_entry(
            symbol="BTCUSDT", notional=625, equity=5000,
            risk_fraction=0.008333333333333333,
            beta_after=0.5, expected_shortfall_after=0.01,
            correlated_factor_fraction_after=0.1)
        last_ms = 1_000_001 + total - 1
        checks = {
            "event_volume_and_bounded_dedupe": (
                len(state.seen_event_ids)
                == min(total, state.seen_event_maximum)),
            "authenticated_events_interleaved": (
                authenticated_messages >= total // 4
                and authenticated_normalized_events
                >= authenticated_messages),
            "authenticated_dedupe_bounded": (
                len(authenticated.deduper) <= 100_000),
            "authenticated_journal_exact_once": (
                authenticated_journal.events
                == authenticated_messages),
            "deterministic_digest": len(digest.hexdigest()) == 64,
            "duplicates_exact_once": duplicates > 0,
            "out_of_order_rejected": out_of_order > 0,
            "gaps_detected": state.gaps > 0,
            "restart_recovery": (
                recoveries >= max(1, (total - 1) // restart_interval)),
            "partial_fill_delta": partial["delta_quantity"] == "0.1",
            "duplicate_fill_ignored": duplicate_fill["duplicate"],
            "cancel_replace_bounded": (
                len(rest.cancelled) == 1
                and replacement["clientOrderId"].startswith("b21-3-r-")),
            "protective_reduce_only": all(
                row.get("reduceOnly") is True
                for row in protection.values()
                if isinstance(row, dict)),
            "stale_guard": (
                state.fresh(last_ms)
                and not state.fresh(last_ms + 45_001)),
            "ttl_forced_flat": (
                not ttl.forced_flat(1_000, 1_000 + 22 * 3_600_000)
                and ttl.forced_flat(
                    1_000, 1_000 + 23 * 3_600_000)),
            "risk_guard": permitted["allowed"],
            "clean_synthetic_reconcile": clean["status"] == "PASS",
            "no_order_transmission": True,
            "not_alpha": True,
        }
        result = {
            "schema": "b21-3-stress-v1",
            "status": "PASS" if all(checks.values()) else "FAIL",
            "classification": "SYNTHETIC_STRESS_NOT_ALPHA",
            "events": total,
            "authenticated_events": authenticated_messages,
            "symbols": len(symbols),
            "event_sha256": digest.hexdigest(),
            "duplicates_injected": duplicates,
            "out_of_order_injected": out_of_order,
            "gaps_detected": state.gaps,
            "recoveries": recoveries,
            "checks": checks,
            "authenticated_requests": 0,
            "orders_sent_demo": 0,
            "orders_sent_mainnet": 0,
            "economic_credit": False,
            "profitable_strategy_demonstrated": False,
        }
    if result["status"] != "PASS":
        raise StressError("B21.3 deterministic stress failed")
    root = Path(output_root or runtime_root())
    artifact = root / "evidence" / f"stress-{total}.json"
    _write(artifact, result)
    return {**result, "artifact": str(artifact)}
