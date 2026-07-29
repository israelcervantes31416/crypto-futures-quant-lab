"""Economic telemetry, daily reports, challengers and drift for B21.3."""
from __future__ import annotations

import statistics
from collections import deque
from dataclasses import asdict, dataclass, field


@dataclass
class OpenTrade:
    trade_id: str
    signal_event_id: str
    decision_id: str
    symbol: str
    side: str
    engine: str
    entry_regime: str
    entry_time_ms: int
    entry_price: float
    quantity: float
    initial_risk_usdt: float
    leverage_level: int = 1
    leverage: int = 2
    risk_fraction: float = 0.0035
    maximum_notional_fraction: float = 0.125
    initial_margin_usdt: float = 0.0
    fees: float = 0.0
    funding: float = 0.0
    slippage: float = 0.0
    mae: float = 0.0
    mfe: float = 0.0
    time_to_mae_ms: int = 0
    time_to_mfe_ms: int = 0
    adds: int = 0
    stop_client_id: str | None = None
    take_profit_client_id: str | None = None
    #: P&L ya realizado por reducciones parciales de esta misma posición.
    #: Sin este campo el tramo reducido no aparece en ningún sitio hasta el
    #: cierre final, que es como B21.3.2 perdió media posición de vista.
    realized_partial_pnl: float = 0.0
    #: Comisiones YA incluidas en un resultado realizado (parciales). El cierre
    #: final las resta del total del exchange para no cobrarlas dos veces: sin
    #: esto, la comisión del resize entraba otra vez en el cierre y rompía la
    #: identidad parcial + final = total.
    fees_booked: float = 0.0

    def mark(self, price: float, now_ms: int) -> None:
        sign = 1 if self.side == "LONG" else -1
        pnl = sign * (float(price) - self.entry_price) * self.quantity
        if pnl < self.mae:
            self.mae = pnl
            self.time_to_mae_ms = int(now_ms) - self.entry_time_ms
        if pnl > self.mfe:
            self.mfe = pnl
            self.time_to_mfe_ms = int(now_ms) - self.entry_time_ms


@dataclass(frozen=True)
class ClosedTrade:
    trade_id: str
    signal_event_id: str
    decision_id: str
    symbol: str
    side: str
    engine: str
    entry_regime: str
    exit_regime: str
    entry_time_ms: int
    exit_time_ms: int
    duration_ms: int
    entry_price: float
    exit_price: float
    quantity: float
    gross_pnl: float
    fees: float
    funding: float
    slippage: float
    net_pnl: float
    r_multiple: float
    mae: float
    mfe: float
    time_to_mae_ms: int
    time_to_mfe_ms: int
    capture_ratio: float | None
    exit_reason: str
    opportunity_cost: float
    possible_runner_lost: bool
    demo_anomaly: str | None
    leverage_level: int = 1
    leverage: int = 2
    risk_fraction: float = 0.0035
    maximum_notional_fraction: float = 0.125
    initial_margin_usdt: float = 0.0


class EconomicLedger:
    """Ledger económico con una atribución **fija y vinculante**.

    B21.3.2 metía el probe técnico en este mismo ledger y confiaba en un campo
    ``strategy_pnl_credit=false`` para que no contara. Ese campo era
    documentación, no un mecanismo: el probe acabó siendo un trade cerrado
    estratégico con cero órdenes naturales, y su pérdida contaba como pérdida
    estratégica, capaz de bajar el techo de apalancamiento de una estrategia que
    no había operado.

    Ahora la atribución se fija al construir el ledger y se comprueba en cada
    apertura. Un ledger de estrategia **rechaza** material técnico en lugar de
    aceptarlo y confiar en que alguien mire una bandera después.
    """

    def __init__(self, attribution: str | None = None) -> None:
        from .accounting import STRATEGY_ATTRIBUTION

        self.attribution = str(attribution or STRATEGY_ATTRIBUTION)
        self.open: dict[str, OpenTrade] = {}
        self.closed: list[ClosedTrade] = []
        self.order_count = 0
        self.fill_count = 0
        self.rejections = 0
        self.abstentions = 0
        self.decisions = 0
        self.initial_equity: float | None = None
        self.current_equity: float | None = None
        self.peak_equity: float | None = None
        self.day_start_equity: float | None = None
        self.last_exchange_reconciliation: dict | None = None

    def assert_attribution(self, trade: OpenTrade) -> str:
        """Niega la entrada a material de otra atribución. No la ignora."""
        from .accounting import AccountingError, classify_attribution

        actual = classify_attribution(
            engine=trade.engine, regime=trade.entry_regime,
            trade_id=trade.trade_id, decision_id=trade.decision_id)
        if actual != self.attribution:
            raise AccountingError(
                f"ledger con atribucion {self.attribution} rechaza "
                f"{trade.trade_id!r}, que es {actual}")
        return actual

    def open_trade(self, trade: OpenTrade) -> None:
        self.assert_attribution(trade)
        if trade.symbol in self.open:
            raise ValueError("one net position per symbol")
        self.open[trade.symbol] = trade

    def mark(self, symbol: str, price: float, now_ms: int) -> None:
        trade = self.open.get(symbol)
        if trade:
            trade.mark(price, now_ms)

    def close_trade(self, symbol: str, *, exit_time_ms: int,
                    exit_price: float, exit_regime: str,
                    exit_reason: str, fees: float = 0.0,
                    funding: float = 0.0, slippage: float = 0.0,
                    demo_anomaly: str | None = None) -> ClosedTrade:
        trade = self.open.pop(symbol)
        trade.mark(exit_price, exit_time_ms)
        sign = 1 if trade.side == "LONG" else -1
        gross = sign * (float(exit_price) - trade.entry_price) * trade.quantity
        total_fees = trade.fees + float(fees)
        total_funding = trade.funding + float(funding)
        total_slippage = trade.slippage + float(slippage)
        # Slippage is an execution attribution; gross PnL already contains
        # actual fill prices, so subtracting it again would double count it.
        net = gross - total_fees - total_funding
        r_multiple = net / max(trade.initial_risk_usdt, 1e-12)
        capture = (
            gross / trade.mfe if trade.mfe > 0 else None)
        opportunity = max(0.0, trade.mfe - gross)
        result = ClosedTrade(
            trade_id=trade.trade_id,
            signal_event_id=trade.signal_event_id,
            decision_id=trade.decision_id,
            symbol=symbol, side=trade.side, engine=trade.engine,
            entry_regime=trade.entry_regime, exit_regime=exit_regime,
            entry_time_ms=trade.entry_time_ms,
            exit_time_ms=int(exit_time_ms),
            duration_ms=int(exit_time_ms) - trade.entry_time_ms,
            entry_price=trade.entry_price, exit_price=float(exit_price),
            quantity=trade.quantity, gross_pnl=gross,
            fees=total_fees, funding=total_funding,
            slippage=total_slippage, net_pnl=net,
            r_multiple=r_multiple, mae=trade.mae, mfe=trade.mfe,
            time_to_mae_ms=trade.time_to_mae_ms,
            time_to_mfe_ms=trade.time_to_mfe_ms,
            capture_ratio=capture, exit_reason=exit_reason,
            opportunity_cost=opportunity,
            possible_runner_lost=opportunity > abs(gross) * 0.5,
            demo_anomaly=demo_anomaly,
            leverage_level=trade.leverage_level,
            leverage=trade.leverage,
            risk_fraction=trade.risk_fraction,
            maximum_notional_fraction=
                trade.maximum_notional_fraction,
            initial_margin_usdt=trade.initial_margin_usdt)
        self.closed.append(result)
        return result

    def reconcile_equity(self, equity: float, *,
                         day_boundary=False,
                         exchange_payload: dict | None = None) -> dict:
        value = float(equity)
        if value <= 0:
            raise ValueError("equity must be positive")
        if self.initial_equity is None:
            self.initial_equity = value
        if self.day_start_equity is None or day_boundary:
            self.day_start_equity = value
        self.current_equity = value
        self.peak_equity = max(self.peak_equity or value, value)
        self.last_exchange_reconciliation = dict(exchange_payload or {})
        return {
            "equity": value,
            "initial_return": value / self.initial_equity - 1,
            "daily_return": value / self.day_start_equity - 1,
            "drawdown": value / self.peak_equity - 1,
            "exchange_reconciled": exchange_payload is not None,
        }

    def snapshot(self) -> dict:
        return {
            "open": {
                symbol: asdict(trade)
                for symbol, trade in sorted(self.open.items())
            },
            "closed": [asdict(trade) for trade in self.closed],
            "order_count": self.order_count,
            "fill_count": self.fill_count,
            "rejections": self.rejections,
            "abstentions": self.abstentions,
            "decisions": self.decisions,
            "initial_equity": self.initial_equity,
            "current_equity": self.current_equity,
            "peak_equity": self.peak_equity,
            "day_start_equity": self.day_start_equity,
            "last_exchange_reconciliation":
                self.last_exchange_reconciliation,
        }

    def restore(self, value: dict) -> None:
        self.open = {
            symbol: OpenTrade(**payload)
            for symbol, payload in (value.get("open") or {}).items()
        }
        self.closed = [
            ClosedTrade(**payload)
            for payload in (value.get("closed") or [])
        ]
        for name in (
            "order_count", "fill_count", "rejections",
            "abstentions", "decisions",
        ):
            setattr(self, name, int(value.get(name, 0)))
        for name in (
            "initial_equity", "current_equity", "peak_equity",
            "day_start_equity",
        ):
            raw = value.get(name)
            setattr(self, name, None if raw is None else float(raw))
        reconciliation = value.get("last_exchange_reconciliation")
        self.last_exchange_reconciliation = (
            dict(reconciliation) if reconciliation is not None else None)

    def report(self) -> dict:
        trades = self.closed
        wins = [row for row in trades if row.net_pnl > 0]
        losses = [row for row in trades if row.net_pnl < 0]
        gross_profit = sum(row.net_pnl for row in wins)
        gross_loss = -sum(row.net_pnl for row in losses)
        pf = (
            gross_profit / gross_loss
            if gross_loss > 0 else None)
        net_values = [row.net_pnl for row in trades]
        return {
            "classification": (
                "INSUFFICIENT_DEMO_SAMPLE"
                if len(trades) < 30 else "DESCRIPTIVE_DEMO_ONLY"),
            "closed_trades": len(trades),
            "open_trades": len(self.open),
            "win_rate": len(wins) / len(trades) if trades else None,
            "expectancy": (
                statistics.fmean(net_values) if net_values else None),
            "profit_factor": pf,
            "profit_factor_unbounded": (
                gross_profit > 0 and gross_loss == 0),
            "gross_pnl": sum(row.gross_pnl for row in trades),
            "fees": sum(row.fees for row in trades),
            "funding": sum(row.funding for row in trades),
            "slippage": sum(row.slippage for row in trades),
            "net_pnl": sum(row.net_pnl for row in trades),
            "mae_mean": (
                statistics.fmean(row.mae for row in trades)
                if trades else None),
            "mfe_mean": (
                statistics.fmean(row.mfe for row in trades)
                if trades else None),
            "decisions": self.decisions,
            "abstentions": self.abstentions,
            "orders": self.order_count,
            "fills": self.fill_count,
            "rejections": self.rejections,
            "leverage_levels_used": sorted({
                row.leverage_level for row in trades}),
            "leverages_used": sorted({
                row.leverage for row in trades}),
            "risk_fractions_used": sorted({
                row.risk_fraction for row in trades}),
            "maximum_leverage_used": (
                max((row.leverage for row in trades), default=None)),
            "initial_margin_usdt": sum(
                row.initial_margin_usdt for row in trades),
            "profitable_strategy_demonstrated": False,
        }


class ChallengerSuite:
    IDS = (
        "OPPORTUNITY_QUALITY_INDEX",
        "TRADE_PATH_PREDICTOR",
        "REGIME_TRANSITION_DETECTOR",
        "EXECUTION_REALITY_MODEL",
    )

    def __init__(self, *, maximum_observations=5_000) -> None:
        self.observations: deque[dict] = deque(
            maxlen=int(maximum_observations))

    def observe(self, cycle: dict) -> dict:
        edge = float(cycle.get("net_edge", 0))
        liquidity = max(0.0, min(1.0, float(cycle.get("liquidity", 0))))
        stability = max(0.0, min(1.0, float(cycle.get("stability", 0))))
        uncertainty = max(
            0.0, min(1.0, float(cycle.get("uncertainty", 1))))
        opportunity_quality = (
            max(-1.0, min(1.0, edge * 100))
            * liquidity * stability * (1 - uncertainty))
        row = {
            "shadow_only": True,
            "automatic_promotion": False,
            "opportunity_quality_index": opportunity_quality,
            "trade_path": {
                "expected_mae": float(cycle.get("expected_mae", 0)),
                "expected_mfe": float(cycle.get("expected_mfe", 0)),
                "stop_before_target_probability": float(
                    cycle.get("stop_before_target_probability", 0.5)),
                "runner_probability": float(
                    cycle.get("runner_probability", 0.0)),
            },
            "regime_transition": str(
                cycle.get("regime_transition", "UNKNOWN")),
            "execution_reality": {
                "fill_probability": float(
                    cycle.get("fill_probability", 0)),
                "expected_slippage_bps": float(
                    cycle.get("expected_slippage_bps", 0)),
                "latency_ms": float(cycle.get("latency_ms", 0)),
            },
        }
        self.observations.append(row)
        return row


class DriftDetector:
    def __init__(self, *, window=50, threshold=3.0,
                 maximum_history=2_000) -> None:
        self.window = int(window)
        self.threshold = float(threshold)
        self.maximum_history = int(maximum_history)
        self.history: dict[str, deque[float]] = {}

    def update(self, metrics: dict[str, float]) -> dict:
        flags = {}
        for key, raw in metrics.items():
            value = float(raw)
            series = self.history.setdefault(
                key, deque(maxlen=self.maximum_history))
            reference = list(series)[-self.window:]
            drift = False
            zscore = 0.0
            if len(reference) >= 10:
                mean = statistics.fmean(reference)
                std = statistics.pstdev(reference)
                if std > 1e-12:
                    zscore = (value - mean) / std
                    drift = abs(zscore) >= self.threshold
            series.append(value)
            flags[key] = {"drift": drift, "zscore": zscore}
        return {
            "flags": flags,
            "any_drift": any(row["drift"] for row in flags.values()),
            "live_retuning": False,
            "automatic_promotion": False,
        }
