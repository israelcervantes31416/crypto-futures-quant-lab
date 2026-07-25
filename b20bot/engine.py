"""B20 end-to-end orchestrator; shadow by default, Demo only with a permit."""
from __future__ import annotations

import hashlib
import json
import logging
import logging.handlers
import time
from dataclasses import replace
from pathlib import Path

from .alerts import AlertManager
from .alpha import AlphaEnsemble
from .champion import ChampionRegistry, ModelCard
from .config import load_config, runtime_root
from .dashboard import DashboardServer
from .execution import (
    DemoAdapter, ExecutionController, ExecutionOptimizer, ManagedPosition,
    TradeManager, client_order_id)
from .market import (
    IpBanned, KLINE_INTERVALS, MarketEvent, MarketState,
    MultiplexedMarketStream, PublicRest, RateLimited, UniverseManager)
from .models import ProbabilisticEstimator
from .portfolio import PortfolioAllocator, PortfolioRiskMonitor
from .ranking import RankingEngine
from .regime import RegimeDetector
from .safety import (
    AccountArbiter, KillSwitch, ProcessLock)
from .storage import B20Store, CriticalEvidence
from .types import (
    AllocationDecision, DataQuality, Direction, ExecutionPlan,
    FeatureSnapshot)


class EngineError(RuntimeError):
    pass


def _now_ms() -> int:
    return time.time_ns() // 1_000_000


def _kline_event(symbol: str, interval: str, row: list,
                 received_ms: int) -> MarketEvent:
    payload = {
        "open_time_ms": int(row[0]), "close_time_ms": int(row[6]),
        "open": float(row[1]), "high": float(row[2]),
        "low": float(row[3]), "close": float(row[4]),
        "volume": float(row[5]), "quote_volume": float(row[7]),
        "trades": int(row[8]), "closed": True,
        "taker_buy_base": float(row[9])}
    stable = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(
        f"{symbol}|{interval}|{row[0]}|{stable}".encode()).hexdigest()
    return MarketEvent(
        event_id=f"b20evt-{digest[:28]}", symbol=symbol,
        kind=f"kline_{interval}", event_time_ms=int(row[6]),
        received_time_ms=int(received_ms), sequence=int(row[0]),
        source="BINANCE_PUBLIC_REST_BOOTSTRAP", payload=payload)


def configure_logging(root: Path, *, rotate_bytes: int,
                      backups: int) -> logging.Logger:
    root.mkdir(parents=True, exist_ok=True)
    identity = hashlib.sha256(
        str(root.resolve()).encode("utf-8")).hexdigest()[:12]
    logger = logging.getLogger(f"b20.{identity}")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        handler = logging.handlers.RotatingFileHandler(
            root / "b20.log", maxBytes=int(rotate_bytes),
            backupCount=int(backups), encoding="utf-8")
        handler.setFormatter(logging.Formatter(
            "%(asctime)sZ %(levelname)s %(message)s"))
        logger.addHandler(handler)
    return logger


class B20Engine:
    def __init__(self, *, root: Path | None = None,
                 public_rest=None, stream=None, demo_adapter=None,
                 process_probe=None, now_ms=None, sleep=None) -> None:
        self.config = load_config()
        self.root = Path(root or runtime_root())
        self.root.mkdir(parents=True, exist_ok=True)
        self.now_ms = now_ms or _now_ms
        self.sleep = sleep or time.sleep
        self.store = B20Store(self.root / "state.sqlite3")
        self.evidence = CriticalEvidence(self.root)
        self.alerts = AlertManager(
            self.root / "alerts.jsonl", now_ms=self.now_ms)
        operations = self.config["operations"]
        self.logger = configure_logging(
            self.root / "logs",
            rotate_bytes=operations["log_rotate_bytes"],
            backups=operations["log_backups"])
        universe = self.config["universe"]
        self.universe = UniverseManager(
            universe["seed"], scout_min=universe["scout_size_min"],
            scout_max=universe["scout_size_max"],
            core_min=universe["core_size_min"],
            core_max=universe["core_size_max"],
            always=universe["always_present"],
            promotion_cycles=universe["promotion_cycles"],
            degradation_cycles=universe["degradation_cycles"])
        initial_core = list(dict.fromkeys(
            universe["always_present"] + universe["seed"]))
        self.universe.core = initial_core[:universe["core_size_min"]]
        self.market = MarketState(universe["seed"])
        self.public_rest = public_rest or PublicRest(universe["seed"])
        self.stream = stream or MultiplexedMarketStream(
            self.universe.scout, self.universe.core)
        self.regime_detector = RegimeDetector()
        self.alpha = AlphaEnsemble()
        ranking = self.config["ranking"]
        self.estimator = ProbabilisticEstimator(
            fee_maker=ranking["fee_rate_maker"],
            fee_taker=ranking["fee_rate_taker"],
            minimum_calibration=self.config["models"][
                "minimum_calibration_observations"])
        penalties = ranking["penalties"]
        self.ranking = RankingEngine(
            risk_penalty=penalties["risk"],
            uncertainty_penalty=penalties["uncertainty"],
            correlation_penalty=penalties["correlation"],
            liquidity_penalty=penalties["liquidity"],
            cost_safety_multiplier=ranking[
                "expected_cost_safety_multiplier"])
        portfolio = self.config["portfolio"]
        self.allocator = PortfolioAllocator(
            normal_risk=portfolio["normal_risk_fraction"],
            strong_risk=portfolio["strong_risk_fraction"],
            exceptional_risk=portfolio["exceptional_risk_fraction"],
            maximum_risk=portfolio["maximum_risk_fraction"],
            maximum_open_risk=portfolio[
                "maximum_open_risk_fraction"],
            maximum_positions=portfolio["maximum_positions"],
            maximum_symbol_notional=portfolio[
                "maximum_symbol_notional_fraction"],
            maximum_absolute_btc_beta=portfolio[
                "maximum_absolute_btc_beta"],
            maximum_expected_shortfall=portfolio[
                "maximum_expected_shortfall_fraction"])
        self.risk = PortfolioRiskMonitor(
            daily_loss_stop=portfolio["daily_loss_hard_stop_fraction"],
            campaign_drawdown_stop=portfolio[
                "campaign_drawdown_hard_stop_fraction"])
        execution = self.config["execution"]
        self.optimizer = ExecutionOptimizer(
            safety_multiplier=ranking[
                "expected_cost_safety_multiplier"],
            maximum_slippage_bps=execution[
                "maximum_slippage_bps"],
            maker_queue_timeout=execution[
                "maker_queue_timeout_seconds"])
        trade = self.config["trade_management"]
        hour, minute = map(int, portfolio["forced_flat_utc"].split(":"))
        self.trade_manager = TradeManager(
            maximum_holding_minutes=trade["maximum_holding_minutes"],
            partial_take_profit_r=trade["partial_take_profit_r"],
            partial_fraction=trade["partial_fraction"],
            trailing_atr_multiple=trade["trailing_atr_multiple"],
            maximum_adds=trade["maximum_pyramid_adds"],
            forced_flat_minute_utc=hour * 60 + minute)
        self.kill = KillSwitch(self.root / "kill-switch.json")
        self.process_lock = ProcessLock(
            self.root / operations["process_lock_name"])
        self.account_arbiter = AccountArbiter(
            self.root / operations["account_lock_name"],
            process_probe=process_probe, now_ms=self.now_ms)
        self.demo_adapter = demo_adapter or DemoAdapter(
            self.universe.scout, now_ms=self.now_ms)
        self.controller = ExecutionController(
            self.store, self.evidence, self.demo_adapter, self.kill,
            now_ms=self.now_ms, sleep=self.sleep)
        champion = self.config["champion_challenger"]
        self.registry = ChampionRegistry(
            self.store, self.evidence,
            minimum_observations=champion["minimum_observations"],
            maximum_calibration_error=champion[
                "maximum_calibration_error"],
            now_ms=self.now_ms)
        self._load_or_initialize_models()
        self.stop_path = self.root / "stop.request"
        self.dashboard = DashboardServer(
            operations["dashboard_host"], operations["dashboard_port"],
            status_provider=self.status,
            rankings_provider=self.store.latest_rankings,
            alerts_provider=self.alerts.latest)
        self.mode = "SHADOW"
        self.state = "INITIALIZED"
        self.permit = None
        self.equity = 0.0
        self.initial_equity = 0.0
        self.last_cycle_ms = 0
        self.cycles = 0
        self.events = 0
        self.reconnects = 0
        self.last_regime = "UNCERTAIN"
        self.last_reconciliation = "NOT_RUN"
        self.last_latency_ms = 0
        self.last_preflight = {}
        self._dashboard_started = False
        self._subscription_dirty = False
        self._restore_runtime()

    def _restore_runtime(self) -> None:
        recovered = self.evidence.recover()
        if not recovered:
            return
        self.cycles = max(0, int(recovered.get("cycles", 0)))
        self.events = max(0, int(recovered.get("events", 0)))
        self.last_cycle_ms = max(
            0, int(recovered.get("last_cycle_ms", 0)))
        self.reconnects = max(0, int(recovered.get("reconnects", 0)))
        self.last_regime = str(
            recovered.get("regime", self.last_regime))
        self.last_reconciliation = str(
            recovered.get(
                "reconciliation", self.last_reconciliation))
        self.equity = max(0.0, float(recovered.get("equity", 0.0)))
        self.initial_equity = max(
            0.0, float(recovered.get("initial_equity", 0.0)))
        core = [
            symbol for symbol in recovered.get("core", ())
            if symbol in self.universe.scout]
        if core:
            self.universe.core = list(dict.fromkeys(core))
            if hasattr(self.stream, "update_universe"):
                self.stream.update_universe(
                    self.universe.scout, self.universe.core)
        if self.initial_equity > 0:
            self.risk.initial_equity = self.initial_equity
            self.risk.peak_equity = max(
                self.initial_equity,
                float(recovered.get(
                    "peak_equity", self.initial_equity)))
            self.risk.day_start_equity = max(
                1e-12, float(recovered.get(
                    "day_start_equity", self.initial_equity)))
            day_id = recovered.get("risk_day_id")
            self.risk.day_id = (
                None if day_id is None else int(day_id))

    def _load_or_initialize_models(self) -> None:
        rows = self.store.connection.execute(
            "SELECT payload_json FROM model_registry").fetchall()
        if rows:
            for row in rows:
                card = ModelCard(**json.loads(row["payload_json"]))
                self.registry.cards[card.model_id] = card
                if card.role == "CHAMPION":
                    self.registry.champion_id = card.model_id
            return
        self.registry.register_champion(ModelCard(
            model_id=self.config["champion_challenger"]["champion_id"],
            version="1.0", role="CHAMPION", frozen=True,
            features=(
                "MOMENTUM_MULTI_HORIZON",
                "BREAKOUT_AFTER_COMPRESSION",
                "CROSS_SECTIONAL_RELATIVE_MOMENTUM",
                "REGIME_CONDITIONAL_MEAN_REVERSION"),
            max_drawdown=1.0))
        self.registry.register_challenger(ModelCard(
            model_id="B20-DERIVATIVES-MICROSTRUCTURE-V1",
            version="1.0", role="SHADOW_CHALLENGER", frozen=False,
            features=(
                "FUNDING_BASIS_OPEN_INTEREST",
                "LIQUIDATION_EXPANSION",
                "ORDER_FLOW_IMBALANCE_MICROPRICE",
                "BTC_ETH_PROPAGATION")))
        self.registry.register_challenger(ModelCard(
            model_id="B20-SEQUENTIAL-EWMA-V1",
            version="1.0", role="SHADOW_CHALLENGER", frozen=False,
            features=("SEQUENTIAL_RETURN_STATE",)))

    def bootstrap(self, *, intervals=KLINE_INTERVALS,
                  limit=50) -> dict:
        started = self.now_ms()
        requests = 0
        inserted = 0
        for symbol in self.universe.core:
            for interval in intervals:
                for row in self.public_rest.klines(
                        symbol, interval, limit=limit):
                    event = _kline_event(
                        symbol, interval, row, self.now_ms())
                    if self.store.insert_event(event):
                        self.market.ingest(event)
                        inserted += 1
                requests += 1
            try:
                oi = self.public_rest.open_interest(symbol)
                event = self.market.set_open_interest(
                    symbol, float(oi.get("openInterest", 0)),
                    int(oi.get("time", self.now_ms())))
                self.store.insert_event(event)
                premium = self.public_rest.premium_index(symbol)
                event = MarketEvent(
                    event_id=f"b20-premium-{symbol}-{started}",
                    symbol=symbol, kind="mark_price",
                    event_time_ms=int(premium.get("time", self.now_ms())),
                    received_time_ms=self.now_ms(), sequence=started,
                    source="BINANCE_PUBLIC_REST",
                    payload={
                        "mark_price": float(premium.get("markPrice", 0)),
                        "index_price": float(premium.get("indexPrice", 0)),
                        "funding_rate": float(
                            premium.get("lastFundingRate", 0)),
                        "next_funding_time_ms": int(
                            premium.get("nextFundingTime", 0))})
                if self.store.insert_event(event):
                    self.market.ingest(event)
                requests += 2
            except Exception as exc:
                self.alerts.emit(
                    "WARN", "BOOTSTRAP_LOW_FREQUENCY",
                    type(exc).__name__, {"symbol": symbol})
            self._heartbeat()
        result = {
            "status": "PASS" if inserted else "FAIL",
            "symbols": len(self.universe.core),
            "events_inserted": inserted, "requests": requests,
            "elapsed_ms": self.now_ms() - started}
        self.evidence.append("PUBLIC_BOOTSTRAP", result)
        return result

    def preflight(self, *, request_demo=False) -> dict:
        arbiter = self.account_arbiter.status()
        demo = {
            "status": "NOT_AVAILABLE", "reconciliation": {
                "status": "NOT_RUN", "unknown_orders": None,
                "foreign_positions": None}}
        try:
            demo = self.demo_adapter.preflight(
                self.store.positions())
            self.equity = float(demo.get("equity_demo", 0))
            if self.initial_equity == 0 and self.equity > 0:
                self.initial_equity = self.equity
                self.risk.initialize(self.equity, self.now_ms())
            self.last_reconciliation = demo[
                "reconciliation"]["status"]
        except Exception as exc:
            self.alerts.emit(
                "WARN", "DEMO_PREFLIGHT_UNAVAILABLE",
                type(exc).__name__)
        classification = "SHADOW_READY"
        if request_demo:
            if arbiter["status"] == "ACCOUNT_BUSY_SHADOW_ONLY":
                classification = "ACCOUNT_BUSY_SHADOW_ONLY"
            elif demo.get("status") == "PASS":
                try:
                    self.permit = self.account_arbiter.acquire_permit(
                        demo["eligible_symbols"], demo["reconciliation"],
                        ttl_ms=24 * 60 * 60 * 1000)
                    self.mode = "DEMO"
                    classification = "DEMO_READY"
                    self.evidence.append(
                        "EXECUTION_PERMIT",
                        {"permit_id": self.permit.permit_id,
                         "mode": "DEMO",
                         "symbols": self.permit.symbols})
                except Exception as exc:
                    classification = "ACCOUNT_BUSY_SHADOW_ONLY"
                    self.alerts.emit(
                        "WARN", "ACCOUNT_ARBITER_BLOCK",
                        type(exc).__name__)
            else:
                classification = "DEMO_PREFLIGHT_FAIL_SHADOW_ONLY"
        result = {
            "status": (
                "PASS" if classification in {
                    "SHADOW_READY", "DEMO_READY",
                    "ACCOUNT_BUSY_SHADOW_ONLY"} else "FAIL"),
            "classification": classification,
            "mode": self.mode, "arbiter": arbiter, "demo": demo,
            "mainnet_authenticated_blocked": True,
            "profitable_strategy_demonstrated": False}
        self.last_preflight = result
        self.evidence.append("PREFLIGHT", result)
        return result

    def run_cycle(self) -> list:
        started = self.now_ms()
        snapshots = self.market.snapshots(
            started,
            stale_after_ms=self.config["data"][
                "kline_stale_after_seconds"] * 1000)
        for snapshot in snapshots.values():
            self.store.upsert_features(snapshot)
        if self.mode == "DEMO":
            self._refresh_demo_risk()
            local = self.store.positions()
            stale_positions = [
                symbol for symbol in local
                if snapshots.get(symbol) is None
                or snapshots[symbol].quality in {
                    DataQuality.STALE, DataQuality.GAP}]
            if stale_positions:
                self.kill.activate("STALE_POSITION_DATA")
                self.alerts.emit(
                    "CRITICAL", "STALE_POSITION_DATA",
                    "position data is not safe for autonomous management",
                    {"symbols": stale_positions})
        scout, core = self.universe.update(snapshots)
        if hasattr(self.stream, "update_universe"):
            self._subscription_dirty = (
                self.stream.update_universe(scout, core)
                or self._subscription_dirty)
        regime = self.regime_detector.detect(snapshots, started)
        self.last_regime = regime.regime.value
        signals = self.alpha.evaluate_all(snapshots, regime)
        forecasts = {}
        for symbol, rows in signals.items():
            score, _ = self.alpha.aggregate(rows)
            forecasts[symbol] = self.estimator.forecast(
                symbol, snapshots[symbol], rows, score, started)
        rankings = self.ranking.rank(
            snapshots, signals, forecasts, regime)
        self.store.replace_rankings(rankings)
        self.registry.drift.update(
            sum(row.net_edge for row in rankings) / max(len(rankings), 1))
        if (self.mode == "DEMO" and self.permit is not None
                and not self.kill.active):
            self._manage_positions(snapshots, rankings)
            self._open_allocations(snapshots, forecasts, rankings)
        self.cycles += 1
        self.last_cycle_ms = started
        self.last_latency_ms = self.now_ms() - started
        self._heartbeat()
        return rankings

    def _refresh_demo_risk(self) -> None:
        try:
            report = self.demo_adapter.preflight(
                self.store.positions())
            reconciliation = report["reconciliation"]
            self.last_reconciliation = reconciliation["status"]
            if report.get("status") != "PASS":
                raise EngineError("Demo risk refresh failed")
            self.equity = float(report["equity_demo"])
            allowed, reason = self.risk.check(
                self.equity, self.now_ms())
            if not allowed:
                self.kill.activate(reason)
                self.alerts.emit(
                    "CRITICAL", reason,
                    "portfolio hard stop activated")
                return
            renewal_margin_ms = 5 * 60 * 1000
            if (self.permit is not None
                    and self.permit.expires_ms - self.now_ms()
                    <= renewal_margin_ms):
                self.permit = self.account_arbiter.renew_permit(
                    self.permit, reconciliation,
                    ttl_ms=24 * 60 * 60 * 1000)
                self.evidence.append("EXECUTION_PERMIT_RENEWED", {
                    "permit_id": self.permit.permit_id,
                    "expires_ms": self.permit.expires_ms})
        except Exception as exc:
            self.kill.activate("DEMO_RISK_REFRESH_FAIL")
            self.alerts.emit(
                "CRITICAL", "DEMO_RISK_REFRESH_FAIL",
                type(exc).__name__)

    def _open_allocations(self, snapshots, forecasts, rankings) -> None:
        local = self.store.positions()
        open_risk = sum(
            float(row.get("risk_fraction", 0))
            for row in local.values())
        allocations = self.allocator.allocate(
            rankings, snapshots, forecasts, self.equity,
            existing_open_risk=open_risk,
            existing_positions=len(local))
        by_symbol = {row.symbol: row for row in rankings}
        for index, allocation in enumerate(allocations):
            if allocation.symbol in local:
                continue
            intent = (
                f"b20-open-{self.last_cycle_ms}-"
                f"{allocation.symbol}-{index}")
            plan = self.optimizer.plan(
                allocation, by_symbol[allocation.symbol],
                snapshots[allocation.symbol], intent_id=intent)
            if not plan.allowed:
                continue
            try:
                self.demo_adapter.configure(
                    self.permit, allocation.symbol,
                    allocation.leverage)
                result = self.controller.execute(
                    self.permit, plan, self.store.positions())
                result = self._settle_plan(
                    plan, result, snapshots[allocation.symbol])
                if result.get("status") == "FILLED":
                    payload = self.store.positions()[allocation.symbol]
                    price = float(result.get("avgPrice", 0))
                    side = 1 if allocation.direction == Direction.LONG else -1
                    stop = price * (
                        1 - side * allocation.stop_distance_fraction)
                    payload.update({
                        "opened_ms": self.now_ms(),
                        "stop_price": stop,
                        "initial_risk_per_unit": abs(price - stop),
                        "highest_price": price,
                        "lowest_price": price,
                        "adds": 0, "partial_done": False,
                        "risk_fraction": allocation.risk_fraction,
                        "leverage": allocation.leverage})
                    self.store.upsert_position(
                        allocation.symbol, self.now_ms(), payload)
            except Exception as exc:
                self.kill.activate("EXECUTION_FAILURE")
                self.alerts.emit(
                    "CRITICAL", "EXECUTION_FAILURE",
                    type(exc).__name__,
                    {"symbol": allocation.symbol})
                break

    def _manage_positions(self, snapshots, rankings) -> None:
        by_symbol = {row.symbol: row for row in rankings}
        open_risk = sum(
            float(row.get("risk_fraction", 0))
            for row in self.store.positions().values())
        for symbol, payload in list(self.store.positions().items()):
            snapshot = snapshots.get(symbol)
            if snapshot is None:
                self.kill.activate("POSITION_SYMBOL_MISSING")
                continue
            direction = (
                Direction.LONG if float(
                    payload["signed_quantity"]) > 0 else Direction.SHORT)
            price = float(payload.get("entry_price", 0))
            position = ManagedPosition(
                symbol=symbol, direction=direction,
                quantity=abs(float(payload["signed_quantity"])),
                entry_price=price,
                stop_price=float(payload.get("stop_price", price)),
                opened_ms=int(payload.get("opened_ms", self.now_ms())),
                initial_risk_per_unit=float(
                    payload.get("initial_risk_per_unit", price * 0.01)),
                highest_price=float(payload.get("highest_price", price)),
                lowest_price=float(payload.get("lowest_price", price)),
                adds=int(payload.get("adds", 0)),
                partial_done=bool(payload.get("partial_done", False)))
            ranking = by_symbol[symbol]
            actions = self.trade_manager.manage(
                position, snapshot, self.now_ms(),
                edge_alive=ranking.net_edge > 0)
            terminal_action = False
            for action in actions:
                if action.kind == "TRAIL":
                    self.trade_manager.update_stop(
                        position, action.new_stop)
                    payload["stop_price"] = position.stop_price
                    self.store.upsert_position(
                        symbol, self.now_ms(), payload)
                elif action.kind in {"CLOSE", "PARTIAL"}:
                    terminal_action = True
                    fraction = action.fraction
                    quantity = position.quantity * fraction
                    current_price = snapshot.values["last_price"]
                    allocation = AllocationDecision(
                        symbol=symbol,
                        direction=(
                            Direction.SHORT
                            if direction == Direction.LONG
                            else Direction.LONG),
                        risk_fraction=0.0,
                        notional=quantity * current_price,
                        margin=quantity * current_price,
                        leverage=1, stop_distance_fraction=0.0,
                        expected_shortfall=0.0, reason=action.reason)
                    intent = (
                        f"b20-close-{self.now_ms()}-{symbol}-"
                        f"{action.kind}")
                    plan = self.optimizer.plan(
                        allocation, ranking, snapshot,
                        intent_id=intent, reduce_only=True)
                    try:
                        result = self.controller.execute(
                            self.permit, plan,
                            self.store.positions())
                        self._settle_plan(plan, result, snapshot)
                    except Exception as exc:
                        self.kill.activate("REDUCE_ONLY_CLOSE_FAIL")
                        self.alerts.emit(
                            "CRITICAL", "REDUCE_ONLY_CLOSE_FAIL",
                            type(exc).__name__, {"symbol": symbol})
                    break
            if not terminal_action and not self.kill.active:
                self._maybe_pyramid(
                    position, payload, snapshot, ranking, open_risk)

    def _maybe_pyramid(self, position, payload, snapshot,
                       ranking, open_risk) -> None:
        same_direction = (
            ranking.decision == position.direction)
        add_risk = float(payload.get("risk_fraction", 0)) * 0.5
        action = self.trade_manager.pyramid(
            position, snapshot,
            new_confirmation=(
                same_direction
                and ranking.net_edge
                > 3.0 * ranking.expected_cost),
            aggregate_risk_after=open_risk + add_risk,
            maximum_aggregate_risk=self.config[
                "portfolio"]["maximum_open_risk_fraction"])
        if action is None:
            return
        price = float(snapshot.values["last_price"])
        add_quantity = position.quantity * action.fraction
        leverage = int(payload.get("leverage", 2))
        allocation = AllocationDecision(
            symbol=position.symbol,
            direction=position.direction,
            risk_fraction=add_risk,
            notional=add_quantity * price,
            margin=add_quantity * price / max(leverage, 1),
            leverage=leverage,
            stop_distance_fraction=(
                abs(price - position.stop_price) / max(price, 1e-12)),
            expected_shortfall=ranking.risk,
            reason=action.reason)
        intent = (
            f"b20-add-{self.now_ms()}-{position.symbol}-"
            f"{position.adds + 1}")
        plan = self.optimizer.plan(
            allocation, ranking, snapshot, intent_id=intent)
        if not plan.allowed:
            return
        before_r = (
            (price - position.entry_price)
            / max(position.initial_risk_per_unit, 1e-12)
            * (1 if position.direction == Direction.LONG else -1))
        try:
            result = self.controller.execute(
                self.permit, plan, self.store.positions())
            result = self._settle_plan(plan, result, snapshot)
            if result.get("status") == "FILLED":
                position.adds += 1
                current = self.store.positions()[position.symbol]
                current.update({
                    **payload, "signed_quantity": current[
                        "signed_quantity"],
                    "entry_price": current["entry_price"],
                    "adds": position.adds,
                    "risk_fraction": (
                        float(payload.get("risk_fraction", 0))
                        + add_risk)})
                self.store.upsert_position(
                    position.symbol, self.now_ms(), current)
                self.evidence.append("PYRAMID_ADD", {
                    "symbol": position.symbol,
                    "add_number": position.adds,
                    "r_before": before_r,
                    "risk_fraction_before": float(
                        payload.get("risk_fraction", 0)),
                    "risk_fraction_after": current["risk_fraction"],
                    "winner_only": before_r > 0})
        except Exception as exc:
            self.kill.activate("PYRAMID_EXECUTION_FAIL")
            self.alerts.emit(
                "CRITICAL", "PYRAMID_EXECUTION_FAIL",
                type(exc).__name__,
                {"symbol": position.symbol})

    def _settle_plan(self, plan, response, snapshot):
        if response.get("status") not in {"NEW", "PARTIALLY_FILLED"}:
            return response
        phase = "close" if plan.reduce_only else "open"
        original_id = client_order_id(plan.intent_id, phase)
        settled = self.controller.await_order(
            plan, original_id,
            attempts=max(1, plan.queue_timeout_seconds),
            interval=1.0)
        if settled is not None:
            return settled
        price = float(snapshot.values.get("last_price", 0))
        buffer = plan.maximum_slippage_bps / 10_000
        replacement_plan = replace(
            plan,
            intent_id=f"{plan.intent_id}-replace-1",
            style=(
                "TAKER" if plan.reduce_only
                else "MARKETABLE_LIMIT"),
            limit_price=(
                None if plan.reduce_only else price * (
                    1 + buffer
                    if plan.direction == Direction.LONG
                    else 1 - buffer)),
            urgency=1.0, fill_probability=0.95)
        replaced = self.controller.cancel_replace(
            self.permit, plan, replacement_plan, original_id,
            replacement_number=1)
        if replaced.get("status") in {"NEW", "PARTIALLY_FILLED"}:
            replacement_id = client_order_id(
                replacement_plan.intent_id, phase)
            terminal = self.controller.await_order(
                replacement_plan, replacement_id,
                attempts=max(1, replacement_plan.queue_timeout_seconds),
                interval=1.0)
            if terminal is not None:
                return terminal
            self.demo_adapter.rest.cancel_order(
                replacement_plan.symbol, replacement_id)
            self.evidence.append("ORDER_QUEUE_TIMEOUT_CANCEL", {
                "intent_id": replacement_plan.intent_id,
                "client_order_id": replacement_id,
                "symbol": replacement_plan.symbol})
            return {"status": "CANCELED"}
        return replaced

    def _refresh_low_frequency(self) -> None:
        """Poll low-frequency public fields for the dynamic core."""
        for symbol in tuple(self.universe.core):
            try:
                response = self.public_rest.open_interest(symbol)
                event = self.market.set_open_interest(
                    symbol, float(response.get("openInterest", 0)),
                    int(response.get("time", self.now_ms())))
                if self.store.insert_event(event):
                    self.events += 1
            except RateLimited as exc:
                self.alerts.emit(
                    "WARN", "PUBLIC_REST_RATE_LIMIT",
                    "honoring Retry-After",
                    {"retry_after_seconds": exc.retry_after})
                self.sleep(max(0.0, exc.retry_after))
                return
            except IpBanned:
                self.kill.activate("PUBLIC_REST_HTTP_418")
                self.alerts.emit(
                    "CRITICAL", "PUBLIC_REST_HTTP_418",
                    "public REST halted after HTTP 418")
                return
            except Exception as exc:
                self.alerts.emit(
                    "WARN", "LOW_FREQUENCY_REFRESH",
                    type(exc).__name__, {"symbol": symbol})

    def _safe_flatten(self, reason: str) -> bool:
        """Best-effort Demo flatten under the existing execution permit."""
        if self.mode != "DEMO" or self.permit is None:
            return True
        positions = self.store.positions()
        if not positions:
            return True
        self.evidence.append("SAFE_FLATTEN_START", {
            "reason": reason, "symbols": sorted(positions)})
        for index, (symbol, payload) in enumerate(
                list(positions.items())):
            signed = float(payload.get("signed_quantity", 0.0))
            if abs(signed) <= 1e-12:
                continue
            plan = ExecutionPlan(
                intent_id=(
                    f"b20-safe-flatten-{self.now_ms()}-"
                    f"{symbol}-{index}"),
                symbol=symbol,
                direction=(
                    Direction.SHORT if signed > 0
                    else Direction.LONG),
                style="TAKER", quantity=abs(signed),
                limit_price=None, reduce_only=True,
                urgency=1.0, fill_probability=1.0,
                queue_timeout_seconds=1,
                maximum_slippage_bps=float(
                    self.config["execution"][
                        "maximum_slippage_bps"]),
                expected_cost=0.0, expected_net_edge=0.0,
                allowed=True, block_reason=None)
            try:
                response = self.controller.execute(
                    self.permit, plan, self.store.positions())
                if response.get("status") != "FILLED":
                    raise EngineError(
                        "safe flatten did not reach FILLED")
            except Exception as exc:
                self.kill.activate("SAFE_FLATTEN_FAIL")
                self.alerts.emit(
                    "CRITICAL", "SAFE_FLATTEN_FAIL",
                    type(exc).__name__, {"symbol": symbol})
                self.evidence.append("SAFE_FLATTEN_FAIL", {
                    "reason": reason, "symbol": symbol,
                    "error": type(exc).__name__})
                return False
        remaining = self.store.positions()
        success = not remaining
        self.evidence.append("SAFE_FLATTEN_RESULT", {
            "reason": reason, "status": (
                "PASS" if success else "FAIL"),
            "remaining_symbols": sorted(remaining)})
        return success

    def run(self, *, request_demo=False, max_cycles=None,
            connect_stream=True, bootstrap=True) -> dict:
        self.process_lock.acquire()
        if self.stop_path.is_file():
            self.stop_path.unlink()
        try:
            if not self._dashboard_started:
                self.dashboard.start()
                self._dashboard_started = True
            self.state = "STARTING"
            self._heartbeat()
            preflight = self.preflight(request_demo=request_demo)
            if preflight["status"] != "PASS":
                raise EngineError("preflight failed")
            if bootstrap:
                boot = self.bootstrap()
                if boot["status"] != "PASS":
                    raise EngineError("public bootstrap failed")
            self.state = "RUNNING"
            self.run_cycle()
            if max_cycles is not None and self.cycles >= max_cycles:
                flattened = self._safe_flatten("MAX_CYCLES")
                self.state = "STOPPED" if flattened else "KILLED"
                self._heartbeat()
                return self.status()
            if not connect_stream:
                flattened = self._safe_flatten("STREAM_DISABLED")
                self.state = "STOPPED" if flattened else "KILLED"
                self._heartbeat()
                return self.status()
            self.stream.connect()
            self._subscription_dirty = False
            next_cycle = self.now_ms() + (
                self.config["data"]["decision_cycle_seconds"] * 1000)
            next_low_frequency = self.now_ms() + 300_000
            next_heartbeat = self.now_ms()
            reconnect_attempt = 0
            while not self.stop_path.is_file() and not self.kill.active:
                try:
                    event = self.stream.receive()
                    reconnect_attempt = 0
                    if event is not None:
                        if self.store.insert_event(event):
                            self.market.ingest(event)
                            self.events += 1
                    if self.now_ms() >= next_heartbeat:
                        self._heartbeat()
                        next_heartbeat = self.now_ms() + (
                            self.config["operations"][
                                "heartbeat_seconds"] * 1000)
                    if self.now_ms() >= next_cycle:
                        self.run_cycle()
                        if self._subscription_dirty:
                            self.stream.reconnect(0)
                            self._subscription_dirty = False
                            self.reconnects += 1
                        next_cycle = self.now_ms() + (
                            self.config["data"][
                                "decision_cycle_seconds"] * 1000)
                        if (max_cycles is not None
                                and self.cycles >= max_cycles):
                            break
                    if self.now_ms() >= next_low_frequency:
                        self._refresh_low_frequency()
                        next_low_frequency = self.now_ms() + 300_000
                except Exception as exc:
                    self.alerts.emit(
                        "WARN", "PUBLIC_STREAM_RECONNECT",
                        type(exc).__name__)
                    self.stream.reconnect(reconnect_attempt)
                    reconnect_attempt += 1
                    self.reconnects += 1
            terminal_reason = (
                "KILL_SWITCH" if self.kill.active
                else "STOP_REQUEST")
            self._safe_flatten(terminal_reason)
            self.state = (
                "KILLED" if self.kill.active else "STOPPED")
            self._heartbeat()
            return self.status()
        except Exception as exc:
            self.state = (
                "KILLED" if self.kill.active else "FAILED")
            self._safe_flatten("ENGINE_EXCEPTION")
            self.alerts.emit(
                "CRITICAL", "ENGINE_TERMINATED",
                type(exc).__name__)
            self._heartbeat()
            raise
        finally:
            try:
                self.stream.close()
            except Exception:
                pass
            if self.permit is not None:
                self.account_arbiter.release()
                self.permit = None
            if self._dashboard_started:
                self.dashboard.stop()
                self._dashboard_started = False
            self.process_lock.release()

    def _heartbeat(self) -> None:
        now = self.now_ms()
        metrics = {
            "cycles_total": float(self.cycles),
            "events_total": float(self.events),
            "cycle_latency_ms": float(self.last_latency_ms),
            "equity_demo": float(self.equity),
            "positions_open": float(len(self.store.positions())),
            "stream_reconnects": float(self.reconnects),
        }
        self.store.record_metrics(
            now, metrics, {"mode": self.mode, "state": self.state})
        self.store.heartbeat(
            "engine", now, self.state, {
                "mode": self.mode, "cycle": self.cycles,
                "events": self.events,
                "last_cycle_ms": self.last_cycle_ms})
        self.evidence.write_checkpoint({
            "state": self.state, "mode": self.mode,
            "cycles": self.cycles, "events": self.events,
            "last_cycle_ms": self.last_cycle_ms,
            "regime": self.last_regime,
            "core": list(self.universe.core),
            "reconnects": self.reconnects,
            "reconciliation": self.last_reconciliation,
            "equity": self.equity,
            "initial_equity": self.initial_equity,
            "peak_equity": self.risk.peak_equity,
            "day_start_equity": self.risk.day_start_equity,
            "risk_day_id": self.risk.day_id,
            "heartbeat_ms": now,
            "profitable_strategy_demonstrated": False})
        self.store.set_runtime_state("engine", now, {
            "state": self.state, "mode": self.mode,
            "cycles": self.cycles, "events": self.events,
            "heartbeat_ms": now})

    def request_stop(self) -> None:
        self.stop_path.write_text(
            json.dumps({"requested_ms": self.now_ms()}) + "\n",
            encoding="utf-8", newline="\n")

    def close(self) -> None:
        if self._dashboard_started:
            self.dashboard.stop()
            self._dashboard_started = False
        self.store.close()
        for handler in list(self.logger.handlers):
            handler.close()
            self.logger.removeHandler(handler)

    def reconcile(self) -> dict:
        report = self.demo_adapter.preflight(
            self.store.positions())
        result = report["reconciliation"]
        self.last_reconciliation = result["status"]
        self.evidence.append("RECONCILIATION", result)
        return result

    def status(self) -> dict:
        equity = self.equity
        initial = self.initial_equity
        net = equity - initial if equity and initial else 0.0
        drawdown = (
            max(0.0, (initial - equity) / initial)
            if initial > 0 else 0.0)
        models = self.registry.status()
        rankings = self.store.latest_rankings()
        return {
            "state": self.state, "mode": self.mode,
            "cycles": self.cycles, "events": self.events,
            "equity": equity, "gross_pnl": net,
            "net_pnl": net, "fees": 0.0, "funding": 0.0,
            "drawdown": drawdown,
            "positions": len(self.store.positions()),
            "open_risk": sum(
                float(row.get("risk_fraction", 0))
                for row in self.store.positions().values()),
            "ranking": len(rankings),
            "decisions": sum(
                row.get("decision") in {"LONG", "SHORT"}
                for row in rankings),
            "abstentions": sum(
                row.get("decision") == "FLAT" for row in rankings),
            "regime": self.last_regime,
            "streams": {
                "configured": len(self.stream.streams),
                "reconnects": self.reconnects},
            "latency_ms": self.last_latency_ms,
            "reconciliation": self.last_reconciliation,
            "champion": models["champion_id"],
            "challengers": models["challengers"],
            "drift": models["drift"],
            "kill": self.kill.state(),
            "alerts": len(self.alerts.latest()),
            "dashboard": (
                f"http://{self.config['operations']['dashboard_host']}:"
                f"{self.dashboard.port}"),
            "preflight_classification": self.last_preflight.get(
                "classification"),
            "profitable_strategy_demonstrated": False,
        }
