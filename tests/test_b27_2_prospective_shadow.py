"""Focal tests for the B27.2 frozen prospective shadow.

Only what protects money or result validity: frozen formulas, causal timestamps,
outcome attribution after the horizon, cost and PnL reconciliation, restart
safety, and the absence of any order or credential surface.
"""

from __future__ import annotations

import gzip
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from b27flow import prospective
from b27flow.prospective import Features, ShadowRunner

ROOT = Path(__file__).resolve().parents[1]
# A boundary whose four-hour horizon closes inside the same UTC day.
BOUNDARY = datetime(2026, 8, 3, 12, 0, tzinfo=timezone.utc)
BOUNDARY_MS = int(BOUNDARY.timestamp() * 1000)
EXIT_MS = BOUNDARY_MS + 14_400_000
TEST_COMMIT = "a" * 40


def row(kind: str, symbol: str, exchange_ms: int, payload: dict) -> dict:
    return {
        "event_id": f"{kind}-{symbol}-{exchange_ms}",
        "exchange_time_ms": exchange_ms,
        "latency_ms": 200.0,
        "payload": {"e": kind, "s": symbol, "E": exchange_ms, **payload},
        "receive_time_ns": (exchange_ms + 200) * 1_000_000,
        "schema": "b26-shadow-event-v1",
        "sequence": {"first": None, "final": None, "previous": None},
        "source": "PUBLIC_WEBSOCKET",
        "stream": f"{symbol.lower()}@{kind}",
        "symbol": symbol,
    }


def write_segment(root: Path, rows: list[dict], stamp: str | None = None) -> list[Path]:
    """Write rows into hourly segments named the way the collector names them."""
    segments = root / "segments"
    segments.mkdir(parents=True, exist_ok=True)
    buckets: dict[int, list[dict]] = {}
    for item in rows:
        bucket = int(item["exchange_time_ms"]) // 3_600_000 * 3_600_000
        buckets.setdefault(bucket, []).append(item)
    written: list[Path] = []
    for bucket, items in sorted(buckets.items()):
        label = datetime.fromtimestamp(bucket / 1000.0, tz=timezone.utc).strftime(
            "%Y%m%dT%H%M%SZ"
        )
        path = segments / f"microstructure-{label}-1-1.jsonl.gz"
        mode = "at" if path.exists() else "wt"
        with gzip.open(path, mode, encoding="utf-8", newline="\n") as handle:
            for item in sorted(items, key=lambda row: row["exchange_time_ms"]):
                handle.write(json.dumps(item, sort_keys=True) + "\n")
        written.append(path)
    return written


def window_rows(
    symbol: str,
    boundary_ms: int,
    *,
    buy_notional: float,
    sell_notional: float,
    mid: float = 63_000.0,
    exit_mid: float | None = None,
) -> list[dict]:
    """A complete, eligible window plus the exit-side quote four hours later."""
    rows: list[dict] = []
    half = mid * 0.00002
    for minute in range(31, 0, -1):
        stamp = boundary_ms - minute * 60_000
        drift = mid * (1.0 + 0.00001 * (minute % 3))
        rows.append(row("bookTicker", symbol, stamp, {"b": f"{drift - half}", "a": f"{drift + half}"}))
    rows.append(row("bookTicker", symbol, boundary_ms - 500, {"b": f"{mid - half}", "a": f"{mid + half}"}))
    rows.append(row("bookTicker", symbol, boundary_ms + 1_000, {"b": f"{mid - half}", "a": f"{mid + half}"}))
    rows.append(
        row(
            "depthUpdate",
            symbol,
            boundary_ms - 400,
            {
                "b": [["100.0", "6000.0"]],
                "a": [["100.0", "4000.0"]],
                "U": 1,
                "u": 2,
                "pu": 0,
            },
        )
    )
    for index in range(60):
        stamp = boundary_ms - 290_000 + index * 4_000
        rows.append(
            row(
                "aggTrade",
                symbol,
                stamp,
                {"p": f"{mid}", "q": f"{buy_notional / 60.0 / mid}", "m": False, "a": 1000 + index},
            )
        )
        rows.append(
            row(
                "aggTrade",
                symbol,
                stamp + 1_000,
                {"p": f"{mid}", "q": f"{sell_notional / 60.0 / mid}", "m": True, "a": 5000 + index},
            )
        )
    rows.append(
        row(
            "premiumIndexRest",
            symbol,
            boundary_ms - 30_000,
            {"lastFundingRate": "0.0001", "nextFundingTime": boundary_ms + 3_600_000},
        )
    )
    if exit_mid is not None:
        exit_half = exit_mid * 0.00002
        for minute in range(31, 0, -1):
            stamp = boundary_ms + 14_400_000 - minute * 60_000
            rows.append(
                row("bookTicker", symbol, stamp, {"b": f"{exit_mid - exit_half}", "a": f"{exit_mid + exit_half}"})
            )
        rows.append(
            row("bookTicker", symbol, boundary_ms + 14_400_000 - 500, {"b": f"{exit_mid - exit_half}", "a": f"{exit_mid + exit_half}"})
        )
        rows.append(
            row("bookTicker", symbol, boundary_ms + 14_400_000 + 1_000, {"b": f"{exit_mid - exit_half}", "a": f"{exit_mid + exit_half}"})
        )
        rows.append(
            row(
                "depthUpdate",
                symbol,
                boundary_ms + 14_400_000 - 400,
                {"b": [["100.0", "6000.0"]], "a": [["100.0", "4000.0"]], "U": 3, "u": 4, "pu": 2},
            )
        )
        for index in range(60):
            stamp = boundary_ms + 14_400_000 - 290_000 + index * 4_000
            rows.append(
                row("aggTrade", symbol, stamp, {"p": f"{exit_mid}", "q": "0.01", "m": False, "a": 9000 + index})
            )
            rows.append(
                row("aggTrade", symbol, stamp + 1_000, {"p": f"{exit_mid}", "q": "0.01", "m": True, "a": 12000 + index})
            )
    return rows


def features_fixture(**overrides) -> Features:
    values = {
        "imbalance": 0.5,
        "signed_notional": 200_000.0,
        "depth_imbalance": 0.2,
        "pressure_to_capacity": 9.0,
        "relative_spread": 0.00004,
        "volatility": 0.0004,
        "mid": 63_000.0,
        "trades": 120,
        "book_exchange_ms": BOUNDARY_MS - 500,
        "depth_exchange_ms": BOUNDARY_MS - 400,
        "entry_mid": 63_000.0,
        "entry_spread": 0.00004,
        "entry_exchange_ms": BOUNDARY_MS + 1_000,
    }
    values.update(overrides)
    return Features(**values)


def make_test_runner(
    *,
    collector_root: Path,
    shadow_root: Path,
    prospective_start_ms: int = BOUNDARY_MS,
) -> ShadowRunner:
    prospective.create_epoch(
        shadow_root,
        collector_root,
        prospective_start_ms=prospective_start_ms,
        code_commit=TEST_COMMIT,
        collector_commit=TEST_COMMIT,
    )
    return ShadowRunner(
        collector_root=collector_root,
        shadow_root=shadow_root,
        enforce_build=False,
    )


class FrozenContractTests(unittest.TestCase):
    def test_frozen_file_is_pinned(self) -> None:
        frozen = prospective.load_frozen()
        self.assertEqual(frozen["_sha256"], prospective.FROZEN_SHA256)
        self.assertEqual([item["candidate_id"] for item in frozen["candidates"]], ["V1", "V2", "V3"])
        self.assertEqual(frozen["event"]["primary_horizon_seconds"], 14_400)
        self.assertEqual(frozen["minimum_prospective_sample"]["consecutive_operational_hours"], 72)
        self.assertEqual(frozen["minimum_prospective_sample"]["valid_quarter_hour_events"], 1_000)
        self.assertFalse(frozen["execution_and_costs"]["maker_fills_assumed"])

    def test_thresholds_match_the_pilot_values(self) -> None:
        frozen = prospective.load_frozen()
        thresholds = {item["candidate_id"]: item["threshold"] for item in frozen["candidates"]}
        self.assertAlmostEqual(thresholds["V1"], 0.216853, places=6)
        self.assertAlmostEqual(thresholds["V2"], 7.407685, places=6)
        self.assertAlmostEqual(thresholds["V3"], 0.192315, places=6)

    def test_scores_are_deterministic_and_signed(self) -> None:
        buying = features_fixture()
        selling = features_fixture(imbalance=-0.5, signed_notional=-200_000.0, pressure_to_capacity=-9.0)
        for candidate_id in ("V1", "V2", "V3"):
            first = prospective.candidate_score(candidate_id, buying)
            self.assertEqual(first, prospective.candidate_score(candidate_id, buying))
            self.assertGreater(first, 0.0)
            self.assertLess(prospective.candidate_score(candidate_id, selling), 0.0)

    def test_unknown_candidate_is_refused(self) -> None:
        with self.assertRaises(prospective.B27ShadowError):
            prospective.candidate_score("V9", features_fixture())

    def test_edited_frozen_file_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "frozen.json"
            payload = json.loads(prospective.FROZEN_PATH.read_text(encoding="utf-8"))
            payload["candidates"][0]["threshold"] = 0.01
            path.write_text(json.dumps(payload), encoding="utf-8")
            loaded = prospective.load_frozen(path)
            self.assertNotEqual(loaded["_sha256"], prospective.FROZEN_SHA256)


class BoundaryDecisionTests(unittest.TestCase):
    def make_runner(self, directory: str, rows: list[dict]) -> ShadowRunner:
        collector_root = Path(directory) / "collector"
        write_segment(collector_root, rows)
        return make_test_runner(
            collector_root=collector_root, shadow_root=Path(directory) / "shadow"
        )

    def test_full_window_produces_frozen_decisions(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            runner = self.make_runner(
                directory, window_rows("BTCUSDT", BOUNDARY_MS, buy_notional=400_000.0, sell_notional=100_000.0)
            )
            runner.symbols = ("BTCUSDT",)
            heartbeat = runner.run_boundary(BOUNDARY_MS)
            journal = prospective.read_jsonl(runner.journal_path)
            self.assertEqual(len(journal), 3)
            by_candidate = {row["candidate_id"]: row for row in journal}
            self.assertEqual(by_candidate["V1"]["action"], "LONG")
            self.assertAlmostEqual(by_candidate["V1"]["score"], 0.6, places=6)
            self.assertEqual(by_candidate["V1"]["orders_transmitted"], 0)
            self.assertEqual(by_candidate["V1"]["authenticated_calls"], 0)
            self.assertIn("relative_spread", by_candidate["V1"]["features"])
            self.assertEqual(by_candidate["V1"]["exit_reference_due_ms"], EXIT_MS)
            self.assertEqual(heartbeat["orders_transmitted"], 0)

    def test_no_future_data_enters_the_decision(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            base = window_rows("BTCUSDT", BOUNDARY_MS, buy_notional=400_000.0, sell_notional=100_000.0)
            future = row(
                "aggTrade",
                "BTCUSDT",
                BOUNDARY_MS + 1,
                {"p": "63000.0", "q": "1000.0", "m": True, "a": 99999},
            )
            runner = self.make_runner(directory, base + [future])
            runner.symbols = ("BTCUSDT",)
            runner.run_boundary(BOUNDARY_MS)
            journal = prospective.read_jsonl(runner.journal_path)
            v1 = [row for row in journal if row["candidate_id"] == "V1"][0]
            self.assertAlmostEqual(v1["score"], 0.6, places=6)

    def test_entry_reference_is_after_the_publication_delay(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            runner = self.make_runner(
                directory, window_rows("BTCUSDT", BOUNDARY_MS, buy_notional=400_000.0, sell_notional=100_000.0)
            )
            runner.symbols = ("BTCUSDT",)
            runner.run_boundary(BOUNDARY_MS)
            journal = prospective.read_jsonl(runner.journal_path)
            entry = journal[0]["entry_reference"]
            self.assertGreaterEqual(entry["exchange_time_ms"], BOUNDARY_MS + 1_000)

    def test_thin_trade_window_abstains_with_a_reason(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            rows = [
                item
                for item in window_rows("BTCUSDT", BOUNDARY_MS, buy_notional=400_000.0, sell_notional=100_000.0)
                if item["payload"]["e"] != "aggTrade"
            ]
            runner = self.make_runner(directory, rows)
            runner.symbols = ("BTCUSDT",)
            runner.run_boundary(BOUNDARY_MS)
            journal = prospective.read_jsonl(runner.journal_path)
            self.assertTrue(all(row["action"] == "FLAT" for row in journal))
            self.assertTrue(all(row["abstention_reason"] == "INSUFFICIENT_TRADES" for row in journal))
            self.assertEqual(journal[0]["features"], {})

    def test_late_boundary_abstains_for_the_day_boundary(self) -> None:
        late = int(datetime(2026, 8, 3, 21, 0, tzinfo=timezone.utc).timestamp() * 1000)
        with tempfile.TemporaryDirectory() as directory:
            runner = self.make_runner(
                directory, window_rows("BTCUSDT", late, buy_notional=400_000.0, sell_notional=100_000.0)
            )
            runner.symbols = ("BTCUSDT",)
            runner.run_boundary(late)
            journal = prospective.read_jsonl(runner.journal_path)
            self.assertTrue(
                all(row["abstention_reason"] == "HORIZON_CROSSES_DAY_BOUNDARY" for row in journal)
            )

    def test_restart_does_not_duplicate_decisions(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            rows = window_rows("BTCUSDT", BOUNDARY_MS, buy_notional=400_000.0, sell_notional=100_000.0)
            collector_root = Path(directory) / "collector"
            write_segment(collector_root, rows)
            shadow_root = Path(directory) / "shadow"
            first = make_test_runner(
                collector_root=collector_root, shadow_root=shadow_root
            )
            first.symbols = ("BTCUSDT",)
            first.run_boundary(BOUNDARY_MS)
            restarted = make_test_runner(
                collector_root=collector_root, shadow_root=shadow_root
            )
            restarted.symbols = ("BTCUSDT",)
            restarted.run_boundary(BOUNDARY_MS)
            self.assertEqual(len(prospective.read_jsonl(first.journal_path)), 3)


class OutcomeAttributionTests(unittest.TestCase):
    def settle(self, directory: str, *, exit_mid: float) -> ShadowRunner:
        collector_root = Path(directory) / "collector"
        write_segment(
            collector_root,
            window_rows(
                "BTCUSDT",
                BOUNDARY_MS,
                buy_notional=400_000.0,
                sell_notional=100_000.0,
                exit_mid=exit_mid,
            ),
        )
        runner = make_test_runner(
            collector_root=collector_root, shadow_root=Path(directory) / "shadow"
        )
        runner.symbols = ("BTCUSDT",)
        runner.run_boundary(BOUNDARY_MS)
        runner.run_boundary(EXIT_MS)
        return runner

    def test_outcome_is_attributed_only_after_the_horizon(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            collector_root = Path(directory) / "collector"
            write_segment(
                collector_root,
                window_rows("BTCUSDT", BOUNDARY_MS, buy_notional=400_000.0, sell_notional=100_000.0),
            )
            runner = make_test_runner(
                collector_root=collector_root, shadow_root=Path(directory) / "shadow"
            )
            runner.symbols = ("BTCUSDT",)
            runner.run_boundary(BOUNDARY_MS)
            ledger = prospective.read_jsonl(runner.ledger_path)
            self.assertEqual(len(ledger), 1)
            self.assertEqual(ledger[0]["state"], "PENDING_EXIT")

    def test_profitable_long_reconciles_gross_cost_and_net(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            runner = self.settle(directory, exit_mid=63_630.0)  # +1.0 %
            settled = [
                row
                for row in prospective.read_jsonl(runner.ledger_path)
                if row.get("state") == "SETTLED"
            ]
            self.assertTrue(settled)
            row = settled[0]
            self.assertEqual(row["action"], "LONG")
            self.assertAlmostEqual(row["gross_usdt"], 2.5, places=2)
            self.assertAlmostEqual(row["fees_usdt"], 0.25, places=9)
            self.assertAlmostEqual(
                row["cost_usdt"],
                row["fees_usdt"] + row["spread_usdt"] + row["slippage_usdt"] + row["impact_usdt"] + row["funding_usdt"],
                places=9,
            )
            self.assertAlmostEqual(row["net_usdt"], row["gross_usdt"] - row["cost_usdt"], places=9)
            self.assertGreater(row["net_usdt"], 0.0)
            self.assertEqual(row["orders_transmitted"], 0)

    def test_funding_is_charged_only_when_the_window_crosses_it(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            runner = self.settle(directory, exit_mid=63_000.0)
            settled = [
                row
                for row in prospective.read_jsonl(runner.ledger_path)
                if row.get("state") == "SETTLED"
            ]
            self.assertAlmostEqual(settled[0]["funding_usdt"], 0.025, places=6)

    def test_flat_price_loses_exactly_the_cost(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            runner = self.settle(directory, exit_mid=63_000.0)
            settled = [
                row
                for row in prospective.read_jsonl(runner.ledger_path)
                if row.get("state") == "SETTLED"
            ]
            row = settled[0]
            self.assertAlmostEqual(row["gross_usdt"], 0.0, places=6)
            self.assertLess(row["net_usdt"], 0.0)
            self.assertAlmostEqual(row["net_usdt"], -row["cost_usdt"], places=9)


class SampleAndGateTests(unittest.TestCase):
    def runner_with_ledger(self, directory: str, rows: list[dict]) -> ShadowRunner:
        shadow_root = Path(directory) / "shadow"
        shadow_root.mkdir(parents=True, exist_ok=True)
        runner = make_test_runner(
            collector_root=Path(directory) / "collector", shadow_root=shadow_root
        )
        for index, economic in enumerate(rows):
            boundary_ms = (
                BOUNDARY_MS
                + (index // 32) * 86_400_000
                + (index % 32) * prospective.QUARTER_MS
            )
            candidate = economic["candidate_id"]
            symbol = economic["symbol"]
            identity = prospective.decision_id(candidate, symbol, boundary_ms)
            authority = {
                "campaign_id": runner.epoch["campaign_id"],
                "epoch_sha256": runner.epoch["_sha256"],
                "frozen_sha256": runner.frozen["_sha256"],
            }
            decision = {
                "schema": prospective.JOURNAL_SCHEMA,
                **authority,
                "decision_id": identity,
                "market_event_id": prospective.market_event_id(symbol, boundary_ms),
                "candidate_id": candidate,
                "symbol": symbol,
                "boundary_ms": boundary_ms,
                "action": "LONG",
                "score": (
                    1.0
                    if candidate == "V1"
                    else 10.0
                    if candidate == "V2"
                    else 1.0
                    * (0.0004 / (0.0004 + 0.00004))
                ),
                "threshold": next(
                    item["threshold"]
                    for item in runner.frozen["candidates"]
                    if item["candidate_id"] == candidate
                ),
                "abstention_reason": None,
                "event_valid": True,
                "features": {
                    "imbalance": 1.0,
                    "signed_notional": 1000.0,
                    "depth_imbalance": 0.1,
                    "pressure_to_capacity": 10.0,
                    "relative_spread": 0.00004,
                    "volatility": 0.0004,
                    "trades_in_window": 100,
                },
                "feature_reference": {
                    "book_exchange_time_ms": boundary_ms - 500,
                    "depth_exchange_time_ms": boundary_ms - 400,
                },
                "entry_reference": {
                    "mid": 100.0,
                    "relative_spread": 0.00004,
                    "exchange_time_ms": boundary_ms + 1_000,
                },
                "exit_reference_due_ms": boundary_ms + 14_400_000,
                "funding_state": None,
            }
            prospective.append_durable(runner.journal_path, decision)
            ledger = {
                "schema": prospective.LEDGER_SCHEMA,
                **authority,
                **economic,
                "ledger_event_id": f"{index:024x}",
                "decision_id": identity,
                "state_version": 1,
                "boundary_ms": boundary_ms,
                "attempt_boundary_ms": boundary_ms + 14_400_000,
                "recorded_utc": "2026-08-04T00:00:00+00:00",
                "entry_mid": 100.0,
                "exit_mid": 101.0,
                "entry_exchange_ms": boundary_ms + 1_000,
                "exit_exchange_ms": boundary_ms + 14_401_000,
                "notional_usdt": 250.0,
                "fees_usdt": 0.25,
                "spread_usdt": 0.01,
                "slippage_usdt": 0.05,
                "impact_usdt": 0.025,
                "orders_transmitted": 0,
                "authenticated_calls": 0,
            }
            prospective.append_durable(runner.ledger_path, ledger)
        return make_test_runner(
            collector_root=runner.collector_root, shadow_root=shadow_root
        )

    def ledger_row(self, candidate: str, symbol: str, day: str, net: float) -> dict:
        return {
            "candidate_id": candidate,
            "symbol": symbol,
            "utc_day": day,
            "state": "SETTLED",
            "action": "LONG",
            "gross_usdt": net + 0.4,
            "cost_usdt": 0.4,
            "funding_usdt": 0.0,
            "net_usdt": net,
        }

    def gate(self, runner: ShadowRunner) -> dict:
        reconciliation = {
            "state": "PASS",
            "counts": {
                "actionable": 0,
                "settled": 0,
                "pending": 0,
                "terminal_invalid": 0,
            },
            "errors": [],
        }
        with mock.patch.object(
            prospective, "reconcile", return_value=reconciliation
        ):
            return prospective.promotion_decision(runner)

    def test_sample_is_incomplete_before_the_minimum(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            runner = self.runner_with_ledger(directory, [])
            progress = prospective.sample_progress(runner)
            self.assertFalse(progress["complete"])
            self.assertEqual(progress["valid_events_required"], 1_000)
            self.assertEqual(progress["operational_hours_required"], 72)

    def test_gate_reports_sample_incomplete_before_deciding(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            rows = [
                self.ledger_row("V1", "BTCUSDT" if index % 2 else "ETHUSDT", "2026-08-0" + str(1 + index % 3), 0.5)
                for index in range(120)
            ]
            runner = self.runner_with_ledger(directory, rows)
            gate = self.gate(runner)
            self.assertEqual(gate["verdict"], "SAMPLE_INCOMPLETE")
            self.assertTrue(gate["evaluations"]["V1"]["eligible"])

    def test_single_symbol_profit_is_not_promotable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            rows = [self.ledger_row("V2", "BTCUSDT", "2026-08-01", 0.5) for _ in range(120)]
            runner = self.runner_with_ledger(directory, rows)
            gate = self.gate(runner)
            self.assertFalse(gate["evaluations"]["V2"]["eligible"])
            self.assertFalse(gate["evaluations"]["V2"]["checks"]["not_one_symbol"])

    def test_losing_candidate_is_not_promotable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            rows = [
                self.ledger_row("V3", "BTCUSDT" if index % 2 else "SOLUSDT", "2026-08-0" + str(1 + index % 3), -0.3)
                for index in range(120)
            ]
            runner = self.runner_with_ledger(directory, rows)
            gate = self.gate(runner)
            self.assertFalse(gate["evaluations"]["V3"]["eligible"])
            self.assertFalse(gate["evaluations"]["V3"]["checks"]["net_positive"])

    def test_at_most_one_candidate_is_selected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            rows = []
            for candidate, net in (("V1", 0.5), ("V2", 0.9)):
                rows += [
                    self.ledger_row(candidate, "BTCUSDT" if index % 2 else "ETHUSDT", "2026-08-0" + str(1 + index % 3), net)
                    for index in range(120)
                ]
            runner = self.runner_with_ledger(directory, rows)
            gate = self.gate(runner)
            self.assertEqual(gate["selected_candidate"], "V2")


class SafetySurfaceTests(unittest.TestCase):
    def test_prospective_module_has_no_network_or_order_surface(self) -> None:
        from b27flow.reader import network_and_order_free_report

        report = network_and_order_free_report()
        self.assertTrue(report["clean"], report["findings"])

    def test_runner_exposes_no_transmission_method(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            runner = make_test_runner(
                collector_root=Path(directory) / "collector",
                shadow_root=Path(directory) / "shadow",
            )
            verbs = ("send", "submit", "transmit", "place", "cancel", "order", "auth", "sign")
            offenders = [
                name
                for name in dir(runner)
                if not name.startswith("_")
                and callable(getattr(runner, name))
                and any(verb in name.lower() for verb in verbs)
            ]
            self.assertEqual(offenders, [])

    def test_demo_promotion_requires_explicit_authorization(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            runner = make_test_runner(
                collector_root=Path(directory) / "collector",
                shadow_root=Path(directory) / "shadow",
            )
            gate = prospective.promotion_decision(runner)
            self.assertIn("human authorization", " ".join(gate["demo_requires"]))


if __name__ == "__main__":
    unittest.main()
