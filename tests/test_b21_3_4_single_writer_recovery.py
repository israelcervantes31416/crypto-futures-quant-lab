"""B21.3.4 — kernel ownership, durable recovery and gap containment."""
from __future__ import annotations

import hashlib
import gzip
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from b21_3bot.accounting import CampaignBoundary
from b21_3bot.config import CONFIG_SHA256
from b21_3bot.market import Kline
from b21_3bot.runtime import Runtime, _kline_to_row
from b21_3bot.safety import AccountBusy, ProcessLock
from b21_3bot.scheduler import (
    M15_MS, ClosedBarGap, ClosedBarScheduler)
from b21_3bot.state import GENESIS_HASH, Journal, StateError


class KernelOwnershipTests(unittest.TestCase):
    def test_owner_identity_and_durable_lease_are_attributable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "engine.lock"
            lease = root / "engine.lease.json"
            lock = ProcessLock(
                path, lease_path=lease, role="engine",
                runtime_root=root, command=["python", "worker"])
            lock.acquire()
            try:
                lock.heartbeat(operational_state="RUNNING")
                inspected = ProcessLock.inspect(path, lease_path=lease)
                self.assertTrue(inspected["held"])
                self.assertTrue(inspected["identity_matches"])
                owner = inspected["lease"]
                for key in (
                        "lease_id", "pid", "process_started_ms", "acquired_ms",
                        "heartbeat_ms", "command", "runtime_root", "host"):
                    self.assertIn(key, owner)
                self.assertEqual(owner["operational_state"], "RUNNING")
            finally:
                lock.release()
            released = ProcessLock.inspect(path, lease_path=lease)
            self.assertFalse(released["held"])
            self.assertEqual(released["lease"]["state"], "RELEASED")

    def test_two_concurrent_start_attempts_have_one_starter(self):
        with tempfile.TemporaryDirectory() as directory:
            root = str(Path(directory))
            script = r"""
import json
import sys
import time
from pathlib import Path
import b21_3bot.service as service

root = Path(sys.argv[1])
spawned = False

class FakeProcess:
    returncode = None
    pid = 424242
    def poll(self):
        return None

def fake_popen(*_args, **_kwargs):
    global spawned
    spawned = True
    time.sleep(0.75)
    return FakeProcess()

def fake_status(*, root):
    running = spawned
    return {
        "supervisor_alive": running,
        "engine_alive": running,
        "classification": (
            service.CAMPAIGN_RUNNING if running else "STOPPED"),
        "single_writer": {
            "engine": {"held": False},
            "supervisor": {"held": False},
            "journal": {"held": False},
        },
    }

service._popen = fake_popen
service.status = fake_status
result = service.start(root=root)
print(json.dumps({"start": result["start"]}), flush=True)
"""
            first = subprocess.Popen(
                [sys.executable, "-c", script, root],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            second = subprocess.Popen(
                [sys.executable, "-c", script, root],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            out_a, err_a = first.communicate(timeout=15)
            out_b, err_b = second.communicate(timeout=15)
            self.assertEqual(first.returncode, 0, err_a)
            self.assertEqual(second.returncode, 0, err_b)
            values = [
                json.loads(out_a)["start"],
                json.loads(out_b)["start"],
            ]
            self.assertEqual(values.count("STARTED"), 1)
            self.assertEqual(values.count("START_REFUSED_IN_PROGRESS"), 1)

    def test_journal_session_refuses_a_second_process_writer(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            journal_path = root / "journal.jsonl"
            holder_script = r"""
import sys
import time
from pathlib import Path
from b21_3bot.state import Journal
journal = Journal(Path(sys.argv[1]))
journal.begin_writer_session()
print("HELD", flush=True)
time.sleep(1.5)
journal.append("SYSTEM", "holder-event", 1, {"writer": "holder"})
journal.close()
"""
            contender_script = r"""
import sys
from pathlib import Path
from b21_3bot.safety import AccountBusy
from b21_3bot.state import Journal
try:
    Journal(Path(sys.argv[1])).append(
        "SYSTEM", "contender-event", 2, {"writer": "contender"})
except AccountBusy:
    print("REFUSED", flush=True)
else:
    print("WRITTEN", flush=True)
"""
            holder = subprocess.Popen(
                [sys.executable, "-c", holder_script, str(journal_path)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            self.assertEqual(holder.stdout.readline().strip(), "HELD")
            contender = subprocess.run(
                [sys.executable, "-c", contender_script, str(journal_path)],
                capture_output=True, text=True, timeout=10)
            self.assertEqual(contender.returncode, 0, contender.stderr)
            self.assertEqual(contender.stdout.strip(), "REFUSED")
            _, holder_error = holder.communicate(timeout=10)
            self.assertEqual(holder.returncode, 0, holder_error)
            verified = Journal(journal_path).verify()
            self.assertEqual(verified["events"], 1)


class RecoveryTests(unittest.TestCase):
    @staticmethod
    def boundary_payload(campaign_id="CAMPAIGN-1"):
        return CampaignBoundary.seal(
            campaign_id=campaign_id,
            exchange_equity=4996.30112853,
            now_ms=1_785_250_728_313,
            after_probe="probe-1",
            probe_net_before=-1.34702063,
            probe_net_source="evidence").payload()

    def test_campaign_boundary_survives_missing_checkpoint(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime = Runtime(root=root)
            payload = self.boundary_payload()
            runtime.journal.append(
                "CAMPAIGN_BOUNDARY", "campaign-boundary-1",
                payload["sealed_at_ms"], payload)
            recovered = Runtime(root=root)
            recovered._restore_checkpoint(None)
            self.assertEqual(
                recovered.campaign_boundary.campaign_id, "CAMPAIGN-1")
            self.assertEqual(
                recovered.campaign_boundary.baseline_equity,
                4996.30112853)
            self.assertEqual(
                recovered.campaign_boundary_recovery["source"], "JOURNAL")
            recovered.journal.close()
            runtime.journal.close()

    def test_campaign_boundary_overrides_misaligned_checkpoint(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime = Runtime(root=root)
            payload = self.boundary_payload("CAMPAIGN-MISALIGNED")
            runtime.journal.append(
                "CAMPAIGN_BOUNDARY", "campaign-boundary-2",
                payload["sealed_at_ms"], payload)
            checkpoint = {
                "journal_sequence": 0,
                "journal_hash": GENESIS_HASH,
                "campaign_boundary": None,
            }
            recovered = Runtime(root=root)
            recovered._restore_checkpoint(checkpoint)
            self.assertEqual(
                recovered.campaign_boundary.campaign_id,
                "CAMPAIGN-MISALIGNED")
            self.assertTrue(
                recovered.campaign_boundary_recovery[
                    "economics_reset_at_boundary"])
            recovered.journal.close()
            runtime.journal.close()

    def test_large_gap_is_explicit_and_latest_slot_remains_due(self):
        scheduler = ClosedBarScheduler(maximum_catchup_slots=4)
        scheduler.last_completed_slot = 10 * M15_MS
        now = 20 * M15_MS + 5_000
        with self.assertRaises(ClosedBarGap) as caught:
            scheduler.due_slots(now)
        plan = caught.exception.plan
        self.assertEqual(plan.missing_slots, 10)
        evidence = scheduler.recover_gap(
            plan, verified_complete=True, recovered_ms=123)
        self.assertEqual(evidence["skipped_historical_decisions"], 9)
        self.assertEqual(
            scheduler.due_slots(now), [20 * M15_MS])

    def test_runtime_gap_recovery_emits_no_historical_decisions(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = Runtime(root=Path(directory), now_ms=lambda: 123456)
            runtime.scheduler.last_completed_slot = 10 * M15_MS
            with self.assertRaises(ClosedBarGap) as caught:
                runtime.scheduler.due_slots(20 * M15_MS + 5_000)
            runtime.seed_history = lambda force=False: {
                "status": "PASS", "source": "TEST_COMPLETE_HISTORY"}
            runtime._confirm_closed_slot = lambda slot: {
                "status": "PASS",
                "slot_ms": slot,
                "open_bars_used": False,
            }
            self.assertTrue(
                runtime._recover_closed_bar_gap(caught.exception))
            self.assertEqual(
                runtime.gap_recovery_state["historical_decisions_emitted"], 0)
            self.assertEqual(
                runtime.scheduler.due_slots(20 * M15_MS + 5_000),
                [20 * M15_MS])
            self.assertEqual(runtime.counters["decisions"], 0)
            runtime.journal.close()

    def test_cache_gap_falls_back_to_complete_recent_window(self):
        def rows(symbol, start, count):
            return [
                Kline(
                    symbol=symbol, interval="15m",
                    open_time_ms=start + index * M15_MS,
                    close_time_ms=start + (index + 1) * M15_MS - 1,
                    open=100.0, high=101.0, low=99.0, close=100.0,
                    volume=10.0, quote_volume=1000.0,
                    taker_buy_base=5.0, closed=True)
                for index in range(count)]

        with tempfile.TemporaryDirectory() as directory:
            now = 1_800_000_000_000
            root = Path(directory)
            runtime = Runtime(root=root, now_ms=lambda: now)
            old_start = now - 6_000 * M15_MS
            cached = {
                symbol: [_kline_to_row(row) for row in rows(
                    symbol, old_start, 2_977)]
                for symbol in ("BTCUSDT", "ETHUSDT")}
            with gzip.open(
                    runtime._history_path(), "wt", encoding="utf-8") as handle:
                json.dump({
                    "schema": "b21-3-history-cache-v1",
                    "config_sha256": CONFIG_SHA256,
                    "decision_time_ms": now - 1,
                    "histories": cached,
                }, handle)

            class Rest:
                historical_calls = 0

                def causal_backfill(self, symbol, interval, decision_time_ms,
                                    bars):
                    del interval, decision_time_ms, bars
                    # Deliberate hole after the old cache tail.
                    return rows(
                        symbol,
                        old_start + 3_100 * M15_MS,
                        100)

                @staticmethod
                def exchange_info():
                    return {"symbols": [
                        {"symbol": "BTCUSDT", "status": "TRADING"},
                        {"symbol": "ETHUSDT", "status": "TRADING"},
                    ]}

                def historical_15m(self, symbol, decision_time_ms, bars):
                    del decision_time_ms, bars
                    self.historical_calls += 1
                    return rows(
                        symbol, now - 3_072 * M15_MS, 3_072)

            rest = Rest()
            runtime.rest = rest
            result = runtime.seed_history()
            self.assertEqual(result["source"], "BINANCE_PUBLIC_REST")
            self.assertEqual(rest.historical_calls, 2)
            for symbol in ("BTCUSDT", "ETHUSDT"):
                values = list(runtime.market.klines_15m[symbol])
                self.assertTrue(all(
                    right.open_time_ms - left.open_time_ms == M15_MS
                    for left, right in zip(values, values[1:])))
            runtime.journal.close()

    def test_forensic_repair_refuses_a_running_runtime(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "journal.jsonl"
            path.write_bytes(b"not-used")
            engine = ProcessLock(
                root / "engine.lock",
                lease_path=root / "engine.lease.json",
                role="engine", runtime_root=root)
            engine.acquire()
            try:
                with self.assertRaisesRegex(
                        StateError, "engine.lock is held"):
                    Journal.repair_concurrent_chain(
                        path,
                        expected_sha256=hashlib.sha256(
                            path.read_bytes()).hexdigest(),
                        backup_path=root / "backup.jsonl",
                        evidence_path=root / "repair.json",
                        runtime_root=root)
            finally:
                engine.release()

    def test_partial_tail_is_not_silently_repaired(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "journal.jsonl"
            journal = Journal(path)
            journal.append("SYSTEM", "event-1", 1, {"ok": True})
            journal.close()
            with path.open("ab") as handle:
                handle.write(b'{"partial":')
            source_hash = hashlib.sha256(path.read_bytes()).hexdigest()
            with self.assertRaises(StateError):
                Journal.repair_concurrent_chain(
                    path, expected_sha256=source_hash,
                    backup_path=root / "backup.jsonl",
                    evidence_path=root / "repair.json",
                    runtime_root=root)
            self.assertFalse((root / "backup.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
