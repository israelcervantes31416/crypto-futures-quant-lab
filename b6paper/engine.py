"""Motor paper local B6 (B6.1 foundation).

Orquesta replay -> reloj determinista -> estrategia -> broker simulado ->
portfolio -> journal -> artefactos, con la semántica del backtester B34:
decisión al cierre de ``t`` y fill al open de ``t+1`` (lag 1, sin same-bar).
Forced-flat 23:45 UTC garantiza cero exposición overnight. FLAT no genera
órdenes ni fills. Determinista: sin wall-clock ni aleatoriedad.

B6.2 extiende este motor con riesgo, checkpoint, kill switch, reconciliación y
recuperación mediante los ganchos ``_authorize_order`` y ``_after_bar``.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Optional

from .artifacts import RunWriter
from .broker import PaperBroker
from .clock import DeterministicClock
from .config import is_forced_flat_bar, utc_day
from .events import (EVENT_SCHEMA_VERSION, EngineEvent, OrderIntent,
                     PositionState, StrategyDecision)
from .journal import Journal
from .portfolio import Portfolio
from .replay import ACCEPTED, DUPLICATE, REJECTED, ReplayBarSource
from .strategy import Strategy

ORDER_COLUMNS = ["client_order_id", "symbol", "decision_bar_open_ms",
                 "fill_bar_open_ms", "from_exposure", "to_exposure", "side", "reason_code"]
FILL_COLUMNS = ["fill_id", "client_order_id", "symbol", "fill_bar_open_ms", "fill_price",
                "from_exposure", "to_exposure", "turnover", "fee_cost", "slippage_cost"]
POSITION_COLUMNS = ["symbol", "bar_open_ms", "from_exposure", "to_exposure", "exposure",
                    "equity", "realized_pnl", "drawdown_fraction"]


class EngineError(RuntimeError):
    pass


@dataclass
class EngineResult:
    run_id: str
    run_dir: Path
    state: str
    halt_reason: Optional[str]
    summary: dict
    manifest: dict
    event_counts: dict
    orders: list = field(default_factory=list)
    fills: list = field(default_factory=list)


class PaperEngine:
    def __init__(self, *, config: dict, run_id: str, runs_root: Path, strategy: Strategy,
                 allow_overwrite: bool = False, risk_engine=None) -> None:
        self.config = config
        self.run_id = run_id
        self.strategy = strategy
        self.symbols = list(config["market"]["symbols"])
        self.interval_ms = int(config["market"]["interval_ms"])
        self.writer = RunWriter(runs_root, run_id, allow_overwrite=allow_overwrite)
        self.clock = DeterministicClock()
        self.broker = PaperBroker(run_id, interval_ms=self.interval_ms)
        self.portfolio = Portfolio(
            symbols=self.symbols,
            fee_per_side=config["broker"]["fee_per_side_fraction"],
            slippage_bps_per_side=config["broker"]["slippage_bps_per_side"],
            initial_equity=config["portfolio"]["initial_equity"],
        )
        self.risk_engine = risk_engine
        self.journal: Optional[Journal] = None
        self._pending_order = {symbol: None for symbol in self.symbols}
        self._symbol_bar_index = {symbol: 0 for symbol in self.symbols}
        self._last_day = {symbol: None for symbol in self.symbols}
        self._last_executed = {symbol: 0 for symbol in self.symbols}
        self._event_counts: Counter[str] = Counter()
        self._orders: list[dict] = []
        self._fills: list[dict] = []
        self._positions: list[dict] = []
        self._duplicate_count = 0
        self._overnight_positions = 0
        self._halt_reason: Optional[str] = None

    # -- emisión de eventos ----------------------------------------------------
    def _emit(self, event_type: str, timestamp_ms: int, *, symbol: Optional[str] = None,
              reason_code: Optional[str] = None, payload: Optional[dict] = None) -> dict:
        sequence = self.journal.sequence + 1
        event = EngineEvent(
            run_id=self.run_id, event_id=f"{self.run_id}-EV{sequence:06d}",
            event_type=event_type, timestamp_ms=timestamp_ms, symbol=symbol,
            reason_code=reason_code, payload=payload or {},
        )
        self._event_counts[event_type] += 1
        return self.journal.append(event)

    # -- ganchos extendidos por B6.2 ------------------------------------------
    def _authorize_order(self, intent: OrderIntent, bar) -> tuple[bool, str]:
        return True, "OK"

    def _after_bar(self, bar) -> None:
        return None

    def _on_start(self) -> None:
        return None

    def _on_complete(self, state: str) -> None:
        return None

    # -- ciclo principal -------------------------------------------------------
    def run(self, source: ReplayBarSource, *, input_reference: dict) -> EngineResult:
        self.writer.prepare()
        self.journal = Journal(self.writer.journal_path)
        self.writer.write_json("config.snapshot.json", self.config)
        self.writer.write_json("input_reference.json", input_reference)
        self._on_start()

        state = "COMPLETE"
        for classified in source:
            if classified.kind == REJECTED:
                self._handle_rejected(classified)
                state = "HALTED"
                break
            if classified.kind == DUPLICATE:
                self._handle_duplicate(classified)
                continue
            if classified.kind == ACCEPTED:
                halted = self._process_bar(classified.bar)
                if halted:
                    state = "HALTED"
                    break

        if state == "COMPLETE":
            self._emit("RUN_COMPLETED", self._final_timestamp(), reason_code="COMPLETE")
        self._on_complete(state)
        return self._finalize(state)

    def _final_timestamp(self) -> int:
        return self.clock.now_ms if self.clock.now_ms is not None else 0

    def _handle_rejected(self, classified) -> None:
        raw = classified.raw
        timestamp = int(raw.get("bar_open_ms")) if isinstance(raw.get("bar_open_ms"), int) else self._final_timestamp()
        self._emit("BAR_REJECTED", timestamp,
                   symbol=raw.get("symbol") if raw.get("symbol") in self.symbols else None,
                   reason_code=classified.reason_code, payload={"raw_bar_open_ms": raw.get("bar_open_ms")})
        self._halt_reason = classified.reason_code
        self._emit("RUN_HALTED", timestamp, reason_code=classified.reason_code)

    def _handle_duplicate(self, classified) -> None:
        bar = classified.bar
        self._duplicate_count += 1
        self._emit("BAR_DUPLICATE", bar.bar_open_ms, symbol=bar.symbol,
                   reason_code=classified.reason_code, payload=bar.to_payload())

    def _process_bar(self, bar) -> bool:
        symbol = bar.symbol
        t = bar.bar_open_ms
        self.clock.advance_to(t)
        self._emit("BAR_RECEIVED", t, symbol=symbol, reason_code="OK", payload=bar.to_payload())
        self._emit("BAR_ACCEPTED", t, symbol=symbol, reason_code="OK", payload=bar.to_payload())
        self._symbol_bar_index[symbol] += 1

        forced_flat = is_forced_flat_bar(t)
        day = utc_day(t)

        # overnight check: al cruzar de día UTC, la última barra del día previo no pudo
        # quedar con exposición distinta de cero (forced-flat lo garantiza).
        if self._last_day[symbol] is not None and day != self._last_day[symbol] and self._last_executed[symbol] != 0:
            self._overnight_positions += 1

        # -- FILL step (open de t): ejecuta la orden pendiente creada en t-1 -----
        fee_cost = Decimal("0")
        slippage_cost = Decimal("0")
        pending = self._pending_order[symbol]
        previous_exposure = self.portfolio.positions[symbol]
        executed_exposure = previous_exposure
        if pending is not None:
            turnover, fee_cost, slippage_cost = self.portfolio.fill_costs(
                symbol, pending.from_exposure, pending.to_exposure)
            fill = self.broker.fill_order(
                pending, fill_price=bar.open, fill_bar_open_ms=t,
                turnover=turnover, fee_cost=fee_cost, slippage_cost=slippage_cost)
            self.portfolio.register_fill(symbol, pending.to_exposure, t)
            executed_exposure = pending.to_exposure
            self._pending_order[symbol] = None
            self._emit("FILL_CREATED", t, symbol=symbol, reason_code="FILLED",
                       payload=fill.to_payload())
            self._fills.append({column: fill.to_payload()[column] for column in FILL_COLUMNS})
            self._emit("POSITION_CHANGED", t, symbol=symbol, reason_code="FILL",
                       payload=PositionState(EVENT_SCHEMA_VERSION, symbol, executed_exposure, t).to_payload())

        if forced_flat:
            self._emit("FORCED_FLAT", t, symbol=symbol, reason_code="FORCED_FLAT_BAR",
                       payload={"bar_open_ms": t})
            if executed_exposure != 0:
                raise EngineError("forced-flat bar retained exposure")

        # -- contabilidad de la barra (posición ejecutada mantenida durante t) --
        self.portfolio.roll_day(day)
        self.portfolio.account_bar(
            symbol=symbol, executed_exposure=executed_exposure,
            mark_open=bar.open, mark_close=bar.close,
            fee_cost=fee_cost, slippage_cost=slippage_cost)
        if pending is not None or forced_flat:
            self._positions.append({
                "symbol": symbol, "bar_open_ms": t,
                "from_exposure": previous_exposure, "to_exposure": executed_exposure,
                "exposure": executed_exposure,
                "equity": self.portfolio.snapshot()["equity"],
                "realized_pnl": self.portfolio.snapshot()["realized_pnl"],
                "drawdown_fraction": self.portfolio.snapshot()["drawdown_fraction"],
            })

        self._last_day[symbol] = day
        self._last_executed[symbol] = executed_exposure

        # -- DECISION step (cierre de t): objetivo para t+1 --------------------
        halted = self._decide(symbol, bar, t, executed_exposure, forced_flat)
        self._after_bar(bar)
        return halted

    def _decide(self, symbol: str, bar, t: int, current: int, forced_flat: bool) -> bool:
        raw_target = self.strategy.target_exposure(symbol, self._symbol_bar_index[symbol], bar)
        next_bar_open = t + self.interval_ms
        if forced_flat or is_forced_flat_bar(next_bar_open):
            target_next = 0
        elif raw_target is None:
            target_next = current
        else:
            target_next = int(raw_target)

        if target_next == current:
            return False

        decision = StrategyDecision(
            EVENT_SCHEMA_VERSION, self.run_id, symbol, t, target_next,
            self.strategy.name, self.strategy.economic_strategy, "TARGET")
        self._emit("SIGNAL_CREATED", t, symbol=symbol, reason_code="TARGET",
                   payload=decision.to_payload())

        can, reason = self.portfolio.can_transition(current, target_next)
        if not can:
            self._emit("ORDER_REJECTED", t, symbol=symbol, reason_code=reason,
                       payload={"from_exposure": current, "to_exposure": target_next})
            return False

        intent = OrderIntent(EVENT_SCHEMA_VERSION, self.run_id, symbol, t, current, target_next, "TARGET")
        self._emit("ORDER_INTENT_CREATED", t, symbol=symbol, reason_code="TARGET",
                   payload=intent.to_payload())

        allowed, risk_reason = self._authorize_order(intent, bar)
        if not allowed:
            self._emit("ORDER_REJECTED", t, symbol=symbol, reason_code=risk_reason,
                       payload=intent.to_payload())
            return False

        order = self.broker.create_order(intent)
        self._pending_order[symbol] = order
        self._emit("ORDER_ACCEPTED", t, symbol=symbol, reason_code="ACCEPTED",
                   payload=order.to_payload())
        self._orders.append({column: order.to_payload()[column] for column in ORDER_COLUMNS})
        return False

    def _finalize(self, state: str) -> EngineResult:
        self.writer.write_csv("orders.csv", self._orders, ORDER_COLUMNS)
        self.writer.write_csv("fills.csv", self._fills, FILL_COLUMNS)
        self.writer.write_csv("positions.csv", self._positions, POSITION_COLUMNS)
        snapshot = self.portfolio.snapshot()
        summary = {
            "schema": "track-b-b6-paper-run-summary-v1",
            "run_id": self.run_id,
            "paper_system_id": "B6-PAPER-LOCAL-V1",
            "mode": "PAPER_LOCAL",
            "state": state,
            "halt_reason": self._halt_reason,
            "strategy_name": self.strategy.name,
            "economic_strategy_used": bool(self.strategy.economic_strategy),
            "economic_evaluation_performed": False,
            "event_counts": dict(sorted(self._event_counts.items())),
            "total_events": int(sum(self._event_counts.values())),
            "order_count": len(self._orders),
            "fill_count": len(self._fills),
            "duplicate_count": self._duplicate_count,
            "overnight_positions": self._overnight_positions,
            "symbol_bar_counts": dict(sorted(self._symbol_bar_index.items())),
            "final_positions": dict(sorted(self.portfolio.positions.items())),
            "equity": snapshot["equity"],
            "realized_pnl": snapshot["realized_pnl"],
            "max_drawdown_fraction": snapshot["drawdown_fraction"],
            "network_used": False,
            "testnet_used": False,
            "live_used": False,
            "real_orders_sent": False,
            "real_money_used": False,
            "validation_consumed": False,
            "test_consumed": False,
            "oos_consumed": False,
        }
        self.writer.write_json("run_summary.json", summary)
        manifest = self.writer.publish_manifest()
        return EngineResult(
            run_id=self.run_id, run_dir=self.writer.run_dir, state=state,
            halt_reason=self._halt_reason, summary=summary, manifest=manifest,
            event_counts=dict(self._event_counts), orders=self._orders, fills=self._fills)
