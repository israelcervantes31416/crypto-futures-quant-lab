"""Adversarial focal tests for the B27.2R prospective integrity repair."""

from __future__ import annotations

import json
import importlib
import re
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from b27flow import prospective
from b27flow.__main__ import (
    _read_optional_json,
    classify_shadow_authority,
    next_automatic_action,
)
from tests.test_b27_2_prospective_shadow import (
    BOUNDARY_MS,
    EXIT_MS,
    TEST_COMMIT,
    make_test_runner,
    row,
    window_rows,
    write_segment,
)


def clean(row_value: dict) -> dict:
    return {
        key: value
        for key, value in row_value.items()
        if not key.startswith("_")
    }


def append_valid_decision(
    runner: prospective.ShadowRunner,
    *,
    candidate: str,
    symbol: str,
    boundary_ms: int,
    action: str = "FLAT",
) -> dict:
    identity = prospective.decision_id(candidate, symbol, boundary_ms)
    features = {
        "imbalance": 0.1,
        "signed_notional": 100.0,
        "depth_imbalance": 0.1,
        "pressure_to_capacity": 0.1,
        "relative_spread": 0.00004,
        "volatility": 0.0004,
        "trades_in_window": 100,
    }
    thresholds = {
        item["candidate_id"]: item["threshold"]
        for item in runner.frozen["candidates"]
    }
    if candidate == "V1":
        score = features["imbalance"]
    elif candidate == "V2":
        score = features["pressure_to_capacity"]
    else:
        score = features["imbalance"] * (
            features["volatility"]
            / (features["volatility"] + features["relative_spread"])
        )
    value = {
        "schema": prospective.JOURNAL_SCHEMA,
        "campaign_id": runner.epoch["campaign_id"],
        "epoch_sha256": runner.epoch["_sha256"],
        "frozen_sha256": runner.frozen["_sha256"],
        "decision_id": identity,
        "market_event_id": prospective.market_event_id(symbol, boundary_ms),
        "candidate_id": candidate,
        "symbol": symbol,
        "boundary_ms": boundary_ms,
        "action": action,
        "score": score,
        "threshold": thresholds[candidate],
        "abstention_reason": (
            "SCORE_BELOW_THRESHOLD" if action == "FLAT" else None
        ),
        "event_valid": True,
        "features": features,
        "feature_reference": {
            "book_exchange_time_ms": boundary_ms - 100,
            "depth_exchange_time_ms": boundary_ms - 90,
        },
        "entry_reference": {
            "mid": 100.0,
            "relative_spread": 0.00004,
            "exchange_time_ms": boundary_ms + 1_000,
        },
        "exit_reference_due_ms": boundary_ms + 14_400_000,
        "funding_state": None,
    }
    prospective.append_durable(runner.journal_path, value)
    return value


class CausalEpochTests(unittest.TestCase):
    def test_same_second_post_boundary_book_cannot_replace_pre_boundary(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rows = window_rows(
                "BTCUSDT",
                BOUNDARY_MS,
                buy_notional=400_000.0,
                sell_notional=100_000.0,
            )
            rows.extend(
                [
                    row(
                        "bookTicker",
                        "BTCUSDT",
                        BOUNDARY_MS - 100,
                        {"b": "62999.0", "a": "63001.0"},
                    ),
                    row(
                        "bookTicker",
                        "BTCUSDT",
                        BOUNDARY_MS + 100,
                        {"b": "99998.0", "a": "100000.0"},
                    ),
                ]
            )
            collector = root / "collector"
            write_segment(collector, rows)
            runner = make_test_runner(
                collector_root=collector, shadow_root=root / "shadow"
            )
            runner.symbols = ("BTCUSDT",)
            runner.run_boundary(BOUNDARY_MS)
            snapshot = prospective.read_jsonl(runner.snapshot_path)[0]
            self.assertEqual(
                snapshot["feature_reference"]["exchange_time_ms"],
                BOUNDARY_MS - 100,
            )
            self.assertAlmostEqual(
                snapshot["feature_reference"]["mid"], 63_000.0
            )

    def test_duplicate_collector_line_is_counted_once(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rows = window_rows(
                "BTCUSDT",
                BOUNDARY_MS,
                buy_notional=400_000.0,
                sell_notional=100_000.0,
            )
            duplicate = dict(
                next(
                    value
                    for value in rows
                    if value["payload"]["e"] == "aggTrade"
                )
            )
            collector = root / "collector"
            write_segment(collector, rows + [duplicate])
            runner = make_test_runner(
                collector_root=collector, shadow_root=root / "shadow"
            )
            runner.symbols = ("BTCUSDT",)
            runner.run_boundary(BOUNDARY_MS)
            journal = prospective.read_jsonl(runner.journal_path)
            v1 = next(value for value in journal if value["candidate_id"] == "V1")
            self.assertAlmostEqual(v1["score"], 0.6, places=6)

    def test_restart_overlap_with_new_receive_metadata_is_counted_once(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rows = window_rows(
                "BTCUSDT",
                BOUNDARY_MS,
                buy_notional=400_000.0,
                sell_notional=100_000.0,
            )
            duplicate = json.loads(
                json.dumps(
                    next(
                        value
                        for value in rows
                        if value["payload"]["e"] == "aggTrade"
                    )
                )
            )
            duplicate["receive_time_ns"] += 100_000_000_000
            duplicate["latency_ms"] += 100_000.0
            collector = root / "collector"
            write_segment(collector, rows + [duplicate])
            runner = make_test_runner(
                collector_root=collector, shadow_root=root / "shadow"
            )
            runner.symbols = ("BTCUSDT",)
            runner.run_boundary(BOUNDARY_MS)
            journal = prospective.read_jsonl(runner.journal_path)
            v1 = next(value for value in journal if value["candidate_id"] == "V1")
            self.assertTrue(v1["event_valid"])
            self.assertAlmostEqual(v1["score"], 0.6, places=6)
            self.assertEqual(
                v1["data_quality"]["collector_integrity_error_count"], 0
            )

    def test_same_event_id_with_different_exchange_payload_is_invalid(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rows = window_rows(
                "BTCUSDT",
                BOUNDARY_MS,
                buy_notional=400_000.0,
                sell_notional=100_000.0,
            )
            duplicate = json.loads(
                json.dumps(
                    next(
                        value
                        for value in rows
                        if value["payload"]["e"] == "aggTrade"
                    )
                )
            )
            duplicate["payload"]["q"] = "999.0"
            collector = root / "collector"
            write_segment(collector, rows + [duplicate])
            runner = make_test_runner(
                collector_root=collector, shadow_root=root / "shadow"
            )
            runner.symbols = ("BTCUSDT",)
            runner.run_boundary(BOUNDARY_MS)
            journal = prospective.read_jsonl(runner.journal_path)
            v1 = next(value for value in journal if value["candidate_id"] == "V1")
            self.assertFalse(v1["event_valid"])
            self.assertEqual(
                v1["abstention_reason"],
                "CONFLICTING_DUPLICATE_COLLECTOR_EVENT",
            )
            self.assertEqual(
                v1["data_quality"]["collector_integrity_error_count"], 1
            )
            self.assertRegex(
                v1["data_quality"]["collector_integrity_errors"][0],
                r"\.jsonl\.gz:.*: conflicting collector event_id",
            )

    def test_reused_transport_id_at_new_exchange_time_is_distinct(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            collector = root / "collector"
            first = row(
                "premiumIndexRest",
                "BTCUSDT",
                BOUNDARY_MS - 2_000,
                {
                    "lastFundingRate": "0.0001",
                    "nextFundingTime": BOUNDARY_MS + 3_600_000,
                },
            )
            second = row(
                "premiumIndexRest",
                "BTCUSDT",
                BOUNDARY_MS - 1_000,
                {
                    "lastFundingRate": "0.0002",
                    "nextFundingTime": BOUNDARY_MS + 3_600_000,
                },
            )
            second["event_id"] = first["event_id"]
            write_segment(collector, [first, second])
            data = prospective.scan_window(
                collector,
                ("BTCUSDT",),
                BOUNDARY_MS - 3_000,
                BOUNDARY_MS,
            )
            self.assertEqual(data.collector_integrity_error_count, 0)
            self.assertEqual(
                sorted(data.premium["BTCUSDT"]),
                [BOUNDARY_MS - 2_000, BOUNDARY_MS - 1_000],
            )

    def test_pre_epoch_decision_is_mechanically_refused(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runner = make_test_runner(
                collector_root=root / "collector",
                shadow_root=root / "shadow",
            )
            with self.assertRaisesRegex(
                prospective.B27ShadowError, "precedes immutable"
            ):
                runner.run_boundary(BOUNDARY_MS - prospective.QUARTER_MS)

    def test_backfill_is_bounded_by_current_epoch(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            collector = root / "collector"
            write_segment(
                collector,
                window_rows(
                    "BTCUSDT",
                    BOUNDARY_MS,
                    buy_notional=400_000.0,
                    sell_notional=100_000.0,
                ),
            )
            runner = make_test_runner(
                collector_root=collector, shadow_root=root / "shadow"
            )
            runner.symbols = ("BTCUSDT",)
            processed = runner.recover_missed(
                now_ms=BOUNDARY_MS + prospective.QUARTER_MS + 5_000
            )
            self.assertEqual(processed, 2)
            boundaries = [
                int(value["boundary_ms"])
                for value in prospective.read_jsonl(runner.journal_path)
            ]
            self.assertGreaterEqual(min(boundaries), BOUNDARY_MS)

    def test_epoch_is_immutable_and_build_mismatch_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            prospective.create_epoch(
                root / "shadow",
                root / "collector",
                prospective_start_ms=BOUNDARY_MS,
                code_commit=TEST_COMMIT,
                collector_commit=TEST_COMMIT,
            )
            with self.assertRaisesRegex(
                prospective.B27ShadowError, "repaired code"
            ):
                prospective.load_epoch(
                    root / "shadow",
                    expected_code_commit="b" * 40,
                )

    def test_collector_build_reads_byte_locked_windows_lock(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            lock_path = root / "collector.lock"
            lock_path.write_text(
                json.dumps(
                    {
                        "schema": "b26-collector-lock-v1",
                        "collector_commit": TEST_COMMIT,
                    }
                ),
                encoding="utf-8",
            )
            with mock.patch.object(
                prospective,
                "read_json_strict",
                side_effect=PermissionError("byte zero is locked"),
            ):
                self.assertEqual(
                    prospective.collector_build(root), TEST_COMMIT
                )


class DurableAuthorityTests(unittest.TestCase):
    def runner_with_one_boundary(
        self, directory: str
    ) -> prospective.ShadowRunner:
        root = Path(directory)
        collector = root / "collector"
        write_segment(
            collector,
            window_rows(
                "BTCUSDT",
                BOUNDARY_MS,
                buy_notional=400_000.0,
                sell_notional=100_000.0,
            ),
        )
        runner = make_test_runner(
            collector_root=collector, shadow_root=root / "shadow"
        )
        runner.symbols = ("BTCUSDT",)
        runner.run_boundary(BOUNDARY_MS)
        return runner

    def test_duplicate_decision_id_fails_with_exact_authority(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            runner = self.runner_with_one_boundary(directory)
            first = clean(prospective.read_jsonl(runner.journal_path)[0])
            prospective.append_durable(runner.journal_path, first)
            with self.assertRaisesRegex(
                prospective.B27ShadowError, "duplicate decision ID"
            ):
                prospective.ShadowRunner(
                    collector_root=runner.collector_root,
                    shadow_root=runner.shadow_root,
                    enforce_build=False,
                )

    def test_complete_state_moves_to_hashed_quarantine_without_rewrite(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shadow = root / "b27_shadow"
            shadow.mkdir()
            journal = shadow / prospective.JOURNAL_NAME
            journal.write_bytes(b'{"legacy":true}\n')
            original_hash = prospective.file_sha256(journal)
            manifest = prospective.quarantine_shadow(
                shadow,
                reason="pre-repair semantics cannot prove validity",
                build=TEST_COMMIT,
                quarantine_parent=root / "quarantine",
            )
            target = Path(manifest["quarantine_path"])
            self.assertFalse(shadow.exists())
            self.assertEqual(
                prospective.file_sha256(target / prospective.JOURNAL_NAME),
                original_hash,
            )
            self.assertTrue(manifest["complete_directory_moved"])
            self.assertFalse(manifest["records_edited_in_place"])

    def test_conflicting_duplicate_snapshot_fails(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            runner = self.runner_with_one_boundary(directory)
            duplicate = clean(
                prospective.read_jsonl(runner.snapshot_path)[0]
            )
            duplicate["execution_reference"]["mid"] += 1.0
            prospective.append_durable(runner.snapshot_path, duplicate)
            with self.assertRaisesRegex(
                prospective.B27ShadowError,
                "conflicting duplicate.*snapshot",
            ):
                prospective.ShadowRunner(
                    collector_root=runner.collector_root,
                    shadow_root=runner.shadow_root,
                    enforce_build=False,
                )

    def test_journal_cannot_reinterpret_frozen_score_or_action(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            runner = self.runner_with_one_boundary(directory)
            rows = [
                clean(value)
                for value in prospective.read_jsonl(runner.journal_path)
            ]
            rows[0]["score"] += 1.0
            runner.journal_path.write_bytes(
                b"".join(
                    prospective.canonical_json_bytes(value)
                    for value in rows
                )
            )
            with self.assertRaisesRegex(
                prospective.B27ShadowError,
                "frozen score recomputation mismatch",
            ):
                prospective.ShadowRunner(
                    collector_root=runner.collector_root,
                    shadow_root=runner.shadow_root,
                    enforce_build=False,
                )

    def test_truncated_authoritative_jsonl_is_never_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runner = make_test_runner(
                collector_root=root / "collector",
                shadow_root=root / "shadow",
            )
            runner.journal_path.write_bytes(b'{"schema":"broken"')
            with self.assertRaisesRegex(
                prospective.B27ShadowError,
                rf"{re.escape(str(runner.journal_path))}:1: truncated",
            ):
                prospective.ShadowRunner(
                    collector_root=runner.collector_root,
                    shadow_root=runner.shadow_root,
                    enforce_build=False,
                )

    def test_malformed_authoritative_jsonl_reports_exact_line(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runner = make_test_runner(
                collector_root=root / "collector",
                shadow_root=root / "shadow",
            )
            runner.snapshot_path.write_bytes(b'{"not": valid json}\n')
            with self.assertRaisesRegex(
                prospective.B27ShadowError,
                rf"{re.escape(str(runner.snapshot_path))}:1: malformed",
            ):
                prospective.ShadowRunner(
                    collector_root=runner.collector_root,
                    shadow_root=runner.shadow_root,
                    enforce_build=False,
                )


class MissingExitAndReconciliationTests(unittest.TestCase):
    def actionable_without_exit(
        self, directory: str
    ) -> prospective.ShadowRunner:
        root = Path(directory)
        collector = root / "collector"
        write_segment(
            collector,
            window_rows(
                "BTCUSDT",
                BOUNDARY_MS,
                buy_notional=400_000.0,
                sell_notional=100_000.0,
            ),
        )
        runner = make_test_runner(
            collector_root=collector, shadow_root=root / "shadow"
        )
        runner.symbols = ("BTCUSDT",)
        runner.run_boundary(BOUNDARY_MS)
        return runner

    def test_missing_exit_remains_retryable_and_not_terminal(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            runner = self.actionable_without_exit(directory)
            runner.settle_due(EXIT_MS)
            runner.settle_due(EXIT_MS + prospective.QUARTER_MS)
            current = prospective.ledger_current(
                prospective.load_ledger(
                    runner.ledger_path, runner.epoch
                )
            )
            self.assertEqual(
                current[next(iter(current))]["state"],
                "RETRYABLE_MISSING_EXIT",
            )
            self.assertNotIn(
                current[next(iter(current))]["state"],
                prospective.TERMINAL_LEDGER_STATES,
            )

    def test_missing_exit_becomes_terminal_invalid_after_window(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            runner = self.actionable_without_exit(directory)
            runner.settle_due(
                EXIT_MS
                + prospective.MISSING_EXIT_RECOVERY_WINDOW_MS
                + prospective.QUARTER_MS
            )
            current = prospective.ledger_current(
                prospective.load_ledger(
                    runner.ledger_path, runner.epoch
                )
            )
            self.assertEqual(
                current[next(iter(current))]["state"],
                "TERMINAL_INVALID_DATA",
            )

    def test_terminal_invalid_outcome_blocks_promotion(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            runner = self.actionable_without_exit(directory)
            runner.settle_due(
                EXIT_MS
                + prospective.MISSING_EXIT_RECOVERY_WINDOW_MS
                + prospective.QUARTER_MS
            )
            completed = prospective.sample_progress(runner)
            completed.update(
                {
                    "complete": True,
                    "latest_boundary_ms": EXIT_MS
                    + prospective.MISSING_EXIT_RECOVERY_WINDOW_MS,
                    "unique_valid_market_events": 1000,
                    "current_consecutive_operational_hours": 72.0,
                }
            )
            metrics = {
                "V1": {
                    "trades": 100,
                    "net_usdt": 10.0,
                    "profit_factor": 2.0,
                    "symbols": ["BTCUSDT", "ETHUSDT"],
                    "days": ["2026-08-01", "2026-08-02"],
                    "net_without_best_symbol": 2.0,
                    "net_without_best_day": 2.0,
                },
                "V2": {"trades": 0},
                "V3": {"trades": 0},
            }
            with (
                mock.patch.object(
                    prospective, "sample_progress", return_value=completed
                ),
                mock.patch.object(
                    prospective, "candidate_metrics", return_value=metrics
                ),
            ):
                gate = prospective.promotion_decision(runner)
            self.assertEqual(
                gate["verdict"], "PROMOTION_BLOCKED_INTEGRITY"
            )
            self.assertFalse(
                gate["evaluations"]["V1"]["checks"][
                    "no_terminal_invalid_outcome"
                ]
            )

    def settled_runner(self, directory: str) -> prospective.ShadowRunner:
        root = Path(directory)
        collector = root / "collector"
        write_segment(
            collector,
            window_rows(
                "BTCUSDT",
                BOUNDARY_MS,
                buy_notional=400_000.0,
                sell_notional=100_000.0,
                exit_mid=63_630.0,
            ),
        )
        runner = make_test_runner(
            collector_root=collector, shadow_root=root / "shadow"
        )
        runner.symbols = ("BTCUSDT",)
        runner.run_boundary(BOUNDARY_MS)
        runner.run_boundary(EXIT_MS)
        return runner

    def mutate_ledger(
        self,
        runner: prospective.ShadowRunner,
        mutator,
    ) -> prospective.ShadowRunner:
        rows = [
            clean(value)
            for value in prospective.read_jsonl(runner.ledger_path)
        ]
        settled = next(value for value in rows if value["state"] == "SETTLED")
        mutator(settled)
        runner.ledger_path.write_bytes(
            b"".join(prospective.canonical_json_bytes(value) for value in rows)
        )
        return prospective.ShadowRunner(
            collector_root=runner.collector_root,
            shadow_root=runner.shadow_root,
            enforce_build=False,
        )

    def test_journal_ledger_identity_mismatch_fails_reconciliation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            runner = self.settled_runner(directory)
            runner = self.mutate_ledger(
                runner,
                lambda value: value.__setitem__("symbol", "ETHUSDT"),
            )
            result = prospective.reconcile(runner)
            self.assertEqual(result["state"], "FAIL")
            self.assertTrue(
                any("symbol differs" in error for error in result["errors"])
            )

    def test_pnl_recomputation_mismatch_fails_reconciliation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            runner = self.settled_runner(directory)
            runner = self.mutate_ledger(
                runner,
                lambda value: value.__setitem__(
                    "net_usdt", value["net_usdt"] + 1.0
                ),
            )
            result = prospective.reconcile(runner)
            self.assertEqual(result["state"], "FAIL")
            self.assertTrue(
                any("net_usdt mismatch" in error for error in result["errors"])
            )


class SampleCoverageTests(unittest.TestCase):
    def test_consecutive_hours_break_on_missing_boundary(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runner = make_test_runner(
                collector_root=root / "collector",
                shadow_root=root / "shadow",
            )
            boundaries = [
                BOUNDARY_MS,
                BOUNDARY_MS + prospective.QUARTER_MS,
                BOUNDARY_MS + 2 * prospective.QUARTER_MS,
                BOUNDARY_MS + 4 * prospective.QUARTER_MS,
                BOUNDARY_MS + 5 * prospective.QUARTER_MS,
            ]
            for boundary in boundaries:
                for symbol in runner.symbols:
                    for candidate in runner.candidates:
                        append_valid_decision(
                            runner,
                            candidate=candidate,
                            symbol=symbol,
                            boundary_ms=boundary,
                        )
            restarted = prospective.ShadowRunner(
                collector_root=runner.collector_root,
                shadow_root=runner.shadow_root,
                enforce_build=False,
            )
            progress = prospective.sample_progress(restarted)
            self.assertAlmostEqual(
                progress["current_consecutive_operational_hours"], 0.25
            )
            self.assertAlmostEqual(
                progress["total_observed_span_hours"], 1.25
            )

    def test_three_candidates_count_as_one_market_event(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runner = make_test_runner(
                collector_root=root / "collector",
                shadow_root=root / "shadow",
            )
            for candidate in runner.candidates:
                append_valid_decision(
                    runner,
                    candidate=candidate,
                    symbol="BTCUSDT",
                    boundary_ms=BOUNDARY_MS,
                )
            restarted = prospective.ShadowRunner(
                collector_root=runner.collector_root,
                shadow_root=runner.shadow_root,
                enforce_build=False,
            )
            progress = prospective.sample_progress(restarted)
            self.assertEqual(progress["unique_valid_market_events"], 1)
            self.assertEqual(progress["candidate_evaluations"], 3)


class ProcessAuthorityTests(unittest.TestCase):
    def authorities(self):
        now = datetime(2026, 8, 3, 12, 0, tzinfo=timezone.utc)
        epoch = {
            "campaign_id": "B27.2R-test",
            "_sha256": "e" * 64,
            "frozen_candidates_sha256": prospective.FROZEN_SHA256,
            "repaired_code_commit": TEST_COMMIT,
            "collector_build": TEST_COMMIT,
        }
        heartbeat = {
            "pid": 10,
            "campaign_id": epoch["campaign_id"],
            "epoch_sha256": epoch["_sha256"],
            "frozen_sha256": epoch["frozen_candidates_sha256"],
            "code_commit": TEST_COMMIT,
            "collector_build": TEST_COMMIT,
            "recorded_utc": now.isoformat(),
            "state": "RUNNING",
        }
        lock = {
            key: heartbeat[key]
            for key in (
                "pid",
                "campaign_id",
                "epoch_sha256",
                "frozen_sha256",
                "code_commit",
                "collector_build",
            )
        }
        return now, epoch, heartbeat, lock

    def test_status_reads_live_kernel_locked_shadow_authority(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            lock_path = Path(directory) / prospective.LOCK_NAME
            lock_path.write_text(
                json.dumps(
                    {
                        "schema": "b27-2r-shadow-lock-v1",
                        "pid": 10,
                        "campaign_id": "B27.2R-test",
                    }
                ),
                encoding="utf-8",
            )
            with mock.patch.object(
                prospective,
                "read_json_strict",
                side_effect=PermissionError("byte zero is locked"),
            ):
                payload, error = _read_optional_json(
                    lock_path, kernel_locked=True
                )
            self.assertIsNone(error)
            self.assertEqual(payload["pid"], 10)

    def classify(self, processes, heartbeat, lock, **overrides):
        now, epoch, _heartbeat, _lock = self.authorities()
        return classify_shadow_authority(
            processes=processes,
            heartbeat=heartbeat,
            heartbeat_error=None,
            lock=lock,
            lock_error=None,
            epoch=overrides.get("epoch", epoch),
            head=overrides.get("head", TEST_COMMIT),
            collector_commit=overrides.get(
                "collector_commit", TEST_COMMIT
            ),
            now=overrides.get("now", now),
        )

    def test_zero_one_and_two_shadow_writers(self) -> None:
        now, _epoch, heartbeat, lock = self.authorities()
        zero = self.classify([], heartbeat, lock)
        one = self.classify([{"ProcessId": 10}], heartbeat, lock)
        two = self.classify(
            [{"ProcessId": 10}, {"ProcessId": 11}], heartbeat, lock
        )
        self.assertFalse(zero["running"])
        self.assertTrue(one["running"])
        self.assertEqual(two["state"], "ERROR_MULTIPLE_WRITERS")

    def test_stale_heartbeat_and_process_absence_are_distinct(self) -> None:
        now, _epoch, heartbeat, lock = self.authorities()
        stale = self.classify(
            [{"ProcessId": 10}],
            heartbeat,
            lock,
            now=now + timedelta(seconds=1_201),
        )
        absent = self.classify([], heartbeat, lock)
        self.assertEqual(stale["state"], "ERROR_HEARTBEAT_STALE")
        self.assertEqual(absent["state"], "ERROR_NOT_RUNNING")

    def test_build_or_epoch_mismatch_is_not_running(self) -> None:
        _now, _epoch, heartbeat, lock = self.authorities()
        heartbeat["code_commit"] = "b" * 40
        result = self.classify([{"ProcessId": 10}], heartbeat, lock)
        self.assertEqual(result["state"], "ERROR_AUTHORITY_MISMATCH")
        self.assertTrue(
            any("code_commit mismatch" in error for error in result["errors"])
        )

    def test_next_action_never_says_collect_when_shadow_is_stopped(self) -> None:
        payload = {
            "collector": {"seconds_since_last_write": 1.0},
            "collector_writer_count": 1,
            "shadow": {
                "writer_count": 0,
                "running": False,
            },
            "epoch_state": "PASS",
            "frozen_hash_state": "PASS",
            "integrity": {"state": "PASS"},
            "reconciliation": {"state": "PENDING"},
            "sample": {
                "complete": False,
                "valid_events_required": 1000,
                "unique_valid_market_events": 10,
                "operational_hours_required": 72,
                "current_consecutive_operational_hours": 1,
            },
            "terminal_decision": None,
        }
        action = next_automatic_action(payload)
        self.assertIn("start the shadow", action)
        self.assertNotIn("keep repaired shadow running", action)


class ExactlyOnceDecisionTests(unittest.TestCase):
    def terminal_evaluation(
        self, runner: prospective.ShadowRunner, verdict: str
    ) -> dict:
        sample = prospective.sample_progress(runner)
        sample.update(
            {
                "complete": True,
                "unique_valid_market_events": 1000,
                "candidate_evaluations": 3000,
                "actionable_decisions": 0,
                "settled_round_trips": 0,
                "pending_outcomes": 0,
                "invalid_outcomes": 0,
                "current_consecutive_operational_hours": 72.0,
            }
        )
        return {
            "verdict": verdict,
            "selected_candidate": None,
            "cutoff_boundary_ms": BOUNDARY_MS,
            "sample": sample,
            "reconciliation": {
                "state": "PASS",
                "counts": {
                    "actionable": 0,
                    "settled": 0,
                    "pending": 0,
                    "terminal_invalid": 0,
                },
                "errors": [],
            },
            "metrics": {
                candidate: {"trades": 0} for candidate in runner.candidates
            },
            "evaluations": {
                candidate: {"eligible": False}
                for candidate in runner.candidates
            },
        }

    def test_second_decide_returns_immutable_original_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runner = make_test_runner(
                collector_root=root / "collector",
                shadow_root=root / "shadow",
            )
            first_evaluation = self.terminal_evaluation(
                runner, "B27_2_ECONOMIC_NO_PASS"
            )
            with mock.patch.object(
                prospective,
                "promotion_decision",
                return_value=first_evaluation,
            ):
                first = prospective.decide_once(runner)
            original_bytes = runner.final_decision_path.read_bytes()
            changed = self.terminal_evaluation(
                runner, "CANDIDATE_ELIGIBLE_FOR_DEMO"
            )
            changed["selected_candidate"] = "V1"
            with mock.patch.object(
                prospective, "promotion_decision", return_value=changed
            ):
                second = prospective.decide_once(runner)
            self.assertEqual(
                runner.final_decision_path.read_bytes(), original_bytes
            )
            self.assertEqual(second, first)
            self.assertEqual(second["verdict"], "B27_2_ECONOMIC_NO_PASS")


class RequirementMapTests(unittest.TestCase):
    def test_all_repair_requirements_resolve_to_real_tests(self) -> None:
        path = (
            Path(__file__).resolve().parents[1]
            / "docs/gates/b27/B27_2R_REQUIREMENT_TEST_MAP.json"
        )
        payload = json.loads(path.read_text(encoding="utf-8"))
        requirements = payload["requirements"]
        self.assertEqual(
            {item["id"] for item in requirements},
            {f"B27-2R-{index:03d}" for index in range(1, 19)},
        )
        for item in requirements:
            self.assertTrue(item["tests"], item["id"])
            for reference in item["tests"]:
                module_name, class_name, method_name = reference.rsplit(
                    ".", 2
                )
                module = importlib.import_module(module_name)
                suite = getattr(module, class_name)
                self.assertTrue(
                    callable(getattr(suite, method_name, None)), reference
                )


if __name__ == "__main__":
    unittest.main()
