"""B21.3.1 — honest status projection (the P1 defect and its invariants).

After ``STOPPED_GRACEFULLY`` the persisted snapshot still contained
``authenticated_stream.connected=true``, ``listen_key_present=true``,
``order_transmission=true``, ``new_entries_allowed=true``, a dead pid and an
internal ``operational_state=RUNNING``.  The snapshot is legitimate history;
presenting it as the current operating state is not.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from b21_3bot.dashboard import required_view
from b21_3bot.service import status

NOW = 1_800_000_000_000
DEAD_PID = 999_000_111


def write_root(root: Path, *, state: dict,
               engine_pid: int | None = DEAD_PID,
               supervisor_pid: int | None = DEAD_PID) -> None:
    (root / "state.json").write_text(
        json.dumps(state), encoding="utf-8")
    if engine_pid is not None:
        (root / "engine.lock").write_text(
            json.dumps({"pid": engine_pid}), encoding="utf-8")
    if supervisor_pid is not None:
        (root / "supervisor.json").write_text(
            json.dumps({"pid": supervisor_pid}), encoding="utf-8")


def stopped_snapshot(*, heartbeat_ms: int = NOW - 600_000) -> dict:
    """Exactly the contradictory snapshot B21.3 left behind."""
    return {
        "state": "STOPPED",
        "operational_state": "RUNNING",
        "mode": "DEMO",
        "process": {"pid": 15188},
        "heartbeat_ms": heartbeat_ms,
        "authenticated_demo_host": "https://demo-fapi.binance.com",
        "order_transmission": True,
        "new_entries_allowed": True,
        "authenticated_stream": {
            "connected": True,
            "listen_key_present": True,
            "last_io_age_seconds": 4.0,
            "dropped_events": 0,
        },
        "market": {"heartbeat_ms": heartbeat_ms},
        "account": {
            "equity": "4998.49917965", "positions": 0,
            "normal_orders": 0, "algo_orders": 0,
            "unknown_positions": 0, "unknown_orders": 0,
            "reconciliation": "PASS",
            "protective_coverage": "PASS",
        },
        "economics": {"net_pnl": 0.0, "gross_pnl": 0.0},
        "clock": {"healthy": True},
        "universe": {"status": "PASS"},
        "decisions": 7, "abstentions": 7, "signals": 0,
        "decision_cycles": 7, "closed_bar_sync_cycles": 7,
        "last_decision_slot": NOW - 900_000,
        "regime": "BALANCED",
    }


class StoppedProjectionTests(unittest.TestCase):
    def _status(self, root: Path, *, alive=()):
        alive_set = set(alive)

        def fake_alive(pid):
            return int(pid) in alive_set

        with patch("b21_3bot.service.pid_alive", side_effect=fake_alive), \
                patch("b21_3bot.service.time.time_ns",
                      return_value=NOW * 1_000_000):
            return status(root=root)

    def test_stopped_never_advertises_any_capability(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_root(root, state=stopped_snapshot())
            result = self._status(root)
            capability = result["execution_capability"]
            self.assertFalse(capability["order_transmission"])
            self.assertFalse(capability["new_entries_allowed"])
            self.assertFalse(capability["authenticated_stream_connected"])
            self.assertFalse(capability["listen_key_active"])
            self.assertIsNone(capability["authenticated_host"])
            # legacy top-level fields must agree with the projection
            self.assertFalse(result["order_transmission"])
            self.assertFalse(result["new_entries_allowed"])
            self.assertFalse(result["listen_key_active"])
            self.assertIsNone(result["authenticated_host"])

    def test_stopped_reports_stopped_not_running(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_root(root, state=stopped_snapshot())
            result = self._status(root)
            self.assertEqual(result["current_operational_state"], "STOPPED")
            self.assertEqual(result["operational_state"], "STOPPED")
            self.assertNotIn("RUNNING", result["classification"])
            self.assertEqual(
                result["classification"], "B21_3_STOPPED_OR_STALE")

    def test_dead_pid_is_never_presented_as_current_process(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_root(root, state=stopped_snapshot())
            result = self._status(root)
            liveness = result["process_liveness"]
            self.assertIsNone(liveness["engine_pid"])
            self.assertIsNone(liveness["supervisor_pid"])
            self.assertFalse(liveness["engine_alive"])
            self.assertFalse(liveness["supervisor_alive"])
            self.assertEqual(liveness["engine_pid_at_snapshot"], DEAD_PID)
            self.assertEqual(
                result["last_known_state"]["process_pid_at_snapshot"], 15188)

    def test_historical_listen_key_is_not_an_active_stream(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_root(root, state=stopped_snapshot())
            result = self._status(root)
            historical = result["last_known_state"][
                "authenticated_stream_at_snapshot"]
            self.assertTrue(historical["listen_key_present"])
            self.assertTrue(historical["connected"])
            self.assertFalse(
                result["execution_capability"]["listen_key_active"])
            self.assertFalse(
                result["execution_capability"][
                    "authenticated_stream_connected"])

    def test_stale_heartbeat_is_explicit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_root(root, state=stopped_snapshot())
            result = self._status(root)
            freshness = result["data_freshness"]
            self.assertTrue(freshness["heartbeat_stale"])
            self.assertTrue(freshness["market_feed_stale"])
            self.assertGreater(freshness["heartbeat_age_seconds"], 45)

    def test_last_economic_information_is_preserved_as_history(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_root(root, state=stopped_snapshot())
            result = self._status(root)
            last = result["last_known_state"]
            self.assertTrue(last["is_historical_not_current"])
            self.assertEqual(last["operational_state"], "RUNNING")
            self.assertTrue(last["order_transmission_at_snapshot"])
            self.assertEqual(last["economics"]["net_pnl"], 0.0)
            self.assertEqual(
                last["account"]["equity"], "4998.49917965")
            self.assertTrue(result["snapshot_is_historical"])
            # the raw snapshot itself is never deleted
            self.assertEqual(result["state"]["operational_state"], "RUNNING")

    def test_supervisor_alive_with_dead_worker_is_not_running(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_root(root, state=stopped_snapshot(),
                       engine_pid=DEAD_PID, supervisor_pid=DEAD_PID + 1)
            result = self._status(root, alive=(DEAD_PID + 1,))
            self.assertTrue(result["supervisor_alive"])
            self.assertFalse(result["engine_alive"])
            self.assertEqual(result["current_operational_state"], "STOPPED")
            self.assertFalse(
                result["execution_capability"]["order_transmission"])

    def test_live_engine_with_stale_snapshot_loses_capabilities(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_root(root, state=stopped_snapshot(
                heartbeat_ms=NOW - 600_000))
            result = self._status(
                root, alive=(DEAD_PID,))
            self.assertTrue(result["engine_alive"])
            self.assertTrue(result["data_freshness"]["heartbeat_stale"])
            self.assertFalse(
                result["execution_capability"]["order_transmission"],
                "a live pid with a stale heartbeat is not a live capability")

    def test_fresh_live_engine_reports_capabilities(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_root(root, state=stopped_snapshot(heartbeat_ms=NOW - 5_000))
            result = self._status(root, alive=(DEAD_PID,))
            capability = result["execution_capability"]
            self.assertTrue(capability["order_transmission"])
            self.assertTrue(capability["new_entries_allowed"])
            self.assertTrue(capability["authenticated_stream_connected"])
            self.assertTrue(capability["listen_key_active"])
            self.assertEqual(
                capability["authenticated_host"],
                "https://demo-fapi.binance.com")
            self.assertFalse(capability["mainnet_authenticated"])
            self.assertFalse(capability["real_money"])

    def test_stale_authenticated_stream_disables_stream_capability(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            snapshot = stopped_snapshot(heartbeat_ms=NOW - 5_000)
            snapshot["authenticated_stream"]["last_io_age_seconds"] = 400.0
            write_root(root, state=snapshot)
            result = self._status(root, alive=(DEAD_PID,))
            self.assertTrue(
                result["data_freshness"]["authenticated_stream_stale"])
            self.assertFalse(
                result["execution_capability"][
                    "authenticated_stream_connected"])
            self.assertFalse(
                result["execution_capability"]["listen_key_active"])

    def test_missing_snapshot_is_stopped_not_running(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            result = self._status(root)
            self.assertEqual(result["current_operational_state"], "STOPPED")
            self.assertFalse(
                result["execution_capability"]["order_transmission"])
            self.assertTrue(result["data_freshness"]["heartbeat_stale"])

    def test_account_state_is_labelled_with_measurement_freshness(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_root(root, state=stopped_snapshot())
            result = self._status(root)
            account = result["account_state"]
            self.assertEqual(account["reconciliation"], "PASS")
            self.assertTrue(account["measurement_stale"])
            self.assertEqual(account["unknown_positions"], 0)


class LifecycleObservabilityTests(unittest.TestCase):
    """Persisted lifecycle fields must reach an operator-visible surface.

    Added during adversarial self-review: latest_intent and RUNTIME_CONTRACT
    were written but had no consumer, and the per-position action never
    reached status, so an operator could not distinguish HOLD from "nothing
    happened" -- the blind spot that let the premature-exit P0 stay invisible.
    """

    def test_status_exposes_plans_schedule_and_contract(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            snapshot = stopped_snapshot(heartbeat_ms=NOW - 5_000)
            snapshot["position_plans"] = {
                "BTCUSDT": {"action": "HOLD", "reason": "NO_EXIT_CONDITION",
                            "exit_reason": None, "held_ms": 3_600_000}}
            snapshot["holding_schedule"] = {
                "BTCUSDT": {"minimum_hold_until": NOW + 3_600_000,
                            "lifecycle_state": "HELD",
                            "last_action": "HOLD"}}
            snapshot["runtime_contract"] = {
                "version": "b21-3-1-autonomous-economic-runtime-v1",
                "minimum_hold_hours": 2, "hard_cap_hours": 23}
            write_root(root, state=snapshot)
            with patch("b21_3bot.service.pid_alive", return_value=True), \
                    patch("b21_3bot.service.time.time_ns",
                          return_value=NOW * 1_000_000):
                result = status(root=root)
            self.assertEqual(
                result["position_plans"]["BTCUSDT"]["action"], "HOLD")
            self.assertEqual(
                result["holding_schedule"]["BTCUSDT"]["lifecycle_state"],
                "HELD")
            self.assertEqual(
                result["runtime_contract"]["hard_cap_hours"], 23)

    def test_dashboard_exposes_the_lifecycle_view(self):
        snapshot = stopped_snapshot(heartbeat_ms=NOW - 5_000)
        snapshot["position_plans"] = {"BTCUSDT": {"action": "EXIT_STOP"}}
        snapshot["holding_schedule"] = {"BTCUSDT": {"last_action": "EXIT_STOP"}}
        snapshot["runtime_contract"] = {"minimum_hold_hours": 2}
        view = required_view(snapshot, engine_alive=True, now_ms=NOW)
        self.assertEqual(
            view["position_plans"]["BTCUSDT"]["action"], "EXIT_STOP")
        self.assertEqual(view["runtime_contract"]["minimum_hold_hours"], 2)
        self.assertIn("holding_schedule", view)


class DashboardProjectionTests(unittest.TestCase):
    def test_dashboard_does_not_render_a_dead_process_as_live(self):
        snapshot = stopped_snapshot()
        with patch("b21_3bot.safety.pid_alive", return_value=False):
            view = required_view(snapshot, now_ms=NOW)
        self.assertTrue(view["snapshot_is_historical"])
        self.assertFalse(view["engine_alive"])
        self.assertIsNone(view["process"])
        self.assertEqual(view["process_at_snapshot"]["pid"], 15188)
        self.assertIsNone(view["authenticated_demo_host"])
        self.assertEqual(
            view["authenticated_demo_host_at_snapshot"],
            "https://demo-fapi.binance.com")
        self.assertFalse(view["order_transmission"])
        self.assertFalse(view["new_entries_allowed"])
        self.assertEqual(view["current_operational_state"], "STOPPED")
        self.assertFalse(view["profitable_strategy_demonstrated"])

    def test_dashboard_shows_capabilities_only_when_live_and_fresh(self):
        snapshot = stopped_snapshot(heartbeat_ms=NOW - 5_000)
        view = required_view(snapshot, engine_alive=True, now_ms=NOW)
        self.assertTrue(view["order_transmission"])
        self.assertEqual(
            view["authenticated_demo_host"],
            "https://demo-fapi.binance.com")
        stale = required_view(
            stopped_snapshot(heartbeat_ms=NOW - 600_000),
            engine_alive=True, now_ms=NOW)
        self.assertFalse(stale["order_transmission"])


if __name__ == "__main__":
    unittest.main()
