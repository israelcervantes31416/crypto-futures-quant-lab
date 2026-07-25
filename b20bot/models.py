"""Probabilistic hierarchy: benchmark, tabular, calibration and uncertainty."""
from __future__ import annotations

import math
from collections import deque

import numpy as np

from .types import (
    AlphaSignal, FeatureSnapshot, ProbabilisticForecast)


def _sigmoid(value):
    value = np.clip(value, -35.0, 35.0)
    return 1.0 / (1.0 + np.exp(-value))


class OnlineLogisticRidge:
    """Deterministic online logistic benchmark with explicit L2 shrinkage."""
    def __init__(self, dimensions: int, *, learning_rate=0.03,
                 l2=0.001) -> None:
        self.weights = np.zeros(int(dimensions), dtype=float)
        self.bias = 0.0
        self.learning_rate = float(learning_rate)
        self.l2 = float(l2)
        self.observations = 0

    def predict_proba(self, x) -> float:
        vector = np.asarray(x, dtype=float)
        return float(_sigmoid(vector @ self.weights + self.bias))

    def update(self, x, target: int) -> float:
        vector = np.asarray(x, dtype=float)
        probability = self.predict_proba(vector)
        error = probability - int(target)
        self.weights -= self.learning_rate * (
            error * vector + self.l2 * self.weights)
        self.bias -= self.learning_rate * error
        self.observations += 1
        return probability


class GradientBoostedStumps:
    """Small deterministic tabular model; no external ML service or binary."""
    def __init__(self, *, estimators=16, learning_rate=0.10) -> None:
        self.estimators = int(estimators)
        self.learning_rate = float(learning_rate)
        self.base = 0.0
        self.stumps: list[tuple[int, float, float, float]] = []

    def fit(self, x, y) -> "GradientBoostedStumps":
        matrix = np.asarray(x, dtype=float)
        target = np.asarray(y, dtype=float)
        if matrix.ndim != 2 or len(target) != len(matrix) or len(target) < 2:
            raise ValueError("tabular fit requires at least two aligned rows")
        clipped_mean = np.clip(target.mean(), 1e-6, 1 - 1e-6)
        self.base = float(math.log(clipped_mean / (1 - clipped_mean)))
        logits = np.full(len(target), self.base)
        self.stumps = []
        for _ in range(self.estimators):
            residual = target - _sigmoid(logits)
            best = None
            for feature in range(matrix.shape[1]):
                values = matrix[:, feature]
                threshold = float(np.median(values))
                left = values <= threshold
                right = ~left
                if not left.any() or not right.any():
                    continue
                left_value = float(residual[left].mean())
                right_value = float(residual[right].mean())
                prediction = np.where(left, left_value, right_value)
                loss = float(np.mean((residual - prediction) ** 2))
                candidate = (
                    loss, feature, threshold, left_value, right_value)
                if best is None or candidate < best:
                    best = candidate
            if best is None:
                break
            _, feature, threshold, left_value, right_value = best
            self.stumps.append(
                (feature, threshold, left_value, right_value))
            logits += self.learning_rate * np.where(
                matrix[:, feature] <= threshold, left_value, right_value)
        return self

    def predict_proba(self, x) -> np.ndarray:
        matrix = np.asarray(x, dtype=float)
        if matrix.ndim == 1:
            matrix = matrix[None, :]
        logits = np.full(len(matrix), self.base)
        for feature, threshold, left, right in self.stumps:
            logits += self.learning_rate * np.where(
                matrix[:, feature] <= threshold, left, right)
        return _sigmoid(logits)


class OnlineIsotonicBins:
    """Monotone empirical calibration over fixed probability bins."""
    def __init__(self, bins=10) -> None:
        self.bins = int(bins)
        self.positives = np.zeros(self.bins, dtype=float)
        self.counts = np.zeros(self.bins, dtype=float)

    def update(self, probability: float, target: int) -> None:
        index = min(self.bins - 1, max(
            0, int(float(probability) * self.bins)))
        self.positives[index] += int(target)
        self.counts[index] += 1

    def calibrate(self, probability: float) -> float:
        raw = np.divide(
            self.positives + 1.0, self.counts + 2.0)
        monotone = np.maximum.accumulate(raw)
        index = min(self.bins - 1, max(
            0, int(float(probability) * self.bins)))
        return float(monotone[index])

    @property
    def observations(self) -> int:
        return int(self.counts.sum())


class RollingConformal:
    def __init__(self, *, alpha=0.10, maximum=5_000) -> None:
        self.alpha = float(alpha)
        self.residuals = deque(maxlen=int(maximum))

    def update(self, prediction: float, observed: float) -> None:
        self.residuals.append(abs(float(observed) - float(prediction)))

    def radius(self, fallback=0.02) -> float:
        if len(self.residuals) < 20:
            return float(fallback)
        return float(np.quantile(
            np.asarray(self.residuals),
            min(1.0, (1 - self.alpha) * (len(self.residuals) + 1)
                / len(self.residuals))))


class SequentialEWMAChallenger:
    """State-space-like sequential forecast; always shadow at launch."""
    role = "SHADOW_CHALLENGER"

    def __init__(self, decay=0.95) -> None:
        self.decay = float(decay)
        self.level: dict[str, float] = {}
        self.variance: dict[str, float] = {}

    def update(self, symbol: str, observed_return: float) -> None:
        prior = self.level.get(symbol, 0.0)
        innovation = float(observed_return) - prior
        self.level[symbol] = (
            self.decay * prior + (1 - self.decay) * observed_return)
        self.variance[symbol] = (
            self.decay * self.variance.get(symbol, 0.0)
            + (1 - self.decay) * innovation ** 2)

    def forecast(self, symbol: str) -> tuple[float, float]:
        return self.level.get(symbol, 0.0), math.sqrt(
            max(self.variance.get(symbol, 0.0), 0.0))


class ProbabilisticEstimator:
    """Cost-aware forecast facade; champion starts from supported components."""
    FEATURE_KEYS = (
        "return_15m", "return_60m", "return_240m",
        "realized_volatility", "relative_volume", "spread",
        "funding", "basis_premium", "open_interest_change",
        "order_flow_imbalance", "dynamic_beta")

    def __init__(self, *, fee_maker=0.0002, fee_taker=0.0005,
                 minimum_calibration=100) -> None:
        self.long_model = OnlineLogisticRidge(len(self.FEATURE_KEYS) + 1)
        self.short_model = OnlineLogisticRidge(len(self.FEATURE_KEYS) + 1)
        self.long_calibration = OnlineIsotonicBins()
        self.short_calibration = OnlineIsotonicBins()
        self.conformal = RollingConformal()
        self.sequential = SequentialEWMAChallenger()
        self.fee_maker = float(fee_maker)
        self.fee_taker = float(fee_taker)
        self.minimum_calibration = int(minimum_calibration)

    def vector(self, snapshot: FeatureSnapshot,
               aggregate_score: float) -> np.ndarray:
        return np.asarray([
            snapshot.values.get(key, 0.0) for key in self.FEATURE_KEYS
        ] + [float(aggregate_score)], dtype=float)

    def forecast(self, symbol: str, snapshot: FeatureSnapshot,
                 signals: list[AlphaSignal], aggregate_score: float,
                 decision_time_ms: int, *, horizon_minutes=240,
                 execution_style="TAKER") -> ProbabilisticForecast:
        vector = self.vector(snapshot, aggregate_score)
        raw_long = self.long_model.predict_proba(vector)
        raw_short = self.short_model.predict_proba(-vector)
        if self.long_calibration.observations >= self.minimum_calibration:
            p_long = self.long_calibration.calibrate(raw_long)
            p_short = self.short_calibration.calibrate(raw_short)
            model_id = "ONLINE_LOGISTIC_RIDGE_CALIBRATED"
        else:
            p_long, p_short = raw_long, raw_short
            model_id = "ONLINE_LOGISTIC_RIDGE_WARMUP"
        total = p_long + p_short
        if total > 0.95:
            p_long *= 0.95 / total
            p_short *= 0.95 / total
        p_abstain = max(0.05, 1.0 - p_long - p_short)
        volatility = max(
            snapshot.values.get("realized_volatility", 0.0), 1e-6)
        expected_gross = aggregate_score * volatility * 0.5
        spread = max(snapshot.values.get("spread", 0.0), 0.0)
        depth = max(snapshot.values.get("depth", 0.0), 0.0)
        slippage = spread * 0.5 + min(0.001, 1 / max(depth, 1) * 0.0001)
        fee = self.fee_maker if execution_style == "MAKER" else self.fee_taker
        funding = snapshot.values.get("funding", 0.0) * (
            horizon_minutes / 480)
        signed_funding = math.copysign(
            abs(funding), expected_gross) if expected_gross else 0.0
        expected_net = expected_gross - fee - spread - slippage - signed_funding
        radius = self.conformal.radius(fallback=2 * volatility)
        uncertainty = min(1.0, radius / max(volatility, 1e-6))
        confidence = max(p_long, p_short) * (1 - 0.5 * uncertainty)
        return ProbabilisticForecast(
            symbol=symbol, horizon_minutes=horizon_minutes,
            p_long_net=float(p_long), p_short_net=float(p_short),
            p_abstain=float(p_abstain),
            expected_gross_return=float(expected_gross),
            expected_fee=fee, expected_spread=spread,
            expected_slippage=slippage, expected_funding=signed_funding,
            expected_net_return=float(expected_net),
            adverse_percentile=float(expected_net - radius),
            expected_shortfall=float(max(0.0, -expected_net + radius)),
            calibrated_confidence=float(confidence),
            uncertainty=float(uncertainty),
            valid_until_ms=int(
                decision_time_ms + horizon_minutes * 60_000),
            model_id=model_id,
            evidence_label=snapshot.evidence_label)

    def update(self, snapshot: FeatureSnapshot, aggregate_score: float,
               observed_net_return: float) -> None:
        vector = self.vector(snapshot, aggregate_score)
        long_target = int(observed_net_return > 0)
        short_target = int(observed_net_return < 0)
        long_probability = self.long_model.update(vector, long_target)
        short_probability = self.short_model.update(-vector, short_target)
        self.long_calibration.update(long_probability, long_target)
        self.short_calibration.update(short_probability, short_target)
        self.conformal.update(
            aggregate_score
            * max(snapshot.values.get("realized_volatility", 0.0), 1e-6),
            observed_net_return)
        self.sequential.update(snapshot.symbol, observed_net_return)
