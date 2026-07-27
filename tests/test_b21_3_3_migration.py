"""B21.3.3 — migración no destructiva y clasificación retroactiva.

La regla dura del mandato es que no se borra ni se edita la historia para hacer
cuadrar cifras. Estas pruebas comprueban que la migración produce una lectura
**derivada** del journal existente, que la clasificación retroactiva reconoce el
material técnico por su propia evidencia interna, y que el residuo sólo puede
atribuirse con un motivo explícito y marcado como derivado.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from b21_3bot.accounting import AccountingError, classify_attribution
from b21_3bot.migration import classify_record, migrate_journal, read_journal

BASELINE = 4997.64814916
FINAL = 4996.30112853
BOOKED_HALF = -0.67326566
OMITTED_HALF = -0.67375497
FULL_PROBE_LOSS = -1.34702063


def journal_line(sequence, kind, event_id, payload):
    return json.dumps({
        "schema": "b21-3-journal-v2", "system_id": "test",
        "sequence": sequence, "previous_hash": "0" * 64, "kind": kind,
        "event_id": event_id, "timestamp_ms": 1785190000000 + sequence,
        "payload": payload, "record_hash": "0" * 64})


def write_journal(directory: Path, rows) -> Path:
    path = directory / "journal.jsonl"
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


def probe_accounting(sequence, *, quantity, net_pnl):
    return journal_line(
        sequence, "ACCOUNTING", f"close-hold-probe-{sequence}", {
            "trade_id": f"hold-probe-{sequence}",
            "engine": "B21_3_2_TECHNICAL_PROBE",
            "entry_regime": "TECHNICAL_HOLD_PROBE",
            "quantity": quantity, "net_pnl": net_pnl, "fees": 0.06})


class RetroactiveClassificationTests(unittest.TestCase):
    def test_the_probe_is_recognised_by_engine(self):
        self.assertEqual(
            classify_attribution(engine="B21_3_2_TECHNICAL_PROBE"),
            "TECHNICAL_PROBE")

    def test_the_probe_is_recognised_by_regime(self):
        self.assertEqual(
            classify_attribution(regime="TECHNICAL_HOLD_PROBE"),
            "TECHNICAL_PROBE")

    def test_the_probe_is_recognised_by_identifier(self):
        self.assertEqual(
            classify_attribution(trade_id="hold-probe-1785190292650"),
            "TECHNICAL_PROBE")
        self.assertEqual(
            classify_attribution(decision_id="B21-3-2-HOLDPROBE-1785"),
            "TECHNICAL_PROBE")

    def test_remediation_is_its_own_bucket(self):
        self.assertEqual(
            classify_attribution(
                decision_id="B21-3-2-HOLDPROBE-REMEDIATION-1785"),
            "REMEDIATION")

    def test_a_natural_trade_stays_strategic(self):
        self.assertEqual(
            classify_attribution(
                engine="B21_3_OPERATIONAL_CHAMPION", regime="DIRECTIONAL",
                trade_id="b21-3-trade-1", decision_id="b21-3-decision-1"),
            "NATURAL_STRATEGY")

    def test_ambiguity_resolves_towards_technical(self):
        """Equivocarse hacia lo técnico deja limpia la estrategia; al revés no."""
        self.assertEqual(
            classify_attribution(
                engine="B21_3_OPERATIONAL_CHAMPION",
                trade_id="hold-probe-999"),
            "TECHNICAL_PROBE")

    def test_a_record_is_classified_from_its_own_payload(self):
        record = json.loads(probe_accounting(1, quantity=0.001, net_pnl=-1.0))
        self.assertEqual(classify_record(record), "TECHNICAL_PROBE")


class NonDestructiveTests(unittest.TestCase):
    def test_the_journal_file_is_not_modified(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = write_journal(root, [
                probe_accounting(10, quantity=0.0012, net_pnl=BOOKED_HALF)])
            before = path.read_bytes()
            migrate_journal(path, baseline_equity=BASELINE, final_equity=FINAL)
            self.assertEqual(
                path.read_bytes(), before,
                "la migracion no puede tocar el journal original")

    def test_the_report_declares_itself_non_destructive(self):
        with tempfile.TemporaryDirectory() as directory:
            path = write_journal(Path(directory), [
                probe_accounting(10, quantity=0.0012, net_pnl=BOOKED_HALF)])
            report = migrate_journal(
                path, baseline_equity=BASELINE, final_equity=FINAL)
            self.assertFalse(report["destructive"])
            self.assertFalse(report["history_rewritten"])
            self.assertEqual(report["journal_records"], 1)


class WindowTests(unittest.TestCase):
    """Un baseline corresponde a un instante; sumar antes lo cuenta dos veces."""

    def _two_probes(self, directory: Path) -> Path:
        return write_journal(directory, [
            probe_accounting(5, quantity=0.0024, net_pnl=-0.19683648),
            probe_accounting(10, quantity=0.0012, net_pnl=BOOKED_HALF)])

    def test_without_a_window_an_earlier_probe_is_double_counted(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self._two_probes(Path(directory))
            report = migrate_journal(
                path, baseline_equity=BASELINE, final_equity=FINAL)
            self.assertAlmostEqual(
                report["measured"], -0.19683648 + BOOKED_HALF, places=8,
                msg="sin ventana entra el probe anterior al baseline")

    def test_the_window_isolates_the_campaign(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self._two_probes(Path(directory))
            report = migrate_journal(
                path, baseline_equity=BASELINE, final_equity=FINAL,
                from_sequence=5)
            self.assertAlmostEqual(
                report["measured"], BOOKED_HALF, places=8)
            self.assertAlmostEqual(
                report["unattributed"], OMITTED_HALF, places=6,
                msg="lo que falta es exactamente la mitad omitida")


class ResidualAttributionTests(unittest.TestCase):
    REASON = ("mitad reducida por RESIZE_DOWN cuyo precio de fill nunca se "
              "registro; la ventana no contiene ninguna orden ni fill natural")

    def _journal(self, directory: Path) -> Path:
        return write_journal(directory, [
            probe_accounting(10, quantity=0.0012, net_pnl=BOOKED_HALF)])

    def test_attributing_the_residual_requires_a_reason(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self._journal(Path(directory))
            with self.assertRaises(AccountingError):
                migrate_journal(
                    path, baseline_equity=BASELINE, final_equity=FINAL,
                    residual_bucket="TECHNICAL_PROBE")

    def test_the_full_loss_lands_in_technical_probe(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self._journal(Path(directory))
            report = migrate_journal(
                path, baseline_equity=BASELINE, final_equity=FINAL,
                residual_bucket="TECHNICAL_PROBE", residual_reason=self.REASON)
            self.assertAlmostEqual(
                report["buckets"]["TECHNICAL_PROBE"], FULL_PROBE_LOSS,
                places=8)
            self.assertAlmostEqual(
                report["buckets"]["NATURAL_STRATEGY"], 0.0, places=12)
            self.assertAlmostEqual(report["unattributed"], 0.0, places=12)
            self.assertTrue(report["within_tolerance"])

    def test_the_strategy_starts_at_zero(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self._journal(Path(directory))
            report = migrate_journal(
                path, baseline_equity=BASELINE, final_equity=FINAL,
                residual_bucket="TECHNICAL_PROBE", residual_reason=self.REASON)
            self.assertAlmostEqual(report["strategy_net"], 0.0, places=12)
            self.assertEqual(report["strategy_facts"], [])

    def test_the_derived_residual_is_marked_as_derived_not_measured(self):
        """Un importe deducido no puede presentarse como medido."""
        with tempfile.TemporaryDirectory() as directory:
            path = self._journal(Path(directory))
            report = migrate_journal(
                path, baseline_equity=BASELINE, final_equity=FINAL,
                residual_bucket="TECHNICAL_PROBE", residual_reason=self.REASON)
            derived = [f for f in report["economic_facts"]
                       if f.get("derived_not_measured")]
            self.assertEqual(len(derived), 1)
            self.assertAlmostEqual(
                derived[0]["amount"], OMITTED_HALF, places=6)
            self.assertIn("RESIZE_DOWN", derived[0]["reason"])
            self.assertEqual(report["residual_attributed_to"],
                             "TECHNICAL_PROBE")

    def test_a_residual_inside_tolerance_is_not_attributed_at_all(self):
        with tempfile.TemporaryDirectory() as directory:
            path = write_journal(Path(directory), [
                probe_accounting(10, quantity=0.0012,
                                 net_pnl=FULL_PROBE_LOSS)])
            report = migrate_journal(
                path, baseline_equity=BASELINE, final_equity=FINAL,
                residual_bucket="TECHNICAL_PROBE", residual_reason=self.REASON)
            self.assertIsNone(
                report["residual_attributed_to"],
                "sin residuo material no hay nada que deducir")
            self.assertEqual(
                [f for f in report["economic_facts"]
                 if f.get("derived_not_measured")], [])


class RealJournalTests(unittest.TestCase):
    """Contra el journal real de B21.3.2, si está disponible en esta máquina."""

    JOURNAL = Path(
        r"C:\Users\israe\TradingData\crypto-futures-quant-lab-data"
        r"\track_b\b21_3_2\journal.jsonl")

    def test_the_real_journal_reproduces_the_mandated_figures(self):
        if not self.JOURNAL.is_file():
            self.skipTest("journal real de B21.3.2 no disponible localmente")
        report = migrate_journal(
            self.JOURNAL, baseline_equity=BASELINE, final_equity=FINAL,
            from_sequence=685)
        self.assertAlmostEqual(
            report["exchange_equity_change"], FULL_PROBE_LOSS, places=8)
        self.assertAlmostEqual(report["measured"], BOOKED_HALF, places=8)
        self.assertAlmostEqual(
            report["unattributed"], OMITTED_HALF, places=6)
        self.assertAlmostEqual(report["strategy_net"], 0.0, places=12)


if __name__ == "__main__":
    unittest.main()
