"""Métricas permitidas (frozen §9): primarias congeladas y secundarias fijas.

Todas se derivan de la serie de equity reconciliada del Ledger G4 y de sus
componentes contables; el reporting no recalcula con reglas distintas del
Ledger (SYSTEM_ARCHITECTURE ARC-17). No hay ventanas múltiples, ni variantes
de Sharpe, ni filtros retrospectivos: una sola definición por métrica,
declarada aquí ex ante.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, localcontext

from .errors import ProtocolViolation

_PRECISION = 34


@dataclass(frozen=True)
class EquityPoint:
    event_time: int
    equity: Decimal


def net_simple_returns_4h(series: tuple[EquityPoint, ...]) -> tuple[Decimal, ...]:
    """Serie cronológica de retornos simples netos 4h de la equity."""
    if len(series) < 2:
        raise ProtocolViolation("equity series too short for returns")
    returns: list[Decimal] = []
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        for previous, current in zip(series, series[1:]):
            if previous.equity <= 0:
                raise ProtocolViolation("non-positive equity invalidates returns")
            if current.event_time <= previous.event_time:
                raise ProtocolViolation("equity series is not chronological")
            returns.append(current.equity / previous.equity - Decimal(1))
    return tuple(returns)


def block_simple_returns(series: tuple[EquityPoint, ...],
                         blocks: tuple[tuple[int, int], ...]) -> tuple[Decimal, ...]:
    """Retorno simple neto por bloque [start_ms, end_ms) evaluable, usando la
    equity al último event_time < frontera. Bloques sin puntos internos fallan."""
    results: list[Decimal] = []
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        for start_ms, end_ms in blocks:
            start_point = _last_at_or_before(series, start_ms)
            end_point = _last_at_or_before(series, end_ms)
            if start_point is None or end_point is None:
                raise ProtocolViolation("block boundary outside the equity series")
            if start_point.equity <= 0:
                raise ProtocolViolation("non-positive equity at block start")
            results.append(end_point.equity / start_point.equity - Decimal(1))
    return tuple(results)


def _last_at_or_before(series: tuple[EquityPoint, ...], ts: int) -> EquityPoint | None:
    candidate = None
    for point in series:
        if point.event_time <= ts:
            candidate = point
        else:
            break
    return candidate


def arithmetic_mean(values: tuple[Decimal, ...]) -> Decimal:
    if not values:
        raise ProtocolViolation("mean of an empty series is undefined")
    return sum(values, Decimal(0)) / Decimal(len(values))


def sample_std(values: tuple[Decimal, ...], ddof: int = 1) -> Decimal | None:
    if len(values) <= ddof:
        return None
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        mean = arithmetic_mean(values)
        variance = sum(((v - mean) ** 2 for v in values), Decimal(0)) / Decimal(len(values) - ddof)
        if variance < 0:
            return None
        return variance.sqrt()


def max_drawdown(series: tuple[EquityPoint, ...]) -> Decimal:
    peak = None
    worst = Decimal(0)
    for point in series:
        if peak is None or point.equity > peak:
            peak = point.equity
        if peak > 0:
            drawdown = (peak - point.equity) / peak
            if drawdown > worst:
                worst = drawdown
    return worst


def time_under_water_fraction(series: tuple[EquityPoint, ...]) -> Decimal:
    if not series:
        raise ProtocolViolation("empty equity series")
    peak = series[0].equity
    under = 0
    for point in series:
        if point.equity > peak:
            peak = point.equity
        if point.equity < peak:
            under += 1
    return Decimal(under) / Decimal(len(series))


def expected_shortfall_95(returns: tuple[Decimal, ...]) -> Decimal | None:
    """ES al 95 %: media de la cola inferior al percentil 5 (una definición)."""
    if len(returns) < 20:
        return None
    ordered = sorted(returns)
    tail = ordered[:max(1, len(ordered) // 20)]
    return arithmetic_mean(tuple(tail))


@dataclass(frozen=True)
class SecondaryMetrics:
    cumulative_return: Decimal
    volatility_4h: Decimal | None
    sharpe_30d: Decimal | None
    sortino_30d: Decimal | None
    calmar: Decimal | None
    max_drawdown: Decimal
    time_under_water: Decimal
    expected_shortfall_95_4h: Decimal | None
    turnover_notional: Decimal
    mean_gross_exposure: Decimal


def secondary_metrics(*, series: tuple[EquityPoint, ...],
                      returns_4h: tuple[Decimal, ...],
                      block_returns: tuple[Decimal, ...],
                      turnover_notional: Decimal,
                      mean_gross_exposure: Decimal) -> SecondaryMetrics:
    cumulative = series[-1].equity / series[0].equity - Decimal(1)
    vol4h = sample_std(returns_4h)
    mdd = max_drawdown(series)
    sharpe = sortino = calmar = None
    if block_returns:
        mean_block = arithmetic_mean(block_returns)
        std_block = sample_std(block_returns)
        if std_block and std_block > 0:
            sharpe = mean_block / std_block
        downside = tuple(r for r in block_returns if r < 0)
        std_down = sample_std(downside) if len(downside) > 1 else None
        if std_down and std_down > 0:
            sortino = mean_block / std_down
        if mdd > 0:
            calmar = cumulative / mdd
    return SecondaryMetrics(
        cumulative_return=cumulative, volatility_4h=vol4h, sharpe_30d=sharpe,
        sortino_30d=sortino, calmar=calmar, max_drawdown=mdd,
        time_under_water=time_under_water_fraction(series),
        expected_shortfall_95_4h=expected_shortfall_95(returns_4h),
        turnover_notional=turnover_notional,
        mean_gross_exposure=mean_gross_exposure,
    )
