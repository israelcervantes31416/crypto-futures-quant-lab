"""B12 — focales del freeze y del motor: registry, causalidad, forced-flat,
gate congelado, promoción, determinismo y bloqueo de sellados.

Fixtures sintéticos; sin datos reales, sin red, sin economía real.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from b2data import artifacts as art
from b10alpha import features as ft
from b12alpha import campaign as camp
from b12alpha import config as b12cfg
from b12alpha import signals as sg
from b12alpha import strategies as st

REPO = Path(__file__).resolve().parent.parent
B12 = json.loads((REPO / "configs/track_b/b12_autonomous_alpha_v1.0.json")
                 .read_text(encoding="utf-8"))
SCHEMA = json.loads((REPO / "schemas/track_b_b12_autonomous_alpha.schema.json")
                    .read_text(encoding="utf-8"))
B10 = json.loads((REPO / "configs/track_b/b10_systematic_multiasset_v1.0.json")
                 .read_text(encoding="utf-8"))
RUNTIME = b12cfg.build_runtime_config(B12, B10)
M15 = 900_000
DAY = 86_400_000
ECO = B10["window"]["economic_start_ms"]

from tests.test_b11_a_campaign import synthetic_bundle, prep  # noqa: E402


def sig_for(mats, active, F):
    return sg.build_signals(mats, F, active)


class B12FreezeTests(unittest.TestCase):
    def test_config_validates_fail_closed(self):
        self.assertEqual(art.validate_json_schema(B12, SCHEMA), [])

    def test_budget_and_gate_frozen(self):
        b = B12["experiment_budget"]
        self.assertEqual(b["total_max"], 30)
        self.assertEqual(b["stage1_falsification_max"], 18)
        self.assertEqual(b["stage2_deepening_max"], 12)
        self.assertTrue(b["register_before_execution"])
        g = B12["finalist_gate"]
        self.assertEqual(g["net_taker_base_min"], "0.02")
        self.assertEqual(g["gross_per_unit_turnover_min"], "0.0006")
        self.assertEqual(g["min_contributing_symbols"], 5)
        a = B12["authorizations"]
        self.assertFalse(a["validation_consumption_allowed"])
        self.assertFalse(a["real_money_allowed"])
        self.assertTrue(a["candidate_found_authorizes_nothing_further"])

    def test_stage1_specs_frozen_and_diverse(self):
        specs = camp.stage1_specs()
        self.assertEqual(len(specs), 12)
        self.assertLessEqual(len(specs), 18)
        fams = {s["family"] for s in specs}
        self.assertEqual(fams, set(B12["hypothesis_families"]))
        for s in specs:
            self.assertEqual(s["stage"], 1)
            self.assertGreater(len(s["hypothesis"]), 10)


class B12RegistryTests(unittest.TestCase):
    def test_caps_18_12_30_and_append_only(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "reg.jsonl"
            reg = camp.B12Registry(path, B12)
            made = 0
            for i in range(20):
                try:
                    reg.register({"family": "DAY_TSMOM", "tag": f"S1-{i}",
                                  "params": {"i": i}, "stage": 1, "hypothesis": "x" * 20}, "d")
                    made += 1
                except RuntimeError:
                    break
            self.assertEqual(made, 18)
            made2 = 0
            for i in range(14):
                try:
                    reg.register({"family": "BREAKOUT_RANGE", "tag": f"S2-{i}",
                                  "params": {"i": i}, "stage": 2, "hypothesis": "y" * 20}, "d")
                    made2 += 1
                except RuntimeError:
                    break
            self.assertEqual(made2, 12)
            with self.assertRaisesRegex(RuntimeError, "31|agotado"):
                reg.register({"family": "DAY_TSMOM", "tag": "S1-EXTRA",
                              "params": {"i": 99}, "stage": 1, "hypothesis": "z" * 20}, "d")
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 30)
            for line in lines:
                rec = json.loads(line)
                self.assertEqual(rec["phase"], "PLANNED")
                self.assertTrue(rec["registered_before_execution"])

    def test_reregister_returns_same_id(self):
        with tempfile.TemporaryDirectory() as temp:
            reg = camp.B12Registry(Path(temp) / "reg.jsonl", B12)
            spec = camp.stage1_specs()[0]
            a = reg.register(spec, "d")
            b = reg.register(spec, "d")
            self.assertEqual(a, b)
            self.assertEqual(len(reg._planned()), 1)


class B12SignalCausalityTests(unittest.TestCase):
    def test_day_anchor_uses_previous_day_close_only(self):
        n, S = 96 * 3, 2
        opens = ECO + np.arange(n, dtype=np.int64) * M15
        close = np.ones((n, S)) * 100.0
        close[95] = 110.0                    # última barra del día 0
        close[96:] = 120.0
        anchor = sg.prev_day_close_anchor(close, opens)
        self.assertTrue(np.all(np.isnan(anchor[:96])))       # día 0: sin ancla
        np.testing.assert_allclose(anchor[96:192, 0], 110.0)  # día 1 ancla en el close del día 0
        np.testing.assert_allclose(anchor[192:, 0], 120.0)

    def test_trailing_extremes_are_shifted(self):
        n, S = 200, 1
        high = np.full((n, S), 100.0)
        low = np.full((n, S), 90.0)
        high[150] = 200.0                    # pico en t=150
        hi, lo = sg.trailing_extremes(high, low, 96)
        self.assertLess(hi[150, 0], 200.0)   # el pico NO se ve en su propia barra
        self.assertEqual(hi[151, 0], 200.0)  # visible desde t+1

    def test_signals_prefix_stable_no_lookahead(self):
        b1 = synthetic_bundle(n_bars=96 * 20)
        b2 = synthetic_bundle(n_bars=96 * 20, perturb_bar=96 * 15)
        cut = 96 * 15 - 96 * 31              # margen por rolling 30d... acotado abajo
        cut = max(cut, 96 * 2)
        outs = []
        for b in (b1, b2):
            mats, active, F = prep(b)
            sig = sig_for(mats, active, F)
            spec = camp.stage1_specs()[0]
            decided = st.build_experiment_decided(spec, sig, mats, active)
            outs.append(decided)
        np.testing.assert_array_equal(outs[0][:cut], outs[1][:cut],
                                      err_msg="lookahead en señales/decisiones B12")

    def test_determinism(self):
        b = synthetic_bundle(n_bars=96 * 10, seed=3)
        mats, active, F = prep(b)
        outs = []
        for _ in range(2):
            sig = sig_for(mats, active, F)
            decided = st.build_experiment_decided(camp.stage1_specs()[1], sig, mats, active)
            outs.append(decided)
        np.testing.assert_array_equal(outs[0], outs[1])


class B12BookTests(unittest.TestCase):
    def _mats(self, n=96 * 4, S=6):
        opens = ECO + np.arange(n, dtype=np.int64) * M15
        return opens, n, S

    def test_forced_flat_and_zero_overnight(self):
        opens, n, S = self._mats()
        entries = {50: [(1.0, 0, 1, None)], 150: [(1.0, 1, -1, None)]}
        decided = st.assemble_decided(entries, opens, n, S)
        self.assertEqual(camp._overnight_violations(decided, opens), 0)
        day = opens // DAY
        for t in range(n - 2):
            if day[t + 2] != day[t + 1]:
                self.assertEqual(np.abs(decided[t]).sum(), 0.0)
        # la posición existe entre la entrada y el fin del día
        self.assertGreater(np.abs(decided[60]).sum(), 0.0)
        self.assertEqual(decided[60, 0], 0.25)

    def test_max_positions_per_side_and_one_entry_per_day(self):
        opens, n, S = self._mats(S=8)
        entries = {50: [(8.0 - i, i, 1, None) for i in range(6)],
                   60: [(1.0, 0, 1, None)]}     # reentrada mismo día: prohibida
        decided = st.assemble_decided(entries, opens, n, S)
        self.assertEqual(int(np.sum(decided[55] > 0)), 4)     # cap 4 por lado
        # el símbolo 0 entró en t=50; sale al fin de día; sin doble entrada
        self.assertEqual(decided[70, 0], 0.25)

    def test_exit_row_respected(self):
        opens, n, S = self._mats()
        entries = {50: [(1.0, 2, -1, 58)]}
        decided = st.assemble_decided(entries, opens, n, S)
        self.assertEqual(decided[57, 2], -0.25)
        self.assertEqual(decided[58, 2], 0.0)

    def test_gross_exposure_capped(self):
        opens, n, S = self._mats(S=12)
        entries = {50: [(12.0 - i, i, 1 if i % 2 == 0 else -1, None) for i in range(12)]}
        decided = st.assemble_decided(entries, opens, n, S)
        self.assertLessEqual(np.abs(decided).sum(axis=1).max(), 1.0 + 1e-9)


class B12GateTests(unittest.TestCase):
    GOOD = {"gross_return": 0.08, "net_taker_base": 0.03, "net_taker_adverse": 0.005,
            "sharpe_net_base": 1.5, "maxdd_taker_base": 0.08, "maxdd_taker_adverse": 0.12,
            "costs_taker_adverse": 0.05, "fold_net_positive_fraction": 0.75,
            "month_net_positive_fraction": 0.67, "contributing_symbols": 8,
            "max_asset_pnl_fraction": 0.3, "max_month_pnl_fraction": 0.3,
            "max_day_pnl_fraction": 0.15, "gross_per_unit_turnover": 0.001,
            "overnight_violations": 0, "sealed_split_access": False}

    def test_gate_all_criteria(self):
        ok = camp.finalist_gate(self.GOOD, B12, dsr_prob=0.95, pbo=0.1)
        self.assertTrue(ok["passes"], ok["failed"])
        for field, bad in (("gross_return", -0.01), ("net_taker_base", 0.01),
                           ("sharpe_net_base", 0.5), ("maxdd_taker_base", 0.2),
                           ("fold_net_positive_fraction", 0.5),
                           ("month_net_positive_fraction", 0.4),
                           ("contributing_symbols", 3),
                           ("max_asset_pnl_fraction", 0.6),
                           ("gross_per_unit_turnover", 0.0004),
                           ("overnight_violations", 1)):
            m = dict(self.GOOD)
            m[field] = bad
            self.assertFalse(camp.finalist_gate(m, B12)["passes"], field)

    def test_adverse_fallback_requires_cost_margin(self):
        m = dict(self.GOOD)
        m["net_taker_adverse"] = -0.005      # negativo pero > piso -0.01
        m["gross_return"] = 0.08
        m["costs_taker_adverse"] = 0.05      # 0.08 >= 1.5*0.05? no (0.075<0.08 sí)
        self.assertTrue(camp.finalist_gate(m, B12)["checks"]["net_adverse_ok"])
        m["costs_taker_adverse"] = 0.06      # 1.5*0.06=0.09 > 0.08 -> falla
        self.assertFalse(camp.finalist_gate(m, B12)["checks"]["net_adverse_ok"])
        m["net_taker_adverse"] = -0.02       # bajo el piso: falla siempre
        m["costs_taker_adverse"] = 0.01
        self.assertFalse(camp.finalist_gate(m, B12)["checks"]["net_adverse_ok"])

    def test_stage1_promotion_rule(self):
        good = {"gross_return": 0.02, "gross_per_unit_turnover": 0.0004,
                "max_asset_pnl_fraction": 0.4, "fold_gross_positive_fraction": 0.5}
        promotes, reasons = camp.stage1_promotes(good)
        self.assertTrue(promotes, reasons)
        for field, bad in (("gross_return", -0.01), ("gross_per_unit_turnover", 0.0002),
                           ("max_asset_pnl_fraction", 0.7),
                           ("fold_gross_positive_fraction", 0.375)):
            m = dict(good)
            m[field] = bad
            promotes, reasons = camp.stage1_promotes(m)
            self.assertFalse(promotes, field)
            self.assertTrue(reasons)


class B12DSRUnitsTests(unittest.TestCase):
    def test_dsr_requires_per_bar_sharpe_units(self):
        """El DSR con Sharpes anualizados colapsa a ~0 incluso para series
        claramente positivas; en unidades por barra discrimina. Guard del bug
        corregido en closeout (unidades mixtas anualizado vs por-barra)."""
        from b9alpha.campaign import deflated_sharpe_probability
        rng = np.random.default_rng(7)
        pnl = rng.normal(0.0004, 0.002, 5000)      # Sharpe por barra ~0.2
        ann = float(np.sqrt(96 * 365))
        per_bar = [0.02 / ann, -0.5 / ann, 0.3 / ann, 2.0 / ann]
        annualized = [0.02, -0.5, 0.3, 2.0]
        d_ok = deflated_sharpe_probability(pnl, 4, per_bar)["dsr_probability"]
        d_bad = deflated_sharpe_probability(pnl, 4, annualized)["dsr_probability"]
        self.assertGreater(d_ok, 0.9)
        self.assertLess(d_bad, 0.01)


class B12EndToEndSyntheticTests(unittest.TestCase):
    def test_run_experiments_registers_and_persists(self):
        b = synthetic_bundle(n_bars=96 * 12, seed=17)
        mats, active, F = prep(b)
        sig = sig_for(mats, active, F)
        with tempfile.TemporaryDirectory() as temp:
            reg = camp.B12Registry(Path(temp) / "reg.jsonl", B12)
            specs = camp.stage1_specs()[:2]
            out = camp.run_experiments(specs, sig, mats, active, RUNTIME, B12, reg,
                                       run_date="t", log=lambda *a, **k: None)
            self.assertEqual(len(out), 2)
            for r in out:
                self.assertIn("gross_return", r)
                self.assertIn("gross_per_unit_turnover", r)
                self.assertEqual(r["overnight_violations"], 0)
                self.assertFalse(r["sealed_split_access"])
            phases = [json.loads(x)["phase"] for x in
                      (Path(temp) / "reg.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(phases, ["PLANNED", "COMPLETE", "PLANNED", "COMPLETE"])
            # reejecutar reutiliza sin duplicar
            out2 = camp.run_experiments(specs, sig, mats, active, RUNTIME, B12, reg,
                                        run_date="t", log=lambda *a, **k: None)
            self.assertEqual(len(out2), 2)
            self.assertEqual(len(reg._planned()), 2)

    def test_sealed_paths_still_blocked(self):
        from b10alpha import dataset as ds
        with self.assertRaises(ds.SealedSplitAccessError):
            ds.assert_research_path_allowed(Path("dataset/sealed/VALIDATION_BTCUSDT.npz"))
        self.assertFalse(B12["data"]["validation_test_oos_access_allowed"])


if __name__ == "__main__":
    unittest.main()
