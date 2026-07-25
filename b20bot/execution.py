"""Asymmetric exits, winner-only pyramiding and Demo execution optimizer."""
from __future__ import annotations

import hashlib
import json
import math
import time
from dataclasses import asdict, dataclass, replace
from decimal import Decimal, ROUND_DOWN

from b13bot.demo72 import B13DemoRest
from b8realtime.demo_auth import EnvFileCredentialProvider
from b8realtime.demo_rest import (
    DemoRestError, UnknownExecutionState)

from .config import DEMO_HOST, assert_authenticated_url
from .safety import (
    AccountReconciler, ExecutionPermit, KillSwitch, SafetyError)
from .storage import B20Store, CriticalEvidence, StorageError
from .types import (
    AllocationDecision, Direction, ExecutionPlan, FeatureSnapshot, RankingRow)


class ExecutionError(RuntimeError):
    pass


def client_order_id(intent_id: str, phase: str, sequence=0) -> str:
    digest = hashlib.sha256(
        f"{intent_id}|{phase}|{sequence}".encode("utf-8")).hexdigest()[:22]
    value = f"b20-{phase[:1].lower()}-{digest}"
    if len(value) > 36:
        raise ExecutionError("B20 clientOrderId exceeds exchange limit")
    return value


class B20DemoRest(B13DemoRest):
    """B13-proven signed transport, extended only within a B20 symbol permit."""
    def __init__(self, credentials, allowed_symbols, **kwargs) -> None:
        super().__init__(credentials, allowed_symbols, **kwargs)
        if self.base_url != DEMO_HOST:
            raise ExecutionError("B20 Demo REST host drift")

    def set_leverage(self, symbol: str, leverage: int) -> dict:
        if symbol not in self.b13_symbols or not 1 <= int(leverage) <= 10:
            raise DemoRestError("B20 leverage outside champion bounds")
        assert_authenticated_url(self.base_url + "/fapi/v1/leverage")
        return self._request("POST", "/fapi/v1/leverage", {
            "symbol": symbol, "leverage": int(leverage),
        }, signed=True)

    def place_limit_order(self, *, symbol: str, side: str, quantity: str,
                          price: str, client_order_id: str,
                          reduce_only: bool, maker_only: bool) -> dict:
        if symbol not in self.b13_symbols or side not in {"BUY", "SELL"}:
            raise DemoRestError("unapproved B20 Demo limit parameters")
        if not client_order_id.startswith("b20-") or len(client_order_id) > 36:
            raise DemoRestError("invalid B20 clientOrderId")
        if Decimal(quantity) <= 0 or Decimal(price) <= 0:
            raise DemoRestError("B20 limit quantity/price must be positive")
        assert_authenticated_url(self.base_url + "/fapi/v1/order")
        return self._request("POST", "/fapi/v1/order", {
            "symbol": symbol, "side": side, "type": "LIMIT",
            "timeInForce": "GTX" if maker_only else "GTC",
            "quantity": quantity, "price": price,
            "newClientOrderId": client_order_id,
            "reduceOnly": reduce_only,
        }, signed=True, unknown_on_transport=True)

    def place_market_order(self, *, symbol: str, side: str, quantity: str,
                           client_order_id: str, reduce_only: bool) -> dict:
        if not client_order_id.startswith("b20-"):
            raise DemoRestError("non-B20 order id blocked")
        assert_authenticated_url(self.base_url + "/fapi/v1/order")
        return super().place_market_order(
            symbol=symbol, side=side, quantity=quantity,
            client_order_id=client_order_id, reduce_only=reduce_only)


class ExecutionOptimizer:
    def __init__(self, *, safety_multiplier=2.0,
                 maximum_slippage_bps=8.0,
                 maker_queue_timeout=20) -> None:
        self.safety_multiplier = float(safety_multiplier)
        self.maximum_slippage_bps = float(maximum_slippage_bps)
        self.maker_queue_timeout = int(maker_queue_timeout)

    def plan(self, allocation: AllocationDecision,
             ranking: RankingRow, snapshot: FeatureSnapshot,
             *, intent_id: str, reduce_only=False) -> ExecutionPlan:
        price = snapshot.values.get("last_price", 0.0)
        if price <= 0:
            return self._blocked(
                allocation, intent_id, "NO_PRICE", reduce_only)
        quantity = allocation.notional / price
        spread = max(snapshot.values.get("spread", 0.0), 0.0)
        depth = max(snapshot.values.get("depth", 0.0), 0.0)
        flow = snapshot.values.get("order_flow_imbalance", 0.0)
        edge = ranking.net_edge
        cost = ranking.expected_cost
        if not reduce_only and edge <= self.safety_multiplier * cost:
            return self._blocked(
                allocation, intent_id, "EDGE_COST_SAFETY_GATE",
                reduce_only, quantity=quantity)
        urgency = min(1.0, max(
            0.0, abs(flow) * 0.5 + abs(
                snapshot.values.get("return_15m", 0.0)) * 20))
        slippage_bps = min(
            self.maximum_slippage_bps,
            spread * 5_000 + 1 / max(depth, 1) * 10_000)
        if reduce_only or urgency >= 0.80:
            style, limit_price, fill_probability = "TAKER", None, 0.99
        elif spread > 0.0004 and abs(flow) < 0.35:
            style = "MAKER"
            limit_price = (
                snapshot.values.get("bid_price")
                if allocation.direction == Direction.LONG
                else snapshot.values.get("ask_price"))
            fill_probability = max(0.10, 0.75 - urgency * 0.5)
        else:
            style = "MARKETABLE_LIMIT"
            buffer = slippage_bps / 10_000
            limit_price = price * (
                1 + buffer if allocation.direction == Direction.LONG
                else 1 - buffer)
            fill_probability = 0.90
        expected_cost = cost + slippage_bps / 10_000
        allowed = reduce_only or (
            edge > self.safety_multiplier * expected_cost)
        return ExecutionPlan(
            intent_id=intent_id, symbol=allocation.symbol,
            direction=allocation.direction, style=style,
            quantity=quantity, limit_price=limit_price,
            reduce_only=bool(reduce_only), urgency=urgency,
            fill_probability=fill_probability,
            queue_timeout_seconds=self.maker_queue_timeout,
            maximum_slippage_bps=self.maximum_slippage_bps,
            expected_cost=expected_cost,
            expected_net_edge=edge, allowed=allowed,
            block_reason=None if allowed else "POST_STYLE_COST_GATE")

    def _blocked(self, allocation, intent_id, reason, reduce_only,
                 quantity=0.0):
        return ExecutionPlan(
            intent_id=intent_id, symbol=allocation.symbol,
            direction=allocation.direction, style="NONE",
            quantity=quantity, limit_price=None,
            reduce_only=bool(reduce_only), urgency=0.0,
            fill_probability=0.0,
            queue_timeout_seconds=self.maker_queue_timeout,
            maximum_slippage_bps=self.maximum_slippage_bps,
            expected_cost=0.0, expected_net_edge=0.0,
            allowed=False, block_reason=reason)


@dataclass
class ManagedPosition:
    symbol: str
    direction: Direction
    quantity: float
    entry_price: float
    stop_price: float
    opened_ms: int
    initial_risk_per_unit: float
    highest_price: float
    lowest_price: float
    adds: int = 0
    partial_done: bool = False
    realized_pnl: float = 0.0

    @property
    def signed_quantity(self) -> float:
        return self.quantity if self.direction == Direction.LONG else (
            -self.quantity)


@dataclass(frozen=True)
class TradeAction:
    kind: str
    symbol: str
    fraction: float
    reason: str
    new_stop: float | None = None


class TradeManager:
    def __init__(self, *, maximum_holding_minutes=480,
                 partial_take_profit_r=2.0, partial_fraction=0.5,
                 trailing_atr_multiple=2.5, maximum_adds=3,
                 forced_flat_minute_utc=23 * 60 + 40) -> None:
        self.maximum_holding_ms = int(maximum_holding_minutes * 60_000)
        self.partial_take_profit_r = float(partial_take_profit_r)
        self.partial_fraction = float(partial_fraction)
        self.trailing_atr_multiple = float(trailing_atr_multiple)
        self.maximum_adds = int(maximum_adds)
        self.forced_flat_minute_utc = int(forced_flat_minute_utc)

    def manage(self, position: ManagedPosition, snapshot: FeatureSnapshot,
               now_ms: int, *, edge_alive: bool,
               invalidated=False) -> list[TradeAction]:
        price = snapshot.values.get("last_price", 0.0)
        if price <= 0:
            return [TradeAction(
                "CLOSE", position.symbol, 1.0, "NO_PRICE_FAIL_CLOSED")]
        position.highest_price = max(position.highest_price, price)
        position.lowest_price = min(position.lowest_price, price)
        side = 1 if position.direction == Direction.LONG else -1
        pnl_per_unit = side * (price - position.entry_price)
        r_multiple = pnl_per_unit / max(
            position.initial_risk_per_unit, 1e-12)
        minute = (now_ms // 60_000) % (24 * 60)
        if minute >= self.forced_flat_minute_utc:
            return [TradeAction(
                "CLOSE", position.symbol, 1.0, "FORCED_FLAT_DAILY")]
        if invalidated:
            return [TradeAction(
                "CLOSE", position.symbol, 1.0, "IMMEDIATE_INVALIDATION")]
        if not edge_alive:
            return [TradeAction(
                "CLOSE", position.symbol, 1.0, "EDGE_DISAPPEARED")]
        if now_ms - position.opened_ms >= self.maximum_holding_ms:
            return [TradeAction(
                "CLOSE", position.symbol, 1.0, "TIME_STOP")]
        if ((position.direction == Direction.LONG
             and price <= position.stop_price)
                or (position.direction == Direction.SHORT
                    and price >= position.stop_price)):
            return [TradeAction(
                "CLOSE", position.symbol, 1.0, "TECHNICAL_STOP")]
        flow = snapshot.values.get("order_flow_imbalance", 0.0)
        if side * flow < -0.75:
            return [TradeAction(
                "CLOSE", position.symbol, 1.0,
                "MICROSTRUCTURE_DETERIORATION")]
        actions = []
        if r_multiple >= self.partial_take_profit_r and not position.partial_done:
            actions.append(TradeAction(
                "PARTIAL", position.symbol, self.partial_fraction,
                "ASYMMETRIC_PARTIAL"))
        atr = snapshot.values.get("atr", 0.0)
        if atr > 0 and r_multiple > 1:
            candidate = (
                position.highest_price - self.trailing_atr_multiple * atr
                if position.direction == Direction.LONG
                else position.lowest_price + self.trailing_atr_multiple * atr)
            tighter = (
                candidate > position.stop_price
                if position.direction == Direction.LONG
                else candidate < position.stop_price)
            if tighter:
                actions.append(TradeAction(
                    "TRAIL", position.symbol, 0.0,
                    "ATR_STRUCTURE_TRAIL", candidate))
        return actions

    def pyramid(self, position: ManagedPosition,
                snapshot: FeatureSnapshot, *,
                new_confirmation: bool, aggregate_risk_after: float,
                maximum_aggregate_risk=0.03) -> TradeAction | None:
        price = snapshot.values.get("last_price", 0.0)
        side = 1 if position.direction == Direction.LONG else -1
        winning = side * (price - position.entry_price) > 0
        if (not winning or not new_confirmation
                or position.adds >= self.maximum_adds
                or aggregate_risk_after > maximum_aggregate_risk):
            return None
        return TradeAction(
            "PYRAMID_ADD", position.symbol,
            1 / (position.adds + 2),
            f"WINNER_CONFIRMED_ADD_{position.adds + 1}")

    @staticmethod
    def update_stop(position: ManagedPosition, proposed: float) -> None:
        widens = (
            proposed < position.stop_price
            if position.direction == Direction.LONG
            else proposed > position.stop_price)
        if widens:
            raise ExecutionError("widening stop is prohibited")
        position.stop_price = float(proposed)


class DemoAdapter:
    def __init__(self, allowed_symbols, *, rest=None,
                 credential_provider=None, now_ms=None) -> None:
        self.allowed_symbols = tuple(sorted(set(allowed_symbols)))
        self.provider = credential_provider or EnvFileCredentialProvider()
        self.rest = rest
        self.now_ms = now_ms or (
            lambda: time.time_ns() // 1_000_000)
        self.filters: dict[str, dict] = {}

    def connect(self):
        if self.rest is None:
            if not self.provider.available():
                raise ExecutionError("external Demo credentials unavailable")
            self.rest = B20DemoRest(
                self.provider.load(), self.allowed_symbols)
        assert_authenticated_url(self.rest.base_url + "/fapi/v1/time")
        return self.rest

    def preflight(self, local_positions: dict[str, dict]) -> dict:
        rest = self.connect()
        server = rest.server_time()
        offset = int(server - self.now_ms())
        rest.set_timestamp_provider(lambda: self.now_ms() + offset)
        account = rest.account_state()
        exchange = rest.exchange_info()
        by_symbol = {
            row["symbol"]: row for row in exchange.get("symbols", [])}
        eligible = []
        for symbol in self.allowed_symbols:
            row = by_symbol.get(symbol)
            filters = {
                item["filterType"]: item
                for item in (row or {}).get("filters", [])}
            if (row and row.get("status") == "TRADING"
                    and "LOT_SIZE" in filters
                    and "MIN_NOTIONAL" in filters
                    and "PRICE_FILTER" in filters):
                eligible.append(symbol)
                self.filters[symbol] = filters
        reconciliation = AccountReconciler(rest).reconcile(local_positions)
        checks = {
            "host_demo": rest.base_url == DEMO_HOST,
            "clock": abs(offset) < 60_000,
            "one_way": rest.position_mode().get(
                "dualSidePosition") in (False, "false"),
            "equity": float(account.get("totalMarginBalance", 0)) > 0,
            "symbols": len(eligible) >= 1,
            "reconciliation": reconciliation["status"] == "PASS",
        }
        return {
            "status": "PASS" if all(checks.values()) else "FAIL",
            "checks": checks, "eligible_symbols": eligible,
            "clock_offset_ms": offset,
            "equity_demo": account.get("totalMarginBalance"),
            "reconciliation": reconciliation,
            "host": rest.base_url,
        }

    def configure(self, permit: ExecutionPermit, symbol: str,
                  leverage: int) -> None:
        permit.assert_valid(self.now_ms(), symbol)
        self.rest.set_leverage(symbol, leverage)
        try:
            self.rest.set_isolated(symbol)
        except DemoRestError as exc:
            # Binance reports "No need to change margin type" as an error.
            if "No need" not in str(exc) and "-4046" not in str(exc):
                raise

    def quantize(self, symbol: str, quantity: float,
                 price: float | None = None) -> tuple[str, str | None]:
        filters = self.filters[symbol]
        step = Decimal(filters["LOT_SIZE"]["stepSize"])
        qty = (Decimal(str(quantity)) / step).to_integral_value(
            rounding=ROUND_DOWN) * step
        if qty <= 0:
            raise ExecutionError("quantity rounds to zero")
        price_text = None
        if price is not None:
            tick = Decimal(filters["PRICE_FILTER"]["tickSize"])
            rounded = (Decimal(str(price)) / tick).to_integral_value(
                rounding=ROUND_DOWN) * tick
            if rounded <= 0:
                raise ExecutionError("price rounds to zero")
            price_text = format(rounded, "f")
        return format(qty, "f"), price_text

    def send(self, permit: ExecutionPermit, plan: ExecutionPlan,
             client_id: str) -> dict:
        permit.assert_valid(self.now_ms(), plan.symbol)
        if not plan.allowed:
            raise ExecutionError(f"blocked plan: {plan.block_reason}")
        quantity, price = self.quantize(
            plan.symbol, plan.quantity, plan.limit_price)
        side = (
            "BUY" if plan.direction == Direction.LONG else "SELL")
        if plan.style == "TAKER":
            return self.rest.place_market_order(
                symbol=plan.symbol, side=side, quantity=quantity,
                client_order_id=client_id,
                reduce_only=plan.reduce_only)
        return self.rest.place_limit_order(
            symbol=plan.symbol, side=side, quantity=quantity,
            price=price, client_order_id=client_id,
            reduce_only=plan.reduce_only,
            maker_only=plan.style == "MAKER")


class ExecutionController:
    def __init__(self, store: B20Store, evidence: CriticalEvidence,
                 adapter: DemoAdapter, kill: KillSwitch,
                 *, now_ms=None, sleep=None) -> None:
        self.store = store
        self.evidence = evidence
        self.adapter = adapter
        self.kill = kill
        self.now_ms = now_ms or (
            lambda: time.time_ns() // 1_000_000)
        self.sleep = sleep or time.sleep

    def execute(self, permit: ExecutionPermit, plan: ExecutionPlan,
                local_positions: dict[str, dict]) -> dict:
        if self.kill.active and not plan.reduce_only:
            raise SafetyError("kill switch active")
        permit.assert_valid(self.now_ms(), plan.symbol)
        existing = self.store.decision(plan.intent_id)
        if existing and existing["state"] not in {"PLANNED", "UNKNOWN"}:
            raise ExecutionError("exact-once rejected duplicate intent")
        before = AccountReconciler(
            self.adapter.rest).reconcile(local_positions)
        if before["status"] != "PASS":
            self.kill.activate("PRE_ORDER_RECONCILIATION_FAIL")
            raise ExecutionError("pre-order reconciliation failed")
        client_id = client_order_id(plan.intent_id, "close"
                                    if plan.reduce_only else "open")
        payload = {**plan.to_dict(), "client_order_id": client_id}
        self.store.record_decision(
            plan.intent_id, plan.symbol, self.now_ms(), "PLANNED", payload)
        self.evidence.append("ORDER_INTENT", payload)
        try:
            response = self.adapter.send(permit, plan, client_id)
        except UnknownExecutionState:
            self.store.record_decision(
                plan.intent_id, plan.symbol, self.now_ms(), "UNKNOWN", payload)
            self.evidence.append("ORDER_UNKNOWN", payload)
            response = self._resolve_unknown(plan.symbol, client_id)
            if response is None:
                self.kill.activate("UNRESOLVED_ORDER_STATE")
                raise ExecutionError("order state unresolved; no resend")
        state = str(response.get("status", "NEW"))
        self.store.record_decision(
            plan.intent_id, plan.symbol, self.now_ms(), state,
            {**payload, "exchange_status": state})
        self.evidence.append("ORDER_ACCEPTED", {
            "intent_id": plan.intent_id, "symbol": plan.symbol,
            "client_order_id": client_id, "status": state})
        if state in {"FILLED", "PARTIALLY_FILLED"}:
            self._apply_execution(plan, response)
        after = AccountReconciler(
            self.adapter.rest).reconcile(self.store.positions())
        # NEW maker orders are known B20 orders; position parity is checked
        # after fills. Unknown/foreign state is never accepted.
        if after["unknown_orders"] or after["foreign_positions"]:
            self.kill.activate("POST_ORDER_RECONCILIATION_FAIL")
            raise ExecutionError("post-order reconciliation failed")
        return response

    def _apply_execution(self, plan: ExecutionPlan, response: dict) -> None:
        cumulative = float(response.get("executedQty", 0))
        if cumulative <= 0:
            return
        fill_id = str(
            response.get("orderId")
            or f"{plan.intent_id}:exchange-order")
        now = self.now_ms()
        with self.store.transaction() as connection:
            prior_fill = connection.execute(
                "SELECT payload_json FROM fills WHERE fill_id=?",
                (fill_id,)).fetchone()
            prior_fill_payload = (
                json.loads(prior_fill["payload_json"])
                if prior_fill is not None else {})
            prior_cumulative = float(
                prior_fill_payload.get("executed_quantity", 0.0))
            incremental = max(0.0, cumulative - prior_cumulative)
            if incremental <= 1e-12:
                return
            reported_average = float(response.get("avgPrice", 0))
            prior_reported_average = float(
                prior_fill_payload.get("average_price", 0) or 0)
            fill_average = reported_average
            if prior_cumulative > 0 and reported_average > 0:
                implied = (
                    cumulative * reported_average
                    - prior_cumulative * prior_reported_average
                ) / incremental
                if implied > 0:
                    fill_average = implied
            position_row = connection.execute(
                "SELECT payload_json FROM positions WHERE symbol=?",
                (plan.symbol,)).fetchone()
            current = (
                json.loads(position_row["payload_json"])
                if position_row is not None else {})
            signed_fill = (
                incremental
                if plan.direction == Direction.LONG
                else -incremental)
            signed_prior = float(
                current.get("signed_quantity", 0.0))
            signed_after = signed_prior + signed_fill
            if abs(signed_after) <= 1e-12:
                connection.execute(
                    "DELETE FROM positions WHERE symbol=?",
                    (plan.symbol,))
            else:
                prior_average = float(
                    current.get("entry_price", fill_average))
                same_side_add = (
                    signed_prior == 0
                    or signed_prior * signed_fill > 0)
                if same_side_add and abs(signed_prior) > 1e-12:
                    average = (
                        abs(signed_prior) * prior_average
                        + abs(signed_fill) * fill_average
                    ) / abs(signed_after)
                elif same_side_add:
                    average = fill_average
                else:
                    # A reduce-only fill preserves remaining cost basis.
                    average = (
                        prior_average
                        if signed_prior * signed_after > 0
                        else fill_average)
                payload = dict(current)
                payload.update({
                    "symbol": plan.symbol,
                    "signed_quantity": signed_after,
                    "entry_price": average,
                    "intent_id": plan.intent_id,
                    "reduce_only": plan.reduce_only,
                })
                connection.execute(
                    """INSERT OR REPLACE INTO positions
                    (symbol,payload_json,updated_ms) VALUES (?,?,?)""",
                    (plan.symbol, json.dumps(
                        payload, sort_keys=True,
                        separators=(",", ":"), default=str), now))
            fill_payload = {
                "executed_quantity": cumulative,
                "incremental_quantity": incremental,
                "average_price": reported_average,
                "status": response.get("status"),
                "reduce_only": plan.reduce_only,
                "expected_cost": plan.expected_cost,
                "expected_net_edge": plan.expected_net_edge,
            }
            connection.execute(
                """INSERT OR REPLACE INTO fills
                (fill_id,intent_id,symbol,event_time_ms,payload_json)
                VALUES (?,?,?,?,?)""",
                (fill_id, plan.intent_id, plan.symbol, now,
                 json.dumps(
                     fill_payload, sort_keys=True,
                     separators=(",", ":"), default=str)))
        self.evidence.append("ORDER_FILL", {
            "fill_id": fill_id, "intent_id": plan.intent_id,
            "symbol": plan.symbol,
            "executed_quantity": cumulative,
            "incremental_quantity": incremental,
            "average_price": response.get("avgPrice"),
            "reduce_only": plan.reduce_only})

    def _resolve_unknown(self, symbol: str, client_id: str,
                         attempts=5) -> dict | None:
        for _ in range(attempts):
            try:
                return self.adapter.rest.query_order(symbol, client_id)
            except DemoRestError:
                self.sleep(1.0)
        return None

    def await_order(self, plan: ExecutionPlan, client_id: str,
                    *, attempts=20, interval=1.0) -> dict | None:
        for _ in range(int(attempts)):
            try:
                order = self.adapter.rest.query_order(
                    plan.symbol, client_id)
            except DemoRestError:
                self.sleep(interval)
                continue
            status = str(order.get("status", ""))
            if status == "PARTIALLY_FILLED":
                self.evidence.append("ORDER_PARTIAL_FILL", {
                    "intent_id": plan.intent_id,
                    "client_order_id": client_id,
                    "symbol": plan.symbol,
                    "executed_quantity": order.get("executedQty")})
            if status in {"FILLED", "CANCELED", "REJECTED", "EXPIRED"}:
                if status == "FILLED":
                    self._apply_execution(plan, order)
                return order
            self.sleep(interval)
        return None

    def cancel_replace(self, permit: ExecutionPermit,
                       original_plan: ExecutionPlan,
                       replacement_plan: ExecutionPlan,
                       original_client_id: str, *,
                       replacement_number: int) -> dict:
        if not original_client_id.startswith("b20-"):
            raise ExecutionError("refusing to cancel a foreign order")
        if not 1 <= int(replacement_number) <= 2:
            raise ExecutionError("cancel/replace maximum exceeded")
        permit.assert_valid(self.now_ms(), original_plan.symbol)
        current = self.adapter.rest.query_order(
            original_plan.symbol, original_client_id)
        if current.get("status") == "FILLED":
            self._apply_execution(original_plan, current)
            return current
        if current.get("status") == "PARTIALLY_FILLED":
            self._apply_execution(original_plan, current)
            remaining = (
                original_plan.quantity
                - float(current.get("executedQty", 0)))
            if remaining <= 1e-12:
                return current
            replacement_plan = replace(
                replacement_plan, quantity=remaining)
        self.adapter.rest.cancel_order(
            original_plan.symbol, original_client_id)
        self.evidence.append("ORDER_CANCEL_REPLACE", {
            "original_intent_id": original_plan.intent_id,
            "replacement_intent_id": replacement_plan.intent_id,
            "symbol": original_plan.symbol,
            "replacement_number": int(replacement_number)})
        return self.execute(
            permit, replacement_plan, self.store.positions())


def pnl_attribution(*, direction: Direction, quantity: float,
                    decision_price: float, send_price: float,
                    fill_price: float, exit_price: float,
                    fee: float, funding: float,
                    technical_risk_usdt: float,
                    stress_not_alpha=False) -> dict:
    side = 1.0 if direction == Direction.LONG else -1.0
    gross = side * (float(exit_price) - float(fill_price)) * float(quantity)
    decision_slippage = (
        side * (float(fill_price) - float(decision_price))
        * float(quantity))
    send_slippage = (
        side * (float(fill_price) - float(send_price))
        * float(quantity))
    net = gross - float(fee) - float(funding)
    r_multiple = (
        net / float(technical_risk_usdt)
        if technical_risk_usdt > 0 else 0.0)
    return {
        "classification": (
            "EXECUTION_STRESS_NOT_ALPHA" if stress_not_alpha
            else "ECONOMIC"),
        "decision_price": float(decision_price),
        "send_price": float(send_price),
        "fill_price": float(fill_price),
        "exit_price": float(exit_price),
        "quantity": float(quantity),
        "gross_pnl_usdt": gross,
        "fee_usdt": float(fee),
        "funding_usdt": float(funding),
        "decision_slippage_usdt": decision_slippage,
        "send_slippage_usdt": send_slippage,
        "net_pnl_usdt": net,
        "r_multiple": r_multiple,
        "pnl_credit": not stress_not_alpha,
    }
