from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from b13bot import aggressive_demo
from b13bot.aggressive_demo import (
    B13AEconomicCampaign, b13a_client_order_id, load_freeze)
from tests.test_b13_demo72 import MockDemoRest


class B13AMockRest(MockDemoRest):
    base_url = "https://demo-fapi.binance.com"

    def __init__(self, symbols):
        super().__init__(symbols)
        self.position_queries = []
        self.order_queries = []

    def exchange_info(self):
        return {
            "rateLimits": [
                {"rateLimitType": "REQUEST_WEIGHT", "interval": "MINUTE",
                 "limit": 2400},
                {"rateLimitType": "ORDERS", "interval": "MINUTE",
                 "limit": 1200},
            ],
            "symbols": [
                {"symbol": symbol, "status": "TRADING", "filters": [
                    {"filterType": "LOT_SIZE", "stepSize": "0.001",
                     "minQty": "0.001"},
                    {"filterType": "MARKET_LOT_SIZE", "stepSize": "0.001",
                     "minQty": "0.001"},
                    {"filterType": "MIN_NOTIONAL", "notional": "5"},
                ]} for symbol in self.symbols
            ],
        }

    def positions(self, symbol=None):
        self.position_queries.append(symbol)
        return super().positions(symbol)

    def open_orders(self, symbol=None):
        self.order_queries.append(symbol)
        return []

    def set_b13a_leverage(self, symbol, leverage):
        return {"symbol": symbol, "leverage": leverage}


def make_campaign(tmp: str, rest=None) -> B13AEconomicCampaign:
    shadow = Path(tmp) / "shadow"
    shadow.mkdir()
    return B13AEconomicCampaign(
        run_dir=Path(tmp) / "campaign", shadow_dir=shadow,
        rest=rest, log=lambda *args, **kwargs: None)


class TestB13AFreeze(unittest.TestCase):
    def test_exact_selected_variant_and_safety(self):
        freeze, digest = load_freeze()
        self.assertEqual(freeze["selected_variant_id"], "B_LOWER_THRESHOLD")
        self.assertEqual(
            freeze["strategy"]["legs"][0]["params"]["z_entry"], 1.1)
        self.assertEqual(len(digest), 64)
        self.assertTrue(freeze["market"]["mainnet_orders_blocked"])
        self.assertEqual(freeze["sizing"]["max_leverage"], 5)

    def test_client_order_id_is_scoped_and_deterministic(self):
        first = b13a_client_order_id("run", "BTCUSDT", "open", 1)
        second = b13a_client_order_id("run", "BTCUSDT", "open", 1)
        self.assertEqual(first, second)
        self.assertTrue(first.startswith("b13a-o-"))
        self.assertLessEqual(len(first), 36)


class TestB13ACampaign(unittest.TestCase):
    def test_preflight_queries_only_noncolliding_symbols(self):
        with tempfile.TemporaryDirectory() as tmp:
            symbols = load_freeze()[0]["universe"]["initial_active"]
            rest = B13AMockRest(symbols)
            campaign = make_campaign(tmp, rest)
            report = campaign.preflight()
            self.assertEqual(report["status"], "PASS")
            self.assertNotIn("DOGEUSDT", rest.position_queries)
            self.assertNotIn("XRPUSDT", rest.position_queries)
            self.assertEqual(set(rest.position_queries), set(symbols))
            self.assertTrue(report["mainnet_blocked"])

    def test_lower_threshold_delta_carries_until_forced_flat(self):
        with tempfile.TemporaryDirectory() as tmp:
            campaign = make_campaign(tmp)
            campaign.state["eligible_symbols"] = ["ETHUSDT"]
            first = campaign.transform_decision({
                "slot_ms": 1_785_564_000_000,
                "on_hour": True,
                "hour_utc_close": 16,
                "targets": {},
                "diagnostics": {
                    "ETHUSDT": {"z_daymom": 1.15, "vol_compressed": False}},
            })
            self.assertEqual(first["targets"], {"ETHUSDT": 0.0625})
            carried = campaign.transform_decision({
                "slot_ms": 1_785_564_900_000,
                "on_hour": False, "hour_utc_close": 16,
                "targets": {}, "diagnostics": {},
            })
            self.assertEqual(carried["targets"], {"ETHUSDT": 0.0625})

    def test_baseline_signal_is_not_double_counted(self):
        with tempfile.TemporaryDirectory() as tmp:
            campaign = make_campaign(tmp)
            campaign.state["eligible_symbols"] = ["SOLUSDT"]
            out = campaign.transform_decision({
                "slot_ms": 1_785_564_000_000,
                "on_hour": True, "hour_utc_close": 16,
                "targets": {"SOLUSDT": -0.0625},
                "diagnostics": {
                    "SOLUSDT": {"z_daymom": -1.2758,
                                "vol_compressed": False}},
            })
            self.assertEqual(out["targets"], {"SOLUSDT": -0.0625})

    def test_leverage_ladder_requires_reconciled_round_trips(self):
        with tempfile.TemporaryDirectory() as tmp:
            campaign = make_campaign(tmp)
            self.assertEqual(campaign._leverage()[0], 2)
            campaign.state["round_trips"] = [{}] * 5
            self.assertEqual(campaign._leverage()[0], 3)
            campaign.state["round_trips"] = [{}] * 15
            self.assertEqual(campaign._leverage()[0], 5)

    def test_marker_binds_freeze_and_commit_exact_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp) / "marker.jsonl"
            campaign = make_campaign(tmp)
            campaign.state["preflight"] = {"status": "PASS"}
            with (mock.patch.object(aggressive_demo, "MARKER_PATH", marker),
                  mock.patch.object(aggressive_demo, "_git_commit",
                                    return_value="a" * 40)):
                first = campaign.open_marker_exact_once()
                second = campaign.open_marker_exact_once()
            self.assertEqual(first, second)
            self.assertEqual(first["config_sha256"], campaign.freeze_sha)
            self.assertEqual(first["git_commit"], "a" * 40)

    def test_resume_syncs_server_clock_before_signed_reconciliation(self):
        with tempfile.TemporaryDirectory() as tmp:
            symbols = load_freeze()[0]["universe"]["initial_active"]
            rest = B13AMockRest(symbols)
            campaign = make_campaign(tmp, rest)
            campaign.state["run_id"] = "b13a-economic-test"
            campaign._write_checkpoint()
            rest.timestamp_provider = None
            calls_before = rest.calls

            fresh = B13AEconomicCampaign(
                run_dir=Path(tmp) / "campaign",
                shadow_dir=Path(tmp) / "shadow",
                rest=rest, log=lambda *args, **kwargs: None)
            self.assertTrue(fresh.try_resume())

            self.assertGreater(rest.calls, calls_before)
            self.assertIsNotNone(rest.timestamp_provider)


if __name__ == "__main__":
    unittest.main()
