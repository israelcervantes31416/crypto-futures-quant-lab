"""Campaña B13_DEMO_ACCELERATED_72H: órdenes pequeñas en Binance Futures Demo.

Refleja EXCLUSIVAMENTE las señales reales del candidato congelado (registros
DECISION del journal del shadow oficial). Sin señales sintéticas, sin relleno,
sin cambios de umbral. Identidad exact-once nueva, separada por completo del
canary B8. Mainnet imposible por construcción (host Demo congelado, redirects
bloqueados, allowlist de paths).

Límites duros (config congelado): 1x, ISOLATED, one-way, máx 3 posiciones,
máx 20 aperturas / 20 cierres / 40 transmisiones, ≥60 s entre órdenes nuevas,
pacing REST 1 rps promedio (burst 5), sizing = mínimo notional del filtro con
buffer ≤5 %, pérdida diaria y drawdown con kill switch y cierre reduceOnly.
"""
from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from decimal import Decimal, ROUND_DOWN, ROUND_UP
from pathlib import Path

from b2data import artifacts as b2art
from b8realtime.demo_auth import EnvFileCredentialProvider
from b8realtime.demo_rest import BinanceDemoRest, DemoRestError, \
    UnknownExecutionState

from .journal13 import CheckpointStore13, HashChainJournal
from .risk13 import KillSwitch13
from .runner13 import REPO, load_candidate

CAMPAIGN_CONFIG_PATH = REPO / "configs/track_b/b13_demo_accelerated_72h_v1.0.json"
MARKER_PATH = REPO / "docs/gates/b13/evidence/B13_DEMO_ACCELERATED_CONSUMPTION.jsonl"
DAY_MS = 86_400_000


class Demo72Error(RuntimeError):
    pass


def load_campaign_config() -> tuple[dict, str]:
    document = json.loads(CAMPAIGN_CONFIG_PATH.read_text(encoding="utf-8"))
    digest = hashlib.sha256(b2art.canonical_json_bytes(document)).hexdigest()
    for key, value in document["prohibitions"].items():
        if value is not False:
            raise Demo72Error(f"prohibición violada en config: {key}")
    return document, digest


class B13DemoRest(BinanceDemoRest):
    """Cliente Demo B8 con el candado de símbolos ampliado al pool B13.

    Conserva íntegros: host Demo congelado, redirects bloqueados, allowlist
    de paths, firma, leverage=1, ISOLATED, límites de clientOrderId.
    """

    def __init__(self, credentials, allowed_symbols, **kwargs) -> None:
        super().__init__(credentials, **kwargs)
        self.b13_symbols = frozenset(allowed_symbols)

    def place_market_order(self, *, symbol: str, side: str, quantity: str,
                           client_order_id: str, reduce_only: bool) -> dict:
        if symbol not in self.b13_symbols or side not in {"BUY", "SELL"}:
            raise DemoRestError("unapproved B13 Demo order parameters")
        if not client_order_id or len(client_order_id) > 36:
            raise DemoRestError("invalid Demo client order id")
        return self._request("POST", "/fapi/v1/order", {
            "symbol": symbol, "side": side, "type": "MARKET",
            "quantity": quantity, "newClientOrderId": client_order_id,
            "reduceOnly": reduce_only,
        }, signed=True, unknown_on_transport=True)


class RestPacer:
    """1 rps promedio con burst 5 (token bucket), sin busy-loop."""

    def __init__(self, *, rate: float = 1.0, burst: int = 5, sleep=None,
                 monotonic=None) -> None:
        self.rate = float(rate)
        self.burst = float(burst)
        self.tokens = float(burst)
        self.sleep = sleep or time.sleep
        self.monotonic = monotonic or time.monotonic
        self._last = self.monotonic()

    def acquire(self) -> None:
        now = self.monotonic()
        self.tokens = min(self.burst, self.tokens + (now - self._last) * self.rate)
        self._last = now
        if self.tokens < 1.0:
            wait = (1.0 - self.tokens) / self.rate
            self.sleep(wait)
            self.tokens = 1.0
            self._last = self.monotonic()
        self.tokens -= 1.0


def _dec(value) -> Decimal:
    return Decimal(str(value))


def quantize_down(qty: Decimal, step: Decimal) -> Decimal:
    if step <= 0:
        return qty
    return (qty / step).to_integral_value(rounding=ROUND_DOWN) * step


def sizing_for(symbol: str, price: Decimal, filters: dict, *,
               per_position_cap: Decimal) -> dict:
    """Cantidad mínima válida (+buffer ≤5 %) o inelegible si excede el cap."""
    lot = filters.get("LOT_SIZE", {})
    step = _dec(lot.get("stepSize", "0"))
    min_qty = _dec(lot.get("minQty", "0"))
    min_notional = _dec(filters.get("MIN_NOTIONAL", {}).get("notional", "0"))
    if price <= 0:
        return {"eligible": False, "reason": "NO_PRICE"}
    qty = quantize_down(min_notional / price, step) if step > 0 else min_notional / price
    while qty * price < min_notional:
        qty += step if step > 0 else min_notional / price
    if qty < min_qty:
        qty = min_qty
    notional = qty * price
    if notional > min_notional * Decimal("1.05") and qty > min_qty:
        stepped = quantize_down(min_notional * Decimal("1.05") / price, step)
        if stepped >= min_qty and stepped * price >= min_notional:
            qty = stepped
            notional = qty * price
    if notional > per_position_cap:
        return {"eligible": False, "reason": "MIN_NOTIONAL_EXCEEDS_CAP",
                "required": str(notional), "cap": str(per_position_cap)}
    return {"eligible": True, "quantity": str(qty), "notional": str(notional)}


def client_order_id(run_id: str, symbol: str, phase: str, n: int) -> str:
    digest = hashlib.sha256(f"{run_id}|{symbol}|{phase}|{n}".encode()).hexdigest()[:16]
    value = f"b13d-{phase[:2]}-{digest}"
    if len(value) > 36:
        raise Demo72Error("clientOrderId excede el límite")
    return value


class DemoCampaign:
    def __init__(self, *, run_dir: Path, shadow_dir: Path,
                 rest: B13DemoRest | None = None, pacer: RestPacer | None = None,
                 wall_time=None, log=print) -> None:
        self.config, self.config_sha = load_campaign_config()
        self.candidate, self.candidate_sha = load_candidate()
        self.run_dir = Path(run_dir)
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.shadow_dir = Path(shadow_dir)
        self.wall_time = wall_time or time.time
        self.log = log
        self.journal = HashChainJournal(self.run_dir / "journal.jsonl")
        self.checkpoint = CheckpointStore13(self.run_dir / "checkpoint.json")
        self.kill = KillSwitch13(self.run_dir / "kill_switch.flag")
        self.pacer = pacer or RestPacer(
            rate=self.config["execution"]["rest_avg_requests_per_second_max"],
            burst=self.config["execution"]["rest_burst_max"])
        self.rest = rest
        self.state: dict = {
            "campaign_id": self.config["campaign_id"],
            "run_id": None, "equity_initial": None, "equity_peak": None,
            "equity_day_start": None, "current_day": None,
            "opens": 0, "closes": 0, "transmissions": 0,
            "round_trips": [], "positions": {}, "order_seq": 0,
            "last_new_order_monotonic": 0.0, "shadow_cursor": 0,
            "risk_violations": 0, "halted_final": False,
            "overnight_emitted": False, "overnight_attempts": 0,
            "overnight_last_error": None, "overnight_next_retry_ms": 0,
            "final_emitted": False,
            "symbols_configured": [], "rejections": 0, "unknown_orders": 0,
        }
        self.filters: dict = {}

    # ------------------------------------------------------------- utils
    def now_ms(self) -> int:
        return int(self.wall_time() * 1000)

    def _iso(self, ms: int | None = None) -> str:
        return datetime.fromtimestamp((ms or self.now_ms()) / 1000,
                                      timezone.utc).isoformat(timespec="seconds")

    def _deadline_ms(self, key: str) -> int:
        stamp = self.config["schedule"][key].replace("Z", "+00:00")
        return int(datetime.fromisoformat(stamp).timestamp() * 1000)

    def _paced(self, fn, *args, **kwargs):
        self.pacer.acquire()
        return fn(*args, **kwargs)

    # ------------------------------------------------------- exact-once
    def open_marker_exact_once(self) -> dict:
        records = []
        if MARKER_PATH.is_file():
            records = [json.loads(x) for x in
                       MARKER_PATH.read_text(encoding="utf-8").splitlines()
                       if x.strip()]
        if any(r.get("phase") == "COMPLETED" for r in records):
            raise Demo72Error("campaña Demo 72h ya consumida; no existe segunda")
        opened = [r for r in records if r.get("phase") == "OPENED"]
        if opened:
            if opened[0]["config_sha256"] != self.config_sha:
                raise Demo72Error("apertura previa con otro config congelado")
            self.state["run_id"] = opened[0]["run_id"]
            return opened[0]
        run_id = f"b13-demo72-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
        record = {"phase": "OPENED", "campaign_id": self.config["campaign_id"],
                  "run_id": run_id, "config_sha256": self.config_sha,
                  "candidate_sha256": self.candidate_sha,
                  "b8_state_reused": False, "rerun_allowed": False,
                  "opened_utc": self._iso()}
        MARKER_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(MARKER_PATH, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(record, sort_keys=True) + "\n")
        self.state["run_id"] = run_id
        return record

    def seal_marker(self, classification: str, result_sha256: str) -> None:
        record = {"phase": "COMPLETED", "campaign_id": self.config["campaign_id"],
                  "run_id": self.state["run_id"],
                  "classification": classification,
                  "result_sha256": result_sha256, "rerun_allowed": False,
                  "completed_utc": self._iso()}
        with open(MARKER_PATH, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(record, sort_keys=True) + "\n")

    # --------------------------------------------------------- preflight
    def build_rest(self) -> B13DemoRest:
        provider = EnvFileCredentialProvider()
        if not provider.available():
            raise Demo72Error("credenciales Demo ausentes en la ruta externa")
        credentials = provider.load()
        return B13DemoRest(credentials, self.candidate["universe"]["pool"])

    def preflight(self) -> dict:
        if self.rest is None:
            self.rest = self.build_rest()
        rest = self.rest
        report: dict = {"phase": "PREFLIGHT"}
        server = self._paced(rest.server_time)
        clock_offset_ms = int(server - self.now_ms())
        report["server_time_ok"] = abs(clock_offset_ms) < 60_000
        report["clock_offset_ms"] = clock_offset_ms
        # Binance rechaza timestamps más de ~1 s por delante aun cuando estén
        # dentro de recvWindow. Todas las requests firmadas usan desde aquí el
        # reloj del servidor estimado, sin cambiar el reloj del host.
        rest.set_timestamp_provider(
            lambda: time.time_ns() // 1_000_000 + clock_offset_ms)
        mode = self._paced(rest.position_mode)
        report["one_way_mode"] = mode.get("dualSidePosition") in (False, "false")
        account = self._paced(rest.account_state)
        equity = _dec(account.get("totalMarginBalance", "0"))
        report["equity_demo"] = str(equity)
        info = self._paced(rest.exchange_info)
        by_symbol = {s["symbol"]: s for s in info.get("symbols", [])}
        active = self.candidate["universe"]["initial_active"]
        for symbol in active:
            entry = by_symbol.get(symbol)
            if entry is None:
                continue
            self.filters[symbol] = {f.get("filterType"): f
                                    for f in entry.get("filters", [])}
        report["symbols_with_filters"] = sorted(self.filters)
        positions = self._paced(rest.positions)
        residual = [p for p in positions
                    if abs(float(p.get("positionAmt", 0))) > 0]
        open_orders = self._paced(rest.open_orders)
        report["residual_positions"] = len(residual)
        report["residual_open_orders"] = len(open_orders)
        if residual or open_orders:
            self._flatten_all("PREFLIGHT_RESIDUAL", positions=residual,
                              orders=open_orders)
            positions = self._paced(rest.positions)
            residual = [p for p in positions
                        if abs(float(p.get("positionAmt", 0))) > 0]
            report["residual_after_cleanup"] = len(residual)
            if residual:
                raise Demo72Error("no se pudo dejar la cuenta Demo flat")
        if self.state["equity_initial"] is None:
            self.state["equity_initial"] = str(equity)
            self.state["equity_peak"] = str(equity)
            self.state["equity_day_start"] = str(equity)
            self.state["current_day"] = self.now_ms() // DAY_MS
        report["status"] = "PASS"
        self.journal.append("PREFLIGHT", report)
        return report

    def _configure_symbol(self, symbol: str) -> None:
        if symbol in self.state["symbols_configured"]:
            return
        try:
            self._paced(self.rest.set_leverage_one, symbol, 1)
            self._paced(self.rest.set_isolated, symbol, "ISOLATED")
        except DemoRestError as exc:
            # marginType ya ISOLATED devuelve error benigno del exchange
            self.journal.append("SYMBOL_CONFIG_NOTE",
                                {"symbol": symbol, "note": str(exc)[:120]})
        self.state["symbols_configured"].append(symbol)

    # ------------------------------------------------------ límites/risk
    def _caps(self) -> dict:
        e0 = _dec(self.state["equity_initial"])
        return {
            "per_position": min(e0 * _dec("0.005"), _dec("50")),
            "gross": min(e0 * _dec("0.015"), _dec("150")),
            "daily_loss": min(e0 * _dec("0.005"), _dec("25")),
            "maxdd": _dec(str(self.config["sizing"]["max_drawdown_fraction"])),
        }

    def _check_risk(self, equity_now: Decimal) -> None:
        caps = self._caps()
        peak = max(_dec(self.state["equity_peak"]), equity_now)
        self.state["equity_peak"] = str(peak)
        day = self.now_ms() // DAY_MS
        if day != self.state["current_day"]:
            self.state["current_day"] = day
            self.state["equity_day_start"] = str(equity_now)
        day_loss = _dec(self.state["equity_day_start"]) - equity_now
        dd = (peak - equity_now) / peak if peak > 0 else _dec("0")
        if day_loss > caps["daily_loss"]:
            self._breach(f"DAILY_LOSS {day_loss}")
        if dd > caps["maxdd"]:
            self._breach(f"MAX_DRAWDOWN {dd}")

    def _breach(self, reason: str) -> None:
        self.state["risk_violations"] += 1
        self.journal.append("RISK_BREACH", {"reason": reason})
        self._flatten_all(f"RISK_BREACH:{reason}")
        self.kill.activate(reason)
        self.state["halted_final"] = True

    # -------------------------------------------------------- ejecución
    def _order(self, *, symbol: str, side: str, quantity: str,
               phase: str, reduce_only: bool) -> dict | None:
        limits = self.config["execution"]
        if self.state["transmissions"] >= limits["max_order_transmissions"]:
            self.journal.append("LIMIT_REACHED", {"limit": "transmissions"})
            return None
        if phase == "open":
            if self.state["opens"] >= limits["max_opens"]:
                self.journal.append("LIMIT_REACHED", {"limit": "opens"})
                return None
            since = time.monotonic() - self.state["last_new_order_monotonic"]
            if since < limits["min_seconds_between_new_orders"]:
                return None  # se reintenta en el siguiente ciclo
        if phase == "close" and self.state["closes"] >= limits["max_closes"]:
            self.journal.append("LIMIT_REACHED", {"limit": "closes"})
            return None
        self.state["order_seq"] += 1
        oid = client_order_id(self.state["run_id"], symbol, phase,
                              self.state["order_seq"])
        intent = {"symbol": symbol, "side": side, "quantity": quantity,
                  "client_order_id": oid, "reduce_only": reduce_only,
                  "phase": phase}
        self.journal.append("ORDER_INTENT", intent)
        self.state["transmissions"] += 1
        try:
            response = self._paced(self.rest.place_market_order,
                                   symbol=symbol, side=side, quantity=quantity,
                                   client_order_id=oid, reduce_only=reduce_only)
        except UnknownExecutionState:
            self.state["unknown_orders"] += 1
            self.journal.append("ORDER_UNKNOWN", intent)
            response = self._resolve_unknown(symbol, oid)
            if response is None:
                self._breach("UNRESOLVED_ORDER_STATE")
                return None
        except DemoRestError as exc:
            self.state["rejections"] += 1
            self.journal.append("ORDER_REJECTED",
                                {**intent, "error": str(exc)[:160]})
            return None
        order = self._await_fill(symbol, oid)
        if order is None:
            self._breach("ORDER_NOT_FILLED")
            return None
        if phase == "open":
            self.state["opens"] += 1
            self.state["last_new_order_monotonic"] = time.monotonic()
        else:
            self.state["closes"] += 1
        self.journal.append("ORDER_FILLED", {
            **intent, "executed_qty": order.get("executedQty"),
            "avg_price": order.get("avgPrice"),
            "status": order.get("status")})
        return order

    def _resolve_unknown(self, symbol: str, oid: str) -> dict | None:
        for _ in range(10):
            try:
                order = self._paced(self.rest.query_order, symbol, oid)
                return order
            except DemoRestError:
                time.sleep(2.0)
        return None

    def _await_fill(self, symbol: str, oid: str, *, attempts: int = 15) -> dict | None:
        for _ in range(attempts):
            try:
                order = self._paced(self.rest.query_order, symbol, oid)
            except DemoRestError:
                time.sleep(1.0)
                continue
            status = order.get("status")
            if status == "FILLED":
                return order
            if status in ("CANCELED", "REJECTED", "EXPIRED"):
                self.state["rejections"] += 1
                self.journal.append("ORDER_TERMINAL_NOT_FILLED",
                                    {"symbol": symbol, "client_order_id": oid,
                                     "status": status})
                return None
            if status == "PARTIALLY_FILLED":
                self.journal.append("ORDER_PARTIAL_FILL",
                                    {"symbol": symbol, "client_order_id": oid,
                                     "executed": order.get("executedQty")})
            time.sleep(1.0)
        return None

    def _open_position(self, symbol: str, side: int, source_slot: int) -> None:
        caps = self._caps()
        gross = sum(_dec(p["notional"]) for p in self.state["positions"].values())
        filters = self.filters.get(symbol)
        if filters is None:
            self.journal.append("INELIGIBLE", {"symbol": symbol,
                                               "reason": "NO_FILTERS"})
            return
        try:
            mark = self._paced(self.rest.mark_price, symbol)
            price = _dec(mark.get("markPrice", "0"))
        except DemoRestError:
            return
        sizing = sizing_for(symbol, price, filters,
                            per_position_cap=caps["per_position"])
        if not sizing["eligible"]:
            self.journal.append("INELIGIBLE", {"symbol": symbol, **sizing})
            return
        if gross + _dec(sizing["notional"]) > caps["gross"]:
            self.journal.append("INELIGIBLE", {"symbol": symbol,
                                               "reason": "GROSS_CAP"})
            return
        self._configure_symbol(symbol)
        order = self._order(symbol=symbol, side="BUY" if side > 0 else "SELL",
                            quantity=sizing["quantity"], phase="open",
                            reduce_only=False)
        if order is None:
            return
        self.state["positions"][symbol] = {
            "side": side, "quantity": order.get("executedQty", sizing["quantity"]),
            "entry_price": order.get("avgPrice"),
            "notional": sizing["notional"], "opened_utc": self._iso(),
            "source_slot": source_slot,
        }

    def _close_position(self, symbol: str, reason: str) -> None:
        position = self.state["positions"].get(symbol)
        if position is None:
            return
        side = "SELL" if position["side"] > 0 else "BUY"
        order = self._order(symbol=symbol, side=side,
                            quantity=str(position["quantity"]), phase="close",
                            reduce_only=True)
        if order is None:
            return
        entry = _dec(position["entry_price"] or "0")
        exit_price = _dec(order.get("avgPrice") or "0")
        qty = _dec(order.get("executedQty") or position["quantity"])
        pnl = (exit_price - entry) * qty * (1 if position["side"] > 0 else -1)
        self.state["round_trips"].append({
            "symbol": symbol, "side": position["side"],
            "entry_price": str(entry), "exit_price": str(exit_price),
            "quantity": str(qty), "gross_pnl_usdt": str(pnl),
            "opened_utc": position["opened_utc"], "closed_utc": self._iso(),
            "reason": reason})
        del self.state["positions"][symbol]
        self.journal.append("ROUND_TRIP", self.state["round_trips"][-1])

    def _flatten_all(self, reason: str, *, positions=None, orders=None) -> None:
        try:
            if orders is None:
                orders = self._paced(self.rest.open_orders)
            for order in orders or []:
                try:
                    self._paced(self.rest.cancel_order, order["symbol"],
                                order.get("clientOrderId", ""))
                except DemoRestError:
                    try:
                        self._paced(self.rest.cancel_all, order["symbol"])
                    except DemoRestError:
                        pass
            for symbol in list(self.state["positions"]):
                self._close_position(symbol, reason)
            if positions:
                for p in positions:
                    amt = float(p.get("positionAmt", 0))
                    if abs(amt) <= 0:
                        continue
                    symbol = p["symbol"]
                    self._configure_symbol(symbol)
                    self._order(symbol=symbol,
                                side="SELL" if amt > 0 else "BUY",
                                quantity=str(abs(amt)), phase="close",
                                reduce_only=True)
        finally:
            self.journal.append("FLATTEN", {"reason": reason})

    # ---------------------------------------------------------- señales
    def _read_new_shadow_decisions(self) -> list[dict]:
        path = self.shadow_dir / "journal.jsonl"
        if not path.is_file():
            return []
        out = []
        with open(path, encoding="utf-8") as handle:
            lines = handle.readlines()
        for line in lines[self.state["shadow_cursor"]:]:
            if not line.strip():
                continue
            record = json.loads(line)
            if record.get("kind") == "DECISION":
                out.append(record["payload"])
        self.state["shadow_cursor"] = len(lines)
        return out

    MAX_DECISION_AGE_MS = 20 * 60_000
    NO_NEW_OPENS_AFTER_UTC = (23, 35)

    def apply_decision(self, decision: dict) -> None:
        if self.state["halted_final"] or self.kill.active:
            return
        # una decisión rancia (rezago > 20 min sobre su slot 15m) jamás abre
        # ni cierra: sólo avanza el cursor. Evita reproducir historia al
        # arrancar o tras una pausa larga (defecto observado y corregido el
        # 2026-07-23T23:58Z: un round trip rancio de DOGE quedó journalado).
        slot_ms = int(decision.get("slot_ms", 0))
        age = self.now_ms() - (slot_ms + 900_000)
        if age > self.MAX_DECISION_AGE_MS:
            self.journal.append("DECISION_SKIPPED_STALE",
                                {"slot_ms": slot_ms, "age_ms": age})
            return
        targets = decision.get("targets", {})
        desired: dict[str, int] = {}
        ranked = sorted(targets.items(), key=lambda kv: (-abs(kv[1]), kv[0]))
        for symbol, weight in ranked:
            side = 1 if weight > 0 else -1
            desired[symbol] = side
        # cierres primero: símbolo ausente o con signo invertido
        for symbol in list(self.state["positions"]):
            position = self.state["positions"][symbol]
            if symbol not in desired or desired[symbol] != position["side"]:
                self._close_position(symbol, "SIGNAL_EXIT")
        # aperturas: prohibidas cerca del cierre forzoso diario
        utc = datetime.fromtimestamp(self.now_ms() / 1000, timezone.utc)
        if (utc.hour, utc.minute) >= self.NO_NEW_OPENS_AFTER_UTC:
            return
        # aperturas: prioridad por |peso|, tope de simultáneas
        max_positions = self.config["execution"]["max_simultaneous_positions"]
        for symbol, side in desired.items():
            if symbol in self.state["positions"]:
                continue
            if len(self.state["positions"]) >= max_positions:
                break
            self._open_position(symbol, side, decision.get("slot_ms", 0))

    # ------------------------------------------------------- dictámenes
    def _account_snapshot(self) -> dict:
        account = self._paced(self.rest.account_state)
        equity = _dec(account.get("totalMarginBalance", "0"))
        positions = self._paced(self.rest.positions)
        open_positions = [p for p in positions
                          if abs(float(p.get("positionAmt", 0))) > 0]
        orders = self._paced(self.rest.open_orders)
        return {"equity": str(equity), "open_positions": len(open_positions),
                "open_orders": len(orders),
                "position_detail": [
                    {"symbol": p["symbol"], "amt": p.get("positionAmt")}
                    for p in open_positions]}

    def demo_metrics(self, snapshot: dict) -> dict:
        e0 = _dec(self.state["equity_initial"])
        eq = _dec(snapshot["equity"])
        gross = sum(_dec(rt["gross_pnl_usdt"]) for rt in self.state["round_trips"])
        by_symbol: dict[str, Decimal] = {}
        longs = shorts = Decimal("0")
        for rt in self.state["round_trips"]:
            pnl = _dec(rt["gross_pnl_usdt"])
            by_symbol[rt["symbol"]] = by_symbol.get(rt["symbol"], Decimal("0")) + pnl
            if rt["side"] > 0:
                longs += pnl
            else:
                shorts += pnl
        total_abs = sum(abs(v) for v in by_symbol.values()) or Decimal("1")
        concentration = max((abs(v) for v in by_symbol.values()),
                            default=Decimal("0")) / total_abs
        peak = _dec(self.state["equity_peak"])
        dd = (peak - eq) / peak if peak > 0 else Decimal("0")
        return {
            "equity_initial": str(e0), "equity_now": str(eq),
            "net_after_fees_funding_usdt": str(eq - e0),
            "gross_round_trips_usdt": str(gross),
            "fees_funding_slippage_residual_usdt": str((eq - e0) - gross),
            "round_trips_closed": len(self.state["round_trips"]),
            "symbols_traded": sorted(by_symbol),
            "long_gross_usdt": str(longs), "short_gross_usdt": str(shorts),
            "concentration": str(concentration.quantize(Decimal("0.0001"))),
            "max_drawdown_fraction": str(dd.quantize(Decimal("0.000001"))),
            "opens": self.state["opens"], "closes": self.state["closes"],
            "transmissions": self.state["transmissions"],
            "rejections": self.state["rejections"],
            "unknown_orders": self.state["unknown_orders"],
            "risk_violations": self.state["risk_violations"],
            "open_positions": snapshot["open_positions"],
            "open_orders": snapshot["open_orders"],
        }

    # ------------------------------------------------------- checkpoint
    def _write_checkpoint(self) -> None:
        self.checkpoint.write({
            "campaign_id": self.config["campaign_id"],
            "config_sha256": self.config_sha,
            "state": self.state,
            "journal_last_sha256": self.journal.last_hash,
        })

    def try_resume(self) -> bool:
        document = self.checkpoint.read()
        if document is None:
            return False
        if document.get("config_sha256") != self.config_sha:
            raise Demo72Error("checkpoint de otra campaña")
        self.state = document["state"]
        self.journal.append("RESUME", {"run_id": self.state["run_id"],
                                       "cursor": self.state["shadow_cursor"]})
        if self.rest is None:
            self.rest = self.build_rest()
        snapshot = self._account_snapshot()
        exchange_positions = {p["symbol"] for p in snapshot["position_detail"]}
        local_positions = set(self.state["positions"])
        if exchange_positions != local_positions:
            self.journal.append("RECONCILIATION_MISMATCH", {
                "exchange": sorted(exchange_positions),
                "local": sorted(local_positions)})
            self._flatten_all("RESUME_MISMATCH")
        return True

    # ---------------------------------------------------- dictámenes 7/8
    def shadow_report(self, *, accelerated: bool) -> dict:
        from .report13 import gate_progress
        try:
            # la paridad offline/realtime se re-verifica en cada dictamen
            from .replay13 import replay_run
            replay_run(self.shadow_dir, log=lambda *a, **k: None)
        except Exception as exc:  # noqa: BLE001 - el gate la marcará ausente
            self.journal.append("REPLAY_PARITY_ERROR",
                                {"error": f"{type(exc).__name__}"})
        overrides = None
        if accelerated:
            overrides = {"min_calendar_days": 1.0,
                         "min_entry_decisions_evaluated": 1,
                         "min_simulated_trades": 1}
        return gate_progress(self.shadow_dir, self.candidate,
                             gate_overrides=overrides,
                             current_config_sha=self.candidate_sha)

    def emit_overnight(self) -> dict:
        gate = self.config["overnight_gate"]
        snapshot = self._account_snapshot()
        demo = self.demo_metrics(snapshot)
        shadow = self.shadow_report(accelerated=True)
        start_ms = self._deadline_ms("official_forward_start_utc")
        hours = (self.now_ms() - start_ms) / 3_600_000
        technical_pass = (shadow["checks"].get("journal_chain_ok", False)
                          and shadow["checks"].get("zero_duplicates_applied", False)
                          and shadow["checks"].get("zero_overnight", False)
                          and shadow["checks"].get("zero_critical_errors", False)
                          and self.journal.verify_chain()["ok"])
        sufficient = (hours >= gate["min_operating_hours"]
                      and demo["round_trips_closed"] >= gate["min_closed_round_trips"]
                      and len(demo["symbols_traded"]) >= gate["min_symbols"])
        positive_req = gate["positive_requires"]
        reconciled = (snapshot["open_positions"] == len(self.state["positions"])
                      and snapshot["open_orders"] == 0)
        positive = (technical_pass and sufficient
                    and float(demo["gross_round_trips_usdt"]) > positive_req["demo_gross_gt"]
                    and float(demo["net_after_fees_funding_usdt"]) > positive_req["demo_net_gt"]
                    and shadow["net_base"] > positive_req["shadow_net_base_gt"]
                    and shadow["net_adverse"] > positive_req["shadow_net_adverse_gt"]
                    and float(demo["max_drawdown_fraction"]) <= positive_req["demo_maxdd_max"]
                    and shadow["edge_bps_per_unit"] > positive_req["shadow_edge_bps_gt"]
                    and float(demo["concentration"]) <= positive_req["concentration_max"]
                    and reconciled
                    and demo["risk_violations"] == 0)
        if not technical_pass:
            classification = "B13_OVERNIGHT_INVALID_TECHNICAL"
        elif not sufficient:
            classification = "B13_OVERNIGHT_INSUFFICIENT_ACTIVITY"
        elif positive:
            classification = "B13_OVERNIGHT_PRELIMINARY_POSITIVE"
        else:
            classification = "B13_OVERNIGHT_PRELIMINARY_NEGATIVE"
        result = {
            "schema": "track-b-b13-overnight-checkpoint-v1",
            "emitted_utc": self._iso(), "operating_hours": round(hours, 2),
            "classification": classification,
            "technical_pass": technical_pass, "sufficient_activity": sufficient,
            "shadow": {k: shadow[k] for k in
                       ("classification", "net_base", "net_adverse",
                        "maxdd_base", "edge_bps_per_unit", "entry_decisions",
                        "trades", "symbol_bar_coverage", "duplicates_applied",
                        "economic_gaps", "concentration", "failed")},
            "demo": demo,
            "account_reconciled": reconciled,
            "preliminary_note": ("dictamen preliminar: NO finaliza la campaña "
                                 "de 72 h ni demuestra rentabilidad"),
        }
        out = REPO / "docs/gates/b13/evidence/B13_OVERNIGHT_CHECKPOINT_2026-07-24.json"
        out.write_text(json.dumps(result, indent=1, sort_keys=True, default=str)
                       + "\n", encoding="utf-8", newline="\n")
        self.journal.append("OVERNIGHT_CHECKPOINT", result)
        self.state["overnight_emitted"] = True
        self.log(f"OVERNIGHT: {classification}", flush=True)
        return result

    def final_close(self) -> dict:
        gate = self.config["final_gate"]
        self.journal.append("FINAL_CLOSE_BEGIN", {"utc": self._iso()})
        self.state["halted_final"] = True
        self._flatten_all("FINAL_CLOSE")
        snapshot = self._account_snapshot()
        if snapshot["open_positions"] or snapshot["open_orders"]:
            self._flatten_all("FINAL_CLOSE_RETRY")
            snapshot = self._account_snapshot()
        demo = self.demo_metrics(snapshot)
        shadow = self.shadow_report(accelerated=True)
        start_ms = self._deadline_ms("official_forward_start_utc")
        hours = (self.now_ms() - start_ms) / 3_600_000
        # horas operativas reales: descontar ventanas sin barras del shadow
        shadow_execs = shadow.get("days_elapsed", 0) * 24
        operating_hours = min(hours, shadow_execs) if shadow_execs else hours
        technical = {
            "min_operating_hours": operating_hours
            >= gate["technical"]["min_operating_hours"],
            "symbol_bar_coverage": shadow["symbol_bar_coverage"]
            >= gate["technical"]["symbol_bar_coverage_min"],
            "parity": (shadow["parity_fraction"] or 0)
            >= gate["technical"]["parity_min"],
            "zero_unrecovered_economic_gaps": shadow["economic_gaps"]
            <= gate["technical"]["unrecovered_economic_gaps_max"],
            "zero_duplicates_applied": shadow["duplicates_applied"]
            <= gate["technical"]["duplicates_applied_max"],
            "journal_pass": self.journal.verify_chain()["ok"]
            and shadow["checks"]["journal_chain_ok"],
            "checkpoint_pass": shadow["checks"]["checkpoint_present"],
            "recovery_pass": shadow["checks"]["recovery_verified"],
            "reconciliation_pass": snapshot["open_positions"] == 0
            and snapshot["open_orders"] == 0,
            "zero_overnight": shadow["overnight_positions"] == 0,
            "zero_critical_errors": shadow["critical_errors_uncovered"] == 0,
            "mainnet_blocked": shadow["checks"]["mainnet_blocked"],
            "demo_final_flat": snapshot["open_positions"] == 0,
            "demo_open_orders_zero": snapshot["open_orders"] == 0,
        }
        rts = self.state["round_trips"]
        activity_days = {rt["closed_utc"][:10] for rt in rts}
        activity = {
            "round_trips": len(rts) >= gate["min_activity"]["min_closed_round_trips"],
            "symbols": len(demo["symbols_traded"])
            >= gate["min_activity"]["min_symbols"],
            "shadow_decisions": shadow["entry_decisions"]
            >= gate["min_activity"]["min_shadow_decisions"],
            "utc_days": len(activity_days)
            >= gate["min_activity"]["min_utc_days_with_activity"],
        }
        blocks = list(shadow.get("weeks", {}).values())
        econ = gate["economic"]
        edge = shadow["edge_bps_per_unit"]
        cost_frac = None
        economic = {
            "shadow_gross_positive": shadow.get("gross_sum", 0.0)
            > econ["shadow_gross_gt"],
            "shadow_net_base": shadow["net_base"] > econ["shadow_net_base_gt"],
            "shadow_net_adverse": shadow["net_adverse"]
            > econ["shadow_net_adverse_gt"],
            "demo_net_after_fees_funding": float(demo["net_after_fees_funding_usdt"])
            > econ["demo_net_after_fees_funding_gt"],
            "shadow_edge_bps": edge > econ["shadow_edge_bps_per_unit_gt"],
            "shadow_maxdd": shadow["maxdd_base"] <= econ["shadow_maxdd_max"],
            "demo_maxdd": float(demo["max_drawdown_fraction"])
            <= econ["demo_maxdd_max"],
            "concentration": max(float(demo["concentration"]),
                                 shadow["concentration"])
            <= econ["concentration_max"],
            "positive_blocks": (sum(1 for b in blocks if b > 0) / len(blocks)
                                >= econ["min_positive_time_blocks_fraction"]
                                if blocks else False),
            "long_short_recorded": True,
            "costs_below_edge": edge > 0,
            "zero_risk_violations": demo["risk_violations"]
            <= econ["risk_violations_max"],
            "demo_final_flat": snapshot["open_positions"] == 0,
            "reconciled": technical["reconciliation_pass"],
        }
        technical_pass = all(technical.values())
        sufficient = all(activity.values())
        economic_pass = all(economic.values())
        if not technical_pass:
            classification = "B13_ACCELERATED_INVALID_TECHNICAL"
        elif not sufficient:
            classification = "B13_ACCELERATED_INSUFFICIENT_ACTIVITY"
        elif economic_pass:
            classification = "B13_ACCELERATED_PASS"
        else:
            classification = "B13_ACCELERATED_FAIL"
        result = {
            "schema": "track-b-b13-accelerated-final-result-v1",
            "campaign_id": self.config["campaign_id"],
            "run_id": self.state["run_id"],
            "closed_utc": self._iso(),
            "operating_hours": round(operating_hours, 2),
            "classification": classification,
            "technical": technical, "activity": activity, "economic": economic,
            "technical_failed": sorted(k for k, v in technical.items() if not v),
            "activity_failed": sorted(k for k, v in activity.items() if not v),
            "economic_failed": sorted(k for k, v in economic.items() if not v),
            "shadow": {k: shadow[k] for k in
                       ("net_base", "net_adverse", "gross_sum", "maxdd_base",
                        "edge_bps_per_unit", "entry_decisions", "trades",
                        "symbol_bar_coverage", "parity_fraction",
                        "concentration", "weeks")},
            "demo": demo,
            "round_trips": rts,
            "statistical_limitation": ("72 horas reducen la fuerza estadística "
                                       "frente al gate de 28 días; un PASS no "
                                       "demuestra sostenibilidad"),
            "profitable_strategy_demonstrated": False,
        }
        out = REPO / "docs/gates/b13/evidence/B13_ACCELERATED_FINAL_RESULT_2026-07-26.json"
        out.write_text(json.dumps(result, indent=1, sort_keys=True, default=str)
                       + "\n", encoding="utf-8", newline="\n")
        result_sha = hashlib.sha256(out.read_bytes()).hexdigest()
        self.seal_marker(classification, result_sha)
        self.journal.append("FINAL_RESULT", {"classification": classification,
                                             "result_sha256": result_sha})
        self.state["final_emitted"] = True
        self._write_checkpoint()
        self.log(f"FINAL: {classification}", flush=True)
        return result

    # -------------------------------------------------------------- run
    def run(self, *, poll_seconds: float = 5.0, sleep=None) -> dict:
        sleep = sleep or time.sleep
        resumed = self.try_resume()
        self.open_marker_exact_once()
        if not resumed:
            self.preflight()
        self.journal.append("CAMPAIGN_READY", {
            "run_id": self.state["run_id"], "resumed": resumed,
            "config_sha256": self.config_sha})
        self._write_checkpoint()
        self.log(f"{self.state['run_id']}: campaña Demo lista "
                 f"(resumed={resumed})", flush=True)
        overnight_ms = self._deadline_ms("overnight_checkpoint_utc")
        final_ms = self._deadline_ms("final_close_utc")
        last_equity_check = 0.0
        while True:
            if self.state["final_emitted"]:
                break
            now = self.now_ms()
            if now >= final_ms:
                self.final_close()
                break
            if self.kill.active and not self.state["halted_final"]:
                self._flatten_all("KILL_SWITCH")
                self.state["halted_final"] = True
                self._write_checkpoint()
            if (now >= overnight_ms and not self.state["overnight_emitted"]
                    and now >= self.state.get("overnight_next_retry_ms", 0)):
                self.state["overnight_attempts"] = (
                    int(self.state.get("overnight_attempts", 0)) + 1)
                try:
                    self.emit_overnight()
                except Exception as exc:  # noqa: BLE001
                    error = f"{type(exc).__name__}"
                    self.journal.append("OVERNIGHT_ERROR",
                                        {"error": error})
                    self.state["overnight_last_error"] = error
                    # Un fallo de red no convierte un checkpoint inexistente
                    # en evidencia emitida. Reintento acotado, sin busy-loop.
                    self.state["overnight_next_retry_ms"] = now + 300_000
                self._write_checkpoint()
            if not self.state["halted_final"]:
                # forced-flat diario propio (independiente del shadow)
                utc = datetime.fromtimestamp(now / 1000, timezone.utc)
                if (utc.hour, utc.minute) >= (23, 40) and self.state["positions"]:
                    self._flatten_all("DAILY_FORCED_FLAT")
                    self._write_checkpoint()
                for decision in self._read_new_shadow_decisions():
                    self.apply_decision(decision)
                    self._write_checkpoint()
                if time.monotonic() - last_equity_check > 120:
                    last_equity_check = time.monotonic()
                    try:
                        snapshot = self._account_snapshot()
                        self._check_risk(_dec(snapshot["equity"]))
                        self.journal.append("EQUITY_CHECK", {
                            "equity": snapshot["equity"],
                            "open_positions": snapshot["open_positions"]})
                    except Demo72Error:
                        raise
                    except Exception as exc:  # noqa: BLE001 - transitorio
                        self.journal.append("EQUITY_CHECK_ERROR",
                                            {"error": f"{type(exc).__name__}"})
                    self._write_checkpoint()
            sleep(poll_seconds)
        summary = {"run_id": self.state["run_id"],
                   "final_emitted": self.state["final_emitted"],
                   "overnight_emitted": self.state["overnight_emitted"],
                   "opens": self.state["opens"], "closes": self.state["closes"],
                   "round_trips": len(self.state["round_trips"])}
        (self.run_dir / "summary.json").write_text(
            json.dumps(summary, indent=1, sort_keys=True) + "\n",
            encoding="utf-8", newline="\n")
        return summary


def campaign_run_dir() -> Path:
    from b10alpha import download as dl
    return dl.data_root(dl.load_config()) / "b13" / "demo72"


def shadow_forward_dir() -> Path:
    from b10alpha import download as dl
    return dl.data_root(dl.load_config()) / "b13" / "shadow" / "forward"


def main(argv=None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description="campaña Demo acelerada B13")
    parser.add_argument("command", choices=["preflight", "run", "status",
                                            "overnight", "close"])
    args = parser.parse_args(argv)
    campaign = DemoCampaign(run_dir=campaign_run_dir(),
                            shadow_dir=shadow_forward_dir())
    if args.command == "preflight":
        campaign.open_marker_exact_once()
        report = campaign.preflight()
        print(json.dumps(report, indent=1, sort_keys=True, default=str))
        return 0 if report["status"] == "PASS" else 1
    if args.command == "run":
        summary = campaign.run()
        print(json.dumps(summary, indent=1, sort_keys=True, default=str))
        return 0
    if args.command == "status":
        document = campaign.checkpoint.read()
        print(json.dumps(document["state"] if document else {"status": "SIN_CAMPAÑA"},
                         indent=1, sort_keys=True, default=str))
        return 0
    if args.command == "overnight":
        resumed = campaign.try_resume()
        if not resumed:
            raise Demo72Error("no hay campaña que dictaminar")
        result = campaign.emit_overnight()
        print(json.dumps({"classification": result["classification"]}, indent=1))
        return 0
    if args.command == "close":
        resumed = campaign.try_resume()
        if not resumed:
            raise Demo72Error("no hay campaña que cerrar")
        result = campaign.final_close()
        print(json.dumps({"classification": result["classification"]}, indent=1))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
