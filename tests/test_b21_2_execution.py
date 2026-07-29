import hashlib
import json
import tempfile
import threading
import unittest
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from b21_2bot.config import CONFIG_SHA256, DEMO_REST
from b21_2bot.execution import (
    ConditionalEndpointContractError,
    Credentials,
    DemoAdapter,
    DemoRest,
    DemoUnavailable,
    ExecutionError,
    UnknownExecutionState,
    client_algo_id,
)
from b21_2bot.lifecycle import LifecycleBook
from b21_2bot.safety import (
    AccountLease,
    reconcile_account,
    verify_protective_coverage,
)
from b21_2bot.state import Checkpoint, Journal
from b21_2bot.telemetry import EconomicLedger, OpenTrade
from b21_2bot.user_stream import AuthenticatedStream, UserEventProcessor


def lease(now=1_000):
    return AccountLease(
        lease_id="lease", owner_pid=1, issued_ms=now - 1,
        expires_ms=now + 10_000, authenticated_host=DEMO_REST,
        account_reconciled=True, config_sha256=CONFIG_SHA256)


class Transport:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, method, url, headers, body, timeout):
        self.calls.append((method, url, headers, body, timeout))
        return self.responses.pop(0)


class Exchange:
    base_url = DEMO_REST

    def __init__(self):
        self.normal = []
        self.algo = []
        self.positions_rows = []
        self.calls = []
        self.algo_sequence = 0

    def place_order(self, params):
        self.calls.append(("place_order", dict(params)))
        result = {
            **params, "status": "NEW",
            "orderId": len(self.normal) + 1,
        }
        self.normal.append(result)
        return result

    def query_order(self, symbol, client_id):
        return next(
            row for row in self.normal
            if row.get("newClientOrderId") == client_id
            or row.get("clientOrderId") == client_id)

    def cancel_order(self, symbol, client_id):
        self.calls.append(("cancel_order", client_id))
        return {"status": "CANCELED", "clientOrderId": client_id}

    def place_algo(self, params):
        self.calls.append(("place_algo", dict(params)))
        self.algo_sequence += 1
        result = {
            **params, "algoStatus": "NEW",
            "algoId": self.algo_sequence,
        }
        self.algo.append(result)
        return result

    def query_algo(self, *, client_algo_id=None, algo_id=None):
        return next(
            row for row in self.algo
            if row.get("clientAlgoId") == client_algo_id
            or str(row.get("algoId")) == str(algo_id))

    def cancel_algo(self, *, client_algo_id=None, algo_id=None):
        self.calls.append(("cancel_algo", client_algo_id or algo_id))
        return {
            "algoStatus": "CANCELED",
            "clientAlgoId": client_algo_id,
        }

    def open_orders(self, symbol=None):
        return list(self.normal)

    def open_algo_orders(self, symbol=None):
        return list(self.algo)

    def positions(self):
        return list(self.positions_rows)


class RestContractTests(unittest.TestCase):
    def test_conditional_normal_order_is_blocked_before_network(self):
        transport = Transport([])
        rest = DemoRest(
            Credentials("key", "secret"), transport=transport,
            timestamp_provider=lambda: 123)
        with self.assertRaises(ConditionalEndpointContractError):
            rest.place_order({
                "symbol": "BTCUSDT", "side": "BUY",
                "type": "STOP_MARKET", "quantity": "0.001",
                "newClientOrderId": "b21-2-e-x",
            })
        self.assertEqual(transport.calls, [])

    def test_exchange_minus_4120_is_contract_failure(self):
        transport = Transport([(
            400,
            {"code": -4120, "msg": "STOP_ORDER_SWITCH_ALGO"},
            {},
        )])
        rest = DemoRest(
            Credentials("key", "secret"), transport=transport,
            timestamp_provider=lambda: 123)
        with self.assertRaises(ConditionalEndpointContractError):
            rest.request(
                "POST", "/fapi/v1/order",
                {"symbol": "BTCUSDT"}, signed=True,
                unknown_on_transport=True)

    def test_only_specific_503_is_unknown_execution(self):
        unknown = Transport([(
            503,
            {"code": -1000, "msg":
             "Unknown error, please check your request or try again later."},
            {},
        )])
        rest = DemoRest(Credentials("key", "secret"), transport=unknown)
        with self.assertRaises(UnknownExecutionState):
            rest.request(
                "POST", "/fapi/v1/order", signed=True,
                unknown_on_transport=True)
        unavailable = Transport([(
            503, {"code": -1008, "msg": "Request throttled."}, {},
        )])
        rest = DemoRest(Credentials("key", "secret"), transport=unavailable)
        with self.assertRaises(DemoUnavailable):
            rest.request(
                "POST", "/fapi/v1/order", signed=True,
                unknown_on_transport=True)

    def test_algo_and_listen_key_contracts(self):
        transport = Transport([
            (200, {"algoId": 7, "algoStatus": "NEW"}, {}),
            (200, {"listenKey": "private-listen-key"}, {}),
        ])
        rest = DemoRest(
            Credentials("key", "secret"), transport=transport,
            timestamp_provider=lambda: 123)
        result = rest.place_algo({
            "symbol": "BTCUSDT", "side": "SELL",
            "algoType": "CONDITIONAL", "type": "STOP_MARKET",
            "quantity": "0.001", "triggerPrice": "50000",
            "reduceOnly": True, "clientAlgoId": "b21-2-as-id",
        })
        self.assertEqual(result["algoId"], 7)
        algo_call = transport.calls[0]
        parsed = urlsplit(algo_call[1])
        self.assertEqual(parsed.path, "/fapi/v1/algoOrder")
        self.assertEqual(parse_qs(parsed.query)["algoType"], ["CONDITIONAL"])
        self.assertIn("signature", parse_qs(parsed.query))
        self.assertEqual(algo_call[2]["X-MBX-APIKEY"], "key")
        self.assertEqual(rest.create_listen_key(), "private-listen-key")
        listen_call = transport.calls[1]
        self.assertEqual(urlsplit(listen_call[1]).query, "")
        self.assertEqual(listen_call[2]["X-MBX-APIKEY"], "key")

    def test_algo_update_uses_official_compact_identifiers(self):
        with tempfile.TemporaryDirectory() as directory:
            processor = UserEventProcessor(
                Journal(Path(directory) / "auth.jsonl"),
                now_ms=lambda: 2_000)
            events = processor.process({
                "e": "ALGO_UPDATE",
                "T": 1_999,
                "E": 2_000,
                "o": {
                    "caid": "b21-2-as-official",
                    "aid": 2148719,
                    "at": "CONDITIONAL",
                    "o": "TAKE_PROFIT",
                    "s": "BNBUSDT",
                    "S": "SELL",
                    "ps": "BOTH",
                    "q": "0.01",
                    "X": "REJECTED",
                    "ai": "",
                    "R": True,
                    "rm": "Reduce Only reject",
                },
            })
        self.assertEqual(events[0]["kind"], "REJECTED")
        self.assertEqual(
            events[0]["client_algo_id"], "b21-2-as-official")
        self.assertEqual(events[0]["algo_id"], "2148719")
        self.assertEqual(events[0]["order_type"], "TAKE_PROFIT")
        self.assertEqual(
            events[0]["reject_reason"], "Reduce Only reject")

    def test_complete_algo_endpoint_matrix_is_separate(self):
        transport = Transport([
            (200, {"clientAlgoId": "b21-2-as-query",
                   "symbol": "BTCUSDT"}, {}),
            (200, [], {}),
            (200, [], {}),
            (200, {"code": "200", "msg": "success"}, {}),
            (200, [{"clientAlgoId": "b21-2-as-open",
                    "symbol": "BTCUSDT"}], {}),
            (200, {"code": 200, "msg": "done"}, {}),
        ])
        rest = DemoRest(
            Credentials("key", "secret"), transport=transport,
            timestamp_provider=lambda: 123)
        rest.query_algo(client_algo_id="b21-2-as-query")
        rest.open_algo_orders("BTCUSDT")
        rest.all_algo_orders("BTCUSDT")
        rest.cancel_algo(client_algo_id="b21-2-as-query")
        rest.cancel_all_algo("BTCUSDT")
        methods_paths = [
            (method, urlsplit(url).path)
            for method, url, *_ in transport.calls
        ]
        self.assertEqual(methods_paths, [
            ("GET", "/fapi/v1/algoOrder"),
            ("GET", "/fapi/v1/openAlgoOrders"),
            ("GET", "/fapi/v1/allAlgoOrders"),
            ("DELETE", "/fapi/v1/algoOrder"),
            ("GET", "/fapi/v1/openAlgoOrders"),
            ("DELETE", "/fapi/v1/algoOpenOrders"),
        ])


class AdapterAndReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.journal = Journal(Path(self.temp.name) / "journal.jsonl")
        self.exchange = Exchange()
        self.adapter = DemoAdapter(
            ["BTCUSDT"], self.journal, rest=self.exchange,
            now_ms=lambda: 1_000)
        self.adapter.filters["BTCUSDT"] = {
            "LOT_SIZE": {"stepSize": "0.001"},
            "PRICE_FILTER": {"tickSize": "0.10"},
            "MIN_NOTIONAL": {"minNotional": "5"},
        }

    def tearDown(self):
        self.temp.cleanup()

    def test_current_demo_notional_field_is_enforced(self):
        self.adapter.filters["BTCUSDT"]["MIN_NOTIONAL"] = {
            "notional": "50"}
        self.assertEqual(
            self.adapter.minimum_notional("BTCUSDT"),
            Decimal("50"))
        with self.assertRaises(ExecutionError):
            self.adapter.quantize(
                "BTCUSDT", quantity=0.1, price=100)
        quantity, price = self.adapter.quantize(
            "BTCUSDT", quantity=0.1, price=100,
            enforce_min_notional=False)
        self.assertEqual((quantity, price), ("0.1", "100"))

    def test_protection_uses_algo_and_exchange_verification(self):
        result = self.adapter.ensure_protection(
            lease(), intent_id="trade-1", symbol="BTCUSDT",
            side="LONG", quantity=0.01, stop_price=50_000,
            take_profit_price=70_000)
        self.assertTrue(result["coverage_verified"])
        self.assertEqual([row[0] for row in self.exchange.calls], [
            "place_algo", "place_algo"])
        for _, params in self.exchange.calls:
            self.assertEqual(params["algoType"], "CONDITIONAL")
            self.assertTrue(params["reduceOnly"])
            self.assertIn("triggerPrice", params)
            self.assertNotIn("stopPrice", params)
            self.assertNotIn("newClientOrderId", params)

    def test_protection_failure_submits_exit_before_cancel(self):
        class FailsSecondAlgo(Exchange):
            def place_algo(inner_self, params):
                if inner_self.algo_sequence == 1:
                    inner_self.calls.append(("place_algo_failed", dict(params)))
                    raise RuntimeError("target failed")
                return super(FailsSecondAlgo, inner_self).place_algo(params)

        exchange = FailsSecondAlgo()
        adapter = DemoAdapter(
            ["BTCUSDT"], self.journal, rest=exchange,
            now_ms=lambda: 1_000)
        adapter.filters = self.adapter.filters
        with self.assertRaises(RuntimeError):
            adapter.protect_or_flatten(
                lease(), intent_id="trade-2", symbol="BTCUSDT",
                side="LONG", quantity=0.01, stop_price=50_000,
                take_profit_price=70_000)
        actions = [row[0] for row in exchange.calls]
        self.assertLess(
            actions.index("place_order"), actions.index("cancel_algo"))
        exit_order = next(
            row[1] for row in exchange.calls
            if row[0] == "place_order")
        self.assertTrue(exit_order["reduceOnly"])
        self.assertEqual(exit_order["type"], "MARKET")

    def test_reconciliation_separates_normal_and_algo_orphans(self):
        self.exchange.normal = [{
            "clientOrderId": "foreign-normal", "symbol": "BTCUSDT"}]
        self.exchange.algo = [{
            "clientAlgoId": "foreign-algo", "symbol": "BTCUSDT"}]
        result = reconcile_account(self.exchange, {})
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["unknown_normal_orders"], 1)
        self.assertEqual(result["unknown_algo_orders"], 1)
        self.assertEqual(result["unknown_orders"], 2)

    def test_exchange_protection_coverage_requires_stop_or_exit(self):
        position = {"symbol": "BTCUSDT", "positionAmt": "0.010"}
        target_only = [{
            "symbol": "BTCUSDT", "side": "SELL",
            "type": "TAKE_PROFIT_MARKET", "algoStatus": "NEW",
            "reduceOnly": True, "quantity": "0.010",
            "clientAlgoId": "b21-2-at-target",
        }]
        self.assertEqual(
            verify_protective_coverage(position, target_only)["status"],
            "FAIL")
        stop = [{**target_only[0], "type": "STOP_MARKET",
                 "clientAlgoId": "b21-2-as-stop"}]
        self.assertEqual(
            verify_protective_coverage(position, stop)["status"], "PASS")

    def test_submission_unknown_is_queried_and_never_resent(self):
        class AcceptedButUnknown(Exchange):
            def place_order(inner_self, params):
                row = {
                    **params, "clientOrderId": params["newClientOrderId"],
                    "orderId": 42, "status": "FILLED",
                    "executedQty": params["quantity"],
                    "cumQuote": "10",
                }
                inner_self.normal.append(row)
                inner_self.calls.append(("place_order", dict(params)))
                raise UnknownExecutionState("ambiguous response")

        exchange = AcceptedButUnknown()
        adapter = DemoAdapter(
            ["BTCUSDT"], self.journal, rest=exchange,
            now_ms=lambda: 1_000)
        adapter.filters = self.adapter.filters
        result = adapter.send(
            lease(), intent_id="unknown-entry",
            symbol="BTCUSDT", side="BUY", quantity=0.1,
            style="TAKER_MARKET")
        self.assertEqual(result["orderId"], 42)
        self.assertEqual(
            [row[0] for row in exchange.calls].count("place_order"), 1)
        resolution = adapter.resolve_unknown(
            symbol="BTCUSDT",
            normal_client_id=result["clientOrderId"])
        self.assertFalse(resolution["retry_allowed"])


class LifecycleAndAccountingTests(unittest.TestCase):
    def test_concurrent_journal_appends_preserve_one_hash_chain(self):
        with tempfile.TemporaryDirectory() as directory:
            journal = Journal(Path(directory) / "journal.jsonl")

            def writer(prefix):
                for index in range(20):
                    journal.append(
                        "SYSTEM", f"{prefix}-{index}", index,
                        {"writer": prefix, "index": index})

            threads = [
                threading.Thread(target=writer, args=(f"t{index}",))
                for index in range(4)
            ]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            result = journal.verify()
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["events"], 80)
        self.assertEqual(result["sequence"], 80)

    def test_concurrent_chain_repair_preserves_all_events(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first_path = root / "journal.jsonl"
            second_path = root / "second.jsonl"
            Journal(first_path).append(
                "SYSTEM", "first", 1, {"value": 1})
            Journal(second_path).append(
                "AUTHENTICATED", "second", 2, {"value": 2})
            corrupted = (
                first_path.read_bytes() + second_path.read_bytes())
            first_path.write_bytes(corrupted)
            source_hash = hashlib.sha256(corrupted).hexdigest()
            evidence = Journal.repair_concurrent_chain(
                first_path,
                expected_sha256=source_hash,
                backup_path=root / "backup.jsonl",
                evidence_path=root / "repair.json")
            records = Journal(first_path).records()
        self.assertEqual(evidence["status"], "PASS")
        self.assertEqual(evidence["records_preserved"], 2)
        self.assertEqual(
            [row["event_id"] for row in records],
            ["first", "second"])
        self.assertFalse(evidence["payloads_modified"])

    def test_partial_fill_survives_checkpoint_without_becoming_filled(self):
        with tempfile.TemporaryDirectory() as directory:
            journal = Journal(Path(directory) / "journal.jsonl")
            book = LifecycleBook(journal, now_ms=lambda: 10)
            book.create(
                trade_id="t1", symbol="BTCUSDT", side="LONG",
                exchange_event_id="signal")
            for target in (
                "DECISION", "ORDER_INTENT", "ORDER_SUBMITTED",
                "ACKNOWLEDGED",
            ):
                book.transition(
                    "t1", target,
                    exchange_event_id=f"event-{target}")
            delta = book.apply_cumulative_fill(
                "t1", cumulative_quantity="0.005",
                cumulative_quote="250", commission="0.1",
                realized_pnl="0", filled=False,
                exchange_event_id="partial")
            self.assertEqual(
                book.records["t1"].state, "PARTIALLY_FILLED")
            self.assertEqual(delta["delta_quantity"], "0.005")
            checkpoint = Checkpoint(Path(directory) / "checkpoint.json")
            checkpoint.write({"lifecycle": book.snapshot()})
            recovered = LifecycleBook(journal, now_ms=lambda: 20)
            recovered.restore(checkpoint.load()["lifecycle"])
            self.assertEqual(
                recovered.records["t1"].state, "PARTIALLY_FILLED")
            recovered.apply_cumulative_fill(
                "t1", cumulative_quantity="0.010",
                cumulative_quote="500", commission="0.2",
                realized_pnl="0", filled=True,
                exchange_event_id="filled")
            self.assertEqual(recovered.records["t1"].state, "FILLED")

    def test_actual_fill_pnl_does_not_double_count_slippage(self):
        ledger = EconomicLedger()
        ledger.open_trade(OpenTrade(
            trade_id="t", signal_event_id="s", decision_id="d",
            symbol="BTCUSDT", side="LONG", engine="CHAMPION",
            entry_regime="TREND", entry_time_ms=0,
            entry_price=100, quantity=2, initial_risk_usdt=10))
        closed = ledger.close_trade(
            "BTCUSDT", exit_time_ms=1000, exit_price=110,
            exit_regime="TREND", exit_reason="POLICY",
            fees=1, funding=2, slippage=5)
        self.assertEqual(closed.gross_pnl, 20)
        self.assertEqual(closed.net_pnl, 17)
        self.assertEqual(closed.slippage, 5)
        snapshot = ledger.snapshot()
        restored = EconomicLedger()
        restored.restore(snapshot)
        self.assertEqual(restored.closed[0].net_pnl, 17)

    def test_journal_replays_post_checkpoint_crash_window(self):
        with tempfile.TemporaryDirectory() as directory:
            journal = Journal(Path(directory) / "journal.jsonl")
            book = LifecycleBook(journal, now_ms=lambda: 100)
            book.create(
                trade_id="crash", symbol="BTCUSDT", side="LONG",
                exchange_event_id="signal")
            book.transition(
                "crash", "DECISION", exchange_event_id="decision",
                payload={"decision_id": "d1"})
            book.transition(
                "crash", "ORDER_INTENT",
                exchange_event_id="intent",
                payload={"active_intent_id": "d1"})
            checkpoint_sequence = journal.sequence
            snapshot = book.snapshot()
            journal.append(
                "ORDER_INTENT", "b21-2-e-crash", 101, {
                    "intent_id": "d1", "symbol": "BTCUSDT",
                    "side": "BUY", "reduce_only": False,
                })
            book.transition(
                "crash", "ORDER_SUBMITTED",
                exchange_event_id="submitted",
                payload={"normal_client_id": "b21-2-e-crash",
                         "normal_order_id": 7})
            book.apply_cumulative_fill(
                "crash", cumulative_quantity="0.01",
                cumulative_quote="500", commission="0.1",
                realized_pnl="0", filled=False,
                exchange_event_id="partial")
            recovered = LifecycleBook(journal, now_ms=lambda: 200)
            recovered.restore(snapshot)
            recovered.replay(
                journal.records(after_sequence=checkpoint_sequence))
            record = recovered.records["crash"]
            self.assertEqual(record.state, "PARTIALLY_FILLED")
            self.assertIn("b21-2-e-crash", record.normal_client_ids)
            self.assertEqual(record.cumulative_filled_quantity, "0.01")
            self.assertEqual(record.entry_price, "50000")
            self.assertEqual(record.first_fill_ms, 100)


class UserStreamTests(unittest.TestCase):
    def test_exact_once_and_out_of_order_cumulative_events(self):
        with tempfile.TemporaryDirectory() as directory:
            processor = UserEventProcessor(
                Journal(Path(directory) / "journal.jsonl"))
            fill = {
                "e": "ORDER_TRADE_UPDATE", "E": 200,
                "o": {
                    "s": "BTCUSDT", "S": "BUY", "c": "b21-2-e-1",
                    "i": 1, "X": "PARTIALLY_FILLED", "x": "TRADE",
                    "z": "0.01", "Z": "500", "n": "0.2", "rp": "0",
                },
            }
            first = processor.process(fill)
            self.assertEqual(first[0]["kind"], "PARTIAL_FILL")
            self.assertEqual(processor.process(fill), [])
            stale = {
                **fill, "E": 100,
                "o": {**fill["o"], "z": "0", "Z": "0", "x": "NEW"},
            }
            stale_events = processor.process(stale)
            self.assertEqual(stale_events[0]["kind"], "STALE_ORDER_EVENT")
            self.assertEqual(processor.out_of_order, 1)
            self.assertEqual(processor.duplicates, 1)

    def test_authenticated_url_is_demo_private_and_key_is_redacted(self):
        class Rest:
            def create_listen_key(inner_self):
                return "very-private-listen-key"

            def keepalive_listen_key(inner_self):
                return {}

            def close_listen_key(inner_self):
                return {}

        class Connection:
            def recv(inner_self):
                return json.dumps({
                    "e": "ACCOUNT_CONFIG_UPDATE", "E": 10,
                    "ac": {"s": "BTCUSDT", "l": 2},
                })

            def close(inner_self):
                pass

        urls = []

        def factory(url):
            urls.append(url)
            return Connection()

        with tempfile.TemporaryDirectory() as directory:
            stream = AuthenticatedStream(
                Rest(),
                UserEventProcessor(
                    Journal(Path(directory) / "journal.jsonl")),
                connection_factory=factory,
                monotonic=lambda: 1.0)
            events = stream.poll_once()
            self.assertEqual(events[0]["kind"], "ACCOUNT_CONFIG_CHANGED")
            self.assertEqual(
                urls[0],
                "wss://demo-fstream.binance.com/private/ws/"
                "very-private-listen-key")
            self.assertNotIn(
                "very-private-listen-key",
                json.dumps(stream.health()))

    def test_account_funding_and_algo_terminal_events(self):
        with tempfile.TemporaryDirectory() as directory:
            processor = UserEventProcessor(
                Journal(Path(directory) / "journal.jsonl"))
            account = processor.process({
                "e": "ACCOUNT_UPDATE", "E": 10, "T": 10,
                "a": {
                    "m": "FUNDING_FEE",
                    "B": [{"a": "USDT", "bc": "-0.25"}],
                    "P": [{
                        "s": "BTCUSDT", "ps": "BOTH",
                        "pa": "0.01", "ep": "50000",
                        "bep": "50010", "cr": "0",
                        "up": "-1", "mt": "isolated",
                    }],
                },
            })
            self.assertEqual(account[0]["kind"], "POSITION_CHANGED")
            self.assertEqual(account[1]["kind"], "FUNDING")
            algo = processor.process({
                "e": "ALGO_UPDATE", "E": 11, "T": 11,
                "o": {
                    "caid": "b21-2-as-stop", "aid": 1,
                    "o": "STOP_MARKET", "s": "BTCUSDT",
                    "S": "SELL", "q": "0.01",
                    "X": "FINISHED", "ai": "22", "R": True,
                },
            })
            self.assertEqual(algo[0]["kind"], "ALGO_FINISHED")
            self.assertEqual(algo[0]["actual_order_id"], "22")

    def test_keepalive_and_reconnect_force_rest_reconciliation(self):
        class Rest:
            def __init__(inner_self):
                inner_self.keys = 0
                inner_self.keepalives = 0

            def create_listen_key(inner_self):
                inner_self.keys += 1
                return f"listen-key-{inner_self.keys:02d}"

            def keepalive_listen_key(inner_self):
                inner_self.keepalives += 1
                return {}

            def close_listen_key(inner_self):
                return {}

        class Connection:
            def recv(inner_self):
                raise TimeoutError()

            def ping(inner_self, _payload):
                pass

            def close(inner_self):
                pass

        clock = [0.0]
        reconciliations = []
        rest = Rest()
        with tempfile.TemporaryDirectory() as directory:
            stream = AuthenticatedStream(
                rest,
                UserEventProcessor(
                    Journal(Path(directory) / "journal.jsonl")),
                connection_factory=lambda _url: Connection(),
                reconcile_callback=lambda: reconciliations.append(True),
                monotonic=lambda: clock[0],
                sleep=lambda _seconds: None,
                keepalive_seconds=10,
                stale_seconds=100)
            stream.connect()
            clock[0] = 11
            self.assertEqual(stream.poll_once(), [])
            self.assertEqual(rest.keepalives, 1)
            stream.reconnect(0)
            self.assertEqual(stream.generation, 2)
            self.assertEqual(stream.reconciliations, 1)
            self.assertEqual(reconciliations, [True])


if __name__ == "__main__":
    unittest.main()
