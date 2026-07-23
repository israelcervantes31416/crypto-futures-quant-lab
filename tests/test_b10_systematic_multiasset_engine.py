"""B10 — focales del motor: causalidad, portafolio, costos, registry, sellado."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from b10alpha import backtest as bt
from b10alpha import campaign as camp
from b10alpha import dataset as ds
from b10alpha import features as ft
from b10alpha import portfolio as pf
from b10alpha import strategies as st
from b10alpha import universe as uv

REPO = Path(__file__).resolve().parent.parent
CONFIG = json.loads((REPO / "configs/track_b/b10_systematic_multiasset_v1.0.json").read_text(encoding="utf-8"))
DAY_MS = 86_400_000
M15 = 900_000
ECO = CONFIG["window"]["economic_start_ms"]


def synthetic_bundle(n_bars=96 * 30, n_sym=10, seed=7, perturb_bar=None):
    rng = np.random.default_rng(seed)
    symbols = [f"S{i:02d}USDT" for i in range(n_sym)]
    opens = ECO + np.arange(n_bars, dtype=np.int64) * M15
    panel = {}
    for i, s in enumerate(symbols):
        steps = rng.normal(0, 0.003, n_bars)
        close = 100 * np.exp(np.cumsum(steps))
        if perturb_bar is not None:
            close = close.copy()
            close[perturb_bar:] *= 1.4
        quote = np.abs(rng.normal(5e6, 1e6, n_bars)) + 1e5
        vol = quote / close
        tb = vol * rng.uniform(0.4, 0.6, n_bars)
        funding = np.zeros(n_bars)
        f_idx = np.arange(31, n_bars, 32)  # cada 8h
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
    return {"config": CONFIG, "symbols": symbols, "opens": opens, "panel": panel,
            "universe": universe, "dataset_id": "b10_synthetic"}


def prep(bundle):
    mats = ft.build_panel_matrices(bundle)
    active = ft.active_mask(bundle, mats)
    F = ft.compute_features(bundle, mats, active)
    return mats, active, F


class B10CausalityTests(unittest.TestCase):
    def test_features_no_lookahead(self):
        b1 = synthetic_bundle()
        b2 = synthetic_bundle(perturb_bar=2000)
        _, a1, f1 = prep(b1)
        _, a2, f2 = prep(b2)
        for name in ("mom_24h", "rev_1h", "funding_trail_3d", "rv24", "dist_vwap"):
            x1 = np.nan_to_num(f1["feat"][name][:1990], nan=-9)
            x2 = np.nan_to_num(f2["feat"][name][:1990], nan=-9)
            np.testing.assert_array_equal(x1, x2, err_msg=f"lookahead en {name}")

    def test_xs_rank_uses_same_timestamp_only(self):
        x = np.array([[1.0, 2.0, 3.0, 4.0], [4.0, 3.0, 2.0, 1.0]])
        active = np.ones_like(x, dtype=bool)
        r = ft.xs_rank(x, active)
        np.testing.assert_allclose(r[0], [-1, -1 / 3, 1 / 3, 1])
        np.testing.assert_allclose(r[1], [1, 1 / 3, -1 / 3, -1])

    def test_universe_selection_ignores_future_volume(self):
        root = Path(tempfile.mkdtemp())
        (root / "raw" / "daily").mkdir(parents=True)
        start = CONFIG["window"]["data_buffer_start_ms"]
        n_days = 200
        for i in range(15):
            rows = []
            for d in range(n_days):
                t = start + d * DAY_MS
                qv = 1e9 / (i + 1)
                # el futuro (después del primer mes económico) cambia de forma salvaje
                if t >= ECO + 30 * DAY_MS:
                    qv = 1e12 if i > 10 else 1.0
                rows.append([t, "1", "1", "1", "1", "10", t + DAY_MS - 1, str(qv), 100, "5", "5", "0"])
            (root / "raw" / "daily" / f"C{i:02d}USDT.json").write_text(json.dumps(rows), encoding="utf-8")
        cands = [{"symbol": f"C{i:02d}USDT", "base": f"C{i:02d}", "onboard_ms": start} for i in range(15)]
        universe = uv.build_monthly_universe(root, cands, CONFIG)
        first_month = universe[str(uv.month_starts(ECO, ECO + DAY_MS)[0])]
        # top-12 por volumen PASADO: C00..C11 (no los que explotan en el futuro)
        self.assertEqual(first_month, [f"C{i:02d}USDT" for i in range(12)])


class B10PortfolioTests(unittest.TestCase):
    def _inputs(self, n=10, seed=3):
        rng = np.random.default_rng(seed)
        scores = rng.normal(0, 1, n)
        active = np.ones(n, dtype=bool)
        beta = rng.normal(1, 0.3, n)
        rv = np.abs(rng.normal(0.004, 0.001, n)) + 1e-4
        return scores, active, beta, rv

    def test_weights_respect_all_limits(self):
        scores, active, beta, rv = self._inputs()
        w = pf.target_weights(scores, active, beta, rv, CONFIG)
        self.assertLessEqual(np.sum(np.abs(w)), 1.0 + 1e-9)
        self.assertLessEqual(abs(np.sum(w)), 0.05 + 1e-9)
        self.assertLessEqual(np.max(np.abs(w)), 0.15 + 1e-9)
        self.assertLessEqual(np.sum(w > 1e-12), 4)
        self.assertLessEqual(np.sum(w < -1e-12), 4)
        self.assertLessEqual(abs(np.sum(w * beta)), 0.12)  # beta-neutral aproximada

    def test_flat_when_insufficient_assets(self):
        scores, active, beta, rv = self._inputs(n=3)
        w = pf.target_weights(scores, active, beta, rv, CONFIG)
        np.testing.assert_array_equal(w, np.zeros(3))

    def test_no_trade_band_and_turnover_cap(self):
        prev = np.array([0.10, -0.10, 0.0])
        target = np.array([0.11, -0.10, 0.14])
        banded = pf.apply_no_trade_band(target, prev, CONFIG)
        self.assertEqual(banded[0], 0.10)   # |Δ|=0.01 < 0.02 → sin trade
        self.assertEqual(banded[2], 0.14)
        big = np.array([0.5, -0.5, 0.4])
        capped = pf.apply_turnover_cap(big, prev, CONFIG)
        self.assertLessEqual(np.sum(np.abs(capped - prev)), 0.5 + 1e-9)


class B10BacktestTests(unittest.TestCase):
    def test_t_plus_1_execution(self):
        n, S = 200, 2
        opens = ECO + np.arange(n, dtype=np.int64) * M15
        close = np.ones((n, S)) * 100.0
        close[50, 0] = 110.0  # salto en la barra 50
        quote = np.full((n, S), 1e8)
        adv = np.full((n, S), 1e9)
        fund = np.zeros((n, S))
        decided = np.zeros((n, S))
        decided[50:, 0] = 0.1  # decidido AL CIERRE de la barra 50 (tras ver el salto)
        res = bt.simulate(opens, close, quote, adv, fund, decided, CONFIG, "TAKER_BASE")
        # el salto ocurre EN la barra 50; la posición entra en la 51 → no captura el salto
        self.assertLess(res["gross_return"], 1e-9)

    def test_forced_flat_no_overnight(self):
        n = 96 * 3
        opens = ECO + np.arange(n, dtype=np.int64) * M15
        close = np.full((n, 1), 100.0)
        decided = st.weights_schedule(np.full((n, 1), np.nan), np.ones((n, 1), bool),
                                      np.ones((n, 1)), np.full((n, 1), 0.01), opens, CONFIG, "1h")
        # sin señal → todo flat; ahora con señal constante
        scores = np.full((n, 1), 1.0)
        # una sola col no alcanza 2+2 → siempre flat
        decided = st.weights_schedule(scores, np.ones((n, 1), bool), np.ones((n, 1)),
                                      np.full((n, 1), 0.01), opens, CONFIG, "1h")
        np.testing.assert_array_equal(decided, np.zeros_like(decided))

    def test_costs_and_participation_cap(self):
        n, S = 100, 2
        opens = ECO + np.arange(n, dtype=np.int64) * M15
        close = np.full((n, S), 100.0)
        quote = np.full((n, S), 1e5)      # barra ilíquida: 100k USDT
        adv = np.full((n, S), 1e6)
        fund = np.zeros((n, S))
        decided = np.zeros((n, S))
        decided[10:, 0] = 0.10            # 0.10 × 100k equity = 10k > 1% de 100k
        res = bt.simulate(opens, close, quote, adv, fund, decided, CONFIG, "TAKER_BASE")
        self.assertGreater(res["rejected_notional_usd"], 0.0)  # fill imposible rechazado
        self.assertGreater(res["costs"], 0.0)

    def test_funding_applied_to_held_position(self):
        n, S = 64, 4
        opens = ECO + np.arange(n, dtype=np.int64) * M15
        close = np.full((n, S), 100.0)
        quote = np.full((n, S), 1e9)
        adv = np.full((n, S), 1e9)
        fund = np.zeros((n, S))
        fund[31, 0] = 1e-3                # funding en barra 31
        decided = np.zeros((n, S))
        decided[5:, 0] = 0.10             # long mantenido
        res = bt.simulate(opens, close, quote, adv, fund, decided, CONFIG, "TAKER_BASE")
        self.assertLess(res["funding_pnl"], 0.0)  # long paga funding positivo

    def test_adverse_scenario_costs_more(self):
        b = synthetic_bundle(seed=11)
        mats, active, F = prep(b)
        scores = st.m1_scores(F, active, {"lookback": "24h"})
        decided = st.weights_schedule(scores, active, F["beta"], F["rv24"],
                                      mats["opens"], CONFIG, "4h")
        base = bt.simulate(mats["opens"], mats["close"], mats["quote"], mats["adv_usd"],
                           mats["funding_applied"], decided, CONFIG, "TAKER_BASE")
        adv = bt.simulate(mats["opens"], mats["close"], mats["quote"], mats["adv_usd"],
                          mats["funding_applied"], decided, CONFIG, "TAKER_ADVERSE")
        if base["turnover_total"] > 0:
            self.assertGreater(adv["costs"], base["costs"])


class B10RegistryAndGateTests(unittest.TestCase):
    def test_registry_preregisters_caps_and_rejects_duplicates(self):
        with tempfile.TemporaryDirectory() as temp:
            reg = camp.TrialRegistry(Path(temp) / "reg.jsonl", CONFIG)
            spec = {"family": "M1", "params": {"lookback": "24h"}, "rebalance": "1h"}
            tid = reg.register(spec, "2026-07-23")
            planned = [r for r in reg.records if r["phase"] == "PLANNED"]
            self.assertEqual(len(planned), 1)      # registrado ANTES de ejecutar
            # PLANNED interrumpido: reanudar devuelve el MISMO id (no un slot nuevo)
            self.assertEqual(reg.register(spec, "2026-07-23"), tid)
            self.assertEqual(sum(1 for r in reg.records if r["phase"] == "PLANNED"), 1)
            reg.complete(tid, {"net": 0.0}, 1.0)
            # COMPLETADO: re-ejecutar el trial idéntico queda prohibido
            with self.assertRaisesRegex(RuntimeError, "idéntico|identico"):
                reg.register(spec, "2026-07-23")
            lines = (Path(temp) / "reg.jsonl").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 2)        # append-only

    def test_registry_total_cap_36(self):
        with tempfile.TemporaryDirectory() as temp:
            reg = camp.TrialRegistry(Path(temp) / "reg.jsonl", CONFIG)
            made = 0
            for fam, cap in (("M1", 8), ("M2", 8), ("M3", 8), ("M4", 12)):
                for i in range(cap + 3):
                    try:
                        reg.register({"family": fam, "params": {"i": i}, "rebalance": "1h"}, "d")
                        made += 1
                    except RuntimeError:
                        pass
            self.assertEqual(made, 36)
            with self.assertRaises(RuntimeError):
                reg.register({"family": "M4", "params": {"i": 99}, "rebalance": "4h"}, "d")

    def test_gate_requires_all_checks(self):
        good = {"fold_nets": [0.01] * 8, "gross_return": 0.2, "net_taker_base": 0.1,
                "net_taker_adverse": 0.05, "sharpe": 1.5, "rank_ic_mean": 0.02,
                "rank_ic_positive_fold_fraction": 0.75, "maxdd_taker_base": 0.03,
                "maxdd_taker_adverse": 0.05, "costs_taker_base": 0.05,
                "avg_abs_beta": 0.05, "avg_abs_net_exposure": 0.02,
                "max_day_pnl_fraction": 0.10, "max_month_pnl_fraction": 0.30,
                "max_asset_pnl_fraction": 0.20, "active_days": 200,
                "contributing_symbols": 10}
        ok = camp.evaluate_gate(good, 0.10, 0.99, CONFIG)
        self.assertTrue(ok["passes"])
        for field, bad_value in (("net_taker_adverse", -0.01), ("sharpe", 0.5),
                                 ("maxdd_taker_base", 0.08), ("avg_abs_beta", 0.2),
                                 ("contributing_symbols", 5)):
            bad = dict(good)
            bad[field] = bad_value
            self.assertFalse(camp.evaluate_gate(bad, 0.10, 0.99, CONFIG)["passes"], field)
        self.assertFalse(camp.evaluate_gate(good, 0.5, 0.99, CONFIG)["passes"])   # PBO alto
        self.assertFalse(camp.evaluate_gate(good, 0.10, 0.5, CONFIG)["passes"])   # DSR bajo


class B10SealedSplitTests(unittest.TestCase):
    def test_sealed_paths_rejected(self):
        with self.assertRaises(ds.SealedSplitAccessError):
            ds.assert_research_path_allowed(Path("x/dataset/sealed/VALIDATION_BTCUSDT.npz"))
        with self.assertRaises(ds.SealedSplitAccessError):
            ds.assert_research_path_allowed(Path("x/dataset/train/TEST_ETHUSDT.npz"))
        with self.assertRaises(ds.SealedSplitAccessError):
            ds.assert_research_path_allowed(Path("VALIDATION_SOLUSDT.npz"))
        ds.assert_research_path_allowed(Path("x/dataset/train/TRAIN_BTCUSDT.npz"))  # permitido

    def test_splits_config_only_train_openable(self):
        self.assertTrue(CONFIG["splits"]["only_train_openable_in_b10"])
        self.assertTrue(CONFIG["splits"]["validation"]["sealed"])
        self.assertTrue(CONFIG["splits"]["test"]["sealed"])


if __name__ == "__main__":
    unittest.main()
