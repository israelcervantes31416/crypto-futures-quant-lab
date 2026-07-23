"""B9 focal tests: causal dataset identity, feature no-lookahead, warm-up, NaN.

Feature/causality tests run on deterministic synthetic data (fast). Tests that
need the real 16k-bar TRAIN dataset are skipped when the external data root is
absent (the datasets are gitignored / stored outside the repo).
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

import numpy as np

from b9alpha import dataset as ds
from b9alpha import features as ft

REPO = Path(__file__).resolve().parent.parent
CONFIG = json.loads((REPO / ds.CONFIG_RELATIVE).read_text(encoding="utf-8"))


def _synthetic_symbol(symbol: str, n: int, seed: int, perturb_bar: int | None = None):
    rng = np.random.default_rng(seed)
    steps = rng.normal(0.0, 0.004, size=n)
    close = 100.0 * np.exp(np.cumsum(steps))
    if perturb_bar is not None:
        close[perturb_bar:] *= 1.5  # large future shock
    high = close * (1.0 + np.abs(rng.normal(0.0, 0.002, size=n)))
    low = close * (1.0 - np.abs(rng.normal(0.0, 0.002, size=n)))
    op = np.concatenate([[close[0]], close[:-1]])
    base = np.abs(rng.normal(500.0, 100.0, size=n)) + 1.0
    buy = base * rng.uniform(0.3, 0.7, size=n)
    sell = base - buy
    quote = base * close
    tc = np.abs(rng.normal(300.0, 50.0, size=n)) + 1.0
    funding = np.zeros(n)
    funding[::96] = rng.normal(0.0, 0.0001, size=funding[::96].shape)
    basis = rng.normal(0.0, 0.0005, size=n)
    opens = np.arange(n, dtype=np.int64) * 900000
    rows = [{
        "symbol": symbol, "bar_open_ms": int(opens[i]),
        "decision_time_ms": int(opens[i]) + 900000,
        "mark_open": repr(float(op[i])), "mark_close": repr(float(close[i])),
        "funding_events": "[]", "funding_event_count": 0, "split_label": "TRAIN",
    } for i in range(n)]
    return ds.SymbolData(
        symbol=symbol, opens=opens, t_open=op, t_high=high, t_low=low, t_close=close,
        volume=base, quote_volume=quote, trade_count=tc,
        mark_open=op, mark_high=high, mark_low=low, mark_close=close,
        basis=basis, funding=funding, agg_base=base, agg_quote=quote,
        taker_buy=buy, taker_sell=sell, rows=rows)


def _synthetic_bundle(n=400, perturb_bar=None):
    return {
        "config": CONFIG,
        "data": {
            "BTCUSDT": _synthetic_symbol("BTCUSDT", n, 11, perturb_bar),
            "ETHUSDT": _synthetic_symbol("ETHUSDT", n, 22, perturb_bar),
        },
    }


class B9FeatureCausalityTests(unittest.TestCase):
    def setUp(self):
        self.bundle = _synthetic_bundle(n=400)
        self.feats = ft.build_features(self.bundle)

    def test_feature_count_and_groups_partition_columns(self):
        f = self.feats["BTCUSDT"]
        self.assertEqual(f["X"].shape[1], len(f["names"]))
        covered = sorted(i for idx in f["groups"].values() for i in idx)
        self.assertEqual(covered, list(range(f["X"].shape[1])))
        self.assertEqual(set(f["groups"]), {
            "A_price_trend", "B_volatility", "C_volume_flow",
            "D_funding_basis", "E_classic", "F_structure"})
        for idx in f["groups"].values():
            self.assertGreater(len(idx), 0)

    def test_warmup_rows_invalid_and_valid_rows_finite(self):
        f = self.feats["BTCUSDT"]
        warmup = int(CONFIG["features"]["warmup_bars"])
        self.assertFalse(f["valid"][:warmup].any())
        self.assertTrue(np.all(np.isfinite(f["X"][f["valid"]])))

    def test_no_lookahead_future_perturbation_does_not_change_past(self):
        base = ft.build_features(_synthetic_bundle(n=400))
        perturbed = ft.build_features(_synthetic_bundle(n=400, perturb_bar=300))
        for symbol in ("BTCUSDT", "ETHUSDT"):
            xb = base[symbol]["X"]
            xp = perturbed[symbol]["X"]
            # Rows strictly before the perturbation must be byte-identical.
            np.testing.assert_array_equal(
                np.nan_to_num(xb[:300], nan=-7.0),
                np.nan_to_num(xp[:300], nan=-7.0),
                err_msg=f"{symbol}: future bar leaked into past feature rows")

    def test_features_are_deterministic(self):
        again = ft.build_features(_synthetic_bundle(n=400))
        np.testing.assert_array_equal(self.feats["BTCUSDT"]["X"],
                                      again["BTCUSDT"]["X"])


class B9ConfigTests(unittest.TestCase):
    def test_config_validates_against_schema(self):
        from b2data import artifacts as art
        schema = json.loads((REPO / ds.SCHEMA_RELATIVE).read_text(encoding="utf-8"))
        self.assertEqual(art.validate_json_schema(CONFIG, schema), [])

    def test_safety_authorizations_locked_false(self):
        auth = CONFIG["authorizations"]
        for field in ("validation_consumption_allowed", "test_consumption_allowed",
                      "oos_consumption_allowed", "real_orders_allowed",
                      "real_money_allowed", "mainnet_authenticated_requests_allowed",
                      "mainnet_orders_allowed"):
            self.assertFalse(auth[field], field)

    def test_trial_budget_within_absolute_cap(self):
        b = CONFIG["trial_budget"]
        self.assertEqual(b["total_max"], 48)
        self.assertLessEqual(b["m1_max"] + b["m2_max"] + b["crg_cae_max"], 48)


def _data_present() -> bool:
    try:
        agg = ds.default_aggtrades_root() / "track_b" / "b2" / "aggtrades" / "datasets" \
            / CONFIG["data"]["aggtrades_dataset_id"] / "aggtrades_manifest.json"
        an = ds.default_b34_output_root(REPO) / "analytic" \
            / CONFIG["data"]["analytic_dataset_id"] / "analytic_manifest.json"
        return agg.is_file() and an.is_file()
    except OSError:
        return False


@unittest.skipUnless(_data_present(), "B9 datasets not present (external/gitignored)")
class B9DatasetIdentityTests(unittest.TestCase):
    def test_manifest_hashes_match_freeze(self):
        from b2data import artifacts as art
        an = ds.default_b34_output_root(REPO) / "analytic" \
            / CONFIG["data"]["analytic_dataset_id"] / "analytic_manifest.json"
        agg = ds.default_aggtrades_root() / "track_b" / "b2" / "aggtrades" / "datasets" \
            / CONFIG["data"]["aggtrades_dataset_id"] / "aggtrades_manifest.json"
        self.assertEqual(art.sha256_file(an), CONFIG["data"]["analytic_manifest_sha256"])
        self.assertEqual(art.sha256_file(agg), CONFIG["data"]["aggtrades_manifest_sha256"])


class B9TargetTests(unittest.TestCase):
    def setUp(self):
        from b9alpha import target as tg
        self.tg = tg
        self.sd = _synthetic_symbol("BTCUSDT", 800, 5)
        self.tgt = tg.build_targets(self.sd, CONFIG)

    def test_cost_barrier_positive_and_symbol_specific(self):
        b = self.tg.cost_barrier_bps("BTCUSDT", CONFIG)
        e = self.tg.cost_barrier_bps("ETHUSDT", CONFIG)
        self.assertGreater(b, 0.0)
        self.assertGreater(e, b)  # ETH has higher slippage

    def test_labels_consistent_with_barrier_and_tplus1(self):
        t = self.tgt
        bar = t["cost_barrier"]
        for i in np.nonzero(t["eligible"])[0][:500]:
            f = t["primary_fwd"][i]
            if t["label"][i] == self.tg.LONG:
                self.assertGreater(f, bar)
            elif t["label"][i] == self.tg.SHORT:
                self.assertLess(f, -bar)

    def test_target_uses_only_future_bars(self):
        # perturbing a PAST bar must not change the label at t (target is forward-only)
        from b9alpha import target as tg
        sd2 = _synthetic_symbol("BTCUSDT", 800, 5)
        t0 = 400
        sd2.mark_close[t0 - 5] *= 1.2
        sd2.mark_open[t0 - 5] *= 1.2
        tgt2 = tg.build_targets(sd2, CONFIG)
        self.assertEqual(self.tgt["label"][t0], tgt2["label"][t0])

    def test_eligible_requires_same_day_and_room(self):
        t = self.tgt
        n = self.sd.n
        max_h = max(t["horizons"])
        self.assertTrue(np.all(np.nonzero(t["eligible"])[0] + max_h < n))


class B9ModelTests(unittest.TestCase):
    def setUp(self):
        from b9alpha import target as tg, models as md
        self.md = md
        self.bundle = _synthetic_bundle(n=800)
        self.feats = ft.build_features(self.bundle)
        self.f = self.feats["BTCUSDT"]
        self.tgt = tg.build_targets(self.bundle["data"]["BTCUSDT"], CONFIG)
        m = self.f["valid"] & self.tgt["eligible"]
        self.X = self.f["X"][m]
        self.ycls = self.tgt["label"][m]
        self.yreg = self.tgt["primary_fwd"][m]
        self.reg = md.detect_regime(self.f)[m]

    def _check_proba(self, out):
        ps = np.column_stack([out["p_short"], out["p_flat"], out["p_long"]])
        self.assertTrue(np.allclose(ps.sum(axis=1), 1.0))
        self.assertTrue(np.all(np.isfinite(out["expected_return"])))
        self.assertTrue(np.all(out["q10"] <= out["q90"] + 1e-9))

    def test_m1_calibrated_and_deterministic(self):
        a = self.md.M1Logistic(CONFIG).fit(self.X, self.ycls, self.yreg).predict(self.X)
        b = self.md.M1Logistic(CONFIG).fit(self.X, self.ycls, self.yreg).predict(self.X)
        self._check_proba(a)
        np.testing.assert_array_equal(a["p_long"], b["p_long"])

    def test_m2_gbt_deterministic_given_seed(self):
        a = self.md.M2GBT(CONFIG, seed=7).fit(self.X, self.ycls, self.yreg, barrier=0.001).predict(self.X)
        b = self.md.M2GBT(CONFIG, seed=7).fit(self.X, self.ycls, self.yreg, barrier=0.001).predict(self.X)
        self._check_proba(a)
        np.testing.assert_array_equal(a["expected_return"], b["expected_return"])

    def test_m3_regime_gated_and_abstains(self):
        m = self.md.M3CrgCae(CONFIG, seed=1).fit(self.X, self.ycls, self.yreg, self.reg, barrier=0.001)
        out = m.predict(self.X, self.reg)
        self._check_proba(out)
        self.assertTrue(np.all((out["uncertainty"] >= 0.0) & (out["uncertainty"] <= 1.0)))

    def test_regime_detection_is_causal_shape(self):
        reg = self.md.detect_regime(self.f)
        self.assertEqual(reg.shape[0], self.f["X"].shape[0])
        self.assertTrue(np.all((reg >= 0) & (reg < len(self.md.REGIMES))))


class B9ValidationTests(unittest.TestCase):
    def test_positions_never_flip_directly(self):
        from b9alpha import validation as val
        rng = np.random.default_rng(0)
        sig = rng.choice([-1, 0, 1], size=500)
        req = val.positions_from_signal(sig, time_stop=4)
        for a, b in zip(req[:-1], req[1:]):
            self.assertFalse(a == 1 and b == -1, "direct long->short flip")
            self.assertFalse(a == -1 and b == 1, "direct short->long flip")

    def test_positions_respect_time_stop(self):
        from b9alpha import validation as val
        sig = np.ones(50, dtype=np.int64)
        req = val.positions_from_signal(sig, time_stop=4)
        # a single continuous long signal cannot hold more than time_stop bars in a row
        run = 0
        for r in req:
            run = run + 1 if r == 1 else 0
            self.assertLessEqual(run, 4)

    def test_folds_are_purged_and_embargoed(self):
        from b9alpha import validation as val
        folds = val.make_folds(2000, warmup=96, min_train=400, n_folds=6,
                               embargo=4, purge=4, max_h=4)
        self.assertEqual(len(folds), 6)
        for f in folds:
            self.assertLessEqual(f["train_cutoff"], f["test_start"] - 4 - 4)

    def test_decide_respects_barrier_and_uncertainty(self):
        from b9alpha import validation as val
        out = {"p_long": np.array([0.9, 0.9]), "p_short": np.array([0.02, 0.02]),
               "p_flat": np.array([0.08, 0.08]),
               "expected_return": np.array([0.05, 0.05]),
               "uncertainty": np.array([0.1, 0.99])}
        sig = val.decide(out, barrier=0.001, uncertainty_max=0.6)
        self.assertEqual(sig[0], 1)      # confident, edge > barrier -> LONG
        self.assertEqual(sig[1], 0)      # too uncertain -> abstain FLAT


class B9CampaignTests(unittest.TestCase):
    def test_pbo_and_dsr_in_unit_interval(self):
        from b9alpha import campaign as camp
        rng = np.random.default_rng(0)
        fm = rng.normal(0, 0.01, size=(10, 6))
        pbo = camp.pbo_cscv(fm)
        self.assertTrue(0.0 <= pbo <= 1.0)
        dsr = camp.deflated_sharpe_probability(rng.normal(0, 0.01, 500), 10, list(rng.normal(0, 0.5, 10)))
        self.assertTrue(0.0 <= dsr["dsr_probability"] <= 1.0)

    def test_registry_enforces_budget_and_rejects_duplicates(self):
        from b9alpha import campaign as camp
        reg = camp.TrialRegistry(CONFIG, "2026-07-22")
        spec = {"family": "M1", "seed": 0, "uncertainty_max": "0.6", "drop_groups": []}
        metrics = {"fold_nets": [0.0], "sharpe_base": 0.0}
        reg.register(spec, metrics, 0.0)
        with self.assertRaises(RuntimeError):
            reg.register(spec, metrics, 0.0)  # duplicate

    def test_registry_total_cap_48(self):
        from b9alpha import campaign as camp
        reg = camp.TrialRegistry(CONFIG, "2026-07-22")
        metrics = {"fold_nets": [0.0], "sharpe_base": 0.0}
        made = 0
        for i in range(60):
            fam = "M2" if i < 24 else ("CRG-CAE" if i < 40 else "M1")
            try:
                reg.register({"family": fam, "seed": i, "uncertainty_max": "0.6", "drop_groups": []}, metrics, 0.0)
                made += 1
            except RuntimeError:
                pass
        self.assertLessEqual(len(reg.trials), 48)
        self.assertLessEqual(made, 48)

    def test_gate_requires_all_checks(self):
        from b9alpha import campaign as camp
        good = {"gross_return": 0.1, "net_base": 0.05, "net_adverse": 0.03,
                "maxdd_base": 0.03, "active_days": 100, "cost_fraction_of_gross": 0.3,
                "max_day_pnl_fraction": 0.1, "max_month_pnl_fraction": 0.3,
                "fold_nets": [0.01, 0.02, 0.01, 0.02, 0.01, 0.02]}
        passing = camp.evaluate_gate(good, 0.1, 0.99, CONFIG)
        self.assertTrue(passing["passes"])
        bad = dict(good, net_adverse=-0.01)
        self.assertFalse(camp.evaluate_gate(bad, 0.1, 0.99, CONFIG)["passes"])
        # STRESS can never rescue: a failing net_base stays failed regardless of pbo/dsr
        worse = dict(good, net_base=-0.01)
        self.assertFalse(camp.evaluate_gate(worse, 0.0, 1.0, CONFIG)["passes"])


class B9ShadowForecastTests(unittest.TestCase):
    def setUp(self):
        from b9alpha import shadow as sh
        self.sh = sh
        self.fc = sh.B9DiagnosticForecaster(CONFIG)
        self.sd = _synthetic_symbol("BTCUSDT", 220, 9)

    def test_realtime_feature_parity_single_vs_batch(self):
        b = _synthetic_bundle(n=300)
        ss = ft.single_symbol_features(b["data"]["BTCUSDT"], CONFIG)
        bf = ft.build_features(b)["BTCUSDT"]
        si = {n: i for i, n in enumerate(ss["names"])}
        bi = {n: i for i, n in enumerate(bf["names"])}
        shared = [n for n in ss["names"] if n in bf["names"]]
        self.assertGreater(len(shared), 40)
        for n in shared:
            np.testing.assert_allclose(ss["X"][:, si[n]], bf["X"][:, bi[n]], equal_nan=True,
                                       err_msg=f"parity broken for {n}")

    def test_forecaster_abstains_without_history(self):
        rec = self.fc.forecast("BTCUSDT", int(self.sd.opens[0]))
        self.assertEqual(rec["decision"], "FLAT")
        self.assertEqual(rec["feature_availability"], "INSUFFICIENT_HISTORY")
        self.assertFalse(rec["paper_order"])

    def test_forecaster_valid_and_never_emits_paper_order(self):
        for i in range(self.sd.n):
            self.fc.observe("BTCUSDT", int(self.sd.opens[i]), self.sd.t_open[i],
                            self.sd.t_high[i], self.sd.t_low[i], self.sd.t_close[i], self.sd.volume[i])
            rec = self.fc.forecast("BTCUSDT", int(self.sd.opens[i]))
            self.assertFalse(rec["paper_order"])
            self.assertFalse(rec["paper_fill"])
            self.assertAlmostEqual(rec["p_long"] + rec["p_short"] + rec["p_flat"], 1.0, places=6)
            self.assertIn(rec["decision"], ("LONG", "SHORT", "FLAT"))
            self.assertGreaterEqual(rec["cost_barrier"], 0.0)

    def test_shadow_runner_defaults_block_model_paper_orders(self):
        # The subclass must not permit model paper orders in diagnostic mode.
        self.assertIn(self.sh.DIAGNOSTIC, ("B9_DIAGNOSTIC_FORECAST",))
        # a fresh forecaster reports no model paper orders in its counters contract
        self.assertEqual(self.fc.forecast("BTCUSDT", 0)["paper_order"], False)


class B9ResultEvidenceTests(unittest.TestCase):
    RESULT = REPO / "docs" / "gates" / "b9" / "evidence" / "B9_PREDICTIVE_TRAIN_RESULT_2026-07-22.json"
    RESULT_SCHEMA = REPO / "schemas" / "track_b_b9_predictive_result.schema.json"

    @unittest.skipUnless((REPO / "docs/gates/b9/evidence/B9_PREDICTIVE_TRAIN_RESULT_2026-07-22.json").is_file(),
                         "B9 TRAIN result evidence not present")
    def test_evidence_validates_and_is_safe(self):
        from b2data import artifacts as art
        evidence = json.loads(self.RESULT.read_text(encoding="utf-8"))
        schema = json.loads(self.RESULT_SCHEMA.read_text(encoding="utf-8"))
        self.assertEqual(art.validate_json_schema(evidence, schema), [])
        s = evidence["safety"]
        for k in ("real_money_used", "mainnet_authenticated", "validation_consumed",
                  "test_consumed", "oos_consumed", "profitable_strategy_demonstrated"):
            self.assertFalse(s[k], k)
        self.assertEqual(s["exchange_orders"], 0)
        self.assertLessEqual(evidence["trial_budget"]["used"], 48)
        passers = [t for t in evidence["trials"] if t["gate_passes"]]
        if evidence["state"] == "B9_CLOSED_NO_PASS":
            self.assertEqual(passers, [])
            self.assertIsNone(evidence["selected_candidate"])
        else:
            self.assertIsNotNone(evidence["selected_candidate"])


if __name__ == "__main__":
    unittest.main()
