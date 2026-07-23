"""B11-A — focales del motor de campaña: registry, histéresis, retención,
causalidad, forced-flat, costos TAKER, gate congelado y determinismo.

Fixtures sintéticos y pequeños; sin red, sin datos reales, sin economía real.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from b10alpha import backtest as bt
from b10alpha import features as ft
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
DAY_MS = 86_400_000
M15 = 900_000
ECO = B10["window"]["economic_start_ms"]


def synthetic_bundle(n_bars=96 * 30, n_sym=10, seed=7, perturb_bar=None):
    rng = np.random.default_rng(seed)
    symbols = [f"S{i:02d}USDT" for i in range(n_sym)]
    opens = ECO + np.arange(n_bars, dtype=np.int64) * M15
    panel = {}
    for s in symbols:
        steps = rng.normal(0, 0.003, n_bars)
        close = 100 * np.exp(np.cumsum(steps))
        if perturb_bar is not None:
            close = close.copy()
            close[perturb_bar:] *= 1.4
        quote = np.abs(rng.normal(5e6, 1e6, n_bars)) + 1e5
        vol = quote / close
        tb = vol * rng.uniform(0.4, 0.6, n_bars)
        funding = np.zeros(n_bars)
        f_idx = np.arange(31, n_bars, 32)
        funding[f_idx] = rng.normal(0, 1e-4, f_idx.size)
        panel[s] = {
            "opens": opens, "open": close, "high": close * 1.001, "low": close * 0.999,
            "close": close, "volume": vol, "quote": quote, "count": np.full(n_bars, 1000.0),
            "taker_buy_base": tb, "taker_buy_quote": tb * close,
            "mark_close": close, "index_close": close,
            "premium_close": rng.normal(0, 2e-4, n_bars),
            "funding_applied": funding, "adv_usd": np.full(n_bars, 4.8e8),
        }
    universe = {ECO: symbols}
    return {"config": RUNTIME, "symbols": symbols, "opens": opens, "panel": panel,
            "universe": universe, "dataset_id": "b11_synthetic"}


def prep(bundle):
    mats = ft.build_panel_matrices(bundle)
    active = ft.active_mask(bundle, mats)
    F = ft.compute_features(bundle, mats, active)
    return mats, active, F


def shared_for(mats, active, F):
    allowed = sig.entries_allowed_series(F, B11)
    shared = {"allowed": allowed, "z": {}, "sides": {}}
    for lb in camp.LOOKBACKS:
        z = sig.b11_signal(F, mats, active, lb, B11)
        shared["z"][lb] = z
        shared["sides"][lb] = sig.hysteresis_sides(z, mats["opens"], allowed, B11)
    return shared


class B11SpecsAndRegistryTests(unittest.TestCase):
    def test_grid_is_frozen_18_with_6_per_horizon(self):
        specs = camp.build_trial_specs(B11)
        self.assertEqual(len(specs), 18)
        for h in camp.HORIZONS:
            self.assertEqual(sum(1 for s in specs if s["horizon"] == h), 6)
        # los primeros 9 cubren los tres horizontes (stop condition equitativa)
        first9 = {s["horizon"] for s in specs[:9]}
        self.assertEqual(first9, {"2h", "4h", "8h"})
        # todos los parámetros congelados presentes antes de ejecutar
        for s in specs:
            self.assertEqual(s["no_trade_band_weight"], "0.05")
            self.assertEqual(s["hysteresis"], {"entry_z": "1.0", "exit_z": "0.25"})
            self.assertEqual(s["seed"], 20260724)
            self.assertIn(s["params"]["lookback"], ("1h", "4h"))

    def test_registry_caps_18_total_6_per_horizon_append_only(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "reg.jsonl"
            reg = camp.B11TrialRegistry(path, B11)
            specs = camp.build_trial_specs(B11)
            ids = [reg.register(s, "2026-07-23") for s in specs]
            self.assertEqual(len(set(ids)), 18)
            # re-registrar el mismo spec devuelve el MISMO id (sin slot nuevo)
            self.assertEqual(reg.register(specs[0], "2026-07-23"), ids[0])
            with self.assertRaisesRegex(RuntimeError, "18|horizonte"):
                extra = dict(specs[0])
                extra["params"] = {"lookback": "extra"}
                reg.register(extra, "2026-07-23")
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 18)  # append-only, sin mutación
            for line in lines:
                rec = json.loads(line)
                self.assertEqual(rec["phase"], "PLANNED")
                self.assertTrue(rec["registered_before_execution"])
                self.assertIn("spec_sha256", rec)
                self.assertIn("registered_utc", rec)

    def test_registry_per_horizon_cap(self):
        with tempfile.TemporaryDirectory() as temp:
            reg = camp.B11TrialRegistry(Path(temp) / "reg.jsonl", B11)
            base = camp.build_trial_specs(B11)[0]
            made = 0
            for i in range(8):
                spec = json.loads(json.dumps(base))
                spec["params"] = {"lookback": f"v{i}"}
                try:
                    reg.register(spec, "d")
                    made += 1
                except RuntimeError:
                    break
            self.assertEqual(made, 6)  # cap por horizonte


class B11SignalAndHysteresisTests(unittest.TestCase):
    def _z_single(self, values_by_hour, n_sym=6):
        """Panel con z controlado por hora para el símbolo 0; resto neutro."""
        n = len(values_by_hour) * 4
        opens = ECO + np.arange(n, dtype=np.int64) * M15
        z = np.full((n, n_sym), 0.0)
        for hh, v in enumerate(values_by_hour):
            z[hh * 4 + 3, 0] = v  # barra que cierra en punto de hora
        return z, opens

    def test_hysteresis_entry_hold_exit(self):
        z, opens = self._z_single([0.0, 1.2, 0.5, 0.3, 0.2, 1.2])
        allowed = np.ones(opens.size, dtype=bool)
        sides = sig.hysteresis_sides(z, opens, allowed, B11)
        rows = [h * 4 + 3 for h in range(6)]
        self.assertEqual(sides[rows[0], 0], 0)   # sin señal
        self.assertEqual(sides[rows[1], 0], 1)   # entrada en z>=1.0
        self.assertEqual(sides[rows[2], 0], 1)   # 0.5 >= 0.25: se mantiene
        self.assertEqual(sides[rows[3], 0], 1)   # 0.3 >= 0.25: se mantiene
        self.assertEqual(sides[rows[4], 0], 0)   # 0.2 < 0.25: salida
        self.assertEqual(sides[rows[5], 0], 1)   # reentrada
        # entre horas el estado se mantiene (señal cada 1h)
        self.assertEqual(sides[rows[1] + 1, 0], 1)
        self.assertEqual(sides[rows[1] + 2, 0], 1)

    def test_hysteresis_flip_and_nan_exit(self):
        z, opens = self._z_single([1.5, -1.5, np.nan])
        allowed = np.ones(opens.size, dtype=bool)
        sides = sig.hysteresis_sides(z, opens, allowed, B11)
        self.assertEqual(sides[3, 0], 1)     # long
        self.assertEqual(sides[7, 0], -1)    # cruce fuerte contrario: flip
        self.assertEqual(sides[11, 0], 0)    # NaN: filtros expulsan

    def test_regime_blocks_activation_but_allows_exit(self):
        z, opens = self._z_single([1.5, 1.5, 0.1])
        allowed = np.ones(opens.size, dtype=bool)
        allowed[:4] = False                   # primera hora: régimen extremo
        sides = sig.hysteresis_sides(z, opens, allowed, B11)
        self.assertEqual(sides[3, 0], 0)      # activación bloqueada
        self.assertEqual(sides[7, 0], 1)      # activación al normalizarse
        self.assertEqual(sides[11, 0], 0)     # salida siempre permitida

    def test_b11_liquidity_filters_on_top_of_m2(self):
        b = synthetic_bundle()
        mats, active, F = prep(b)
        z = sig.b11_signal(F, mats, active, "1h", B11)
        rel = F["feat"]["rel_quote"]
        low_rel = np.isfinite(rel) & (rel < 0.5)
        self.assertTrue(np.all(~np.isfinite(z[low_rel])))
        mats["adv_usd"][:, 0] = 1e6           # ADV < 50M: fuera
        z2 = sig.b11_signal(F, mats, active, "1h", B11)
        self.assertTrue(np.all(~np.isfinite(z2[:, 0])))


class B11ScheduleTests(unittest.TestCase):
    def test_forced_flat_daily_and_zero_overnight(self):
        b = synthetic_bundle(n_bars=96 * 10)
        mats, active, F = prep(b)
        shared = shared_for(mats, active, F)
        decided = sch.decided_weights(shared["z"]["1h"], shared["sides"]["1h"], active,
                                      F["beta"], F["rv24"], mats["opens"],
                                      shared["allowed"], RUNTIME, "4h", "4h")
        self.assertEqual(sch.overnight_violations(decided, mats["opens"]), 0)
        day = mats["opens"] // DAY_MS
        n = decided.shape[0]
        for t in range(n - 2):
            if day[t + 2] != day[t + 1]:      # t+1 es la última barra del día
                self.assertEqual(np.abs(decided[t]).sum(), 0.0)

    def test_rebalance_only_on_grid_and_limits(self):
        b = synthetic_bundle(n_bars=96 * 10, seed=3)
        mats, active, F = prep(b)
        shared = shared_for(mats, active, F)
        for reb, reb_ms in sig.REB_MS.items():
            decided = sch.decided_weights(shared["z"]["1h"], shared["sides"]["1h"], active,
                                          F["beta"], F["rv24"], mats["opens"],
                                          shared["allowed"], RUNTIME, "4h", reb)
            is_reb = ((mats["opens"] + M15) % reb_ms) == 0
            day = mats["opens"] // DAY_MS
            n = decided.shape[0]
            for t in range(1, n - 2):
                changed = not np.array_equal(decided[t], decided[t - 1])
                if changed:
                    flat_row = (day[t + 1] != day[min(t + 2, n - 1)]) or (t + 2 >= n)
                    self.assertTrue(is_reb[t] or flat_row,
                                    f"cambio fuera de grid {reb} en t={t}")
            gross = np.abs(decided).sum(axis=1)
            self.assertLessEqual(gross.max(), 1.0 + 1e-9)
            # límite de construcción |net|<=0.05; la banda no-trade (0.05,
            # congelada) puede retener pesos previos y desviar el neto hasta
            # la banda — misma semántica que B10 (el gate usa el promedio)
            net = np.abs(decided.sum(axis=1))
            self.assertLessEqual(net.max(), 0.05 + 0.05 + 1e-6)
            self.assertLessEqual(net.mean(), 0.05)
            self.assertLessEqual(np.abs(decided).max(), 0.15 + 1e-9)

    def test_retention_respects_horizon_and_hysteresis(self):
        # símbolo 0 con señal fuerte sostenida: con H=8h la posición se
        # conserva entre rebalanceos de 2h sin re-competir; al caer la señal
        # bajo la salida, se libera en el siguiente rebalanceo.
        n_sym, hours = 8, 20
        n = hours * 4
        opens = ECO + np.arange(n, dtype=np.int64) * M15
        rng = np.random.default_rng(5)
        z = rng.normal(0, 0.4, (n, n_sym))
        z[:, 0] = 0.0
        for hh in range(hours):
            row = hh * 4 + 3
            z[row, 0] = 2.0 if hh < 10 else 0.1   # fuerte 10h, luego débil
            z[row, 1] = -2.0                       # corto persistente
            z[row, 2] = -1.5
            z[row, 3] = 1.5
        active = np.ones((n, n_sym), dtype=bool)
        beta = np.ones((n, n_sym))
        rv = np.full((n, n_sym), 0.01)
        allowed = np.ones(n, dtype=bool)
        sides = sig.hysteresis_sides(z, opens, allowed, B11)
        decided = sch.decided_weights(z, sides, active, beta, rv, opens,
                                      allowed, RUNTIME, "8h", "2h")
        held0 = decided[:, 0] > 1e-12
        first = np.argmax(held0)
        self.assertTrue(held0.any())
        # mientras la señal es fuerte y la edad < 8h, el símbolo 0 permanece
        span = held0[first:first + 32]
        day = opens // DAY_MS
        for k, h in enumerate(span):
            t = first + k
            flat_row = (t + 2 >= n) or (day[t + 1] != day[min(t + 2, n - 1)])
            if not flat_row and t < 10 * 4:
                self.assertTrue(h, f"posición liberada antes de tiempo en t={t}")
        # con la señal en 0.1 (< salida 0.25) el símbolo termina liberado
        self.assertFalse(held0[-6:].any())

    def test_no_trade_band_005_applied(self):
        prev = np.array([0.10, -0.10, 0.0])
        target = np.array([0.14, -0.10, 0.14])
        from b10alpha import portfolio as pf
        banded = pf.apply_no_trade_band(target, prev, RUNTIME)
        self.assertEqual(banded[0], 0.10)     # |Δ|=0.04 < 0.05 → sin trade
        self.assertEqual(banded[2], 0.14)


class B11CausalityTests(unittest.TestCase):
    def test_no_lookahead_prefix_stability(self):
        """Los pesos decididos hasta t no cambian si el futuro cambia."""
        b1 = synthetic_bundle(n_bars=96 * 20)
        b2 = synthetic_bundle(n_bars=96 * 20, perturb_bar=96 * 15)
        cut = 96 * 15 - 700                    # margen por ventanas trailing (672)
        out = []
        for b in (b1, b2):
            mats, active, F = prep(b)
            shared = shared_for(mats, active, F)
            decided = sch.decided_weights(shared["z"]["1h"], shared["sides"]["1h"],
                                          active, F["beta"], F["rv24"], mats["opens"],
                                          shared["allowed"], RUNTIME, "4h", "2h")
            out.append(decided)
        np.testing.assert_array_equal(out[0][:cut], out[1][:cut],
                                      err_msg="lookahead en señal/histéresis/schedule")

    def test_determinism_same_inputs_same_output(self):
        b = synthetic_bundle(n_bars=96 * 10, seed=11)
        mats, active, F = prep(b)
        outs = []
        for _ in range(2):
            shared = shared_for(mats, active, F)
            decided = sch.decided_weights(shared["z"]["4h"], shared["sides"]["4h"],
                                          active, F["beta"], F["rv24"], mats["opens"],
                                          shared["allowed"], RUNTIME, "2h", "2h")
            res = bt.simulate(mats["opens"], mats["close"], mats["quote"],
                              mats["adv_usd"], mats["funding_applied"], decided,
                              RUNTIME, "TAKER_BASE")
            outs.append(res["pnl_net_series"])
        np.testing.assert_array_equal(outs[0], outs[1])

    def test_horizon_bars_mapping(self):
        self.assertEqual(sig.H_BARS, {"2h": 8, "4h": 16, "8h": 32})
        self.assertEqual(sig.REB_MS, {"2h": 7_200_000, "4h": 14_400_000, "8h": 28_800_000})


class B11CostsAndGateTests(unittest.TestCase):
    def test_adverse_costs_more_and_no_maker_scenarios(self):
        b = synthetic_bundle(seed=13, n_bars=96 * 15)
        mats, active, F = prep(b)
        shared = shared_for(mats, active, F)
        decided = sch.decided_weights(shared["z"]["1h"], shared["sides"]["1h"], active,
                                      F["beta"], F["rv24"], mats["opens"],
                                      shared["allowed"], RUNTIME, "4h", "2h")
        base = bt.simulate(mats["opens"], mats["close"], mats["quote"], mats["adv_usd"],
                           mats["funding_applied"], decided, RUNTIME, "TAKER_BASE")
        adv = bt.simulate(mats["opens"], mats["close"], mats["quote"], mats["adv_usd"],
                          mats["funding_applied"], decided, RUNTIME, "TAKER_ADVERSE")
        if base["turnover_total"] > 0:
            self.assertGreater(adv["costs"], base["costs"])
        self.assertEqual(sorted(RUNTIME["costs"]["scenarios"]), ["TAKER_ADVERSE", "TAKER_BASE"])
        self.assertEqual(B11["costs"]["scenarios_required"], ["TAKER_BASE", "TAKER_ADVERSE"])
        self.assertFalse(B11["costs"]["maker_can_produce_pass"])

    def test_gate_requires_all_12_criteria(self):
        good = {"gross_return": 0.05, "rank_ic_mean": 0.02,
                "rank_ic_positive_fold_fraction": 0.75, "turnover_total": 300.0,
                "net_taker_base": -0.05, "costs_taker_base": 0.06,
                "month_ic_positive_fraction": 0.7, "max_asset_pnl_fraction": 0.2,
                "contributing_symbols": 10, "overnight_violations": 0,
                "sealed_split_access": False, "leakage_checks": "suite focal PASS"}
        ok = camp.evaluate_gate_b11(good, B11)
        self.assertTrue(ok["passes"], ok["gate_failure_reasons"])
        for field, bad_value in (("gross_return", -0.01), ("rank_ic_mean", -0.001),
                                 ("rank_ic_positive_fold_fraction", 0.5),
                                 ("turnover_total", 421.0), ("net_taker_base", -0.11),
                                 ("costs_taker_base", 0.07),
                                 ("month_ic_positive_fraction", 0.5),
                                 ("max_asset_pnl_fraction", 0.5),
                                 ("contributing_symbols", 7),
                                 ("overnight_violations", 1),
                                 ("sealed_split_access", True)):
            bad = dict(good)
            bad[field] = bad_value
            res = camp.evaluate_gate_b11(bad, B11)
            self.assertFalse(res["passes"], field)
            self.assertTrue(res["gate_failure_reasons"], field)

    def test_gate_cost_ratio_requires_positive_gross(self):
        m = {"gross_return": 0.0, "rank_ic_mean": 0.02,
             "rank_ic_positive_fold_fraction": 0.75, "turnover_total": 300.0,
             "net_taker_base": -0.05, "costs_taker_base": 0.0,
             "month_ic_positive_fraction": 0.7, "max_asset_pnl_fraction": 0.2,
             "contributing_symbols": 10, "overnight_violations": 0,
             "sealed_split_access": False, "leakage_checks": "PASS"}
        res = camp.evaluate_gate_b11(m, B11)
        self.assertFalse(res["checks"]["cost_edge_ratio_ok"])


class B11SealedAndBudgetTests(unittest.TestCase):
    def test_sealed_splits_remain_structurally_blocked(self):
        from b10alpha import dataset as ds
        with self.assertRaises(ds.SealedSplitAccessError):
            ds.assert_research_path_allowed(Path("x/dataset/sealed/VALIDATION_BTCUSDT.npz"))
        with self.assertRaises(ds.SealedSplitAccessError):
            ds.assert_research_path_allowed(Path("TEST_ETHUSDT.npz"))
        self.assertFalse(B11["data"]["validation_test_oos_access_allowed"])

    def test_early_stop_rule_frozen_at_9(self):
        self.assertIn("9 trials", B11["trial_budget"]["early_stop_rule"])
        self.assertEqual(B11["trial_budget"]["total_max"], 18)

    def test_runtime_overrides_only_band_walkforward_seeds(self):
        self.assertEqual(RUNTIME["portfolio"]["no_trade_band_weight"], "0.05")
        self.assertEqual(RUNTIME["walkforward"]["n_folds"], 8)
        self.assertEqual(RUNTIME["walkforward"]["embargo_bars_15m"], 96)
        self.assertEqual(RUNTIME["seeds"]["master_seed"], 20260724)
        # los costos B10 se heredan sin tocar
        self.assertEqual(RUNTIME["costs"], B10["costs"])
        self.assertEqual(RUNTIME["splits"], B10["splits"])


if __name__ == "__main__":
    unittest.main()
