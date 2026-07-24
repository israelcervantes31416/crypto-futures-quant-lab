"""B13A economic campaign: real B13-derived signals, Binance Futures Demo only."""
from __future__ import annotations

import hashlib
import json
import subprocess
import time
from datetime import datetime, timezone
from decimal import Decimal, ROUND_DOWN
from pathlib import Path

from b2data import artifacts as b2art
from b8realtime.demo_auth import EnvFileCredentialProvider
from b8realtime.demo_rest import (DemoClientHalted, DemoIpBanned,
                                  DemoRateLimited, DemoRestError,
                                  UnknownExecutionState)

from .demo72 import B13DemoRest, Demo72Error, DemoCampaign, RestPacer, _dec
from .runner13 import REPO

FREEZE_PATH = REPO / "configs/track_b/b13a_intraday_aggressive_v1.0.json"
MARKER_PATH = REPO / "docs/gates/b13a/evidence/B13A_DEMO_ECONOMIC_CONSUMPTION.jsonl"
RESULT_PATH = REPO / "docs/gates/b13a/evidence/B13A_DEMO_ECONOMIC_3H_RESULT.json"
M15_MS = 900_000


def load_freeze() -> tuple[dict, str]:
    doc = json.loads(FREEZE_PATH.read_text(encoding="utf-8"))
    digest = hashlib.sha256(b2art.canonical_json_bytes(doc)).hexdigest()
    if doc.get("classification") != "AGGRESSIVE_VARIANT_FROZEN":
        raise Demo72Error("B13A no está congelado")
    if doc.get("selected_variant_id") != "B_LOWER_THRESHOLD":
        raise Demo72Error("variante B13A inesperada")
    if any(value is not False for value in doc["prohibitions"].values()):
        raise Demo72Error("prohibición B13A violada")
    market = doc["market"]
    if (market["rest_base"] != "https://demo-fapi.binance.com"
            or market["mainnet_orders_blocked"] is not True
            or market["orders_environment"] != "DEMO_ONLY"):
        raise Demo72Error("host B13A Demo no está congelado")
    return doc, digest


def _git_commit() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=REPO, check=True,
            capture_output=True, text=True).stdout.strip()
    except Exception:
        return "UNKNOWN"


def b13a_client_order_id(run_id: str, symbol: str, phase: str, seq: int) -> str:
    token = hashlib.sha256(
        f"{run_id}|{symbol}|{phase}|{seq}".encode("utf-8")).hexdigest()[:18]
    value = f"b13a-{phase[:1]}-{token}"
    if len(value) > 36:
        raise Demo72Error("clientOrderId B13A inválido")
    return value


class B13AEconomicRest(B13DemoRest):
    """Mismo candado Demo; permite únicamente el ladder B13A 2x/3x/5x."""

    def set_b13a_leverage(self, symbol: str, leverage: int) -> dict:
        if symbol not in self.b13_symbols or leverage not in {2, 3, 5}:
            raise DemoRestError("leverage B13A no autorizado")
        return self._request("POST", "/fapi/v1/leverage", {
            "symbol": symbol, "leverage": leverage,
        }, signed=True)


class B13AEconomicCampaign(DemoCampaign):
    """Campaña aislada de tres horas sobre los diez símbolos no usados por B13."""

    MAX_DECISION_AGE_MS = 20 * 60_000
    NO_NEW_OPENS_AFTER_UTC = (23, 35)

    def __init__(self, *, run_dir: Path, shadow_dir: Path,
                 rest: B13AEconomicRest | None = None, log=print,
                 wall_time=None) -> None:
        super().__init__(run_dir=run_dir, shadow_dir=shadow_dir, rest=rest,
                         log=log, wall_time=wall_time)
        self.freeze, self.freeze_sha = load_freeze()
        self.candidate = self.freeze
        self.candidate_sha = self.freeze_sha
        limits = self.freeze["execution_limits"]
        risk = self.freeze["risk_limits"]
        self.config = {
            "campaign_id": "B13A_DEMO_ECONOMIC_REALTIME_V1",
            "execution": {
                "max_order_transmissions": limits["max_transmissions_total_3h"],
                "max_opens": 100,
                "max_closes": 100,
                "min_seconds_between_new_orders":
                    limits["min_seconds_between_new_economic_orders"],
                "max_simultaneous_positions":
                    risk["max_simultaneous_positions"],
                "rest_avg_requests_per_second_max":
                    limits["rest_average_requests_per_second_max"],
                "rest_burst_max": limits["rest_burst_max"],
            },
            "sizing": {"max_drawdown_fraction":
                       risk["drawdown_kill_fraction"]},
        }
        self.config_sha = self.freeze_sha
        self.pacer = RestPacer(
            rate=limits["rest_average_requests_per_second_max"],
            burst=limits["rest_burst_max"])
        self.state.update({
            "campaign_id": self.config["campaign_id"],
            "eligible_symbols": [],
            "signal_delta": {},
            "signal_day": None,
            "transmission_times_ms": [],
            "current_leverage": 2,
            "open_risk_fraction": "0",
            "consecutive_rest_errors": 0,
            "preflight": None,
            "started_utc": None,
            "deadline_utc": None,
            "commit": None,
            "classification": None,
        })

    def build_rest(self) -> B13AEconomicRest:
        provider = EnvFileCredentialProvider()
        if not provider.available():
            raise Demo72Error("credenciales Demo externas ausentes")
        return B13AEconomicRest(
            provider.load(), self.freeze["universe"]["initial_active"])

    def _scoped_positions(self) -> list[dict]:
        out = []
        for symbol in self.freeze["universe"]["initial_active"]:
            out.extend(self._paced(self.rest.positions, symbol))
        return [p for p in out if abs(float(p.get("positionAmt", 0))) > 0]

    def _scoped_orders(self) -> list[dict]:
        out = []
        for symbol in self.freeze["universe"]["initial_active"]:
            out.extend(self._paced(self.rest.open_orders, symbol))
        return out

    def preflight(self) -> dict:
        if self.rest is None:
            self.rest = self.build_rest()
        report = {
            "phase": "PREFLIGHT",
            "campaign_id": self.config["campaign_id"],
            "mainnet_blocked": self.rest.base_url
            == "https://demo-fapi.binance.com",
        }
        server = self._paced(self.rest.server_time)
        clock_offset_ms = int(server - self.now_ms())
        report["server_time_skew_ms"] = abs(clock_offset_ms)
        report["clock_offset_ms"] = clock_offset_ms
        report["server_time_ok"] = abs(clock_offset_ms) < 60_000
        self.rest.set_timestamp_provider(
            lambda: time.time_ns() // 1_000_000 + clock_offset_ms)
        report["one_way_mode"] = self._paced(
            self.rest.position_mode).get("dualSidePosition") in (False, "false")
        account = self._paced(self.rest.account_state)
        equity = _dec(account.get("totalMarginBalance", "0"))
        info = self._paced(self.rest.exchange_info)
        report["official_rate_limits"] = info.get("rateLimits", [])
        by_symbol = {s["symbol"]: s for s in info.get("symbols", [])}
        eligible = []
        for symbol in self.freeze["universe"]["initial_active"]:
            entry = by_symbol.get(symbol)
            if not entry or entry.get("status") != "TRADING":
                continue
            filters = {f.get("filterType"): f for f in entry.get("filters", [])}
            if "LOT_SIZE" not in filters or "MIN_NOTIONAL" not in filters:
                continue
            self.filters[symbol] = filters
            eligible.append(symbol)
        self.state["eligible_symbols"] = eligible
        report["eligible_symbols"] = eligible
        report["excluded_runtime"] = sorted(
            set(self.freeze["universe"]["initial_active"]) - set(eligible))
        scoped_positions = self._scoped_positions()
        scoped_orders = self._scoped_orders()
        report["scoped_positions"] = len(scoped_positions)
        report["scoped_open_orders"] = len(scoped_orders)
        # Nunca limpia una posición que no pueda atribuir: preflight falla.
        checks = {
            "server_time": report["server_time_ok"],
            "one_way": report["one_way_mode"],
            "mainnet_blocked": report["mainnet_blocked"],
            "symbols": len(eligible) >= 1,
            "scoped_flat": not scoped_positions,
            "scoped_orders_zero": not scoped_orders,
            "equity_positive": equity > 0,
        }
        report["checks"] = checks
        report["status"] = "PASS" if all(checks.values()) else "FAIL"
        report["equity_demo"] = str(equity)
        if report["status"] != "PASS":
            raise Demo72Error(f"preflight B13A FAIL: "
                              f"{[k for k, v in checks.items() if not v]}")
        self.state["equity_initial"] = str(equity)
        self.state["equity_peak"] = str(equity)
        self.state["equity_day_start"] = str(equity)
        self.state["current_day"] = self.now_ms() // 86_400_000
        self.state["preflight"] = report
        self.journal.append("PREFLIGHT", report)
        self._write_checkpoint()
        return report

    def open_marker_exact_once(self) -> dict:
        records = []
        if MARKER_PATH.is_file():
            records = [json.loads(line) for line in
                       MARKER_PATH.read_text(encoding="utf-8").splitlines()
                       if line.strip()]
        if any(r.get("phase") == "COMPLETED" for r in records):
            raise Demo72Error("campaña económica B13A ya consumida")
        opened = [r for r in records if r.get("phase") == "OPENED"]
        if opened:
            record = opened[0]
            if record["config_sha256"] != self.freeze_sha:
                raise Demo72Error("marker B13A con otro freeze")
            self.state["run_id"] = record["run_id"]
            return record
        if not self.state.get("preflight"):
            raise Demo72Error("marker B13A requiere preflight PASS")
        run_id = ("b13a-economic-"
                  + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
        record = {
            "phase": "OPENED",
            "campaign_id": self.config["campaign_id"],
            "run_id": run_id,
            "config_sha256": self.freeze_sha,
            "git_commit": _git_commit(),
            "source_shadow_run_id": "b13-shadow-20260723T224318Z-00e96f",
            "opened_utc": self._iso(),
            "rerun_allowed": False,
        }
        MARKER_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(MARKER_PATH, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(record, sort_keys=True) + "\n")
        self.state["run_id"] = run_id
        self.state["commit"] = record["git_commit"]
        return record

    def _leverage(self) -> tuple[int, Decimal]:
        reconciled = len(self.state["round_trips"])
        ladder = self.freeze["sizing"]["leverage_ladder"]
        selected = ladder[0]
        for level in ladder:
            if reconciled >= level["min_reconciled_round_trips"]:
                selected = level
        return int(selected["leverage"]), _dec(
            selected["risk_per_trade_fraction"])

    def _caps(self) -> dict:
        equity = _dec(self.state["equity_initial"])
        return {
            "per_position": equity * _dec(
                self.freeze["sizing"]["max_symbol_equity_fraction"]),
            "gross": equity,
            "daily_loss": equity * _dec(
                self.freeze["risk_limits"]["campaign_loss_kill_fraction"]),
            "maxdd": _dec(
                self.freeze["risk_limits"]["drawdown_kill_fraction"]),
        }

    def _breach(self, reason: str) -> None:
        self.state["risk_violations"] += 1
        self.kill.activate(reason)
        self.state["halted_final"] = True
        self.journal.append("RISK_BREACH", {"reason": reason})
        try:
            self._flatten_all(f"RISK_BREACH:{reason}")
        except DemoRestError as exc:
            self.journal.append(
                "FLATTEN_ERROR",
                {"reason": reason, "error_type": type(exc).__name__})

    def _configure_symbol(self, symbol: str) -> None:
        leverage, _ = self._leverage()
        prior = self.state.get("configured_leverage", {}).get(symbol)
        if prior == leverage:
            return
        self._paced(self.rest.set_b13a_leverage, symbol, leverage)
        try:
            self._paced(self.rest.set_isolated, symbol, "ISOLATED")
        except DemoRestError as exc:
            self.journal.append(
                "SYMBOL_CONFIG_NOTE",
                {"symbol": symbol, "error_type": type(exc).__name__})
        configured = self.state.setdefault("configured_leverage", {})
        configured[symbol] = leverage
        self.state["current_leverage"] = leverage
        self.journal.append(
            "LEVERAGE_CONFIGURED",
            {"symbol": symbol, "leverage": leverage,
             "reconciled_round_trips": len(self.state["round_trips"])})

    def _order(self, *, symbol: str, side: str, quantity: str,
               phase: str, reduce_only: bool) -> dict | None:
        now = self.now_ms()
        recent = [t for t in self.state["transmission_times_ms"]
                  if now - int(t) < 600_000]
        self.state["transmission_times_ms"] = recent
        if len(recent) >= 8 or self.state["transmissions"] >= 200:
            self.journal.append("ORDER_RATE_BLOCK", {
                "window_10m": len(recent),
                "total": self.state["transmissions"]})
            return None
        if phase == "open":
            elapsed = time.monotonic() - self.state["last_new_order_monotonic"]
            if elapsed < 30:
                return None
        self.state["order_seq"] += 1
        oid = b13a_client_order_id(
            self.state["run_id"], symbol, phase, self.state["order_seq"])
        intent = {
            "symbol": symbol, "side": side, "quantity": quantity,
            "client_order_id": oid, "reduce_only": reduce_only, "phase": phase,
        }
        self.journal.append("ORDER_INTENT", intent)
        self.state["transmissions"] += 1
        self.state["transmission_times_ms"].append(now)
        try:
            self._paced(
                self.rest.place_market_order, symbol=symbol, side=side,
                quantity=quantity, client_order_id=oid,
                reduce_only=reduce_only)
        except UnknownExecutionState:
            self.state["unknown_orders"] += 1
            self.journal.append("ORDER_UNKNOWN", intent)
            order = self._resolve_unknown(symbol, oid)
            if order is None:
                self._breach("UNRESOLVED_ORDER_STATE")
                return None
        except (DemoRateLimited, DemoIpBanned, DemoClientHalted):
            self.journal.append("ORDER_TRANSPORT_HALT", {
                **intent, "error_type": "RATE_OR_BAN"})
            self._breach("DEMO_RATE_OR_BAN")
            return None
        except DemoRestError as exc:
            self.state["rejections"] += 1
            self.journal.append(
                "ORDER_REJECTED", {**intent, "error_type": type(exc).__name__})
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
            "avg_price": order.get("avgPrice"), "status": order.get("status")})
        return order

    def _open_position(self, symbol: str, side: int, source_slot: int) -> None:
        if symbol not in self.state["eligible_symbols"]:
            return
        equity = _dec(self._paced(
            self.rest.account_state).get("totalMarginBalance", "0"))
        leverage, risk_fraction = self._leverage()
        stop_fraction = _dec(
            self.freeze["exits"]["stop_loss_fraction_from_fill"])
        open_risk = sum(_dec(p["risk_usdt"])
                        for p in self.state["positions"].values())
        max_open_risk = equity * _dec(
            self.freeze["risk_limits"]["max_aggregate_open_risk_fraction"])
        risk_usdt = min(equity * risk_fraction,
                        max(Decimal("0"), max_open_risk - open_risk))
        if risk_usdt <= 0:
            self.journal.append(
                "INELIGIBLE", {"symbol": symbol, "reason": "OPEN_RISK_CAP"})
            return
        mark = _dec(self._paced(self.rest.mark_price, symbol)["markPrice"])
        max_notional = equity * _dec(
            self.freeze["sizing"]["max_symbol_equity_fraction"])
        target_notional = min(risk_usdt / stop_fraction, max_notional)
        filters = self.filters[symbol]
        lot = filters.get("MARKET_LOT_SIZE") or filters["LOT_SIZE"]
        step = _dec(lot["stepSize"])
        min_qty = _dec(lot["minQty"])
        min_notional = _dec(filters["MIN_NOTIONAL"].get("notional", "0"))
        qty = (target_notional / mark / step).to_integral_value(
            rounding=ROUND_DOWN) * step
        qty = max(qty, min_qty)
        if qty * mark < min_notional:
            qty = ((min_notional / mark / step).to_integral_value(
                rounding=ROUND_DOWN) + 1) * step
        notional = qty * mark
        if notional > max_notional or notional * stop_fraction > risk_usdt * Decimal("1.01"):
            self.journal.append("INELIGIBLE", {
                "symbol": symbol, "reason": "FILTERS_EXCEED_RISK_CAP"})
            return
        self._configure_symbol(symbol)
        order = self._order(
            symbol=symbol, side="BUY" if side > 0 else "SELL",
            quantity=str(qty), phase="open", reduce_only=False)
        if order is None:
            return
        fill = _dec(order.get("avgPrice") or mark)
        stop = fill * (1 - stop_fraction if side > 0 else 1 + stop_fraction)
        tp_fraction = _dec(self.freeze["exits"]
                           ["take_profit_fraction_from_fill"])
        take_profit = fill * (
            1 + tp_fraction if side > 0 else 1 - tp_fraction)
        self.state["positions"][symbol] = {
            "side": side, "quantity": order.get("executedQty", str(qty)),
            "entry_price": str(fill), "entry_intent_mark": str(mark),
            "notional": str(notional), "risk_usdt": str(notional * stop_fraction),
            "stop_price": str(stop), "take_profit_price": str(take_profit),
            "best_price": str(fill), "trailing_active": False,
            "leverage": leverage, "opened_utc": self._iso(),
            "opened_ms": self.now_ms(), "source_slot": source_slot,
        }
        self.journal.append("POSITION_OPENED", {
            "symbol": symbol, **self.state["positions"][symbol]})

    def _close_position(self, symbol: str, reason: str) -> None:
        position = self.state["positions"].get(symbol)
        if position is None:
            return
        intent_mark = _dec(self._paced(
            self.rest.mark_price, symbol)["markPrice"])
        order = self._order(
            symbol=symbol, side="SELL" if position["side"] > 0 else "BUY",
            quantity=str(position["quantity"]), phase="close", reduce_only=True)
        if order is None:
            return
        entry = _dec(position["entry_price"])
        exit_price = _dec(order.get("avgPrice") or intent_mark)
        qty = _dec(order.get("executedQty") or position["quantity"])
        direction = Decimal(position["side"])
        gross = (exit_price - entry) * qty * direction
        fee = (entry + exit_price) * qty * Decimal("0.0005")
        entry_slippage = (
            (entry - _dec(position["entry_intent_mark"])) * qty * direction)
        exit_slippage = (intent_mark - exit_price) * qty * direction
        funding = Decimal("0")
        net = gross - fee + funding
        rt = {
            "symbol": symbol, "side": position["side"],
            "entry_price": str(entry), "exit_price": str(exit_price),
            "quantity": str(qty), "leverage": position["leverage"],
            "stop_price": position["stop_price"],
            "take_profit_price": position["take_profit_price"],
            "risk_usdt": position["risk_usdt"],
            "fee_estimate_usdt": str(fee),
            "funding_observed_usdt": str(funding),
            "entry_slippage_usdt": str(entry_slippage),
            "exit_slippage_usdt": str(exit_slippage),
            "gross_pnl_usdt": str(gross), "net_pnl_usdt": str(net),
            "opened_utc": position["opened_utc"], "closed_utc": self._iso(),
            "reason": reason,
            "cost_note": "fee uses frozen taker schedule; funding 0 unless observed",
        }
        self.state["round_trips"].append(rt)
        del self.state["positions"][symbol]
        self.journal.append("ROUND_TRIP", rt)

    def _monitor_exits(self) -> None:
        exits = self.freeze["exits"]
        trailing_activation = _dec(exits["trailing_activation_fraction"])
        trailing_distance = _dec(exits["trailing_distance_fraction"])
        max_ms = int(exits["max_holding_minutes"]) * 60_000
        for symbol in list(self.state["positions"]):
            p = self.state["positions"][symbol]
            price = _dec(self._paced(self.rest.mark_price, symbol)["markPrice"])
            side = int(p["side"])
            entry = _dec(p["entry_price"])
            best = _dec(p["best_price"])
            best = max(best, price) if side > 0 else min(best, price)
            p["best_price"] = str(best)
            favorable = (price / entry - 1) * Decimal(side)
            if favorable >= trailing_activation:
                p["trailing_active"] = True
            if ((side > 0 and price <= _dec(p["stop_price"]))
                    or (side < 0 and price >= _dec(p["stop_price"]))):
                self._close_position(symbol, "STOP_LOSS")
            elif ((side > 0 and price >= _dec(p["take_profit_price"]))
                  or (side < 0 and price <= _dec(p["take_profit_price"]))):
                self._close_position(symbol, "TAKE_PROFIT")
            elif p["trailing_active"] and (
                    (side > 0 and price <= best * (1 - trailing_distance))
                    or (side < 0 and price >= best * (1 + trailing_distance))):
                self._close_position(symbol, "TRAILING_EXIT")
            elif self.now_ms() - int(p["opened_ms"]) >= max_ms:
                self._close_position(symbol, "TIME_EXIT")

    def transform_decision(self, decision: dict) -> dict:
        slot = int(decision.get("slot_ms", 0))
        close_dt = datetime.fromtimestamp(
            (slot + M15_MS) / 1000, timezone.utc)
        day = close_dt.date().isoformat()
        if self.state.get("signal_day") != day:
            self.state["signal_day"] = day
            self.state["signal_delta"] = {}
        diagnostics = decision.get("diagnostics", {})
        if (decision.get("on_hour") and
                int(decision.get("hour_utc_close", -1)) == 16):
            delta = {}
            for symbol in self.state["eligible_symbols"]:
                z = diagnostics.get(symbol, {}).get("z_daymom")
                if z is None or abs(float(z)) < 1.10 or abs(float(z)) >= 1.25:
                    continue
                delta[symbol] = 0.0625 if float(z) > 0 else -0.0625
            self.state["signal_delta"] = delta
        targets = {
            symbol: float(weight) for symbol, weight
            in decision.get("targets", {}).items()
            if symbol in self.state["eligible_symbols"]
        }
        for symbol, weight in self.state["signal_delta"].items():
            targets[symbol] = targets.get(symbol, 0.0) + float(weight)
        if (close_dt.hour, close_dt.minute) >= (23, 45):
            targets = {}
            self.state["signal_delta"] = {}
        transformed = {**decision, "targets": targets,
                       "source_variant": "B_LOWER_THRESHOLD"}
        self.journal.append("B13A_SIGNAL", {
            "slot_ms": slot, "closed_bar_utc": close_dt.isoformat(),
            "features": {
                s: {"z_daymom": diagnostics.get(s, {}).get("z_daymom"),
                    "vol_compressed":
                        diagnostics.get(s, {}).get("vol_compressed")}
                for s in targets
            },
            "score": {s: abs(float(w)) for s, w in targets.items()},
            "targets": targets,
            "reason": "B13 families; DAY_TSMOM threshold frozen at 1.10",
        })
        return transformed

    def apply_decision(self, decision: dict) -> None:
        super().apply_decision(self.transform_decision(decision))

    def _flatten_all(self, reason: str, *, positions=None, orders=None) -> None:
        # Scope estricto: jamás cancela DOGE/XRP ni otras campañas.
        try:
            for order in (orders if orders is not None else self._scoped_orders()):
                oid = order.get("clientOrderId", "")
                if oid.startswith("b13a-"):
                    self._paced(self.rest.cancel_order, order["symbol"], oid)
            for symbol in list(self.state["positions"]):
                self._close_position(symbol, reason)
        finally:
            self.journal.append("FLATTEN", {"reason": reason, "scope": "B13A"})

    def _write_checkpoint(self) -> None:
        self.checkpoint.write({
            "campaign_id": self.config["campaign_id"],
            "config_sha256": self.freeze_sha,
            "state": self.state,
            "journal_last_sha256": self.journal.last_hash,
        })

    def try_resume(self) -> bool:
        doc = self.checkpoint.read()
        if doc is None:
            return False
        if doc.get("config_sha256") != self.freeze_sha:
            raise Demo72Error("checkpoint B13A con otro freeze")
        self.state = doc["state"]
        if not self.state.get("run_id"):
            return False
        if self.rest is None:
            self.rest = self.build_rest()
        # Resume/close puede ser el primer uso del cliente en este proceso.
        # Sincroniza antes de la primera request firmada; Binance Demo rechaza
        # timestamps del host adelantados aunque estén dentro de recvWindow.
        server = self._paced(self.rest.server_time)
        clock_offset_ms = int(server - self.now_ms())
        self.rest.set_timestamp_provider(
            lambda: time.time_ns() // 1_000_000 + clock_offset_ms)
        exchange = {p["symbol"] for p in self._scoped_positions()}
        local = set(self.state["positions"])
        if exchange != local:
            raise Demo72Error(
                f"reconciliación B13A FAIL exchange={sorted(exchange)} "
                f"local={sorted(local)}")
        self.journal.append(
            "RESUME", {"run_id": self.state["run_id"],
                       "shadow_cursor": self.state["shadow_cursor"]})
        return True

    def final_close(self, classification_hint: str | None = None) -> dict:
        self.state["halted_final"] = True
        self._flatten_all("THREE_HOUR_CLOSE")
        positions = self._scoped_positions()
        orders = self._scoped_orders()
        technical = {
            "journal": self.journal.verify_chain()["ok"],
            "positions_zero": len(positions) == 0,
            "open_orders_zero": len(orders) == 0,
            "unknown_orders_zero": self.state["unknown_orders"] == 0,
            "risk_violations_zero": self.state["risk_violations"] == 0,
            "mainnet_blocked": self.rest.base_url
            == "https://demo-fapi.binance.com",
        }
        rts = self.state["round_trips"]
        activity = {
            "round_trips_10": len(rts) >= 10,
            "symbols_4": len({r["symbol"] for r in rts}) >= 4,
            "long": any(r["side"] > 0 for r in rts),
            "short": any(r["side"] < 0 for r in rts),
        }
        net = sum(_dec(r["net_pnl_usdt"]) for r in rts)
        if classification_hint:
            classification = classification_hint
        elif not all(technical.values()):
            classification = "B13A_3H_INVALID_TECHNICAL"
        elif not all(activity.values()):
            classification = "B13A_3H_INSUFFICIENT_ACTIVITY"
        elif net > 0:
            classification = "B13A_3H_PRELIMINARY_POSITIVE"
        else:
            classification = "B13A_3H_PRELIMINARY_NEGATIVE"
        result = {
            "schema": "track-b-b13a-demo-economic-3h-result-v1",
            "campaign_id": self.config["campaign_id"],
            "run_id": self.state["run_id"],
            "classification": classification,
            "closed_utc": self._iso(),
            "technical": technical,
            "activity": activity,
            "round_trips": rts,
            "gross_pnl_usdt": str(sum(
                _dec(r["gross_pnl_usdt"]) for r in rts)),
            "net_pnl_usdt": str(net),
            "transmissions": self.state["transmissions"],
            "profitable_strategy_demonstrated": False,
        }
        RESULT_PATH.parent.mkdir(parents=True, exist_ok=True)
        RESULT_PATH.write_text(
            json.dumps(result, indent=1, sort_keys=True) + "\n",
            encoding="utf-8", newline="\n")
        result_sha = hashlib.sha256(RESULT_PATH.read_bytes()).hexdigest()
        with open(MARKER_PATH, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps({
                "phase": "COMPLETED", "run_id": self.state["run_id"],
                "classification": classification,
                "result_sha256": result_sha, "rerun_allowed": False,
                "completed_utc": self._iso(),
            }, sort_keys=True) + "\n")
        self.state["classification"] = classification
        self.state["final_emitted"] = True
        self._write_checkpoint()
        return result

    def run(self, *, duration_seconds: float = 10_800,
            poll_seconds: float = 5.0, sleep=None) -> dict:
        sleep = sleep or time.sleep
        resumed = self.try_resume()
        if not resumed:
            self.preflight()
            self.open_marker_exact_once()
            self.state["started_utc"] = self._iso()
            self.state["deadline_utc"] = self._iso(
                self.now_ms() + int(duration_seconds * 1000))
            self._write_checkpoint()
        deadline = time.monotonic() + duration_seconds
        last_account_check = 0.0
        while time.monotonic() < deadline and not self.state["halted_final"]:
            try:
                for decision in self._read_new_shadow_decisions():
                    self.apply_decision(decision)
                self._monitor_exits()
                if time.monotonic() - last_account_check >= 120:
                    last_account_check = time.monotonic()
                    account = self._paced(self.rest.account_state)
                    self._check_risk(_dec(account["totalMarginBalance"]))
                    self.state["consecutive_rest_errors"] = 0
                self._write_checkpoint()
            except (DemoIpBanned, DemoClientHalted):
                self.kill.activate("DEMO_CLIENT_HALTED")
                self.state["halted_final"] = True
                break
            except (DemoRateLimited, DemoRestError) as exc:
                self.state["consecutive_rest_errors"] += 1
                self.journal.append(
                    "REST_ERROR", {"error_type": type(exc).__name__,
                                   "consecutive":
                                       self.state["consecutive_rest_errors"]})
                if self.state["consecutive_rest_errors"] >= 3:
                    self.kill.activate("THREE_CONSECUTIVE_REST_ERRORS")
                    self.state["halted_final"] = True
                    break
            sleep(poll_seconds)
        hint = ("B13A_3H_INVALID_TECHNICAL"
                if self.kill.active else None)
        return self.final_close(hint)


def campaign_run_dir() -> Path:
    from b10alpha import download as dl
    return dl.data_root(dl.load_config()) / "b13a" / "demo_economic_3h"


def shadow_forward_dir() -> Path:
    from b10alpha import download as dl
    return dl.data_root(dl.load_config()) / "b13" / "shadow" / "forward"


def main(argv=None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=[
        "preflight", "run", "status", "reconcile", "close"])
    parser.add_argument("--seconds", type=float, default=10_800)
    args = parser.parse_args(argv)
    campaign = B13AEconomicCampaign(
        run_dir=campaign_run_dir(), shadow_dir=shadow_forward_dir())
    if args.command == "preflight":
        report = campaign.preflight()
        print(json.dumps(report, indent=1, sort_keys=True, default=str))
        return 0
    if args.command == "run":
        result = campaign.run(duration_seconds=args.seconds)
        print(json.dumps({
            "classification": result["classification"],
            "run_id": result["run_id"]}, indent=1))
        return 0
    if args.command == "status":
        doc = campaign.checkpoint.read()
        print(json.dumps(
            doc["state"] if doc else {"status": "SIN_CAMPAÑA"},
            indent=1, sort_keys=True, default=str))
        return 0
    if args.command == "reconcile":
        resumed = campaign.try_resume()
        result = {
            "status": "PASS" if resumed else "NO_CAMPAIGN",
            "journal": campaign.journal.verify_chain(),
        }
        print(json.dumps(result, indent=1, sort_keys=True))
        return 0 if resumed else 1
    if args.command == "close":
        if not campaign.try_resume():
            raise Demo72Error("no existe campaña B13A")
        result = campaign.final_close()
        print(json.dumps({"classification": result["classification"]}, indent=1))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
