"""Frozen champion, shadow challengers, drift, promotion gates and rollback."""
from __future__ import annotations

import math
import statistics
import time
from collections import deque
from dataclasses import asdict, dataclass, field

from .storage import B20Store, CriticalEvidence


class ChampionError(RuntimeError):
    pass


@dataclass
class ModelCard:
    model_id: str
    version: str
    role: str
    frozen: bool
    features: tuple[str, ...]
    observations: int = 0
    net_return: float = 0.0
    max_drawdown: float = 0.0
    calibration_error: float = 1.0
    regime_returns: dict[str, float] = field(default_factory=dict)
    operational_violations: int = 0
    reconciliation_integrity: bool = True
    promoted_ms: int | None = None


class DriftDetector:
    def __init__(self, *, reference_size=200, recent_size=50,
                 mean_shift_threshold=2.0) -> None:
        self.reference = deque(maxlen=int(reference_size))
        self.recent = deque(maxlen=int(recent_size))
        self.mean_shift_threshold = float(mean_shift_threshold)

    def update(self, value: float) -> None:
        value = float(value)
        if len(self.reference) < self.reference.maxlen:
            self.reference.append(value)
        else:
            self.recent.append(value)

    def status(self) -> dict:
        if len(self.reference) < 20 or len(self.recent) < 20:
            return {
                "drift": False, "score": 0.0,
                "reason": "INSUFFICIENT_OBSERVATIONS"}
        reference_mean = statistics.fmean(self.reference)
        recent_mean = statistics.fmean(self.recent)
        reference_std = statistics.pstdev(self.reference)
        score = abs(recent_mean - reference_mean) / max(
            reference_std, 1e-9)
        return {
            "drift": score >= self.mean_shift_threshold,
            "score": score,
            "reference_mean": reference_mean,
            "recent_mean": recent_mean,
            "reason": (
                "MEAN_SHIFT" if score >= self.mean_shift_threshold
                else "STABLE")}


class ChampionRegistry:
    def __init__(self, store: B20Store, evidence: CriticalEvidence,
                 *, minimum_observations=200,
                 maximum_calibration_error=0.10,
                 now_ms=None) -> None:
        self.store = store
        self.evidence = evidence
        self.minimum_observations = int(minimum_observations)
        self.maximum_calibration_error = float(
            maximum_calibration_error)
        self.now_ms = now_ms or (
            lambda: time.time_ns() // 1_000_000)
        self.cards: dict[str, ModelCard] = {}
        self.champion_id: str | None = None
        self.history: list[str] = []
        self.drift = DriftDetector()

    def register_champion(self, card: ModelCard) -> None:
        if not card.frozen or card.role != "CHAMPION":
            raise ChampionError("champion must be frozen")
        if self.champion_id is not None:
            raise ChampionError("champion already registered")
        self.cards[card.model_id] = card
        self.champion_id = card.model_id
        self._persist(card)
        self.evidence.append("CHAMPION_REGISTERED", asdict(card))

    def register_challenger(self, card: ModelCard) -> None:
        if card.role != "SHADOW_CHALLENGER":
            raise ChampionError("challenger must start shadow-only")
        self.cards[card.model_id] = card
        self._persist(card)
        self.evidence.append("CHALLENGER_REGISTERED", asdict(card))

    def promotion_gate(self, challenger_id: str) -> dict:
        if self.champion_id is None:
            raise ChampionError("no champion")
        challenger = self.cards[challenger_id]
        champion = self.cards[self.champion_id]
        stable_regimes = (
            len(challenger.regime_returns) >= 2
            and sum(value > 0 for value in
                    challenger.regime_returns.values()) >= 2)
        checks = {
            "activity": (
                challenger.observations >= self.minimum_observations),
            "net_after_costs": (
                challenger.net_return > champion.net_return),
            "drawdown_not_worse": (
                challenger.max_drawdown <= champion.max_drawdown),
            "regime_stability": stable_regimes,
            "calibration": (
                challenger.calibration_error
                <= self.maximum_calibration_error),
            "zero_operational_violations": (
                challenger.operational_violations == 0),
            "reconciliation_integrity": (
                challenger.reconciliation_integrity),
        }
        return {
            "status": "PASS" if all(checks.values()) else "FAIL",
            "checks": checks, "champion_id": self.champion_id,
            "challenger_id": challenger_id,
        }

    def promote(self, challenger_id: str,
                human_authorization: str) -> dict:
        expected = f"USER_AUTHORIZED_B20_PROMOTION:{challenger_id}"
        if human_authorization != expected:
            raise ChampionError("human promotion authorization absent")
        gate = self.promotion_gate(challenger_id)
        if gate["status"] != "PASS":
            raise ChampionError("challenger promotion gate failed")
        previous = self.cards[self.champion_id]
        challenger = self.cards[challenger_id]
        self.history.append(previous.model_id)
        previous.role = "ROLLED_BACK_CHAMPION"
        challenger.role = "CHAMPION"
        challenger.frozen = True
        challenger.promoted_ms = self.now_ms()
        self.champion_id = challenger_id
        self._persist(previous)
        self._persist(challenger)
        self.evidence.append("CHAMPION_PROMOTED", {
            "previous": previous.model_id, "current": challenger_id,
            "gate": gate, "authorized": True})
        return gate

    def rollback_operational(self, reason: str) -> str:
        if not self.history or self.champion_id is None:
            raise ChampionError("no rollback target")
        failed = self.cards[self.champion_id]
        target_id = self.history.pop()
        target = self.cards[target_id]
        failed.role = "ROLLED_BACK_CHALLENGER"
        target.role = "CHAMPION"
        target.frozen = True
        self.champion_id = target_id
        self._persist(failed)
        self._persist(target)
        self.evidence.append("CHAMPION_ROLLBACK", {
            "failed": failed.model_id, "restored": target_id,
            "reason": str(reason)})
        return target_id

    def _persist(self, card: ModelCard) -> None:
        payload = asdict(card)
        with self.store.transaction() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO model_registry
                (model_id,role,version,frozen,payload_json,updated_ms)
                VALUES (?,?,?,?,?,?)""",
                (card.model_id, card.role, card.version,
                 int(card.frozen),
                 __import__("json").dumps(
                     payload, sort_keys=True, separators=(",", ":")),
                 int(self.now_ms())))

    def status(self) -> dict:
        return {
            "champion_id": self.champion_id,
            "challengers": sorted(
                card.model_id for card in self.cards.values()
                if "CHALLENGER" in card.role),
            "models": {
                model_id: asdict(card)
                for model_id, card in self.cards.items()},
            "drift": self.drift.status(),
        }
