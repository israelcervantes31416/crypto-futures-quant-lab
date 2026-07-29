"""Deterministic B20 resilience stress; all execution is synthetic NOT_ALPHA."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path

from b8realtime.demo_rest import DemoRestError, UnknownExecutionState

from .config import (
    B20ConfigError, DEMO_HOST, assert_authenticated_url, runtime_root)
from .execution import (
    DemoAdapter, ExecutionController, ExecutionError, TradeManager,
    client_order_id)
from .market import (
    IpBanned, MarketState, PublicRest, RateLimited)
from .portfolio import PortfolioRiskMonitor
from .safety import (
    AccountArbiter, AccountBusy, ExecutionPermit, KillSwitch)
from .storage import B20Store, CriticalEvidence
from .types import (
    DataQuality, Direction, ExecutionPlan, FeatureSnapshot, MarketEvent)

LEVEL_EVENTS = {
    "quick": 2_500,
    "medium": 25_000,
    "full": 120_000,
}


def _event(index: int, symbols: tuple[str, ...]) -> MarketEvent:
    duplicate = index > 0 and index % 25 == 0
    identity = index - 1 if duplicate else index
    symbol = symbols[identity % len(symbols)]
    event_time = 1_800_000_000_000 + identity
    if (index // len(symbols)) % 2 == 1 and not duplicate:
        event_time -= 1_000
    price = 100.0 + (identity % 500) / 100
    return MarketEvent(
        event_id=f"stress-{identity}",
        symbol=symbol, kind="book_ticker",
        event_time_ms=event_time,
        received_time_ms=1_800_000_010_000 + index,
        sequence=identity, source="SYNTHETIC_STRESS_NOT_ALPHA",
        payload={
            "bid_price": price, "bid_quantity": 10.0,
            "ask_price": price + 0.01, "ask_quantity": 10.0})


def _expected_digest(count: int) -> str:
    digest = hashlib.sha256()
    for index in range(count):
        duplicate = index > 0 and index % 25 == 0
        identity = index - 1 if duplicate else index
        digest.update(
            f"stress-{identity}|{not duplicate}\n".encode("ascii"))
    return digest.hexdigest()


class _FakeRest:
    base_url = DEMO_HOST

    def __init__(self, *, server_offset=0):
        self.server_offset = int(server_offset)
        self.now = 1_800_000_000_000
        self.position_amounts: dict[str, float] = {}
        self.orders: dict[str, dict] = {}
        self.query_sequences: dict[str, list[dict]] = {}

    def server_time(self):
        return self.now + self.server_offset

    def set_timestamp_provider(self, _provider):
        return None

    def account_state(self):
        return {"totalMarginBalance": "5000"}

    def exchange_info(self):
        filters = [
            {"filterType": "LOT_SIZE", "stepSize": "0.001"},
            {"filterType": "MIN_NOTIONAL", "notional": "5"},
            {"filterType": "PRICE_FILTER", "tickSize": "0.01"},
        ]
        return {"symbols": [
            {"symbol": symbol, "status": "TRADING",
             "filters": filters}
            for symbol in ("BTCUSDT", "ETHUSDT", "SOLUSDT")]}

    def position_mode(self):
        return {"dualSidePosition": False}

    def positions(self):
        return [
            {"symbol": symbol, "positionAmt": str(amount)}
            for symbol, amount in self.position_amounts.items()
            if abs(amount) > 1e-12]

    def open_orders(self):
        return [
            order for order in self.orders.values()
            if order["status"] in {"NEW", "PARTIALLY_FILLED"}]

    def query_order(self, symbol, client_order_id):
        sequence = self.query_sequences.get(client_order_id)
        if sequence:
            result = sequence.pop(0)
            self.orders[client_order_id] = result
            return result
        if client_order_id not in self.orders:
            raise DemoRestError("synthetic order absent")
        return self.orders[client_order_id]

    def cancel_order(self, symbol, client_order_id):
        self.orders[client_order_id]["status"] = "CANCELED"
        return self.orders[client_order_id]


class _FakeAdapter:
    def __init__(self, rest: _FakeRest):
        self.rest = rest
        self.unknown_once = False
        self.new_once = False
        self.send_calls = 0

    def send(self, _permit, plan, client_id):
        self.send_calls += 1
        if self.new_once:
            self.new_once = False
            response = {
                "symbol": plan.symbol, "clientOrderId": client_id,
                "status": "NEW", "executedQty": "0",
                "avgPrice": "0", "orderId": self.send_calls}
            self.rest.orders[client_id] = response
            return response
        signed = (
            plan.quantity if plan.direction == Direction.LONG
            else -plan.quantity)
        self.rest.position_amounts[plan.symbol] = (
            self.rest.position_amounts.get(plan.symbol, 0.0) + signed)
        response = {
            "symbol": plan.symbol, "clientOrderId": client_id,
            "status": "FILLED", "executedQty": str(plan.quantity),
            "avgPrice": "100", "orderId": self.send_calls}
        self.rest.orders[client_id] = response
        if self.unknown_once:
            self.unknown_once = False
            raise UnknownExecutionState("synthetic timeout")
        return response


def _plan(intent: str, symbol="BTCUSDT") -> ExecutionPlan:
    return ExecutionPlan(
        intent_id=intent, symbol=symbol, direction=Direction.LONG,
        style="TAKER", quantity=0.01, limit_price=None,
        reduce_only=False, urgency=1.0, fill_probability=0.99,
        queue_timeout_seconds=1, maximum_slippage_bps=8,
        expected_cost=0.001, expected_net_edge=0.01,
        allowed=True, block_reason=None)


def _execution_drills(root: Path) -> dict:
    rest = _FakeRest()
    adapter = _FakeAdapter(rest)
    store = B20Store(root / "execution.sqlite3")
    evidence = CriticalEvidence(root / "execution-evidence")
    kill = KillSwitch(root / "execution-kill.json")
    now = 1_800_000_000_000
    permit = ExecutionPermit(
        "stress", "DEMO", DEMO_HOST,
        ("BTCUSDT", "ETHUSDT", "SOLUSDT"),
        now, now + 60_000, True, "synthetic")
    controller = ExecutionController(
        store, evidence, adapter, kill,
        now_ms=lambda: now, sleep=lambda _: None)
    adapter.unknown_once = True
    first = _plan("unknown-resolve")
    resolved = controller.execute(permit, first, {})
    duplicate_blocked = False
    try:
        controller.execute(permit, first, store.positions())
    except ExecutionError:
        duplicate_blocked = True
    unknown_send_calls = adapter.send_calls
    adapter.new_once = True
    original = _plan("maker-original", "ETHUSDT")
    controller.execute(permit, original, store.positions())
    original_id = client_order_id("maker-original", "open")
    replacement = _plan("maker-replacement", "ETHUSDT")
    replaced = controller.cancel_replace(
        permit, original, replacement, original_id,
        replacement_number=1)
    partial_plan = _plan("partial-fill", "SOLUSDT")
    partial_id = client_order_id("partial-fill", "open")
    rest.query_sequences[partial_id] = [
        {
            "symbol": "SOLUSDT", "clientOrderId": partial_id,
            "status": "PARTIALLY_FILLED", "executedQty": "0.004",
            "avgPrice": "100", "orderId": 77},
        {
            "symbol": "SOLUSDT", "clientOrderId": partial_id,
            "status": "FILLED", "executedQty": "0.01",
            "avgPrice": "100", "orderId": 77},
    ]
    partial = controller.await_order(
        partial_plan, partial_id, attempts=2, interval=0)
    chain = evidence.journal.verify_chain()
    result = {
        "unknown_resolved_without_resend": (
            resolved["status"] == "FILLED" and unknown_send_calls == 1),
        "duplicate_intent_blocked": duplicate_blocked,
        "cancel_replace": (
            replaced["status"] == "FILLED"
            and rest.orders[original_id]["status"] == "CANCELED"),
        "partial_then_filled": partial["status"] == "FILLED",
        "critical_evidence_chain": chain["ok"],
        "kill_remained_inactive": not kill.active,
    }
    store.close()
    return result


def _safety_drills(root: Path) -> dict:
    rate = PublicRest(
        {"BTCUSDT"},
        transport=lambda *_: (429, {}, {"Retry-After": "3"}),
        sleep=lambda _: None, minimum_interval=0)
    retry_after = None
    try:
        rate.open_interest("BTCUSDT")
    except RateLimited as exc:
        retry_after = exc.retry_after
    banned = PublicRest(
        {"BTCUSDT"}, transport=lambda *_: (418, {}, {}),
        sleep=lambda _: None, minimum_interval=0)
    ban_count = 0
    for _ in range(2):
        try:
            banned.open_interest("BTCUSDT")
        except IpBanned:
            ban_count += 1
    guard = False
    try:
        assert_authenticated_url(
            "https://example.invalid/fapi/v1/time")
    except B20ConfigError:
        guard = True
    collision = AccountArbiter(
        root / "account.lock",
        process_probe=lambda: ["B13_DEMO72"],
        now_ms=lambda: 1_800_000_000_000)
    collision_blocked = False
    try:
        collision.acquire_permit(
            ["BTCUSDT"],
            {"status": "PASS", "unknown_orders": 0,
             "foreign_positions": 0})
    except AccountBusy:
        collision_blocked = True
    skew_adapter = DemoAdapter(
        ["BTCUSDT"], rest=_FakeRest(server_offset=120_000),
        now_ms=lambda: 1_800_000_000_000)
    clock_skew_blocked = (
        skew_adapter.preflight({})["status"] == "FAIL")
    monitor = PortfolioRiskMonitor(
        daily_loss_stop=0.05, campaign_drawdown_stop=0.10)
    monitor.initialize(5_000)
    daily = monitor.check(4_749)
    drawdown_monitor = PortfolioRiskMonitor(
        daily_loss_stop=1.0, campaign_drawdown_stop=0.10)
    drawdown_monitor.initialize(5_000)
    drawdown_monitor.check(5_500)
    drawdown = drawdown_monitor.check(4_900)
    manager = TradeManager(forced_flat_minute_utc=23 * 60 + 40)
    snapshot = FeatureSnapshot(
        "BTCUSDT", 1_800_000_000_000,
        {"last_price": 100, "atr": 1,
         "order_flow_imbalance": 0},
        DataQuality.GOOD, 0, ("SYNTHETIC",))
    from .execution import ManagedPosition
    position = ManagedPosition(
        "BTCUSDT", Direction.LONG, 1, 100, 98,
        1_800_000_000_000, 2, 100, 100)
    forced = manager.manage(
        position, snapshot,
        ((1_800_000_000_000 // 86_400_000) * 86_400_000)
        + (23 * 60 + 41) * 60_000,
        edge_alive=True)
    stale = MarketState(("BTCUSDT",)).snapshot(
        "BTCUSDT", 1_800_000_000_000)
    return {
        "http_429_retry_after": retry_after == 3,
        "http_418_sticky_halt": ban_count == 2,
        "mainnet_authenticated_guard": guard,
        "account_collision_blocked": collision_blocked,
        "clock_skew_blocked": clock_skew_blocked,
        "daily_loss_hard_stop": (
            daily == (False, "DAILY_LOSS_HARD_STOP")),
        "drawdown_hard_stop": (
            drawdown == (False, "CAMPAIGN_DRAWDOWN_HARD_STOP")),
        "forced_flat": (
            forced[0].reason == "FORCED_FLAT_DAILY"),
        "stale_data_detected": stale.quality == DataQuality.STALE,
    }


def run_stress(level="quick", *, root: Path | None = None) -> dict:
    if level not in LEVEL_EVENTS:
        raise ValueError(f"unknown stress level: {level}")
    count = LEVEL_EVENTS[level]
    symbols = (
        "BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT",
        "XRPUSDT", "ADAUSDT", "DOGEUSDT", "LINKUSDT")
    state = MarketState(symbols)
    digest = hashlib.sha256()
    accepted = 0
    for index in range(count):
        event = _event(index, symbols)
        inserted = state.ingest(event)
        accepted += int(inserted)
        digest.update(
            f"{event.event_id}|{inserted}\n".encode("ascii"))
    with tempfile.TemporaryDirectory() as temporary:
        drill_root = Path(temporary)
        store = B20Store(drill_root / "state.sqlite3")
        one = _event(1, symbols)
        sqlite_exact_once = (
            store.insert_event(one) and not store.insert_event(one))
        evidence = CriticalEvidence(drill_root / "recovery")
        evidence.append("STRESS_CHECKPOINT", {
            "level": level, "events": count})
        evidence.write_checkpoint({
            "level": level, "accepted": accepted})
        recovered = evidence.recover()
        recovery = (
            recovered == {"level": level, "accepted": accepted})
        execution = _execution_drills(drill_root)
        safety = _safety_drills(drill_root)
        store.close()
    checks = {
        "event_count": count == LEVEL_EVENTS[level],
        "out_of_order": state.out_of_order >= count // 10,
        "duplicates": state.duplicates >= count // 30,
        "determinism": digest.hexdigest() == _expected_digest(count),
        "sqlite_exact_once": sqlite_exact_once,
        "recovery": recovery,
        **execution,
        **safety,
    }
    classification = (
        "STRESS_PASS" if all(checks.values()) else "STRESS_FAIL")
    result = {
        "schema": "b20-deterministic-stress-v1",
        "classification": classification,
        "level": level,
        "events_submitted": count,
        "events_accepted": accepted,
        "out_of_order_events": state.out_of_order,
        "duplicate_events": state.duplicates,
        "deterministic_sha256": digest.hexdigest(),
        "checks": checks,
        "pnl_classification": "EXECUTION_STRESS_NOT_ALPHA",
        "economic_evidence_credit": False,
        "profitable_strategy_demonstrated": False,
    }
    if root is not None:
        output = Path(root) / "stress" / f"{level}.json"
        output.parent.mkdir(parents=True, exist_ok=True)
        temporary = output.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps(result, indent=1, sort_keys=True) + "\n",
            encoding="utf-8", newline="\n")
        os.replace(temporary, output)
        result["artifact"] = str(output)
    return result


def run_and_write(level="quick") -> dict:
    return run_stress(level, root=runtime_root())
