"""Offline focal guards for B5-C06 microstructure flow continuation (TRAIN only).

Fixtures are synthetic and tiny; no network, no real datasets, no economics beyond
the canonical backtester on a small synthetic B34 config. The gate protects the
single authorized run: anti-lookahead, 1m->15m alignment, entry/exit, coverage
policy, recovery, DATA_QUALITY_EXIT, holding cap, execution lag, TRAIN-only and
reproducibility.
"""
from __future__ import annotations

import copy
import csv
import io
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np

from b5 import c06_microstructure_flow as c06

INTERVAL = 900_000
MINUTE = 60_000
WIN = 96


def frozen_config(n_bars: int, start: int = 0) -> dict:
    return {
        "data": {"train_start_ms": start, "train_end_ms_exclusive": start + n_bars * INTERVAL,
                 "interval_ms": INTERVAL, "source_interval_ms": MINUTE,
                 "source_bars_per_decision_bar": 15, "bars_per_utc_day": 96,
                 "expected_train_bars_per_symbol": n_bars},
        "features": {"dtype": "float64", "epsilon": "1e-12", "flow_z_window_bars": 96,
                     "volume_z_window_bars": 96, "rolling_excludes_current_bar": True,
                     "std_floor": "1e-12", "return_lookback_bars": 4,
                     "close_source": "AGGTRADES_15M_CLOSE"},
        "entry": {"flow_z_long_min": "1.5", "flow_z_short_max": "-1.5", "volume_z_min": "0.5"},
        "coverage_policy": {"base_gap_max": "0.005", "quote_gap_max": "0.005",
                            "window_bars": 2, "window_minutes": 30,
                            "recovery_consecutive_clean_bars": 2},
        "strategy": {"execution_lag_bars": 1, "max_hold_bars": 4, "allowed_exposures": [-1, 0, 1],
                     "same_bar_execution_allowed": False, "overnight_allowed": False,
                     "reentry_while_open_allowed": False, "reversal_allowed": False},
        "costs": {"fee_taker_per_side": "0.0005",
                  "scenarios": {"BASE": {"BTCUSDT": 1, "ETHUSDT": 2},
                                "ADVERSE": {"BTCUSDT": 3, "ETHUSDT": 5},
                                "STRESS": {"BTCUSDT": 8, "ETHUSDT": 12}}},
    }


def make_inputs(n: int, *, start: int = 0):
    """Baseline: tiny alternating flow/volume (nonzero std), clean coverage, flat close."""
    opens = np.array([start + i * INTERVAL for i in range(n)], dtype=np.int64)
    total_base = np.full(n, 100.0)
    # small alternating perturbation so rolling std > floor
    total_base += 0.01 * np.array([(-1) ** i for i in range(n)], dtype=np.float64)
    taker_buy = total_base / 2 + 0.001 * np.array([(-1) ** i for i in range(n)], dtype=np.float64)
    taker_sell = total_base - taker_buy
    total_quote = total_base * 100.0
    close = np.full(n, 100.0)
    agg = {"opens": opens, "total_base": total_base.copy(), "total_quote": total_quote.copy(),
           "taker_buy": taker_buy.copy(), "taker_sell": taker_sell.copy(),
           "close": close.copy(), "n": n}
    kb = total_base.copy()  # kline base == agg base -> coverage clean by construction
    kq = total_quote.copy()
    return agg, kb, kq


def b34_rows(symbol: str, agg: dict, kb, kq, config: dict, split="TRAIN") -> list[dict]:
    rows = []
    start = config["data"]["train_start_ms"]
    for i in range(agg["n"]):
        opened = start + i * INTERVAL
        rows.append({"symbol": symbol, "split_label": split, "bar_open_ms": opened,
                     "decision_time_ms": opened + INTERVAL, "volume": repr(float(kb[i])),
                     "quote_volume": repr(float(kq[i]))})
    return rows


class FeatureCausalityTests(unittest.TestCase):
    def test_rolling_windows_exclude_current_bar_and_have_no_lookahead(self):
        n = 110
        cfg = frozen_config(n)
        agg, kb, kq = make_inputs(n)
        f1 = c06.compute_features(agg, kb, kq, cfg)
        # mutate strictly-future bars t>=100; feature at t=99 must be unchanged (no lookahead)
        agg2 = copy.deepcopy(agg)
        for t in range(100, n):
            agg2["total_base"][t] += 5000.0
            agg2["taker_buy"][t] += 5000.0
            agg2["close"][t] *= 2
        f2 = c06.compute_features(agg2, kb, kq, cfg)
        self.assertTrue(math.isclose(f1["flow_z"][99], f2["flow_z"][99], rel_tol=0, abs_tol=0)
                        or (math.isnan(f1["flow_z"][99]) and math.isnan(f2["flow_z"][99])))
        self.assertEqual(f1["ret4"][99], f2["ret4"][99])
        # z-score at t excludes bar t itself: a spike only at t changes flow_z[t] but not flow_z[t-1]
        agg3 = copy.deepcopy(agg); agg3["taker_buy"][100] = agg3["total_base"][100]  # extreme buy at 100
        f3 = c06.compute_features(agg3, kb, kq, cfg)
        self.assertEqual(f1["flow_z"][99], f3["flow_z"][99])  # earlier bar unaffected
        self.assertNotAlmostEqual(f1["flow_z"][100], f3["flow_z"][100])

    def test_features_invalid_before_warmup(self):
        n = 110; cfg = frozen_config(n); agg, kb, kq = make_inputs(n)
        f = c06.compute_features(agg, kb, kq, cfg)
        self.assertFalse(bool(f["valid"][95]))
        self.assertTrue(bool(f["valid"][100]))


class EntryExitTests(unittest.TestCase):
    def _spike(self, n, t, *, buy: bool, up: bool):
        agg, kb, kq = make_inputs(n)
        # volume spike at t (volume_z high) and flow spike toward buy/sell
        agg["total_base"][t] = 400.0
        agg["taker_buy"][t] = 380.0 if buy else 20.0
        agg["taker_sell"][t] = agg["total_base"][t] - agg["taker_buy"][t]
        agg["total_quote"][t] = agg["total_base"][t] * 100.0
        kb[t] = agg["total_base"][t]; kq[t] = agg["total_quote"][t]  # keep coverage clean
        # ret4 sign: raise/lower close over the last 4 bars
        for j in range(t - 3, t + 1):
            agg["close"][j] = 100.0 + (1.0 if up else -1.0) * (j - (t - 4))
        return agg, kb, kq

    def test_long_entry_requested_then_executed_next_bar(self):
        n = 110; cfg = frozen_config(n); t = 100
        agg, kb, kq = self._spike(n, t, buy=True, up=True)
        build = c06.build_symbol(symbol="AAA", b34_rows=b34_rows("AAA", agg, kb, kq, cfg),
                                 agg=agg, config=cfg)
        sig = build["signals"]
        self.assertEqual(sig[t]["raw_signal"], "LONG")
        self.assertEqual(sig[t]["requested_exposure"], 1)      # requested at t (close of t)
        self.assertEqual(sig[t]["executed_exposure"], 0)       # not same-bar
        self.assertEqual(sig[t + 1]["executed_exposure"], 1)   # executed next bar (lag 1)

    def test_short_entry_symmetric(self):
        n = 110; cfg = frozen_config(n); t = 100
        agg, kb, kq = self._spike(n, t, buy=False, up=False)
        build = c06.build_symbol(symbol="AAA", b34_rows=b34_rows("AAA", agg, kb, kq, cfg),
                                 agg=agg, config=cfg)
        self.assertEqual(build["signals"][t]["raw_signal"], "SHORT")
        self.assertEqual(build["signals"][t]["requested_exposure"], -1)
        self.assertEqual(build["signals"][t + 1]["executed_exposure"], -1)

    def test_holding_capped_at_four_bars(self):
        n = 115; cfg = frozen_config(n); t = 100
        agg, kb, kq = self._spike(n, t, buy=True, up=True)
        build = c06.build_symbol(symbol="AAA", b34_rows=b34_rows("AAA", agg, kb, kq, cfg),
                                 agg=agg, config=cfg)
        ex = [s["executed_exposure"] for s in build["signals"]]
        held = [i for i, e in enumerate(ex) if e == 1]
        self.assertEqual(held, [t + 1, t + 2, t + 3, t + 4])   # exactly 4 executed bars
        self.assertEqual(ex[t + 5], 0)

    def test_no_reentry_while_position_open(self):
        n = 115; cfg = frozen_config(n)
        agg, kb, kq = self._spike(n, 100, buy=True, up=True)
        # second buy spike at 102 while position is open must not create a new entry/flip
        agg["total_base"][102] = 400.0; agg["taker_buy"][102] = 380.0
        agg["taker_sell"][102] = 20.0; agg["total_quote"][102] = 40000.0
        kb[102] = 400.0; kq[102] = 40000.0
        build = c06.build_symbol(symbol="AAA", b34_rows=b34_rows("AAA", agg, kb, kq, cfg),
                                 agg=agg, config=cfg)
        # while held, requested stays == executed (hold), never a fresh entry
        self.assertEqual(build["signals"][102]["reason"], "POSITION_HELD")


class CoveragePolicyTests(unittest.TestCase):
    def test_coverage_gap_blocks_entry(self):
        n = 110; cfg = frozen_config(n); t = 100
        agg, kb, kq = EntryExitTests()._spike(n, t, buy=True, up=True)
        # inject a >0.5% base gap at t (aggTrades below kline) -> not clean -> entry blocked
        kb[t] = agg["total_base"][t] * 1.02
        build = c06.build_symbol(symbol="AAA", b34_rows=b34_rows("AAA", agg, kb, kq, cfg),
                                 agg=agg, config=cfg)
        self.assertEqual(build["signals"][t]["coverage_clean"], "false")
        self.assertEqual(build["signals"][t]["requested_exposure"], 0)
        self.assertIn(build["signals"][t]["reason"], {"COVERAGE_BLOCKED", "FLAT_NO_SIGNAL"})

    def test_recovery_requires_two_consecutive_clean_bars(self):
        n = 110; cfg = frozen_config(n); t = 100
        agg, kb, kq = EntryExitTests()._spike(n, t, buy=True, up=True)
        kb[t - 1] = agg["total_base"][t - 1] * 1.02  # bar t-1 unclean -> only 1 clean at t
        build = c06.build_symbol(symbol="AAA", b34_rows=b34_rows("AAA", agg, kb, kq, cfg),
                                 agg=agg, config=cfg)
        self.assertEqual(build["signals"][t]["entry_coverage_ok"], "false")
        self.assertEqual(build["signals"][t]["requested_exposure"], 0)

    def test_data_quality_exit_closes_open_position(self):
        n = 115; cfg = frozen_config(n); t = 100
        agg, kb, kq = EntryExitTests()._spike(n, t, buy=True, up=True)
        # position executes at t+1; make bar t+2 unclean -> DATA_QUALITY_EXIT
        kb[102] = agg["total_base"][102] * 1.02
        build = c06.build_symbol(symbol="AAA", b34_rows=b34_rows("AAA", agg, kb, kq, cfg),
                                 agg=agg, config=cfg)
        self.assertEqual(build["signals"][102]["executed_exposure"], 1)   # still open at 102
        self.assertEqual(build["signals"][102]["data_quality_exit"], "true")
        self.assertEqual(build["signals"][102]["requested_exposure"], 0)  # exit requested
        self.assertEqual(build["signals"][103]["executed_exposure"], 0)   # closed next bar


class ForcedFlatAndTrainOnlyTests(unittest.TestCase):
    def test_forced_flat_bar_has_zero_execution(self):
        # bar index 95 = 23:45 UTC (forced-flat) when start is a day boundary
        n = 200; cfg = frozen_config(n)
        agg, kb, kq = EntryExitTests()._spike(n, 92, buy=True, up=True)
        build = c06.build_symbol(symbol="AAA", b34_rows=b34_rows("AAA", agg, kb, kq, cfg),
                                 agg=agg, config=cfg)
        # bar 95 is the 23:45 forced-flat bar
        self.assertTrue(c06.backtester.is_forced_flat_bar(int(agg["opens"][95])))
        self.assertEqual(build["signals"][95]["forced_flat"], "true")
        self.assertEqual(build["signals"][95]["executed_exposure"], 0)

    def test_non_train_rows_are_rejected(self):
        n = 110; cfg = frozen_config(n); agg, kb, kq = make_inputs(n)
        rows = b34_rows("AAA", agg, kb, kq, cfg, split="VALIDATION")
        with self.assertRaises(c06.CandidateIntegrityError):
            c06.build_symbol(symbol="AAA", b34_rows=rows, agg=agg, config=cfg)

    def test_reproducible_signals(self):
        n = 110; cfg = frozen_config(n); t = 100
        agg, kb, kq = EntryExitTests()._spike(n, t, buy=True, up=True)
        b1 = c06.build_symbol(symbol="AAA", b34_rows=b34_rows("AAA", agg, kb, kq, cfg), agg=agg, config=cfg)
        b2 = c06.build_symbol(symbol="AAA", b34_rows=b34_rows("AAA", agg, kb, kq, cfg), agg=agg, config=cfg)
        self.assertEqual(b1["signals_csv_bytes"], b2["signals_csv_bytes"])


def synthetic_b34_config():
    return {
        "interval_ms": INTERVAL,
        "execution": {"execution_lag_bars": 1, "same_bar_execution_allowed": False,
                      "lookahead_allowed": False, "overnight_allowed": False,
                      "force_flat_daily": True, "allowed_exposures": [-1, 0, 1]},
        "costs": {"fee_taker_per_side": "0.0005",
                  "residual_slippage_bps_per_side": {"BTCUSDT": 1, "ETHUSDT": 2}},
    }


def engine_rows(symbol, agg, kb, kq, config):
    rows = b34_rows(symbol, agg, kb, kq, config)
    for i, r in enumerate(rows):
        r["mark_open"] = "100"
        r["mark_close"] = "100.5" if (i % 7) else "99.5"  # small non-flat marks
        r["funding_events"] = "[]"
        r["funding_event_count"] = 0
    return rows


class EngineSeamIntegrationTests(unittest.TestCase):
    def test_build_targets_replay_matches_engine_and_no_violations(self):
        n = 200; cfg = frozen_config(n); t = 100
        agg, kb, kq = EntryExitTests()._spike(n, t, buy=True, up=True)
        rows = engine_rows("BTCUSDT", agg, kb, kq, cfg)
        build = c06.build_symbol(symbol="BTCUSDT", b34_rows=rows, agg=agg, config=cfg)
        b34cfg = synthetic_b34_config()
        for scenario in ("BASE", "ADVERSE"):
            engine = c06.backtester.run_backtest(
                rows, build["targets"], symbol="BTCUSDT",
                config=c06._scenario_b34_config(b34cfg, cfg, scenario))
            # engine's independently-replayed executed path equals build_symbol's path
            eng_exec = [int(r["executed_exposure"]) for r in engine["rows"]]
            build_exec = [s["executed_exposure"] for s in build["signals"]]
            self.assertEqual(eng_exec, build_exec)
            tech = c06.derive_technical_violations(build, engine["rows"], cfg)
            self.assertEqual(sum(tech[f] for f in c06.TECHNICAL_COUNT_FIELDS[:8]), 0)
            summ = c06.summarize_result(scenario=scenario, symbol="BTCUSDT", build=build,
                                        engine_result=engine, config=cfg, fingerprint="x" * 16,
                                        execution_commit_sha="a" * 40)
            self.assertEqual(summ["scenario"], scenario)
            self.assertGreaterEqual(summ["entries"], 1)
            self.assertLessEqual(summ["maximum_holding_bars"], 4)

    def test_scenario_differs_only_in_slippage_not_exposure(self):
        n = 200; cfg = frozen_config(n)
        agg, kb, kq = EntryExitTests()._spike(n, 100, buy=True, up=True)
        rows = engine_rows("BTCUSDT", agg, kb, kq, cfg)
        build = c06.build_symbol(symbol="BTCUSDT", b34_rows=rows, agg=agg, config=cfg)
        b34cfg = synthetic_b34_config()
        base = c06.backtester.run_backtest(rows, build["targets"], symbol="BTCUSDT",
                                           config=c06._scenario_b34_config(b34cfg, cfg, "BASE"))
        adverse = c06.backtester.run_backtest(rows, build["targets"], symbol="BTCUSDT",
                                              config=c06._scenario_b34_config(b34cfg, cfg, "ADVERSE"))
        base_path = [(r["requested_exposure"], r["executed_exposure"]) for r in base["rows"]]
        adv_path = [(r["requested_exposure"], r["executed_exposure"]) for r in adverse["rows"]]
        self.assertEqual(base_path, adv_path)                         # same exposures
        self.assertGreater(base["summary"]["total_slippage"], "0")    # adverse costs more (both > 0)
        self.assertNotEqual(base["summary"]["total_slippage"], adverse["summary"]["total_slippage"])

    def test_fee_mismatch_is_rejected(self):
        cfg = frozen_config(110)
        bad = synthetic_b34_config(); bad["costs"]["fee_taker_per_side"] = "0.0002"
        with self.assertRaises(c06.CandidateIntegrityError):
            c06._scenario_b34_config(bad, cfg, "BASE")


class AggregationAlignmentTests(unittest.TestCase):
    def test_1m_to_15m_aggregation(self):
        cfg = frozen_config(2)  # 2 15m bars -> 30 1m minutes
        cfg["data"]["train_start_ms"] = 0
        cfg["data"]["train_end_ms_exclusive"] = 30 * MINUTE
        with tempfile.TemporaryDirectory() as tmp:
            ds = Path(tmp) / "track_b" / "b2" / "aggtrades" / "datasets" / "x" / "microstructure"
            ds.mkdir(parents=True)
            cols = ["symbol", "minute_open_ms", "total_base_qty", "total_quote_qty",
                    "taker_buy_base_qty", "taker_sell_base_qty", "close"]
            buf = io.StringIO(newline="")
            w = csv.DictWriter(buf, fieldnames=cols, lineterminator="\n")
            w.writeheader()
            for m in range(30):
                w.writerow({"symbol": "AAA", "minute_open_ms": m * MINUTE, "total_base_qty": "2",
                            "total_quote_qty": "200", "taker_buy_base_qty": "1",
                            "taker_sell_base_qty": "1", "close": str(100 + m)})
            (ds / "AAA_1m.csv").write_text(buf.getvalue(), encoding="utf-8")
            agg = c06.load_aggtrades_15m("AAA", ds.parent, cfg)
        self.assertEqual(agg["n"], 2)
        self.assertEqual(list(agg["total_base"]), [30.0, 30.0])   # 15 x 2 per 15m bar
        self.assertEqual(list(agg["close"]), [114.0, 129.0])      # close of the 15th minute


if __name__ == "__main__":
    unittest.main()
