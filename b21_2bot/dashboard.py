"""Localhost-only dashboard for B21.2."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class DashboardError(RuntimeError):
    pass


def required_view(state: dict) -> dict:
    account = state.get("account", {})
    economics = state.get("economics", {})
    market = state.get("market", {})
    return {
        "state": state.get("state"),
        "mode": state.get("mode"),
        "process": state.get("process"),
        "market_heartbeat_ms": market.get("heartbeat_ms"),
        "engine_heartbeat_ms": state.get("heartbeat_ms"),
        "public_host": state.get("public_host"),
        "authenticated_demo_host": state.get("authenticated_demo_host"),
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
            name="b21-2-dashboard", daemon=True)
        self.thread.start()

    def stop(self) -> None:
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
