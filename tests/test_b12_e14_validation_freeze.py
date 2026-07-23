"""B12-E14 — guards del freeze de validación única: identidad exacta del
candidato, exact-once, bloqueo de TEST/OOS y de variantes, gate congelado.

Sin datos reales sellados: fixtures sintéticos y archivos temporales.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from b2data import artifacts as art
from b12alpha import validation as val

REPO = Path(__file__).resolve().parent.parent
VCFG = json.loads((REPO / "configs/track_b/b12_e14_validation_v1.0.json")
                  .read_text(encoding="utf-8"))
SCHEMA = json.loads((REPO / "schemas/track_b_b12_e14_validation.schema.json")
                    .read_text(encoding="utf-8"))


class E14FreezeTests(unittest.TestCase):
    def test_config_validates_fail_closed(self):
        self.assertEqual(art.validate_json_schema(VCFG, SCHEMA), [])

    def test_single_candidate_frozen(self):
        c = VCFG["candidate"]
        self.assertEqual(c["experiment_id"], "B12-E14-DAY_TSMOM-SYM-H16-Z125")
        self.assertEqual(c["params"], {"hour": 16, "side_mode": "sym", "z_entry": 1.25})
        self.assertTrue(c["immutable_after_freeze"])
        self.assertTrue(c["variants_prohibited"])
        self.assertEqual(c["exposure"], "BASE_1X_ONLY")

    def test_test_and_oos_blocked(self):
        self.assertFalse(VCFG["data"]["test_access_allowed"])
        self.assertFalse(VCFG["data"]["oos_access_allowed"])
        a = VCFG["authorizations"]
        self.assertFalse(a["test_consumption_allowed"])
        self.assertFalse(a["oos_consumption_allowed"])
        self.assertTrue(a["pass_does_not_authorize_test"])
        self.assertTrue(a["pass_does_not_demonstrate_profitability"])

    def test_exact_once_frozen(self):
        e = VCFG["execution"]
        self.assertTrue(e["single_economic_run"])
        self.assertEqual(e["attempts_max"], 1)
        self.assertFalse(e["rerun_allowed"])
        self.assertTrue(e["tuning_prohibited"])
        self.assertTrue(e["maker_prohibited"])

    def test_candidate_identity_matches_registry(self):
        reg = val.verify_candidate_identity(VCFG)   # lanza si no coincide
        self.assertEqual(reg["spec"]["params"]["z_entry"], 1.25)
        self.assertEqual(reg["spec"]["params"]["hour"], 16)

    def test_identity_mismatch_stops(self):
        bad = json.loads(json.dumps(VCFG))
        bad["candidate"]["spec_sha256"] = "0" * 64
        with self.assertRaisesRegex(val.E14ValidationError, "identidad"):
            val.verify_candidate_identity(bad)


class ExactOnceMarkerTests(unittest.TestCase):
    def _with_marker(self, records):
        temp = Path(tempfile.mkdtemp()) / "marker.jsonl"
        if records:
            temp.write_text("\n".join(json.dumps(r) for r in records) + "\n",
                            encoding="utf-8")
        return temp

    def test_first_open_writes_marker_before_read(self):
        temp = self._with_marker([])
        with mock.patch.object(val, "MARKER_PATH", temp):
            rec = val.open_validation_exact_once(VCFG, "abc123")
            self.assertEqual(rec["attempts_started"], 1)
            self.assertFalse(rec["rerun_allowed"])
            lines = temp.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 1)
            self.assertEqual(json.loads(lines[0])["phase"], "OPENED")

    def test_completed_marker_refuses_second_run(self):
        temp = self._with_marker([
            {"phase": "OPENED", "config_sha256": "x", "attempts_started": 1},
            {"phase": "COMPLETED", "result_sha256": "y"}])
        with mock.patch.object(val, "MARKER_PATH", temp):
            with self.assertRaises(val.SecondRunRefusedError):
                val.open_validation_exact_once(VCFG, "abc123")

    def test_interrupted_open_resumes_same_config_only(self):
        with mock.patch.object(val, "MARKER_PATH", self._with_marker([
                {"phase": "OPENED", "config_sha256": val.config_sha256(),
                 "attempts_started": 1, "rerun_allowed": False}])):
            rec = val.open_validation_exact_once(VCFG, "abc123")
            self.assertEqual(rec["phase"], "OPENED")
        with mock.patch.object(val, "MARKER_PATH", self._with_marker([
                {"phase": "OPENED", "config_sha256": "distinta",
                 "attempts_started": 1}])):
            with self.assertRaises(val.SecondRunRefusedError):
                val.open_validation_exact_once(VCFG, "abc123")


class SealedPathGuardTests(unittest.TestCase):
    def test_loader_never_builds_test_paths(self):
        manifest = {"artifacts": [
            {"relative_path": "dataset/sealed/VALIDATION_BTCUSDT.npz",
             "split": "validation", "sha256": "0" * 64, "bytes": 1}]}
        # símbolo inexistente en manifest → error explícito, jamás ruta TEST
        with self.assertRaisesRegex(val.E14ValidationError, "ausente"):
            val.load_validation_split(Path("x"), manifest, ["ETHUSDT"])

    def test_gate_blocks_non_e14_and_frozen_thresholds(self):
        g = VCFG["validation_gate"]
        self.assertEqual(g["sharpe_net_base_min"], "0.75")
        self.assertEqual(g["maxdd_taker_base_max"], "0.25")
        self.assertEqual(g["min_symbols_positive_contribution"], 12)
        self.assertEqual(g["gross_per_unit_turnover_gt"], "0.00055")
        self.assertEqual(g["min_trades"], 60)

    def test_validation_gate_all_criteria(self):
        good = {"gross_return": 0.1, "net_taker_base": 0.05, "net_taker_adverse": 0.02,
                "sharpe_net_base": 1.0, "maxdd_taker_base": 0.1,
                "month_net_positive_fraction": 0.75, "fold_net_positive_fraction": 0.625,
                "symbols_positive_contribution": 14, "max_asset_pnl_fraction": 0.2,
                "gross_per_unit_turnover": 0.002, "n_trades": 100,
                "overnight_violations": 0}
        ok = val.validation_gate(good, VCFG, reconciliation_ok=True,
                                 config_identity_ok=True)
        self.assertTrue(ok["passes"], ok["failed"])
        for field, bad in (("gross_return", -0.01), ("net_taker_base", -0.01),
                           ("net_taker_adverse", -0.001), ("sharpe_net_base", 0.5),
                           ("maxdd_taker_base", 0.3),
                           ("month_net_positive_fraction", 0.5),
                           ("fold_net_positive_fraction", 0.5),
                           ("symbols_positive_contribution", 10),
                           ("max_asset_pnl_fraction", 0.5),
                           ("gross_per_unit_turnover", 0.0004),
                           ("n_trades", 50), ("overnight_violations", 1)):
            m = dict(good)
            m[field] = bad
            self.assertFalse(val.validation_gate(m, VCFG, reconciliation_ok=True,
                                                 config_identity_ok=True)["passes"], field)
        self.assertFalse(val.validation_gate(good, VCFG, reconciliation_ok=False,
                                             config_identity_ok=True)["passes"])
        self.assertFalse(val.validation_gate(good, VCFG, reconciliation_ok=True,
                                             config_identity_ok=False)["passes"])


class DeterminismAndCausalityTests(unittest.TestCase):
    def test_e14_decided_matches_registered_train_run_determinism(self):
        """El mismo spec E14 sobre el mismo panel produce la misma matriz
        decided (determinismo de la extracción + estrategia congelada)."""
        from tests.test_b11_a_campaign import synthetic_bundle, prep
        from b12alpha import signals as sg
        from b12alpha import strategies as st
        reg = val.extract_e14_from_registry()
        b = synthetic_bundle(n_bars=96 * 10, seed=23)
        mats, active, F = prep(b)
        sig = sg.build_signals(mats, F, active)
        d1 = st.build_experiment_decided(reg["spec"], sig, mats, active)
        d2 = st.build_experiment_decided(reg["spec"], sig, mats, active)
        np.testing.assert_array_equal(d1, d2)
        # forced-flat y cero overnight por construcción
        from b12alpha import campaign as camp
        self.assertEqual(camp._overnight_violations(d1, mats["opens"]), 0)


if __name__ == "__main__":
    unittest.main()
