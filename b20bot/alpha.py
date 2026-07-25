"""Exactly eight homogeneous alpha families with explicit abstention."""
from __future__ import annotations

import math
import statistics
from abc import ABC, abstractmethod

from .types import (
    AlphaSignal, DataQuality, Direction, FeatureSnapshot, MarketRegime, Regime)


def _clip(value: float, low=-1.0, high=1.0) -> float:
    return max(low, min(high, float(value)))


def _direction(score: float, threshold=0.10) -> Direction:
    if score > threshold:
        return Direction.LONG
    if score < -threshold:
        return Direction.SHORT
    return Direction.FLAT


def _stop(snapshot: FeatureSnapshot, direction: Direction,
          multiple=2.0) -> float | None:
    price = snapshot.values.get("last_price", 0.0)
    atr = snapshot.values.get("atr", 0.0)
    if price <= 0 or atr <= 0 or direction == Direction.FLAT:
        return None
    return price - multiple * atr if direction == Direction.LONG else (
        price + multiple * atr)


def _quality_block(snapshot: FeatureSnapshot) -> str | None:
    if snapshot.quality == DataQuality.STALE:
        return "STALE_DATA"
    if snapshot.quality == DataQuality.GAP:
        return "DATA_GAP"
    if snapshot.quality == DataQuality.INSUFFICIENT_HISTORY:
        return "INSUFFICIENT_HISTORY"
    return None


class AlphaEngine(ABC):
    engine_id: str
    role = "CHAMPION_ELIGIBLE"
    cluster = "UNASSIGNED"
    horizon_minutes = 240

    @abstractmethod
    def raw_score(self, symbol: str, snapshot: FeatureSnapshot,
                  context: dict[str, FeatureSnapshot],
                  regime: MarketRegime) -> tuple[float, tuple[str, ...], str | None]:
        raise NotImplementedError

    def evaluate(self, symbol: str, snapshot: FeatureSnapshot,
                 context: dict[str, FeatureSnapshot],
                 regime: MarketRegime) -> AlphaSignal:
        blocked = _quality_block(snapshot)
        if blocked:
            score, used, reason = 0.0, (), blocked
        else:
            score, used, reason = self.raw_score(
                symbol, snapshot, context, regime)
        score = _clip(score)
        direction = _direction(score) if reason is None else Direction.FLAT
        uncertainty = _clip(
            1.0 - snapshot.values.get("data_quality", 0.0), 0.0, 1.0)
        confidence = _clip(abs(score) * (1 - uncertainty), 0.0, 1.0)
        volatility = max(
            snapshot.values.get("realized_volatility", 0.0), 1e-6)
        spread = max(snapshot.values.get("spread", 0.0), 0.0)
        expected_return = abs(score) * volatility * 0.5
        if direction == Direction.SHORT:
            expected_return *= -1
        expected_cost = spread + 0.0005
        if direction == Direction.FLAT and reason is None:
            reason = "SCORE_BELOW_THRESHOLD"
        return AlphaSignal(
            engine_id=self.engine_id, symbol=symbol, direction=direction,
            score=score, horizon_minutes=self.horizon_minutes,
            expected_return=expected_return, expected_risk=volatility,
            confidence=confidence, uncertainty=uncertainty,
            technical_stop=_stop(snapshot, direction),
            invalidation=self.invalidation(direction),
            max_holding_minutes=max(self.horizon_minutes, 120),
            expected_cost=expected_cost, abstention_reason=reason,
            data_used=used, data_quality=snapshot.quality, role=self.role)

    def invalidation(self, direction: Direction) -> str:
        return (
            "opposite_score_or_technical_stop"
            if direction != Direction.FLAT else "no_active_hypothesis")


class MomentumMultiHorizon(AlphaEngine):
    engine_id = "MOMENTUM_MULTI_HORIZON"
    cluster = "TREND_PRICE"
    horizon_minutes = 240

    def raw_score(self, symbol, snapshot, context, regime):
        keys = tuple(f"return_{value}m" for value in (15, 30, 60, 120, 240, 480))
        returns = [snapshot.values.get(key, 0.0) for key in keys]
        scale = max(
            snapshot.values.get("realized_volatility", 0.0), 0.002)
        normalized = [_clip(value / scale) for value in returns]
        agreement = abs(sum(
            1 if value > 0 else -1 if value < 0 else 0
            for value in returns)) / len(returns)
        score = statistics.fmean(normalized) * (0.5 + 0.5 * agreement)
        if regime.regime in {Regime.RANGE, Regime.UNCERTAIN}:
            score *= 0.25
        return score, keys, None


class BreakoutAfterCompression(AlphaEngine):
    engine_id = "BREAKOUT_AFTER_COMPRESSION"
    cluster = "TREND_PRICE"
    horizon_minutes = 240

    def raw_score(self, symbol, snapshot, context, regime):
        values = snapshot.values
        if regime.regime not in {Regime.SQUEEZE, Regime.EXPANSION}:
            return 0.0, ("range", "relative_volume", "return_15m"), (
                "REGIME_NOT_SQUEEZE_OR_EXPANSION")
        move = values.get("return_15m", 0.0)
        range_fraction = values.get("range", 0.0)
        volume = values.get("relative_volume", 0.0)
        liquidity = values.get("liquidity", 0.0)
        if liquidity <= 0 or volume < 0.8:
            return 0.0, ("liquidity", "relative_volume"), (
                "LIQUIDITY_CONFIRMATION_MISSING")
        score = _clip(
            move / max(range_fraction, 0.002)
            * min(2.0, volume) / 2)
        return score, (
            "return_15m", "range", "relative_volume", "liquidity"), None


class CrossSectionalRelativeMomentum(AlphaEngine):
    engine_id = "CROSS_SECTIONAL_RELATIVE_MOMENTUM"
    cluster = "RELATIVE_PRICE"
    horizon_minutes = 240

    def raw_score(self, symbol, snapshot, context, regime):
        values = {
            name: row.values.get("return_240m", 0.0)
            - 0.5 * row.values.get("dynamic_beta", 0.0)
            * context.get("BTCUSDT", row).values.get("return_240m", 0.0)
            - 0.25 * context.get("ETHUSDT", row).values.get(
                "return_240m", 0.0)
            for name, row in context.items()}
        ordered = sorted(values, key=lambda name: (values[name], name))
        if len(ordered) < 3:
            return 0.0, ("return_240m", "dynamic_beta"), (
                "CROSS_SECTION_TOO_SMALL")
        rank = ordered.index(symbol) / (len(ordered) - 1)
        return (rank - 0.5) * 2, (
            "return_240m", "dynamic_beta", "btc_residual",
            "eth_residual"), None


class RegimeConditionalMeanReversion(AlphaEngine):
    engine_id = "REGIME_CONDITIONAL_MEAN_REVERSION"
    cluster = "MEAN_REVERSION"
    horizon_minutes = 120

    def raw_score(self, symbol, snapshot, context, regime):
        if regime.regime != Regime.RANGE:
            return 0.0, ("distance_to_vwap", "regime"), (
                "RANGE_REGIME_NOT_CONFIRMED")
        distance = snapshot.values.get("distance_to_vwap", 0.0)
        volatility = max(
            snapshot.values.get("realized_volatility", 0.0), 0.002)
        score = _clip(-distance / (2 * volatility))
        return score, ("distance_to_vwap", "realized_volatility"), None


class FundingBasisOpenInterest(AlphaEngine):
    engine_id = "FUNDING_BASIS_OPEN_INTEREST"
    cluster = "DERIVATIVES_POSITIONING"
    horizon_minutes = 240
    role = "SHADOW_CHALLENGER"

    def raw_score(self, symbol, snapshot, context, regime):
        values = snapshot.values
        funding = values.get("funding", 0.0)
        basis = values.get("basis_premium", 0.0)
        oi_change = values.get("open_interest_change", 0.0)
        price_change = values.get("return_60m", 0.0)
        if values.get("open_interest", 0.0) <= 0:
            return 0.0, ("open_interest",), "OPEN_INTEREST_UNAVAILABLE"
        crowding = funding * 2_000 + basis * 100
        divergence = -math.copysign(
            min(1.0, abs(oi_change) * 10),
            price_change) if oi_change > 0 else 0.0
        score = _clip(-crowding + 0.5 * divergence)
        return score, (
            "funding", "basis_premium", "open_interest",
            "open_interest_change", "return_60m"), None


class LiquidationExpansion(AlphaEngine):
    engine_id = "LIQUIDATION_EXPANSION"
    cluster = "DERIVATIVES_FLOW"
    horizon_minutes = 120
    role = "SHADOW_CHALLENGER"

    def raw_score(self, symbol, snapshot, context, regime):
        values = snapshot.values
        liquidation = values.get("liquidations", 0.0)
        liquidity = values.get("liquidity", 0.0)
        if abs(liquidation) < 1.0:
            return 0.0, ("liquidations",), "NO_LIQUIDATION_EVENT"
        if liquidity <= 0:
            return 0.0, ("liquidations", "liquidity"), (
                "LIQUIDITY_FILTER")
        continuation = regime.regime in {
            Regime.LIQUIDATION_CASCADE, Regime.EXPANSION}
        direction = -math.copysign(1.0, liquidation)
        if not continuation:
            direction *= -1
        magnitude = min(1.0, math.log1p(abs(liquidation)) / 15)
        return direction * magnitude, (
            "liquidations", "liquidity", "relative_volume", "regime"), None


class OrderFlowImbalanceMicroprice(AlphaEngine):
    engine_id = "ORDER_FLOW_IMBALANCE_MICROPRICE"
    cluster = "MICROSTRUCTURE"
    horizon_minutes = 15
    role = "SHADOW_CHALLENGER"

    def raw_score(self, symbol, snapshot, context, regime):
        values = snapshot.values
        bid, ask = values.get("bid_price", 0.0), values.get("ask_price", 0.0)
        micro = values.get("microprice", 0.0)
        if not ask > bid > 0 or micro <= 0:
            return 0.0, (
                "order_flow_imbalance", "microprice", "depth"), (
                "L2_UNAVAILABLE")
        mid = (bid + ask) / 2
        micro_pressure = (micro - mid) / max(ask - bid, 1e-12)
        score = _clip(
            0.7 * values.get("order_flow_imbalance", 0.0)
            + 0.3 * micro_pressure)
        return score, (
            "order_flow_imbalance", "microprice", "depth",
            "buyer_seller_delta", "spread"), None


class BtcEthPropagation(AlphaEngine):
    engine_id = "BTC_ETH_PROPAGATION"
    cluster = "CROSS_MARKET_PROPAGATION"
    horizon_minutes = 60
    role = "SHADOW_CHALLENGER"

    def raw_score(self, symbol, snapshot, context, regime):
        if symbol in {"BTCUSDT", "ETHUSDT"}:
            return 0.0, ("btc_eth_lead_lag",), "FACTOR_SYMBOL_NOT_TARGET"
        btc = context.get("BTCUSDT")
        eth = context.get("ETHUSDT")
        if btc is None or eth is None:
            return 0.0, ("btc_eth_lead_lag",), "BTC_ETH_MISSING"
        beta = snapshot.values.get("dynamic_beta", 0.0)
        expected = (
            0.7 * beta * btc.values.get("return_15m", 0.0)
            + 0.3 * eth.values.get("return_15m", 0.0))
        observed = snapshot.values.get("return_15m", 0.0)
        lag = expected - observed
        volatility = max(
            snapshot.values.get("realized_volatility", 0.0), 0.002)
        return _clip(lag / volatility), (
            "return_15m", "dynamic_beta", "btc_return_15m",
            "eth_return_15m"), None


ENGINE_CLASSES = (
    MomentumMultiHorizon,
    BreakoutAfterCompression,
    CrossSectionalRelativeMomentum,
    RegimeConditionalMeanReversion,
    FundingBasisOpenInterest,
    LiquidationExpansion,
    OrderFlowImbalanceMicroprice,
    BtcEthPropagation,
)


def build_engines() -> tuple[AlphaEngine, ...]:
    engines = tuple(factory() for factory in ENGINE_CLASSES)
    if len(engines) != 8 or len({engine.engine_id for engine in engines}) != 8:
        raise RuntimeError("B20 alpha registry must contain exactly eight engines")
    return engines


class AlphaEnsemble:
    """Average by information cluster before combining to avoid double count."""
    def __init__(self, engines=None) -> None:
        self.engines = tuple(engines or build_engines())

    def evaluate_all(self, context: dict[str, FeatureSnapshot],
                     regime: MarketRegime):
        return {
            symbol: [
                engine.evaluate(symbol, snapshot, context, regime)
                for engine in self.engines]
            for symbol, snapshot in context.items()}

    def aggregate(self, signals: list[AlphaSignal],
                  *, include_challengers=False) -> tuple[float, dict[str, float]]:
        clusters: dict[str, list[float]] = {}
        engine_by_id = {engine.engine_id: engine for engine in self.engines}
        for signal in signals:
            if signal.role == "SHADOW_CHALLENGER" and not include_challengers:
                continue
            if signal.abstention_reason:
                continue
            cluster = engine_by_id[signal.engine_id].cluster
            clusters.setdefault(cluster, []).append(signal.score)
        cluster_scores = {
            cluster: statistics.fmean(values)
            for cluster, values in clusters.items()}
        combined = (
            statistics.fmean(cluster_scores.values())
            if cluster_scores else 0.0)
        return _clip(combined), cluster_scores

    def ablation(self, signals: list[AlphaSignal]) -> dict[str, float]:
        full, _ = self.aggregate(signals)
        result = {}
        for signal in signals:
            reduced = [row for row in signals
                       if row.engine_id != signal.engine_id]
            score, _ = self.aggregate(reduced)
            result[signal.engine_id] = full - score
        return result
