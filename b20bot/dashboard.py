"""Dependency-free localhost dashboard for B20 observability."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>B20 Market Intelligence</title>
<style>
body{font:14px system-ui;background:#08111f;color:#d7e2f0;margin:20px}
h1{font-size:20px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px}
.card{background:#10233d;border:1px solid #234365;border-radius:8px;padding:12px}
table{width:100%;border-collapse:collapse;margin-top:14px}th,td{padding:6px;border-bottom:1px solid #234365;text-align:left}
.ok{color:#62d39a}.warn{color:#f5c76b}.bad{color:#ff7d7d}
</style></head><body><h1>B20 Autonomous Market Intelligence</h1>
<div id="cards" class="grid"></div><table><thead><tr>
<th>Rank</th><th>Symbol</th><th>Regime</th><th>Decision</th><th>Net edge</th><th>Reason</th>
</tr></thead><tbody id="ranking"></tbody></table>
<script>
async function refresh(){
 const s=await (await fetch('/api/status')).json();
 const keys=['state','mode','equity','net_pnl','fees','funding','drawdown','open_risk','positions','streams','latency_ms','reconciliation','champion'];
 document.getElementById('cards').innerHTML=keys.map(k=>`<div class=card><b>${k}</b><div>${JSON.stringify(s[k]??null)}</div></div>`).join('');
 const r=await (await fetch('/api/rankings')).json();
 document.getElementById('ranking').innerHTML=r.map(x=>`<tr><td>${x.rank}</td><td>${x.symbol}</td><td>${x.regime}</td><td>${x.decision}</td><td>${Number(x.net_edge).toFixed(6)}</td><td>${x.operate_reason||x.reject_reason}</td></tr>`).join('');
} refresh(); setInterval(refresh,5000);
</script></body></html>"""


class DashboardServer:
    def __init__(self, host: str, port: int, *,
                 status_provider, rankings_provider,
                 alerts_provider) -> None:
        self.host, self.port = str(host), int(port)
        self.status_provider = status_provider
        self.rankings_provider = rankings_provider
        self.alerts_provider = alerts_provider
        self.server = None
        self.thread = None

    def start(self) -> None:
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/":
                    self._respond(200, "text/html; charset=utf-8",
                                  HTML.encode("utf-8"))
                elif self.path == "/api/status":
                    self._json(outer.status_provider())
                elif self.path == "/api/rankings":
                    self._json(outer.rankings_provider())
                elif self.path == "/api/alerts":
                    self._json(outer.alerts_provider())
                elif self.path == "/health":
                    self._json({"status": "ok"})
                else:
                    self._json({"error": "not_found"}, status=404)

            def _json(self, value, status=200):
                self._respond(
                    status, "application/json",
                    json.dumps(value, sort_keys=True, default=str).encode())

            def _respond(self, status, content_type, body):
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_):
                return

        self.server = ThreadingHTTPServer((self.host, self.port), Handler)
        self.port = int(self.server.server_address[1])
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            name="b20-dashboard", daemon=True)
        self.thread.start()

    def stop(self) -> None:
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
        if self.thread is not None:
            self.thread.join(timeout=5)
            self.thread = None
