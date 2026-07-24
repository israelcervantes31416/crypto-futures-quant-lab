"""Pruebas focales de la campaña Demo acelerada B13 (mock, sin red)."""
from __future__ import annotations

import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest import mock

from b13bot import demo72
from b13bot.demo72 import DemoCampaign, RestPacer, sizing_for, client_order_id
from b13bot.journal13 import HashChainJournal


class MockDemoRest:
    """Exchange Demo simulado: fills inmediatos, filtros reales, sin red."""

    def __init__(self, symbols, *, equity="10000", reject_symbols=(),
                 partial_first_for=()) -> None:
        self.symbols = list(symbols)
        self.equity = Decimal(equity)
        self.prices = {s: Decimal("100") for s in symbols}
        self.positions_map: dict[str, Decimal] = {}
        self.orders: dict[str, dict] = {}
        self.reject_symbols = set(reject_symbols)
        self.partial_first_for = set(partial_first_for)
        self._partial_served = set()
        self.calls = 0
        self.cancelled = []
        self.timestamp_provider = None

    def server_time(self):
        import time
        self.calls += 1
        return int(time.time() * 1000)

    def set_timestamp_provider(self, provider):
        self.timestamp_provider = provider

    def position_mode(self):
        return {"dualSidePosition": False}

    def account_state(self):
        return {"totalMarginBalance": str(self.equity)}

    def exchange_info(self):
        return {"symbols": [
            {"symbol": s, "filters": [
                {"filterType": "LOT_SIZE", "stepSize": "0.01", "minQty": "0.01"},
                {"filterType": "MIN_NOTIONAL", "notional": "20"}]}
            for s in self.symbols]}

    def positions(self, symbol=None):
        return [{"symbol": s, "positionAmt": str(a)}
                for s, a in self.positions_map.items() if a != 0]

    def open_orders(self, symbol=None):
        return []

    def mark_price(self, symbol):
        return {"symbol": symbol, "markPrice": str(self.prices[symbol])}

    def set_leverage_one(self, symbol, leverage=1):
        return {"leverage": 1}

    def set_isolated(self, symbol, margin_type="ISOLATED"):
        return {}

    def place_market_order(self, *, symbol, side, quantity, client_order_id,
                           reduce_only):
        from b8realtime.demo_rest import DemoRestError
        if symbol in self.reject_symbols:
            raise DemoRestError("mock rejection")
        qty = Decimal(quantity)
        signed = qty if side == "BUY" else -qty
        if reduce_only:
            current = self.positions_map.get(symbol, Decimal("0"))
            if current == 0 or (current > 0) == (signed > 0):
                raise DemoRestError("reduceOnly violation")
        self.positions_map[symbol] = self.positions_map.get(
            symbol, Decimal("0")) + signed
        order = {"symbol": symbol, "clientOrderId": client_order_id,
                 "status": "FILLED", "executedQty": quantity,
                 "avgPrice": str(self.prices[symbol]),
                 "reduceOnly": reduce_only, "side": side}
        self.orders[client_order_id] = order
        return dict(order)

    def query_order(self, symbol, client_order_id):
        order = self.orders[client_order_id]
        if (client_order_id in self.partial_first_for
                and client_order_id not in self._partial_served):
            self._partial_served.add(client_order_id)
            return {**order, "status": "PARTIALLY_FILLED",
                    "executedQty": "0.005"}
        return dict(order)

    def cancel_order(self, symbol, client_order_id):
        self.cancelled.append(client_order_id)
        return {}

    def cancel_all(self, symbol):
        return {}


def make_campaign(tmp, rest, marker_path):
    shadow_dir = Path(tmp) / "shadow"
    shadow_dir.mkdir(exist_ok=True)
    with mock.patch.object(demo72, "MARKER_PATH", marker_path):
        campaign = DemoCampaign(run_dir=Path(tmp) / "demo", shadow_dir=shadow_dir,
                                rest=rest,
                                pacer=RestPacer(rate=1e6, burst=1e6,
                                                sleep=lambda s: None),
                                log=lambda *a, **k: None)
        campaign.open_marker_exact_once()
        campaign.preflight()
    # los símbolos mock no están en el universo real: filtros manuales
    campaign.filters = {s: {"LOT_SIZE": {"stepSize": "0.01", "minQty": "0.01"},
                            "MIN_NOTIONAL": {"notional": "20"}}
                        for s in rest.symbols}
    campaign.config["execution"]["min_seconds_between_new_orders"] = 0
    return campaign


class TestSizing(unittest.TestCase):
    def test_min_notional_plus_buffer(self):
        filters = {"LOT_SIZE": {"stepSize": "0.01", "minQty": "0.01"},
                   "MIN_NOTIONAL": {"notional": "20"}}
        out = sizing_for("X", Decimal("100"), filters,
                         per_position_cap=Decimal("50"))
        self.assertTrue(out["eligible"])
        notional = Decimal(out["notional"])
        self.assertGreaterEqual(notional, Decimal("20"))
        self.assertLessEqual(notional, Decimal("21"))

    def test_ineligible_when_min_notional_exceeds_cap(self):
        filters = {"LOT_SIZE": {"stepSize": "0.001", "minQty": "0.001"},
                   "MIN_NOTIONAL": {"notional": "80"}}
        out = sizing_for("X", Decimal("100"), filters,
                         per_position_cap=Decimal("50"))
        self.assertFalse(out["eligible"])
        self.assertEqual(out["reason"], "MIN_NOTIONAL_EXCEEDS_CAP")

    def test_client_order_id_deterministic(self):
        a = client_order_id("run", "BTCUSDT", "open", 1)
        b = client_order_id("run", "BTCUSDT", "open", 1)
        self.assertEqual(a, b)
        self.assertTrue(a.startswith("b13d-op-"))
        self.assertLessEqual(len(a), 36)


class TestCampaign(unittest.TestCase):
    def _decision(self, targets):
        return {"slot_ms": 1_785_000_000_000, "targets": targets,
                "on_hour": True, "hour_utc_close": 16, "diagnostics": {}}

    def test_open_close_round_trip_reduce_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            rest = MockDemoRest(["BTCUSDT", "ETHUSDT", "XRPUSDT"])
            marker = Path(tmp) / "marker.jsonl"
            campaign = make_campaign(tmp, rest, marker)
            campaign.apply_decision(self._decision({"BTCUSDT": -0.0625}))
            self.assertIn("BTCUSDT", campaign.state["positions"])
            self.assertEqual(campaign.state["opens"], 1)
            campaign.apply_decision(self._decision({}))
            self.assertEqual(campaign.state["positions"], {})
            self.assertEqual(campaign.state["closes"], 1)
            self.assertEqual(len(campaign.state["round_trips"]), 1)
            rt = campaign.state["round_trips"][0]
            self.assertEqual(rt["side"], -1)
            self.assertEqual(rest.positions_map.get("BTCUSDT"), Decimal("0"))

    def test_max_three_simultaneous_positions(self):
        with tempfile.TemporaryDirectory() as tmp:
            rest = MockDemoRest(["AUSDT", "BUSDT", "CUSDT", "DUSDT"])
            marker = Path(tmp) / "marker.jsonl"
            campaign = make_campaign(tmp, rest, marker)
            campaign.filters = {s: {"LOT_SIZE": {"stepSize": "0.01",
                                                 "minQty": "0.01"},
                                    "MIN_NOTIONAL": {"notional": "20"}}
                                for s in rest.symbols}
            campaign.state["last_new_order_monotonic"] = 0.0
            campaign.config["execution"]["min_seconds_between_new_orders"] = 0
            campaign.apply_decision(self._decision(
                {"AUSDT": 0.0625, "BUSDT": -0.0625, "CUSDT": 0.125,
                 "DUSDT": -0.125}))
            self.assertEqual(len(campaign.state["positions"]), 3)
            # prioridad por |peso|: CUSDT y DUSDT primero
            self.assertIn("CUSDT", campaign.state["positions"])
            self.assertIn("DUSDT", campaign.state["positions"])

    def test_order_limits_enforced(self):
        with tempfile.TemporaryDirectory() as tmp:
            rest = MockDemoRest(["AUSDT"])
            marker = Path(tmp) / "marker.jsonl"
            campaign = make_campaign(tmp, rest, marker)
            campaign.config["execution"]["min_seconds_between_new_orders"] = 0
            campaign.state["transmissions"] = 40
            campaign.apply_decision(self._decision({"AUSDT": 0.0625}))
            self.assertEqual(campaign.state["positions"], {})
            self.assertEqual(campaign.state["opens"], 0)

    def test_rejection_counted_not_fatal(self):
        with tempfile.TemporaryDirectory() as tmp:
            rest = MockDemoRest(["AUSDT"], reject_symbols={"AUSDT"})
            marker = Path(tmp) / "marker.jsonl"
            campaign = make_campaign(tmp, rest, marker)
            campaign.config["execution"]["min_seconds_between_new_orders"] = 0
            campaign.apply_decision(self._decision({"AUSDT": 0.0625}))
            self.assertEqual(campaign.state["rejections"], 1)
            self.assertEqual(campaign.state["positions"], {})
            self.assertFalse(campaign.kill.active)

    def test_partial_fill_then_filled(self):
        with tempfile.TemporaryDirectory() as tmp:
            rest = MockDemoRest(["AUSDT"])
            marker = Path(tmp) / "marker.jsonl"
            campaign = make_campaign(tmp, rest, marker)
            campaign.config["execution"]["min_seconds_between_new_orders"] = 0
            oid = client_order_id("x", "AUSDT", "open", 1)
            rest.partial_first_for = {  # el primer query devuelve parcial
                client_order_id(campaign.state["run_id"], "AUSDT", "open", 1)}
            with mock.patch("time.sleep"):
                campaign.apply_decision(self._decision({"AUSDT": 0.0625}))
            self.assertIn("AUSDT", campaign.state["positions"])
            records = [r["kind"] for r in campaign.journal.iter_records()]
            self.assertIn("ORDER_PARTIAL_FILL", records)

    def test_daily_loss_breach_flattens_and_kills(self):
        with tempfile.TemporaryDirectory() as tmp:
            rest = MockDemoRest(["AUSDT"], equity="10000")
            marker = Path(tmp) / "marker.jsonl"
            campaign = make_campaign(tmp, rest, marker)
            campaign.config["execution"]["min_seconds_between_new_orders"] = 0
            campaign.apply_decision(self._decision({"AUSDT": 0.0625}))
            self.assertIn("AUSDT", campaign.state["positions"])
            # pérdida diaria: cap = min(0.5% de 10000, 25) = 25 USDT
            campaign._check_risk(Decimal("9970"))
            self.assertTrue(campaign.kill.active)
            self.assertTrue(campaign.state["halted_final"])
            self.assertEqual(campaign.state["positions"], {})
            self.assertEqual(campaign.state["risk_violations"], 1)

    def test_exact_once_marker_blocks_second_campaign(self):
        with tempfile.TemporaryDirectory() as tmp:
            rest = MockDemoRest(["AUSDT"])
            marker = Path(tmp) / "marker.jsonl"
            campaign = make_campaign(tmp, rest, marker)
            with mock.patch.object(demo72, "MARKER_PATH", marker):
                campaign.seal_marker("B13_ACCELERATED_FAIL", "0" * 64)
                second = DemoCampaign(run_dir=Path(tmp) / "demo2",
                                      shadow_dir=Path(tmp) / "shadow",
                                      rest=rest, log=lambda *a, **k: None)
                with self.assertRaises(demo72.Demo72Error):
                    second.open_marker_exact_once()

    def test_resume_reconciliation_mismatch_flattens(self):
        with tempfile.TemporaryDirectory() as tmp:
            rest = MockDemoRest(["AUSDT"])
            marker = Path(tmp) / "marker.jsonl"
            campaign = make_campaign(tmp, rest, marker)
            campaign.config["execution"]["min_seconds_between_new_orders"] = 0
            campaign.apply_decision(self._decision({"AUSDT": 0.0625}))
            campaign._write_checkpoint()
            # posición fantasma en el exchange que lo local no conoce
            rest.positions_map["ZUSDT"] = Decimal("1")
            rest.symbols.append("ZUSDT")
            with mock.patch.object(demo72, "MARKER_PATH", marker):
                fresh = DemoCampaign(run_dir=Path(tmp) / "demo",
                                     shadow_dir=Path(tmp) / "shadow",
                                     rest=rest,
                                     pacer=RestPacer(rate=1e6, burst=1e6,
                                                     sleep=lambda s: None),
                                     log=lambda *a, **k: None)
                resumed = fresh.try_resume()
            self.assertTrue(resumed)
            records = [r["kind"] for r in fresh.journal.iter_records()]
            self.assertIn("RECONCILIATION_MISMATCH", records)

    def test_stale_decisions_never_trade(self):
        with tempfile.TemporaryDirectory() as tmp:
            rest = MockDemoRest(["AUSDT"])
            marker = Path(tmp) / "marker.jsonl"
            campaign = make_campaign(tmp, rest, marker)
            stale = {"slot_ms": 1_000_000_000_000, "targets": {"AUSDT": 0.0625},
                     "on_hour": True, "hour_utc_close": 16, "diagnostics": {}}
            campaign.apply_decision(stale)
            self.assertEqual(campaign.state["positions"], {})
            self.assertEqual(campaign.state["transmissions"], 0)
            kinds = [r["kind"] for r in campaign.journal.iter_records()]
            self.assertIn("DECISION_SKIPPED_STALE", kinds)

    def test_no_orders_after_final_halt(self):
        with tempfile.TemporaryDirectory() as tmp:
            rest = MockDemoRest(["AUSDT"])
            marker = Path(tmp) / "marker.jsonl"
            campaign = make_campaign(tmp, rest, marker)
            campaign.state["halted_final"] = True
            campaign.apply_decision(self._decision({"AUSDT": 0.0625}))
            self.assertEqual(campaign.state["positions"], {})
            self.assertEqual(campaign.state["opens"], 0)


class TestPacer(unittest.TestCase):
    def test_pacer_enforces_average_rate(self):
        sleeps = []
        clock = {"t": 0.0}

        def monotonic():
            return clock["t"]

        def sleep(s):
            sleeps.append(s)
            clock["t"] += s

        pacer = RestPacer(rate=1.0, burst=5, sleep=sleep, monotonic=monotonic)
        for _ in range(10):
            pacer.acquire()
        # 5 de burst gratis; las 5 siguientes deben esperar ~1 s cada una
        self.assertGreaterEqual(sum(sleeps), 4.5)


if __name__ == "__main__":
    unittest.main()
