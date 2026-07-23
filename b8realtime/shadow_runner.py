"""Orquestador realtime público con shadow paper local y evidencia operativa."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import time

from b6paper.broker import PaperBroker
from b6paper.events import EVENT_SCHEMA_VERSION, MarketBar, OrderIntent
from b6paper.strategy import FLAT, build_strategy

from .artifacts import B8RunWriter
from .bar_builder import FifteenMinuteBarBuilder
from .checkpoint import CheckpointStore
from .clock_sync import ClockSynchronizer
from .events import EventRejected, MarketEvent, ONE_MINUTE_MS
from .gap_recovery import GapRecovery, event_from_rest_kline
from .risk import RiskEngine
from .state import Health, KillSwitch, RuntimeState


@dataclass
class InjectionPlan:
    duplicate_once: bool = False
    reconnect_after_seconds: float | None = None
    checkpoint_recovery_after_seconds: float | None = None


class LocalPaperExecution:
    """Adaptador shadow que reutiliza estrategia y broker B6, sin órdenes externas."""
    def __init__(self, run_id: str, writer: B8RunWriter, risk: RiskEngine,
                 health: Health, *, strategy_name=FLAT,
                 allow_synthetic_test_signal=False) -> None:
        mapped = "SYNTHETIC_PULSE" if strategy_name == "SYNTHETIC_CANARY" else strategy_name
        self.strategy = build_strategy(mapped, allow_synthetic_test_signal=allow_synthetic_test_signal)
        self.writer = writer
        self.risk = risk
        self.health = health
        self.broker = PaperBroker(run_id, interval_ms=900_000)
        self.index = {"BTCUSDT": 0, "ETHUSDT": 0}
        self.exposure = {"BTCUSDT": 0, "ETHUSDT": 0}
        self.pending = {}
        for symbol in self.exposure:
            self.writer.append_csv("positions.csv", {
                "symbol": symbol, "exposure": 0,
                "last_fill_bar_open_ms": "", "source": "B6_PAPER_LOCAL_INITIAL",
            })

    def on_bar(self, event: MarketEvent) -> None:
        symbol = event.symbol
        if symbol in self.pending:
            order, risk_increasing = self.pending.pop(symbol)
            fill = self.broker.fill_order(
                order, fill_price=event.open, fill_bar_open_ms=event.bar_open_time_ms,
                turnover=Decimal(event.open), fee_cost=Decimal("0"), slippage_cost=Decimal("0"))
            self.exposure[symbol] = order.to_exposure
            self.risk.record(symbol=symbol, risk_increasing=risk_increasing, filled=True)
            self.writer.append_csv("fills.csv", fill.to_payload())
            self.writer.append_csv("positions.csv", {
                "symbol": symbol, "exposure": order.to_exposure,
                "last_fill_bar_open_ms": event.bar_open_time_ms, "source": "B6_PAPER_LOCAL",
            })
        self.index[symbol] += 1
        bar = MarketBar(EVENT_SCHEMA_VERSION, symbol, event.bar_open_time_ms, 900_000,
                        event.open, event.high, event.low, event.close)
        target = self.strategy.target_exposure(symbol, self.index[symbol], bar)
        if target is None:
            return
        self.writer.append_csv("decisions.csv", {
            "symbol": symbol, "decision_bar_open_ms": event.bar_open_time_ms,
            "target_exposure": target, "strategy_name": self.strategy.name,
            "economic_strategy": False, "reason_code": "B8_SHADOW_DECISION",
        })
        current = self.exposure[symbol]
        if target == current:
            return
        risk_increasing = current == 0 and target != 0
        self.risk.authorize(
            symbol=symbol, notional=Decimal("1"), risk_increasing=risk_increasing,
            stale=self.health.stale, gap_open=self.health.gaps_open > 0)
        intent = OrderIntent(EVENT_SCHEMA_VERSION, self.broker.run_id, symbol,
                             event.bar_open_time_ms, current, target, "B8_SYNTHETIC_ONLY")
        order = self.broker.create_order(intent)
        self.pending[symbol] = (order, risk_increasing)
        self.writer.append_csv("orders.csv", {**order.to_payload(), "state": "PAPER_PENDING"})


class ShadowRunner:
    def __init__(self, *, config: dict, feed, rest_client, writer: B8RunWriter,
                 supervisor, duration_seconds: float, strategy_name: str = FLAT,
                 allow_synthetic_test_signal: bool = False,
                 injection: InjectionPlan | None = None, monotonic=None) -> None:
        self.config = config
        self.feed = feed
        self.rest = rest_client
        self.writer = writer
        self.supervisor = supervisor
        self.duration_seconds = float(duration_seconds)
        self.injection = injection or InjectionPlan()
        self.monotonic = monotonic or time.monotonic
        self.health = Health()
        self.kill_switch = KillSwitch(writer.path("kill_switch.flag"))
        self.risk = RiskEngine(self.kill_switch, max_notional=Decimal("25"))
        self.builder = FifteenMinuteBarBuilder(config["market"]["symbols"])
        self.gaps = GapRecovery(rest_client, limit=config["resilience"]["rest_backfill_limit"])
        self.clock = ClockSynchronizer(rest_client, max_abs_offset_ms=config["resilience"]["clock_max_abs_offset_ms"])
        self.checkpoint = CheckpointStore(writer.path("checkpoint.json"))
        self.paper = LocalPaperExecution(writer.run_id, writer, self.risk, self.health,
                                         strategy_name=strategy_name,
                                         allow_synthetic_test_signal=allow_synthetic_test_signal)
        self.counts = {
            "market_events": 0, "bars_1m": 0, "bars_15m": 0,
            "duplicates_rejected": 0, "gaps_recovered": 0,
            "reconnects": 0, "checkpoint_recoveries": 0,
        }
        self._duplicate_injected = False
        self._reconnect_injected = False
        self._recovery_injected = False
        self.final_reconciliation = None

    def _record_health(self, reason: str) -> None:
        self.health.reason = reason
        self.health.connection_generation = self.feed.connection_generation
        self.health.reconnects = self.feed.reconnect_count
        self.health.last_heartbeat_monotonic_ns = time.monotonic_ns()
        self.writer.append_jsonl("health.jsonl", self.health.to_record())
        self.supervisor.heartbeat()

    def _write_checkpoint(self) -> None:
        self.checkpoint.write({
            "run_id": self.writer.run_id,
            "last_open": self.feed.guard.last_open,
            "connection_generation": self.feed.connection_generation,
            "counts": self.counts,
        })

    def recover_checkpoint(self) -> None:
        document = self.checkpoint.read()
        if document is None or document.get("run_id") != self.writer.run_id:
            raise RuntimeError("checkpoint recovery identity mismatch")
        last_open = document.get("last_open")
        if not isinstance(last_open, dict) or set(last_open) != set(self.feed.symbols):
            raise RuntimeError("checkpoint recovery symbol mismatch")
        for symbol, value in last_open.items():
            if value is not None and (not isinstance(value, int) or value % ONE_MINUTE_MS):
                raise RuntimeError("checkpoint recovery timestamp invalid")
            current = self.feed.guard.last_open[symbol]
            if current is not None and value is not None and value < current:
                raise RuntimeError("checkpoint would regress event state")
            self.feed.guard.last_open[symbol] = value if current is None else current
        self.counts["checkpoint_recoveries"] += 1
        self.writer.append_jsonl("reconciliation.jsonl", {
            "event": "CHECKPOINT_RECOVERY", "status": "PASS",
            "connection_generation": self.feed.connection_generation,
        })

    def _bootstrap(self) -> None:
        server_ms = self.clock.status.server_time_ms
        latest_open = (server_ms // ONE_MINUTE_MS - 1) * ONE_MINUTE_MS
        start = latest_open - 14 * ONE_MINUTE_MS
        for symbol in self.feed.symbols:
            rows = self.rest.klines(symbol, interval="1m", start_time=start,
                                    end_time=latest_open + ONE_MINUTE_MS - 1, limit=15)
            if len(rows) != 15:
                raise RuntimeError("bootstrap did not return fifteen bars")
            for index, row in enumerate(rows):
                event = event_from_rest_kline(
                    row, symbol=symbol, generation=self.feed.connection_generation,
                    sequence=-15 + index)
                self.feed.guard.accept(event)
                self._accept_event(event)
        self.health.bootstrap_complete = True
        self.health.gaps_open = 0
        self.health.stale = False
        self.feed.last_closed_receive_monotonic = self.monotonic()

    def _accept_event(self, event: MarketEvent) -> None:
        self.counts["market_events"] += 1
        self.counts["bars_1m"] += 1
        self.writer.append_jsonl("market_events.jsonl", event.to_record())
        self.writer.append_csv("bars_1m.csv", event.to_record())
        bar = self.builder.add(event)
        if bar is not None:
            self.counts["bars_15m"] += 1
            self.writer.append_csv("bars_15m.csv", bar.to_record())
            if self.health.decision_ready():
                self.paper.on_bar(bar)
        self._write_checkpoint()

    def _process_live_event(self, event: MarketEvent) -> None:
        previous = self.feed.guard.last_open[event.symbol]
        if previous is not None and event.bar_open_time_ms > previous + ONE_MINUTE_MS:
            self.health.gaps_open += 1
            recovered = self.gaps.recover(
                symbol=event.symbol, previous_open_ms=previous,
                current_open_ms=event.bar_open_time_ms,
                generation=self.feed.connection_generation,
                sequence_start=self.feed.local_sequence + 1)
            for missing in recovered:
                self.feed.guard.accept(missing)
                self._accept_event(missing)
            self.counts["gaps_recovered"] += len(recovered)
            self.health.gaps_open -= 1
        try:
            self.feed.guard.accept(event)
        except EventRejected as exc:
            if exc.reason == "DUPLICATE_EVENT":
                self.counts["duplicates_rejected"] += 1
                return
            raise
        self.health.stale = False
        self._accept_event(event)

    def _apply_injections(self, elapsed: float) -> None:
        if (self.injection.reconnect_after_seconds is not None
                and elapsed >= self.injection.reconnect_after_seconds
                and not self._reconnect_injected):
            self.feed.request_local_reconnect()
            self._reconnect_injected = True
        if (self.injection.checkpoint_recovery_after_seconds is not None
                and elapsed >= self.injection.checkpoint_recovery_after_seconds
                and not self._recovery_injected):
            self.recover_checkpoint()
            self._recovery_injected = True

    def _reconcile_final(self) -> dict:
        flat = all(value == 0 for value in self.paper.exposure.values())
        no_pending = not self.paper.pending and not self.paper.broker.open_orders
        passed = flat and no_pending and self.health.gaps_open == 0
        record = {
            "phase": "FINAL", "status": "PASS" if passed else "FAIL",
            "positions": dict(self.paper.exposure),
            "open_orders": len(self.paper.broker.open_orders),
            "gaps_open": self.health.gaps_open,
            "reason": "SHADOW_FLAT_RECONCILED" if passed else "SHADOW_STATE_MISMATCH",
        }
        self.writer.append_jsonl("reconciliation.jsonl", record)
        self.final_reconciliation = record
        if not passed:
            self.kill_switch.activate("FINAL_RECONCILIATION_FAIL")
            raise RuntimeError("final shadow reconciliation failed")
        return record

    def run(self) -> dict:
        started = self.monotonic()
        state = "HALTED"
        error = None
        self.supervisor.acquire()
        try:
            self.supervisor.transition(RuntimeState.BOOTSTRAPPING, "CONNECTING")
            self.feed.connect()
            clock = self.clock.sync()
            self.health.clock_synchronized = clock.synchronized
            self._bootstrap()
            self.health.state = RuntimeState.HEALTHY
            self.supervisor.transition(RuntimeState.HEALTHY, "REALTIME_READY")
            self._record_health("REALTIME_READY")
            reconnect_attempt = 0
            while not self.supervisor.stop_requested and self.monotonic() - started < self.duration_seconds:
                elapsed = self.monotonic() - started
                self._apply_injections(elapsed)
                try:
                    event = self.feed.receive()
                    reconnect_attempt = 0
                    if event is None:
                        if (self.feed.last_closed_receive_monotonic is not None
                                and self.monotonic() - self.feed.last_closed_receive_monotonic
                                > self.config["market"]["stale_after_ms"] / 1000):
                            self.health.stale = True
                            self.kill_switch.activate("STALE_DATA")
                            raise RuntimeError("stale market data threshold exceeded")
                        continue
                    self._process_live_event(event)
                    if self.injection.duplicate_once and not self._duplicate_injected:
                        self._process_live_event(event)
                        self._duplicate_injected = True
                    self._record_health("EVENT_ACCEPTED")
                except Exception as exc:
                    from .market_stream import MarketStreamError
                    if isinstance(exc, MarketStreamError):
                        self.health.state = RuntimeState.DEGRADED
                        self._record_health("RECONNECTING")
                        self.feed.reconnect(reconnect_attempt)
                        reconnect_attempt += 1
                        self.counts["reconnects"] = self.feed.reconnect_count
                        self.health.state = RuntimeState.HEALTHY
                        self._record_health("RESUBSCRIBED")
                        continue
                    raise
            self._reconcile_final()
            state = "COMPLETE" if not self.supervisor.stop_requested else "STOPPED"
            self.health.state = RuntimeState.STOPPED
            self.supervisor.transition(RuntimeState.STOPPED, "DURATION_COMPLETE")
            self._record_health("DURATION_COMPLETE")
        except Exception as exc:
            error = f"{type(exc).__name__}:{exc}"
            if not self.kill_switch.active:
                self.kill_switch.activate(type(exc).__name__)
            self.health.state = RuntimeState.HALTED
            self.supervisor.halt(type(exc).__name__)
            self._record_health("HALTED")
        finally:
            self.feed.close()
            self.supervisor.close()
        summary = {
            "schema": "track-b-b8-realtime-run-summary-v1",
            "run_id": self.writer.run_id, "state": state,
            "mode": "SHADOW_PUBLIC_REALTIME", "strategy": self.paper.strategy.name,
            "economic_strategy": False, "duration_seconds": round(self.monotonic() - started, 3),
            "counts": self.counts, "injections": {
                "duplicate": self._duplicate_injected,
                "reconnect": self._reconnect_injected,
                "checkpoint_recovery": self._recovery_injected,
            },
            "final_health": self.health.to_record(), "error": error,
            "final_reconciliation": self.final_reconciliation,
            "order_count": len(self.paper.broker.known_order_ids),
            "fill_count": len(self.paper.broker.known_fill_ids),
            "final_positions": dict(self.paper.exposure),
            "kill_switch_active": self.kill_switch.active,
        }
        self.writer.publish(summary)
        if state == "HALTED":
            raise RuntimeError(f"B8 shadow halted: {error}")
        return summary
