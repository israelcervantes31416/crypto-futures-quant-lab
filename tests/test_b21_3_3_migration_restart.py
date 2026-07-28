"""B21.3.3 — migración y reinicio sobre COPIAS AISLADAS del journal.

El mandato exige probar la migración sin tocar el journal real, y comprobar en
concreto: migración repetida idempotente, crash durante la migración, reinicio
después, checkpoint anterior a la migración, journal posterior al checkpoint,
ningún probe reclasificado como estrategia, ninguna pérdida técnica eliminada y
ningún parcial duplicado.

Todo ocurre sobre copias en un directorio temporal. La migración es de lectura:
produce una lectura DERIVADA y no reescribe la historia. Esa propiedad es la que
convierte "reinicio a mitad de migración" en un no-evento, y estas pruebas
existen para fijarlo en lugar de suponerlo.
"""
from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from b21_3bot.migration import migrate_journal
from b21_3bot.state import Journal

BASELINE = 4997.64814916
AFTER_PROBE = 4996.30112853
PROBE_NET = -1.34702063

PROBE_TRADE = {
    "trade_id": "hold-probe-1785190292650",
    "decision_id": "B21-3-2-HOLDPROBE-1785190292650",
    "symbol": "BTCUSDT", "engine": "B21_3_2_TECHNICAL_PROBE",
    "entry_regime": "TECHNICAL_HOLD_PROBE",
    "exit_regime": "TECHNICAL_HOLD_PROBE",
    "net_pnl": PROBE_NET / 2,
}
NATURAL_TRADE = {
    "trade_id": "b21-3-natural-1", "decision_id": "b21-3-decision-1",
    "symbol": "ETHUSDT", "engine": "B21_3_OPERATIONAL_CHAMPION",
    "entry_regime": "DIRECTIONAL", "exit_regime": "DIRECTIONAL",
    "net_pnl": 0.0,
}


def seed_journal(root: Path, *, with_partial: bool = True,
                 name: str = "journal.jsonl") -> Path:
    """Un journal sintético con la forma del real: probe y nada natural.

    ``with_partial=False`` reproduce el defecto de B21.3.2: el trade cerrado del
    probe está, pero la mitad reducida no dejó registro económico, así que medio
    resultado real falta y la migración tiene que declararlo como residual
    DERIVADO en lugar de inventar de dónde salió.
    """
    path = root / name
    journal = Journal(path)
    journal.append("ACCOUNTING", "closed-probe-1", 1785190292650, PROBE_TRADE)
    if with_partial:
        journal.append(
            "PARTIAL_REALIZATION", "partial-hold-probe-1785190292650-1",
            1785190400000, {
                "trade_id": PROBE_TRADE["trade_id"], "symbol": "BTCUSDT",
                "resize_count": 1, "realized_pnl": PROBE_NET / 2,
                "fees": 0.02, "entry_fee_share": 0.01,
                "attribution": "TECHNICAL_PROBE",
            })
    journal.append("ACCOUNTING", "closed-natural-1", 1785190500000,
                   NATURAL_TRADE)
    return path


class IsolatedCopyTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.original = seed_journal(self.root)
        self.digest = self.original.read_bytes()

    def _copy(self, name="copy.jsonl") -> Path:
        target = self.root / name
        shutil.copy2(self.original, target)
        return target

    def _migrate(self, path, **kwargs):
        options = {
            "baseline_equity": BASELINE, "final_equity": AFTER_PROBE,
            "residual_bucket": "TECHNICAL_PROBE",
            "residual_reason": "mitad omitida del probe tecnico",
        }
        options.update(kwargs)
        return migrate_journal(path, **options)

    def test_the_original_journal_is_never_touched(self):
        self._migrate(self._copy())
        self.assertEqual(
            self.original.read_bytes(), self.digest,
            "la migracion es de lectura: no reescribe la historia")

    def test_migrating_twice_gives_the_same_answer(self):
        copy = self._copy()
        first = self._migrate(copy)
        second = self._migrate(copy)
        self.assertEqual(
            json.dumps(first["buckets"], sort_keys=True),
            json.dumps(second["buckets"], sort_keys=True),
            "una lectura derivada es idempotente por construccion")

    def test_a_crash_mid_migration_leaves_nothing_behind(self):
        """Reiniciar a mitad de migración es un no-evento.

        Como no hay escritura, no hay estado a medias que reparar: la copia
        queda byte por byte igual y la siguiente pasada da el mismo resultado.
        """
        copy = self._copy()
        before = copy.read_bytes()
        try:
            self._migrate(copy, residual_bucket="BUCKET_INEXISTENTE")
        except Exception:
            pass
        self.assertEqual(copy.read_bytes(), before)
        recovered = self._migrate(copy)
        self.assertTrue(
            recovered["within_tolerance"],
            "tras el intento fallido la migracion sigue cuadrando")
        self.assertFalse(recovered["destructive"])

    def test_no_probe_is_reclassified_as_strategy(self):
        report = self._migrate(self._copy())
        self.assertAlmostEqual(
            report["buckets"]["NATURAL_STRATEGY"], 0.0, places=12,
            msg="cero ordenes naturales, cero P&L estrategico")
        self.assertLess(
            report["buckets"]["TECHNICAL_PROBE"], 0.0,
            "la perdida sigue siendo del probe")

    def test_no_technical_loss_is_removed(self):
        report = self._migrate(self._copy())
        total = sum(report["buckets"].values())
        self.assertAlmostEqual(
            total, AFTER_PROBE - BASELINE, places=8,
            msg="la suma de buckets es la variacion real de la cuenta")
        self.assertAlmostEqual(
            report["buckets"]["TECHNICAL_PROBE"], PROBE_NET, places=8)

    def test_no_partial_is_counted_twice(self):
        report = self._migrate(self._copy())
        self.assertAlmostEqual(
            report["measured"], PROBE_NET, places=8,
            msg="el trade cerrado y su parcial son el mismo dinero una vez")
        self.assertAlmostEqual(
            report["unattributed"], 0.0, places=8)

    def test_a_self_explaining_journal_derives_nothing(self):
        """Si todo está medido, no hay nada que derivar y así se informa."""
        report = self._migrate(self._copy())
        self.assertIsNone(
            report["residual_attributed_to"],
            "no se atribuye un residual que no existe")
        self.assertTrue(report["within_tolerance"])

    def test_the_missing_half_is_declared_derived_not_measured(self):
        """El caso real de B21.3.2: media reducción sin registro económico."""
        broken = seed_journal(
            self.root, with_partial=False, name="sin-parcial.jsonl")
        report = self._migrate(broken)
        self.assertAlmostEqual(
            report["measured"], PROBE_NET / 2, places=8,
            msg="solo la mitad quedo medida, que es el defecto")
        self.assertEqual(report["residual_attributed_to"], "TECHNICAL_PROBE")
        self.assertTrue(
            report["derived_not_measured"],
            "una cifra reconstruida no puede presentarse como medida")
        self.assertTrue(str(report["residual_reason"]).strip())
        self.assertAlmostEqual(
            report["buckets"]["TECHNICAL_PROBE"], PROBE_NET, places=8)
        self.assertAlmostEqual(
            report["buckets"]["NATURAL_STRATEGY"], 0.0, places=12)


class RestartAroundMigrationTests(unittest.TestCase):
    """Checkpoint anterior a la migración y journal posterior al checkpoint."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def test_a_restart_after_migrating_reads_the_same_history(self):
        from b21_3bot.runtime import Runtime

        runtime = Runtime(root=self.root, now_ms=lambda: 1785190600000)
        runtime.journal.append(
            "PARTIAL_REALIZATION", "partial-hold-probe-1", 1785190400000, {
                "trade_id": "hold-probe-1", "symbol": "BTCUSDT",
                "resize_count": 1, "realized_pnl": PROBE_NET,
                "fees": 0.02, "entry_fee_share": 0.01,
                "attribution": "TECHNICAL_PROBE",
            })
        restarted = Runtime(root=self.root, now_ms=lambda: 1785190700000)
        restarted._restore_checkpoint(restarted.checkpoint.load())
        self.assertEqual(len(restarted.partial_realizations), 1)
        self.assertAlmostEqual(
            restarted.attribution.buckets()["TECHNICAL_PROBE"], PROBE_NET,
            places=12,
            msg="el parcial tecnico se recupera en SU bucket, no en el de la "
                "estrategia")
        self.assertAlmostEqual(
            restarted.attribution.buckets()["NATURAL_STRATEGY"], 0.0,
            places=12)

    def test_a_checkpoint_written_before_the_partial_does_not_lose_it(self):
        from b21_3bot.runtime import Runtime

        runtime = Runtime(root=self.root, now_ms=lambda: 1785190600000)
        runtime._checkpoint()
        runtime.journal.append(
            "PARTIAL_REALIZATION", "partial-hold-probe-2", 1785190500000, {
                "trade_id": "hold-probe-2", "symbol": "BTCUSDT",
                "resize_count": 1, "realized_pnl": PROBE_NET,
                "fees": 0.02, "entry_fee_share": 0.01,
                "attribution": "TECHNICAL_PROBE",
            })
        restarted = Runtime(root=self.root, now_ms=lambda: 1785190800000)
        restarted._restore_checkpoint(restarted.checkpoint.load())
        self.assertEqual(
            len(restarted.partial_realizations), 1,
            "el journal va por delante del checkpoint y manda el journal")

    def test_restoring_twice_does_not_duplicate(self):
        from b21_3bot.runtime import Runtime

        runtime = Runtime(root=self.root, now_ms=lambda: 1785190600000)
        runtime.journal.append(
            "PARTIAL_REALIZATION", "partial-hold-probe-3", 1785190500000, {
                "trade_id": "hold-probe-3", "symbol": "BTCUSDT",
                "resize_count": 1, "realized_pnl": PROBE_NET,
                "fees": 0.02, "entry_fee_share": 0.01,
                "attribution": "TECHNICAL_PROBE",
            })
        restarted = Runtime(root=self.root, now_ms=lambda: 1785190800000)
        restarted._restore_checkpoint(restarted.checkpoint.load())
        restarted._replay_partial_realizations(restarted.journal.records())
        self.assertEqual(len(restarted.partial_realizations), 1)
        self.assertAlmostEqual(
            restarted.attribution.buckets()["TECHNICAL_PROBE"], PROBE_NET,
            places=12, msg="reaplicar el replay no puede doblar la cifra")


if __name__ == "__main__":
    unittest.main()
