"""Baseline decision rule: fixed-weight signed score with a monotone threshold.

The preregistration allows exactly this much model: two z-scored features, equal
frozen weights, one threshold per declared variant, explicit abstention.  No
router, no mixture, no fitted hyperparameter.  The z-scores are causal by
construction: each event updates the running moments only *after* its own score
is computed, so a decision can never use its own outcome or its own moment.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from datetime import datetime

from .contracts import Contracts, B27ContractError
from .features import FeatureVector

#: Frozen score weights, keyed by feature name.
SCORE_WEIGHTS = {"order_flow_imbalance": 0.5, "pressure_to_capacity": 0.5}


@dataclass
class RunningMoments:
    """Expanding count/mean/M2, Welford, deterministic in float64."""

    count: int = 0
    mean: float = 0.0
    m2: float = 0.0

    def z(self, value: float) -> float | None:
        if self.count < 2:
            return None
        variance = self.m2 / (self.count - 1)
        if variance <= 0.0:
            return None
        return (value - self.mean) / math.sqrt(variance)

    def update(self, value: float) -> None:
        self.count += 1
        delta = value - self.mean
        self.mean += delta / self.count
        self.m2 += delta * (value - self.mean)


@dataclass
class CausalNormalizer:
    """Per symbol and feature expanding z-scores, updated after scoring."""

    warmup_minimum_events: int
    state: dict[tuple[str, str], RunningMoments] = field(default_factory=dict)

    def _moments(self, symbol: str, feature: str) -> RunningMoments:
        return self.state.setdefault((symbol, feature), RunningMoments())

    def observed(self, symbol: str) -> int:
        counts = [
            moments.count
            for (owner, _feature), moments in self.state.items()
            if owner == symbol
        ]
        return min(counts) if counts else 0

    def z_scores(self, vector: FeatureVector) -> dict[str, float] | None:
        scores: dict[str, float] = {}
        for feature in sorted(SCORE_WEIGHTS):
            if feature not in vector.values:
                return None
            value = self._moments(vector.symbol, feature).z(vector.values[feature])
            if value is None:
                return None
            scores[feature] = value
        return scores

    def update(self, vector: FeatureVector) -> None:
        for feature in sorted(SCORE_WEIGHTS):
            if feature in vector.values:
                self._moments(vector.symbol, feature).update(vector.values[feature])


@dataclass(frozen=True)
class Decision:
    decision_id: str
    variant_id: str
    symbol: str
    boundary_utc: str
    decision_utc: str
    action: str
    score: float | None
    threshold: float
    abstention_reason: str | None
    features: dict[str, float]
    z_scores: dict[str, float]
    missing_features: tuple[str, ...]
    preregistration_sha256: str

    def as_row(self) -> dict:
        return {
            "schema": "b27-shadow-decision-v1",
            "decision_id": self.decision_id,
            "variant_id": self.variant_id,
            "symbol": self.symbol,
            "boundary_utc": self.boundary_utc,
            "decision_utc": self.decision_utc,
            "action": self.action,
            "score": self.score,
            "threshold": self.threshold,
            "abstention_reason": self.abstention_reason,
            "features": {key: self.features[key] for key in sorted(self.features)},
            "z_scores": {key: self.z_scores[key] for key in sorted(self.z_scores)},
            "missing_features": list(self.missing_features),
            "preregistration_sha256": self.preregistration_sha256,
            "orders_transmitted": 0,
            "authenticated_calls": 0,
        }


def decision_id(
    variant_id: str, symbol: str, boundary: datetime, features: dict[str, float]
) -> str:
    """Deterministic identity: same inputs always produce the same id."""
    material = json.dumps(
        {
            "variant_id": variant_id,
            "symbol": symbol,
            "boundary_utc": boundary.isoformat(),
            "features": {key: repr(features[key]) for key in sorted(features)},
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.blake2b(material.encode("utf-8"), digest_size=16).hexdigest()


def decide(
    vector: FeatureVector,
    contracts: Contracts,
    normalizer: CausalNormalizer,
    *,
    variant_id: str | None = None,
    update_normalizer: bool = True,
) -> Decision:
    """One decision for one boundary, symbol and variant."""
    variant = variant_id or contracts.decision.primary_variant_id
    threshold = contracts.decision.threshold_for(variant)
    boundary = vector.boundary
    decision_time = boundary.timestamp() + contracts.decision.publication_delay_ms / 1000.0
    decision_utc = datetime.fromtimestamp(decision_time, tz=boundary.tzinfo).isoformat()
    identity = decision_id(variant, vector.symbol, boundary, vector.values)

    def build(action: str, score: float | None, reason: str | None, zs: dict[str, float]) -> Decision:
        return Decision(
            decision_id=identity,
            variant_id=variant,
            symbol=vector.symbol,
            boundary_utc=boundary.isoformat(),
            decision_utc=decision_utc,
            action=action,
            score=score,
            threshold=threshold,
            abstention_reason=reason,
            features=dict(vector.values),
            z_scores=zs,
            missing_features=vector.missing,
            preregistration_sha256=contracts.preregistration_sha256,
        )

    if not vector.usable:
        return build("FLAT", None, vector.abstention_reason, {})

    z_scores = normalizer.z_scores(vector)
    observed = normalizer.observed(vector.symbol)
    if z_scores is None or observed < contracts.decision.warmup_minimum_events:
        if update_normalizer:
            normalizer.update(vector)
        return build("FLAT", None, "WARMUP_INCOMPLETE", z_scores or {})

    score = sum(SCORE_WEIGHTS[name] * z_scores[name] for name in sorted(SCORE_WEIGHTS))
    if update_normalizer:
        normalizer.update(vector)
    if score >= threshold:
        return build("LONG", score, None, z_scores)
    if score <= -threshold:
        return build("SHORT", score, None, z_scores)
    return build("FLAT", score, "SCORE_BELOW_THRESHOLD", z_scores)


def verify_weights() -> None:
    total = sum(SCORE_WEIGHTS.values())
    if abs(total - 1.0) > 1e-12:
        raise B27ContractError(f"score weights must sum to one, got {total}")
