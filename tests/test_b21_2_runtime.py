import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from b21_2bot.config import CONFIG_SHA256, DEMO_REST, load_config
from b21_2bot.execution import Credentials, DemoAdapter
from b21_2bot.lifecycle import LifecycleBook
from b21_2bot.market import (
    Kline, MarketState, PublicEvent, PublicRest)
from b21_2bot.risk_analytics import PortfolioRiskAnalytics
from b21_2bot.runtime import DemoGate, Runtime, RuntimeErrorB21
from b21_2bot.service import status
from b21_2bot.state import Journal
from b21_2bot.strategy import FrozenChampion
from b21_2bot.telemetry import ChallengerSuite, EconomicLedger


def rows(symbol, *, count=2977, start=0, trend=0.0001):
    values = []
    price = 100.0
    for index in range(count):
        open_ms = start + index * 900_000
        price *= math.exp(trend)
        values.append(Kline(
            symbol=symbol, interval="15m",
            open_time_ms=open_ms,
            close_time_ms=open_ms + 899_999,
            open=price * 0.9999, high=price * 1.001,
            low=price * 0.999, close=price,
            volume=1000, quote_volume=100_000,
            taker_buy_base=500, closed=True))
    return values


class MarketAndRiskTests(unittest.TestCase):
    def test_history_reseed_replaces_snapshot_without_duplicate_time_jump(self):
        state = MarketState(["BTCUSDT"])
        initial = rows("BTCUSDT", count=2977)
        next_row = rows(
            "BTCUSDT", count=1,
            start=initial[-1].open_time_ms + 900_000)[0]
        state.seed("BTCUSDT", initial)
        state.seed("BTCUSDT", initial + [next_row])
        stored = list(state.klines_15m["BTCUSDT"])
        self.assertEqual(len(stored), 2978)
        self.assertEqual(stored[-1].open_time_ms, next_row.open_time_ms)
        self.assertTrue(all(
            right.open_time_ms - left.open_time_ms == 900_000
            for left, right in zip(stored, stored[1:])))

    def test_exact_slot_freshness_and_liquidity_active_mask(self):
        state = MarketState(["BTCUSDT", "ETHUSDT"])
        btc = rows("BTCUSDT")
        eth = rows("ETHUSDT", trend=-0.00005)
        state.seed("BTCUSDT", btc)
        state.seed("ETHUSDT", eth)
        slot = btc[-1].open_time_ms + 900_000
        now = slot
        for symbol in ("BTCUSDT", "ETHUSDT"):
            state.latest[symbol].update({
                "bid_price": 99.9, "ask_price": 100.1,
                "mark_price": 100,
            })
            state.last_feed_ms[(symbol, "book_ticker")] = now
            state.last_feed_ms[(symbol, "mark_price")] = now
        self.assertEqual(
            state.eligible_symbols(slot, now),
            {"BTCUSDT", "ETHUSDT"})
        state.last_feed_ms[("ETHUSDT", "book_ticker")] = now - 50_000
        self.assertEqual(
            state.eligible_symbols(slot, now), {"BTCUSDT"})
        state.last_feed_ms[("ETHUSDT", "book_ticker")] = now
        state.latest["ETHUSDT"]["ask_price"] = 103
        self.assertEqual(
            state.eligible_symbols(slot, now), {"BTCUSDT"})

    def test_real_risk_analytics_and_stop_consistent_sizing(self):
        histories = {
            "BTCUSDT": rows("BTCUSDT", count=800, trend=0.0001),
            "ETHUSDT": rows("ETHUSDT", count=800, trend=0.00008),
            "SOLUSDT": rows("SOLUSDT", count=800, trend=0.00015),
        }
        analytics = PortfolioRiskAnalytics().evaluate(
            histories, {"BTCUSDT": 0.125},
            candidate_symbol="SOLUSDT", candidate_weight=0.125)
        self.assertTrue(analytics["causal"])
        self.assertGreaterEqual(analytics["window_bars"], 96)
        self.assertIn("beta_btc", analytics)
        self.assertIn("beta_eth", analytics)
        self.assertIn("expected_shortfall_fraction", analytics)
        sizing = PortfolioRiskAnalytics.size(
            equity=5000, price=100,
            risk_fraction=1 / 120,
            volatility_15m=0.002,
            maximum_notional_fraction=0.125,
            quote_volume_15m=1_000_000)
        self.assertTrue(sizing["consistent"])
        self.assertLessEqual(sizing["notional"], 625)
        self.assertAlmostEqual(
            sizing["risk_usdt"],
            sizing["notional"] * sizing["stop_fraction"])

    def test_causal_cache_backfill_excludes_open_or_future_bar(self):
        decision = 2_000_000
        rows_payload = [
            [
                0, "100", "101", "99", "100.5", "10",
                decision - 1, "1000", 10, "5", "500", "0",
            ],
            [
                900_000, "100", "101", "99", "100.5", "10",
                decision, "1000", 10, "5", "500", "0",
            ],
        ]
        client = PublicRest(
            ["BTCUSDT"],
            transport=lambda *_args: (200, rows_payload, {}),
            minimum_interval=0)
        values = client.causal_backfill(
            "BTCUSDT", "15m", decision, bars=2)
        self.assertEqual(len(values), 1)
        self.assertLess(values[0].close_time_ms, decision)

    def test_all_symbol_premium_index_is_filtered_to_frozen_universe(self):
        payload = [
            {"symbol": "BTCUSDT", "markPrice": "100"},
            {"symbol": "ETHUSDT", "markPrice": "50"},
            {"symbol": "OUTSIDEUSDT", "markPrice": "1"},
        ]
        client = PublicRest(
            ["BTCUSDT", "ETHUSDT"],
            transport=lambda *_args: (200, payload, {}),
            minimum_interval=0)
        self.assertEqual(
            [row["symbol"] for row in client.premium_indexes()],
            ["BTCUSDT", "ETHUSDT"])

    def test_rest_mark_refresh_is_per_symbol_and_updates_freshness(self):
        class Rest:
            @staticmethod
            def premium_indexes():
                return [
                    {
                        "symbol": "BTCUSDT", "markPrice": "100",
                        "indexPrice": "99", "lastFundingRate": "0.0001",
                        "nextFundingTime": 2_000,
                    },
                    {
                        "symbol": "ETHUSDT", "markPrice": "50",
                        "indexPrice": "49", "lastFundingRate": "-0.0001",
                        "nextFundingTime": 2_000,
                    },
                ]

        with tempfile.TemporaryDirectory() as directory:
            runtime = Runtime(
                root=Path(directory), now_ms=lambda: 1_000)
            runtime.active_symbols = {"BTCUSDT", "ETHUSDT"}
            runtime.rest = Rest()
            result = runtime._poll_mark_prices()
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["symbols"], 2)
        self.assertEqual(runtime.last_mark_refresh_ms, 1_000)
        self.assertEqual(
            runtime.market.last_feed_ms[
                ("BTCUSDT", "mark_price")],
            1_000)
        self.assertEqual(
            runtime.market.latest["ETHUSDT"]["mark_price"], 50)

    def test_isolated_margin_and_leverage_are_verified_effectively(self):
        class Rest:
            base_url = DEMO_REST

            def __init__(inner_self):
                inner_self.margin = "CROSSED"
                inner_self.leverage = 20

            def symbol_config(inner_self, _symbol=None):
                return [{
                    "symbol": "BTCUSDT",
                    "marginType": inner_self.margin,
                    "leverage": inner_self.leverage,
                }]

            def set_isolated(inner_self, _symbol):
                inner_self.margin = "ISOLATED"
                return {}

            def set_leverage(inner_self, _symbol, leverage):
                inner_self.leverage = leverage
                return {}

            def leverage_brackets(inner_self, _symbol=None):
                return [{"symbol": "BTCUSDT", "brackets": [{}]}]

        with tempfile.TemporaryDirectory() as directory:
            rest = Rest()
            adapter = DemoAdapter(
                ["BTCUSDT"],
                Journal(Path(directory) / "journal.jsonl"),
                rest=rest)
            result = adapter.ensure_symbol_configuration(
                "BTCUSDT", leverage=2)
        self.assertEqual(result["margin_type"], "ISOLATED")
        self.assertEqual(result["leverage"], 2)
        self.assertTrue(result["margin_changed"])
        self.assertTrue(result["leverage_changed"])

    def test_challenger_memory_is_bounded(self):
        suite = ChallengerSuite(maximum_observations=100)
        for index in range(250):
            suite.observe({
                "net_edge": index / 10_000,
                "liquidity": 1,
                "stability": 1,
                "uncertainty": 0.5,
            })
        self.assertEqual(len(suite.observations), 100)
        self.assertTrue(all(
            row["automatic_promotion"] is False
            for row in suite.observations))


class PolicyAndServiceTests(unittest.TestCase):
    def test_final_public_refresh_requires_book_and_mark_without_cycles(self):
        class Stream:
            def __init__(inner_self, events):
                inner_self.events = list(events)
                inner_self.connected = False

            def connect(inner_self):
                inner_self.connected = True

            def receive(inner_self):
                return inner_self.events.pop(0)

            def close(inner_self):
                inner_self.connected = False

        with tempfile.TemporaryDirectory() as directory:
            runtime = Runtime(root=Path(directory))
            now = runtime.now_ms()
            runtime.active_symbols = {"BTCUSDT", "ETHUSDT"}
            runtime.market.last_event_ms = now - 60_000
            for symbol in runtime.active_symbols:
                runtime.market.last_feed_ms[
                    (symbol, "mark_price")] = now
            runtime.stream = Stream([
                PublicEvent(
                    event_id="final-book", symbol="BTCUSDT",
                    kind="book_ticker", event_time_ms=now,
                    received_time_ms=now, sequence=1,
                    payload={"bid_price": 99, "ask_price": 101}),
                PublicEvent(
                    event_id="final-eth-book", symbol="ETHUSDT",
                    kind="book_ticker", event_time_ms=now,
                    received_time_ms=now, sequence=2,
                    payload={"bid_price": 49, "ask_price": 51}),
            ])
            result = runtime._refresh_public_freshness(
                started_ms=now, timeout_seconds=1)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["accepted_events"], 2)
        self.assertEqual(
            result["observed_event_kinds"],
            ["book_ticker"])
        self.assertEqual(
            result["required_book_symbols"],
            ["BTCUSDT", "ETHUSDT"])

    def test_operational_policy_and_parity_evidence_are_frozen(self):
        config = load_config()
        self.assertEqual(
            config["operational_policy"]["selected_candidate"],
            "A_HISTORICAL_B21_ADAPTED_23H_CAP")
        root = Path(__file__).resolve().parents[1]
        parity = json.loads((
            root / "docs/gates/b21_2/evidence/"
            "B21_2_CHAMPION_PARITY_2026-07-25.json"
        ).read_text(encoding="utf-8"))
        selection = json.loads((
            root / "docs/gates/b21_2/evidence/"
            "B21_2_OPERATIONAL_POLICY_SELECTION_2026-07-25.json"
        ).read_text(encoding="utf-8"))
        self.assertEqual(parity["status"], "PASS")
        self.assertEqual(parity["decision_differences"], 0)
        self.assertEqual(parity["t_plus_one_side_conflicts"], 0)
        self.assertTrue(
            parity["exact_semantics"]["execution_t_plus_one"])
        self.assertEqual(selection["candidate_count"], 5)
        self.assertEqual(selection["status"], "PASS")
        self.assertEqual(
            selection["selected_policy_id"],
            "A_HISTORICAL_B21_ADAPTED_23H_CAP")

    def test_historical_forced_flat_is_at_2345_utc(self):
        champion = FrozenChampion(symbol_order=["BTCUSDT"])
        champion.book_day = 0
        # A book entry is enough to test the operational forced-flat
        # boundary; signals are tested separately by parity evidence.
        history = {"BTCUSDT": rows("BTCUSDT")}
        slot = 86_400_000 - 900_000
        decision = champion.evaluate(
            history, {}, slot, eligible_symbols={"BTCUSDT"})
        self.assertTrue(decision.abstained)
        self.assertEqual(
            decision.abstention_reason, "HISTORICAL_FORCED_FLAT")

    def test_service_classification_requires_authenticated_heartbeat(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            now = 1_000_000
            (root / "engine.lock").write_text(
                json.dumps({"pid": 10}), encoding="utf-8")
            (root / "supervisor.json").write_text(
                json.dumps({"pid": 11}), encoding="utf-8")
            state = {
                "mode": "DEMO", "state": "RUNNING",
                "order_transmission": True,
                "authenticated_demo_host":
                    "https://demo-fapi.binance.com",
                "heartbeat_ms": now,
                "market": {"heartbeat_ms": now},
                "account": {
                    "reconciliation": "PASS",
                    "protective_coverage": "NOT_APPLICABLE",
                },
                "authenticated_stream": {
                    "connected": True,
                    "dropped_events": 0,
                    "last_io_age_seconds": 1,
                },
            }
            (root / "state.json").write_text(
                json.dumps(state), encoding="utf-8")
            with (
                patch("b21_2bot.service.pid_alive", return_value=True),
                patch("b21_2bot.service.time.time_ns",
                      return_value=now * 1_000_000),
            ):
                result = status(root=root)
            self.assertEqual(
                result["classification"],
                "B21_2_DEMO_ECONOMIC_CAMPAIGN_RUNNING")

    def test_checkpoint_persists_kills_equity_and_auth_generation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime = Runtime(root=root)
            runtime.risk.entries_blocked_reason = "DRAWDOWN_KILL"
            runtime.initial_equity = 5_000
            runtime.peak_equity = 5_200
            runtime.day_start_equity = 5_100
            runtime.equity_day = 20
            runtime.drawdown = 0.05
            runtime.recovered_auth_generation = 7
            runtime.ledger.reconcile_equity(5_000)
            runtime._checkpoint()
            recovered = Runtime(root=root)
            recovered._restore_checkpoint(
                recovered.checkpoint.load())
        self.assertEqual(
            recovered.risk.entries_blocked_reason,
            "DRAWDOWN_KILL")
        self.assertEqual(recovered.initial_equity, 5_000)
        self.assertEqual(recovered.peak_equity, 5_200)
        self.assertEqual(recovered.day_start_equity, 5_100)
        self.assertEqual(recovered.equity_day, 20)
        self.assertEqual(recovered.recovered_auth_generation, 7)

    def test_code_bound_gate_rejects_material_drift(self):
        with tempfile.TemporaryDirectory() as directory:
            gate = DemoGate(Path(directory) / "gate.json")
            operational = {
                "git_commit": "abc",
                "package_sha256": "pkg",
                "config_sha256": CONFIG_SHA256,
                "champion_sha256": "champ",
                "schema_sha256": "schema",
                "adapter_api_contract_sha256": "adapter",
            }
            with (
                patch(
                    "b21_2bot.runtime.CredentialProvider.load",
                    return_value=Credentials("demo-key", "demo-secret")),
                patch(
                    "b21_2bot.runtime._operational_hashes",
                    return_value=operational),
            ):
                gate.write({
                    "status": "PASS",
                    "checks": {"all": True},
                })
                self.assertEqual(gate.load()["authorized_host"], DEMO_REST)
            with (
                patch(
                    "b21_2bot.runtime.CredentialProvider.load",
                    return_value=Credentials("demo-key", "demo-secret")),
                patch(
                    "b21_2bot.runtime._operational_hashes",
                    return_value={**operational, "package_sha256": "drift"}),
            ):
                with self.assertRaises(RuntimeErrorB21):
                    gate.load()

    def test_daily_weekly_reports_and_equity_reconciliation_persist(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime = Runtime(root=root)
            metrics = runtime.ledger.reconcile_equity(
                5_000, exchange_payload={"account": "demo"})
            self.assertTrue(metrics["exchange_reconciled"])
            runtime._write_reports(
                1_700_000_000_000, runtime.ledger.report())
            daily = list((root / "reports" / "daily").glob("*.json"))
            weekly = list((root / "reports" / "weekly").glob("*.json"))
            self.assertEqual(len(daily), 1)
            self.assertEqual(len(weekly), 1)
            snapshot = runtime.ledger.snapshot()
            restored = EconomicLedger()
            restored.restore(snapshot)
        self.assertEqual(restored.initial_equity, 5_000)
        self.assertEqual(
            restored.last_exchange_reconciliation,
            {"account": "demo"})

    def test_probe_lifecycle_requires_sibling_cancel_before_reconcile(self):
        with tempfile.TemporaryDirectory() as directory:
            journal = Journal(Path(directory) / "journal.jsonl")
            book = LifecycleBook(journal, now_ms=lambda: 1)
            book.create(
                trade_id="probe", symbol="BTCUSDT", side="LONG",
                exchange_event_id="signal")
            for target in (
                "DECISION", "ORDER_INTENT", "ORDER_SUBMITTED",
                "FILLED", "PROTECTION_PENDING", "PROTECTED",
                "EXIT_PENDING", "SIBLING_CANCEL_PENDING",
                "CLOSED", "RECONCILED",
            ):
                book.transition(
                    "probe", target,
                    exchange_event_id=f"probe-{target}")
            self.assertEqual(
                book.records["probe"].state, "RECONCILED")


if __name__ == "__main__":
    unittest.main()
