from __future__ import annotations

import json
import tempfile
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

from b20bot.cli import build_parser
from b20bot.dashboard import DashboardServer
from b20bot.engine import B20Engine
from b20bot.service import (
    STARTUP_NAME, TASK_NAME, install_service, request_stop,
    start_background, status_snapshot)
from b20bot.storage import CriticalEvidence


class FakePublicRest:
    def __init__(self, now):
        self.now = int(now)

    def klines(self, symbol, interval, *, limit):
        step = {
            "1m": 60_000, "5m": 300_000, "15m": 900_000,
            "1h": 3_600_000, "4h": 14_400_000}[interval]
        rows = []
        for index in range(12):
            opened = self.now - (11 - index) * step
            base = 100 + index
            rows.append([
                opened, str(base), str(base + 2), str(base - 1),
                str(base + 1), "100", opened + step - 1,
                "10000", 20, "60", "0", "0"])
        return rows

    def open_interest(self, symbol):
        return {"symbol": symbol, "openInterest": "100000",
                "time": self.now}

    def premium_index(self, symbol):
        return {
            "symbol": symbol, "markPrice": "112",
            "indexPrice": "111.9", "lastFundingRate": "0.0001",
            "nextFundingTime": self.now + 28_800_000,
            "time": self.now}


class FakeDemoAdapter:
    def preflight(self, local_positions):
        return {
            "status": "PASS",
            "eligible_symbols": ["BTCUSDT", "ETHUSDT"],
            "clock_offset_ms": 0, "equity_demo": "5000",
            "reconciliation": {
                "status": "PASS", "unknown_orders": 0,
                "foreign_positions": 0, "position_mismatches": [],
                "open_orders": 0, "exchange_positions": 0,
                "local_positions": len(local_positions)},
            "host": "DEMO"}


class FakeStream:
    streams = ["public"]

    def close(self):
        return None


class TestDashboardAndEngine(unittest.TestCase):
    def test_dashboard_local_apis(self):
        server = DashboardServer(
            "127.0.0.1", 0,
            status_provider=lambda: {"state": "RUNNING"},
            rankings_provider=lambda: [{"symbol": "BTCUSDT"}],
            alerts_provider=lambda: [])
        server.start()
        try:
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{server.port}/api/status",
                    timeout=3) as response:
                self.assertEqual(
                    json.loads(response.read())["state"], "RUNNING")
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{server.port}/health",
                    timeout=3) as response:
                self.assertEqual(json.loads(response.read())["status"], "ok")
        finally:
            server.stop()

    def test_end_to_end_shadow_cycle_ranks_entire_scout(self):
        now = 1_800_000_000_000
        with tempfile.TemporaryDirectory() as tmp:
            engine = B20Engine(
                root=Path(tmp), public_rest=FakePublicRest(now),
                stream=FakeStream(), demo_adapter=FakeDemoAdapter(),
                process_probe=lambda: ["B13_DEMO72"],
                now_ms=lambda: now, sleep=lambda _: None)
            engine.dashboard = DashboardServer(
                "127.0.0.1", 0,
                status_provider=engine.status,
                rankings_provider=engine.store.latest_rankings,
                alerts_provider=engine.alerts.latest)
            try:
                result = engine.run(
                    request_demo=True, max_cycles=1,
                    connect_stream=False)
                rankings = engine.store.latest_rankings()
                self.assertEqual(result["mode"], "SHADOW")
                self.assertEqual(result["state"], "STOPPED")
                self.assertEqual(
                    result["preflight_classification"],
                    "ACCOUNT_BUSY_SHADOW_ONLY")
                self.assertEqual(
                    len(rankings),
                    len(engine.config["universe"]["seed"]))
                self.assertIn(
                    "BTCUSDT", {row["symbol"] for row in rankings})
                self.assertIn(
                    "ETHUSDT", {row["symbol"] for row in rankings})
                self.assertEqual(
                    result["decisions"] + result["abstentions"],
                    len(rankings))
                self.assertEqual(
                    engine.store.health()["counts"]["features"],
                    len(engine.config["universe"]["seed"]))
            finally:
                engine.close()

    def test_engine_restores_anchored_runtime_checkpoint(self):
        now = 1_800_000_000_000
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            evidence = CriticalEvidence(root)
            evidence.append("PREVIOUS_RUN", {"status": "PASS"})
            evidence.write_checkpoint({
                "state": "STOPPED", "mode": "SHADOW",
                "cycles": 7, "events": 123,
                "last_cycle_ms": now - 1_000,
                "regime": "EXPANSION",
                "core": ["BTCUSDT", "ETHUSDT"],
                "reconnects": 2, "reconciliation": "PASS",
                "equity": 4_900, "initial_equity": 5_000,
                "peak_equity": 5_100,
                "day_start_equity": 4_950,
                "risk_day_id": now // 86_400_000})
            engine = B20Engine(
                root=root, public_rest=FakePublicRest(now),
                stream=FakeStream(), demo_adapter=FakeDemoAdapter(),
                process_probe=lambda: ["B13_DEMO72"],
                now_ms=lambda: now, sleep=lambda _: None)
            try:
                self.assertEqual(engine.cycles, 7)
                self.assertEqual(engine.events, 123)
                self.assertEqual(engine.reconnects, 2)
                self.assertEqual(engine.initial_equity, 5_000)
                self.assertEqual(engine.risk.peak_equity, 5_100)
            finally:
                engine.close()


class TestCliAndService(unittest.TestCase):
    def test_cli_has_required_commands(self):
        parser = build_parser()
        commands = next(
            action for action in parser._actions
            if action.dest == "command").choices
        required = {
            "preflight", "start", "status", "reconcile", "stop",
            "install-service", "uninstall-service"}
        self.assertTrue(required.issubset(commands))

    def test_status_and_stop_are_external_runtime_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = request_stop(root)
            self.assertEqual(result["status"], "STOP_REQUESTED")
            self.assertTrue((root / "stop.request").is_file())
            self.assertTrue((root / "supervisor.stop").is_file())
            status = status_snapshot(root)
            self.assertEqual(status["ranked_symbols"], 0)
            self.assertFalse(
                status["profitable_strategy_demonstrated"])

    def test_background_start_is_idempotent_for_live_supervisor(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "supervisor.json").write_text(
                json.dumps({
                    "status": "RUNNING", "pid": 321,
                    "mode_requested": "DEMO"}),
                encoding="utf-8")
            launcher = mock.Mock()
            with mock.patch(
                    "b20bot.service._pid_alive",
                    return_value=True):
                result = start_background(
                    root=root, popen=launcher)
            self.assertEqual(result["status"], "ALREADY_RUNNING")
            self.assertEqual(result["pid"], 321)
            launcher.assert_not_called()

    def test_scheduled_task_install_is_bounded(self):
        completed = mock.Mock(returncode=0, stdout="ok", stderr="")
        runner = mock.Mock(return_value=completed)
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch("b20bot.service.os.name", "nt"):
                result = install_service(
                    root=Path(tmp), run=runner)
        self.assertEqual(result["status"], "INSTALLED_AND_STARTED")
        self.assertEqual(result["task"], TASK_NAME)
        first = runner.call_args_list[0].args[0]
        self.assertEqual(first[:3], [
            "schtasks", "/Create", "/TN"])
        self.assertIn(TASK_NAME, first)

    def test_access_denied_uses_user_startup_fallback(self):
        denied = mock.Mock(
            returncode=1, stdout="", stderr="Access denied")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with mock.patch("b20bot.service.os.name", "nt"), \
                    mock.patch.dict(
                        "b20bot.service.os.environ",
                        {"APPDATA": str(root / "appdata")}), \
                    mock.patch(
                        "b20bot.service.start_background",
                        return_value={"pid": 123}):
                result = install_service(root=root, run=denied)
            startup = (
                root / "appdata" / "Microsoft" / "Windows"
                / "Start Menu" / "Programs" / "Startup"
                / STARTUP_NAME)
            self.assertTrue(startup.is_file())
            self.assertEqual(
                result["status"],
                "STARTUP_FALLBACK_INSTALLED_AND_STARTED")
            self.assertEqual(result["background_pid"], 123)


if __name__ == "__main__":
    unittest.main()
