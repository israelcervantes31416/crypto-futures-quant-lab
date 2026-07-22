"""Motor paper local B6 (B6.1 foundation + B6.2 riesgo/reconciliación/recuperación).

Orquesta replay -> reloj determinista -> estrategia -> broker simulado ->
portfolio -> riesgo -> journal -> checkpoint -> artefactos, con la semántica del
backtester B34: decisión al cierre de ``t`` y fill al open de ``t+1`` (lag 1, sin
same-bar). Forced-flat 23:45 UTC garantiza cero exposición overnight. FLAT no
genera órdenes ni fills. Determinista: sin wall-clock ni aleatoriedad.

B6.2 añade: RiskEngine (controles operativos congelados), kill switch (manual y
automático), checkpoint atómico por barra, reconciliación fail-closed y
recuperación determinista basada en el journal append-only (fuente de verdad),
que no repite órdenes ni fills. El journal, no el checkpoint, reconstruye el
estado tras un reinicio.
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Optional

from .artifacts import RunWriter
from .broker import PaperBroker
from .checkpoint import CheckpointError, CheckpointStore, build_checkpoint
from .clock import DeterministicClock
from .config import canonical_config_sha256, is_forced_flat_bar, utc_day
from .events import (EVENT_SCHEMA_VERSION, EngineEvent, OrderIntent, PaperOrder,
                     PositionState, StrategyDecision)
from .journal import GENESIS_HASH, Journal, JournalError
from .killswitch import KillSwitch
from .portfolio import Portfolio
from .reconcile import reconcile
from .replay import ACCEPTED, DUPLICATE, REJECTED, ReplayBarSource
from .risk import RiskEngine
from .strategy import Strategy

ORDER_COLUMNS = ["client_order_id", "symbol", "decision_bar_open_ms",
                 "fill_bar_open_ms", "from_exposure", "to_exposure", "side", "reason_code"]
FILL_COLUMNS = ["fill_id", "client_order_id", "symbol", "fill_bar_open_ms", "fill_price",
                "from_exposure", "to_exposure", "turnover", "fee_cost", "slippage_cost"]
POSITION_COLUMNS = ["symbol", "bar_open_ms", "from_exposure", "to_exposure", "exposure",
                    "equity", "realized_pnl", "drawdown_fraction"]


class EngineError(RuntimeError):
    pass


class CrashInjected(Exception):
    """Señal de crash determinista para pruebas de recuperación (no es un fallo)."""


class RecoveryError(RuntimeError):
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
    reconciliation_state: Optional[str] = None
    kill_switch_active: bool = False
    orders: list = field(default_factory=list)
    fills: list = field(default_factory=list)


class PaperEngine:
    def __init__(self, *, config: dict, run_id: str, runs_root: Path, strategy: Strategy,
                 allow_overwrite: bool = False, crash_after: tuple[str, int] | None = None) -> None:
        self.config = config
        self.run_id = run_id
        self.strategy = strategy
        self.symbols = list(config["market"]["symbols"])
        self.interval_ms = int(config["market"]["interval_ms"])
        self.config_sha256 = canonical_config_sha256(config)
        self.writer = RunWriter(runs_root, run_id, allow_overwrite=allow_overwrite)
        self.clock = DeterministicClock()
        self.broker = PaperBroker(run_id, interval_ms=self.interval_ms)
        self.portfolio = Portfolio(
            symbols=self.symbols,
            fee_per_side=config["broker"]["fee_per_side_fraction"],
            slippage_bps_per_side=config["broker"]["slippage_bps_per_side"],
            initial_equity=config["portfolio"]["initial_equity"],
        )
        self.kill_switch = KillSwitch(self.writer.kill_switch_path)
        self.risk = RiskEngine(config["risk"], symbols=self.symbols,
                               portfolio=self.portfolio, kill_switch=self.kill_switch)
        self.checkpoint_store = CheckpointStore(self.writer.checkpoint_path)
        self.journal: Optional[Journal] = None
        self._crash_after = crash_after
        self._pending_order: dict[str, Optional[PaperOrder]] = {s: None for s in self.symbols}
        self._symbol_bar_index = {s: 0 for s in self.symbols}
        self._last_day = {s: None for s in self.symbols}
        self._last_executed = {s: 0 for s in self.symbols}
        self._last_bar_open = {s: None for s in self.symbols}
        self._event_counts: Counter[str] = Counter()
        self._orders: list[dict] = []
        self._fills: list[dict] = []
        self._positions: list[dict] = []
        self._duplicate_count = 0
        self._overnight_positions = 0
        self._halt_reason: Optional[str] = None
        self._consumed: list[tuple[str, str, int]] = []
        self._reconciliation_state: Optional[str] = None

    # -- emisión de eventos ----------------------------------------------------
    def _emit(self, event_type: str, timestamp_ms: int, *, symbol: Optional[str] = None,
              reason_code: Optional[str] = None, payload: Optional[dict] = None) -> dict:
        sequence = self.journal.sequence + 1
        event = EngineEvent(
            run_id=self.run_id, event_id=f"{self.run_id}-EV{sequence:06d}",
            event_type=event_type, timestamp_ms=timestamp_ms, symbol=symbol,
            reason_code=reason_code, payload=payload or {})
        appended = self.journal.append(event)
        self._event_counts[event_type] += 1
        if (self._crash_after and event_type == self._crash_after[0]
                and self._event_counts[event_type] == self._crash_after[1]):
            raise CrashInjected(f"crash after {event_type} #{self._crash_after[1]}")
        return appended

    # -- ciclo principal (corrida fresca) --------------------------------------
    def run(self, source: ReplayBarSource, *, input_reference: dict) -> EngineResult:
        self._validate_input_reference(source, input_reference)
        self.writer.prepare()
        self.journal = Journal(self.writer.journal_path)
        self.writer.write_json("config.snapshot.json", self.config)
        self.writer.write_json("input_reference.json", input_reference)

        state = "COMPLETE"
        for classified in source:
            if classified.kind == REJECTED:
                self._handle_rejected(classified)
                state = "HALTED"
                break
            if classified.kind == DUPLICATE:
                self._handle_duplicate(classified)
                continue
            if classified.kind == ACCEPTED and self._process_bar(classified.bar):
                state = "HALTED"
                break

        if state == "COMPLETE":
            state = self._reconcile_and_close()
        return self._finalize(state)

    # -- recuperación (reanudar corrida existente) -----------------------------
    def resume(self, source: ReplayBarSource, *, input_reference: dict | None = None) -> EngineResult:
        if not self.writer.run_dir.exists() or not self.writer.journal_path.exists():
            raise RecoveryError("cannot resume: run directory or journal missing")
        try:
            entries = Journal.verify_chain(self.writer.journal_path)
        except JournalError as exc:
            self.kill_switch.activate("JOURNAL_CORRUPTION")
            raise RecoveryError(f"journal corrupt; recovery refused: {exc}") from None

        snapshot = self._read_recovery_json(
            self.writer.path("config.snapshot.json"), "config snapshot")
        if canonical_config_sha256(snapshot) != self.config_sha256:
            raise RecoveryError("config snapshot hash mismatch; resume blocked")
        stored_reference = self._read_recovery_json(
            self.writer.path("input_reference.json"), "input reference")
        try:
            self._validate_input_reference(source, stored_reference)
        except EngineError as exc:
            raise RecoveryError(f"input identity invalid; resume blocked: {exc}") from None
        if input_reference is not None and input_reference != stored_reference:
            raise RecoveryError("input reference differs from the persisted run identity")

        try:
            checkpoint = self.checkpoint_store.read()
        except CheckpointError as exc:
            self.kill_switch.activate("CHECKPOINT_CORRUPTION")
            raise RecoveryError(f"checkpoint corrupt; recovery refused: {exc}") from None
        try:
            self._validate_checkpoint_identity(checkpoint, entries)
        except RecoveryError:
            self.kill_switch.activate("CHECKPOINT_CORRUPTION")
            raise

        self.journal = Journal(self.writer.journal_path)
        self._replay_journal(entries)
        self.journal.attach(entries[-1]["sequence_number"] if entries else 0,
                            entries[-1]["event_hash"] if entries else GENESIS_HASH)
        self._emit("RECOVERY_COMPLETED", self.clock.now_ms or 0, reason_code="RECOVERED",
                   payload={"reconstructed_events": len(entries)})

        # Prefijo ya consumido antes del reinicio (fijo). Se salta exactamente; las
        # barras nuevas continúan y siguen agregándose a self._consumed sin afectarlo.
        recovered = list(self._consumed)
        state = "COMPLETE"
        index = 0
        for classified in source:
            if index < len(recovered):
                self._assert_consumed_match(classified, recovered[index])
                index += 1
                continue
            if classified.kind == REJECTED:
                self._handle_rejected(classified)
                state = "HALTED"
                break
            if classified.kind == DUPLICATE:
                self._handle_duplicate(classified)
                continue
            if classified.kind == ACCEPTED and self._process_bar(classified.bar):
                state = "HALTED"
                break

        if state == "COMPLETE":
            state = self._reconcile_and_close()
        return self._finalize(state)

    @staticmethod
    def _read_recovery_json(path: Path, label: str) -> dict:
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError) as exc:
            raise RecoveryError(f"invalid {label}; resume blocked: {exc}") from None
        if not isinstance(document, dict):
            raise RecoveryError(f"invalid {label}; expected object")
        return document

    def _validate_input_reference(self, source: ReplayBarSource,
                                  reference: dict) -> None:
        if not isinstance(reference, dict):
            raise EngineError("input reference must be an object")
        if reference.get("schema") != "track-b-b6-paper-input-reference-v1":
            raise EngineError("input reference schema mismatch")
        if reference.get("symbols") != self.symbols:
            raise EngineError("input reference symbols differ from frozen config")
        observed = source.content_sha256()
        if reference.get("input_content_sha256") != observed:
            raise EngineError("input content SHA-256 differs from input reference")

    def _validate_checkpoint_identity(self, checkpoint: dict | None,
                                      entries: list[dict]) -> None:
        if checkpoint is None:
            return
        if checkpoint.get("run_id") != self.run_id:
            raise RecoveryError("checkpoint run_id mismatch; resume blocked")
        if checkpoint.get("config_sha256") != self.config_sha256:
            raise RecoveryError("checkpoint config hash mismatch; resume blocked")
        sequence = checkpoint.get("last_sequence_number")
        if (isinstance(sequence, bool) or not isinstance(sequence, int)
                or sequence < 0 or sequence > len(entries)):
            raise RecoveryError("checkpoint sequence is outside the journal")
        expected_hash = GENESIS_HASH if sequence == 0 else entries[sequence - 1]["event_hash"]
        if checkpoint.get("last_event_hash") != expected_hash:
            raise RecoveryError("checkpoint hash does not match its journal sequence")

    def _assert_consumed_match(self, classified, expected: tuple[str, str, int]) -> None:
        kind, symbol, bar_open = expected
        actual_symbol = classified.bar.symbol if classified.bar is not None else classified.raw.get("symbol")
        actual_open = classified.bar.bar_open_ms if classified.bar is not None else classified.raw.get("bar_open_ms")
        if classified.kind != kind or actual_symbol != symbol or actual_open != bar_open:
            raise RecoveryError(
                f"resume source diverges from journal at ({kind},{symbol},{bar_open})")

    # -- handlers de barra -----------------------------------------------------
    def _handle_rejected(self, classified) -> None:
        raw = classified.raw
        timestamp = raw.get("bar_open_ms") if isinstance(raw.get("bar_open_ms"), int) else (self.clock.now_ms or 0)
        symbol = raw.get("symbol") if raw.get("symbol") in self.symbols else None
        self._emit("BAR_REJECTED", timestamp, symbol=symbol,
                   reason_code=classified.reason_code, payload={"raw_bar_open_ms": raw.get("bar_open_ms")})
        self._halt_reason = classified.reason_code
        self._emit("RUN_HALTED", timestamp, reason_code=classified.reason_code)

    def _handle_duplicate(self, classified) -> None:
        bar = classified.bar
        self._duplicate_count += 1
        self._consumed.append((DUPLICATE, bar.symbol, bar.bar_open_ms))
        self._emit("BAR_DUPLICATE", bar.bar_open_ms, symbol=bar.symbol,
                   reason_code=classified.reason_code, payload=bar.to_payload())

    def _process_bar(self, bar) -> bool:
        symbol = bar.symbol
        t = bar.bar_open_ms
        day = utc_day(t)
        self.clock.advance_to(t)
        self._emit("BAR_RECEIVED", t, symbol=symbol, reason_code="OK", payload=bar.to_payload())
        self._emit("BAR_ACCEPTED", t, symbol=symbol, reason_code="OK", payload=bar.to_payload())
        self._consumed.append((ACCEPTED, symbol, t))
        self._symbol_bar_index[symbol] += 1

        if self._last_day[symbol] is not None and day != self._last_day[symbol] and self._last_executed[symbol] != 0:
            self._overnight_positions += 1
        self.portfolio.roll_day(day)
        self.risk.roll_day(day)

        if self.kill_switch.refresh_manual():
            self._maybe_emit_kill_switch("MANUAL_FILE", t, symbol)

        forced_flat = is_forced_flat_bar(t)
        fee_cost = Decimal("0")
        slippage_cost = Decimal("0")
        pending = self._pending_order[symbol]
        if (pending is not None and self.kill_switch.active
                and self.risk.is_entry(pending.from_exposure, pending.to_exposure)):
            self.broker.cancel_order(pending)
            self._pending_order[symbol] = None
            self._emit("ORDER_REJECTED", t, symbol=symbol,
                       reason_code="KILL_SWITCH_ACTIVE", payload=pending.to_payload())
            pending = None
        previous_exposure = self.portfolio.positions[symbol]
        executed_exposure = previous_exposure
        did_fill = False
        if pending is not None:
            turnover, fee_cost, slippage_cost = self.portfolio.fill_costs(
                symbol, pending.from_exposure, pending.to_exposure)
            fill = self.broker.fill_order(pending, fill_price=bar.open, fill_bar_open_ms=t,
                                          turnover=turnover, fee_cost=fee_cost, slippage_cost=slippage_cost)
            self.portfolio.register_fill(symbol, pending.to_exposure, t)
            executed_exposure = pending.to_exposure
            self._pending_order[symbol] = None
            did_fill = True
            self._emit("FILL_CREATED", t, symbol=symbol, reason_code="FILLED", payload=fill.to_payload())
            self._fills.append({column: fill.to_payload()[column] for column in FILL_COLUMNS})
            self._emit("POSITION_CHANGED", t, symbol=symbol, reason_code="FILL",
                       payload=PositionState(EVENT_SCHEMA_VERSION, symbol, executed_exposure, t).to_payload())

        if forced_flat:
            self._emit("FORCED_FLAT", t, symbol=symbol, reason_code="FORCED_FLAT_BAR", payload={"bar_open_ms": t})
            if executed_exposure != 0:
                raise EngineError("forced-flat bar retained exposure")

        self.portfolio.account_bar(symbol=symbol, executed_exposure=executed_exposure,
                                   mark_open=bar.open, mark_close=bar.close,
                                   fee_cost=fee_cost, slippage_cost=slippage_cost)
        for reason in self.risk.check_breaches():
            self._maybe_emit_kill_switch(reason, t, symbol)

        if did_fill or forced_flat:
            snapshot = self.portfolio.snapshot()
            self._positions.append({
                "symbol": symbol, "bar_open_ms": t, "from_exposure": previous_exposure,
                "to_exposure": executed_exposure, "exposure": executed_exposure,
                "equity": snapshot["equity"], "realized_pnl": snapshot["realized_pnl"],
                "drawdown_fraction": snapshot["drawdown_fraction"]})

        self._last_day[symbol] = day
        self._last_executed[symbol] = executed_exposure
        self._last_bar_open[symbol] = t

        self._decide(symbol, bar, t, executed_exposure, forced_flat)
        self._write_checkpoint(t, symbol)
        return False

    def _maybe_emit_kill_switch(self, reason: str, timestamp: int, symbol: Optional[str]) -> None:
        self._emit("KILL_SWITCH_ACTIVATED", timestamp, symbol=symbol, reason_code=reason,
                   payload=self.kill_switch.state())

    def _decide(self, symbol: str, bar, t: int, current: int, forced_flat: bool) -> None:
        raw_target = self.strategy.target_exposure(symbol, self._symbol_bar_index[symbol], bar)
        next_bar_open = t + self.interval_ms
        if forced_flat or is_forced_flat_bar(next_bar_open) or self.kill_switch.active:
            target_next = 0
        elif raw_target is None:
            target_next = current
        else:
            target_next = int(raw_target)

        if target_next == current:
            return

        decision = StrategyDecision(EVENT_SCHEMA_VERSION, self.run_id, symbol, t, target_next,
                                    self.strategy.name, self.strategy.economic_strategy, "TARGET")
        self._emit("SIGNAL_CREATED", t, symbol=symbol, reason_code="TARGET", payload=decision.to_payload())

        can, reason = self.portfolio.can_transition(current, target_next)
        if not can:
            self._emit("ORDER_REJECTED", t, symbol=symbol, reason_code=reason,
                       payload={"from_exposure": current, "to_exposure": target_next})
            return

        intent = OrderIntent(EVENT_SCHEMA_VERSION, self.run_id, symbol, t, current, target_next, "TARGET")
        self._emit("ORDER_INTENT_CREATED", t, symbol=symbol, reason_code="TARGET", payload=intent.to_payload())

        allowed, risk_reason = self.risk.authorize(intent)
        if not allowed:
            self._emit("RISK_BLOCK", t, symbol=symbol, reason_code=risk_reason, payload=intent.to_payload())
            self._emit("ORDER_REJECTED", t, symbol=symbol, reason_code=risk_reason, payload=intent.to_payload())
            return

        order = self.broker.create_order(intent)
        self._pending_order[symbol] = order
        self.risk.record_accepted(intent.symbol, intent.from_exposure, intent.to_exposure)
        self._emit("ORDER_ACCEPTED", t, symbol=symbol, reason_code="ACCEPTED", payload=order.to_payload())
        self._orders.append({column: order.to_payload()[column] for column in ORDER_COLUMNS})

    def _write_checkpoint(self, timestamp: int, symbol: str) -> None:
        # Se emite CHECKPOINT_WRITTEN primero para que el checkpoint capture un
        # last_sequence_number/last_event_hash que incluya su propio evento; así la
        # reconciliación journal-vs-checkpoint cuadra exactamente al cierre.
        self._emit("CHECKPOINT_WRITTEN", timestamp, symbol=symbol, reason_code="OK",
                   payload={"symbol": symbol, "bar_open_ms": timestamp})
        state = build_checkpoint(
            run_id=self.run_id, config_sha256=self.config_sha256, journal=self.journal,
            portfolio=self.portfolio, kill_switch=self.kill_switch, risk=self.risk,
            pending_by_symbol=self._pending_order, known_fill_ids=self.broker.known_fill_ids,
            last_bar_open_by_symbol=self._last_bar_open, symbol_bar_index=self._symbol_bar_index,
            overnight_positions=self._overnight_positions, duplicate_count=self._duplicate_count)
        self.checkpoint_store.write(state)

    # -- reconstrucción desde el journal (recuperación) ------------------------
    def _replay_journal(self, entries: list[dict]) -> None:
        current = None

        def finalize(bar_ctx) -> None:
            if bar_ctx is None:
                return
            self.portfolio.account_bar(
                symbol=bar_ctx["symbol"], executed_exposure=bar_ctx["executed"],
                mark_open=bar_ctx["open"], mark_close=bar_ctx["close"],
                fee_cost=bar_ctx["fee"], slippage_cost=bar_ctx["slip"])
            if bar_ctx["has_fill"] or bar_ctx["forced"]:
                snapshot = self.portfolio.snapshot()
                self._positions.append({
                    "symbol": bar_ctx["symbol"], "bar_open_ms": bar_ctx["t"],
                    "from_exposure": bar_ctx["previous"], "to_exposure": bar_ctx["executed"],
                    "exposure": bar_ctx["executed"], "equity": snapshot["equity"],
                    "realized_pnl": snapshot["realized_pnl"], "drawdown_fraction": snapshot["drawdown_fraction"]})
            self._last_day[bar_ctx["symbol"]] = utc_day(bar_ctx["t"])
            self._last_executed[bar_ctx["symbol"]] = bar_ctx["executed"]
            self._last_bar_open[bar_ctx["symbol"]] = bar_ctx["t"]

        for entry in entries:
            event = entry["event"]
            etype = event["event_type"]
            payload = event["payload"]
            self._event_counts[etype] += 1
            if etype == "BAR_RECEIVED":
                finalize(current)
                current = None
            elif etype == "BAR_ACCEPTED":
                symbol = event["symbol"]
                t = payload["bar_open_ms"]
                self.clock.advance_to(t)
                self._symbol_bar_index[symbol] += 1
                day = utc_day(t)
                if self._last_day[symbol] is not None and day != self._last_day[symbol] and self._last_executed[symbol] != 0:
                    self._overnight_positions += 1
                self.portfolio.roll_day(day)
                self.risk.roll_day(day)
                self._consumed.append((ACCEPTED, symbol, t))
                current = {"symbol": symbol, "t": t, "open": payload["open"], "close": payload["close"],
                           "executed": self.portfolio.positions[symbol], "previous": self.portfolio.positions[symbol],
                           "fee": Decimal("0"), "slip": Decimal("0"), "forced": False, "has_fill": False}
            elif etype == "BAR_DUPLICATE":
                self._duplicate_count += 1
                self._consumed.append((DUPLICATE, event["symbol"], payload["bar_open_ms"]))
            elif etype == "FILL_CREATED":
                symbol = payload["symbol"]
                self.broker.known_fill_ids.add(payload["fill_id"])
                self.broker.open_orders.pop(payload["client_order_id"], None)
                self.portfolio.register_fill(symbol, int(payload["to_exposure"]), payload["fill_bar_open_ms"])
                self._pending_order[symbol] = None
                self._fills.append({column: payload[column] for column in FILL_COLUMNS})
                if current is not None:
                    current["executed"] = int(payload["to_exposure"])
                    current["fee"] = Decimal(payload["fee_cost"])
                    current["slip"] = Decimal(payload["slippage_cost"])
                    current["has_fill"] = True
            elif etype == "FORCED_FLAT" and current is not None:
                current["forced"] = True
            elif etype == "ORDER_ACCEPTED":
                order = PaperOrder(
                    schema_version=payload["schema_version"], run_id=payload["run_id"],
                    client_order_id=payload["client_order_id"], symbol=payload["symbol"],
                    decision_bar_open_ms=payload["decision_bar_open_ms"], fill_bar_open_ms=payload["fill_bar_open_ms"],
                    from_exposure=payload["from_exposure"], to_exposure=payload["to_exposure"],
                    side=payload["side"], reason_code=payload["reason_code"])
                self.broker.known_order_ids.add(order.client_order_id)
                self.broker.open_orders[order.client_order_id] = order
                self._pending_order[order.symbol] = order
                self.risk.record_accepted(order.symbol, order.from_exposure, order.to_exposure)
                self._orders.append({column: payload[column] for column in ORDER_COLUMNS})
            elif etype == "ORDER_REJECTED" and "client_order_id" in payload:
                order_id = payload["client_order_id"]
                self.broker.open_orders.pop(order_id, None)
                self._pending_order[event["symbol"]] = None
            elif etype == "KILL_SWITCH_ACTIVATED":
                self.kill_switch.restore(active=True, reason=event["reason_code"])
            self.journal._sequence = entry["sequence_number"]
        finalize(current)

    # -- reconciliación y cierre ----------------------------------------------
    def _reconcile_and_close(self) -> str:
        entries = Journal.read_all(self.writer.journal_path)
        checkpoint = self.checkpoint_store.read()
        result = reconcile(
            entries=entries, checkpoint=checkpoint, live_positions=self.portfolio.positions,
            live_equity=self.portfolio.snapshot()["equity"],
            live_realized_pnl=self.portfolio.snapshot()["realized_pnl"],
            live_open_order_ids=set(self.broker.open_orders),
            overnight_positions=self._overnight_positions,
            daily_counters=self.risk.counters(), symbols=self.symbols, run_id=self.run_id)
        self._reconciliation_state = result.state
        self._emit(result.state, self.clock.now_ms or 0,
                   reason_code="OK" if result.state == "RECONCILIATION_PASS" else "MISMATCH",
                   payload=result.to_payload())
        if result.state == "RECONCILIATION_FAIL":
            if self.kill_switch.activate("RECONCILIATION_FAIL"):
                self._maybe_emit_kill_switch("RECONCILIATION_FAIL", self.clock.now_ms or 0, None)
            self._halt_reason = "RECONCILIATION_FAIL"
            self._emit("RUN_HALTED", self.clock.now_ms or 0, reason_code="RECONCILIATION_FAIL")
            return "HALTED"
        self._emit("RUN_COMPLETED", self.clock.now_ms or 0, reason_code="COMPLETE")
        return "COMPLETE"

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
            "reconciliation_state": self._reconciliation_state,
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
            "kill_switch": self.kill_switch.state(),
            "daily_counters": self.risk.counters(),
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
            run_id=self.run_id, run_dir=self.writer.run_dir, state=state, halt_reason=self._halt_reason,
            summary=summary, manifest=manifest, event_counts=dict(self._event_counts),
            reconciliation_state=self._reconciliation_state, kill_switch_active=self.kill_switch.active,
            orders=self._orders, fills=self._fills)
