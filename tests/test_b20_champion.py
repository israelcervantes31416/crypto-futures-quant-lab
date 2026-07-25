from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from b20bot.champion import (
    ChampionError, ChampionRegistry, DriftDetector, ModelCard)
from b20bot.storage import B20Store, CriticalEvidence


class TestChampionChallenger(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.store = B20Store(self.root / "state.sqlite3")
        self.registry = ChampionRegistry(
            self.store, CriticalEvidence(self.root),
            minimum_observations=20,
            maximum_calibration_error=0.10,
            now_ms=lambda: 1_800_000_000_000)
        self.registry.register_champion(ModelCard(
            "champion", "1", "CHAMPION", True, ("momentum",),
            observations=100, net_return=0.01, max_drawdown=0.08,
            calibration_error=0.08,
            regime_returns={"RANGE": 0.01, "EXPANSION": 0.02}))

    def tearDown(self):
        self.store.close()
        self.temporary.cleanup()

    def test_gate_human_promotion_and_rollback(self):
        self.registry.register_challenger(ModelCard(
            "challenger", "1", "SHADOW_CHALLENGER", False,
            ("microstructure",), observations=30, net_return=0.03,
            max_drawdown=0.05, calibration_error=0.05,
            regime_returns={"RANGE": 0.01, "EXPANSION": 0.02}))
        self.assertEqual(
            self.registry.promotion_gate("challenger")["status"], "PASS")
        with self.assertRaises(ChampionError):
            self.registry.promote("challenger", "automatic")
        self.registry.promote(
            "challenger",
            "USER_AUTHORIZED_B20_PROMOTION:challenger")
        self.assertEqual(self.registry.champion_id, "challenger")
        restored = self.registry.rollback_operational(
            "OPERATIONAL_VIOLATION")
        self.assertEqual(restored, "champion")
        self.assertEqual(self.registry.champion_id, "champion")

    def test_single_loss_cannot_promote_challenger(self):
        self.registry.register_challenger(ModelCard(
            "weak", "1", "SHADOW_CHALLENGER", False, ("flow",),
            observations=1, net_return=0.02, max_drawdown=0.01,
            calibration_error=0.01,
            regime_returns={"RANGE": 0.02}))
        gate = self.registry.promotion_gate("weak")
        self.assertEqual(gate["status"], "FAIL")
        self.assertFalse(gate["checks"]["activity"])
        self.assertFalse(gate["checks"]["regime_stability"])

    def test_drift_requires_reference_and_recent_windows(self):
        detector = DriftDetector(
            reference_size=20, recent_size=20,
            mean_shift_threshold=2.0)
        for _ in range(20):
            detector.update(0.0)
        self.assertFalse(detector.status()["drift"])
        for _ in range(20):
            detector.update(1.0)
        status = detector.status()
        self.assertTrue(status["drift"])
        self.assertEqual(status["reason"], "MEAN_SHIFT")


if __name__ == "__main__":
    unittest.main()
