"""Focal tests for the B27.1 collector repair and the order-flow pilot.

The bug these tests exist for: the collector subscribed to `aggTrade` and the
existing suite asserted only that the subscription URL mentioned it.  A stream can
be subscribed and never persisted, so every assertion here is about the durable
record, not about intent.
"""

from __future__ import annotations

import gzip
import json
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

from b26engine import collector as collector_module
from b26engine.collector import ALLOWED_REST_PATHS, MicrostructureCollector, public_get
from b27flow import pilot
from b27flow.contracts import build_contracts
from b27flow.reader import SegmentReader

BOUNDARY_MS = int(datetime(2026, 8, 3, 12, 0, tzinfo=timezone.utc).timestamp() * 1000)


def agg_trade(aggregate_id: int, trade_ms: int, *, price: str = "63000.0", quantity: str = "0.5", maker_buyer: bool = False) -> dict:
    return {
        "a": aggregate_id,
        "p": price,
        "q": quantity,
        "f": aggregate_id * 2,
        "l": aggregate_id * 2 + 1,
        "T": trade_ms,
        "m": maker_buyer,
    }


class StubbedGet:
    """Replaces the module-level public GET; records the paths requested."""

    def __init__(self, responses: dict[str, object]) -> None:
        self.responses = responses
        self.calls: list[tuple[str, dict | None]] = []

    def __call__(self, path: str, params: dict | None = None) -> object:
        self.calls.append((path, params))
        if path not in ALLOWED_REST_PATHS:
            raise AssertionError(f"non-allowlisted path requested: {path}")
        return self.responses[path]


class CollectorPersistenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self._original_get = collector_module.public_get
        self._collectors: list[MicrostructureCollector] = []

    def tearDown(self) -> None:
        collector_module.public_get = self._original_get
        for collector in self._collectors:
            try:
                collector.writer.close()
            except Exception:  # noqa: BLE001 - cleanup must not mask a failure
                pass

    def collector_for(self, root: Path) -> MicrostructureCollector:
        collector = MicrostructureCollector(root=root, symbols=("btcusdt",))
        self._collectors.append(collector)
        return collector

    def durable_rows(self, root: Path) -> list[dict]:
        rows: list[dict] = []
        for path in sorted((root / "segments").glob("*.jsonl.gz")):
            with gzip.open(path, "rt", encoding="utf-8") as handle:
                for line in handle:
                    line = line.strip()
                    if line:
                        rows.append(json.loads(line))
        return rows

    def test_aggregate_trades_reach_the_durable_record(self) -> None:
        """The regression the old suite could not catch."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            now_ms = int(time.time() * 1000)
            stub = StubbedGet(
                {
                    "/fapi/v1/aggTrades": [
                        agg_trade(100, now_ms - 2_000, maker_buyer=False),
                        agg_trade(101, now_ms - 1_000, maker_buyer=True),
                    ]
                }
            )
            collector_module.public_get = stub
            collector = self.collector_for(root)
            recorded = collector._poll_agg_trades("btcusdt")
            collector.writer.close()

            self.assertEqual(recorded, 2)
            rows = self.durable_rows(root)
            self.assertEqual(len(rows), 2)
            for row in rows:
                self.assertEqual(row["schema"], "b26-shadow-event-v1")
                self.assertEqual(row["payload"]["e"], "aggTrade")
                self.assertEqual(row["symbol"], "BTCUSDT")
                self.assertEqual(row["source"], "PUBLIC_REST_GET")
                self.assertIsNotNone(row["exchange_time_ms"])
                self.assertIsNotNone(row["receive_time_ns"])
                self.assertGreater(row["receive_time_ns"], row["exchange_time_ms"] * 1_000_000)
            self.assertEqual(collector.agg_trade_last["BTCUSDT"], 101)
            self.assertEqual(collector.counters["agg_trades"], 2)

    def test_repeated_page_is_deduplicated_not_double_counted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            page = [agg_trade(200, BOUNDARY_MS - 3_000)]
            collector_module.public_get = StubbedGet({"/fapi/v1/aggTrades": page})
            collector = self.collector_for(root)
            collector._poll_agg_trades("btcusdt")
            collector.agg_trade_last.clear()  # force the same page to be offered again
            collector._poll_agg_trades("btcusdt")
            collector.writer.close()
            self.assertEqual(len(self.durable_rows(root)), 1)
            self.assertEqual(collector.counters["duplicates"], 1)

    def test_identifier_gap_is_recorded_not_smoothed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            collector_module.public_get = StubbedGet(
                {"/fapi/v1/aggTrades": [agg_trade(300, BOUNDARY_MS - 5_000)]}
            )
            collector = self.collector_for(root)
            collector._poll_agg_trades("btcusdt")
            collector_module.public_get = StubbedGet(
                {"/fapi/v1/aggTrades": [agg_trade(400, BOUNDARY_MS - 4_000)]}
            )
            collector._poll_agg_trades("btcusdt")
            collector.writer.close()
            gaps = [
                json.loads(line)
                for line in (root / "gaps.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            self.assertEqual(len(gaps), 1)
            self.assertEqual(gaps[0]["type"], "AGG_TRADE_ID_GAP")
            self.assertEqual(gaps[0]["missing"], 99)
            self.assertEqual(collector.counters["agg_trade_gaps"], 1)

    def test_clock_drift_is_measured_and_durable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            collector_module.public_get = StubbedGet(
                {"/fapi/v1/time": {"serverTime": BOUNDARY_MS}}
            )
            collector = self.collector_for(root)
            collector._record_clock_drift()
            samples = [
                json.loads(line)
                for line in (root / "clock.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            self.assertEqual(len(samples), 1)
            self.assertEqual(samples[0]["type"], "CLOCK_DRIFT_SAMPLE")
            self.assertIn("local_minus_server_ms", samples[0])
            self.assertEqual(collector.counters["clock_samples"], 1)

    def test_rest_surface_stays_public_and_order_free(self) -> None:
        for path in ALLOWED_REST_PATHS:
            self.assertTrue(path.startswith("/fapi/v1/"))
            self.assertNotIn("order", path.lower())
            self.assertNotIn("margin", path.lower())
            self.assertNotIn("leverage", path.lower())
        with self.assertRaises(Exception):
            public_get("/fapi/v1/positionRisk")

    def test_quality_report_exposes_trade_progress(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            collector = self.collector_for(Path(directory))
            report = collector.report()
            self.assertIn("agg_trade_last_id", report)
            self.assertIn("agg_trades", report["counters"])
            self.assertFalse(report["credentials_used"])
            self.assertFalse(report["order_transmission"])


class ReaderIntegrationTests(unittest.TestCase):
    def test_rest_sourced_trades_are_read_as_trades(self) -> None:
        contracts = build_contracts()
        reader = SegmentReader(contracts, enforce_seal=False)
        row = {
            "schema": "b26-shadow-event-v1",
            "event_id": "x",
            "source": "PUBLIC_REST_GET",
            "stream": "btcusdt@aggTradeRest",
            "symbol": "BTCUSDT",
            "exchange_time_ms": BOUNDARY_MS - 1_000,
            "receive_time_ns": (BOUNDARY_MS - 900) * 1_000_000,
            "sequence": {"first": None, "final": None, "previous": None},
            "payload": {"e": "aggTrade", "s": "BTCUSDT", "p": "63000.0", "q": "0.5", "m": False},
        }
        event = reader.read_row(row)
        self.assertIsNotNone(event)
        assert event is not None
        self.assertEqual(event.kind, "trade")
        self.assertEqual(event.symbol, "BTCUSDT")


def make_event(
    symbol: str = "BTCUSDT",
    *,
    boundary_ms: int = BOUNDARY_MS,
    buy: float = 300.0,
    sell: float = 100.0,
    forward_return: float = 0.001,
    spread: float = 0.0001,
    volatility: float = 0.0005,
) -> pilot.PilotEvent:
    book = pilot.BookState(
        exchange_time_ms=boundary_ms,
        mid=63_000.0,
        relative_spread=spread,
        bid_notional=5_000_000.0,
        ask_notional=4_000_000.0,
        volatility=volatility,
    )
    flow = pilot.FlowBucket(start_ms=boundary_ms - 300_000, buy=buy, sell=sell)
    return pilot.PilotEvent(
        symbol=symbol,
        boundary_ms=boundary_ms,
        flow=flow,
        book=book,
        entry_mid=book.mid,
        entry_spread=spread,
        exit_mid=book.mid * (1.0 + forward_return),
        forward_return=forward_return,
    )


class PilotTests(unittest.TestCase):
    def setUp(self) -> None:
        self.contracts = build_contracts()

    def test_variant_scores_are_deterministic_and_signed(self) -> None:
        event = make_event()
        for variant, _ in pilot.VARIANTS:
            first = pilot.score(event, variant)
            second = pilot.score(event, variant)
            self.assertEqual(first, second)
            self.assertIsNotNone(first)
            assert first is not None
            self.assertGreater(first, 0.0)
        selling = make_event(buy=100.0, sell=300.0)
        for variant, _ in pilot.VARIANTS:
            value = pilot.score(selling, variant)
            assert value is not None
            self.assertLess(value, 0.0)

    def test_observation_window_ends_at_the_boundary(self) -> None:
        contracts = self.contracts
        boundaries = [BOUNDARY_MS]
        book = make_event().book
        exit_ms = BOUNDARY_MS + contracts.decision.primary_horizon_seconds * 1000
        causal = {BOUNDARY_MS - 300_000: pilot.FlowBucket(BOUNDARY_MS - 300_000, 300.0, 100.0)}
        future = {BOUNDARY_MS: pilot.FlowBucket(BOUNDARY_MS, 300.0, 100.0)}
        states = {BOUNDARY_MS: book}
        exits = {exit_ms: (exit_ms, 63_100.0)}
        built = pilot.build_events("BTCUSDT", boundaries, causal, states, exits, contracts)
        self.assertEqual(len(built), 1)
        self.assertLess(built[0].flow.end_ms, built[0].boundary_ms + 1)
        leaky = pilot.build_events("BTCUSDT", boundaries, future, states, exits, contracts)
        self.assertEqual(leaky, [])

    def test_no_overnight_boundary_is_dropped(self) -> None:
        late = int(datetime(2026, 8, 3, 21, 0, tzinfo=timezone.utc).timestamp() * 1000)
        exit_ms = late + self.contracts.decision.primary_horizon_seconds * 1000
        built = pilot.build_events(
            "BTCUSDT",
            [late],
            {late - 300_000: pilot.FlowBucket(late - 300_000, 300.0, 100.0)},
            {late: make_event().book},
            {exit_ms: (exit_ms, 63_100.0)},
            self.contracts,
        )
        self.assertEqual(built, [])

    def test_costs_are_charged_on_both_legs(self) -> None:
        ledger = pilot.Ledger(self.contracts)
        ledger.add(make_event(forward_return=0.0), "LONG", 1.0)
        row = ledger.rows[0]
        contract = self.contracts.decision
        expected_fees = 2.0 * contract.notional_usdt * contract.taker_fee_per_side
        self.assertAlmostEqual(row["fees_usdt"], expected_fees, places=9)
        self.assertGreater(row["cost_usdt"], expected_fees)
        self.assertAlmostEqual(row["net_usdt"], row["gross_usdt"] - row["cost_usdt"], places=9)
        self.assertLess(row["net_usdt"], 0.0)

    def test_short_leg_profits_when_price_falls(self) -> None:
        ledger = pilot.Ledger(self.contracts)
        ledger.add(make_event(buy=100.0, sell=300.0, forward_return=-0.01), "SHORT", -1.0)
        self.assertGreater(ledger.rows[0]["gross_usdt"], 0.0)

    def test_promotion_requires_more_than_one_symbol_and_day(self) -> None:
        metrics = {
            "trades": 40,
            "net_usdt": 10.0,
            "profit_factor": 1.2,
            "net_without_best_symbol": -1.0,
            "net_without_best_day": 5.0,
        }
        verdict = pilot.promotion_check(metrics)
        self.assertFalse(verdict["eligible"])
        self.assertFalse(verdict["checks"]["not_one_symbol"])

    def test_evaluation_is_reproducible(self) -> None:
        events = [
            make_event(
                boundary_ms=BOUNDARY_MS + index * 900_000,
                buy=200.0 + index * 13.0,
                sell=150.0 + (index % 5) * 11.0,
                forward_return=((-1) ** index) * 0.0008,
            )
            for index in range(24)
        ]
        first = pilot.evaluate(events, self.contracts)
        second = pilot.evaluate(events, self.contracts)
        self.assertEqual(json.dumps(first, sort_keys=True, default=float), json.dumps(second, sort_keys=True, default=float))


if __name__ == "__main__":
    unittest.main()
