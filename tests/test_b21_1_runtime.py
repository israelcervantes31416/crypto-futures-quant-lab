from __future__ import annotations

import json
import os
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

from b21_1bot.config import CONFIG_SHA256, DEMO_REST, load_config
from b21_1bot.dashboard import (
    DashboardError, DashboardServer, required_view)
from b21_1bot.execution import (
    DemoAdapter, ExecutionError, client_order_id)
from b21_1bot.market import (
    EventParser, MarketState, PublicWebSocket)
from b21_1bot.runtime import (
    DemoGate, Runtime, RuntimeErrorB21, _atomic_json,
    independence_check)
from b21_1bot.safety import (
    AccountBusy, AccountLease, PositionRisk, ProcessLock, RiskBook)
from b21_1bot.service import install_service, status, stop
from b21_1bot.state import EVENT_KINDS, Journal
from b21_1bot.strategy import (
    CHAMPION_CONFIG_SHA256, CHAMPION_ID)
from b21_1bot.telemetry import (
    ChallengerSuite, DriftDetector, EconomicLedger, OpenTrade)


def lease(now=1000):
    return AccountLease(
        lease_id="test", owner_pid=os.getpid(), issued_ms=now,
        expires_ms=now + 100_000, authenticated_host=DEMO_REST,
        account_reconciled=True, config_sha256=CONFIG_SHA256)


class FakeDemoRest:
    base_url = DEMO_REST

    def __init__(self, *, server_time=1000, positions=None,
                 open_orders=None, fail_types=()):
        self._server_time = server_time
        self._positions = list(positions or [])
        self._open_orders = list(open_orders or [])
        self.fail_types = set(fail_types)
        self.orders = []
        self.cancelled = []

    def server_time(self):
        return self._server_time

    def set_timestamp_provider(self, provider):
        self.timestamp_provider = provider

    def account(self):
        return {"totalMarginBalance": "5000"}

    def position_mode(self):
        return {"dualSidePosition": False}

    def exchange_info(self):
        return {"symbols": [
            {
                "symbol": symbol, "status": "TRADING",
                "filters": [
                    {"filterType": "LOT_SIZE", "stepSize": "0.001"},
                    {"filterType": "PRICE_FILTER", "tickSize": "0.10"},
                    {"filterType": "MIN_NOTIONAL", "minNotional": "5"},
                ],
            }
            for symbol in ("BTCUSDT", "ETHUSDT")
        ]}

    def positions(self):
        return list(self._positions)

    def open_orders(self):
        return list(self._open_orders)

    def place_order(self, params):
        if params["type"] in self.fail_types:
            raise ExecutionError("synthetic placement failure")
        row = {
            **params, "orderId": len(self.orders) + 1,
            "clientOrderId": params["newClientOrderId"],
            "status": "NEW", "executedQty": "0", "cumQuote": "0"}
        self.orders.append(row)
        return row

    def query_order(self, symbol, client_id):
        for row in self.orders:
            if row["clientOrderId"] == client_id:
                return dict(row)
        raise ExecutionError("synthetic order absent")

    def cancel_order(self, symbol, client_id):
        self.cancelled.append(client_id)
        return {
            "symbol": symbol, "clientOrderId": client_id,
            "orderId": 1, "status": "CANCELED",
            "executedQty": "0", "cumQuote": "0"}


def make_adapter(root: Path, rest=None, now=1000):
    adapter = DemoAdapter(
        ["BTCUSDT", "ETHUSDT"], Journal(root / "journal.jsonl"),
        rest=rest or FakeDemoRest(), now_ms=lambda: now)
    for symbol in ("BTCUSDT", "ETHUSDT"):
        adapter.filters[symbol] = {
            "LOT_SIZE": {"stepSize": "0.001"},
            "PRICE_FILTER": {"tickSize": "0.10"},
            "MIN_NOTIONAL": {"minNotional": "5"},
        }
    return adapter


class PublicContractTests(unittest.TestCase):
    def test_gap_detection_and_reconnect(self):
        parser = EventParser(["BTCUSDT"])
        state = MarketState(["BTCUSDT"])
        for sequence in (1, 3):
            event = parser.parse({
                "e": "aggTrade", "E": 1000 + sequence,
                "T": 1000 + sequence, "s": "BTCUSDT",
                "a": sequence, "p": "100", "q": "1", "m": False,
            }, 1000 + sequence)
            state.apply(event)
        self.assertEqual(state.gaps, 1)

        class Connection:
            def send(self, value):
                self.subscription = json.loads(value)

            def close(self):
                self.closed = True

        connections = []

        def factory(_):
            current = Connection()
            connections.append(current)
            return current

        websocket = PublicWebSocket(
            ["BTCUSDT"], connection_factory=factory,
            sleep=lambda _: None, jitter=lambda *_: 0)
        websocket.connect()
        websocket.reconnect(1)
        self.assertEqual(websocket.reconnects, 1)
        self.assertEqual(len(connections), 2)

    def test_clock_offset_bound(self):
        with tempfile.TemporaryDirectory() as directory:
            adapter = make_adapter(
                Path(directory), FakeDemoRest(server_time=10_000), now=1000)
            result = adapter.preflight({})
            self.assertFalse(result["checks"]["clock"])
            self.assertEqual(result["status"], "FAIL")

    def test_required_feed_contract(self):
        cfg = load_config()
        required = set(cfg["market"]["public_feeds"])
        self.assertTrue({
            "aggTrade", "kline_1m", "kline_15m", "bookTicker",
            "markPrice", "indexPrice", "premiumIndex",
            "fundingRate", "openInterest",
        }.issubset(required))
        streams = PublicWebSocket(["BTCUSDT", "ETHUSDT"]).streams
        self.assertIn("btcusdt@aggTrade", streams)
        self.assertIn("ethusdt@markPrice@1s", streams)


class RecoveryAndGateTests(unittest.TestCase):
    def test_restart_recovers_cursor_and_orders(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            original = Runtime(root=root, now_ms=lambda: 2_000)
            original.last_decision_slot = 1_800
            trade = OpenTrade(
                trade_id="trade-1", signal_event_id="signal-1",
                decision_id="decision-1", symbol="BTCUSDT",
                side="LONG", engine="DAY_TSMOM",
                entry_regime="TREND", entry_time_ms=1_000,
                entry_price=100.0, quantity=0.1,
                initial_risk_usdt=10.0,
                stop_client_id=client_order_id("decision-1", "STOP"))
            original.ledger.open_trade(trade)
            original.risk.positions["BTCUSDT"] = PositionRisk(
                "BTCUSDT", "LONG", 10, 0.008, 1000, 100, 101)
            original._checkpoint()
            recovered = Runtime(root=root, now_ms=lambda: 2_000)
            recovered._restore_checkpoint(recovered.checkpoint.load())
            self.assertEqual(recovered.last_decision_slot, 1_800)
            self.assertEqual(
                asdict(recovered.ledger.open["BTCUSDT"]), asdict(trade))
            self.assertIn("BTCUSDT", recovered.risk.positions)

    def test_event_kinds_are_separated(self):
        self.assertTrue({
            "PUBLIC_MARKET", "DECISION", "ORDER_INTENT",
            "ORDER_ACK", "FILL", "ACCOUNTING",
        }.issubset(EVENT_KINDS))

    def test_demo_gate_requires_simultaneous_pass_and_rejects_tamper(self):
        with tempfile.TemporaryDirectory() as directory:
            gate = DemoGate(Path(directory) / "demo.enable.json")
            with self.assertRaises(RuntimeErrorB21):
                gate.write({"status": "FAIL", "checks": {"a": True}})
            gate.write({"status": "PASS", "checks": {"a": True}})
            self.assertEqual(gate.load()["authorized_host"], DEMO_REST)
            raw = json.loads(gate.path.read_text())
            raw["real_money"] = True
            gate.path.write_text(json.dumps(raw))
            with self.assertRaises(RuntimeErrorB21):
                gate.load()

    def test_atomic_state_retries_transient_windows_reader_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "state.json"
            real_replace = os.replace
            attempts = [0]

            def flaky(source, target):
                attempts[0] += 1
                if attempts[0] == 1:
                    raise PermissionError("synthetic reader lock")
                return real_replace(source, target)

            with patch("b21_1bot.runtime.os.replace", side_effect=flaky):
                _atomic_json(path, {"state": "RUNNING"})
            self.assertEqual(
                json.loads(path.read_text()), {"state": "RUNNING"})
            self.assertEqual(attempts[0], 2)


class ChampionAndExecutionTests(unittest.TestCase):
    def test_champion_hash_frozen(self):
        cfg = load_config()
        self.assertEqual(cfg["champion"]["id"], CHAMPION_ID)
        self.assertEqual(
            cfg["champion"]["source_config_canonical_sha256"],
            CHAMPION_CONFIG_SHA256)

    def test_day_and_breakout_definition_frozen(self):
        champion = load_config()["champion"]
        self.assertEqual(champion["day"]["z_entry"], 1.25)
        self.assertEqual(
            champion["breakout"]["compression_factor"], 0.6)
        self.assertEqual(champion["ranking"]["weight"], 0.125)
        self.assertFalse(champion["automatic_retuning"])

    def test_startup_reconcile_required(self):
        with tempfile.TemporaryDirectory() as directory:
            rest = FakeDemoRest(positions=[
                {"symbol": "BTCUSDT", "positionAmt": "1"}])
            adapter = make_adapter(Path(directory), rest)
            result = adapter.preflight({})
            self.assertEqual(result["status"], "FAIL")
            self.assertFalse(result["checks"]["reconciliation"])

    def test_execution_style_selection(self):
        with tempfile.TemporaryDirectory() as directory:
            adapter = make_adapter(Path(directory))
            adapter.send(
                lease(), intent_id="limit", symbol="BTCUSDT",
                side="BUY", quantity=0.1,
                style="MARKETABLE_LIMIT", price=100)
            adapter.send(
                lease(), intent_id="maker", symbol="BTCUSDT",
                side="BUY", quantity=0.1,
                style="MAKER_LIMIT", price=100)
            adapter.send(
                lease(), intent_id="market", symbol="BTCUSDT",
                side="BUY", quantity=0.1, style="TAKER_MARKET")
            self.assertEqual(
                [row["type"] for row in adapter.rest.orders],
                ["LIMIT", "LIMIT", "MARKET"])
            self.assertEqual(adapter.rest.orders[1]["timeInForce"], "GTX")

    def test_protection_failure_safe_flatten_and_block(self):
        with tempfile.TemporaryDirectory() as directory:
            rest = FakeDemoRest(fail_types={"STOP_MARKET"})
            adapter = make_adapter(Path(directory), rest)
            with self.assertRaises(ExecutionError):
                adapter.protect_or_flatten(
                    lease(), intent_id="protect", symbol="BTCUSDT",
                    side="LONG", quantity=0.1, stop_price=95,
                    take_profit_price=110)
            self.assertEqual(
                adapter.entries_blocked_reason, "PROTECTION_FAILURE")
            self.assertEqual(rest.orders[-1]["type"], "MARKET")
            self.assertTrue(rest.orders[-1]["reduceOnly"])


class RiskContractTests(unittest.TestCase):
    @staticmethod
    def position(symbol, risk=0.008):
        return PositionRisk(
            symbol, "LONG", 625, risk, 0, 100, 101)

    def test_maximum_three_positions(self):
        book = RiskBook()
        for symbol in ("A", "B", "C"):
            book.positions[symbol] = self.position(symbol)
        result = book.permit_entry(
            symbol="D", notional=100, equity=5000,
            risk_fraction=0.001, beta_after=0,
            expected_shortfall_after=0.01,
            correlated_factor_fraction_after=0.1)
        self.assertIn("MAXIMUM_POSITIONS", result["reasons"])

    def test_maximum_symbol_exposure_12_5pct(self):
        result = RiskBook().permit_entry(
            symbol="BTCUSDT", notional=626, equity=5000,
            risk_fraction=0.008, beta_after=0,
            expected_shortfall_after=0.01,
            correlated_factor_fraction_after=0.1)
        self.assertIn("SYMBOL_EXPOSURE", result["reasons"])

    def test_maximum_open_risk_2_5pct(self):
        book = RiskBook()
        book.positions["A"] = self.position("A", 0.02)
        result = book.permit_entry(
            symbol="B", notional=100, equity=5000,
            risk_fraction=0.006, beta_after=0,
            expected_shortfall_after=0.01,
            correlated_factor_fraction_after=0.1)
        self.assertIn("OPEN_RISK", result["reasons"])

    def test_one_net_position_per_symbol(self):
        book = RiskBook()
        book.positions["BTCUSDT"] = self.position("BTCUSDT")
        result = book.permit_entry(
            symbol="BTCUSDT", notional=100, equity=5000,
            risk_fraction=0.001, beta_after=0,
            expected_shortfall_after=0.01,
            correlated_factor_fraction_after=0.1)
        self.assertIn("ONE_NET_POSITION_PER_SYMBOL", result["reasons"])

    def test_correlation_and_beta_limits(self):
        result = RiskBook().permit_entry(
            symbol="BTCUSDT", notional=100, equity=5000,
            risk_fraction=0.001, beta_after=1.1,
            expected_shortfall_after=0.01,
            correlated_factor_fraction_after=0.3)
        self.assertIn("BETA", result["reasons"])
        self.assertIn("CORRELATION_CONCENTRATION", result["reasons"])

    def test_expected_shortfall_limit(self):
        result = RiskBook().permit_entry(
            symbol="BTCUSDT", notional=100, equity=5000,
            risk_fraction=0.001, beta_after=0,
            expected_shortfall_after=0.026,
            correlated_factor_fraction_after=0.1)
        self.assertIn("EXPECTED_SHORTFALL", result["reasons"])

    def test_daily_and_drawdown_kills(self):
        daily = RiskBook()
        self.assertFalse(daily.loss_guard(
            day_return=-0.031, drawdown_fraction=0))
        self.assertEqual(daily.entries_blocked_reason, "DAILY_LOSS_KILL")
        drawdown = RiskBook()
        self.assertFalse(drawdown.loss_guard(
            day_return=0, drawdown_fraction=0.081))
        self.assertEqual(
            drawdown.entries_blocked_reason, "DRAWDOWN_KILL")

    def test_no_martingale_averaging_down_or_grid(self):
        risk = load_config()["risk"]
        self.assertFalse(risk["martingale"])
        self.assertFalse(risk["averaging_down"])
        self.assertFalse(risk["grid"])
        self.assertFalse(risk["add_to_losers"])

    def test_only_winning_adds_maximum_three(self):
        book = RiskBook()
        book.positions["BTCUSDT"] = PositionRisk(
            "BTCUSDT", "LONG", 625, 0.008, 0, 100, 101, adds=3)
        self.assertFalse(book.permit_add(
            "BTCUSDT", aggregate_risk_after=0.024,
            edge_alive=True, regime_allowed=True))
        book.positions["BTCUSDT"].adds = 2
        book.positions["BTCUSDT"].current_price = 99
        self.assertFalse(book.permit_add(
            "BTCUSDT", aggregate_risk_after=0.024,
            edge_alive=True, regime_allowed=True))


class OperationsAndLearningTests(unittest.TestCase):
    def test_supervisor_and_child_locks(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "runtime.lock"
            first = ProcessLock(path)
            first.acquire()
            try:
                with self.assertRaises(AccountBusy):
                    ProcessLock(path).acquire()
            finally:
                first.release()

    def test_watchdog_stale_and_bounded_backoff(self):
        cfg = load_config()["operations"]
        self.assertEqual(cfg["restart_backoff_seconds"], [1, 5, 15, 60])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "engine.lock").write_text(
                json.dumps({"pid": 42}))
            (root / "state.json").write_text(json.dumps({
                "state": "RUNNING", "mode": "DEMO",
                "heartbeat_ms": 1,
                "order_transmission": True,
                "authenticated_demo_host": DEMO_REST,
                "account": {"reconciliation": "PASS"},
            }))
            with patch("b21_1bot.service.pid_alive", return_value=True):
                self.assertEqual(
                    status(root=root)["classification"],
                    "B21_1_STOPPED_OR_STALE")

    def test_startup_launcher_contains_no_secret(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            appdata = base / "appdata"
            with patch.dict(os.environ, {"APPDATA": str(appdata)}):
                result = install_service(
                    mode="DEMO", start_now=False,
                    root=base / "runtime")
            launcher = Path(result["launcher"]).read_text()
            startup = Path(result["startup_entry"]).read_text()
            text = launcher + startup
            self.assertNotIn("API_KEY", text)
            self.assertNotIn("API_SECRET", text)
            self.assertIn("b21_1bot.cli supervise --mode DEMO", text)

    def test_stop_request_supervisor_and_child(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stopped = {
                "engine_alive": False, "supervisor_alive": False,
                "classification": "B21_1_STOPPED_OR_STALE"}
            with patch("b21_1bot.service.status", return_value=stopped):
                result = stop(root=root)
            self.assertEqual(result["stop"], "STOPPED_GRACEFULLY")
            self.assertTrue((root / "stop.request").is_file())
            self.assertTrue((root / "supervisor.stop").is_file())

    def test_dashboard_localhost_and_required_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(DashboardError):
                DashboardServer(
                    Path(directory) / "state.json",
                    host="0.0.0.0")
        view = required_view({
            "state": "RUNNING", "mode": "DEMO",
            "account": {"positions": 0},
            "economics": {"net_pnl": 0},
            "market": {"heartbeat_ms": 1},
        })
        for key in (
            "market_heartbeat_ms", "engine_heartbeat_ms",
            "protective_coverage", "forced_flat_countdowns",
            "reconciliation", "champion", "challengers"):
            self.assertIn(key, view)
        self.assertFalse(view["profitable_strategy_demonstrated"])

    def test_trade_telemetry_reconciles(self):
        ledger = EconomicLedger()
        ledger.open_trade(OpenTrade(
            trade_id="t", signal_event_id="s", decision_id="d",
            symbol="BTCUSDT", side="LONG", engine="DAY_TSMOM",
            entry_regime="TREND", entry_time_ms=1_000,
            entry_price=100, quantity=2, initial_risk_usdt=10,
            fees=1, funding=0.2, slippage=0.1))
        ledger.mark("BTCUSDT", 110, 2_000)
        closed = ledger.close_trade(
            "BTCUSDT", exit_time_ms=3_000, exit_price=105,
            exit_regime="TREND", exit_reason="TARGET_4H_EXIT",
            fees=1, funding=-0.1, slippage=0.2)
        self.assertAlmostEqual(
            closed.net_pnl,
            closed.gross_pnl - closed.fees
            - closed.funding - closed.slippage)
        self.assertEqual(closed.duration_ms, 2_000)
        self.assertGreaterEqual(closed.mfe, closed.gross_pnl)

    def test_daily_report_insufficient_sample(self):
        report = EconomicLedger().report()
        self.assertEqual(
            report["classification"], "INSUFFICIENT_DEMO_SAMPLE")
        self.assertFalse(report["profitable_strategy_demonstrated"])

    def test_four_challengers_shadow_only(self):
        suite = ChallengerSuite()
        result = suite.observe({
            "net_edge": 0.01, "liquidity": 1,
            "stability": 1, "uncertainty": 0})
        self.assertEqual(len(suite.IDS), 4)
        self.assertTrue(result["shadow_only"])
        self.assertFalse(result["automatic_promotion"])

    def test_drift_never_retunes_live(self):
        detector = DriftDetector(window=10, threshold=2)
        for value in range(12):
            result = detector.update({"metric": value})
        self.assertFalse(result["live_retuning"])
        self.assertFalse(result["automatic_promotion"])

    def test_no_b13_b20_b21_runtime_dependency(self):
        result = independence_check()
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["legacy_decisions_consumed"], 0)

    def test_rollback_preserves_legacy_artifacts(self):
        with tempfile.TemporaryDirectory() as directory:
            artifact = Path(directory) / "legacy-journal.jsonl"
            artifact.write_bytes(b"forensic-evidence\n")
            before = artifact.read_bytes()
            independence_check()
            self.assertEqual(artifact.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
