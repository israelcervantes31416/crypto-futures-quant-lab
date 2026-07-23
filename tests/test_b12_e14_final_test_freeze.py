"""B12-E14 — guards del TEST final: identidad, exact-once, gate congelado,
contabilidad del motor (bruto aritmético vs neto compuesto) y bloqueo de OOS.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from b2data import artifacts as art
from b12alpha import final_test as ftst

REPO = Path(__file__).resolve().parent.parent
TCFG = json.loads((REPO / "configs/track_b/b12_e14_final_test_v1.0.json")
                  .read_text(encoding="utf-8"))
SCHEMA = json.loads((REPO / "schemas/track_b_b12_e14_final_test.schema.json")
                    .read_text(encoding="utf-8"))


class TestFreezeTests(unittest.TestCase):
    def test_config_validates_fail_closed(self):
        self.assertEqual(art.validate_json_schema(TCFG, SCHEMA), [])

    def test_single_immutable_candidate_and_gate(self):
        c = TCFG["candidate"]
        self.assertEqual(c["experiment_id"], "B12-E14-DAY_TSMOM-SYM-H16-Z125")
        self.assertEqual(c["params"], {"hour": 16, "side_mode": "sym", "z_entry": 1.25})
        self.assertTrue(c["variants_prohibited"])
        g = TCFG["test_gate"]
        self.assertEqual(g["sharpe_net_base_min"], "0.75")
        self.assertEqual(g["min_trades"], 60)
        self.assertEqual(g["min_symbols_positive_contribution"], 12)
        a = TCFG["authorizations"]
        self.assertTrue(a["test_consumption_authorized"])
        self.assertFalse(a["additional_oos_consumption_allowed"])
        self.assertFalse(a["real_money_allowed"])
        self.assertTrue(a["pass_does_not_demonstrate_profitability"])

    def test_candidate_identity_matches_registry_and_validation(self):
        reg = ftst.verify_candidate_identity(TCFG)
        self.assertEqual(reg["spec"]["params"]["hour"], 16)

    def test_identity_mismatch_stops(self):
        bad = json.loads(json.dumps(TCFG))
        bad["candidate"]["spec_sha256"] = "1" * 64
        with self.assertRaisesRegex(ftst.E14TestError, "identidad"):
            ftst.verify_candidate_identity(bad)


class TestExactOnceTests(unittest.TestCase):
    def _marker(self, records):
        temp = Path(tempfile.mkdtemp()) / "marker.jsonl"
        if records:
            temp.write_text("\n".join(json.dumps(r) for r in records) + "\n",
                            encoding="utf-8")
        return temp

    def test_open_writes_marker_and_refuses_second(self):
        temp = self._marker([])
        with mock.patch.object(ftst, "MARKER_PATH", temp):
            rec = ftst.open_test_exact_once(TCFG, "abc")
            self.assertEqual(rec["attempts_started"], 1)
            self.assertFalse(rec["rerun_allowed"])
        done = self._marker([{"phase": "OPENED", "config_sha256": "x"},
                             {"phase": "COMPLETED", "result_sha256": "y"}])
        with mock.patch.object(ftst, "MARKER_PATH", done):
            with self.assertRaises(ftst.SecondTestRefusedError):
                ftst.open_test_exact_once(TCFG, "abc")

    def test_resume_only_same_config(self):
        other = self._marker([{"phase": "OPENED", "config_sha256": "distinta",
                               "attempts_started": 1}])
        with mock.patch.object(ftst, "MARKER_PATH", other):
            with self.assertRaises(ftst.SecondTestRefusedError):
                ftst.open_test_exact_once(TCFG, "abc")

    def test_loader_rejects_unknown_split(self):
        with self.assertRaisesRegex(ftst.E14TestError, "prohibido"):
            ftst.load_sealed_split(Path("x"), {"artifacts": []}, ["BTCUSDT"], "OOS")


class AccountingIdentityTests(unittest.TestCase):
    def test_engine_net_equals_gross_minus_costs_plus_funding_compounded(self):
        """Guard de la conciliación Fase 1: por barra neto = bruto − costos +
        funding; el neto reportado es el COMPUESTO de esa serie y el bruto
        reportado es la SUMA aritmética."""
        from b10alpha import backtest as bt
        n, S = 400, 3
        ECO = json.loads((REPO / "configs/track_b/b10_systematic_multiasset_v1.0.json")
                         .read_text(encoding="utf-8"))["window"]["economic_start_ms"]
        opens = ECO + np.arange(n, dtype=np.int64) * 900_000
        rng = np.random.default_rng(11)
        close = 100 * np.exp(np.cumsum(rng.normal(0.0005, 0.004, (n, S)), axis=0))
        quote = np.full((n, S), 1e9)
        adv = np.full((n, S), 1e9)
        fund = np.zeros((n, S))
        fund[50, 0] = 1e-3
        decided = np.zeros((n, S))
        decided[10:, 0] = 0.2
        cfg = json.loads((REPO / "configs/track_b/b10_systematic_multiasset_v1.0.json")
                         .read_text(encoding="utf-8"))
        res = bt.simulate(opens, close, quote, adv, fund, decided, cfg, "TAKER_BASE")
        pnl = res["pnl_net_series"]
        # identidad aritmética exacta
        arith = res["gross_return"] - res["costs"] + res["funding_pnl"]
        self.assertAlmostEqual(float(np.sum(pnl)), arith, places=12)
        # identidad de compounding exacta
        self.assertAlmostEqual(res["net_return"],
                               float(np.prod(1.0 + pnl) - 1.0), places=12)

    def test_validation_artifacts_reconcile(self):
        d = json.loads((REPO / "docs/gates/b12/evidence/"
                        "B12_E14_VALIDATION_RESULT_2026-07-23.json")
                       .read_text(encoding="utf-8"))
        m = d["metrics"]
        arith = m["gross_return"] - m["costs_taker_base"] + m["funding_pnl"]
        months_sum = sum(float(v) for v in m["months_net"].values())
        self.assertLess(abs(arith - months_sum), 5e-6)   # redondeo 6 dec por mes
        compounded = float(np.prod([1.0 + float(x) for x in m["fold_nets"]]) - 1.0)
        self.assertLess(abs(compounded - m["net_taker_base"]), 1e-12)


if __name__ == "__main__":
    unittest.main()
