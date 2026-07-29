"""Auditable global symbol ranking with explicit cost and penalty terms."""
from __future__ import annotations

from .types import (
    AlphaSignal, DataQuality, Direction, FeatureSnapshot, MarketRegime,
    ProbabilisticForecast, RankingRow, Regime)


class RankingEngine:
    def __init__(self, *, risk_penalty=1.0, uncertainty_penalty=1.0,
                 correlation_penalty=0.5, liquidity_penalty=0.5,
                 cost_safety_multiplier=2.0) -> None:
        self.risk_penalty = float(risk_penalty)
        self.uncertainty_penalty = float(uncertainty_penalty)
        self.correlation_penalty = float(correlation_penalty)
        self.liquidity_penalty = float(liquidity_penalty)
        self.cost_safety_multiplier = float(cost_safety_multiplier)

    def rank(self, snapshots: dict[str, FeatureSnapshot],
             signals: dict[str, list[AlphaSignal]],
             forecasts: dict[str, ProbabilisticForecast],
             regime: MarketRegime) -> list[RankingRow]:
        provisional = []
        for symbol in sorted(snapshots):
            snapshot = snapshots[symbol]
            forecast = forecasts[symbol]
            rows = signals[symbol]
            engine_scores = {row.engine_id: row.score for row in rows}
            expected_cost = (
                forecast.expected_fee + forecast.expected_spread
                + forecast.expected_slippage
                + abs(forecast.expected_funding))
            risk = max(forecast.expected_shortfall, 0.0)
            uncertainty = max(forecast.uncertainty, 0.0)
            correlation = max(
                abs(snapshot.values.get("btc_correlation", 0.0)),
                abs(snapshot.values.get("eth_correlation", 0.0)))
            liquidity = max(snapshot.values.get("liquidity", 0.0), 0.0)
            penalties = {
                "risk": self.risk_penalty * risk,
                "uncertainty": (
                    self.uncertainty_penalty * uncertainty
                    * max(abs(forecast.expected_gross_return), 1e-6)),
                "correlation": (
                    self.correlation_penalty * correlation
                    * max(abs(forecast.expected_gross_return), 1e-6)),
                "liquidity": (
                    self.liquidity_penalty
                    * max(abs(forecast.expected_gross_return), 1e-6)
                    / max(1.0 + liquidity, 1.0)),
            }
            net_edge = (
                abs(forecast.expected_gross_return) - expected_cost
                - sum(penalties.values()))
            decision, operate_reason, reject_reason = self._decision(
                snapshot, forecast, regime, net_edge, expected_cost)
            provisional.append({
                "symbol": symbol,
                "decision_time_ms": snapshot.decision_time_ms,
                "data_state": snapshot.quality.value,
                "regime": regime.regime.value,
                "engine_scores": engine_scores,
                "p_long": forecast.p_long_net,
                "p_short": forecast.p_short_net,
                "expected_return": forecast.expected_gross_return,
                "expected_cost": expected_cost,
                "net_edge": net_edge,
                "risk": risk,
                "correlation": correlation,
                "decision": decision,
                "operate_reason": operate_reason,
                "reject_reason": reject_reason,
                "penalties": penalties,
            })
        order = sorted(
            provisional,
            key=lambda row: (-row["net_edge"], row["symbol"]))
        return [
            RankingRow(rank=index + 1, **row)
            for index, row in enumerate(order)]

    def _decision(self, snapshot: FeatureSnapshot,
                  forecast: ProbabilisticForecast, regime: MarketRegime,
                  net_edge: float, expected_cost: float):
        if snapshot.quality != DataQuality.GOOD:
            return Direction.FLAT, None, (
                f"DATA_{snapshot.quality.value}")
        if regime.regime in {
                Regime.UNCERTAIN, Regime.LOW_LIQUIDITY,
                Regime.EXTREME_VOLATILITY}:
            return Direction.FLAT, None, f"REGIME_{regime.regime.value}"
        if forecast.valid_until_ms <= snapshot.decision_time_ms:
            return Direction.FLAT, None, "FORECAST_EXPIRED"
        if net_edge <= 0:
            return Direction.FLAT, None, "NET_EDGE_NON_POSITIVE"
        if abs(forecast.expected_gross_return) <= (
                self.cost_safety_multiplier * expected_cost):
            return Direction.FLAT, None, "EDGE_COST_SAFETY_GATE"
        if max(forecast.p_long_net, forecast.p_short_net) <= (
                forecast.p_abstain):
            return Direction.FLAT, None, "ABSTENTION_PROBABILITY_DOMINANT"
        decision = (
            Direction.LONG if forecast.p_long_net > forecast.p_short_net
            else Direction.SHORT)
        gross_to_cost = (
            abs(forecast.expected_gross_return)
            / max(expected_cost, 1e-12))
        reason = (
            f"{decision.value}:net_edge={net_edge:.8f};"
            f"gross_to_cost={gross_to_cost:.2f}")
        return decision, reason, None


def ranking_table(rows: list[RankingRow]) -> list[dict]:
    """Stable serializable table used by CLI, dashboard and evidence."""
    return [row.to_dict() for row in rows]
