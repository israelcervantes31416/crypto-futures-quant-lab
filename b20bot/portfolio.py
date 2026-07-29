"""Portfolio-level allocation, beta/correlation and risk controls."""
from __future__ import annotations

import math

from .types import (
    AllocationDecision, Direction, FeatureSnapshot, ProbabilisticForecast,
    RankingRow)


class PortfolioRiskError(RuntimeError):
    pass


class PortfolioAllocator:
    def __init__(self, *, normal_risk=0.0035, strong_risk=0.005,
                 exceptional_risk=0.0075, maximum_risk=0.01,
                 maximum_open_risk=0.03, maximum_positions=5,
                 maximum_symbol_notional=0.25,
                 maximum_absolute_btc_beta=1.0,
                 maximum_expected_shortfall=0.03) -> None:
        self.normal_risk = float(normal_risk)
        self.strong_risk = float(strong_risk)
        self.exceptional_risk = float(exceptional_risk)
        self.maximum_risk = float(maximum_risk)
        self.maximum_open_risk = float(maximum_open_risk)
        self.maximum_positions = int(maximum_positions)
        self.maximum_symbol_notional = float(maximum_symbol_notional)
        self.maximum_absolute_btc_beta = float(maximum_absolute_btc_beta)
        self.maximum_expected_shortfall = float(
            maximum_expected_shortfall)

    def allocate(self, rankings: list[RankingRow],
                 snapshots: dict[str, FeatureSnapshot],
                 forecasts: dict[str, ProbabilisticForecast],
                 equity: float, *,
                 existing_open_risk=0.0,
                 existing_beta=0.0,
                 existing_positions=0) -> list[AllocationDecision]:
        equity = float(equity)
        if equity <= 0:
            raise PortfolioRiskError("equity must be positive")
        risk_left = self.maximum_open_risk - float(existing_open_risk)
        slots = self.maximum_positions - int(existing_positions)
        if risk_left <= 0 or slots <= 0:
            return []
        candidates = [
            row for row in rankings
            if row.decision != Direction.FLAT and row.net_edge > 0]
        scores = {}
        for row in candidates:
            snapshot = snapshots[row.symbol]
            forecast = forecasts[row.symbol]
            conviction = max(
                forecast.p_long_net, forecast.p_short_net)
            volatility = max(
                snapshot.values.get("realized_volatility", 0.0), 1e-4)
            uncertainty = max(forecast.uncertainty, 0.05)
            correlation = max(row.correlation, 0.05)
            liquidity = max(snapshot.values.get("liquidity", 0.0), 0.01)
            scores[row.symbol] = (
                conviction * row.net_edge * liquidity
                / volatility / uncertainty / correlation)
        total_score = sum(scores.values())
        allocations = []
        aggregate_beta = float(existing_beta)
        aggregate_es = 0.0
        consumed_risk = 0.0
        for row in candidates:
            if len(allocations) >= slots:
                break
            snapshot = snapshots[row.symbol]
            forecast = forecasts[row.symbol]
            risk_fraction = min(
                self._risk_tier(forecast, row),
                max(0.0, risk_left - consumed_risk),
                self.maximum_risk)
            if risk_fraction <= 0:
                continue
            stop_distance = self._stop_distance(snapshot)
            risk_money = equity * risk_fraction
            raw_notional = risk_money / stop_distance
            score_share = (
                scores[row.symbol] / total_score if total_score > 0 else 0)
            conviction_cap = (
                equity * self.maximum_symbol_notional
                * max(0.25, min(1.0, score_share * len(candidates))))
            notional = min(
                raw_notional,
                equity * self.maximum_symbol_notional,
                conviction_cap)
            if notional <= 0:
                continue
            leverage = self._leverage(
                notional, equity, forecast.calibrated_confidence)
            margin = notional / leverage
            sign = 1.0 if row.decision == Direction.LONG else -1.0
            beta_add = (
                sign * snapshot.values.get("dynamic_beta", 0.0)
                * notional / equity)
            if abs(aggregate_beta + beta_add) > (
                    self.maximum_absolute_btc_beta):
                continue
            es_add = forecast.expected_shortfall * notional / equity
            if aggregate_es + es_add > self.maximum_expected_shortfall:
                continue
            actual_risk = min(
                risk_fraction, notional * stop_distance / equity)
            consumed_risk += actual_risk
            aggregate_beta += beta_add
            aggregate_es += es_add
            allocations.append(AllocationDecision(
                symbol=row.symbol, direction=row.decision,
                risk_fraction=actual_risk, notional=notional,
                margin=margin, leverage=leverage,
                stop_distance_fraction=stop_distance,
                expected_shortfall=es_add,
                reason=(
                    f"rank={row.rank};conviction="
                    f"{forecast.calibrated_confidence:.4f};"
                    f"net_edge={row.net_edge:.8f};"
                    f"beta_after={aggregate_beta:.4f}")))
        return allocations

    def _risk_tier(self, forecast: ProbabilisticForecast,
                   row: RankingRow) -> float:
        confidence = forecast.calibrated_confidence
        gross_to_cost = abs(row.expected_return) / max(
            row.expected_cost, 1e-12)
        if confidence >= 0.85 and gross_to_cost >= 5:
            return self.exceptional_risk
        if confidence >= 0.70 and gross_to_cost >= 3:
            return self.strong_risk
        return self.normal_risk

    @staticmethod
    def _stop_distance(snapshot: FeatureSnapshot) -> float:
        price = max(snapshot.values.get("last_price", 0.0), 1e-12)
        atr_fraction = snapshot.values.get("atr", 0.0) / price
        volatility = snapshot.values.get("realized_volatility", 0.0)
        return max(0.0025, min(0.10, max(
            2 * atr_fraction, 1.5 * volatility)))

    @staticmethod
    def _leverage(notional: float, equity: float,
                  confidence: float) -> int:
        # Margin budget is derived after stop-sized notional, never vice versa.
        margin_budget = equity * (
            0.05 if confidence >= 0.85 else
            0.075 if confidence >= 0.70 else 0.125)
        needed = max(1, math.ceil(notional / max(margin_budget, 1e-12)))
        if confidence >= 0.85:
            return min(10, max(7, needed))
        if confidence >= 0.70:
            return min(6, max(4, needed))
        return min(3, max(2, needed))


class PortfolioRiskMonitor:
    def __init__(self, *, daily_loss_stop=0.05,
                 campaign_drawdown_stop=0.10) -> None:
        self.daily_loss_stop = float(daily_loss_stop)
        self.campaign_drawdown_stop = float(campaign_drawdown_stop)
        self.initial_equity: float | None = None
        self.peak_equity: float | None = None
        self.day_start_equity: float | None = None
        self.day_id: int | None = None

    def initialize(self, equity: float, now_ms: int | None = None) -> None:
        if equity <= 0:
            raise PortfolioRiskError("equity must be positive")
        self.initial_equity = float(equity)
        self.peak_equity = float(equity)
        self.day_start_equity = float(equity)
        self.day_id = (
            int(now_ms) // 86_400_000
            if now_ms is not None else None)

    def check(self, equity: float,
              now_ms: int | None = None) -> tuple[bool, str | None]:
        if self.initial_equity is None:
            self.initialize(equity, now_ms)
        current_day = (
            int(now_ms) // 86_400_000
            if now_ms is not None else self.day_id)
        if (current_day is not None and self.day_id is not None
                and current_day != self.day_id):
            self.day_start_equity = float(equity)
        if current_day is not None:
            self.day_id = current_day
        self.peak_equity = max(self.peak_equity or equity, equity)
        daily_loss = (
            (self.day_start_equity - equity) / self.day_start_equity
            if self.day_start_equity else 0.0)
        drawdown = (
            (self.peak_equity - equity) / self.peak_equity
            if self.peak_equity else 0.0)
        if daily_loss >= self.daily_loss_stop:
            return False, "DAILY_LOSS_HARD_STOP"
        if drawdown >= self.campaign_drawdown_stop:
            return False, "CAMPAIGN_DRAWDOWN_HARD_STOP"
        return True, None
