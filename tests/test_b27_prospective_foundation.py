"""Focal tests for the B27 prospective quarter-hour order-flow foundation.

Fixtures are synthetic rows in the exact schema the B26 public collector writes.
Nothing here touches the network, the collector root, or the sealed prospective
confirmation interval.
"""

from __future__ import annotations

import dataclasses
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from b27flow import contracts as contracts_module
from b27flow import coverage, decision, features, reader, shadow

ROOT = Path(__file__).resolve().parents[1]
BOUNDARY = datetime(2026, 8, 3, 12, 0, 0, tzinfo=timezone.utc)


def row(
    kind: str,
    symbol: str,
    exchange_time_ms: int,
    payload: dict,
    *,
    receive_time_ns: int | None = None,
    sequence: dict | None = None,
    source: str = "PUBLIC_WEBSOCKET",
) -> dict:
    return {
        "schema": contracts_module.COLLECTOR_ROW_SCHEMA,
        "event_id": f"{kind}-{symbol}-{exchange_time_ms}",
        "source": source,
        "stream": f"{symbol.lower()}@{kind}",
        "symbol": symbol,
        "exchange_time_ms": exchange_time_ms,
        "receive_time_ns": receive_time_ns
        if receive_time_ns is not None
        else (exchange_time_ms + 200) * 1_000_000,
        "latency_ms": 200.0,
        "sequence": sequence or {"first": None, "final": None, "previous": None},
        "payload": {"e": kind, "s": symbol, "E": exchange_time_ms, **payload},
    }


def book_row(symbol: str, exchange_time_ms: int, bid: float, ask: float) -> dict:
    return row(
        "bookTicker",
        symbol,
        exchange_time_ms,
        {"b": f"{bid}", "a": f"{ask}", "B": "10", "A": "10", "T": exchange_time_ms},
    )


def depth_row(
    symbol: str,
    exchange_time_ms: int,
    bid_notional: float,
    ask_notional: float,
    *,
    first: int = 10,
    final: int = 12,
    previous: int | None = 9,
) -> dict:
    return row(
        "depthUpdate",
        symbol,
        exchange_time_ms,
        {
            "b": [["100.0", f"{bid_notional / 100.0}"]],
            "a": [["100.0", f"{ask_notional / 100.0}"]],
            "U": first,
            "u": final,
            "pu": previous,
        },
        sequence={"first": first, "final": final, "previous": previous},
    )


def trade_row(
    symbol: str, exchange_time_ms: int, price: float, quantity: float, maker_buyer: bool
) -> dict:
    return row(
        "aggTrade",
        symbol,
        exchange_time_ms,
        {"p": f"{price}", "q": f"{quantity}", "m": maker_buyer, "T": exchange_time_ms, "a": exchange_time_ms},
    )


def build_window_rows(
    symbol: str = "BTCUSDT",
    boundary: datetime = BOUNDARY,
    *,
    buy_notional: float = 400_000.0,
    sell_notional: float = 100_000.0,
    include_trades: bool = True,
    book_gap_seconds: int = 0,
) -> list[dict]:
    """A complete, eligible observation window: books, depth and signed trades."""
    boundary_ms = int(boundary.timestamp() * 1000)
    rows: list[dict] = []
    # 31 minutes of one-minute book updates so the volatility state is defined.
    for index in range(31, 0, -1):
        timestamp = boundary_ms - index * 60_000
        price = 100.0 + (index % 3) * 0.01
        rows.append(book_row(symbol, timestamp, price - 0.005, price + 0.005))
    rows.append(book_row(symbol, boundary_ms - book_gap_seconds * 1000, 99.995, 100.005))
    rows.append(depth_row(symbol, boundary_ms - 500, 600_000.0, 400_000.0))
    if include_trades:
        for second in range(300):
            timestamp = boundary_ms - (300 - second) * 1000
            rows.append(
                trade_row(symbol, timestamp, 100.0, buy_notional / 300.0 / 100.0, False)
            )
            rows.append(
                trade_row(symbol, timestamp, 100.0, sell_notional / 300.0 / 100.0, True)
            )
    rows.append(
        row(
            "openInterest",
            symbol,
            boundary_ms - 60_000,
            {"openInterest": "1100.0", "symbol": symbol, "time": boundary_ms - 60_000},
            source="PUBLIC_REST_GET",
        )
    )
    rows.append(
        row(
            "openInterest",
            symbol,
            boundary_ms - 960_000,
            {"openInterest": "1000.0", "symbol": symbol, "time": boundary_ms - 960_000},
            source="PUBLIC_REST_GET",
        )
    )
    rows.append(
        row(
            "premiumIndexRest",
            symbol,
            boundary_ms - 30_000,
            {
                "lastFundingRate": "0.0001",
                "nextFundingTime": boundary_ms + 3_600_000,
                "symbol": symbol,
            },
            source="PUBLIC_REST_GET",
        )
    )
    return rows


class ContractTests(unittest.TestCase):
    def test_preregistration_is_pinned_and_consistent(self) -> None:
        freeze = contracts_module.load_preregistration()
        self.assertEqual(freeze["_sha256"], contracts_module.PREREGISTRATION_SHA256)
        built = contracts_module.build_contracts(freeze)
        self.assertEqual(contracts_module.verify_against_freeze(built), [])
        self.assertEqual(built.decision.primary_horizon_seconds, 14_400)
        self.assertEqual(built.decision.warmup_minimum_events, 500)
        self.assertEqual(built.decision.primary_variant_id, "B27-V2")
        decision.verify_weights()

    def test_quarter_hour_alignment(self) -> None:
        start = datetime(2026, 8, 3, 11, 47, 13, tzinfo=timezone.utc)
        end = datetime(2026, 8, 3, 12, 30, 0, tzinfo=timezone.utc)
        boundaries = contracts_module.quarter_hour_boundaries(start, end)
        self.assertEqual(
            [item.isoformat() for item in boundaries],
            [
                "2026-08-03T12:00:00+00:00",
                "2026-08-03T12:15:00+00:00",
                "2026-08-03T12:30:00+00:00",
            ],
        )
        for item in boundaries:
            self.assertIn(item.minute, (0, 15, 30, 45))
            self.assertEqual((item.second, item.microsecond), (0, 0))

    def test_horizon_may_not_cross_the_utc_day(self) -> None:
        built = contracts_module.build_contracts()
        late = datetime(2026, 8, 3, 21, 0, 0, tzinfo=timezone.utc)
        early = datetime(2026, 8, 3, 12, 0, 0, tzinfo=timezone.utc)
        self.assertFalse(
            contracts_module.horizon_fits_in_day(late, 14_400, built.decision)
        )
        self.assertTrue(
            contracts_module.horizon_fits_in_day(early, 14_400, built.decision)
        )


class SealedPartitionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.contracts = contracts_module.build_contracts()

    def test_confirmation_interval_is_refused(self) -> None:
        windows = self.contracts.windows
        inside = windows.confirmation_start + timedelta(days=1)
        self.assertEqual(windows.partition_of(inside), "CONFIRMATION_SEALED")
        with self.assertRaises(contracts_module.B27SealedPartitionError):
            windows.assert_readable(inside)

    def test_reader_fails_closed_on_confirmation_rows(self) -> None:
        sealed_ms = int(
            (self.contracts.windows.confirmation_start + timedelta(hours=2)).timestamp()
            * 1000
        )
        segment_reader = reader.SegmentReader(self.contracts)
        with self.assertRaises(contracts_module.B27SealedPartitionError):
            segment_reader.read_row(book_row("BTCUSDT", sealed_ms, 99.0, 101.0))

    def test_development_and_embargo_are_readable(self) -> None:
        windows = self.contracts.windows
        windows.assert_readable(windows.development_start + timedelta(days=1))
        windows.assert_readable(windows.development_end + timedelta(hours=1))
        self.assertEqual(
            windows.partition_of(windows.development_end + timedelta(hours=1)),
            "EMBARGO",
        )


class ReaderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.contracts = contracts_module.build_contracts()
        self.reader = reader.SegmentReader(self.contracts, enforce_seal=False)

    def test_row_without_exchange_timestamp_is_rejected(self) -> None:
        broken = book_row("BTCUSDT", 1_000, 99.0, 101.0)
        broken["exchange_time_ms"] = None
        self.assertIsNone(self.reader.read_row(broken))
        self.assertEqual(self.reader.stats.rejected_missing_exchange_time, 1)

    def test_foreign_schema_is_rejected(self) -> None:
        alien = book_row("BTCUSDT", 1_000, 99.0, 101.0)
        alien["schema"] = "some-other-schema-v9"
        self.assertIsNone(self.reader.read_row(alien))
        self.assertEqual(self.reader.stats.rejected_schema, 1)

    def test_exchange_and_receive_clocks_are_separate(self) -> None:
        event = self.reader.read_row(
            book_row("BTCUSDT", 1_700_000_000_000, 99.0, 101.0)
        )
        assert event is not None
        self.assertEqual(event.exchange_time_ms, 1_700_000_000_000)
        self.assertGreater(event.receive_time_ns, event.exchange_time_ms * 1_000_000)
        self.assertAlmostEqual(event.publication_latency_ms, 200.0, places=6)

    def test_depth_sequence_gap_invalidates_until_resync(self) -> None:
        symbol = "BTCUSDT"
        self.reader.read_row(depth_row(symbol, 1_000, 100.0, 100.0, first=10, final=12, previous=9))
        self.assertTrue(self.reader.book_is_valid(symbol))
        self.reader.read_row(
            depth_row(symbol, 2_000, 100.0, 100.0, first=40, final=44, previous=39)
        )
        self.assertFalse(self.reader.book_is_valid(symbol))
        self.assertEqual(self.reader.stats.depth_sequence_breaks, 1)
        self.reader.revalidate(symbol, 44)
        self.assertTrue(self.reader.book_is_valid(symbol))

    def test_required_stream_detection(self) -> None:
        self.assertEqual(reader.require_streams(["book", "depth"]), ["aggTrade"])
        self.assertEqual(reader.require_streams(["book", "depth", "trade"]), [])
        state = reader.optional_stream_state(["book", "premium_index"])
        self.assertTrue(state["premiumIndex"])
        self.assertFalse(state["forceOrder"])

    def test_package_has_no_network_credential_or_order_surface(self) -> None:
        report = reader.network_and_order_free_report()
        self.assertTrue(report["clean"], report["findings"])
        self.assertGreaterEqual(report["files_scanned"], 6)


class FeatureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.contracts = contracts_module.build_contracts()
        self.segment_reader = reader.SegmentReader(self.contracts, enforce_seal=False)

    def observe(self, rows: list[dict], *, book_valid: bool = True) -> features.Observation:
        events = list(self.segment_reader.iter_rows(rows))
        return features.build_observation(
            "BTCUSDT", BOUNDARY, events, self.contracts.decision, book_valid=book_valid
        )

    def test_complete_window_produces_all_required_features(self) -> None:
        vector = features.compute_features(self.observe(build_window_rows()), self.contracts)
        self.assertIsNone(vector.abstention_reason)
        for name in self.contracts.required_features:
            self.assertIn(name, vector.values)
        self.assertAlmostEqual(vector.values["order_flow_imbalance"], 0.6, places=6)
        self.assertGreater(vector.values["signed_aggressive_flow"], 0.0)
        self.assertAlmostEqual(vector.values["depth_imbalance"], 0.2, places=6)
        self.assertNotIn("liquidation_intensity", vector.values)
        self.assertIn("liquidation_intensity", vector.missing)

    def test_signed_flow_sign_convention(self) -> None:
        vector = features.compute_features(
            self.observe(build_window_rows(buy_notional=100_000.0, sell_notional=400_000.0)),
            self.contracts,
        )
        self.assertLess(vector.values["signed_aggressive_flow"], 0.0)
        self.assertAlmostEqual(vector.values["order_flow_imbalance"], -0.6, places=6)

    def test_no_future_data_enters_a_feature(self) -> None:
        rows = build_window_rows()
        boundary_ms = int(BOUNDARY.timestamp() * 1000)
        future = trade_row("BTCUSDT", boundary_ms + 1, 100.0, 1_000_000.0, False)
        baseline = features.compute_features(self.observe(rows), self.contracts)
        contaminated = features.compute_features(self.observe(rows + [future]), self.contracts)
        self.assertEqual(baseline.values, contaminated.values)

    def test_stale_book_abstains(self) -> None:
        rows = build_window_rows(book_gap_seconds=30)
        vector = features.compute_features(self.observe(rows), self.contracts)
        self.assertEqual(vector.abstention_reason, "STALE_BOOK")

    def test_depth_gap_abstains(self) -> None:
        vector = features.compute_features(
            self.observe(build_window_rows(), book_valid=False), self.contracts
        )
        self.assertEqual(vector.abstention_reason, "DEPTH_SEQUENCE_GAP")

    def test_missing_trades_fail_closed(self) -> None:
        vector = features.compute_features(
            self.observe(build_window_rows(include_trades=False)), self.contracts
        )
        self.assertEqual(vector.abstention_reason, "INSUFFICIENT_TRADE_COVERAGE")
        self.assertIn("aggTrade", vector.missing)

    def test_wide_spread_abstains(self) -> None:
        rows = build_window_rows()
        boundary_ms = int(BOUNDARY.timestamp() * 1000)
        rows.append(book_row("BTCUSDT", boundary_ms, 99.0, 101.0))
        vector = features.compute_features(self.observe(rows), self.contracts)
        self.assertEqual(vector.abstention_reason, "SPREAD_TOO_WIDE")

    def test_late_boundary_abstains_before_any_feature_work(self) -> None:
        late = datetime(2026, 8, 3, 21, 0, 0, tzinfo=timezone.utc)
        rows = build_window_rows(boundary=late)
        events = list(self.segment_reader.iter_rows(rows))
        observation = features.build_observation(
            "BTCUSDT", late, events, self.contracts.decision
        )
        vector = features.compute_features(observation, self.contracts)
        self.assertEqual(vector.abstention_reason, "HORIZON_CROSSES_DAY_BOUNDARY")

    def test_feature_reconstruction_is_order_independent(self) -> None:
        rows = build_window_rows()
        first = features.compute_features(self.observe(rows), self.contracts)
        shuffled = list(reversed(rows))
        second = features.compute_features(self.observe(shuffled), self.contracts)
        self.assertEqual(first.values, second.values)
        self.assertEqual(first.missing, second.missing)

    def test_cross_stream_synchronization_uses_latest_causal_sample(self) -> None:
        rows = build_window_rows()
        vector = features.compute_features(self.observe(rows), self.contracts)
        self.assertAlmostEqual(vector.values["open_interest_change"], 0.1, places=6)
        self.assertAlmostEqual(vector.values["funding_state"], 0.0001, places=9)
        self.assertAlmostEqual(vector.diagnostics["seconds_to_funding"], 3600.0, places=6)


def test_contracts_with_short_warmup(contracts):
    """Test-only override: the real freeze keeps warmup at 500 events."""
    short = dataclasses.replace(contracts.decision, warmup_minimum_events=3)
    return dataclasses.replace(contracts, decision=short)


class DecisionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.contracts = test_contracts_with_short_warmup(
            contracts_module.build_contracts()
        )
        self.segment_reader = reader.SegmentReader(self.contracts, enforce_seal=False)
        self.normalizer = decision.CausalNormalizer(warmup_minimum_events=3)

    def vector_for(self, boundary: datetime, *, buy: float, sell: float) -> features.FeatureVector:
        rows = build_window_rows(boundary=boundary, buy_notional=buy, sell_notional=sell)
        events = list(self.segment_reader.iter_rows(rows))
        observation = features.build_observation(
            "BTCUSDT", boundary, events, self.contracts.decision
        )
        return features.compute_features(observation, self.contracts)

    def test_warmup_abstains_then_decisions_become_possible(self) -> None:
        boundary = BOUNDARY
        actions = []
        for index in range(6):
            moment = boundary + timedelta(minutes=15 * index)
            buy = 200_000.0 + index * 50_000.0
            vector = self.vector_for(moment, buy=buy, sell=100_000.0)
            result = decision.decide(vector, self.contracts, self.normalizer)
            actions.append((result.action, result.abstention_reason))
        self.assertEqual(actions[0][1], "WARMUP_INCOMPLETE")
        self.assertTrue(any(reason is None for _action, reason in actions))

    def test_decision_ids_are_deterministic(self) -> None:
        vector = self.vector_for(BOUNDARY, buy=400_000.0, sell=100_000.0)
        first = decision.decide(
            vector, self.contracts, decision.CausalNormalizer(3), update_normalizer=False
        )
        second = decision.decide(
            vector, self.contracts, decision.CausalNormalizer(3), update_normalizer=False
        )
        self.assertEqual(first.decision_id, second.decision_id)
        self.assertEqual(first.as_row(), second.as_row())

    def test_publication_delay_defines_the_decision_timestamp(self) -> None:
        vector = self.vector_for(BOUNDARY, buy=400_000.0, sell=100_000.0)
        result = decision.decide(vector, self.contracts, self.normalizer)
        self.assertEqual(
            datetime.fromisoformat(result.decision_utc) - BOUNDARY,
            timedelta(milliseconds=self.contracts.decision.publication_delay_ms),
        )

    def test_abstention_carries_a_reason_and_never_an_action(self) -> None:
        vector = features.FeatureVector(
            symbol="BTCUSDT",
            boundary=BOUNDARY,
            values={},
            missing=("aggTrade",),
            abstention_reason="INSUFFICIENT_TRADE_COVERAGE",
        )
        result = decision.decide(vector, self.contracts, self.normalizer)
        self.assertEqual(result.action, "FLAT")
        self.assertEqual(result.abstention_reason, "INSUFFICIENT_TRADE_COVERAGE")
        self.assertIsNone(result.score)

    def test_threshold_monotonicity_across_declared_variants(self) -> None:
        thresholds = [
            self.contracts.decision.threshold_for(identifier)
            for identifier, _threshold, _role in self.contracts.decision.variants
        ]
        self.assertEqual(thresholds, sorted(thresholds))
        self.assertEqual(len(self.contracts.decision.variants), 3)


class ShadowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.contracts = test_contracts_with_short_warmup(
            contracts_module.build_contracts()
        )
        self.segment_reader = reader.SegmentReader(self.contracts, enforce_seal=False)

    def make_vector(self, boundary: datetime, *, buy: float) -> features.FeatureVector:
        rows = build_window_rows(boundary=boundary, buy_notional=buy)
        events = list(self.segment_reader.iter_rows(rows))
        observation = features.build_observation(
            "BTCUSDT", boundary, events, self.contracts.decision
        )
        return features.compute_features(observation, self.contracts)

    def test_journal_is_restart_safe_and_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runner = shadow.ShadowRunner(self.contracts, root)
            vectors = [
                self.make_vector(BOUNDARY + timedelta(minutes=15 * index), buy=200_000.0 + index * 40_000.0)
                for index in range(5)
            ]
            for vector in vectors:
                runner.decide_and_record(vector)
            first_journal = runner.replay()
            restarted = shadow.ShadowRunner(self.contracts, root)
            for vector in vectors:
                restarted.decide_and_record(vector)
            self.assertEqual(len(restarted.replay()), len(first_journal))
            self.assertTrue(shadow.replay_is_deterministic(root))

    def test_ledger_settles_only_on_observable_references(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runner = shadow.ShadowRunner(self.contracts, root)
            boundary = BOUNDARY
            rows = build_window_rows(boundary=boundary, buy_notional=400_000.0)
            events = list(self.segment_reader.iter_rows(rows))
            vector = features.compute_features(
                features.build_observation("BTCUSDT", boundary, events, self.contracts.decision),
                self.contracts,
            )
            forced = decision.Decision(
                decision_id="deterministic-test-id",
                variant_id=self.contracts.decision.primary_variant_id,
                symbol="BTCUSDT",
                boundary_utc=boundary.isoformat(),
                decision_utc=(boundary + timedelta(seconds=1)).isoformat(),
                action="LONG",
                score=1.5,
                threshold=1.0,
                abstention_reason=None,
                features=dict(vector.values),
                z_scores={},
                missing_features=(),
                preregistration_sha256=self.contracts.preregistration_sha256,
            )
            runner.record(forced)
            unsettled = runner.close_round_trip(forced, events)
            self.assertEqual(unsettled["state"], "UNSETTLED_MISSING_REFERENCE")
            boundary_ms = int(boundary.timestamp() * 1000)
            with_exit = events + list(
                self.segment_reader.iter_rows(
                    [
                        book_row("BTCUSDT", boundary_ms + 1_000, 99.995, 100.005),
                        book_row(
                            "BTCUSDT",
                            boundary_ms + 14_400_000,
                            100.995,
                            101.005,
                        ),
                    ]
                )
            )
            settled = runner.close_round_trip(forced, with_exit)
            self.assertEqual(settled["state"], "SETTLED")
            self.assertEqual(settled["orders_transmitted"], 0)
            self.assertGreater(settled["gross_usdt"], 0.0)
            self.assertGreater(settled["costs"]["total_usdt"], 0.0)
            self.assertAlmostEqual(
                settled["net_usdt"],
                settled["gross_usdt"] - settled["costs"]["total_usdt"],
                places=9,
            )

    def test_end_of_day_accounting_reconciles_and_carries_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runner = shadow.ShadowRunner(self.contracts, root)
            boundary = BOUNDARY
            rows = build_window_rows(boundary=boundary, buy_notional=400_000.0)
            events = list(self.segment_reader.iter_rows(rows))
            vector = features.compute_features(
                features.build_observation("BTCUSDT", boundary, events, self.contracts.decision),
                self.contracts,
            )
            forced = decision.Decision(
                decision_id="eod-test-id",
                variant_id=self.contracts.decision.primary_variant_id,
                symbol="BTCUSDT",
                boundary_utc=boundary.isoformat(),
                decision_utc=(boundary + timedelta(seconds=1)).isoformat(),
                action="LONG",
                score=1.5,
                threshold=1.0,
                abstention_reason=None,
                features=dict(vector.values),
                z_scores={},
                missing_features=(),
                preregistration_sha256=self.contracts.preregistration_sha256,
            )
            runner.record(forced)
            boundary_ms = int(boundary.timestamp() * 1000)
            with_exit = events + list(
                self.segment_reader.iter_rows(
                    [
                        book_row("BTCUSDT", boundary_ms + 1_000, 99.995, 100.005),
                        book_row("BTCUSDT", boundary_ms + 14_400_000, 100.995, 101.005),
                    ]
                )
            )
            settled = runner.close_round_trip(forced, with_exit)
            accounting = runner.end_of_day_accounting(shadow.utc_day(boundary))
            self.assertEqual(accounting["settled_round_trips"], 1)
            self.assertEqual(accounting["open_positions_at_day_end"], 0)
            self.assertEqual(accounting["orders_transmitted"], 0)
            self.assertEqual(accounting["authenticated_calls"], 0)
            self.assertAlmostEqual(accounting["gross_usdt"], settled["gross_usdt"], places=9)
            self.assertAlmostEqual(
                accounting["net_usdt"],
                accounting["gross_usdt"] - accounting["cost_usdt"],
                places=9,
            )

    def test_runner_exposes_no_order_path(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            runner = shadow.ShadowRunner(self.contracts, Path(directory))
            verbs = (
                "send",
                "submit",
                "transmit",
                "place",
                "cancel",
                "order",
                "sign",
                "auth",
                "credential",
                "apikey",
            )
            callables = [
                name
                for name in dir(runner)
                if not name.startswith("__")
                and callable(getattr(runner, name))
                and any(verb in name.lower() for verb in verbs)
            ]
            self.assertEqual(callables, [])
            self.assertEqual(runner.orders_transmitted, 0)
            self.assertEqual(runner.authenticated_calls, 0)


class CoverageTests(unittest.TestCase):
    def test_matrix_flags_a_missing_required_stream(self) -> None:
        audit = {
            "segments_read": ["synthetic"],
            "streams": {
                "bookTicker": {
                    "event_type": "bookTicker",
                    "rows": 10,
                    "with_exchange_time": 10,
                    "with_receive_time": 10,
                    "with_sequence": 10,
                    "symbols": ["BTCUSDT"],
                    "sources": ["PUBLIC_WEBSOCKET"],
                    "first_exchange_time_ms": 1,
                    "last_exchange_time_ms": 2,
                },
                "depthUpdate": {
                    "event_type": "depthUpdate",
                    "rows": 5,
                    "with_exchange_time": 5,
                    "with_receive_time": 5,
                    "with_sequence": 5,
                    "symbols": ["BTCUSDT"],
                    "sources": ["PUBLIC_WEBSOCKET"],
                    "first_exchange_time_ms": 1,
                    "last_exchange_time_ms": 2,
                },
            },
        }
        matrix = coverage.capability_matrix(audit, {})
        self.assertEqual(matrix["missing_required_streams"], ["aggTrade"])
        self.assertEqual(matrix["coverage_gate"], "FAIL")
        passed, missing = coverage.coverage_gate(matrix)
        self.assertFalse(passed)
        self.assertEqual(missing, ["aggTrade"])
        rows = {item["stream"]: item for item in matrix["rows"]}
        self.assertEqual(rows["aggTrade"]["quality_verdict"], "BLOCKING_ABSENT")
        self.assertEqual(rows["forceOrder"]["quality_verdict"], "OPTIONAL_ABSENT")
        self.assertEqual(rows["bookTicker"]["quality_verdict"], "USABLE")

    def test_published_matrix_matches_the_recorded_gate(self) -> None:
        path = ROOT / "docs/gates/b27/B27_COLLECTOR_CAPABILITY_MATRIX_2026-07-29.json"
        matrix = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(matrix["schema"], "b27-collector-capability-matrix-v1")
        passed, missing = coverage.coverage_gate(matrix)
        self.assertFalse(passed)
        self.assertEqual(missing, ["aggTrade"])
        self.assertEqual(matrix["clock_drift_measurement"]["verdict"], "ABSENT")
        quality = matrix.get("quality_current") or {}
        self.assertFalse(quality.get("credentials_used", False))
        self.assertFalse(quality.get("order_transmission", False))
        self.assertTrue(quality.get("public_only", False))


if __name__ == "__main__":
    unittest.main()
