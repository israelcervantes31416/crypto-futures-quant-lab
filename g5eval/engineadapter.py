"""Integración G5→G4: el motor cerrado de G4 es la única autoridad contable.

El corredor construye un plan PEREZOSO de `MechanicalStep`: cada paso se
genera leyendo el estado autoritativo del Ledger del motor (equity reconciliada
inmediatamente anterior a la decisión, D-31) sin reimplementar reloj, riesgo,
fills, fees, funding, posiciones ni conciliación. `g4sim` no se modifica.

Frontera vigente: el motor solo acepta intents `synthetic_fixture` con
clasificación `MECHANICAL_FIXTURE_ONLY`. Este corredor exige por código
`data_provenance == "synthetic_fixture"`: la vía de datos reales G3 permanece
bloqueada (preflight BLOCKED) y requerirá un acto humano futuro más la
extensión explícita de la frontera del motor (ver G5_LIMITATIONS).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from g4sim.costs import FeeSnapshot, ShortfallScenario
from g4sim.engine import BacktestEngine, MechanicalStep
from g4sim.funding import FundingSettlement, funding_cashflow
from g4sim.margin import MaintenanceTier, maintenance_requirement
from g4sim.positions import unrealized_pnl
from g4sim.risk import RiskEngine, RiskInputs
from g4sim.sizing import signed_for_side, target_quantity
from g4sim.types import InstrumentSpec, SyntheticIntent, logical_hash

from . import protocol
from .band import CostCalibrationSet
from .dataio import Bar, FundingRow
from .errors import GateBlockedG5, ProtocolViolation
from .metrics import EquityPoint
from .scenarios import ScenarioCosts, scenario_shortfall_rate
from .strategy import OrderPlanItem, SymbolDecision, compute_symbol_decision, plan_rebalance, portfolio_weights


@dataclass(frozen=True)
class SymbolMarket:
    symbol: str
    bars_4h: tuple[Bar, ...]
    daily_bars: tuple[Bar, ...]
    funding: tuple[FundingRow, ...]
    spec: InstrumentSpec
    tier: MaintenanceTier
    spec_known_pit: bool
    fee_provenance_ok: bool
    funding_provenance_ok: bool


@dataclass
class EvaluationRunResult:
    trial_id: str
    variant: str
    scenario: str
    state: str
    equity_series: tuple[EquityPoint, ...]
    fills: tuple[str, ...]
    decisions: list[dict] = field(default_factory=list)
    suppressed: list[dict] = field(default_factory=list)
    turnover_notional: Decimal = Decimal(0)
    exposure_samples: list[Decimal] = field(default_factory=list)
    event_log_hash: str = ""
    ledger_hash: str = ""
    logical_hash: str = ""
    final_wallet: Decimal = Decimal(0)
    event_record_hashes: tuple[str, ...] = ()
    ledger_entries: tuple = ()
    final_positions: dict | None = None


class EvaluationRunner:
    """Corre una variante (primary/no_band/…) bajo un escenario de costos."""

    def __init__(self, *, trial_id: str, markets: dict[str, SymbolMarket],
                 calibrations: CostCalibrationSet, scenario: ScenarioCosts,
                 development_start_ms: int, development_end_ms: int,
                 decision_start_index: int, decision_end_index: int,
                 variant: str = "primary", data_provenance: str,
                 initial_wallet: Decimal = Decimal("10000")) -> None:
        if data_provenance != "synthetic_fixture":
            raise GateBlockedG5(
                "la frontera del motor G4 solo acepta fixtures sintéticos; la "
                "evaluación con datos reales G3 está bloqueada (preflight) y "
                "exige un acto humano futuro")
        self.trial_id = trial_id
        self.markets = markets
        self.calibrations = calibrations
        self.scenario = scenario
        self.dev_start = development_start_ms
        self.dev_end = development_end_ms
        self.start_index = decision_start_index
        self.end_index = decision_end_index
        self.variant = variant
        self.initial_wallet = initial_wallet
        self.symbols = tuple(sorted(markets))
        first = self.markets[self.symbols[0]].bars_4h
        for symbol in self.symbols:
            bars = self.markets[symbol].bars_4h
            if len(bars) != len(first) or any(
                    a.event_time != b.event_time for a, b in zip(bars, first)):
                raise ProtocolViolation("symbol bar grids are not aligned")

    # -- estado autoritativo -------------------------------------------------

    def _marks(self, index: int) -> dict[str, Decimal]:
        return {symbol: self.markets[symbol].bars_4h[index].close
                for symbol in self.symbols}

    def _equity(self, engine: BacktestEngine, marks: dict[str, Decimal]) -> Decimal:
        equity = engine.ledger.wallet_balance
        for symbol in self.symbols:
            position = engine.ledger.positions[symbol]
            if position.signed_qty != 0:
                equity += unrealized_pnl(position, marks[symbol])
        return equity

    def _gross_notional(self, engine: BacktestEngine, marks: dict[str, Decimal],
                        exclude: str | None = None) -> Decimal:
        total = Decimal(0)
        for symbol in self.symbols:
            if symbol == exclude:
                continue
            position = engine.ledger.positions[symbol]
            if position.signed_qty != 0:
                total += abs(position.signed_qty) * marks[symbol] * position.multiplier
        return total

    # -- decisiones ------------------------------------------------------------

    def _decide(self, index: int, decision_time: int) -> dict[str, SymbolDecision]:
        from .eligibility import evaluate_eligibility
        decisions: dict[str, SymbolDecision] = {}
        for symbol in self.symbols:
            market = self.markets[symbol]
            closes = tuple(bar.close for bar in market.bars_4h[:index + 1])
            result = evaluate_eligibility(
                symbol=symbol, bars_4h=market.bars_4h[:index + 1],
                daily_bars=market.daily_bars, decision_index=index,
                decision_time_ms=decision_time,
                spec_known_pit=market.spec_known_pit,
                fee_provenance_ok=market.fee_provenance_ok,
                funding_provenance_ok=market.funding_provenance_ok)
            band = None
            if result.eligible:
                fee = self.calibrations.require_fee(symbol, decision_time)
                shortfall = self.calibrations.require_shortfall(
                    symbol, decision_time, self.dev_start, self.dev_end)
                from .band import band_value
                band = band_value(fee, shortfall)
            if self.variant not in {"primary", "no_band"}:
                raise ProtocolViolation(
                    f"runner variant not supported: {self.variant}")
            decisions[symbol] = compute_symbol_decision(
                symbol=symbol, closes=closes, decision_index=index,
                decision_time=decision_time, interval="4h", band=band,
                eligible=result.eligible, reasons=result.reasons,
                variant=self.variant)
        return decisions

    def _fee_snapshot(self, symbol: str, decision_time: int) -> FeeSnapshot:
        fee = self.calibrations.require_fee(symbol, decision_time)
        return FeeSnapshot(
            taker_rate=fee.taker_rate, venue="synthetic", product="perp",
            valid_from=0, available_time=0,
            source_hash=fee.provenance.sha256, provenance=fee.provenance.source_url,
            fallback=None if fee.point_in_time else protocol.FEE_FALLBACK_LABEL)

    def _shortfall_scenario(self, symbol: str, decision_time: int) -> ShortfallScenario:
        calibration = self.calibrations.require_shortfall(
            symbol, decision_time, self.dev_start, self.dev_end)
        rate = scenario_shortfall_rate(
            {"p50": calibration.p50, "p90": calibration.p90,
             "worst": calibration.worst}, self.scenario)
        return ShortfallScenario(name=self.scenario.name, one_way_rate=rate,
                                 source="synthetic_fixture:g5-parity")

    def _funding_for(self, symbol: str, at_time: int) -> tuple[FundingSettlement, ...]:
        rows = [row for row in self.markets[symbol].funding
                if row.funding_time == at_time]
        settlements = []
        for row in rows:
            mark = row.mark_price
            if mark is None:
                index = self._bar_index_containing(symbol, row.funding_time)
                mark = self.markets[symbol].bars_4h[index].close
            rate = self.scenario.funding_policy.effective_rate(
                signed_qty=self._current_qty_hint.get(symbol, Decimal(0)),
                rate=row.funding_rate)
            settlements.append(FundingSettlement(
                settlement_id=row.record_id, symbol=symbol,
                funding_time=row.funding_time, available_time=row.available_time,
                rate=rate, mark=mark, source_hash=logical_hash(row.record_id)))
        return tuple(settlements)

    def _bar_index_containing(self, symbol: str, ts: int) -> int:
        bars = self.markets[symbol].bars_4h
        for i, bar in enumerate(bars):
            if bar.interval_start <= ts < bar.interval_end or bar.event_time == ts:
                return i
        raise ProtocolViolation("timestamp outside bar coverage")

    # -- ejecución --------------------------------------------------------------

    def run(self) -> EvaluationRunResult:
        engine = BacktestEngine(trial_id=self.trial_id,
                                start_time=self.markets[self.symbols[0]]
                                .bars_4h[self.start_index].interval_start,
                                initial_wallet=self.initial_wallet)
        result = EvaluationRunResult(
            trial_id=self.trial_id, variant=self.variant,
            scenario=self.scenario.name, state="", equity_series=(), fills=())
        equity_series: list[EquityPoint] = []
        self._current_qty_hint: dict[str, Decimal] = {s: Decimal(0) for s in self.symbols}
        risk_mirror = RiskEngine()
        peak_equity = self.initial_wallet
        last_step: dict | None = None

        def _snapshot_equity(symbol: str, mark: Decimal, timestamp: int) -> Decimal:
            return engine.ledger.snapshot(
                symbol=symbol, timestamp=timestamp, mark=mark,
                maintenance_requirement=Decimal(0),
                specs_version=self.markets[symbol].spec.source_hash,
                tier_id=self.markets[symbol].tier.tier_id).equity

        def steps():
            nonlocal peak_equity, last_step
            for index in range(self.start_index, self.end_index + 1):
                bar0 = self.markets[self.symbols[0]].bars_4h[index]
                marks = self._marks(index)
                equity_series.append(EquityPoint(
                    event_time=bar0.event_time,
                    equity=self._equity(engine, marks)))
                gross = self._gross_notional(engine, marks)
                eq_now = equity_series[-1].equity
                if eq_now > 0:
                    result.exposure_samples.append(gross / eq_now)
                if index + 1 > self.end_index and index + 1 >= len(
                        self.markets[self.symbols[0]].bars_4h):
                    break
                if index + 1 >= len(self.markets[self.symbols[0]].bars_4h):
                    break
                decision_base = bar0.available_time
                decisions = self._decide(index, decision_base)
                weights = portfolio_weights(decisions)
                executable = {symbol: self.markets[symbol].bars_4h[index + 1].open
                              for symbol in self.symbols}
                equity = self._equity(engine, marks)
                if equity <= 0:
                    result.state = "FAILED_CLOSED"
                    return
                current = {symbol: engine.ledger.positions[symbol].signed_qty
                           for symbol in self.symbols}
                self._current_qty_hint = dict(current)
                plan = plan_rebalance(
                    weights=weights, equity=equity, current_qty=current,
                    executable_prices=executable,
                    specs={s: self.markets[s].spec for s in self.symbols})
                result.decisions.append({
                    "index": index, "decision_time": decision_base,
                    "states": {s: decisions[s].state for s in self.symbols},
                    "weights": {s: str(weights[s]) for s in self.symbols},
                })
                executed = 0
                for item in plan:
                    if item.kind in {"SUPPRESSED_D32", "RESIDUAL_BELOW_MINIMUM"}:
                        result.suppressed.append({
                            "decision_time": decision_base, "symbol": item.symbol,
                            "kind": item.kind, "detail": item.detail})
                        continue
                    # peak equity como lo rastrea el motor: snapshot post-fill del
                    # paso anterior (ya consumido) y pre-snapshot de este paso.
                    if last_step is not None:
                        post_eq = _snapshot_equity(last_step["symbol"],
                                                   last_step["mark"],
                                                   last_step["time"])
                        peak_equity = max(peak_equity, post_eq)
                        last_step = None
                    decision_time = decision_base + executed * protocol.SYMBOL_STAGGER_MS
                    market = self.markets[item.symbol]
                    reference = executable[item.symbol]
                    settlements = self._funding_for(item.symbol, decision_time)
                    position_now = engine.ledger.positions[item.symbol]
                    pre_eq = _snapshot_equity(item.symbol, reference, decision_time)
                    for settlement in settlements:
                        pre_eq += funding_cashflow(position_now, settlement)
                    peak_local = max(peak_equity, pre_eq)
                    qty = target_quantity(item.order_notional, reference, market.spec)
                    requested = signed_for_side(qty, item.side)
                    fee_snapshot = self._fee_snapshot(item.symbol, decision_base)
                    estimated_fees = item.order_notional * fee_snapshot.taker_rate
                    other_gross = self._gross_notional(engine, executable,
                                                       exclude=item.symbol)
                    if requested == 0:
                        result.suppressed.append({
                            "decision_time": decision_base, "symbol": item.symbol,
                            "kind": "RESIDUAL_BELOW_MINIMUM",
                            "detail": "qty nula al precio ejecutable"})
                        continue
                    # Espejo exacto del RiskEngine G4 (misma clase y fórmulas):
                    # el perfil D-32 solo recorta o veta; nunca amplifica.
                    mirror = risk_mirror.evaluate(RiskInputs(
                        requested_qty=requested,
                        current_symbol_qty=position_now.signed_qty,
                        other_gross_notional=other_gross, mark=reference,
                        reconciled_equity=pre_eq, peak_equity=peak_local,
                        estimated_fees=estimated_fees,
                        adverse_known_funding=Decimal(0), spec=market.spec,
                        tier=market.tier, decision_time=decision_time))
                    if not mirror.approved or mirror.allowed_qty == 0:
                        result.suppressed.append({
                            "decision_time": decision_base, "symbol": item.symbol,
                            "kind": "RISK_PRECHECK_VETO",
                            "detail": "; ".join(mirror.reasons)})
                        continue
                    allowed_abs = abs(mirror.allowed_qty)
                    final_notional = (allowed_abs * reference
                                      * market.spec.contract_multiplier)
                    if (allowed_abs < market.spec.min_qty
                            or final_notional < market.spec.min_notional):
                        result.suppressed.append({
                            "decision_time": decision_base, "symbol": item.symbol,
                            "kind": "RESIDUAL_BELOW_MINIMUM",
                            "detail": "recorte de riesgo bajo minimos contractuales"})
                        continue
                    if allowed_abs < abs(requested):
                        result.suppressed.append({
                            "decision_time": decision_base, "symbol": item.symbol,
                            "kind": "RISK_CAP_REDUCTION",
                            "detail": f"qty {requested} recortada a "
                                      f"{mirror.allowed_qty} por caps D-32"})
                    intent = SyntheticIntent(
                        intent_id=logical_hash({
                            "trial": self.trial_id, "variant": self.variant,
                            "scenario": self.scenario.name, "symbol": item.symbol,
                            "time": decision_time, "kind": item.kind}),
                        trial_id=self.trial_id, symbol=item.symbol,
                        side=item.side, target_notional=final_notional,
                        decision_time=decision_time,
                        available_time=decision_base,
                        reduce_only=item.reduce_only,
                        fixture_id=f"g5-{self.variant}-{self.scenario.name}",
                        source="synthetic_fixture")
                    result.turnover_notional += final_notional
                    executed += 1
                    peak_equity = peak_local
                    last_step = {"symbol": item.symbol, "mark": reference,
                                 "time": decision_time + protocol.ORDER_LATENCY_MS}
                    yield MechanicalStep(
                        intent=intent,
                        reference_price=reference,
                        mark_after_fill=reference,
                        spec=market.spec, tier=market.tier,
                        fee=fee_snapshot,
                        shortfall=self._shortfall_scenario(item.symbol, decision_base),
                        latency_ms=protocol.ORDER_LATENCY_MS,
                        other_gross_notional=other_gross,
                        estimated_fees=estimated_fees,
                        funding_settlements=settlements,
                    )

        plan_iter = _LazyPlan(steps)
        mechanical = engine.run(plan_iter)   # type: ignore[arg-type]
        final_marks = self._marks(min(self.end_index + 1,
                                      len(self.markets[self.symbols[0]].bars_4h) - 1))
        final_bar = self.markets[self.symbols[0]].bars_4h[
            min(self.end_index + 1, len(self.markets[self.symbols[0]].bars_4h) - 1)]
        if not equity_series or equity_series[-1].event_time < final_bar.event_time:
            equity_series.append(EquityPoint(
                event_time=final_bar.event_time,
                equity=self._equity(engine, final_marks)))
        result.state = mechanical.state
        result.equity_series = tuple(equity_series)
        result.fills = mechanical.fills
        result.event_log_hash = mechanical.event_log_hash
        result.ledger_hash = mechanical.ledger_hash
        result.logical_hash = mechanical.logical_hash
        result.final_wallet = mechanical.final_wallet
        result.event_record_hashes = tuple(
            event.record_hash for event in engine.events.events)
        result.ledger_entries = engine.ledger.entries
        result.final_positions = dict(engine.ledger.positions)
        return result


class _LazyPlan:
    """Iterable perezoso aceptado por BacktestEngine.run (plan en lazo cerrado)."""

    def __init__(self, factory) -> None:
        self._factory = factory

    def __iter__(self):
        return iter(self._factory())

    def __bool__(self) -> bool:
        return True
