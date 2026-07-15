"""Causal event-sourced orchestrator for explicit synthetic mechanical plans."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .clock import SimulationClock
from .costs import (FeeSnapshot, ShortfallScenario, liquidation_fee,
                    trading_fee)
from .events import EventLog
from .execution import ExecutionSimulator
from .funding import FundingBook, FundingSettlement
from .ledger import Ledger
from .liquidation import assess
from .margin import MaintenanceTier, initial_margin, maintenance_requirement
from .positions import apply_fill
from .risk import RiskEngine, RiskInputs
from .sizing import signed_for_side, target_quantity
from .types import (EventType, Fill, InstrumentSpec, InvariantBreach, Position,
                    RESULT_CLASSIFICATION, RunState, Side, SyntheticIntent,
                    decimal, logical_hash)


@dataclass(frozen=True)
class MechanicalStep:
    intent: SyntheticIntent
    reference_price: Decimal
    mark_after_fill: Decimal
    spec: InstrumentSpec
    tier: MaintenanceTier
    fee: FeeSnapshot
    shortfall: ShortfallScenario
    latency_ms: int
    partial_fraction: Decimal = Decimal(1)
    other_gross_notional: Decimal = Decimal(0)
    estimated_fees: Decimal = Decimal(0)
    adverse_funding: Decimal = Decimal(0)
    funding_settlements: tuple[FundingSettlement, ...] = ()
    liquidation_fill_price: Decimal | None = None
    liquidation_fee_rate: Decimal = Decimal(0)
    liquidation_latency_ms: int = 1


@dataclass(frozen=True)
class MechanicalResult:
    trial_id: str
    classification: str
    event_log_hash: str
    ledger_hash: str
    final_wallet: Decimal
    positions: tuple[Position, ...]
    fills: tuple[str, ...]
    state: str
    logical_hash: str


class BacktestEngine:
    """Mechanical executor.  It never creates a direction or reads market data."""

    def __init__(self, *, trial_id: str, start_time: int,
                 initial_wallet: Decimal = Decimal("10000")) -> None:
        self.trial_id = trial_id
        self.clock = SimulationClock(start_time)
        self.events = EventLog(self.clock)
        self.ledger = Ledger(trial_id)
        self.ledger.initialize(initial_wallet, start_time)
        self.execution = ExecutionSimulator()
        self.funding = FundingBook()
        self.risk = RiskEngine()
        self._fills: list[str] = []
        self._sequence = 0
        self._peak_equity = decimal(initial_wallet)
        self._state = RunState.READY

    def _event(self, event_type: EventType, timestamp: int, symbol: str | None,
               payload: dict, source_hash: str, causation_id: str | None = None):
        if timestamp > self.clock.now:
            self.clock.advance_to(timestamp)
        self._sequence += 1
        return self.events.build_and_append(
            event_type=event_type, event_time=timestamp, available_time=timestamp,
            sequence=self._sequence, symbol=symbol, venue="synthetic",
            source="synthetic_fixture", source_hash=source_hash,
            trial_id=self.trial_id, correlation_id=self.trial_id,
            causation_id=causation_id, payload=payload,
        )

    def run(self, steps: tuple[MechanicalStep, ...]) -> MechanicalResult:
        if not steps:
            raise InvariantBreach("mechanical plan is empty")
        self._state = RunState.RUNNING
        for step in steps:
            intent = step.intent
            if intent.trial_id != self.trial_id:
                raise InvariantBreach("trial mismatch")
            self.clock.advance_to(intent.decision_time)
            position = self.ledger.positions[intent.symbol]
            for settlement in step.funding_settlements:
                if settlement.funding_time != intent.decision_time:
                    raise InvariantBreach("funding settlement must occur at its contractual time")
                settlement_event = self._event(
                    EventType.FUNDING_SETTLEMENT, settlement.funding_time,
                    settlement.symbol, {"settlement_id": settlement.settlement_id,
                                        "rate": settlement.rate,
                                        "mark": settlement.mark},
                    settlement.source_hash,
                )
                funding_value = self.funding.apply(position, settlement)
                if funding_value != 0:
                    cash_event = self._event(
                        EventType.FUNDING_CASHFLOW, settlement.funding_time,
                        settlement.symbol, {"amount": funding_value},
                        settlement.source_hash, settlement_event.event_id,
                    )
                    self.ledger.append_cashflow(
                        event_id=cash_event.event_id, timestamp=settlement.funding_time,
                        component="funding", signed_amount=funding_value,
                        symbol=settlement.symbol, source=settlement.source,
                    )
            mark_event = self._event(
                EventType.MARK_UPDATE, intent.decision_time, intent.symbol,
                {"mark": step.reference_price}, step.spec.source_hash,
            )
            current_notional = (abs(position.signed_qty) * step.reference_price
                                * step.spec.contract_multiplier)
            current_maintenance = maintenance_requirement(current_notional, step.tier)
            pre_snapshot = self.ledger.snapshot(
                symbol=intent.symbol, timestamp=intent.decision_time,
                mark=step.reference_price,
                maintenance_requirement=current_maintenance,
                specs_version=step.spec.source_hash, tier_id=step.tier.tier_id,
            )
            self._peak_equity = max(self._peak_equity, pre_snapshot.equity)
            margin_event = self._event(
                EventType.MARGIN_CHECK, intent.decision_time, intent.symbol,
                {"equity": pre_snapshot.equity,
                 "maintenance_requirement": current_maintenance},
                logical_hash(pre_snapshot), mark_event.event_id,
            )
            margin_value = initial_margin(current_notional,
                                          self.risk.MARGIN_LEVERAGE_SETTING)
            liquidation = assess(pre_snapshot, step.tier, margin_value)
            if liquidation.breached:
                breach_event = self._event(
                    EventType.LIQUIDATION_BREACH, intent.decision_time,
                    intent.symbol, {"action": liquidation.action,
                                    "liquidation_price": liquidation.liquidation_price},
                    liquidation.snapshot_hash, margin_event.event_id,
                )
                if step.liquidation_fill_price is None or step.liquidation_latency_ms <= 0:
                    self._event(EventType.PAUSE, intent.decision_time, intent.symbol,
                                {"reason": "liquidation fill unavailable"},
                                liquidation.snapshot_hash, breach_event.event_id)
                    self._state = RunState.PAUSED
                    break
                intent_event = self._event(
                    EventType.LIQUIDATION_INTENT, intent.decision_time,
                    intent.symbol, {"qty": abs(position.signed_qty)},
                    liquidation.snapshot_hash, breach_event.event_id,
                )
                liquidation_time = intent.decision_time + step.liquidation_latency_ms
                liquidation_fill = Fill(
                    fill_id=logical_hash({"liquidation": intent_event.event_id,
                                          "time": liquidation_time,
                                          "price": step.liquidation_fill_price}),
                    order_id=intent_event.event_id, trial_id=self.trial_id,
                    symbol=intent.symbol,
                    side=Side.SELL if position.signed_qty > 0 else Side.BUY,
                    qty=abs(position.signed_qty), reference_price=step.reference_price,
                    fill_price=decimal(step.liquidation_fill_price),
                    fill_time=liquidation_time, fee_rate=decimal(step.liquidation_fee_rate),
                    liquidity="TAKER", shortfall=abs(decimal(step.liquidation_fill_price)
                                                      - step.reference_price),
                )
                liquidation_fill_event = self._event(
                    EventType.LIQUIDATION_FILL, liquidation_time, intent.symbol,
                    {"fill_id": liquidation_fill.fill_id,
                     "qty": liquidation_fill.qty,
                     "price": liquidation_fill.fill_price},
                    logical_hash(liquidation_fill), intent_event.event_id,
                )
                update = apply_fill(position, liquidation_fill)
                self.ledger.set_position(update.after)
                if update.realized_pnl:
                    self.ledger.append_cashflow(
                        event_id=liquidation_fill_event.event_id,
                        timestamp=liquidation_time, component="realized_pnl",
                        signed_amount=update.realized_pnl, symbol=intent.symbol,
                        source="synthetic_liquidation_fixture",
                    )
                fee_value = liquidation_fee(
                    liquidation_fill.qty * liquidation_fill.fill_price
                    * step.spec.contract_multiplier, step.liquidation_fee_rate)
                if fee_value:
                    fee_event = self._event(
                        EventType.FEE_CASHFLOW, liquidation_time, intent.symbol,
                        {"amount": -fee_value, "component": "liquidation_fee"},
                        step.fee.source_hash, liquidation_fill_event.event_id,
                    )
                    self.ledger.append_cashflow(
                        event_id=fee_event.event_id, timestamp=liquidation_time,
                        component="liquidation_fee", signed_amount=-fee_value,
                        symbol=intent.symbol, source=step.fee.provenance,
                    )
                self._event(
                    EventType.POSITION_UPDATED, liquidation_time, intent.symbol,
                    {"signed_qty": update.after.signed_qty,
                     "realized_pnl": update.realized_pnl}, logical_hash(update),
                    liquidation_fill_event.event_id,
                )
                final_snapshot = self.ledger.snapshot(
                    symbol=intent.symbol, timestamp=liquidation_time,
                    mark=decimal(step.liquidation_fill_price),
                    maintenance_requirement=Decimal(0),
                    specs_version=step.spec.source_hash, tier_id=step.tier.tier_id,
                )
                self._event(EventType.RECONCILIATION, liquidation_time, intent.symbol,
                            {"equity": final_snapshot.equity,
                             "wallet": final_snapshot.wallet_balance},
                            logical_hash(final_snapshot), liquidation_fill_event.event_id)
                self._fills.append(liquidation_fill.fill_id)
                continue
            qty = target_quantity(intent.target_notional, step.reference_price, step.spec)
            requested = signed_for_side(qty, intent.side)
            risk_decision = self.risk.evaluate(RiskInputs(
                requested_qty=requested, current_symbol_qty=position.signed_qty,
                other_gross_notional=step.other_gross_notional,
                mark=step.reference_price, reconciled_equity=pre_snapshot.equity,
                peak_equity=self._peak_equity, estimated_fees=step.estimated_fees,
                adverse_known_funding=step.adverse_funding, spec=step.spec,
                tier=step.tier, decision_time=intent.decision_time,
            ))
            risk_event = self._event(EventType.RISK_CHECK, intent.decision_time,
                                     intent.symbol, {"approved": risk_decision.approved,
                                     "allowed_qty": risk_decision.allowed_qty,
                                     "reasons": risk_decision.reasons},
                                     logical_hash(risk_decision))
            if not risk_decision.approved:
                failed_type = (EventType.FAILED_CLOSED
                               if risk_decision.state is RunState.FAILED_CLOSED
                               else EventType.PAUSE)
                self._event(failed_type, intent.decision_time, intent.symbol,
                            {"reasons": risk_decision.reasons},
                            logical_hash(risk_decision), risk_event.event_id)
                self._state = risk_decision.state
                break
            intent_event = self._event(
                EventType.DIRECTION_INTENT_SYNTHETIC, intent.decision_time,
                intent.symbol, {"intent_id": intent.intent_id,
                                "target_notional": intent.target_notional,
                                "fixture_id": intent.fixture_id},
                logical_hash(intent), risk_event.event_id,
            )
            order = self.execution.create_order(intent, risk_decision,
                                                step.reference_price, step.spec,
                                                step.latency_ms)
            order_event = self._event(EventType.SIMULATED_ORDER, intent.decision_time,
                                      intent.symbol, {"order_id": order.order_id,
                                      "qty": order.qty, "side": order.side.value},
                                      logical_hash(order), intent_event.event_id)
            fill = self.execution.fill(
                order, fill_time=order.earliest_fill_time,
                scenario=step.shortfall, fee=step.fee, spec=step.spec,
                partial_fraction=step.partial_fraction,
            )
            fill_type = EventType.PARTIAL_FILL if fill.is_partial else EventType.FILL
            fill_event = self._event(fill_type, fill.fill_time, fill.symbol,
                                     {"fill_id": fill.fill_id, "qty": fill.qty,
                                      "price": fill.fill_price, "side": fill.side.value},
                                     logical_hash(fill), order_event.event_id)
            update = apply_fill(position, fill)
            self.ledger.set_position(update.after)
            if update.realized_pnl != 0:
                self.ledger.append_cashflow(event_id=fill_event.event_id, timestamp=fill.fill_time,
                                            component="realized_pnl",
                                            signed_amount=update.realized_pnl,
                                            symbol=fill.symbol, source="synthetic_fixture")
            fee_value = trading_fee(fill, step.spec.contract_multiplier)
            if fee_value:
                fee_event = self._event(EventType.FEE_CASHFLOW, fill.fill_time, fill.symbol,
                                        {"amount": -fee_value}, step.fee.source_hash,
                                        fill_event.event_id)
                self.ledger.append_cashflow(event_id=fee_event.event_id,
                                            timestamp=fill.fill_time, component="fee",
                                            signed_amount=-fee_value, symbol=fill.symbol,
                                            source=step.fee.provenance)
            maint = maintenance_requirement(abs(update.after.signed_qty) * step.mark_after_fill
                                            * step.spec.contract_multiplier, step.tier)
            snapshot = self.ledger.snapshot(
                symbol=fill.symbol, timestamp=fill.fill_time, mark=step.mark_after_fill,
                maintenance_requirement=maint, specs_version=step.spec.source_hash,
                tier_id=step.tier.tier_id,
            )
            self._peak_equity = max(self._peak_equity, snapshot.equity)
            self._event(EventType.POSITION_UPDATED, fill.fill_time, fill.symbol,
                        {"signed_qty": update.after.signed_qty,
                         "average_entry": update.after.average_entry,
                         "realized_pnl": update.realized_pnl},
                        logical_hash(update), fill_event.event_id)
            self._event(EventType.RECONCILIATION, fill.fill_time, fill.symbol,
                        {"equity": snapshot.equity, "wallet": snapshot.wallet_balance},
                        logical_hash(snapshot), fill_event.event_id)
            self._fills.append(fill.fill_id)
        end = self.clock.now
        self._event(EventType.RUN_COMPLETED, end, None,
                    {"classification": RESULT_CLASSIFICATION},
                    logical_hash({"trial": self.trial_id, "end": end}))
        self.events.verify()
        self.ledger.verify()
        self.ledger.verify_event_links({event.event_id for event in self.events.events})
        body = {
            "trial_id": self.trial_id, "classification": RESULT_CLASSIFICATION,
            "event_log_hash": self.events.logical_hash(),
            "ledger_hash": self.ledger.logical_hash(),
            "final_wallet": self.ledger.wallet_balance,
            "positions": tuple(self.ledger.positions[s] for s in sorted(self.ledger.positions)),
            "fills": tuple(self._fills),
            "state": (RunState.COMPLETED.value if self._state is RunState.RUNNING
                      else self._state.value),
        }
        return MechanicalResult(**body, logical_hash=logical_hash(body))
