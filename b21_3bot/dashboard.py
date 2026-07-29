"""Localhost-only dashboard for B21.3."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class DashboardError(RuntimeError):
    pass


def required_view(state: dict, *, engine_alive: bool | None = None,
                  now_ms: int | None = None) -> dict:
    """Dashboard projection.

    The dashboard reads the persisted snapshot, so it inherited the same
    defect as the service status: a stopped runtime rendered a live-looking
    process, host and stream.  Liveness is measured from the snapshot pid and
    the view labels the snapshot as historical when nothing is running.
    """
    import time as _time

    from .safety import pid_alive

    account = state.get("account", {})
    economics = state.get("economics", {})
    market = state.get("market", {})
    process = state.get("process") or {}
    snapshot_pid = int(process.get("pid", -1) or -1)
    if engine_alive is None:
        engine_alive = snapshot_pid > 0 and pid_alive(snapshot_pid)
    stamp = int(
        now_ms if now_ms is not None else _time.time_ns() // 1_000_000)
    heartbeat = int(state.get("heartbeat_ms", 0) or 0)
    heartbeat_age = (
        max(0.0, (stamp - heartbeat) / 1000) if heartbeat else None)
    fresh = (
        engine_alive and heartbeat_age is not None and heartbeat_age <= 45)
    return {
        "state": state.get("state"),
        "current_operational_state": (
            state.get("operational_state") if engine_alive else "STOPPED"),
        "snapshot_is_historical": not engine_alive,
        "engine_alive": bool(engine_alive),
        "heartbeat_age_seconds": heartbeat_age,
        "mode": state.get("mode"),
        "process": process if engine_alive else None,
        "process_at_snapshot": process,
        "market_heartbeat_ms": market.get("heartbeat_ms"),
        "engine_heartbeat_ms": state.get("heartbeat_ms"),
        "public_host": state.get("public_host"),
        "authenticated_demo_host": (
            state.get("authenticated_demo_host") if fresh else None),
        "authenticated_demo_host_at_snapshot": state.get(
            "authenticated_demo_host"),
        "order_transmission": bool(
            state.get("order_transmission") is True and fresh),
        "new_entries_allowed": bool(
            state.get("new_entries_allowed") is True and fresh),
        "regime": state.get("regime"),
        "ranking": state.get("ranking", []),
        "signals": state.get("signals", 0),
        "abstentions": state.get("abstentions", 0),
        "positions": account.get("positions", 0),
        "orders": account.get("orders", 0),
        "protective_coverage": account.get("protective_coverage"),
        "equity_demo": account.get("equity"),
        "gross_pnl": economics.get("gross_pnl", 0),
        "net_pnl": economics.get("net_pnl", 0),
        "fees": economics.get("fees", 0),
        "funding": economics.get("funding", 0),
        "slippage": economics.get("slippage", 0),
        "drawdown": state.get("drawdown", 0),
        "exposure": state.get("exposure", 0),
        "open_risk": state.get("open_risk", 0),
        "position_durations": state.get("position_durations", {}),
        "forced_flat_countdowns": state.get("forced_flat_countdowns", {}),
        "position_plans": state.get("position_plans", {}),
        "holding_schedule": state.get("holding_schedule", {}),
        "runtime_contract": state.get("runtime_contract", {}),
        "reconciliation": account.get("reconciliation"),
        "kill_switches": state.get("kill_switches", {}),
        "reconnects": market.get("reconnects", 0),
        "stale_events": market.get("stale_events", 0),
        "errors": state.get("errors", []),
        "champion": state.get("champion"),
        "challengers": state.get("challengers", []),
        "profitable_strategy_demonstrated": False,
    }


class DashboardServer:
    def __init__(self, state_path: Path, *, host="127.0.0.1", port=8766):
        if host != "127.0.0.1":
            raise DashboardError("dashboard must bind localhost")
        self.state_path = Path(state_path)
        self.host = host
        self.port = int(port)
        self.server = None
        self.thread = None

    def start(self) -> None:
        state_path = self.state_path

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path not in ("/", "/api/status"):
                    self.send_error(404)
                    return
                try:
                    state = json.loads(
                        state_path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    state = {"state": "UNAVAILABLE"}
                payload = json.dumps(
                    required_view(state), sort_keys=True).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *_):
                return

        self.server = ThreadingHTTPServer((self.host, self.port), Handler)
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            name="b21-3-dashboard", daemon=True)
        self.thread.start()

    def stop(self) -> None:
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
