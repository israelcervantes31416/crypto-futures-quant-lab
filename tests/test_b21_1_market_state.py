from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from b21_1bot.config import (
    CONFIG_SHA256, ConfigError, assert_authenticated_url,
    assert_public_url, load_config, runtime_root)
from b21_1bot.market import (
    EventParser, IpBanned, Kline, MarketError, MarketState,
    PublicRest, PublicWebSocket, RateLimited)
from b21_1bot.state import Checkpoint, Journal, StateError
from b21_1bot.strategy import FrozenChampion


def kline(open_ms: int, close: float, *, symbol="BTCUSDT") -> Kline:
    return Kline(
        symbol=symbol, interval="15m", open_time_ms=open_ms,
        close_time_ms=open_ms + 899_999, open=close,
        high=close * 1.001, low=close * 0.999, close=close,
        volume=10, quote_volume=1000, taker_buy_base=5)


class ConfigTests(unittest.TestCase):
    def test_frozen_config_and_runtime_outside_repo(self):
        cfg = load_config()
        self.assertEqual(cfg["champion"]["id"], "R1-V02-RANKED-B13-ENSEMBLE")
        self.assertEqual(
            cfg["market"]["authenticated_rest"],
            "https://demo-fapi.binance.com")
        self.assertNotIn(
            Path(__file__).resolve().parents[1],
            runtime_root(create=False).resolve().parents)
        self.assertEqual(len(CONFIG_SHA256), 64)

    def test_public_rest_exact_allowlist(self):
        assert_public_url("https://fapi.binance.com/fapi/v1/time")
        with self.assertRaises(ConfigError):
            assert_public_url("https://api.binance.com/api/v3/account")

    def test_authenticated_mainnet_rejected(self):
        assert_authenticated_url(
            "https://demo-fapi.binance.com/fapi/v3/account")
        with self.assertRaises(ConfigError):
            assert_authenticated_url(
                "https://fapi.binance.com/fapi/v3/account")


class PublicMarketTests(unittest.TestCase):
    def test_required_streams_are_direct_and_have_no_legacy_source(self):
        ws = PublicWebSocket(["BTCUSDT", "ETHUSDT"])
        self.assertIn("btcusdt@kline_15m", ws.streams)
        self.assertIn("ethusdt@aggTrade", ws.streams)
        self.assertNotIn("journal", " ".join(ws.streams).casefold())

    def test_event_parser_and_duplicate_exact_once(self):
        parser = EventParser(["BTCUSDT"])
        message = {
            "e": "bookTicker", "E": 1000, "s": "BTCUSDT", "u": 4,
            "b": "99", "B": "2", "a": "101", "A": "3"}
        event = parser.parse(message, 1001)
        state = MarketState(["BTCUSDT"])
        self.assertTrue(state.apply(event))
        self.assertFalse(state.apply(event))
        self.assertEqual(state.duplicates, 1)

    def test_418_429_fail_closed(self):
        responses = iter([
            (429, {}, {"Retry-After": "2"}),
            (418, {}, {}),
        ])
        rest = PublicRest(
            ["BTCUSDT"], transport=lambda *_: next(responses),
            sleep=lambda _: None, minimum_interval=0)
        with self.assertRaises(RateLimited):
            rest.server_time()
        with self.assertRaises(IpBanned):
            rest.server_time()
        with self.assertRaises(IpBanned):
            rest.server_time()

    def test_backfill_closes_before_decision(self):
        row = [
            0, "1", "2", "0.5", "1.5", "10", 899999,
            "15", 2, "5", "7", "0"]
        rest = PublicRest(
            ["BTCUSDT"], transport=lambda *_: (200, [row], {}),
            minimum_interval=0)
        output = rest.causal_backfill(
            "BTCUSDT", "15m", 900000, bars=1)
        self.assertEqual(output[0].close_time_ms, 899999)
        with self.assertRaises(MarketError):
            rest.causal_backfill("ETHUSDT", "15m", 900000, bars=1)

    def test_stale_market_blocks(self):
        state = MarketState(["BTCUSDT"], stale_after_ms=100)
        self.assertFalse(state.fresh(1000))
        parser = EventParser(["BTCUSDT"])
        event = parser.parse({
            "e": "bookTicker", "E": 1000, "s": "BTCUSDT", "u": 1,
            "b": "99", "B": "2", "a": "101", "A": "3"}, 1000)
        state.apply(event)
        self.assertTrue(state.fresh(1050))
        self.assertFalse(state.fresh(1101))


class StateTests(unittest.TestCase):
    def test_journal_hash_chain_and_monotonic_sequence(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "journal.jsonl"
            journal = Journal(path)
            journal.append("SYSTEM", "one", 1, {"state": "BOOT"})
            journal.append("DECISION", "two", 2, {"flat": True})
            self.assertEqual(journal.verify()["sequence"], 2)
            recovered = Journal(path)
            self.assertEqual(recovered.sequence, 2)
            with self.assertRaises(StateError):
                recovered.append("SYSTEM", "one", 3, {})

    def test_tamper_and_incompatible_checkpoint_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            journal_path = root / "journal.jsonl"
            Journal(journal_path).append("SYSTEM", "one", 1, {})
            value = json.loads(journal_path.read_text())
            value["payload"]["tamper"] = True
            journal_path.write_text(json.dumps(value) + "\n")
            with self.assertRaises(StateError):
                Journal(journal_path)
            checkpoint = Checkpoint(root / "checkpoint.json")
            checkpoint.write({"cursor": 3})
            raw = json.loads(checkpoint.path.read_text())
            raw["system_id"] = "OTHER"
            checkpoint.path.write_text(json.dumps(raw))
            with self.assertRaises(StateError):
                checkpoint.load()

    def test_atomic_checkpoint_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            checkpoint = Checkpoint(Path(directory) / "checkpoint.json")
            checkpoint.write({"cursor": 7})
            self.assertEqual(checkpoint.load(), {"cursor": 7})
            self.assertFalse(checkpoint.path.with_suffix(".tmp").exists())


class StrategyTests(unittest.TestCase):
    def test_warmup_abstains_and_top3_is_stable(self):
        engine = FrozenChampion()
        decision = engine.evaluate(
            {"BTCUSDT": [kline(0, 100)]}, {}, 900000)
        self.assertTrue(decision.abstained)
        self.assertEqual(decision.abstention_reason, "WARMUP")
        self.assertLessEqual(len(decision.ranking), 3)

    def test_horizon_contract_is_frozen(self):
        cfg = load_config()
        self.assertEqual(cfg["horizon"]["target_central_hours"], 4)
        self.assertEqual(
            cfg["horizon"]["hard_cap_hours_from_first_fill"], 23)
        self.assertFalse(cfg["horizon"]["scalping"])
        self.assertFalse(cfg["horizon"]["multi_day"])


if __name__ == "__main__":
    unittest.main()
