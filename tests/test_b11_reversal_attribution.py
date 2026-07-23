"""B11 — focales del diagnóstico de atribución IC vs P&L bruto.

Fixtures sintéticos; sin datos reales, sin trials nuevos, sin red. Verifica que
el atribuidor mide sin alterar: la variante final del waterfall reproduce los
pesos congelados, la conciliación de P&L es exacta, el spread por cuantiles es
correcto en una señal construida con edge conocido y las reglas de
clasificación congeladas responden a entradas controladas.
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

import numpy as np

from b10alpha import campaign as b10camp
from b10alpha import features as ft
from b11alpha import attribution as attr
from b11alpha import campaign as camp
from b11alpha import config as b11cfg
from b11alpha import schedule as sch
from b11alpha import signal as sig

REPO = Path(__file__).resolve().parent.parent
B11 = json.loads((REPO / "configs/track_b/b11_cost_aware_intraday_reversal_v1.0.json")
                 .read_text(encoding="utf-8"))
B10 = json.loads((REPO / "configs/track_b/b10_systematic_multiasset_v1.0.json")
                 .read_text(encoding="utf-8"))
RUNTIME = b11cfg.build_runtime_config(B11, B10)
M15 = 900_000
ECO = B10["window"]["economic_start_ms"]

from tests.test_b11_a_campaign import synthetic_bundle, prep, shared_for  # noqa: E402


class WaterfallReproductionTests(unittest.TestCase):
    def test_final_variant_equals_frozen_weights(self):
        b = synthetic_bundle(n_bars=96 * 12, seed=21)
        mats, active, F = prep(b)
        shared = shared_for(mats, active, F)
        z, sides, allowed = shared["z"]["1h"], shared["sides"]["1h"], shared["allowed"]
        for horizon, reb in (("2h", "2h"), ("4h", "8h"), ("8h", "4h")):
            frozen = sch.decided_weights(z, sides, active, F["beta"], F["rv24"],
                                         mats["opens"], allowed, RUNTIME, horizon, reb)
            v7 = attr.variant_weights(
                z, sides, active, F["beta"], F["rv24"], mats["opens"], allowed,
                RUNTIME, reb_ms=sig.REB_MS[reb], forced_flat=True,
                use_hysteresis=True, horizon_bars=sig.H_BARS[horizon],
                sizing="invvol", beta_neutral_caps=True, band=True)
            np.testing.assert_array_equal(v7, frozen,
                                          err_msg=f"waterfall no reproduce ({horizon},{reb})")

    def test_raw_variant_allows_overnight_and_1h_rebalance(self):
        # panel largo: rel_quote exige warmup de ~538 barras (media rodante 672)
        b = synthetic_bundle(n_bars=96 * 12, seed=5)
        mats, active, F = prep(b)
        shared = shared_for(mats, active, F)
        raw = attr.variant_weights(
            shared["z"]["1h"], shared["sides"]["1h"], active, F["beta"], F["rv24"],
            mats["opens"], shared["allowed"], RUNTIME, reb_ms=attr.H1_MS,
            forced_flat=False, use_hysteresis=False, horizon_bars=None,
            sizing="ew", beta_neutral_caps=False, band=False)
        flat_rows = attr.flat_rows_mask(mats["opens"])
        interior = flat_rows.copy()
        interior[:700] = False                     # warmup de features
        interior[-8:] = False                      # el final del panel siempre queda flat
        held_at_day_end = np.abs(raw[interior]).sum(axis=1)
        self.assertGreater(float(held_at_day_end.sum()), 0.0,
                           "la variante cruda debería mantener posiciones overnight")
        nonzero = np.abs(raw).sum(axis=1) > 0
        self.assertTrue(nonzero.any())
        w = raw[np.argmax(nonzero)]
        self.assertLessEqual(np.abs(w).sum(), 1.0 + 1e-9)


class GrossReconciliationTests(unittest.TestCase):
    def test_reconstructed_held_gross_equals_engine_gross(self):
        from b10alpha import backtest as bt
        b = synthetic_bundle(n_bars=96 * 10, seed=9)
        mats, active, F = prep(b)
        shared = shared_for(mats, active, F)
        decided = sch.decided_weights(shared["z"]["1h"], shared["sides"]["1h"], active,
                                      F["beta"], F["rv24"], mats["opens"],
                                      shared["allowed"], RUNTIME, "4h", "2h")
        seg = attr.eco_segment(mats["opens"], RUNTIME)
        held = attr.engine_held(decided[seg], mats["quote"][seg], mats["opens"][seg],
                                RUNTIME, day_flat=True)
        r_seg = attr.seg_returns(mats["close"][seg])
        direct = float(np.sum(held * r_seg))
        res = bt.simulate(mats["opens"][seg], mats["close"][seg], mats["quote"][seg],
                          mats["adv_usd"][seg], mats["funding_applied"][seg],
                          decided[seg], RUNTIME, "TAKER_BASE")
        self.assertAlmostEqual(direct, res["gross_return"], places=9)
        np.testing.assert_allclose(np.sum(held * r_seg, axis=0),
                                   res["per_symbol_pnl"], atol=1e-9)
        self.assertAlmostEqual(float(np.sum(res["per_symbol_pnl"])),
                               res["gross_return"], places=9)


class QuantileSpreadTests(unittest.TestCase):
    def _diag(self, z, close, n_sym=12, horizon="2h"):
        n = z.shape[0]
        opens = ECO + np.arange(n, dtype=np.int64) * M15
        active = np.ones((n, n_sym), dtype=bool)
        seg = slice(0, n)
        folds = [{"test_start_row": 0, "test_end_row": n}]
        return attr.signal_level_diagnostics(z, close, active, opens, seg,
                                             horizon, folds)

    def test_known_monotonic_edge_gives_positive_tail_spread(self):
        # construcción: el símbolo con z más alto sube más en las próximas 8 barras
        n_sym, hours = 12, 200
        n = hours * 4 + 16
        rng = np.random.default_rng(3)
        z = np.full((n, n_sym), np.nan)
        close = np.ones((n, n_sym)) * 100.0
        drift = np.linspace(-0.001, 0.001, n_sym)     # creciente con el índice
        for t in range(1, n):
            close[t] = close[t - 1] * (1 + drift)
        for hh in range(hours):
            row = hh * 4 + 3
            z[row] = np.linspace(-2, 2, n_sym)        # z alto = drift alto
        d = self._diag(z, close)
        self.assertGreater(d["tradeable_tail_spread_mean_per_row"], 0)
        self.assertGreater(d["fullrank_spread_mean_per_row"], 0)
        self.assertTrue(d["quantile_monotonic_increasing"])
        self.assertEqual(d["fold_tail_spread_positive_fraction"], 1.0)

    def test_inverted_edge_gives_negative_spread(self):
        n_sym, hours = 12, 100
        n = hours * 4 + 16
        z = np.full((n, n_sym), np.nan)
        close = np.ones((n, n_sym)) * 100.0
        drift = np.linspace(0.001, -0.001, n_sym)     # decreciente: z alto cae
        for t in range(1, n):
            close[t] = close[t - 1] * (1 + drift)
        for hh in range(hours):
            z[hh * 4 + 3] = np.linspace(-2, 2, n_sym)
        d = self._diag(z, close)
        self.assertLess(d["tradeable_tail_spread_mean_per_row"], 0)
        self.assertFalse(d["quantile_monotonic_increasing"])

    def test_middle_edge_with_flat_tails_detected(self):
        # IC positivo por el centro de la distribución, colas sin edge:
        # el spread full-rank debe superar al spread de cola
        n_sym, hours = 12, 300
        n = hours * 4 + 16
        rng = np.random.default_rng(7)
        z = np.full((n, n_sym), np.nan)
        close = np.ones((n, n_sym)) * 100.0
        # drift creciente en el centro, plano en los 4 extremos de cada lado
        drift = np.array([0.0004, 0.0004, -0.0004, -0.0002, -0.0001, 0.0,
                          0.0, 0.0001, 0.0002, 0.0004, -0.0004, -0.0004])
        for t in range(1, n):
            close[t] = close[t - 1] * (1 + drift + rng.normal(0, 1e-5, n_sym))
        for hh in range(hours):
            z[hh * 4 + 3] = np.linspace(-2, 2, n_sym)
        d = self._diag(z, close)
        # el centro monotónico produce spread Q3-Q2 positivo mientras las colas
        # adversas dejan el spread negociable top4-bottom4 en negativo: la
        # combinación que reconcilia IC>0 con P&L de cola <=0
        self.assertGreater(d["mid_quantile_spread_mean_per_row"], 0)
        self.assertLess(d["tradeable_tail_spread_mean_per_row"], 0)


class ClassificationRulesTests(unittest.TestCase):
    def _trial(self, tail_mean, fold_frac, v1_gross, deltas):
        wf = [{"variant": "V1_RAW_SIGNAL_1H_EW_OVERNIGHT", "gross_return": v1_gross,
               "delta_vs_previous": None, "turnover_total": 0, "avg_gross_exposure": 1}]
        g = v1_gross
        for i, dl in enumerate(deltas):
            g = round(g + dl, 6)
            wf.append({"variant": f"V{i + 2}_STEP", "gross_return": g,
                       "delta_vs_previous": dl, "turnover_total": 0,
                       "avg_gross_exposure": 1})
        return {"trial_id": "T", "signal_level": {
            "tradeable_tail_spread_mean_per_row": tail_mean,
            "fold_tail_spread_positive_fraction": fold_frac},
            "waterfall": wf}

    def test_portfolio_destruction_detected(self):
        tr = self._trial(0.0005, 0.75, 0.08, [-0.02, -0.12, -0.01])
        out = attr.classify([tr])
        self.assertEqual(out["classification"], "PORTFOLIO_CONSTRUCTION_DESTROYS_GROSS_EDGE")
        self.assertEqual(out["evidence"][0]["flip_step"], "V3_STEP")

    def test_null_signal_detected(self):
        tr = self._trial(-0.0002, 0.25, -0.03, [-0.01, -0.01])
        out = attr.classify([tr])
        self.assertEqual(out["classification"], "REVERSAL_SIGNAL_ECONOMICALLY_NULL")

    def test_mixed_evidence_is_inconclusive(self):
        good_signal_no_flip = self._trial(0.0005, 0.75, -0.01, [-0.01])
        out = attr.classify([good_signal_no_flip])
        self.assertEqual(out["classification"], "B11_ATTRIBUTION_INCONCLUSIVE")

    def test_selected_trials_are_frozen_and_deduplicated(self):
        self.assertEqual(len(set(attr.SELECTED_TRIALS)), 3)
        for tid in attr.SELECTED_TRIALS:
            self.assertTrue(tid.startswith("B11A-"))


class RegistryAndSafetyTests(unittest.TestCase):
    def test_registry_specs_load_for_selected_trials(self):
        specs = attr.load_registry_specs()
        self.assertEqual(set(specs), set(attr.SELECTED_TRIALS))
        for tid, info in specs.items():
            self.assertEqual(len(info["expected_pnl_sha256"]), 64)
            self.assertIn("horizon", info["spec"])
            self.assertLess(info["expected_gross"], 0)   # métricas históricas intactas

    def test_no_new_trials_and_no_sealed_access(self):
        import inspect
        src = inspect.getsource(attr)
        self.assertNotIn(".register(", src)             # jamás registra trials
        self.assertNotIn("sealed", src.lower())         # jamás toca sellados
        from b10alpha import dataset as ds
        with self.assertRaises(ds.SealedSplitAccessError):
            ds.assert_research_path_allowed(Path("dataset/sealed/VALIDATION_BTCUSDT.npz"))


if __name__ == "__main__":
    unittest.main()
