"""Deterministic global-event portfolio engine for the frozen v2.1 trial."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable

from g5eval.bootstrap import Sha256Counter, percentile_linear
from g5eval import protocol as v1_protocol
from g5eval.classification import ClassificationInput, classify
from g5eval.direction import (benchmark_state_from_r90, r90_log_return,
                              state_from_r90)
from g5eval.errors import ProtocolViolation
from g5eval.volatility import sigma30
from g5eval.weights import inverse_vol_weights

from . import protocol
from .canonical import logical_hash
from .portfolio import (EquitySnapshot, MissingCausalPrice, PortfolioLedger)


@dataclass(frozen=True)
class Bar:
    symbol: str
    interval: str
    event_time: int
    available_time: int
    close: Decimal
    quote_volume: Decimal
    record_id: str
    partition: str

    @classmethod
    def from_record(cls, record: dict, partition: str) -> "Bar":
        bar = cls(record["symbol"], record["interval"], int(record["event_time"]),
                  int(record["available_time"]), Decimal(record["close"]),
                  Decimal(record["quote_volume"]), record["record_id"], partition)
        if bar.available_time < bar.event_time or bar.close <= 0 or bar.quote_volume <= 0:
            raise ProtocolViolation("invalid causal bar")
        return bar


@dataclass(frozen=True)
class FundingEvent:
    symbol: str
    event_time: int
    available_time: int
    rate: Decimal
    mark_price: Decimal | None
    record_id: str
    partition: str

    @classmethod
    def from_record(cls, record: dict, partition: str) -> "FundingEvent":
        value = record.get("mark_price")
        event = cls(record["symbol"], int(record["event_time"]),
                    int(record["available_time"]), Decimal(record["funding_rate"]),
                    None if value in (None, "") else Decimal(value),
                    record["record_id"], partition)
        if event.available_time < event.event_time:
            raise ProtocolViolation("funding available before event")
        return event


@dataclass(frozen=True)
class PendingTarget:
    symbol: str
    target_qty: Decimal
    decision_time: int
    decision_id: str
    reason: str = "STRATEGY"


@dataclass(frozen=True)
class DecisionRecord:
    decision_id: str
    timestamp: int
    variant: str
    states: dict[str, int]
    weights: dict[str, Decimal]
    targets: dict[str, Decimal]
    r90: dict[str, Decimal | None]
    sigma30: dict[str, Decimal | None]
    eligible: dict[str, bool]
    eligibility_reasons: dict[str, tuple[str, ...]]


@dataclass(frozen=True)
class EngineResult:
    variant: str
    scenario: str
    interval: str
    decisions: tuple[DecisionRecord, ...]
    fills: tuple[object, ...]
    funding: tuple[object, ...]
    equity: tuple[EquitySnapshot, ...]
    returns: tuple[Decimal, ...]
    return_timestamps: tuple[int, ...]
    invalid_intervals: int
    non_evaluable_reasons: dict[str, int]
    invalidity_flags: tuple[str, ...]
    complete_blocks: tuple[Decimal, ...]
    lower95: Decimal | None
    upper95: Decimal | None
    observed_mean: Decimal | None
    ledger_hash: str
    event_order_hash: str


def _return_segments(returns: tuple[Decimal, ...], timestamps: tuple[int, ...],
                     step: int) -> tuple[tuple[Decimal, ...], ...]:
    if len(returns) != len(timestamps):
        raise ProtocolViolation("return/timestamp cardinality mismatch")
    segments: list[list[Decimal]] = []
    previous: int | None = None
    for value, timestamp in zip(returns, timestamps):
        if previous is None or timestamp - previous != step:
            segments.append([])
        segments[-1].append(value)
        previous = timestamp
    return tuple(tuple(segment) for segment in segments)


def _block_returns(returns: tuple[Decimal, ...], timestamps: tuple[int, ...],
                   length: int, step: int) -> tuple[Decimal, ...]:
    blocks: list[Decimal] = []
    for segment in _return_segments(returns, timestamps, step):
        for start in range(0, len(segment) - length + 1, length):
            product = Decimal(1)
            for value in segment[start:start + length]:
                product *= Decimal(1) + value
            blocks.append(product - Decimal(1))
    return tuple(blocks)


def _segmented_bootstrap(returns: tuple[Decimal, ...], timestamps: tuple[int, ...],
                         *, length: int, step: int) -> tuple[Decimal, Decimal] | None:
    """Frozen MBB whose candidate windows can never cross a causal gap."""
    segments = _return_segments(returns, timestamps, step)
    windows = [segment[start:start + length]
               for segment in segments
               for start in range(0, len(segment) - length + 1)]
    complete_count = sum(len(segment) // length for segment in segments)
    if not windows or complete_count == 0:
        return None
    window_returns: list[Decimal] = []
    for window in windows:
        product = Decimal(1)
        for value in window:
            product *= Decimal(1) + value
        window_returns.append(product - Decimal(1))
    rng = Sha256Counter(v1_protocol.bootstrap_seed())
    means: list[Decimal] = []
    for _ in range(10000):
        composed = [window_returns[rng.next_below(len(window_returns))]
                    for _block in range(complete_count)]
        means.append(sum(composed, Decimal(0)) / Decimal(len(composed)))
    means.sort()
    rendered = [float(value) for value in means]
    return (Decimal(str(percentile_linear(rendered, Decimal("2.5")))),
            Decimal(str(percentile_linear(rendered, Decimal("97.5")))))


class PortfolioEngine:
    def __init__(self, *, variant: str, scenario: str, interval: str,
                 bars: Iterable[Bar], funding: Iterable[FundingEvent],
                 trial_id: str,
                 listing_time: dict[str, int] | None = None,
                 delisting_time: dict[str, int | None] | None = None,
                 control_weights: dict[int, dict[str, Decimal]] | None = None,
                 compute_bootstrap: bool = False) -> None:
        if variant not in protocol.VARIANTS or scenario not in protocol.SCENARIOS:
            raise ProtocolViolation("unknown engine replica")
        if interval not in protocol.INTERVALS:
            raise ProtocolViolation("unknown interval")
        self.variant = variant
        self.scenario = scenario
        self.interval = interval
        all_bars = tuple(bars)
        self.bars = tuple(bar for bar in all_bars if bar.interval == interval)
        self.daily_bars = {symbol: tuple(sorted(
            (bar for bar in all_bars
             if bar.interval == "1d" and bar.symbol == symbol),
            key=lambda item: (item.available_time, item.record_id)))
            for symbol in protocol.SYMBOLS}
        self.funding_events = tuple(funding)
        self.listing_time = listing_time or {symbol: 0 for symbol in protocol.SYMBOLS}
        self.delisting_time = delisting_time or {symbol: None for symbol in protocol.SYMBOLS}
        self.control_weights = control_weights or {}
        self.compute_bootstrap = compute_bootstrap
        self.ledger = PortfolioLedger(f"{trial_id}:{variant}:{scenario}:{interval}")
        self.marks: dict[str, Decimal] = {}
        self.mark_times: dict[str, int] = {}
        self.histories: dict[str, list[Bar]] = {symbol: [] for symbol in protocol.SYMBOLS}
        self.pending: dict[str, PendingTarget] = {}
        self.liquidation_pending: dict[str, int] = {}
        self.decisions: list[DecisionRecord] = []
        self.equity_snapshots: list[EquitySnapshot] = []
        self.invalid_intervals = 0
        self.non_evaluable_reasons: dict[str, int] = {}
        self.invalidity_flags: set[str] = set()
        self._event_order: list[tuple[int, int, str, str]] = []
        self._equity_peak = protocol.INITIAL_WALLET

    def _drawdown_cap(self, equity: Decimal) -> Decimal:
        drawdown = max(Decimal(0), Decimal(1) - equity / self._equity_peak)
        return (Decimal(1) if drawdown < Decimal("0.10") else
                Decimal("0.75") if drawdown < Decimal("0.15") else
                Decimal("0.50") if drawdown < Decimal("0.20") else Decimal(0))

    def _candidate_passes(self, symbol: str, delta: Decimal, reference: Decimal,
                          decision_time: int, event_time: int,
                          fill_time: int, *, liquidation: bool = False) -> bool:
        preview = self.ledger.clone()
        try:
            preview.execute(
                symbol=symbol, signed_delta=delta, reference_price=reference,
                reference_event_time=event_time, decision_time=decision_time,
                fill_time=fill_time, scenario=self.scenario, kind="RISK_PREVIEW",
                liquidation=liquidation)
            return self._ledger_within_limits(preview, fill_time)
        except ProtocolViolation:
            return False

    def _ledger_within_limits(self, ledger: PortfolioLedger, timestamp: int,
                              *, update_peak: bool = False) -> bool:
        snapshot = ledger.snapshot(timestamp, self.marks)
        if update_peak:
            self._equity_peak = max(self._equity_peak, snapshot.equity)
        cap = self._drawdown_cap(snapshot.equity)
        if snapshot.gross_notional > snapshot.equity * cap:
            return False
        free_collateral = snapshot.equity - ledger.initial_margin_total()
        if free_collateral < snapshot.equity * Decimal("0.25"):
            return False
        for name, position in ledger.positions.items():
            if position.quantity == 0:
                continue
            mark = self.marks[name]
            distance = ledger.liquidation_distance(name, mark)
            if (ledger.liquidation_breached(name, mark) or distance is None or
                    distance < Decimal("0.25")):
                return False
        return True

    def _post_fill_revalidate(self, timestamp: int, *, corrective: bool) -> None:
        try:
            valid = self._ledger_within_limits(
                self.ledger, timestamp, update_peak=True)
        except ProtocolViolation:
            valid = False
        if not valid and not corrective:
            raise ProtocolViolation("hard risk invariant failed after fill")

    def _note_non_evaluable(self, reason: str) -> None:
        self.invalid_intervals += 1
        self.non_evaluable_reasons[reason] = self.non_evaluable_reasons.get(reason, 0) + 1

    def _schedule_drift_reduction(self, timestamp: int) -> None:
        if not any(position.quantity for position in self.ledger.positions.values()):
            return
        try:
            valid = self._ledger_within_limits(
                self.ledger, timestamp, update_peak=True)
        except ProtocolViolation:
            valid = False
        if valid:
            return
        for symbol, position in self.ledger.positions.items():
            if position.quantity == 0:
                continue
            mark = self.marks.get(symbol)
            if mark is not None and self.ledger.liquidation_breached(symbol, mark):
                self.liquidation_pending[symbol] = timestamp
            else:
                decision_id = logical_hash({"kind": "RISK_DRIFT", "symbol": symbol,
                                            "decision_time": timestamp})
                self.pending[symbol] = PendingTarget(
                    symbol, Decimal(0), timestamp, decision_id, "RISK_DRIFT")

    def _events(self) -> list[tuple[int, int, str, str, object]]:
        events: list[tuple[int, int, str, str, object]] = []
        for funding in self.funding_events:
            if funding.mark_price is not None:
                events.append((funding.available_time, 10, funding.symbol,
                               funding.record_id, ("MARK", funding)))
            events.append((funding.available_time, 20, funding.symbol,
                           funding.record_id, ("FUNDING", funding)))
        for bar in self.bars:
            events.append((bar.available_time, 30, bar.symbol, bar.record_id,
                           ("BAR", bar)))
        events.sort(key=lambda item: item[:4])
        return events

    def _risk_reduced_delta(self, symbol: str, desired_delta: Decimal,
                             reference_price: Decimal, *, decision_time: int,
                             reference_event_time: int, fill_time: int,
                             corrective: bool = False,
                             liquidation: bool = False) -> Decimal:
        if self._candidate_passes(symbol, desired_delta, reference_price,
                                  decision_time, reference_event_time, fill_time,
                                  liquidation=liquidation):
            return desired_delta
        current = self.ledger.positions[symbol].quantity
        desired_after = current + desired_delta
        reducing = current != 0 and (desired_after == 0 or (
            current * desired_after > 0 and abs(desired_after) <= abs(current)))
        if reducing:
            return desired_delta if corrective else Decimal(0)
        low = Decimal(0)
        high = Decimal(1)
        for _ in range(128):
            middle = (low + high) / Decimal(2)
            candidate = desired_delta * middle
            if candidate != 0 and self._candidate_passes(
                     symbol, candidate, reference_price, decision_time,
                     reference_event_time, fill_time,
                     liquidation=liquidation):
                low = middle
            else:
                high = middle
        desired_delta *= low
        if desired_delta == 0:
            return Decimal(0)
        return desired_delta

    def _fill_pending(self, bar: Bar) -> None:
        position = self.ledger.positions[bar.symbol]
        if bar.symbol in self.liquidation_pending:
            liquidation_decision_time = self.liquidation_pending[bar.symbol]
            if bar.event_time <= liquidation_decision_time:
                return
            if position.quantity != 0:
                liquidation_delta = self._risk_reduced_delta(
                    bar.symbol, -position.quantity, bar.close,
                    decision_time=liquidation_decision_time,
                    reference_event_time=bar.event_time,
                    fill_time=bar.available_time, corrective=True,
                    liquidation=True)
                if liquidation_delta != -position.quantity:
                    raise ProtocolViolation(
                        "total liquidation preview did not preserve full reduction")
                self.ledger.execute(
                    symbol=bar.symbol, signed_delta=liquidation_delta,
                    reference_price=bar.close, reference_event_time=bar.event_time,
                    decision_time=liquidation_decision_time,
                    fill_time=bar.available_time, scenario=self.scenario,
                    kind="TOTAL_LIQUIDATION", liquidation=True)
                self._post_fill_revalidate(bar.available_time, corrective=True)
                self._schedule_drift_reduction(bar.available_time)
            self.liquidation_pending.pop(bar.symbol, None)
            self.pending.pop(bar.symbol, None)
            return
        pending = self.pending.get(bar.symbol)
        if pending is None or bar.event_time <= pending.decision_time:
            return
        target = pending.target_qty
        current = position.quantity
        if current == target:
            self.pending.pop(bar.symbol, None)
            return
        # A flip is two explicit fills at the same first eligible price event.
        if current != 0 and target != 0 and current * target < 0:
            close_delta = self._risk_reduced_delta(
                bar.symbol, -current, bar.close, decision_time=pending.decision_time,
                reference_event_time=bar.event_time, fill_time=bar.available_time)
            if close_delta == 0:
                self.pending.pop(bar.symbol, None)
                return
            self.ledger.execute(
                symbol=bar.symbol, signed_delta=close_delta,
                reference_price=bar.close, reference_event_time=bar.event_time,
                decision_time=pending.decision_time, fill_time=bar.available_time,
                scenario=self.scenario, kind="FLIP_CLOSE")
            self._post_fill_revalidate(bar.available_time, corrective=False)
            current = Decimal(0)
        delta = target - current
        delta = self._risk_reduced_delta(
            bar.symbol, delta, bar.close, decision_time=pending.decision_time,
            reference_event_time=bar.event_time, fill_time=bar.available_time,
            corrective=pending.reason == "RISK_DRIFT")
        if delta != 0:
            kind = "RISK_EXIT" if pending.reason == "RISK_DRIFT" else (
                "OPEN" if current == 0 else (
                "INCREASE" if current * delta > 0 else
                "FULL_CLOSE" if current + delta == 0 else "PARTIAL_CLOSE"))
            self.ledger.execute(
                symbol=bar.symbol, signed_delta=delta,
                reference_price=bar.close, reference_event_time=bar.event_time,
                decision_time=pending.decision_time,
                fill_time=bar.available_time, scenario=self.scenario, kind=kind)
            self._post_fill_revalidate(
                bar.available_time, corrective=pending.reason == "RISK_DRIFT")
            self._schedule_drift_reduction(bar.available_time)
            if self.ledger.liquidation_breached(bar.symbol, self.marks[bar.symbol]):
                self.liquidation_pending[bar.symbol] = bar.available_time
        self.pending.pop(bar.symbol, None)

    def _eligibility(self, symbol: str, timestamp: int
                     ) -> tuple[bool, tuple[str, ...], bool, Decimal | None]:
        history = self.histories[symbol]
        reasons: list[str] = []
        critical = False
        lookback = protocol.LOOKBACK[self.interval]
        if len(history) <= lookback:
            reasons.append("insufficient exact 90d warmup")
        else:
            expected = 14_400_000 if self.interval == "4h" else 86_400_000
            segment = history[-lookback - 1:]
            if any(right.event_time - left.event_time != expected
                   for left, right in zip(segment, segment[1:])):
                reasons.append("critical bar gap in exact r90 window")
                critical = True
        valid_window = 180 if self.interval == "4h" else 30
        recent = history[-valid_window:]
        valid = sum(1 for bar in recent
                    if bar.available_time <= timestamp and bar.close > 0
                    and bar.quote_volume > 0)
        if len(recent) < valid_window or Decimal(valid) / Decimal(valid_window) < Decimal("0.99"):
            reasons.append("30d completeness/liquidity below 99 percent")
            critical = len(history) >= lookback
        daily = [bar for bar in self.daily_bars[symbol]
                  if bar.available_time < timestamp][-30:]
        if not daily and self.interval == "4h":
            # Synthetic unit oracles may provide only the primary grid. The
            # production runner always supplies the independent G3 daily grid.
            daily = history[:-1][5::6][-30:]
        capacity: Decimal | None = None
        if len(daily) < 30:
            reasons.append("lagged 30d daily quote-volume median unavailable")
        else:
            ordered_volume = sorted(bar.quote_volume for bar in daily)
            median_volume = (ordered_volume[14] + ordered_volume[15]) / Decimal(2)
            if median_volume <= 0:
                reasons.append("lagged 30d daily quote-volume median unavailable")
            else:
                capacity = median_volume * Decimal("0.0001")
        if self.listing_time.get(symbol, timestamp + 1) > timestamp:
            reasons.append("instrument not yet listed point-in-time")
        delisting = self.delisting_time.get(symbol)
        if delisting is not None and timestamp >= delisting:
            reasons.append("instrument delisted point-in-time")
        return not reasons, tuple(reasons), critical, capacity

    def _decision(self, timestamp: int) -> bool:
        if any(symbol not in self.marks for symbol in protocol.SYMBOLS):
            self._note_non_evaluable("causal_mark_unavailable")
            return False
        try:
            if not self._ledger_within_limits(
                    self.ledger, timestamp, update_peak=True):
                self._schedule_drift_reduction(timestamp)
                self._note_non_evaluable("risk_drift_pending_reduction")
                return False
        except ProtocolViolation:
            self._schedule_drift_reduction(timestamp)
            self._note_non_evaluable("risk_state_unavailable")
            return False
        latest = {symbol: self.histories[symbol][-1] for symbol in protocol.SYMBOLS}
        if any(bar.partition != "development" for bar in latest.values()):
            return False
        closes = {symbol: tuple(bar.close for bar in self.histories[symbol])
                  for symbol in protocol.SYMBOLS}
        states: dict[str, int] = {}
        r90_values: dict[str, Decimal | None] = {}
        sigmas: dict[str, Decimal | None] = {}
        eligibility: dict[str, bool] = {}
        eligibility_reasons: dict[str, tuple[str, ...]] = {}
        capacities: dict[str, Decimal | None] = {}
        critical = False
        for symbol in protocol.SYMBOLS:
            eligible, reasons, invalid, capacity = self._eligibility(symbol, timestamp)
            eligibility[symbol] = eligible
            eligibility_reasons[symbol] = reasons
            critical = critical or invalid
            capacities[symbol] = capacity
            index = len(closes[symbol]) - 1
            r90 = r90_log_return(closes[symbol], index, self.interval)
            sigma = sigma30(closes[symbol], index, self.interval)
            r90_values[symbol] = r90
            sigmas[symbol] = sigma
            if not eligible or self.variant == "flat_cash":
                states[symbol] = 0
            elif self.variant == "strategy":
                states[symbol] = state_from_r90(r90, protocol.BAND, sigma is not None)
            elif self.variant == "no_band_signal":
                states[symbol] = benchmark_state_from_r90(r90, sigma is not None)
            elif self.variant == "permanent_long_btc":
                states[symbol] = 1 if symbol == "BTCUSDT" else 0
            elif self.variant == "permanent_long_eth":
                states[symbol] = 1 if symbol == "ETHUSDT" else 0
            elif self.variant == "long_only_portfolio":
                states[symbol] = 1
            elif self.variant == "negative_control":
                control = self.control_weights.get(timestamp)
                if control is None:
                    states[symbol] = 0
                else:
                    value = control[symbol] if eligible else Decimal(0)
                    states[symbol] = 1 if value > 0 else -1 if value < 0 else 0
            else:
                raise ProtocolViolation("unsupported D-26 control")
        if critical:
            self._note_non_evaluable("critical_D25_failure")
            return False
        if not any(eligibility.values()):
            self._note_non_evaluable("no_D25_eligible_symbol")
            return False
        if self.variant == "negative_control":
            control = self.control_weights.get(timestamp)
            if control is None:
                self._note_non_evaluable("negative_control_incomplete_tail")
                return False
            weights = {symbol: (control[symbol] if eligibility[symbol] else Decimal(0))
                       for symbol in protocol.SYMBOLS}
            if sum((abs(value) for value in weights.values()), Decimal(0)) > Decimal(1):
                raise ProtocolViolation("negative control gross weight exceeds one")
        else:
            weights = inverse_vol_weights(states, sigmas)
        snapshot = self.ledger.snapshot(timestamp, self.marks)
        self._equity_peak = max(self._equity_peak, snapshot.equity)
        gross_cap = self._drawdown_cap(snapshot.equity)
        targets: dict[str, Decimal] = {}
        for symbol in protocol.SYMBOLS:
            target = weights[symbol] * gross_cap * snapshot.equity / self.marks[symbol]
            capacity = capacities[symbol]
            if capacity is not None and abs(target * self.marks[symbol]) > capacity:
                target = (Decimal(1) if target > 0 else Decimal(-1)) * (
                    capacity / self.marks[symbol])
            current = self.ledger.positions[symbol].quantity
            # D-32: no same-direction pyramiding; deterministic risk suppression.
            if current != 0 and target * current > 0 and abs(target) > abs(current):
                target = current
            targets[symbol] = target
        body = {
            "timestamp": timestamp, "variant": self.variant,
            "scenario": self.scenario, "interval": self.interval,
            "states": states, "weights": weights, "targets": targets,
            "r90": r90_values, "sigma30": sigmas,
            "eligible": eligibility, "eligibility_reasons": eligibility_reasons,
            "bar_record_ids": {symbol: latest[symbol].record_id for symbol in protocol.SYMBOLS},
        }
        decision_id = logical_hash(body)
        decision = DecisionRecord(decision_id, timestamp, self.variant, states,
                                  weights, targets, r90_values, sigmas,
                                  eligibility, eligibility_reasons)
        self.decisions.append(decision)
        for symbol in protocol.SYMBOLS:
            self.pending[symbol] = PendingTarget(symbol, targets[symbol], timestamp,
                                                 decision_id)
        return True

    def run(self) -> EngineResult:
        with protocol.decimal_scope():
            return self._run()

    def _run(self) -> EngineResult:
        events = self._events()
        index = 0
        previous_equity: Decimal | None = None
        previous_timestamp: int | None = None
        returns: list[Decimal] = []
        return_timestamps: list[int] = []
        expected_step = 14_400_000 if self.interval == "4h" else 86_400_000
        while index < len(events):
            timestamp = events[index][0]
            group: list[tuple[int, int, str, str, object]] = []
            while index < len(events) and events[index][0] == timestamp:
                group.append(events[index])
                index += 1
            development_bars: set[str] = set()
            for event_time, priority, symbol, record_id, payload in group:
                self._event_order.append((event_time, priority, symbol, record_id))
                kind, item = payload  # type: ignore[misc]
                if kind == "MARK":
                    funding = item
                    prior_time = self.mark_times.get(symbol)
                    if prior_time is None or funding.event_time > prior_time:
                        self.marks[symbol] = funding.mark_price
                        self.mark_times[symbol] = funding.event_time
                        if self.ledger.liquidation_breached(
                                symbol, funding.mark_price):
                            self.liquidation_pending[symbol] = funding.available_time
                            self.pending.pop(symbol, None)
                        self._schedule_drift_reduction(funding.available_time)
                    elif (funding.event_time == prior_time and
                          self.marks[symbol] != funding.mark_price):
                        raise ProtocolViolation(
                            "conflicting mark at identical event_time")
                elif kind == "FUNDING":
                    funding = item
                    self.ledger.settle_funding(
                        record_id=funding.record_id, symbol=symbol,
                        event_time=funding.event_time, rate=funding.rate,
                        mark_price=funding.mark_price)
                    self._schedule_drift_reduction(funding.available_time)
                elif kind == "BAR":
                    bar = item
                    self._fill_pending(bar)
                    history = self.histories[symbol]
                    if history and (bar.event_time <= history[-1].event_time or
                                    bar.available_time <= history[-1].available_time):
                        raise ProtocolViolation("bar time travel or duplicate")
                    history.append(bar)
                    if bar.partition == "development":
                        development_bars.add(symbol)
                else:
                    raise ProtocolViolation("unknown event type")
            if development_bars == set(protocol.SYMBOLS):
                if not self._decision(timestamp):
                    previous_equity = None
                    previous_timestamp = None
                    continue
                try:
                    snapshot = self.ledger.snapshot(timestamp, self.marks)
                except MissingCausalPrice:
                    # Critical missing mark is unevaluable, never a favorable FLAT return.
                    self._note_non_evaluable("snapshot_mark_unavailable")
                    previous_equity = None
                    previous_timestamp = None
                    continue
                self.equity_snapshots.append(snapshot)
                if (previous_equity is not None and previous_timestamp is not None and
                        timestamp - previous_timestamp == expected_step):
                    returns.append(snapshot.equity / previous_equity - Decimal(1))
                    return_timestamps.append(timestamp)
                elif previous_equity is not None:
                    self._note_non_evaluable("nonconsecutive_evaluable_interval")
                previous_equity = snapshot.equity
                previous_timestamp = timestamp
        tuple_returns = tuple(returns)
        tuple_timestamps = tuple(return_timestamps)
        block_returns = _block_returns(
            tuple_returns, tuple_timestamps, protocol.BLOCK_LENGTH[self.interval],
            expected_step)
        lower: Decimal | None = None
        upper: Decimal | None = None
        if self.compute_bootstrap and block_returns:
            bootstrap = _segmented_bootstrap(
                tuple_returns, tuple_timestamps,
                length=protocol.BLOCK_LENGTH[self.interval], step=expected_step)
            if bootstrap is not None:
                lower, upper = bootstrap
        observed = (sum(block_returns, Decimal(0)) / Decimal(len(block_returns))
                    if block_returns else None)
        return EngineResult(
            self.variant, self.scenario, self.interval, tuple(self.decisions),
            tuple(self.ledger.fills), tuple(self.ledger.funding_records),
            tuple(self.equity_snapshots), tuple_returns, tuple_timestamps,
            self.invalid_intervals, dict(self.non_evaluable_reasons),
            tuple(sorted(self.invalidity_flags)),
            block_returns, lower, upper, observed, self.ledger.logical_hash(),
            logical_hash(self._event_order))


def classify_primary(results: dict[tuple[str, str, str], EngineResult]) -> dict:
    base = results[("strategy", "base", "4h")]
    adverse = results[("strategy", "adverse", "4h")]
    mean_delta = (protocol.BAND if base.complete_blocks else None)
    classification = classify(ClassificationInput(
        lower95_base=base.lower95,
        upper95_base=base.upper95,
        observed_mean_base=base.observed_mean,
        mean_delta_k=mean_delta,
        adverse_mean=adverse.observed_mean,
        evaluable_blocks=len(base.complete_blocks),
        fee_backfill_turnover_fraction=Decimal(0),
        invalidity_flags=base.invalidity_flags))
    return {
        "experiment_valid": classification.experiment_valid,
        "classification": classification.classification,
        "reasons": classification.reasons,
        "objective_authority": "D-27_ONLY",
        "complete_blocks": len(base.complete_blocks),
        "lower95_base": base.lower95,
        "upper95_base": base.upper95,
        "observed_mean_base": base.observed_mean,
        "mean_delta_k": mean_delta,
        "adverse_mean": adverse.observed_mean,
        "non_evaluable_intervals": base.invalid_intervals,
        "non_evaluable_reasons": base.non_evaluable_reasons,
        "invalidity_flags": base.invalidity_flags,
    }
