from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from b20bot.execution import (
    DemoAdapter, ExecutionController, ExecutionError, ExecutionOptimizer,
    ManagedPosition, TradeManager, client_order_id, pnl_attribution)
from b20bot.safety import ExecutionPermit, KillSwitch, SafetyError
from b20bot.storage import B20Store, CriticalEvidence
from b20bot.types import (
    AllocationDecision, Direction, ExecutionPlan, FeatureSnapshot,
    RankingRow)
from tests.test_b20_alpha import snapshot


class FakeDemoRest:
    base_url = "https://demo-fapi.binance.com"

    def __init__(self):
        self.timestamp_provider = None
        self.position_amount = 0.0
        self.orders = {}
        self.leverage = None
        self.isolated = False

    def server_time(self):
        return 1_800_000_000_000

    def set_timestamp_provider(self, provider):
        self.timestamp_provider = provider

    def account_state(self):
        return {"totalMarginBalance": "5000"}

    def exchange_info(self):
        filters = [
            {"filterType": "LOT_SIZE", "stepSize": "0.001",
             "minQty": "0.001"},
            {"filterType": "MIN_NOTIONAL", "notional": "5"},
            {"filterType": "PRICE_FILTER", "tickSize": "0.01"},
        ]
        return {
            "symbols": [
                {"symbol": "BTCUSDT", "status": "TRADING",
                 "filters": filters}]}

    def position_mode(self):
        return {"dualSidePosition": False}

    def positions(self):
        if abs(self.position_amount) <= 1e-12:
            return []
        return [{"symbol": "BTCUSDT",
                 "positionAmt": str(self.position_amount)}]

    def open_orders(self):
        return [
            row for row in self.orders.values()
            if row["status"] in {"NEW", "PARTIALLY_FILLED"}]

    def set_leverage(self, symbol, leverage):
        self.leverage = leverage
        return {"symbol": symbol, "leverage": leverage}

    def set_isolated(self, symbol):
        self.isolated = True
        return {"symbol": symbol}

    def place_market_order(self, *, symbol, side, quantity,
                           client_order_id, reduce_only):
        signed = float(quantity) if side == "BUY" else -float(quantity)
        self.position_amount += signed
        order = {
            "symbol": symbol, "side": side, "executedQty": quantity,
            "avgPrice": "100", "status": "FILLED",
            "clientOrderId": client_order_id, "orderId": len(self.orders) + 1,
            "reduceOnly": reduce_only}
        self.orders[client_order_id] = order
        return order

    def place_limit_order(self, *, symbol, side, quantity, price,
                          client_order_id, reduce_only, maker_only):
        order = {
            "symbol": symbol, "side": side, "executedQty": "0",
            "avgPrice": "0", "price": price, "status": "NEW",
            "clientOrderId": client_order_id, "orderId": len(self.orders) + 1,
            "reduceOnly": reduce_only}
        self.orders[client_order_id] = order
        return order

    def query_order(self, symbol, client_order_id):
        return self.orders[client_order_id]

    def cancel_order(self, symbol, client_order_id):
        self.orders[client_order_id]["status"] = "CANCELED"
        return self.orders[client_order_id]


def allocation(direction=Direction.LONG):
    return AllocationDecision(
        symbol="BTCUSDT", direction=direction,
        risk_fraction=0.0035, notional=100, margin=50,
        leverage=2, stop_distance_fraction=0.01,
        expected_shortfall=0.001, reason="test")


def ranking(edge=0.02, cost=0.001):
    return RankingRow(
        symbol="BTCUSDT", decision_time_ms=1_800_000_000_000,
        data_state="GOOD", regime="EXPANSION",
        engine_scores={}, p_long=0.8, p_short=0.1,
        expected_return=0.03, expected_cost=cost,
        net_edge=edge, rank=1, risk=0.002, correlation=0.2,
        decision=Direction.LONG, operate_reason="test",
        reject_reason=None, penalties={})


class TestExecutionOptimizerAndTradeManager(unittest.TestCase):
    def test_maker_taker_marketable_and_cost_gate(self):
        optimizer = ExecutionOptimizer(safety_multiplier=2)
        row = snapshot("BTCUSDT")
        values = dict(row.values)
        values["spread"] = 0.0005
        values["order_flow_imbalance"] = 0.0
        values["depth"] = 100_000
        snap = FeatureSnapshot(
            row.symbol, row.decision_time_ms, values,
            row.quality, 0, row.sources)
        plan = optimizer.plan(
            allocation(), ranking(), snap, intent_id="maker")
        self.assertEqual(plan.style, "MAKER")
        self.assertTrue(plan.allowed)
        weak = optimizer.plan(
            allocation(), ranking(edge=0.001, cost=0.001),
            snap, intent_id="weak")
        self.assertFalse(weak.allowed)
        self.assertEqual(weak.block_reason, "EDGE_COST_SAFETY_GATE")
        close = optimizer.plan(
            allocation(Direction.SHORT), ranking(), snap,
            intent_id="close", reduce_only=True)
        self.assertEqual(close.style, "TAKER")
        self.assertTrue(close.reduce_only)

    def test_asymmetric_exits_runner_and_winner_only_pyramid(self):
        manager = TradeManager()
        position = ManagedPosition(
            symbol="BTCUSDT", direction=Direction.LONG,
            quantity=1, entry_price=100, stop_price=98,
            opened_ms=1_800_000_000_000,
            initial_risk_per_unit=2, highest_price=100,
            lowest_price=100)
        row = snapshot("BTCUSDT")
        values = dict(row.values)
        values.update({
            "last_price": 105, "atr": 1,
            "order_flow_imbalance": 0.1})
        snap = FeatureSnapshot(
            row.symbol, row.decision_time_ms, values,
            row.quality, 0, row.sources)
        actions = manager.manage(
            position, snap, 1_800_000_060_000, edge_alive=True)
        self.assertIn("PARTIAL", {action.kind for action in actions})
        self.assertIn("TRAIL", {action.kind for action in actions})
        add = manager.pyramid(
            position, snap, new_confirmation=True,
            aggregate_risk_after=0.02)
        self.assertEqual(add.kind, "PYRAMID_ADD")
        losing_values = {**values, "last_price": 99}
        losing = FeatureSnapshot(
            row.symbol, row.decision_time_ms, losing_values,
            row.quality, 0, row.sources)
        self.assertIsNone(manager.pyramid(
            position, losing, new_confirmation=True,
            aggregate_risk_after=0.02))
        with self.assertRaises(ExecutionError):
            manager.update_stop(position, 97)

    def test_pnl_separates_technical_stress(self):
        result = pnl_attribution(
            direction=Direction.LONG, quantity=2,
            decision_price=100, send_price=100.1,
            fill_price=100.2, exit_price=105,
            fee=0.2, funding=0.1, technical_risk_usdt=4,
            stress_not_alpha=True)
        self.assertEqual(
            result["classification"], "EXECUTION_STRESS_NOT_ALPHA")
        self.assertFalse(result["pnl_credit"])
        self.assertAlmostEqual(
            result["net_pnl_usdt"],
            result["gross_pnl_usdt"] - 0.3)


class TestDemoAdapterAndExactOnce(unittest.TestCase):
    def test_preflight_config_and_controller_reconcile(self):
        now = 1_800_000_000_000
        rest = FakeDemoRest()
        adapter = DemoAdapter(
            ["BTCUSDT"], rest=rest, now_ms=lambda: now)
        report = adapter.preflight({})
        self.assertEqual(report["status"], "PASS")
        permit = ExecutionPermit(
            permit_id="permit", mode="DEMO",
            authenticated_host=rest.base_url,
            symbols=("BTCUSDT",), issued_ms=now,
            expires_ms=now + 30_000, account_reconciled=True,
            account_lock_path="test")
        adapter.configure(permit, "BTCUSDT", 2)
        self.assertEqual(rest.leverage, 2)
        self.assertTrue(rest.isolated)
        snap = snapshot("BTCUSDT")
        values = {**snap.values, "spread": 0.0,
                  "order_flow_imbalance": 1.0,
                  "return_15m": 0.02, "depth": 100_000}
        snap = FeatureSnapshot(
            snap.symbol, snap.decision_time_ms, values,
            snap.quality, 0, snap.sources)
        plan = ExecutionOptimizer().plan(
            allocation(), ranking(edge=0.05), snap,
            intent_id="intent-one")
        self.assertEqual(plan.style, "TAKER")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = B20Store(root / "state.sqlite3")
            evidence = CriticalEvidence(root)
            kill = KillSwitch(root / "kill.json")
            controller = ExecutionController(
                store, evidence, adapter, kill,
                now_ms=lambda: now, sleep=lambda _: None)
            result = controller.execute(permit, plan, {})
            self.assertEqual(result["status"], "FILLED")
            self.assertIn("BTCUSDT", store.positions())
            with self.assertRaises(ExecutionError):
                controller.execute(
                    permit, plan, store.positions())
            self.assertTrue(evidence.journal.verify_chain()["ok"])
            store.close()

    def test_client_ids_are_scoped_and_deterministic(self):
        first = client_order_id("intent", "open")
        self.assertTrue(first.startswith("b20-"))
        self.assertEqual(first, client_order_id("intent", "open"))
        self.assertLessEqual(len(first), 36)

    def test_kill_blocks_new_risk_but_allows_reduce_only_flatten(self):
        now = 1_800_000_000_000
        rest = FakeDemoRest()
        adapter = DemoAdapter(
            ["BTCUSDT"], rest=rest, now_ms=lambda: now)
        self.assertEqual(adapter.preflight({})["status"], "PASS")
        permit = ExecutionPermit(
            permit_id="permit", mode="DEMO",
            authenticated_host=rest.base_url,
            symbols=("BTCUSDT",), issued_ms=now,
            expires_ms=now + 30_000, account_reconciled=True,
            account_lock_path="test")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = B20Store(root / "state.sqlite3")
            kill = KillSwitch(root / "kill.json")
            controller = ExecutionController(
                store, CriticalEvidence(root), adapter, kill,
                now_ms=lambda: now, sleep=lambda _: None)

            def plan(intent, direction, reduce_only):
                return ExecutionPlan(
                    intent, "BTCUSDT", direction, "TAKER",
                    1.0, None, reduce_only, 1.0, 1.0, 1, 8,
                    0.001, 0.01, True, None)

            controller.execute(
                permit, plan("open", Direction.LONG, False), {})
            kill.activate("TEST_KILL", now_ms=now)
            with self.assertRaises(SafetyError):
                controller.execute(
                    permit, plan("blocked", Direction.LONG, False),
                    store.positions())
            closed = controller.execute(
                permit, plan("close", Direction.SHORT, True),
                store.positions())
            self.assertEqual(closed["status"], "FILLED")
            self.assertEqual(store.positions(), {})
            store.close()

    def test_add_and_partial_exit_preserve_weighted_cost_basis(self):
        now = 1_800_000_000_000
        rest = FakeDemoRest()
        adapter = DemoAdapter(
            ["BTCUSDT"], rest=rest, now_ms=lambda: now)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = B20Store(root / "state.sqlite3")
            controller = ExecutionController(
                store, CriticalEvidence(root), adapter,
                KillSwitch(root / "kill.json"),
                now_ms=lambda: now, sleep=lambda _: None)

            def plan(intent, direction, quantity, reduce_only=False):
                return ExecutionPlan(
                    intent, "BTCUSDT", direction, "TAKER",
                    quantity, None, reduce_only, 1.0, 0.99, 1, 8,
                    0.001, 0.01, True, None)

            controller._apply_execution(
                plan("open", Direction.LONG, 2),
                {"executedQty": "2", "avgPrice": "100",
                 "status": "FILLED", "orderId": "open"})
            current = store.positions()["BTCUSDT"]
            current["risk_fraction"] = 0.01
            store.upsert_position("BTCUSDT", now, current)
            controller._apply_execution(
                plan("add", Direction.LONG, 1),
                {"executedQty": "1", "avgPrice": "130",
                 "status": "FILLED", "orderId": "add"})
            added = store.positions()["BTCUSDT"]
            self.assertAlmostEqual(added["entry_price"], 110)
            self.assertEqual(added["risk_fraction"], 0.01)
            controller._apply_execution(
                plan("trim", Direction.SHORT, 1, True),
                {"executedQty": "1", "avgPrice": "140",
                 "status": "FILLED", "orderId": "trim"})
            trimmed = store.positions()["BTCUSDT"]
            self.assertEqual(trimmed["signed_quantity"], 2)
            self.assertAlmostEqual(trimmed["entry_price"], 110)
            store.close()

    def test_cumulative_partial_fill_applies_only_incremental_delta(self):
        now = 1_800_000_000_000
        rest = FakeDemoRest()
        adapter = DemoAdapter(
            ["BTCUSDT"], rest=rest, now_ms=lambda: now)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = B20Store(root / "state.sqlite3")
            controller = ExecutionController(
                store, CriticalEvidence(root), adapter,
                KillSwitch(root / "kill.json"),
                now_ms=lambda: now, sleep=lambda _: None)
            plan = ExecutionPlan(
                "partial", "BTCUSDT", Direction.LONG, "TAKER",
                1.0, None, False, 1.0, 1.0, 1, 8,
                0.001, 0.01, True, None)
            controller._apply_execution(plan, {
                "executedQty": "0.4", "avgPrice": "100",
                "status": "PARTIALLY_FILLED", "orderId": "same"})
            controller._apply_execution(plan, {
                "executedQty": "1.0", "avgPrice": "106",
                "status": "FILLED", "orderId": "same"})
            controller._apply_execution(plan, {
                "executedQty": "1.0", "avgPrice": "106",
                "status": "FILLED", "orderId": "same"})
            position = store.positions()["BTCUSDT"]
            self.assertAlmostEqual(position["signed_quantity"], 1.0)
            self.assertAlmostEqual(position["entry_price"], 106.0)
            self.assertEqual(
                store.health()["counts"]["fills"], 1)
            store.close()


if __name__ == "__main__":
    unittest.main()
