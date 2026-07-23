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
    return ds.SymbolData(
        symbol=symbol, opens=opens, t_open=op, t_high=high, t_low=low, t_close=close,
        volume=base, quote_volume=quote, trade_count=tc,
        mark_open=op, mark_high=high, mark_low=low, mark_close=close,
        basis=basis, funding=funding, agg_base=base, agg_quote=quote,
        taker_buy=buy, taker_sell=sell, rows=[])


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


if __name__ == "__main__":
    unittest.main()
