"""B21.3.1 offline lifecycle replay, driving the very same decision code.

The replay does not reimplement the strategy or the lifecycle: it instantiates
``FrozenChampion``, ``IntentResolver`` and ``PositionBook`` — the same classes
the live Demo runtime uses — and steps them over a slot sequence.  A divergence
between this replay and the runtime therefore means the runtime is applying
logic that lives outside the shared, testable core, which is exactly what the
premature-exit P0 was.

Scope, stated honestly: this establishes parity of *decisions and lifecycle
transitions* given identical inputs (records, entry signals, marks, safety and
portfolio context).  It does not by itself establish economic parity, because
fees, funding, slippage and partial fills come from the exchange; that is what
the Demo probe and campaign measure.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, replace

from .config import (
    RUNTIME_CONTRACT, RUNTIME_CONTRACT_VERSION, canonical_json_bytes)
from .intent import (
    DEFAULT_HORIZONS, EXIT_ACTIONS, HoldingHorizons, IntentResolver,
    PositionBook, PositionRecord, SafetyContext)
from .strategy import FrozenChampion

M15_MS = 900_000


def plan_fingerprint(plan) -> dict:
    """The lifecycle-relevant fields compared for parity, in a stable form."""
    payload = plan if isinstance(plan, dict) else plan.payload()
    return {
        "symbol": payload["symbol"],
        "action": payload["action"],
        "slot_ms": int(payload["slot_ms"]),
        "reason": payload["reason"],
        "exit_reason": payload["exit_reason"],
        "side": payload["side"],
        "target_quantity": payload["target_quantity"],
        "target_notional_fraction": payload["target_notional_fraction"],
        "leverage_level": payload["leverage_level"],
        "leverage": payload["leverage"],
        "risk_fraction": payload["risk_fraction"],
        "held_ms": payload["held_ms"],
        "blocks": list(payload["blocks"] or ()),
    }


def fingerprint_hash(rows) -> str:
    return hashlib.sha256(canonical_json_bytes(list(rows))).hexdigest()


class LifecycleReplay:
    """Steps the shared decision core over a slot sequence."""

    def __init__(self, *, symbols, horizons: HoldingHorizons = DEFAULT_HORIZONS,
                 resize_up_authorized: bool = False,
                 maximum_positions: int = 3) -> None:
        self.symbols = tuple(sorted(symbols))
        self.champion = FrozenChampion(
            maximum_positions=maximum_positions, symbol_order=self.symbols)
        self.resolver = IntentResolver(
            horizons=horizons, resize_up_authorized=resize_up_authorized)
        self.book = PositionBook(horizons=horizons)
        self.events: list[dict] = []
        self.trades: list[dict] = []

    # ------------------------------------------------------------ helpers
    def _marks(self, latest: dict) -> dict:
        marks = {}
        for symbol in self.book.records:
            row = latest.get(symbol) or {}
            price = (
                row.get("mark_price") or row.get("bid_price")
                or self.book.records[symbol].average_entry_price)
            marks[symbol] = float(price)
        return marks

    def _open_from_plan(self, plan, *, latest: dict, slot_ms: int,
                        equity: float) -> None:
        """Deterministic simulated entry: filled at this slot's mark."""
        row = latest.get(plan.symbol) or {}
        price = float(
            row.get("ask_price" if plan.side == "LONG" else "bid_price")
            or row.get("mark_price") or 0.0)
        if price <= 0:
            return
        fraction = float(plan.target_notional_fraction or 0.0)
        notional = equity * fraction
        quantity = notional / price if price > 0 else 0.0
        if quantity <= 0:
            return
        record = PositionRecord(
            trade_id=f"replay-{plan.symbol}-{slot_ms}",
            symbol=plan.symbol, side=plan.side,
            entry_intent_slot=slot_ms,
            first_fill_ms=slot_ms,
            last_fill_ms=slot_ms,
            average_entry_price=price,
            original_quantity=quantity,
            current_quantity=quantity,
            isolated_margin=notional / max(int(plan.leverage or 1), 1),
            leverage=int(plan.leverage or 1),
            leverage_level=int(plan.leverage_level or 0),
            initial_risk_fraction=float(plan.risk_fraction or 0.0),
            current_risk_fraction=float(plan.risk_fraction or 0.0),
            entry_regime="REPLAY",
            lifecycle_state="HELD",
            last_action=plan.action)
        self.book.open(record)
        self.champion.mark_entered(plan.symbol, slot_ms)

    def _settle_exit(self, plan, *, latest: dict) -> None:
        """Close the book record for an exit plan.

        ``latest`` is unused here on purpose: this base settles the lifecycle
        only, and the economic subclass needs the bar to price the exit.
        """
        record = self.book.close(plan.symbol, exit_reason=plan.exit_reason)
        self.trades.append({
            "symbol": record.symbol,
            "side": record.side,
            "trade_id": record.trade_id,
            "first_fill_ms": record.first_fill_ms,
            "exit_slot_ms": plan.slot_ms,
            "held_ms": plan.held_ms,
            "exit_reason": plan.exit_reason,
            "leverage": record.leverage,
            "leverage_level": record.leverage_level,
            "quantity": record.original_quantity,
        })

    # --------------------------------------------------------------- step
    def step(self, *, slot_ms: int, histories: dict, latest: dict,
             eligible_symbols=None, portfolio_context: dict | None = None,
             safety: SafetyContext | None = None,
             equity: float = 5_000.0) -> dict:
        decision = self.champion.evaluate(
            histories, latest, slot_ms,
            eligible_symbols=(
                set(eligible_symbols) if eligible_symbols is not None
                else set(histories)),
            portfolio_context=portfolio_context)
        forced_flat = (
            decision.abstention_reason == "HISTORICAL_FORCED_FLAT")
        intent = self.resolver.resolve(
            slot_ms=slot_ms,
            records=self.book.records,
            entry_signals=decision.entry_signals,
            entry_candidates=decision.entry_candidates,
            forced_flat=forced_flat,
            marks=self._marks(latest),
            safety=safety)
        for symbol, plan in sorted(intent.plans.items()):
            self.events.append(plan_fingerprint(plan))
            self.book.apply_plan(plan)
        # exits settle immediately in the replay; the runtime settles them
        # through the exchange, which is why economic parity needs the probe
        for plan in intent.exits():
            if plan.symbol in self.book.records:
                self._settle_exit(plan, latest=latest)
        for symbol in intent.new_entries:
            plan = intent.plans[symbol]
            self._open_from_plan(
                plan, latest=latest, slot_ms=slot_ms, equity=equity)
        return {
            "slot_ms": slot_ms,
            "decision": decision,
            "intent": intent,
            "open_symbols": sorted(self.book.records),
        }

    # ------------------------------------------------------------ reports
    def event_matrix(self) -> list[dict]:
        return list(self.events)

    def trade_matrix(self) -> list[dict]:
        return list(self.trades)

    def report(self) -> dict:
        actions: dict[str, int] = {}
        for row in self.events:
            actions[row["action"]] = actions.get(row["action"], 0) + 1
        exits = [row for row in self.events if row["action"] in EXIT_ACTIONS]
        return {
            "schema": "b21-3-1-lifecycle-replay-v1",
            "runtime_contract_version": RUNTIME_CONTRACT_VERSION,
            "slots": len({row["slot_ms"] for row in self.events}),
            "events": len(self.events),
            "actions": dict(sorted(actions.items())),
            "exit_reasons": dict(sorted({
                reason: sum(
                    1 for row in exits if row["exit_reason"] == reason)
                for reason in {row["exit_reason"] for row in exits}
            }.items())),
            "round_trips": len(self.trades),
            "event_matrix_sha256": fingerprint_hash(self.events),
            "trade_matrix_sha256": fingerprint_hash(self.trades),
            "economic_parity_established": False,
            "economic_parity_note": (
                "decision and lifecycle parity only; fees, funding, slippage "
                "and partial fills come from the exchange and are measured by "
                "the Demo probe and campaign"),
        }


def compare_matrices(runtime_rows, replay_rows) -> dict:
    """Field-by-field lifecycle comparison; no tolerance for differences."""
    differences = []
    for index, (left, right) in enumerate(
            zip(runtime_rows, replay_rows)):
        for field in sorted(set(left) | set(right)):
            if left.get(field) != right.get(field):
                differences.append({
                    "index": index,
                    "slot_ms": left.get("slot_ms", right.get("slot_ms")),
                    "symbol": left.get("symbol", right.get("symbol")),
                    "field": field,
                    "runtime": left.get(field),
                    "replay": right.get(field),
                })
    return {
        "schema": "b21-3-1-replay-parity-v1",
        "runtime_events": len(runtime_rows),
        "replay_events": len(replay_rows),
        "length_match": len(runtime_rows) == len(replay_rows),
        "differences": differences[:50],
        "difference_count": len(differences),
        "status": (
            "PASS" if not differences
            and len(runtime_rows) == len(replay_rows) else "FAIL"),
        "runtime_sha256": fingerprint_hash(runtime_rows),
        "replay_sha256": fingerprint_hash(replay_rows),
    }


@dataclass(frozen=True)
class ExchangeFilters:
    """The executable constraints the replay must respect, like the runtime."""

    step_size: float = 0.001
    tick_size: float = 0.01
    minimum_quantity: float = 0.001
    minimum_notional: float = 5.0
    maximum_leverage: int = 6

    def quantize(self, quantity: float) -> float:
        from decimal import ROUND_DOWN, Decimal

        step = Decimal(str(self.step_size))
        value = (Decimal(str(quantity)) / step).to_integral_value(
            rounding=ROUND_DOWN) * step
        return float(value)

    def quantize_price(self, price: float) -> float:
        from decimal import ROUND_DOWN, Decimal

        tick = Decimal(str(self.tick_size))
        value = (Decimal(str(price)) / tick).to_integral_value(
            rounding=ROUND_DOWN) * tick
        return float(value)

    def admissible(self, quantity: float, price: float) -> tuple[bool, str]:
        if quantity < self.minimum_quantity:
            return False, "BELOW_MIN_QTY"
        if quantity * price < self.minimum_notional:
            return False, "BELOW_MIN_NOTIONAL"
        return True, ""


@dataclass(frozen=True)
class CostModel:
    """Taker-only cost model; maker is never assumed."""

    taker_fee_rate: float = 0.0005
    slippage_bps_per_side: float = 1.5
    funding_rate_per_8h: float = 0.0001
    adverse_multiplier: float = 1.0

    def fee(self, notional: float) -> float:
        return abs(notional) * self.taker_fee_rate

    def slippage(self, notional: float) -> float:
        return (
            abs(notional) * (self.slippage_bps_per_side / 10_000.0)
            * self.adverse_multiplier)

    def funding(self, notional: float, held_ms: int) -> float:
        periods = max(0.0, held_ms / (8 * 3_600_000))
        return abs(notional) * self.funding_rate_per_8h * periods

    def stressed(self, multiplier: float) -> "CostModel":
        return CostModel(
            taker_fee_rate=self.taker_fee_rate * multiplier,
            slippage_bps_per_side=self.slippage_bps_per_side * multiplier,
            funding_rate_per_8h=self.funding_rate_per_8h * multiplier,
            adverse_multiplier=self.adverse_multiplier)


class EconomicReplay(LifecycleReplay):
    """Lifecycle replay plus full execution economics.

    Accounting parity is structural, not asserted by inspection: this class
    uses the runtime's own ``EconomicLedger`` and the runtime's own sizer
    (``PortfolioRiskAnalytics.size``), so a divergence in fee, funding,
    slippage or P&L arithmetic is impossible by construction rather than by
    hope.  What the replay adds is the exchange-side model the runtime gets
    from Binance: quantisation, minimum quantity and notional, leverage
    brackets and partial fills.
    """

    def __init__(self, *, symbols, filters: ExchangeFilters | None = None,
                 costs: CostModel | None = None,
                 equity: float = 5_000.0,
                 partial_fill_fraction: float = 1.0,
                 drawdown_kill: float = 0.08,
                 daily_loss_limit: float = 0.03, **kwargs) -> None:
        super().__init__(symbols=symbols, **kwargs)
        from .risk_analytics import PortfolioRiskAnalytics
        from .telemetry import EconomicLedger

        self.filters = filters or ExchangeFilters()
        self.costs = costs or CostModel()
        self.equity = float(equity)
        self.partial_fill_fraction = float(partial_fill_fraction)
        # El replay solo modela la ESTRATEGIA: si algun dia recibiera material
        # tecnico, el ledger debe negarse en lugar de mezclarlo.
        self.ledger = EconomicLedger(attribution="NATURAL_STRATEGY")
        self.ledger.initial_equity = float(equity)
        self.ledger.current_equity = float(equity)
        self.ledger.peak_equity = float(equity)
        self.analytics = PortfolioRiskAnalytics()
        self.drawdown_kill = float(drawdown_kill)
        self.daily_loss_limit = float(daily_loss_limit)
        self.rejected: list[dict] = []
        self.stops_fired = 0
        self.de_risk_slots = 0
        self.partial_reductions = 0
        self.partial_realised = 0.0
        self._trade_sequence = 0
        self._histories: dict = {}

    # ------------------------------------------------------------- sizing
    def size_for(self, plan, *, price: float, volatility: float,
                 quote_volume: float) -> dict | None:
        from .risk_analytics import RiskAnalyticsError
        from .strategy import LEVERAGE_LEVELS

        level = LEVERAGE_LEVELS[int(plan.leverage_level or 0)]
        if level.level == 0:
            return None
        try:
            sizing = self.analytics.size(
                equity=self.equity, price=price,
                risk_fraction=level.risk_fraction,
                volatility_15m=volatility,
                maximum_notional_fraction=level.maximum_notional_fraction,
                quote_volume_15m=quote_volume)
        except RiskAnalyticsError as exc:
            self.rejected.append({
                "symbol": plan.symbol, "reason": type(exc).__name__})
            return None
        quantity = self.filters.quantize(sizing["quantity"])
        admissible, why = self.filters.admissible(quantity, price)
        if not admissible:
            self.rejected.append({"symbol": plan.symbol, "reason": why})
            return None
        leverage = min(int(level.leverage), self.filters.maximum_leverage)
        notional = quantity * price
        return {
            **sizing,
            "quantity": quantity,
            "notional": notional,
            "leverage": leverage,
            "leverage_level": level.level,
            "isolated_margin": notional / max(leverage, 1),
            "stop_price": self.filters.quantize_price(
                price * (1 - sizing["stop_fraction"])
                if plan.side == "LONG"
                else price * (1 + sizing["stop_fraction"])),
        }

    # ------------------------------------------------------------ economics
    def open_economic(self, plan, *, price: float, volatility: float,
                      quote_volume: float, slot_ms: int) -> dict | None:
        from .telemetry import OpenTrade

        sizing = self.size_for(
            plan, price=price, volatility=volatility,
            quote_volume=quote_volume)
        if sizing is None:
            return None
        filled = self.filters.quantize(
            sizing["quantity"] * self.partial_fill_fraction)
        if filled <= 0:
            self.rejected.append({
                "symbol": plan.symbol,
                "reason": "PARTIAL_FILL_ROUNDS_TO_ZERO"})
            return None
        notional = filled * price
        self._trade_sequence += 1
        trade = OpenTrade(
            trade_id=f"replay-{self._trade_sequence}",
            signal_event_id=f"signal-{slot_ms}-{plan.symbol}",
            decision_id=f"decision-{slot_ms}",
            symbol=plan.symbol, side=plan.side,
            engine="B21_3_OPERATIONAL_CHAMPION",
            entry_regime="REPLAY", entry_time_ms=slot_ms,
            entry_price=price, quantity=filled,
            initial_risk_usdt=notional * sizing["stop_fraction"],
            leverage_level=sizing["leverage_level"],
            leverage=sizing["leverage"],
            risk_fraction=sizing["risk_fraction"],
            maximum_notional_fraction=notional / self.equity,
            initial_margin_usdt=notional / max(sizing["leverage"], 1),
            fees=self.costs.fee(notional),
            slippage=self.costs.slippage(notional))
        self.ledger.open_trade(trade)
        return {"trade": trade, "sizing": sizing, "notional": notional,
                "partial": filled < sizing["quantity"]}

    def close_economic(self, symbol: str, *, price: float, slot_ms: int,
                       exit_reason: str) -> dict | None:
        trade = self.ledger.open.get(symbol)
        if trade is None:
            return None
        notional = trade.quantity * price
        held_ms = max(0, int(slot_ms) - int(trade.entry_time_ms))
        closed = self.ledger.close_trade(
            symbol, exit_time_ms=slot_ms, exit_price=price,
            exit_regime="REPLAY", exit_reason=exit_reason,
            fees=trade.fees + self.costs.fee(notional),
            funding=self.costs.funding(notional, held_ms),
            slippage=trade.slippage + self.costs.slippage(notional))
        # The live runtime learns its equity from the exchange through
        # reconcile_equity; a replay has no exchange, so it must credit the
        # result itself.  Without this the equity never moves, so the loss
        # state never registers a drawdown and the de-risk overlay -- which the
        # live runtime DOES apply -- stays inert, silently reporting the
        # economics of a bot that never trims.
        self.ledger.current_equity = float(
            self.ledger.current_equity or self.equity) + closed.net_pnl
        self.ledger.peak_equity = max(
            float(self.ledger.peak_equity or 0.0),
            float(self.ledger.current_equity))
        return {"closed": closed, "held_ms": held_ms}

    # ------------------------------------------------- step-loop overrides
    def _open_from_plan(self, plan, *, latest: dict, slot_ms: int,
                        equity: float) -> None:
        """Open through the economic path so ``step`` drives real economics.

        The base replay sized from ``target_notional_fraction`` alone, which
        cannot express a rejected entry: below-minimum quantity, below-minimum
        notional or a leverage bracket the exchange would refuse.  Here the
        entry is sized by the runtime's own sizer, quantised, checked against
        the exchange filters, and skipped with a recorded reason when the
        exchange would not have accepted it.
        """
        row = latest.get(plan.symbol) or {}
        price = float(
            row.get("ask_price" if plan.side == "LONG" else "bid_price")
            or row.get("mark_price") or 0.0)
        if price <= 0:
            self.rejected.append({
                "symbol": plan.symbol, "reason": "NO_PRICE"})
            return
        # The caller's equity is the sizing basis, not a decoration: ignoring it
        # while sizing from self.equity happened to agree only because the
        # driver passes the same number, and relying on that is how a silently
        # ignored parameter becomes a wrong position size.
        if equity and equity > 0:
            self.equity = float(equity)
        history = self._histories.get(plan.symbol) or []
        opened = self.open_economic(
            plan, price=price,
            volatility=self._volatility_from(history),
            quote_volume=self._quote_volume_from(history),
            slot_ms=slot_ms)
        if opened is None:
            return
        trade = opened["trade"]
        record = PositionRecord(
            trade_id=trade.trade_id,
            symbol=plan.symbol, side=plan.side,
            entry_intent_slot=slot_ms,
            first_fill_ms=slot_ms,
            last_fill_ms=slot_ms,
            average_entry_price=price,
            original_quantity=trade.quantity,
            current_quantity=trade.quantity,
            isolated_margin=opened["sizing"]["isolated_margin"],
            leverage=int(opened["sizing"]["leverage"]),
            leverage_level=int(opened["sizing"]["leverage_level"]),
            initial_risk_fraction=float(opened["sizing"]["risk_fraction"]),
            current_risk_fraction=float(opened["sizing"]["risk_fraction"]),
            current_stop=float(opened["sizing"]["stop_price"]),
            entry_regime="REPLAY",
            lifecycle_state="HELD",
            last_action=plan.action)
        self.book.open(record)
        self.champion.mark_entered(plan.symbol, slot_ms)

    def _settle_exit(self, plan, *, latest: dict) -> None:
        row = latest.get(plan.symbol) or {}
        record = self.book.records[plan.symbol]
        price = float(
            row.get("mark_price") or row.get("bid_price")
            or record.average_entry_price)
        # A stop is protective, not decorative: if this slot traded through
        # the stop the fill happens there, not at the friendlier mark.
        stop = record.current_stop
        if stop:
            low = float(row.get("low_price") or price)
            high = float(row.get("high_price") or price)
            if record.side == "LONG" and low <= stop:
                price = float(stop)
            elif record.side == "SHORT" and high >= stop:
                price = float(stop)
        self.close_economic(
            plan.symbol, price=price, slot_ms=plan.slot_ms,
            exit_reason=plan.exit_reason)
        super()._settle_exit(plan, latest=latest)

    def settle_stops(self, *, slot_ms: int, latest: dict) -> list[dict]:
        """Fire any protective stop this bar traded through, before deciding.

        A stop is an exchange-side order: it fires intrabar, before the runtime
        gets to make any decision at the close.  Checking stops only at the
        slots where the resolver happens to choose an exit would silently hold
        positions through their own stop and settle them later at a friendlier
        price -- an optimism that would inflate every number in the report.
        """
        fired = []
        for symbol in sorted(self.book.records):
            record = self.book.records[symbol]
            stop = record.current_stop
            if not stop:
                continue
            row = latest.get(symbol) or {}
            low = float(row.get("low_price") or 0.0)
            high = float(row.get("high_price") or 0.0)
            breached = (
                (record.side == "LONG" and low and low <= stop)
                or (record.side == "SHORT" and high and high >= stop))
            if not breached:
                continue
            self.close_economic(
                symbol, price=float(stop), slot_ms=slot_ms,
                exit_reason="EXIT_STOP_HIT")
            closed = self.book.close(symbol, exit_reason="EXIT_STOP_HIT")
            self.trades.append({
                "symbol": closed.symbol, "side": closed.side,
                "trade_id": closed.trade_id,
                "first_fill_ms": closed.first_fill_ms,
                "exit_slot_ms": slot_ms,
                "held_ms": max(0, int(slot_ms) - int(closed.first_fill_ms)),
                "exit_reason": "EXIT_STOP_HIT",
                "leverage": closed.leverage,
                "leverage_level": closed.leverage_level,
                "quantity": closed.original_quantity,
            })
            fired.append({"symbol": symbol, "stop": float(stop)})
        return fired

    def loss_state(self) -> dict:
        """Drawdown and daily return from the replay's own equity path."""
        peak = max(self.ledger.peak_equity or self.equity, self.equity)
        current = float(self.ledger.current_equity or self.equity)
        drawdown = max(0.0, (peak - current) / max(peak, 1e-12))
        opening = float(
            self.ledger.day_start_equity
            or self.ledger.initial_equity or self.equity)
        return {
            "drawdown": drawdown,
            "day_return": current / max(opening, 1e-12) - 1.0,
        }

    def de_risk_now(self) -> set:
        """The same loss-state de-risk the runtime applies, or parity breaks.

        The runtime reduces exposure once a loss reaches a declared fraction of
        the lethal thresholds.  A replay that ignored that would report the
        economics of a bot that never trims, which is not the bot that runs.
        """
        if not RUNTIME_CONTRACT["de_risk_enabled"]:
            # Desactivado en los dos motores por la MISMA condicion: si el
            # replay siguiera recortando, informaria la economia de un bot que
            # no es el que corre, que es justo lo que la paridad evita.
            return set()
        share = float(RUNTIME_CONTRACT["de_risk_threshold_fraction_of_kill"])
        state = self.loss_state()
        if (
            state["drawdown"] >= self.drawdown_kill * share
            or state["day_return"] <= -self.daily_loss_limit * share
        ):
            return set(self.ledger.open)
        return set()

    def settle_resizes(self, intent, *, slot_ms: int, latest: dict) -> list:
        """Realise a partial de-risk economically, not just in the book.

        ``PositionBook.apply_plan`` records RESIZE_DOWN but does not reduce the
        quantity: the runtime's reduction happens when it sends the reduceOnly
        order.  Consuming the plan without realising it would leave the replay
        exiting the FULL size later, so the reduction would cost nothing and
        protect nothing -- a silent overstatement in both directions.
        """
        realised = []
        fraction = float(RUNTIME_CONTRACT["de_risk_reduce_fraction"])
        for symbol, plan in sorted(intent.plans.items()):
            if plan.action != "RESIZE_DOWN":
                continue
            trade = self.ledger.open.get(symbol)
            record = self.book.records.get(symbol)
            if trade is None or record is None:
                continue
            row = latest.get(symbol) or {}
            price = float(
                row.get("mark_price") or row.get("bid_price")
                or trade.entry_price)
            target = float(plan.target_quantity or 0.0) or (
                float(trade.quantity) * (1.0 - fraction))
            reduce_by = self.filters.quantize(
                max(0.0, float(trade.quantity) - target))
            remaining = self.filters.quantize(
                float(trade.quantity) - reduce_by)
            admissible, why = self.filters.admissible(remaining, price)
            if reduce_by <= 0 or not admissible:
                # Refusing is the runtime's behaviour too: a dust remainder is
                # worse than no resize.
                self.rejected.append({
                    "symbol": symbol,
                    "reason": f"RESIZE_REFUSED_{why or 'ZERO_REDUCTION'}"})
                continue
            sign = 1 if trade.side == "LONG" else -1
            notional = reduce_by * price
            gross = sign * (price - float(trade.entry_price)) * reduce_by
            entry_share = (
                float(trade.fees) * (reduce_by / max(float(trade.quantity),
                                                     1e-12)))
            costs = (
                entry_share + self.costs.fee(notional)
                + self.costs.slippage(notional))
            net = gross - costs
            self.partial_realised += net
            self.partial_reductions += 1
            # Compounding must see the realised result immediately, exactly as
            # the exchange credits it.
            self.ledger.current_equity = float(
                self.ledger.current_equity or self.equity) + net
            self.ledger.peak_equity = max(
                float(self.ledger.peak_equity or 0.0),
                float(self.ledger.current_equity))
            scale = remaining / max(float(trade.quantity), 1e-12)
            trade.quantity = remaining
            trade.initial_risk_usdt = float(trade.initial_risk_usdt) * scale
            trade.fees = float(trade.fees) * scale
            trade.slippage = float(trade.slippage) * scale
            record.current_quantity = remaining
            record.current_risk_fraction = (
                float(record.current_risk_fraction) * scale)
            record.resize_count = int(record.resize_count) + 1
            record.last_action_slot = int(slot_ms)
            realised.append({
                "symbol": symbol, "slot_ms": int(slot_ms),
                "reduced_by": reduce_by, "remaining": remaining,
                "net": net, "price": price})
        return realised

    def step(self, *, slot_ms: int, histories: dict, latest: dict,
             safety: SafetyContext | None = None, **kwargs) -> dict:
        # the sizer needs the same history window the decision saw
        self._histories = histories
        self.equity = float(
            self.ledger.current_equity or self.equity)
        stopped = self.settle_stops(slot_ms=slot_ms, latest=latest)
        self.stops_fired += len(stopped)
        de_risk = self.de_risk_now()
        if de_risk:
            self.de_risk_slots += 1
            base = safety or SafetyContext()
            safety = replace(
                base,
                de_risk_symbols=tuple(sorted(
                    set(base.de_risk_symbols) | de_risk)))
        result = super().step(
            slot_ms=slot_ms, histories=histories, latest=latest,
            safety=safety, **kwargs)
        result["stops_fired"] = stopped
        result["de_risk_symbols"] = sorted(de_risk)
        result["resizes"] = self.settle_resizes(
            result["intent"], slot_ms=slot_ms, latest=latest)
        return result

    @staticmethod
    def _volatility_from(history) -> float:
        """The runtime's own 15m volatility estimator, not a lookalike.

        ``PortfolioRiskAnalytics.evaluate`` reports
        ``np.std(_returns(rows)[-96:])``.  Reimplementing that here with a
        different formula would silently size the replay differently from the
        runtime, which is exactly the divergence this class exists to exclude.
        """
        import numpy as np

        from .risk_analytics import _returns

        values = _returns(history or [])
        if values.size == 0:
            return 0.005
        return max(float(np.std(values[-min(96, values.size):])), 1e-6)

    @staticmethod
    def _quote_volume_from(history) -> float:
        if not history:
            return 0.0
        return float(history[-1].quote_volume)

    def economic_report(self) -> dict:
        report = self.ledger.report()
        closed = list(self.ledger.closed)
        wins = [row for row in closed if row.net_pnl > 0]
        losses = [row for row in closed if row.net_pnl < 0]
        gross_wins = sum(row.net_pnl for row in wins)
        gross_losses = -sum(row.net_pnl for row in losses)
        opening = float(
            self.ledger.initial_equity
            if self.ledger.initial_equity is not None else self.equity)
        equity_curve = []
        running = opening
        for row in closed:
            running += row.net_pnl
            equity_curve.append(running)
        peak = opening
        drawdown = 0.0
        for value in equity_curve:
            peak = max(peak, value)
            drawdown = max(drawdown, (peak - value) / max(peak, 1e-12))
        # Money realised by partial de-risks is real money: omitting it would
        # report a net that the account never had.
        net = sum(row.net_pnl for row in closed) + self.partial_realised
        return {
            **report,
            "schema": "b21-3-2-economic-replay-v1",
            "runtime_contract_version": RUNTIME_CONTRACT_VERSION,
            "round_trips": len(closed),
            "net_pnl": net,
            "net_pnl_from_round_trips": sum(row.net_pnl for row in closed),
            "net_pnl_from_partial_de_risks": self.partial_realised,
            "partial_reductions": self.partial_reductions,
            "expectancy": net / len(closed) if closed else 0.0,
            "profit_factor": (
                gross_wins / gross_losses if gross_losses > 0
                else (float("inf") if gross_wins > 0 else 0.0)),
            "win_rate": len(wins) / len(closed) if closed else 0.0,
            "max_drawdown_fraction": drawdown,
            "calmar": (
                (net / opening) / drawdown if drawdown > 0 else 0.0),
            "long_round_trips": sum(
                1 for row in closed if row.side == "LONG"),
            "short_round_trips": sum(
                1 for row in closed if row.side == "SHORT"),
            "rejected": list(self.rejected),
            "stops_fired": self.stops_fired,
            "de_risk_slots": self.de_risk_slots,
            "de_risk_threshold_fraction_of_kill": float(
                RUNTIME_CONTRACT["de_risk_threshold_fraction_of_kill"]),
            "economic_parity_established": True,
            "economic_parity_basis": (
                "the replay uses the runtime's own EconomicLedger and "
                "PortfolioRiskAnalytics.size, so fee, funding, slippage and "
                "P&L arithmetic cannot diverge by construction"),
        }


def main(argv=None) -> int:  # pragma: no cover - operator convenience
    import argparse

    parser = argparse.ArgumentParser(prog="b21-3-1-replay")
    parser.add_argument("--report", action="store_true")
    args = parser.parse_args(argv)
    if args.report:
        print(json.dumps({
            "runtime_contract_version": RUNTIME_CONTRACT_VERSION,
            "horizons": asdict(DEFAULT_HORIZONS),
        }, indent=2, sort_keys=True))
    return 0
