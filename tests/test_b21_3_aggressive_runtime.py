import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from b21_3bot.config import (
    CONFIG_SHA256, DEMO_REST, ConfigError,
    assert_authenticated_url, load_config)
from b21_3bot.execution import (
    Credentials, DemoAdapter, DemoRest, ExecutionError,
    UnknownExecutionState)
from b21_3bot.market import Kline
from b21_3bot.risk_analytics import PortfolioRiskAnalytics
from b21_3bot.runtime import Runtime
from b21_3bot.safety import (
    AccountLease, PositionRisk, RiskBook, default_process_probe)
from b21_3bot.scheduler import (
    M15_MS, ClosedBarScheduler, ExchangeClock, consecutive_slots)
from b21_3bot.service import (
    CAMPAIGN_RUNNING, RUNNING_CLASSIFICATIONS, status)
from b21_3bot.state import Journal
from b21_3bot.strategy import (
    LEVERAGE_LEVELS, AdaptiveLeveragePolicy, FrozenChampion,
    _absolute_correlation)


def rows(symbol, *, count=2977, start=0, trend=0.00002):
    values = []
    price = 100.0
    for index in range(count):
        opened = start + index * M15_MS
        price *= math.exp(trend)
        values.append(Kline(
            symbol=symbol,
            interval="15m",
            open_time_ms=opened,
            close_time_ms=opened + M15_MS - 1,
            open=price * 0.999,
            high=price * 1.001,
            low=price * 0.999,
            close=price,
            volume=10_000,
            quote_volume=1_000_000,
            taker_buy_base=5_000,
            closed=True))
    return values


class SchedulerTests(unittest.TestCase):
    def test_server_time_scheduler_is_independent_of_websocket(self):
        scheduler = ClosedBarScheduler(close_tolerance_ms=5_000)
        now = 10 * M15_MS + 5_000
        self.assertEqual(scheduler.due_slots(now), [10 * M15_MS])
        scheduler.reserve(10 * M15_MS, now)
        scheduler.complete(10 * M15_MS)
        self.assertEqual(scheduler.due_slots(now), [])
        self.assertEqual(
            scheduler.due_slots(now + M15_MS),
            [11 * M15_MS])

    def test_pending_slot_survives_restart_without_duplication(self):
        scheduler = ClosedBarScheduler()
        scheduler.last_completed_slot = 4 * M15_MS
        scheduler.reserve(5 * M15_MS, 1)
        restored = ClosedBarScheduler()
        restored.restore(scheduler.snapshot())
        self.assertEqual(
            restored.due_slots(8 * M15_MS),
            [5 * M15_MS])
        restored.complete(5 * M15_MS)
        self.assertEqual(
            restored.due_slots(5 * M15_MS), [])

    def test_consecutive_real_slot_contract(self):
        self.assertTrue(consecutive_slots([
            M15_MS, 2 * M15_MS, 3 * M15_MS]))
        self.assertFalse(consecutive_slots([
            M15_MS, 3 * M15_MS]))
        self.assertFalse(consecutive_slots([
            M15_MS, M15_MS]))

    def test_exchange_clock_uses_round_trip_midpoint(self):
        local = iter([1_000, 1_020, 1_020])
        mono = iter([0.0, 0.020])
        clock = ExchangeClock(
            local_now_ms=lambda: next(local),
            monotonic=lambda: next(mono),
            maximum_offset_ms=2_500)
        result = clock.sync(lambda: 1_015)
        self.assertEqual(result["offset_ms"], 5)
        self.assertEqual(result["round_trip_ms"], 20)

    def test_exact_slot_confirmation_rejects_open_bar(self):
        with tempfile.TemporaryDirectory() as directory:
            now = 3_000_000_000
            runtime = Runtime(
                root=Path(directory), now_ms=lambda: now)
            runtime.active_symbols = {"BTCUSDT"}
            history = rows("BTCUSDT")
            last = history[-1]
            slot = last.open_time_ms + M15_MS
            history[-1] = Kline(
                **{
                    **last.__dict__,
                    "close_time_ms": slot,
                    "closed": False,
                })
            runtime.market.seed("BTCUSDT", history)

            class Rest:
                @staticmethod
                def premium_indexes():
                    return [{
                        "symbol": "BTCUSDT",
                        "markPrice": "100",
                        "indexPrice": "100",
                        "lastFundingRate": "0",
                        "nextFundingTime": "0",
                    }]

                @staticmethod
                def causal_backfill(*args, **kwargs):
                    raise AssertionError(
                        "exact-slot open bar must not trigger older backfill")

                @staticmethod
                def book_ticker(symbol):
                    raise AssertionError(
                        "open bar must be rejected before book confirmation")

            runtime.rest = Rest()
            result = runtime._confirm_closed_slot(slot)
            self.assertEqual(
                result["rejected"]["BTCUSDT"],
                "EXACT_CLOSED_BAR_NOT_CONFIRMED")
            self.assertEqual(result["confirmed_count"], 0)
            self.assertFalse(result["open_bars_used"])

    def test_decision_after_checkpoint_is_replayed_once(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime = Runtime(root=root)
            histories = {
                "BTCUSDT": rows("BTCUSDT"),
                "ETHUSDT": rows("ETHUSDT", trend=-0.00001),
            }
            for symbol, values in histories.items():
                runtime.market.seed(symbol, values)
                runtime.market.latest[symbol].update({
                    "bid_price": values[-1].close * 0.9999,
                    "ask_price": values[-1].close * 1.0001,
                    "bid_quantity": 100,
                    "ask_quantity": 100,
                    "funding_rate": 0,
                })
            slot = histories["BTCUSDT"][-1].open_time_ms + M15_MS
            runtime.scheduler.last_completed_slot = slot - M15_MS
            runtime.scheduler.reserve(slot, runtime.now_ms())
            runtime.pending_decision_slot = slot
            runtime._checkpoint()
            decision = runtime.champion.evaluate(
                runtime.histories, runtime.market.latest, slot,
                eligible_symbols=set(histories))
            payload = decision.payload()
            payload["slot_context"] = {"status": "PASS"}
            payload["preflight"] = False
            runtime.journal.append(
                "DECISION", decision.decision_id,
                runtime.now_ms(), payload)

            recovered = Runtime(root=root)
            for symbol, values in histories.items():
                recovered.market.seed(symbol, values)
                recovered.market.latest[symbol].update(
                    runtime.market.latest[symbol])
            recovered._restore_checkpoint(recovered.checkpoint.load())
            self.assertEqual(recovered.counters["decisions"], 1)
            self.assertEqual(recovered.counters["decision_cycles"], 1)
            self.assertEqual(
                recovered.counters["closed_bar_sync_cycles"], 1)
            self.assertEqual(
                recovered.counters["abstentions"],
                int(decision.abstained))
            self.assertEqual(
                recovered.counters["signals"],
                len(decision.entry_signals))
            recovered._process_decision(
                slot, slot_context={"status": "PASS"},
                allow_entries=False)
            self.assertEqual(recovered.counters["decisions"], 1)
            self.assertEqual(
                recovered.counters["closed_bar_sync_cycles"], 1)
            self.assertEqual(sum(
                event_id == decision.decision_id
                for event_id in recovered.journal.event_ids), 1)

    def test_due_slot_runs_one_natural_decision_exactly_once(self):
        with tempfile.TemporaryDirectory() as directory:
            slot = 4_000 * M15_MS
            now = slot + 5_000
            runtime = Runtime(
                root=Path(directory), now_ms=lambda: now)
            for symbol, trend in (
                    ("BTCUSDT", 0.00002),
                    ("ETHUSDT", -0.00001)):
                values = rows(symbol, trend=trend)
                runtime.market.seed(symbol, values)
            runtime.rest.server_time = lambda: now
            runtime._confirm_closed_slot = lambda value: {
                "slot_ms": value,
                "status": "PASS",
                "decision_eligible_count": 0,
                "decision_eligible_symbols": [],
            }
            first = runtime._run_due_decisions()
            second = runtime._run_due_decisions()
            self.assertEqual(len(first), 1)
            self.assertEqual(second, [])
            self.assertEqual(runtime.counters["closed_bar_sync_cycles"], 1)
            self.assertEqual(runtime.counters["decision_cycles"], 1)
            self.assertEqual(runtime.counters["decisions"], 1)
            self.assertEqual(
                runtime.counters["abstentions"]
                + int(runtime.counters["signals"] > 0), 1)
            self.assertEqual(runtime.last_decision_slot, slot)

    def test_missing_event_is_recovered_by_causal_backfill(self):
        with tempfile.TemporaryDirectory() as directory:
            now = 3_000_000_000
            runtime = Runtime(
                root=Path(directory), now_ms=lambda: now)
            runtime.active_symbols = {"BTCUSDT"}
            history = rows("BTCUSDT", count=2976)
            runtime.market.seed("BTCUSDT", history)
            slot = history[-1].open_time_ms + 2 * M15_MS
            recovered = rows(
                "BTCUSDT", count=1,
                start=slot - M15_MS)

            class Rest:
                backfills = 0

                @staticmethod
                def premium_indexes():
                    return [{
                        "symbol": "BTCUSDT",
                        "markPrice": "100",
                        "indexPrice": "100",
                        "lastFundingRate": "0",
                        "nextFundingTime": "0",
                    }]

                @classmethod
                def causal_backfill(cls, *args, **kwargs):
                    cls.backfills += 1
                    return recovered

                @staticmethod
                def book_ticker(symbol):
                    return {
                        "bidPrice": "99.9", "askPrice": "100.1",
                        "bidQty": "10", "askQty": "10",
                    }

            runtime.rest = Rest()
            result = runtime._confirm_closed_slot(slot)
            self.assertEqual(Rest.backfills, 1)
            self.assertEqual(result["confirmed_symbols"], ["BTCUSDT"])
            self.assertFalse(result["open_bars_used"])

    def test_preflight_decision_record_never_counts_as_live(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = Runtime(root=Path(directory))
            runtime._replay_runtime_records([{
                "kind": "DECISION",
                "event_id": "preflight-b21-3-decision-any",
                "payload": {
                    "preflight": True,
                    "ranking": [],
                    "signals": [],
                    "abstained": True,
                    "regime": "BALANCED",
                },
            }])
            self.assertEqual(runtime.counters["decisions"], 0)
            self.assertEqual(runtime.counters["decision_cycles"], 0)


class StrategyAndRiskTests(unittest.TestCase):
    def test_correlation_penalty_is_absolute_bounded_and_causal(self):
        left = [float(index) for index in range(64)]
        inverse = [-value for value in left]
        self.assertAlmostEqual(
            _absolute_correlation(left, inverse), 1.0, places=12)
        self.assertEqual(
            _absolute_correlation(left[:31], inverse[:31]), 0.0)

    def test_adaptive_level_table_is_exact(self):
        self.assertEqual({
            level: (
                row.leverage, row.risk_fraction,
                row.maximum_notional_fraction)
            for level, row in LEVERAGE_LEVELS.items()
        }, {
            0: (1, 0.0, 0.0),
            1: (2, 0.0035, 0.125),
            2: (3, 0.0065, 0.175),
            3: (4, 0.01, 0.225),
            4: (5, 0.0125, 0.275),
            5: (6, 0.015, 0.30),
        })

    def test_penalties_only_reduce_and_losses_never_raise_level(self):
        policy = AdaptiveLeveragePolicy()
        baseline = policy.select(0.90, net_edge=0.001)
        penalized = policy.select(
            0.90, net_edge=0.001,
            volatility_penalty=0.8,
            spread_penalty=0.8)
        losing = policy.select(
            0.90, net_edge=0.001,
            loss_state=-0.02, current_level=2)
        add_loser = policy.select(
            0.90, net_edge=0.001, adding_to_loser=True)
        self.assertEqual(baseline["level"], 5)
        self.assertLess(penalized["level"], baseline["level"])
        self.assertLessEqual(losing["level"], 2)
        self.assertEqual(add_loser["level"], 0)
        self.assertFalse(losing["loss_state_used_for_increase"])

    def test_correlation_beta_and_es_reduce_leverage(self):
        policy = AdaptiveLeveragePolicy()
        baseline = policy.select(0.90, net_edge=0.001)
        reduced = policy.select(
            0.90, net_edge=0.001,
            correlation_penalty=0.6,
            beta_penalty=0.7,
            expected_shortfall_penalty=0.8)
        self.assertEqual(baseline["level"], 5)
        self.assertEqual(reduced["level"], 2)
        self.assertLess(
            LEVERAGE_LEVELS[reduced["level"]].risk_fraction,
            LEVERAGE_LEVELS[baseline["level"]].risk_fraction)

    def test_first_level_five_position_is_not_self_blocked(self):
        risk = RiskBook(maximum_open_risk=0.04)
        permission = risk.permit_entry(
            symbol="BTCUSDT", notional=1_500, equity=5_000,
            risk_fraction=0.015, beta_after=0.5,
            expected_shortfall_after=0.01,
            correlated_factor_fraction_after=0.30)
        self.assertTrue(permission["allowed"])

    def test_aggregate_limits_three_positions_four_percent_one_l5(self):
        policy = AdaptiveLeveragePolicy()
        allowed, blocks = policy.aggregate_allowed(
            LEVERAGE_LEVELS[5], [1, 5], [0.0035, 0.015])
        self.assertFalse(allowed)
        self.assertIn("MAXIMUM_ONE_LEVEL_5", blocks)
        allowed, blocks = policy.aggregate_allowed(
            LEVERAGE_LEVELS[4], [3, 3, 3], [0.01, 0.01, 0.01])
        self.assertFalse(allowed)
        self.assertIn("MAXIMUM_THREE_POSITIONS", blocks)
        self.assertIn("MAXIMUM_TOTAL_OPEN_RISK_4_PERCENT", blocks)

    def test_flat_decision_still_has_regime_and_full_ranking(self):
        histories = {
            "BTCUSDT": rows("BTCUSDT"),
            "ETHUSDT": rows("ETHUSDT", trend=-0.00001),
        }
        slot = histories["BTCUSDT"][-1].open_time_ms + M15_MS
        latest = {
            symbol: {
                "bid_price": values[-1].close * 0.9999,
                "ask_price": values[-1].close * 1.0001,
                "bid_quantity": 100,
                "ask_quantity": 100,
                "funding_rate": 0,
            }
            for symbol, values in histories.items()
        }
        decision = FrozenChampion(
            symbol_order=histories).evaluate(
                histories, latest, slot,
                eligible_symbols=set(histories))
        self.assertNotEqual(decision.regime, "UNCLASSIFIED")
        self.assertEqual(len(decision.ranking), 2)
        self.assertTrue(all(
            row.raw_score_not_probability
            for row in decision.ranking))
        self.assertTrue(all(
            0 <= row.quality_score <= 1
            for row in decision.ranking))
        self.assertEqual(
            set(decision.ranking[0].__dict__),
            {
                "symbol", "quality_score",
                "raw_score_not_probability", "direction",
                "native_conviction", "gross_edge",
                "estimated_cost", "net_edge", "stability",
                "regime_fit", "liquidity", "uncertainty",
                "correlation_penalty", "tail_risk_penalty",
                "eligible_for_signal", "block_reasons",
            })

    def test_sizing_stop_risk_and_aggregate_four_percent_are_consistent(self):
        sizing = PortfolioRiskAnalytics.size(
            equity=5_000, price=100,
            risk_fraction=0.015,
            volatility_15m=0.002,
            maximum_notional_fraction=0.30,
            quote_volume_15m=1_000_000)
        self.assertTrue(sizing["consistent"])
        self.assertLessEqual(sizing["notional"], 1_500)
        self.assertAlmostEqual(
            sizing["risk_usdt"],
            sizing["notional"] * sizing["stop_fraction"])
        risk = RiskBook(maximum_open_risk=0.04)
        risk.positions["BTCUSDT"] = PositionRisk(
            symbol="BTCUSDT", side="LONG",
            notional=1_000, open_risk_fraction=0.03,
            first_fill_ms=1, entry_price=100,
            current_price=100, leverage_level=3)
        permission = risk.permit_entry(
            symbol="ETHUSDT", notional=500, equity=5_000,
            risk_fraction=0.015, beta_after=0,
            expected_shortfall_after=0,
            correlated_factor_fraction_after=0)
        self.assertFalse(permission["allowed"])
        self.assertIn("OPEN_RISK", permission["reasons"])


class ExecutionClockTests(unittest.TestCase):
    def test_timestamp_error_resyncs_and_retries_exactly_once(self):
        responses = [
            (400, {"code": -1021, "msg": "timestamp outside"}, {}),
            (200, {"serverTime": 1_050}, {}),
            (200, {"totalMarginBalance": "5000"}, {}),
        ]
        calls = []

        def transport(method, url, headers, body, timeout):
            calls.append((method, url))
            return responses.pop(0)

        rest = DemoRest(
            Credentials("key", "secret"),
            transport=transport,
            timestamp_provider=lambda: 1_000)
        result = rest.account()
        self.assertEqual(result["totalMarginBalance"], "5000")
        self.assertEqual(len(calls), 3)
        self.assertEqual(rest.clock_sync_count, 1)

    def test_ambiguous_order_is_never_blindly_resent(self):
        calls = []

        def transport(method, url, headers, body, timeout):
            calls.append((method, url))
            raise TimeoutError()

        rest = DemoRest(
            Credentials("key", "secret"),
            transport=transport,
            timestamp_provider=lambda: 1_000)
        with self.assertRaises(UnknownExecutionState):
            rest.place_order({
                "symbol": "BTCUSDT",
                "side": "BUY",
                "type": "MARKET",
                "quantity": "0.001",
                "newClientOrderId": "b21-3-e-ambiguous",
            })
        self.assertEqual(len(calls), 1)

    def test_dynamic_isolated_leverage_bracket_and_quantization(self):
        class Rest:
            base_url = DEMO_REST

            def __init__(self):
                self.margin = "CROSSED"
                self.leverage = 2

            def symbol_config(self, symbol=None):
                return [{
                    "symbol": "BTCUSDT",
                    "marginType": self.margin,
                    "leverage": self.leverage,
                }]

            def set_isolated(self, symbol):
                self.margin = "ISOLATED"
                return {}

            def set_leverage(self, symbol, leverage):
                self.leverage = int(leverage)
                return {}

            def leverage_brackets(self, symbol=None):
                return [{
                    "symbol": "BTCUSDT",
                    "brackets": [{
                        "initialLeverage": 10,
                        "notionalCap": "50000",
                    }],
                }]

        with tempfile.TemporaryDirectory() as directory:
            adapter = DemoAdapter(
                ["BTCUSDT"],
                Journal(Path(directory) / "journal.jsonl"),
                rest=Rest())
            adapter.filters["BTCUSDT"] = {
                "LOT_SIZE": {"stepSize": "0.001"},
                "PRICE_FILTER": {"tickSize": "0.10"},
                "MIN_NOTIONAL": {"minNotional": "5"},
            }
            configured = adapter.ensure_symbol_configuration(
                "BTCUSDT", leverage=6)
            quantity, price = adapter.quantize(
                "BTCUSDT", 0.12349, 100.09)
        self.assertEqual(configured["margin_type"], "ISOLATED")
        self.assertEqual(configured["leverage"], 6)
        self.assertEqual(configured["maximum_notional"], "50000")
        self.assertEqual((quantity, price), ("0.123", "100.00"))

    def test_technical_probe_exception_is_narrow_and_auditable(self):
        class Rest:
            base_url = DEMO_REST

            def __init__(self):
                self.orders = []

            def place_order(self, params):
                self.orders.append(params)
                return {
                    **params,
                    "orderId": len(self.orders),
                    "status": "FILLED",
                }

        with tempfile.TemporaryDirectory() as directory:
            rest = Rest()
            adapter = DemoAdapter(
                ["BTCUSDT"],
                Journal(Path(directory) / "journal.jsonl"),
                rest=rest, now_ms=lambda: 1_000)
            adapter.filters["BTCUSDT"] = {
                "LOT_SIZE": {"stepSize": "0.001"},
                "PRICE_FILTER": {"tickSize": "0.10"},
                "MIN_NOTIONAL": {"minNotional": "5"},
            }
            adapter.entries_blocked_reason = (
                "DEGRADED_NO_LIVE_DECISION_CYCLE")
            account_lease = AccountLease(
                lease_id="probe", owner_pid=1,
                issued_ms=999, expires_ms=2_000,
                authenticated_host=DEMO_REST,
                account_reconciled=True,
                config_sha256=CONFIG_SHA256)
            with self.assertRaises(ExecutionError):
                adapter.send(
                    account_lease, intent_id="ordinary-entry",
                    symbol="BTCUSDT", side="BUY", quantity=0.1,
                    style="TAKER_MARKET")
            with self.assertRaises(ExecutionError):
                adapter.send(
                    account_lease, intent_id="ordinary-entry",
                    symbol="BTCUSDT", side="BUY", quantity=0.1,
                    style="TAKER_MARKET", technical_probe=True)
            result = adapter.send(
                account_lease, intent_id="B21-3-PROBE-1000",
                symbol="BTCUSDT", side="BUY", quantity=0.1,
                style="TAKER_MARKET", technical_probe=True)
            self.assertEqual(result["status"], "FILLED")
            self.assertEqual(len(rest.orders), 1)
            self.assertEqual(
                adapter.entries_blocked_reason,
                "DEGRADED_NO_LIVE_DECISION_CYCLE")
            probe_intent = adapter.journal.records()[-2]["payload"]
            self.assertTrue(probe_intent["technical_probe"])

    def test_authenticated_mainnet_endpoint_is_impossible(self):
        with self.assertRaises(ConfigError):
            assert_authenticated_url(
                "https://fapi.binance.com/fapi/v1/order")


class ConfigAndWatchdogTests(unittest.TestCase):
    def test_account_owner_detects_b21_1_and_b21_2_runtimes(self):
        rows = [
            {
                "ProcessId": 41001,
                "ParentProcessId": 1,
                "CommandLine":
                    "python -m b21_1bot.cli supervise --mode DEMO",
            },
            {
                "ProcessId": 41002,
                "ParentProcessId": 1,
                "CommandLine":
                    "python -m b21_2bot.cli run-engine --mode DEMO",
            },
        ]
        with patch("b21_3bot.safety.subprocess.run") as execute:
            execute.return_value.stdout = json.dumps(rows)
            conflicts = default_process_probe()
        self.assertEqual(
            [row["label"] for row in conflicts],
            ["B21_1_LEGACY_RUNTIME", "B21_2_ROLLBACK_RUNTIME"])

    def test_config_freezes_candidates_universe_and_risk(self):
        config = load_config()
        self.assertEqual(
            config["operational_policy"]["candidate_set"],
            [
                "C0_EXACT", "C1_RELAXED_THRESHOLD",
                "C2_LARGER_TOP_K",
                "C3_RELAXED_AND_LARGER_TOP_K",
                "C4_ADAPTIVE_REGIME_NET_EDGE",
            ])
        self.assertEqual(
            config["operational_policy"]["selected_candidate"],
            "C2_LARGER_TOP_K")
        self.assertEqual(
            config["universe"][
                "formally_excluded_insufficient_history"],
            ["MKRUSDT", "PEPEUSDT", "SHIBUSDT"])
        self.assertEqual(
            config["risk"]["maximum_open_risk_fraction"], 0.04)
        self.assertEqual(CONFIG_SHA256, (
            "0fbdfad70e23c6a61204652fb5a7409ce69364687346181f0b8c6478b98208aa"))

    def test_watchdog_does_not_call_running_without_live_decision(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = Runtime(root=Path(directory))
            runtime.clock.last_sync_local_ms = runtime.now_ms()
            runtime.universe_state["status"] = "PASS"
            self.assertEqual(
                runtime._watchdog_operational_state(),
                "DEGRADED_NO_LIVE_DECISION_CYCLE")
            runtime.counters.update({
                "closed_bar_sync_cycles": 1,
                "decision_cycles": 1,
                "decisions": 1,
                "abstentions": 1,
            })
            runtime.last_decision_slot = M15_MS
            runtime.last_decision_completed_ms = runtime.now_ms()
            runtime.regime = "BALANCED"
            self.assertEqual(
                runtime._watchdog_operational_state(), "RUNNING")

    def test_incomplete_universe_is_explicit_and_blocks_entries(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = Runtime(root=Path(directory))
            runtime.clock.last_sync_local_ms = runtime.now_ms()
            runtime.universe_state["status"] = (
                "DEGRADED_UNIVERSE_INCOMPLETE")
            self.assertEqual(
                runtime._watchdog_operational_state(),
                "DEGRADED_UNIVERSE_INCOMPLETE")
            self.assertEqual(
                runtime.risk.entries_blocked_reason,
                "DEGRADED_UNIVERSE_INCOMPLETE")

    def test_demo_execution_universe_is_declared_separately(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = Runtime(root=Path(directory), mode="DEMO")
            runtime.active_symbols = {
                "BTCUSDT", "ETHUSDT", "ICPUSDT"}
            declared = runtime._apply_execution_universe({
                "eligible_symbols": ["BTCUSDT", "ETHUSDT"],
            })
            self.assertEqual(declared["status"], "PASS")
            self.assertEqual(declared["data_eligible_count"], 3)
            self.assertEqual(declared["execution_eligible_count"], 2)
            self.assertEqual(
                declared["execution_eligible"],
                ["BTCUSDT", "ETHUSDT"])
            self.assertEqual(
                declared["execution_formally_excluded"]["ICPUSDT"],
                {
                    "reason": "DEMO_EXECUTION_FILTER_UNAVAILABLE",
                    "formal": True,
                })
            self.assertEqual(
                runtime.execution_eligible_symbols,
                {"BTCUSDT", "ETHUSDT"})

    def test_service_classification_enforces_natural_decision_gate(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            now = 1_000_000
            (root / "engine.lock").write_text(
                json.dumps({"pid": 10}), encoding="utf-8")
            (root / "supervisor.json").write_text(
                json.dumps({"pid": 11}), encoding="utf-8")
            base = {
                "mode": "DEMO",
                "state": "RUNNING",
                "operational_state":
                    "DEGRADED_NO_LIVE_DECISION_CYCLE",
                "order_transmission": True,
                "authenticated_demo_host": DEMO_REST,
                "heartbeat_ms": now,
                "market": {"heartbeat_ms": now},
                "clock": {"healthy": True},
                "universe": {"status": "PASS"},
                "account": {
                    "reconciliation": "PASS",
                    "protective_coverage": "NOT_APPLICABLE",
                },
                "authenticated_stream": {
                    "connected": True,
                    "dropped_events": 0,
                    "last_io_age_seconds": 1,
                },
                "closed_bar_sync_cycles": 0,
                "decision_cycles": 0,
                "decisions": 0,
                "last_decision_slot": 0,
                "regime": "UNCLASSIFIED",
                "abstentions": 0,
                "signals": 0,
            }
            state_path = root / "state.json"
            state_path.write_text(json.dumps(base), encoding="utf-8")
            with (
                patch("b21_3bot.service.pid_alive", return_value=True),
                patch(
                    "b21_3bot.service.time.time_ns",
                    return_value=now * 1_000_000),
            ):
                degraded = status(root=root)
                self.assertEqual(
                    degraded["classification"],
                    "DEGRADED_NO_LIVE_DECISION_CYCLE")
                state_path.write_text(json.dumps({
                    **base,
                    "operational_state": "RUNNING",
                    "closed_bar_sync_cycles": 1,
                    "decision_cycles": 1,
                    "decisions": 1,
                    "last_decision_slot": M15_MS,
                    "regime": "BALANCED",
                    "abstentions": 1,
                }), encoding="utf-8")
                running = status(root=root)
            # The running classification names the contract that is actually
            # running: B21.3.2 must not report a campaign under B21.3's name.
            self.assertEqual(running["classification"], CAMPAIGN_RUNNING)
            self.assertIn(
                CAMPAIGN_RUNNING, RUNNING_CLASSIFICATIONS)
            self.assertIn(
                "B21_3_DEMO_AGGRESSIVE_CAMPAIGN_RUNNING",
                RUNNING_CLASSIFICATIONS,
                "B21.3's committed evidence is written in the legacy name and "
                "is preserved, not rewritten")


if __name__ == "__main__":
    unittest.main()
