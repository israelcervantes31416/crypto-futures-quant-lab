"""B22 — motor de backtest secuencial, con la misma forma que decide el runtime.

Por qué secuencial y no vectorizado de una pieza. Una cartera es
trayectoria-dependiente: cuántas posiciones caben, cuánto riesgo queda, qué beta
agregada hay y si el stop ya salt , todo depende de lo que pasó antes. Un
backtest vectorizado que ignora eso mide una estrategia que nadie puede operar.
Las señales sí se precalculan en matrices; la cartera se recorre barra a barra.

La forma del bucle es deliberadamente la del runtime: en cada cierre confirmado
se observa el estado, se decide una acción por posición abierta y se considera
abrir. Esa simetría es la que hace comprobable el contrato de paridad de §23; un
backtest con otra forma habría que traducirlo a mano después, y esa traducción es
donde se pierden las estrategias.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from b21_3bot.risk_analytics import PortfolioRiskAnalytics, RiskAnalyticsError

from .costs import (CostModel, admissible, funding_cost_fraction,
                    quantize_quantity, spread_bps_proxy)

BARS_PER_DAY = 96
HARD_CAP_BARS = 92
INITIAL_EQUITY = 5000.0


@dataclass
class OpenPosition:
    """Una posición viva, con lo necesario para decidir sobre ella."""

    symbol: str
    column: int
    side: int
    entry_index: int
    entry_price: float
    quantity: float
    stop_price: float
    initial_risk_usdt: float
    entry_fee_usdt: float
    entry_slippage_usdt: float
    horizon_bars: int
    reason: str
    realised_partial_usdt: float = 0.0
    mfe_fraction: float = 0.0
    mae_fraction: float = 0.0

    @property
    def notional(self) -> float:
        return self.quantity * self.entry_price


@dataclass
class ClosedTrade:
    symbol: str
    side: int
    entry_index: int
    exit_index: int
    entry_price: float
    exit_price: float
    quantity: float
    gross_usdt: float
    fees_usdt: float
    slippage_usdt: float
    funding_usdt: float
    net_usdt: float
    exit_reason: str
    entry_reason: str
    mfe_fraction: float
    mae_fraction: float
    initial_risk_usdt: float

    @property
    def duration_bars(self) -> int:
        return self.exit_index - self.entry_index


@dataclass
class BacktestConfig:
    """Parámetros de cartera. Son los del contrato vigente, no inventados."""

    #: Nivel 1 del contrato del incumbent: 2x y 0.0035 de riesgo por posición.
    leverage: int = 2
    risk_fraction: float = 0.0035
    #: Techo de exposición del nivel 1 del contrato vigente.
    maximum_notional_fraction: float = 0.125
    maximum_positions: int = 3
    maximum_open_risk_fraction: float = 0.04
    #: Participación máxima en el volumen de la barra. Es el del runtime: sin
    #: este tope el backtest compra tamaños que el mercado no absorbe.
    liquidity_participation_cap: float = 0.001
    hard_cap_bars: int = HARD_CAP_BARS
    initial_equity: float = INITIAL_EQUITY
    #: Retraso de ejecución en barras. 0 = fill al cierre que decidió;
    #: 1 = escenario adverso de entrada retrasada.
    entry_delay_bars: int = 0
    #: Fracción de la cantidad que realmente se llena.
    fill_fraction: float = 1.0


@dataclass
class BacktestResult:
    trades: list
    equity_curve: np.ndarray
    bar_index: np.ndarray
    decisions: int
    abstentions: int
    rejected: dict = field(default_factory=dict)


class MarketView:
    """Vista causal del mercado: sólo expone lo cerrado hasta la barra actual."""

    def __init__(self, panel, features):
        self.panel = panel
        self.features = features
        self.close = panel.field("close")
        self.high = panel.field("high")
        self.low = panel.field("low")
        self.funding = panel.field("funding_applied")
        self.spread_bps = spread_bps_proxy(
            self.high, self.low, self.close, panel.field("count"))
        self.symbol_index = {s: i for i, s in enumerate(panel.symbols)}
        self.universe = panel.universe_mask()
        self.volatility = features["realised_vol_24h"]
        self.quote_volume = panel.field("quote")

    def eligible(self, bar: int) -> list:
        """Columnas operables en esa barra: universo point-in-time y datos."""
        mask = self.universe[bar]
        price = self.close[bar]
        vol = self.volatility[bar]
        return [
            column for column in np.nonzero(mask)[0]
            if np.isfinite(price[column]) and price[column] > 0
            and np.isfinite(vol[column]) and vol[column] > 0]


def run_backtest(panel, features, policy, *, config: BacktestConfig | None = None,
                 costs: CostModel | None = None,
                 first_bar: int | None = None,
                 last_bar: int | None = None,
                 excluded_symbols: tuple = ()) -> BacktestResult:
    """Recorre el panel aplicando ``policy`` y devuelve trades y curva.

    ``policy`` debe exponer:
      * ``prepare(view, first_bar, last_bar)`` una vez, para precalcular;
      * ``entries(bar, eligible)`` que devuelve candidatos (columna, lado, razón,
        convicción, horizonte deseado);
      * ``manage(bar, position)`` que devuelve la acción sobre una posición
        abierta: HOLD, REDUCE o EXIT con su motivo.
    """
    config = config or BacktestConfig()
    costs = costs or CostModel()
    view = MarketView(panel, features)
    start = int(first_bar if first_bar is not None else panel.evaluation_index)
    end = int(last_bar if last_bar is not None else panel.bars)
    excluded = {
        view.symbol_index[s] for s in excluded_symbols
        if s in view.symbol_index}
    policy.prepare(view, start, end)

    equity = float(config.initial_equity)
    positions: dict[int, OpenPosition] = {}
    trades: list[ClosedTrade] = []
    curve: list[float] = []
    bars: list[int] = []
    decisions = 0
    abstentions = 0
    rejected: dict[str, int] = {}
    pending: list[tuple] = []

    def reject(reason: str) -> None:
        rejected[reason] = rejected.get(reason, 0) + 1

    def close_position(position: OpenPosition, bar: int, price: float,
                       reason: str) -> None:
        nonlocal equity
        exit_notional = position.quantity * price
        exit_fee = exit_notional * costs.fee_fraction()
        exit_slippage = exit_notional * float(
            costs.slippage_fraction(view.spread_bps[bar, position.column]))
        gross = (
            (price - position.entry_price) * position.quantity * position.side)
        funding_fraction = funding_cost_fraction(
            view.funding, entry_index=position.entry_index, exit_index=bar,
            column=position.column, side=position.side)
        funding_usdt = position.notional * funding_fraction
        fees = position.entry_fee_usdt + exit_fee
        slippage = position.entry_slippage_usdt + exit_slippage
        net = gross - fees - slippage - funding_usdt
        equity += net
        trades.append(ClosedTrade(
            symbol=position.symbol, side=position.side,
            entry_index=position.entry_index, exit_index=bar,
            entry_price=position.entry_price, exit_price=price,
            quantity=position.quantity, gross_usdt=gross, fees_usdt=fees,
            slippage_usdt=slippage, funding_usdt=funding_usdt, net_usdt=net,
            exit_reason=reason, entry_reason=position.reason,
            mfe_fraction=position.mfe_fraction,
            mae_fraction=position.mae_fraction,
            initial_risk_usdt=position.initial_risk_usdt))
        positions.pop(position.column, None)

    def open_position(bar: int, column: int, side: int, reason: str,
                      horizon: int) -> bool:
        nonlocal equity
        price = float(view.close[bar, column])
        volatility = float(view.volatility[bar, column])
        if not (np.isfinite(price) and price > 0 and volatility > 0):
            reject("NO_PRICE_OR_VOL")
            return False
        quote_volume = float(view.quote_volume[bar, column])
        if not np.isfinite(quote_volume) or quote_volume <= 0:
            reject("NO_LIQUIDITY")
            return False
        try:
            sized = PortfolioRiskAnalytics.size(
                equity=equity, price=price,
                risk_fraction=config.risk_fraction,
                volatility_15m=volatility,
                maximum_notional_fraction=config.maximum_notional_fraction,
                quote_volume_15m=quote_volume,
                liquidity_participation_cap=config.liquidity_participation_cap)
        except RiskAnalyticsError:
            reject("SIZING_REFUSED")
            return False
        stop_distance = float(sized["stop_fraction"]) * price
        quantity = quantize_quantity(
            float(sized["quantity"]) * config.fill_fraction)
        ok, why = admissible(quantity, price)
        if not ok:
            reject(why)
            return False
        notional = quantity * price
        entry_fee = notional * costs.fee_fraction()
        entry_slippage = notional * float(
            costs.slippage_fraction(view.spread_bps[bar, column]))
        stop_price = (
            price - stop_distance if side > 0 else price + stop_distance)
        positions[column] = OpenPosition(
            symbol=panel.symbols[column], column=column, side=side,
            entry_index=bar, entry_price=price, quantity=quantity,
            stop_price=stop_price,
            initial_risk_usdt=quantity * stop_distance,
            entry_fee_usdt=entry_fee, entry_slippage_usdt=entry_slippage,
            horizon_bars=int(horizon), reason=reason)
        return True

    for bar in range(start, end):
        # --- 1. stops y extremos, antes de decidir: el exchange no espera ---
        for position in list(positions.values()):
            column = position.column
            high = float(view.high[bar, column])
            low = float(view.low[bar, column])
            price = float(view.close[bar, column])
            if not np.isfinite(price):
                close_position(position, bar - 1, position.entry_price,
                               "DATA_GAP_FLATTEN")
                continue
            if position.side > 0:
                position.mfe_fraction = max(
                    position.mfe_fraction,
                    high / position.entry_price - 1.0)
                position.mae_fraction = min(
                    position.mae_fraction, low / position.entry_price - 1.0)
                stopped = low <= position.stop_price
            else:
                position.mfe_fraction = max(
                    position.mfe_fraction,
                    1.0 - low / position.entry_price)
                position.mae_fraction = min(
                    position.mae_fraction, 1.0 - high / position.entry_price)
                stopped = high >= position.stop_price
            if stopped:
                # El stop se rellena en su precio, no en el cierre: suponer el
                # cierre regala o castiga segun el dia y falsea el riesgo.
                close_position(position, bar, position.stop_price, "STOP")

        # --- 2. gestion de lo que sigue abierto ------------------------------
        for position in list(positions.values()):
            held = bar - position.entry_index
            price = float(view.close[bar, position.column])
            if held >= config.hard_cap_bars:
                close_position(position, bar, price, "HARD_CAP_23H")
                continue
            action, reason, fraction = policy.manage(bar, position)
            if action == "EXIT":
                close_position(position, bar, price, reason)
            elif action == "REDUCE" and fraction > 0:
                reduce_quantity = quantize_quantity(
                    position.quantity * float(fraction))
                remaining = quantize_quantity(
                    position.quantity - reduce_quantity)
                ok, _ = admissible(remaining, price)
                if reduce_quantity > 0 and ok:
                    notional = reduce_quantity * price
                    fee = notional * costs.fee_fraction()
                    slip = notional * float(costs.slippage_fraction(
                        view.spread_bps[bar, position.column]))
                    gross = (
                        (price - position.entry_price) * reduce_quantity
                        * position.side)
                    scale = remaining / position.quantity
                    entry_fee_share = position.entry_fee_usdt * (1.0 - scale)
                    entry_slip_share = (
                        position.entry_slippage_usdt * (1.0 - scale))
                    realised = (
                        gross - fee - slip - entry_fee_share - entry_slip_share)
                    equity += realised
                    position.realised_partial_usdt += realised
                    position.entry_fee_usdt -= entry_fee_share
                    position.entry_slippage_usdt -= entry_slip_share
                    position.quantity = remaining
                    position.initial_risk_usdt *= scale

        # --- 3. entradas, con retraso de ejecucion si el escenario lo pide ---
        for delayed_bar, column, side, reason, horizon in pending:
            if delayed_bar == bar and column not in positions:
                open_position(bar, column, side, reason, horizon)
        pending = [row for row in pending if row[0] > bar]

        eligible = [c for c in view.eligible(bar) if c not in excluded]
        capacity = config.maximum_positions - len(positions)
        open_risk = sum(
            p.initial_risk_usdt for p in positions.values()) / max(equity, 1e-9)
        candidates = policy.entries(bar, eligible) if capacity > 0 else []
        decisions += 1
        if not candidates:
            abstentions += 1
        for column, side, reason, _conviction, horizon in candidates:
            if capacity <= 0:
                reject("MAX_POSITIONS")
                break
            if column in positions:
                reject("ALREADY_OPEN")
                continue
            if open_risk + config.risk_fraction > (
                    config.maximum_open_risk_fraction):
                reject("MAX_OPEN_RISK")
                break
            if config.entry_delay_bars > 0:
                pending.append((
                    bar + config.entry_delay_bars, column, side, reason,
                    horizon))
                capacity -= 1
                continue
            if open_position(bar, column, side, reason, horizon):
                capacity -= 1
                open_risk += config.risk_fraction

        # --- 4. equity marcada a mercado -------------------------------------
        unrealised = 0.0
        for position in positions.values():
            price = float(view.close[bar, position.column])
            if np.isfinite(price):
                unrealised += (
                    (price - position.entry_price) * position.quantity
                    * position.side)
        curve.append(equity + unrealised)
        bars.append(bar)

    # Lo que quede abierto al final se cierra al ultimo cierre conocido: dejar
    # posiciones vivas convertiria P&L no realizado en un resultado que nadie
    # cobro.
    for position in list(positions.values()):
        price = float(view.close[end - 1, position.column])
        if not np.isfinite(price):
            price = position.entry_price
        close_position(position, end - 1, price, "END_OF_SAMPLE_FLATTEN")

    return BacktestResult(
        trades=trades, equity_curve=np.asarray(curve, dtype=np.float64),
        bar_index=np.asarray(bars, dtype=np.int64), decisions=decisions,
        abstentions=abstentions, rejected=rejected)
