from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlsplit

from b21_1bot.config import CONFIG_SHA256, DEMO_REST
from b21_1bot.execution import (
    CredentialProvider, Credentials, DemoAdapter, DemoRest,
    DemoSecurityError, ExecutionError, FillTracker, client_order_id)
from b21_1bot.safety import (
    AccountBusy, AccountLease, AccountOwner, PositionRisk,
    PositionTTL, RiskBook, reconcile_account)
from b21_1bot.state import Journal


class FakeRest:
    base_url = DEMO_REST

    def __init__(self):
        self.orders = []
        self.cancelled = []

    def server_time(self):
        return 1000

    def set_timestamp_provider(self, value):
        self.timestamp_provider = value

    def account(self):
        return {"totalMarginBalance": "5000"}

    def position_mode(self):
        return {"dualSidePosition": False}

    def exchange_info(self):
        return {"symbols": [{
            "symbol": "BTCUSDT", "status": "TRADING",
            "filters": [
                {"filterType": "LOT_SIZE", "stepSize": "0.001"},
                {"filterType": "PRICE_FILTER", "tickSize": "0.10"},
                {"filterType": "MIN_NOTIONAL", "minNotional": "5"},
            ]}]}

    def positions(self):
        return []

    def open_orders(self):
        return []

    def place_order(self, params):
        self.orders.append(dict(params))
        return {
            "orderId": len(self.orders),
            "clientOrderId": params["newClientOrderId"],
            "status": "NEW",
        }

    def query_order(self, symbol, client_id):
        return {"symbol": symbol, "clientOrderId": client_id, "status": "NEW"}

    def cancel_order(self, symbol, client_id):
        self.cancelled.append((symbol, client_id))
        return {
            "symbol": symbol, "clientOrderId": client_id,
            "orderId": 1, "status": "CANCELED",
            "executedQty": "0", "cumQuote": "0"}


def lease(now=1000):
    return AccountLease(
        lease_id="lease", owner_pid=1, issued_ms=now,
        expires_ms=now + 10_000, authenticated_host=DEMO_REST,
        account_reconciled=True, config_sha256=CONFIG_SHA256)


class CredentialAndHostTests(unittest.TestCase):
    def test_credentials_redacted_and_ambiguous_names_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "demo.env"
            path.write_text(
                "BINANCE_DEMO_API_KEY=abc\n"
                "BINANCE_DEMO_API_SECRET=def\n"
                "DEMO_ORDER_CONFIRMATION=TESTNET_ONLY_NO_REAL_MONEY\n")
            credentials = CredentialProvider(path).load()
            self.assertNotIn("abc", repr(credentials))
            path.write_text(
                "BINANCE_API_KEY=abc\n"
                "BINANCE_DEMO_API_SECRET=def\n"
                "DEMO_ORDER_CONFIRMATION=TESTNET_ONLY_NO_REAL_MONEY\n")
            with self.assertRaises(DemoSecurityError):
                CredentialProvider(path).load()

    def test_signed_client_is_exact_demo_and_secret_not_in_url(self):
        captured = {}

        def transport(method, url, headers, *_):
            captured.update(method=method, url=url, headers=headers)
            return 200, {}, {}

        rest = DemoRest(
            Credentials("key-value", "secret-value"),
            transport=transport, timestamp_provider=lambda: 1)
        rest.request("GET", "/fapi/v3/account", signed=True)
        self.assertEqual(
            urlsplit(captured["url"]).hostname, "demo-fapi.binance.com")
        self.assertNotIn("secret-value", captured["url"])
        self.assertNotIn("key-value", captured["url"])
        self.assertEqual(
            captured["headers"]["X-MBX-APIKEY"], "key-value")

    def test_mainnet_or_unknown_path_impossible(self):
        rest = DemoRest(Credentials("k", "s"), transport=lambda *_: {})
        rest.base_url = "https://fapi.binance.com"
        with self.assertRaises(Exception):
            rest.server_time()
        rest.base_url = DEMO_REST
        with self.assertRaises(DemoSecurityError):
            rest.request("GET", "/api/v3/account", signed=True)


class OwnershipAndReconcileTests(unittest.TestCase):
    def test_account_lock_and_renewable_lease(self):
        with tempfile.TemporaryDirectory() as directory:
            now = [1000]
            owner = AccountOwner(
                Path(directory) / "account.lock",
                Path(directory) / "lease.json",
                process_probe=lambda: [], now_ms=lambda: now[0], pid=999999)
            clean = {
                "status": "PASS", "unknown_orders": 0,
                "unknown_positions": 0, "position_mismatches": []}
            current = owner.acquire(clean, ttl_ms=100)
            now[0] = 1050
            renewed = owner.renew(clean, ttl_ms=100)
            self.assertGreater(renewed.expires_ms, current.expires_ms)
            owner.release()

    def test_other_runtime_blocks_account(self):
        with tempfile.TemporaryDirectory() as directory:
            owner = AccountOwner(
                Path(directory) / "account.lock",
                Path(directory) / "lease.json",
                process_probe=lambda: [
                    {"label": "B20_RUNTIME", "pid": 123, "parent_pid": 1}],
                pid=999999)
            with self.assertRaises(AccountBusy):
                owner.acquire({
                    "status": "PASS", "unknown_orders": 0,
                    "unknown_positions": 0, "position_mismatches": []})

    def test_unknown_exposure_blocks_without_cancel(self):
        class UnknownRest(FakeRest):
            def positions(self):
                return [{"symbol": "ETHUSDT", "positionAmt": "1"}]

            def open_orders(self):
                return [{"clientOrderId": "foreign-1"}]

        result = reconcile_account(UnknownRest(), {})
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["unknown_orders"], 1)
        self.assertEqual(result["unknown_positions"], 1)
        self.assertTrue(result["safe_reduction_allowed"])


class ExecutionTests(unittest.TestCase):
    def make_adapter(self):
        directory = tempfile.TemporaryDirectory()
        journal = Journal(Path(directory.name) / "journal.jsonl")
        rest = FakeRest()
        adapter = DemoAdapter(
            ["BTCUSDT"], journal, rest=rest, now_ms=lambda: 1000)
        adapter.filters["BTCUSDT"] = {
            "LOT_SIZE": {"stepSize": "0.001"},
            "PRICE_FILTER": {"tickSize": "0.10"},
            "MIN_NOTIONAL": {"minNotional": "5"},
        }
        return directory, adapter, rest

    def test_client_order_prefix_and_length(self):
        value = client_order_id("intent", "ENTRY")
        self.assertTrue(value.startswith("b21-1-"))
        self.assertLessEqual(len(value), 36)

    def test_tick_lot_min_notional_rounding(self):
        directory, adapter, _ = self.make_adapter()
        self.addCleanup(directory.cleanup)
        self.assertEqual(
            adapter.quantize("BTCUSDT", 0.1239, 101.19),
            ("0.123", "101.10"))
        with self.assertRaises(ExecutionError):
            adapter.quantize("BTCUSDT", 0.001, 1)

    def test_order_intent_is_idempotent(self):
        directory, adapter, rest = self.make_adapter()
        self.addCleanup(directory.cleanup)
        first = adapter.send(
            lease(), intent_id="one", symbol="BTCUSDT", side="BUY",
            quantity=0.1, style="MARKETABLE_LIMIT", price=100)
        second = adapter.send(
            lease(), intent_id="one", symbol="BTCUSDT", side="BUY",
            quantity=0.1, style="MARKETABLE_LIMIT", price=100)
        self.assertEqual(first, second)
        self.assertEqual(len(rest.orders), 1)

    def test_cumulative_fill_delta_exact_once(self):
        tracker = FillTracker()
        first = tracker.apply({"executedQty": "0.1", "cumQuote": "10"})
        duplicate = tracker.apply({"executedQty": "0.1", "cumQuote": "10"})
        second = tracker.apply({"executedQty": "0.25", "cumQuote": "25"})
        self.assertEqual(first["delta_quantity"], "0.1")
        self.assertTrue(duplicate["duplicate"])
        self.assertEqual(second["delta_quantity"], "0.15")

    def test_cancel_replace_is_owned_bounded_and_idempotent(self):
        directory, adapter, rest = self.make_adapter()
        self.addCleanup(directory.cleanup)
        first = adapter.send(
            lease(), intent_id="replace", symbol="BTCUSDT", side="BUY",
            quantity=0.1, style="MARKETABLE_LIMIT", price=100)
        replacement = adapter.cancel_replace(
            lease(), intent_id="replace", symbol="BTCUSDT", side="BUY",
            quantity=0.1, price=100.1,
            original_client_id=first["clientOrderId"], sequence=1)
        self.assertEqual(len(rest.cancelled), 1)
        self.assertNotEqual(
            first["clientOrderId"], replacement["clientOrderId"])
        self.assertTrue(replacement["clientOrderId"].startswith("b21-1-r-"))
        with self.assertRaises(ExecutionError):
            adapter.cancel_replace(
                lease(), intent_id="replace", symbol="BTCUSDT",
                side="BUY", quantity=0.1, price=100.1,
                original_client_id=replacement["clientOrderId"],
                sequence=3)
        with self.assertRaises(DemoSecurityError):
            adapter.cancel_owned(
                lease(), symbol="BTCUSDT", client_id="foreign-order")

    def test_stop_and_take_profit_are_reduce_only(self):
        directory, adapter, rest = self.make_adapter()
        self.addCleanup(directory.cleanup)
        adapter.ensure_protection(
            lease(), intent_id="one", symbol="BTCUSDT", side="LONG",
            quantity=0.1, stop_price=95, take_profit_price=110)
        self.assertEqual(len(rest.orders), 2)
        self.assertTrue(all(row["reduceOnly"] for row in rest.orders))
        self.assertEqual(
            {row["type"] for row in rest.orders},
            {"STOP_MARKET", "TAKE_PROFIT_MARKET"})

    def test_entries_blocked_but_safe_reduction_allowed(self):
        directory, adapter, rest = self.make_adapter()
        self.addCleanup(directory.cleanup)
        adapter.entries_blocked_reason = "UNKNOWN_EXPOSURE"
        with self.assertRaises(ExecutionError):
            adapter.send(
                lease(), intent_id="one", symbol="BTCUSDT", side="BUY",
                quantity=0.1, style="TAKER_MARKET")
        adapter.safe_flatten(
            lease(), intent_id="exit", symbol="BTCUSDT",
            side="LONG", quantity=0.1)
        self.assertTrue(rest.orders[-1]["reduceOnly"])


class RiskAndTTLTests(unittest.TestCase):
    def test_risk_limits_and_one_position_per_symbol(self):
        book = RiskBook()
        allowed = book.permit_entry(
            symbol="BTCUSDT", notional=625, equity=5000,
            risk_fraction=0.008333333333333333,
            beta_after=0.5, expected_shortfall_after=0.01,
            correlated_factor_fraction_after=0.1)
        self.assertTrue(allowed["allowed"])
        book.positions["BTCUSDT"] = PositionRisk(
            "BTCUSDT", "LONG", 625, 0.008333333333333333,
            0, 100, 101)
        duplicate = book.permit_entry(
            symbol="BTCUSDT", notional=625, equity=5000,
            risk_fraction=0.008333333333333333,
            beta_after=0.5, expected_shortfall_after=0.01,
            correlated_factor_fraction_after=0.1)
        self.assertFalse(duplicate["allowed"])

    def test_winner_only_adds_maximum_three(self):
        book = RiskBook()
        book.positions["BTCUSDT"] = PositionRisk(
            "BTCUSDT", "LONG", 625, 0.008, 0, 100, 101, adds=2)
        self.assertTrue(book.permit_add(
            "BTCUSDT", aggregate_risk_after=0.024,
            edge_alive=True, regime_allowed=True))
        book.positions["BTCUSDT"].current_price = 99
        self.assertFalse(book.permit_add(
            "BTCUSDT", aggregate_risk_after=0.024,
            edge_alive=True, regime_allowed=True))

    def test_ttl_from_first_fill_and_midnight(self):
        ttl = PositionTTL(23)
        first_fill = 23 * 3_600_000
        after_midnight = first_fill + 2 * 3_600_000
        self.assertFalse(ttl.forced_flat(first_fill, after_midnight))
        self.assertTrue(ttl.forced_flat(
            first_fill, first_fill + 23 * 3_600_000))
        with self.assertRaises(Exception):
            PositionTTL(24)


if __name__ == "__main__":
    unittest.main()
