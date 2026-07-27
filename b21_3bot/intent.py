"""B21.3.1 explicit intention model and durable position holding machine.

This module is deliberately pure and deterministic: it performs no input or
output, touches no clock and no network.  The live Demo runtime and the
offline replay both drive the *same* functions, which is what makes
research-runtime parity checkable transition by transition.

Design contract (the B21.3 P0 was a violation of it):

* ``entry_signals`` answers "is there a NEW entry candidate at this slot?".
  The frozen champion only answers yes on hourly closes.
* ``desired_positions`` answers "which positions should be open?".  It is
  ``maintained_positions | new_entries`` and is derived from durable state,
  never from the emptiness of a signal dictionary.
* Every open position receives exactly one explicit action per slot.  A
  position may only leave ``desired_positions`` through a named, versioned
  and journalled exit reason.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace

M15_MS = 900_000
HOUR_MS = 3_600_000
DAY_MS = 86_400_000

INTENT_MODEL_VERSION = "b21-3-1-intent-v1"

OPEN_ACTIONS = frozenset({"OPEN_LONG", "OPEN_SHORT"})
MAINTAIN_ACTIONS = frozenset({"HOLD", "RESIZE_DOWN", "RESIZE_UP"})
EXIT_ACTIONS = frozenset({
    "EXIT_EDGE_INVALIDATED",
    "EXIT_STOP",
    "EXIT_TAKE_PROFIT",
    "EXIT_MAX_HORIZON",
    "EXIT_HARD_CAP",
    "EXIT_FORCED_FLAT",
    "EXIT_SAFETY",
})
ACTIONS = OPEN_ACTIONS | MAINTAIN_ACTIONS | EXIT_ACTIONS | {"FLAT_NO_POSITION"}

# Exit reasons permitted before ``minimum_hold_until`` elapses.  An ordinary
# score decay is deliberately absent: it may never cut a position short.
EARLY_EXIT_ACTIONS = frozenset({
    "EXIT_STOP",
    "EXIT_TAKE_PROFIT",
    "EXIT_SAFETY",
    "EXIT_FORCED_FLAT",
    "EXIT_HARD_CAP",
})

LIFECYCLE_STATES = frozenset({
    "PENDING_ENTRY", "HELD", "EXIT_REQUESTED", "CLOSED",
})


class IntentError(RuntimeError):
    pass


@dataclass(frozen=True)
class HoldingHorizons:
    """Frozen holding contract, expressed in milliseconds from first fill."""

    minimum_hold_ms: int = 2 * HOUR_MS
    central_review_ms: int = 4 * HOUR_MS
    maximum_hold_ms: int = 8 * HOUR_MS
    hard_cap_ms: int = 23 * HOUR_MS
    daily_forced_flat: bool = True

    def __post_init__(self) -> None:
        if not (
            0 < self.minimum_hold_ms <= self.central_review_ms
            <= self.maximum_hold_ms <= self.hard_cap_ms
        ):
            raise IntentError("holding horizons are not monotonic")
        if self.hard_cap_ms >= 24 * HOUR_MS:
            raise IntentError("hard cap must stay below 24 hours")

    def forced_flat_slot(self, first_fill_ms: int) -> int:
        """First 23:45 decision slot at or after ``first_fill_ms``."""
        stamp = int(first_fill_ms)
        day_start = (stamp // DAY_MS) * DAY_MS
        candidate = day_start + DAY_MS - M15_MS
        if candidate < stamp:
            candidate += DAY_MS
        return candidate

    def schedule(self, first_fill_ms: int) -> dict:
        stamp = int(first_fill_ms)
        forced = (
            self.forced_flat_slot(stamp) if self.daily_forced_flat else None)
        ordinary = stamp + self.maximum_hold_ms
        if forced is not None:
            ordinary = min(ordinary, forced)
        return {
            "minimum_hold_until": stamp + self.minimum_hold_ms,
            "central_review_at": stamp + self.central_review_ms,
            "maximum_hold_at": ordinary,
            "hard_cap_at": stamp + self.hard_cap_ms,
            "forced_flat_at": forced,
        }


DEFAULT_HORIZONS = HoldingHorizons()


@dataclass
class PositionRecord:
    """Durable holding state for one net position, one symbol."""

    trade_id: str
    symbol: str
    side: str
    entry_intent_slot: int
    entry_order_id: str | None = None
    first_fill_ms: int = 0
    last_fill_ms: int = 0
    average_entry_price: float = 0.0
    original_quantity: float = 0.0
    current_quantity: float = 0.0
    isolated_margin: float = 0.0
    leverage: int = 2
    leverage_level: int = 1
    initial_risk_fraction: float = 0.0
    current_risk_fraction: float = 0.0
    initial_stop: float | None = None
    current_stop: float | None = None
    take_profit: float | None = None
    minimum_hold_until: int = 0
    central_review_at: int = 0
    maximum_hold_at: int = 0
    hard_cap_at: int = 0
    forced_flat_at: int | None = None
    entry_regime: str = "UNCLASSIFIED"
    entry_score: float = 0.0
    entry_net_edge: float = 0.0
    last_validated_edge: float | None = None
    current_unrealized_pnl: float = 0.0
    lifecycle_state: str = "PENDING_ENTRY"
    last_action: str = "OPEN_LONG"
    last_action_slot: int = 0
    exit_reason: str | None = None
    journal_sequence: int = 0
    checkpoint_sequence: int = 0
    protection_state: str = "UNPROTECTED"
    reconciliation_state: str = "UNRECONCILED"
    central_review_done: bool = False
    #: Number of executed partial de-risk steps; also the exact-once sequence.
    resize_count: int = 0

    def apply_schedule(self, horizons: HoldingHorizons) -> None:
        if self.first_fill_ms <= 0:
            raise IntentError("holding schedule requires a first fill")
        for name, value in horizons.schedule(self.first_fill_ms).items():
            setattr(self, name, value)

    def signed_quantity(self) -> float:
        return (
            self.current_quantity if self.side == "LONG"
            else -self.current_quantity)

    def unrealized(self, price: float) -> float:
        sign = 1 if self.side == "LONG" else -1
        return sign * (float(price) - self.average_entry_price) \
            * self.current_quantity

    def snapshot(self) -> dict:
        return asdict(self)

    @classmethod
    def restore(cls, value: dict) -> "PositionRecord":
        record = cls(**value)
        if record.side not in {"LONG", "SHORT"}:
            raise IntentError("restored position side is invalid")
        if record.lifecycle_state not in LIFECYCLE_STATES:
            raise IntentError("restored lifecycle state is invalid")
        if record.last_action not in ACTIONS:
            raise IntentError("restored action is invalid")
        if not 0 <= int(record.leverage_level) <= 5:
            raise IntentError("restored leverage level is invalid")
        if record.current_quantity < 0 or record.original_quantity < 0:
            raise IntentError("restored quantity is negative")
        return record


@dataclass(frozen=True)
class PositionPlan:
    """The single explicit action a symbol receives at one slot."""

    symbol: str
    action: str
    slot_ms: int
    reason: str
    side: str | None = None
    exit_reason: str | None = None
    trade_id: str | None = None
    target_quantity: float | None = None
    target_notional_fraction: float | None = None
    leverage_level: int | None = None
    leverage: int | None = None
    risk_fraction: float | None = None
    held_ms: int | None = None
    blocks: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.action not in ACTIONS:
            raise IntentError(f"unknown position action {self.action}")
        if self.action in EXIT_ACTIONS and not self.exit_reason:
            raise IntentError("exit actions require an explicit exit reason")
        if self.action not in EXIT_ACTIONS and self.exit_reason:
            raise IntentError("non-exit action must not carry an exit reason")

    def payload(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class PortfolioIntent:
    """Complete, explicit intention set for one slot."""

    slot_ms: int
    model_version: str
    entry_candidates: tuple[str, ...]
    entry_signals: tuple[str, ...]
    desired_positions: tuple[str, ...]
    maintained_positions: tuple[str, ...]
    new_entries: tuple[str, ...]
    resize_intents: tuple[str, ...]
    explicit_exit_signals: tuple[str, ...]
    risk_exits: tuple[str, ...]
    plans: dict = field(default_factory=dict)
    forced_flat: bool = False

    def plan_for(self, symbol: str) -> PositionPlan | None:
        return self.plans.get(symbol)

    def exits(self) -> tuple[PositionPlan, ...]:
        return tuple(
            plan for plan in self.plans.values()
            if plan.action in EXIT_ACTIONS)

    def payload(self) -> dict:
        value = asdict(self)
        value["plans"] = {
            symbol: plan.payload()
            for symbol, plan in sorted(self.plans.items())}
        return value


@dataclass(frozen=True)
class SafetyContext:
    """Runtime conditions that authorise early or mandatory exits.

    Deliberate asymmetry between "unknown" and "failed":

    * ``reconciliation_state`` of ``NOT_RUN``/``UNKNOWN`` means we have not
      looked yet.  That blocks new entries but must never liquidate a tracked
      position: turning "I do not know yet" into "sell everything" would be a
      self-inflicted loss on every cold start.
    * Only an explicit ``FAIL`` — a measured mismatch between local and
      exchange state — authorises a safety exit.
    * ``unknown_position_count`` counts positions the runtime does not own.
      It blocks entries and raises an alert; it does not justify closing the
      positions we *do* own and protect.
    """

    kill_switch: bool = False
    reconciliation_state: str = "PASS"
    unknown_position_count: int = 0
    unknown_order_count: int = 0
    unknown_symbols: tuple[str, ...] = ()
    protective_coverage_failed: tuple[str, ...] = ()
    stale_market_data: bool = False
    entries_blocked_reason: str | None = None
    de_risk_symbols: tuple[str, ...] = ()
    clock_healthy: bool = True
    authenticated_stream_healthy: bool = True
    market_feed_healthy: bool = True
    pending_ambiguous_order_count: int = 0

    @property
    def reconciliation_failed(self) -> bool:
        return str(self.reconciliation_state).upper() == "FAIL"

    @property
    def reconciliation_unverified(self) -> bool:
        return str(self.reconciliation_state).upper() not in {"PASS", "FAIL"}

    def entries_allowed(self) -> tuple[bool, str | None]:
        """Ordered hard safety gate for NEW exposure.

        Order matters only for which reason is reported; any single failure
        blocks.  Every condition here is measured runtime state, so a
        condition that cannot be measured must not appear in this list.
        """
        if self.kill_switch:
            return False, "KILL_SWITCH"
        if self.entries_blocked_reason:
            return False, str(self.entries_blocked_reason)
        if self.reconciliation_failed:
            return False, "RECONCILIATION_FAIL"
        if self.reconciliation_unverified:
            return False, f"RECONCILIATION_{self.reconciliation_state}"
        if self.unknown_position_count > 0:
            return False, "UNKNOWN_POSITION_PRESENT"
        if self.unknown_order_count > 0:
            return False, "UNKNOWN_ORDER_PRESENT"
        if self.pending_ambiguous_order_count > 0:
            # An order whose outcome is unknown must never be joined by a new
            # one: that is how a single ambiguous response becomes two.
            return False, "PENDING_AMBIGUOUS_ORDER"
        if self.protective_coverage_failed:
            return False, "PROTECTIVE_COVERAGE_FAILED"
        if not self.clock_healthy:
            return False, "CLOCK_UNHEALTHY"
        if not self.authenticated_stream_healthy:
            # Without the user stream we cannot observe our own fills.
            return False, "AUTHENTICATED_STREAM_UNHEALTHY"
        if not self.market_feed_healthy:
            return False, "MARKET_FEED_UNHEALTHY"
        if self.stale_market_data:
            return False, "STALE_MARKET_DATA"
        return True, None

    def safety_exit_for(self, symbol: str) -> str | None:
        if self.kill_switch:
            return "KILL_SWITCH"
        if self.reconciliation_failed:
            return "RECONCILIATION_FAIL"
        if symbol in self.unknown_symbols:
            return "UNKNOWN_POSITION_FOR_SYMBOL"
        return None


class IntentResolver:
    """Turns durable records plus fresh entry signals into explicit plans.

    ``resize_up_authorized`` stays False until an exact replay demonstrates
    that scaling into a winner is economically valid; the mission forbids
    enabling it on assumption.
    """

    def __init__(self, *, horizons: HoldingHorizons = DEFAULT_HORIZONS,
                 resize_up_authorized: bool = False) -> None:
        self.horizons = horizons
        self.resize_up_authorized = bool(resize_up_authorized)

    # ------------------------------------------------------------ exits
    def _mandatory_exit(self, record: PositionRecord, slot_ms: int, *,
                        safety: SafetyContext) -> tuple[str, str] | None:
        """Exits that apply regardless of the minimum holding period."""
        safety_reason = safety.safety_exit_for(record.symbol)
        if safety_reason:
            return "EXIT_SAFETY", safety_reason
        if record.hard_cap_at and slot_ms >= record.hard_cap_at:
            return "EXIT_HARD_CAP", "HARD_CAP_23H_FROM_FIRST_FILL"
        if (
            self.horizons.daily_forced_flat
            and record.forced_flat_at
            and slot_ms >= record.forced_flat_at
        ):
            return "EXIT_FORCED_FLAT", "FROZEN_DAILY_FORCED_FLAT"
        return None

    @staticmethod
    def _protective_exit(record: PositionRecord, *,
                         mark: float | None) -> tuple[str, str] | None:
        """Stop and take-profit evaluated locally as a backstop.

        The exchange Algo orders remain the primary protection; this local
        evaluation exists so the runtime never *holds* a position whose
        protective level has already been breached on the mark.
        """
        if mark is None:
            return None
        price = float(mark)
        if record.side == "LONG":
            if record.current_stop is not None and price <= record.current_stop:
                return "EXIT_STOP", "STOP_LEVEL_REACHED"
            if record.take_profit is not None and price >= record.take_profit:
                return "EXIT_TAKE_PROFIT", "TAKE_PROFIT_LEVEL_REACHED"
            return None
        if record.current_stop is not None and price >= record.current_stop:
            return "EXIT_STOP", "STOP_LEVEL_REACHED"
        if record.take_profit is not None and price <= record.take_profit:
            return "EXIT_TAKE_PROFIT", "TAKE_PROFIT_LEVEL_REACHED"
        return None

    def _ordinary_exit(self, record: PositionRecord, slot_ms: int, *,
                       opposite_signal: bool) -> tuple[str, str] | None:
        """Exits allowed only after the minimum holding period."""
        if slot_ms < record.minimum_hold_until:
            return None
        if record.maximum_hold_at and slot_ms >= record.maximum_hold_at:
            return "EXIT_MAX_HORIZON", "ORDINARY_MAXIMUM_HORIZON"
        if opposite_signal:
            return "EXIT_EDGE_INVALIDATED", "EXPLICIT_OPPOSITE_SIDE_SIGNAL"
        return None

    # ------------------------------------------------------------ resize
    #: Fraction of the remaining position released by one de-risk step.
    DE_RISK_REDUCE_FRACTION = 0.5

    def _resize(self, record: PositionRecord, slot_ms: int, *,
                mark: float | None,
                safety: SafetyContext) -> tuple[str, str, tuple[str, ...]] | None:
        if record.symbol in safety.de_risk_symbols:
            return ("RESIZE_DOWN", "PORTFOLIO_DE_RISK", ())
        if not self.resize_up_authorized:
            return None
        blocks: list[str] = []
        if mark is None:
            return None
        if record.unrealized(mark) <= 0:
            blocks.append("ADD_TO_LOSER_PROHIBITED")
        if slot_ms < record.minimum_hold_until:
            blocks.append("BEFORE_MINIMUM_HOLD")
        if record.current_risk_fraction >= record.initial_risk_fraction:
            blocks.append("ORIGINAL_AUTHORISED_RISK_REACHED")
        if blocks:
            return None
        return ("RESIZE_UP", "AUTHORISED_SCALE_IN", tuple(blocks))

    # ----------------------------------------------------------- resolve
    def resolve(self, *, slot_ms: int,
                records: dict,
                entry_signals=(),
                entry_candidates=(),
                forced_flat: bool = False,
                marks: dict | None = None,
                safety: SafetyContext | None = None) -> PortfolioIntent:
        """Produce one explicit action per open position and per new entry."""
        slot = int(slot_ms)
        marks = dict(marks or {})
        safety = safety or SafetyContext()
        plans: dict[str, PositionPlan] = {}
        maintained: list[str] = []
        resize: list[str] = []
        explicit_exits: list[str] = []
        risk_exits: list[str] = []

        signals_by_symbol = {
            getattr(signal, "symbol"): signal for signal in entry_signals}

        for symbol in sorted(records):
            record = records[symbol]
            if record.lifecycle_state in {"CLOSED"}:
                continue
            mark = marks.get(symbol)
            held_ms = (
                slot - record.first_fill_ms
                if record.first_fill_ms else 0)
            signal = signals_by_symbol.get(symbol)
            opposite = bool(
                signal is not None and signal.side != record.side)

            if (
                record.lifecycle_state == "EXIT_REQUESTED"
                and record.exit_reason
            ):
                # An exit is already in flight.  Exit orders are exact-once
                # per (decision, reason) downstream, so recomputing the reason
                # could turn a retry into a SECOND, differently tagged exit
                # order.  Repeat the original action and reason verbatim.
                action = (
                    record.last_action
                    if record.last_action in EXIT_ACTIONS
                    else "EXIT_SAFETY")
                plans[symbol] = PositionPlan(
                    symbol=symbol, action=action, slot_ms=slot,
                    reason=record.exit_reason, side=record.side,
                    exit_reason=record.exit_reason,
                    trade_id=record.trade_id, target_quantity=0.0,
                    held_ms=held_ms, leverage_level=record.leverage_level,
                    leverage=record.leverage,
                    blocks=("EXIT_ALREADY_REQUESTED",))
                risk_exits.append(symbol)
                continue

            decision = self._mandatory_exit(record, slot, safety=safety)
            if decision is None:
                decision = self._protective_exit(record, mark=mark)
            if decision is None and forced_flat:
                decision = ("EXIT_FORCED_FLAT", "SLOT_FORCED_FLAT")
            if decision is None:
                decision = self._ordinary_exit(
                    record, slot, opposite_signal=opposite)

            if decision is not None:
                action, exit_reason = decision
                plans[symbol] = PositionPlan(
                    symbol=symbol, action=action, slot_ms=slot,
                    reason=exit_reason, side=record.side,
                    exit_reason=exit_reason, trade_id=record.trade_id,
                    target_quantity=0.0, held_ms=held_ms,
                    leverage_level=record.leverage_level,
                    leverage=record.leverage)
                if action in {"EXIT_SAFETY", "EXIT_HARD_CAP",
                              "EXIT_FORCED_FLAT"}:
                    risk_exits.append(symbol)
                else:
                    explicit_exits.append(symbol)
                continue

            resized = self._resize(record, slot, mark=mark, safety=safety)
            if resized is not None:
                action, reason, blocks = resized
                if action == "RESIZE_DOWN":
                    target = record.current_quantity * (
                        1.0 - self.DE_RISK_REDUCE_FRACTION)
                else:
                    target = record.current_quantity
                plans[symbol] = PositionPlan(
                    symbol=symbol, action=action, slot_ms=slot,
                    reason=reason, side=record.side,
                    trade_id=record.trade_id, held_ms=held_ms,
                    target_quantity=target,
                    leverage_level=record.leverage_level,
                    leverage=record.leverage, blocks=blocks)
                maintained.append(symbol)
                resize.append(symbol)
                continue

            reason = "MINIMUM_HOLD_ACTIVE"
            if slot >= record.central_review_at:
                reason = "CENTRAL_REVIEW_PASSED_NO_EXIT_CONDITION"
            elif slot >= record.minimum_hold_until:
                reason = "NO_EXIT_CONDITION"
            plans[symbol] = PositionPlan(
                symbol=symbol, action="HOLD", slot_ms=slot, reason=reason,
                side=record.side, trade_id=record.trade_id,
                target_quantity=record.current_quantity, held_ms=held_ms,
                leverage_level=record.leverage_level,
                leverage=record.leverage,
                risk_fraction=record.current_risk_fraction)
            maintained.append(symbol)

        new_entries: list[str] = []
        if not forced_flat:
            for symbol, signal in sorted(signals_by_symbol.items()):
                if symbol in records and records[symbol].lifecycle_state \
                        not in {"CLOSED"}:
                    continue
                allowed, blocked_reason = safety.entries_allowed()
                if not allowed:
                    plans.setdefault(symbol, PositionPlan(
                        symbol=symbol, action="FLAT_NO_POSITION",
                        slot_ms=slot,
                        reason=blocked_reason or "ENTRIES_BLOCKED",
                        side=signal.side))
                    continue
                plans[symbol] = PositionPlan(
                    symbol=symbol,
                    action=(
                        "OPEN_LONG" if signal.side == "LONG"
                        else "OPEN_SHORT"),
                    slot_ms=slot, reason="NEW_ENTRY_SIGNAL",
                    side=signal.side,
                    target_notional_fraction=float(
                        getattr(signal, "maximum_notional_fraction", 0.0)),
                    leverage_level=int(getattr(signal, "leverage_level", 0)),
                    leverage=int(getattr(signal, "leverage", 1)),
                    risk_fraction=float(
                        getattr(signal, "risk_fraction", 0.0)),
                    blocks=tuple(getattr(signal, "blocks", ()) or ()))
                new_entries.append(symbol)

        desired = sorted(set(maintained) | set(new_entries))
        return PortfolioIntent(
            slot_ms=slot,
            model_version=INTENT_MODEL_VERSION,
            entry_candidates=tuple(sorted(entry_candidates)),
            entry_signals=tuple(sorted(signals_by_symbol)),
            desired_positions=tuple(desired),
            maintained_positions=tuple(sorted(maintained)),
            new_entries=tuple(sorted(new_entries)),
            resize_intents=tuple(sorted(resize)),
            explicit_exit_signals=tuple(sorted(explicit_exits)),
            risk_exits=tuple(sorted(risk_exits)),
            plans=plans,
            forced_flat=bool(forced_flat))


class PositionBook:
    """Durable set of position records with checkpoint round tripping."""

    def __init__(self, *, horizons: HoldingHorizons = DEFAULT_HORIZONS) -> None:
        self.horizons = horizons
        self.records: dict[str, PositionRecord] = {}

    def open(self, record: PositionRecord) -> PositionRecord:
        if record.symbol in self.records:
            raise IntentError("one net position per symbol")
        if record.first_fill_ms > 0:
            record.apply_schedule(self.horizons)
        record.lifecycle_state = "HELD"
        self.records[record.symbol] = record
        return record

    def confirm_first_fill(self, symbol: str, *, first_fill_ms: int,
                           average_entry_price: float,
                           quantity: float) -> PositionRecord:
        record = self.records[symbol]
        if record.first_fill_ms <= 0:
            record.first_fill_ms = int(first_fill_ms)
            record.apply_schedule(self.horizons)
        record.last_fill_ms = int(first_fill_ms)
        record.average_entry_price = float(average_entry_price)
        record.current_quantity = float(quantity)
        if record.original_quantity <= 0:
            record.original_quantity = float(quantity)
        record.lifecycle_state = "HELD"
        return record

    def apply_plan(self, plan: PositionPlan) -> PositionRecord | None:
        record = self.records.get(plan.symbol)
        if record is None:
            return None
        record.last_action = plan.action
        record.last_action_slot = plan.slot_ms
        if plan.action in EXIT_ACTIONS:
            record.lifecycle_state = "EXIT_REQUESTED"
            record.exit_reason = plan.exit_reason
        elif plan.slot_ms >= record.central_review_at:
            record.central_review_done = True
        return record

    def close(self, symbol: str, *, exit_reason: str) -> PositionRecord:
        record = self.records.pop(symbol)
        record.lifecycle_state = "CLOSED"
        record.exit_reason = exit_reason
        record.current_quantity = 0.0
        return record

    def snapshot(self) -> dict:
        return {
            symbol: record.snapshot()
            for symbol, record in sorted(self.records.items())}

    def restore(self, value: dict) -> None:
        restored: dict[str, PositionRecord] = {}
        for symbol, payload in (value or {}).items():
            record = PositionRecord.restore(dict(payload))
            if record.symbol != symbol:
                raise IntentError("restored position identity mismatch")
            restored[symbol] = record
        self.records = restored

    def with_horizons(self, horizons: HoldingHorizons) -> "PositionBook":
        book = PositionBook(horizons=horizons)
        book.records = {
            symbol: replace(record)
            for symbol, record in self.records.items()}
        return book
