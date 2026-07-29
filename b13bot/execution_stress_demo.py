"""B13A Demo execution stress. Every fill is EXECUTION_STRESS_NOT_ALPHA."""
from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from decimal import Decimal, ROUND_DOWN
from pathlib import Path

from b2data import artifacts as b2art
from b8realtime.demo_auth import EnvFileCredentialProvider
from b8realtime.demo_rest import (DemoClientHalted, DemoIpBanned,
                                  DemoRateLimited, DemoRestError,
                                  UnknownExecutionState)

from .aggressive_demo import B13AEconomicRest
from .demo72 import RestPacer, _dec
from .journal13 import CheckpointStore13, HashChainJournal
from .runner13 import REPO

CONFIG_PATH = REPO / "configs/track_b/b13a_demo_execution_stress_v1.0.json"
MARKER_PATH = REPO / "docs/gates/b13a/evidence/B13A_DEMO_EXECUTION_STRESS_CONSUMPTION.jsonl"
RESULT_PATH = REPO / "docs/gates/b13a/evidence/B13A_DEMO_EXECUTION_STRESS_RESULT.json"


class ExecutionStressError(RuntimeError):
    pass


def load_config() -> tuple[dict, str]:
    doc = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    digest = hashlib.sha256(b2art.canonical_json_bytes(doc)).hexdigest()
    if (doc["classification"] != "EXECUTION_STRESS_NOT_ALPHA"
            or doc["rest_base"] != "https://demo-fapi.binance.com"
            or doc["mainnet_blocked"] is not True
            or doc["profitability_credit"] is not False):
        raise ExecutionStressError("freeze stress Demo inválido")
    return doc, digest


def stress_oid(run_id: str, symbol: str, phase: str, seq: int) -> str:
    token = hashlib.sha256(
        f"{run_id}|{symbol}|{phase}|{seq}".encode()).hexdigest()[:18]
    value = f"B13ASTRESS_{phase[:1]}{token}"
    if len(value) > 36:
        raise ExecutionStressError("clientOrderId stress inválido")
    return value


class StressRest(B13AEconomicRest):
    def place_limit_order(self, *, symbol: str, side: str, quantity: str,
                          price: str, client_order_id: str) -> dict:
        if symbol not in self.b13_symbols:
            raise DemoRestError("símbolo stress no autorizado")
        return self._request("POST", "/fapi/v1/order", {
            "symbol": symbol, "side": side, "type": "LIMIT",
            "timeInForce": "GTC", "quantity": quantity, "price": price,
            "newClientOrderId": client_order_id,
        }, signed=True, unknown_on_transport=True)


class ExecutionStressCampaign:
    def __init__(self, run_dir: Path, *, rest: StressRest | None = None,
                 sleep=None, wall_time=None) -> None:
        self.config, self.config_sha = load_config()
        self.run_dir = Path(run_dir)
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.rest = rest
        self.sleep = sleep or time.sleep
        self.wall_time = wall_time or time.time
        self.pacer = RestPacer(rate=1, burst=5, sleep=self.sleep)
        self.journal = HashChainJournal(self.run_dir / "journal.jsonl")
        self.checkpoint = CheckpointStore13(self.run_dir / "checkpoint.json")
        self.filters = {}
        self.state = {
            "run_id": None, "equity_initial": None, "equity_peak": None,
            "round_trips": [], "transmissions": 0, "transmission_times_ms": [],
            "order_seq": 0, "positions": {}, "open_orders": {},
            "unknown_orders": 0, "rejections": 0, "risk_violations": 0,
            "partial_fills": 0, "cancel_replace": 0,
            "duplicate_probe": None, "final_flat": False,
        }

    def now_ms(self) -> int:
        return int(self.wall_time() * 1000)

    def iso(self) -> str:
        return datetime.fromtimestamp(
            self.wall_time(), timezone.utc).isoformat(timespec="seconds")

    def paced(self, fn, *args, **kwargs):
        self.pacer.acquire()
        return fn(*args, **kwargs)

    def build_rest(self) -> StressRest:
        provider = EnvFileCredentialProvider()
        if not provider.available():
            raise ExecutionStressError("credenciales Demo externas ausentes")
        return StressRest(provider.load(), self.config["symbols"])

    def preflight(self) -> dict:
        if self.rest is None:
            self.rest = self.build_rest()
        server = self.paced(self.rest.server_time)
        offset = int(server - self.now_ms())
        self.rest.set_timestamp_provider(
            lambda: time.time_ns() // 1_000_000 + offset)
        mode = self.paced(self.rest.position_mode)
        account = self.paced(self.rest.account_state)
        equity = _dec(account["totalMarginBalance"])
        info = self.paced(self.rest.exchange_info)
        by_symbol = {s["symbol"]: s for s in info.get("symbols", [])}
        eligible = []
        for symbol in self.config["symbols"]:
            entry = by_symbol.get(symbol)
            if not entry or entry.get("status") != "TRADING":
                continue
            filters = {f["filterType"]: f for f in entry["filters"]}
            if "MIN_NOTIONAL" in filters and (
                    "MARKET_LOT_SIZE" in filters or "LOT_SIZE" in filters):
                self.filters[symbol] = filters
                eligible.append(symbol)
        positions = []
        orders = []
        for symbol in eligible:
            positions.extend(self.paced(self.rest.positions, symbol))
            orders.extend(self.paced(self.rest.open_orders, symbol))
        residual = [p for p in positions
                    if abs(float(p.get("positionAmt", 0))) > 0]
        checks = {
            "demo_host": self.rest.base_url
            == "https://demo-fapi.binance.com",
            "clock": abs(offset) < 60_000,
            "one_way": mode.get("dualSidePosition") in (False, "false"),
            "two_symbols": len(eligible) == 2,
            "flat": not residual,
            "open_orders_zero": not orders,
            "equity_positive": equity > 0,
        }
        report = {
            "classification": "EXECUTION_STRESS_NOT_ALPHA",
            "checks": checks, "eligible_symbols": eligible,
            "clock_offset_ms": offset, "equity_demo": str(equity),
            "official_rate_limits": info.get("rateLimits", []),
            "status": "PASS" if all(checks.values()) else "FAIL",
        }
        if report["status"] != "PASS":
            raise ExecutionStressError(
                f"preflight stress FAIL: {[k for k,v in checks.items() if not v]}")
        self.state["equity_initial"] = str(equity)
        self.state["equity_peak"] = str(equity)
        self.journal.append("PREFLIGHT", report)
        self._checkpoint()
        return report

    def marker(self) -> dict:
        records = []
        if MARKER_PATH.is_file():
            records = [json.loads(line) for line in
                       MARKER_PATH.read_text(encoding="utf-8").splitlines()
                       if line.strip()]
        if any(r["phase"] == "COMPLETED" for r in records):
            raise ExecutionStressError("stress Demo ya consumido")
        opened = [r for r in records if r["phase"] == "OPENED"]
        if opened:
            if opened[0]["config_sha256"] != self.config_sha:
                raise ExecutionStressError("marker con otro config")
            self.state["run_id"] = opened[0]["run_id"]
            return opened[0]
        run_id = ("b13a-stress-"
                  + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
        record = {
            "phase": "OPENED", "run_id": run_id,
            "campaign_id": self.config["campaign_id"],
            "config_sha256": self.config_sha,
            "classification": "EXECUTION_STRESS_NOT_ALPHA",
            "rerun_allowed": False, "opened_utc": self.iso(),
        }
        MARKER_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(MARKER_PATH, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(record, sort_keys=True) + "\n")
        self.state["run_id"] = run_id
        return record

    def _checkpoint(self) -> None:
        self.checkpoint.write({
            "config_sha256": self.config_sha, "state": self.state,
            "journal_last_sha256": self.journal.last_hash,
        })

    def _transmission_allowed(self) -> bool:
        now = self.now_ms()
        recent = [t for t in self.state["transmission_times_ms"]
                  if now - int(t) < 600_000]
        self.state["transmission_times_ms"] = recent
        return (len(recent) < self.config["max_transmissions_per_10_minutes"]
                and self.state["transmissions"]
                < self.config["max_transmissions_total"])

    def _submit_market(self, symbol: str, side: str, qty: str,
                       phase: str, reduce_only: bool) -> dict:
        if not self._transmission_allowed():
            raise ExecutionStressError("límite interno de transmisiones")
        self.state["order_seq"] += 1
        oid = stress_oid(
            self.state["run_id"], symbol, phase, self.state["order_seq"])
        intent = {
            "symbol": symbol, "side": side, "quantity": qty,
            "client_order_id": oid, "reduce_only": reduce_only,
            "classification": "EXECUTION_STRESS_NOT_ALPHA",
        }
        self.journal.append("ORDER_INTENT", intent)
        self.state["transmissions"] += 1
        self.state["transmission_times_ms"].append(self.now_ms())
        try:
            self.paced(
                self.rest.place_market_order, symbol=symbol, side=side,
                quantity=qty, client_order_id=oid,
                reduce_only=reduce_only)
        except UnknownExecutionState:
            self.state["unknown_orders"] += 1
        except (DemoRateLimited, DemoIpBanned, DemoClientHalted) as exc:
            raise ExecutionStressError(type(exc).__name__) from None
        for _ in range(15):
            try:
                order = self.paced(self.rest.query_order, symbol, oid)
            except DemoRestError:
                self.sleep(1)
                continue
            if order.get("status") == "PARTIALLY_FILLED":
                self.state["partial_fills"] += 1
                self.journal.append("PARTIAL_FILL", {
                    "symbol": symbol, "client_order_id": oid,
                    "executedQty": order.get("executedQty")})
            if order.get("status") == "FILLED":
                self.journal.append("ORDER_FILLED", {
                    **intent, "avg_price": order.get("avgPrice"),
                    "executed_qty": order.get("executedQty")})
                return order
            self.sleep(1)
        raise ExecutionStressError("orden market sin fill conciliado")

    def _count_transmission(self) -> None:
        if not self._transmission_allowed():
            raise ExecutionStressError("límite interno de transmisiones")
        self.state["transmissions"] += 1
        self.state["transmission_times_ms"].append(self.now_ms())

    def execution_probes(self) -> None:
        """LIMIT/cancel/replace y clientOrderId duplicado, siempre lejos del mercado."""
        symbol = self.config["symbols"][0]
        mark = _dec(self.paced(self.rest.mark_price, symbol)["markPrice"])
        filters = self.filters[symbol]
        lot = filters["LOT_SIZE"]
        step = _dec(lot["stepSize"])
        min_qty = _dec(lot["minQty"])
        min_notional = _dec(filters["MIN_NOTIONAL"].get("notional", "0"))
        price_filter = filters.get("PRICE_FILTER", {})
        tick = _dec(price_filter.get("tickSize", "0.01"))
        price = ((mark * Decimal("0.5") / tick).to_integral_value(
            rounding=ROUND_DOWN) * tick)
        qty = max(
            min_qty,
            ((min_notional / price / step).to_integral_value(
                rounding=ROUND_DOWN) + 1) * step)
        for replacement in range(2):
            self.state["order_seq"] += 1
            oid = stress_oid(
                self.state["run_id"], symbol, f"limit{replacement}",
                self.state["order_seq"])
            self._count_transmission()
            self.journal.append("LIMIT_INTENT", {
                "symbol": symbol, "side": "BUY", "quantity": str(qty),
                "price": str(price), "client_order_id": oid,
                "classification": "EXECUTION_STRESS_NOT_ALPHA"})
            self.paced(
                self.rest.place_limit_order, symbol=symbol, side="BUY",
                quantity=str(qty), price=str(price), client_order_id=oid)
            self.state["open_orders"][oid] = symbol
            if replacement == 0:
                self._count_transmission()
                rejected = False
                try:
                    self.paced(
                        self.rest.place_limit_order, symbol=symbol, side="BUY",
                        quantity=str(qty), price=str(price),
                        client_order_id=oid)
                except DemoRestError:
                    rejected = True
                self.state["duplicate_probe"] = (
                    "REJECTED_AS_EXPECTED" if rejected
                    else "UNEXPECTED_ACCEPT_OR_UNKNOWN")
                self.journal.append("DUPLICATE_CLIENT_ID_PROBE", {
                    "client_order_id": oid,
                    "result": self.state["duplicate_probe"]})
                if not rejected:
                    raise ExecutionStressError(
                        "clientOrderId duplicado no fue rechazado")
            self._count_transmission()
            self.paced(self.rest.cancel_order, symbol, oid)
            self.state["open_orders"].pop(oid, None)
            self.state["cancel_replace"] += 1
            self.journal.append("LIMIT_CANCELLED", {
                "symbol": symbol, "client_order_id": oid,
                "replacement": replacement})
        self._checkpoint()

    def _minimum_quantity(self, symbol: str, price: Decimal) -> Decimal:
        filters = self.filters[symbol]
        lot = filters.get("MARKET_LOT_SIZE") or filters["LOT_SIZE"]
        step = _dec(lot["stepSize"])
        min_qty = _dec(lot["minQty"])
        min_notional = _dec(filters["MIN_NOTIONAL"].get("notional", "0"))
        qty = max(min_qty, (min_notional / price / step).to_integral_value(
            rounding=ROUND_DOWN) * step)
        while qty * price < min_notional:
            qty += step
        return qty

    def _risk_ok(self) -> None:
        equity = _dec(self.paced(
            self.rest.account_state)["totalMarginBalance"])
        e0 = _dec(self.state["equity_initial"])
        peak = max(_dec(self.state["equity_peak"]), equity)
        self.state["equity_peak"] = str(peak)
        loss = (e0 - equity) / e0
        dd = (peak - equity) / peak
        if (loss > _dec(self.config["campaign_loss_fraction_max"])
                or dd > _dec(self.config["drawdown_fraction_max"])):
            self.state["risk_violations"] += 1
            raise ExecutionStressError("stress risk limit")

    def round_trip(self, index: int) -> dict:
        symbol = self.config["symbols"][index % len(self.config["symbols"])]
        side = "BUY" if index % 2 == 0 else "SELL"
        close_side = "SELL" if side == "BUY" else "BUY"
        leverage = self.config["leverage_cycle"][
            index % len(self.config["leverage_cycle"])]
        self.paced(self.rest.set_b13a_leverage, symbol, leverage)
        try:
            self.paced(self.rest.set_isolated, symbol, "ISOLATED")
        except DemoRestError:
            pass
        mark = _dec(self.paced(self.rest.mark_price, symbol)["markPrice"])
        qty = self._minimum_quantity(symbol, mark)
        max_risk = _dec(self.state["equity_initial"]) * _dec(
            self.config["risk_per_trade_fraction_max"])
        if qty * mark * Decimal("0.01") > max_risk:
            raise ExecutionStressError("mínimo notional excede riesgo stress")
        opened = self._submit_market(
            symbol, side, str(qty), f"open{index}", False)
        self.state["positions"][symbol] = str(qty)
        self._checkpoint()
        self.sleep(self.config["hold_seconds"])
        closed = self._submit_market(
            symbol, close_side, str(qty), f"close{index}", True)
        self.state["positions"].pop(symbol, None)
        entry = _dec(opened.get("avgPrice") or mark)
        exit_price = _dec(closed.get("avgPrice") or mark)
        gross = (exit_price - entry) * qty * (
            Decimal("1") if side == "BUY" else Decimal("-1"))
        fee = (entry + exit_price) * qty * Decimal("0.0005")
        record = {
            "index": index, "symbol": symbol,
            "direction": "LONG" if side == "BUY" else "SHORT",
            "leverage": leverage, "quantity": str(qty),
            "entry_price": str(entry), "exit_price": str(exit_price),
            "gross_pnl_usdt": str(gross),
            "fee_estimate_usdt": str(fee),
            "net_estimate_usdt": str(gross - fee),
            "classification": "EXECUTION_STRESS_NOT_ALPHA",
        }
        self.state["round_trips"].append(record)
        self.journal.append("ROUND_TRIP", record)
        self._risk_ok()
        self._checkpoint()
        return record

    def final_close(self, classification: str) -> dict:
        for symbol in self.config["symbols"]:
            try:
                self.paced(self.rest.cancel_all, symbol)
            except DemoRestError:
                pass
        residual = []
        orders = []
        for symbol in self.config["symbols"]:
            residual.extend([
                p for p in self.paced(self.rest.positions, symbol)
                if abs(float(p.get("positionAmt", 0))) > 0])
            orders.extend(self.paced(self.rest.open_orders, symbol))
        if residual:
            classification = "B13A_DEMO_STRESS_INVALID_TECHNICAL"
        result = {
            "schema": "track-b-b13a-demo-execution-stress-result-v1",
            "classification": classification,
            "pnl_credit": False,
            "round_trips": self.state["round_trips"],
            "round_trips_count": len(self.state["round_trips"]),
            "long_count": sum(
                r["direction"] == "LONG" for r in self.state["round_trips"]),
            "short_count": sum(
                r["direction"] == "SHORT" for r in self.state["round_trips"]),
            "leverages": sorted(set(
                r["leverage"] for r in self.state["round_trips"])),
            "partial_fills_observed": self.state["partial_fills"],
            "cancel_replace_completed": self.state["cancel_replace"],
            "unknown_orders": self.state["unknown_orders"],
            "risk_violations": self.state["risk_violations"],
            "transmissions": self.state["transmissions"],
            "final_positions_zero": not residual,
            "final_open_orders_zero": not orders,
            "journal": self.journal.verify_chain(),
            "profitable_strategy_demonstrated": False,
        }
        RESULT_PATH.parent.mkdir(parents=True, exist_ok=True)
        RESULT_PATH.write_text(
            json.dumps(result, indent=1, sort_keys=True) + "\n",
            encoding="utf-8", newline="\n")
        digest = hashlib.sha256(RESULT_PATH.read_bytes()).hexdigest()
        with open(MARKER_PATH, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps({
                "phase": "COMPLETED", "run_id": self.state["run_id"],
                "classification": classification,
                "result_sha256": digest, "rerun_allowed": False,
                "completed_utc": self.iso(),
            }, sort_keys=True) + "\n")
        self.state["final_flat"] = not residual and not orders
        self._checkpoint()
        return result

    def run(self) -> dict:
        self.preflight()
        self.marker()
        classification = "B13A_DEMO_STRESS_PASS"
        try:
            for index in range(self.config["target_round_trips"]):
                self.round_trip(index)
                if index + 1 < self.config["target_round_trips"]:
                    self.sleep(self.config["round_trip_interval_seconds"])
            self.sleep(self.config["post_roundtrip_probe_cooldown_seconds"])
            self.execution_probes()
        except Exception as exc:  # fail closed and preserve exact type
            classification = "B13A_DEMO_STRESS_INVALID_TECHNICAL"
            self.journal.append(
                "STRESS_ERROR", {"error_type": type(exc).__name__})
        return self.final_close(classification)


def run_dir() -> Path:
    from b10alpha import download as dl
    return dl.data_root(dl.load_config()) / "b13a" / "demo_execution_stress"


def main(argv=None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["preflight", "run", "status"])
    args = parser.parse_args(argv)
    campaign = ExecutionStressCampaign(run_dir())
    if args.command == "preflight":
        report = campaign.preflight()
        print(json.dumps(report, indent=1, sort_keys=True))
        return 0
    if args.command == "run":
        result = campaign.run()
        print(json.dumps({
            "classification": result["classification"],
            "round_trips": result["round_trips_count"]}, indent=1))
        return 0
    doc = campaign.checkpoint.read()
    print(json.dumps(
        doc["state"] if doc else {"status": "SIN_CAMPAÑA"},
        indent=1, sort_keys=True, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
