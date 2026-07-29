"""Cross-market regime detector driven by BTC, ETH and universe breadth."""
from __future__ import annotations

import math
import statistics

from .types import DataQuality, FeatureSnapshot, MarketRegime, Regime


def _mean(values) -> float:
    values = [float(value) for value in values if math.isfinite(float(value))]
    return statistics.fmean(values) if values else 0.0


class RegimeDetector:
    def detect(self, snapshots: dict[str, FeatureSnapshot],
               decision_time_ms: int) -> MarketRegime:
        btc = snapshots.get("BTCUSDT")
        eth = snapshots.get("ETHUSDT")
        if btc is None or eth is None:
            return MarketRegime(
                Regime.UNCERTAIN, 0.0, 1.0,
                ("BTC_OR_ETH_MISSING",), decision_time_ms)
        usable = [
            snapshot for snapshot in snapshots.values()
            if snapshot.quality not in {
                DataQuality.STALE, DataQuality.GAP,
                DataQuality.INSUFFICIENT_HISTORY}]
        if len(usable) < max(2, len(snapshots) // 2):
            return MarketRegime(
                Regime.UNCERTAIN, 0.1, 0.9,
                ("UNIVERSE_DATA_QUALITY",), decision_time_ms)
        b4 = btc.values.get("return_240m", 0.0)
        e4 = eth.values.get("return_240m", 0.0)
        b1 = btc.values.get("return_60m", 0.0)
        e1 = eth.values.get("return_60m", 0.0)
        breadth = _mean(
            1.0 if row.values.get("return_60m", 0.0) > 0 else -1.0
            for row in usable)
        volatility = _mean(
            row.values.get("realized_volatility", 0.0) for row in usable)
        relative_volume = _mean(
            row.values.get("relative_volume", 0.0) for row in usable)
        spread = _mean(row.values.get("spread", 0.0) for row in usable)
        liquidation = sum(
            abs(row.values.get("liquidations", 0.0)) for row in usable)
        data_transition = abs(b1 - b4 / 4) + abs(e1 - e4 / 4)
        drivers = [
            f"btc_4h={b4:.6f}", f"eth_4h={e4:.6f}",
            f"breadth={breadth:.3f}", f"vol={volatility:.6f}"]

        if spread > 0.003 or _mean(
                row.values.get("liquidity", 0.0) for row in usable) < 0.1:
            regime = Regime.LOW_LIQUIDITY
            confidence = min(1.0, 0.5 + spread * 100)
        elif liquidation > 100_000 and relative_volume > 1.5:
            regime = Regime.LIQUIDATION_CASCADE
            confidence = min(1.0, 0.5 + math.log1p(liquidation) / 30)
        elif volatility > 0.035:
            regime = Regime.EXTREME_VOLATILITY
            confidence = min(1.0, 0.5 + volatility * 5)
        elif relative_volume > 1.5 and volatility > 0.01:
            regime = Regime.EXPANSION
            confidence = min(1.0, 0.5 + volatility * 10)
        elif volatility < 0.003 and relative_volume < 0.8:
            regime = Regime.SQUEEZE
            confidence = min(1.0, 0.6 + (0.003 - volatility) * 50)
        elif b4 > 0.012 and e4 > 0.008 and breadth > 0.20:
            regime = Regime.STRONG_UPTREND
            confidence = min(1.0, 0.55 + abs(b4 + e4) * 8)
        elif b4 < -0.012 and e4 < -0.008 and breadth < -0.20:
            regime = Regime.STRONG_DOWNTREND
            confidence = min(1.0, 0.55 + abs(b4 + e4) * 8)
        elif abs(b4) < 0.005 and abs(e4) < 0.005 and abs(breadth) < 0.25:
            regime = Regime.RANGE
            confidence = 0.65
        elif (b4 * e4 < 0 or data_transition > 0.02
              or (b1 + e1) * (b4 + e4) < 0):
            regime = Regime.TRANSITION
            confidence = min(1.0, 0.5 + data_transition * 5)
        else:
            regime = Regime.WEAK_TREND
            confidence = min(0.8, 0.45 + abs(b4 + e4) * 5)

        transition_probability = max(
            0.0, min(1.0, data_transition * 10
                     + (0.25 if b4 * e4 < 0 else 0.0)))
        return MarketRegime(
            regime, confidence, transition_probability,
            tuple(drivers), decision_time_ms)
