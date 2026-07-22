"""Offline focal guards for B5.1-C01 microstructure flow-exhaustion reversion (TRAIN only).

Fixtures are synthetic and tiny; no network, no real datasets, no economics beyond
the canonical backtester on a small synthetic B34 config. The gate protects the
single authorized run and the rules that differ from B5-C06: contrarian (reversal)
direction, entry thresholds flow_z |2.0| / volume_z 1.0, holding cap 2, the 16-bar
cooldown after a close, and the one-entry-per-UTC-day limit. Anti-lookahead,
1m->15m aggregation, coverage policy and features are inherited unchanged from C06
and are asserted to be the exact same code object here.
"""
from __future__ import annotations

import copy
import math
import unittest

import numpy as np

from b5 import b51_c01_flow_exhaustion as c01
from b5 import c06_microstructure_flow as c06

INTERVAL = 900_000
MINUTE = 60_000
WIN = 96


def frozen_config(n_bars: int, start: int = 0, *, max_daily: int = 1,
                  cooldown: int = 16, max_hold: int = 2) -> dict:
    return {
        "data": {"train_start_ms": start, "train_end_ms_exclusive": start + n_bars * INTERVAL,
                 "interval_ms": INTERVAL, "source_interval_ms": MINUTE,
                 "source_bars_per_decision_bar": 15, "bars_per_utc_day": 96,
                 "expected_train_bars_per_symbol": n_bars},
        "features": {"dtype": "float64", "epsilon": "1e-12", "flow_z_window_bars": 96,
                     "volume_z_window_bars": 96, "rolling_excludes_current_bar": True,
                     "std_floor": "1e-12", "return_lookback_bars": 4,
                     "close_source": "AGGTRADES_15M_CLOSE"},
        "entry": {"direction": "REVERSAL", "flow_z_long_max": "-2.0",
                  "flow_z_short_min": "2.0", "volume_z_min": "1.0",
                  "ret4_long_strictly_negative": True, "ret4_short_strictly_positive": True},
        "coverage_policy": {"base_gap_max": "0.005", "quote_gap_max": "0.005",
                            "window_bars": 2, "window_minutes": 30,
                            "recovery_consecutive_clean_bars": 2, "reused_from": "B5-C06-FLOW15-MICRO"},
        "strategy": {"execution_lag_bars": 1, "max_hold_bars": max_hold, "cooldown_bars": cooldown,
                     "max_daily_entries_per_symbol": max_daily, "allowed_exposures": [-1, 0, 1],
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
    total_base += 0.01 * np.array([(-1) ** i for i in range(n)], dtype=np.float64)
    taker_buy = total_base / 2 + 0.001 * np.array([(-1) ** i for i in range(n)], dtype=np.float64)
    taker_sell = total_base - taker_buy
    total_quote = total_base * 100.0
    close = np.full(n, 100.0)
    agg = {"opens": opens, "total_base": total_base.copy(), "total_quote": total_quote.copy(),
           "taker_buy": taker_buy.copy(), "taker_sell": taker_sell.copy(),
           "close": close.copy(), "n": n}
    kb = total_base.copy()   # kline base == agg base -> coverage clean by construction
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


def spike(n, t, *, buy: bool, up: bool, start: int = 0):
    """Extreme taker-flow + volume + directional move at bar t (as in C06's fixture)."""
    agg, kb, kq = make_inputs(n, start=start)
    agg["total_base"][t] = 400.0
    agg["taker_buy"][t] = 380.0 if buy else 20.0
    agg["taker_sell"][t] = agg["total_base"][t] - agg["taker_buy"][t]
    agg["total_quote"][t] = agg["total_base"][t] * 100.0
    kb[t] = agg["total_base"][t]; kq[t] = agg["total_quote"][t]
    for j in range(t - 3, t + 1):
        agg["close"][j] = 100.0 + (1.0 if up else -1.0) * (j - (t - 4))
    return agg, kb, kq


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
        r["mark_close"] = "100.5" if (i % 7) else "99.5"
        r["funding_events"] = "[]"
        r["funding_event_count"] = 0
    return rows


class ReuseFromC06Tests(unittest.TestCase):
    def test_features_and_coverage_are_the_exact_c06_code(self):
        # The frozen microstructure core is reused, not re-derived.
        self.assertIs(c01.compute_features, c06.compute_features)
        self.assertIs(c01.load_aggtrades_15m, c06.load_aggtrades_15m)
        self.assertIs(c01.verify_aggtrades_manifest_light, c06.verify_aggtrades_manifest_light)

    def test_rolling_window_excludes_current_bar_no_lookahead(self):
        n = 110; cfg = frozen_config(n); agg, kb, kq = make_inputs(n)
        f1 = c01.compute_features(agg, kb, kq, cfg)
        agg2 = copy.deepcopy(agg)
        for t in range(100, n):
            agg2["total_base"][t] += 5000.0; agg2["taker_buy"][t] += 5000.0; agg2["close"][t] *= 2
        f2 = c01.compute_features(agg2, kb, kq, cfg)
        self.assertTrue(math.isclose(f1["flow_z"][99], f2["flow_z"][99], rel_tol=0, abs_tol=0)
                        or (math.isnan(f1["flow_z"][99]) and math.isnan(f2["flow_z"][99])))
        agg3 = copy.deepcopy(agg); agg3["taker_buy"][100] = agg3["total_base"][100]
        f3 = c01.compute_features(agg3, kb, kq, cfg)
        self.assertEqual(f1["flow_z"][99], f3["flow_z"][99])
        self.assertNotAlmostEqual(f1["flow_z"][100], f3["flow_z"][100])


class ReversalDirectionTests(unittest.TestCase):
    def test_sell_exhaustion_is_traded_long(self):
        # Extreme sell flow + volume + down move -> reversion LONG (opposite of the flow).
        n = 110; cfg = frozen_config(n); t = 100
        agg, kb, kq = spike(n, t, buy=False, up=False)
        build = c01.build_symbol(symbol="AAA", b34_rows=b34_rows("AAA", agg, kb, kq, cfg),
                                 agg=agg, config=cfg)
        sig = build["signals"]
        self.assertEqual(sig[t]["raw_signal"], "LONG")
        self.assertEqual(sig[t]["requested_exposure"], 1)
        self.assertEqual(sig[t]["executed_exposure"], 0)        # lag: not same-bar
        self.assertEqual(sig[t + 1]["executed_exposure"], 1)    # executed next bar

    def test_buy_exhaustion_is_traded_short(self):
        n = 110; cfg = frozen_config(n); t = 100
        agg, kb, kq = spike(n, t, buy=True, up=True)
        build = c01.build_symbol(symbol="AAA", b34_rows=b34_rows("AAA", agg, kb, kq, cfg),
                                 agg=agg, config=cfg)
        self.assertEqual(build["signals"][t]["raw_signal"], "SHORT")
        self.assertEqual(build["signals"][t]["requested_exposure"], -1)
        self.assertEqual(build["signals"][t + 1]["executed_exposure"], -1)

    def test_direction_is_opposite_to_c06_continuation(self):
        # The same buy spike that C06 trades LONG (continuation) this candidate trades SHORT.
        n = 110; t = 100
        agg, kb, kq = spike(n, t, buy=True, up=True)
        cfg01 = frozen_config(n)
        cfg06 = {**cfg01, "entry": {"flow_z_long_min": "1.5", "flow_z_short_max": "-1.5",
                                    "volume_z_min": "0.5"},
                 "strategy": {**cfg01["strategy"], "max_hold_bars": 4}}
        b01 = c01.build_symbol(symbol="AAA", b34_rows=b34_rows("AAA", agg, kb, kq, cfg01),
                               agg=agg, config=cfg01)
        b06 = c06.build_symbol(symbol="AAA", b34_rows=b34_rows("AAA", agg, kb, kq, cfg06),
                               agg=agg, config=cfg06)
        self.assertEqual(b06["signals"][t]["raw_signal"], "LONG")
        self.assertEqual(b01["signals"][t]["raw_signal"], "SHORT")

    def test_threshold_below_two_sigma_does_not_fire(self):
        # A flow deviation strong enough for C06 (>=1.5) but engineered below 2.0 must not enter.
        n = 110; cfg = frozen_config(n); t = 100
        agg, kb, kq = make_inputs(n)
        # Build a moderate, controlled sell imbalance so flow_z is finite and < 2 in magnitude.
        base_window = agg["taker_buy"][t - WIN:t] - agg["taker_sell"][t - WIN:t]
        ratio = base_window / np.maximum(agg["total_base"][t - WIN:t], 1e-12)
        target_z = -1.8
        agg["total_base"][t] = 100.0
        agg["total_quote"][t] = 100.0 * 100.0
        r_t = float(np.mean(ratio) + target_z * np.std(ratio))
        agg["taker_buy"][t] = (r_t + 1.0) / 2.0 * agg["total_base"][t]
        agg["taker_sell"][t] = agg["total_base"][t] - agg["taker_buy"][t]
        kb[t] = agg["total_base"][t]; kq[t] = agg["total_quote"][t]
        for j in range(t - 3, t + 1):
            agg["close"][j] = 100.0 - (j - (t - 4))
        feats = c01.compute_features(agg, kb, kq, cfg)
        self.assertGreater(feats["flow_z"][t], -2.0)  # inside the deadband
        build = c01.build_symbol(symbol="AAA", b34_rows=b34_rows("AAA", agg, kb, kq, cfg),
                                 agg=agg, config=cfg)
        self.assertEqual(build["signals"][t]["raw_signal"], "NONE")


class HoldingCooldownDailyTests(unittest.TestCase):
    def test_holding_capped_at_two_bars(self):
        n = 120; cfg = frozen_config(n); t = 100
        agg, kb, kq = spike(n, t, buy=False, up=False)
        build = c01.build_symbol(symbol="AAA", b34_rows=b34_rows("AAA", agg, kb, kq, cfg),
                                 agg=agg, config=cfg)
        ex = [s["executed_exposure"] for s in build["signals"]]
        held = [i for i, e in enumerate(ex) if e == 1]
        self.assertEqual(held, [t + 1, t + 2])     # exactly 2 executed bars
        self.assertEqual(ex[t + 3], 0)

    def test_cooldown_blocks_at_16_and_allows_at_17(self):
        # Isolate cooldown from the daily limit (max_daily large).
        n = 200; t = 100
        cfg = frozen_config(n, max_daily=99, cooldown=16)
        # First entry closes at c; second signal placed at c+16 (blocked) vs c+17 (allowed).
        base_agg, base_kb, base_kq = spike(n, t, buy=False, up=False)
        # close bar c: entry exec t+1,t+2, exit requested t+2, flat at t+3
        c = t + 3
        for offset, expected in ((16, "COOLDOWN_BLOCKED"), (17, "ENTRY_REQUESTED")):
            t2 = c + offset
            agg = copy.deepcopy(base_agg); kb = base_kb.copy(); kq = base_kq.copy()
            agg["total_base"][t2] = 400.0; agg["taker_buy"][t2] = 20.0
            agg["taker_sell"][t2] = 380.0; agg["total_quote"][t2] = 40000.0
            kb[t2] = 400.0; kq[t2] = 40000.0
            for j in range(t2 - 3, t2 + 1):
                agg["close"][j] = 100.0 - (j - (t2 - 4))
            build = c01.build_symbol(symbol="AAA", b34_rows=b34_rows("AAA", agg, kb, kq, cfg),
                                     agg=agg, config=cfg)
            self.assertEqual(build["signals"][t2]["raw_signal"], "LONG", offset)
            self.assertEqual(build["signals"][t2]["reason"], expected, offset)
            if expected == "COOLDOWN_BLOCKED":
                self.assertEqual(build["signals"][t2]["blocked_by_cooldown"], "true")
                self.assertEqual(build["signals"][t2]["requested_exposure"], 0)
            else:
                self.assertEqual(build["signals"][t2]["requested_exposure"], 1)

    def test_only_one_entry_per_utc_day(self):
        # Isolate the daily limit from cooldown (cooldown=0). Two same-day spikes past
        # the 96-bar feature warmup (both in UTC day 1, bars 96..191); only the first enters.
        n = 96 * 3; cfg = frozen_config(n, max_daily=1, cooldown=0)
        agg, kb, kq = make_inputs(n)
        for t in (120, 150):  # both in UTC day 1
            agg["total_base"][t] = 400.0; agg["taker_buy"][t] = 20.0
            agg["taker_sell"][t] = 380.0; agg["total_quote"][t] = 40000.0
            kb[t] = 400.0; kq[t] = 40000.0
            for j in range(t - 3, t + 1):
                agg["close"][j] = 100.0 - (j - (t - 4))
        build = c01.build_symbol(symbol="AAA", b34_rows=b34_rows("AAA", agg, kb, kq, cfg),
                                 agg=agg, config=cfg)
        sig = build["signals"]
        self.assertEqual(sig[120]["reason"], "ENTRY_REQUESTED")
        self.assertEqual(sig[120]["executed_exposure"], 0)
        self.assertEqual(sig[121]["executed_exposure"], 1)      # first entry executes
        self.assertEqual(sig[150]["raw_signal"], "LONG")
        self.assertEqual(sig[150]["reason"], "DAILY_LIMIT_BLOCKED")
        self.assertEqual(sig[150]["blocked_by_daily_limit"], "true")
        self.assertEqual(sig[150]["requested_exposure"], 0)

    def test_second_entry_allowed_on_next_utc_day(self):
        # A fresh UTC day resets the daily limit (cooldown short enough not to interfere).
        n = 96 * 3; cfg = frozen_config(n, max_daily=1, cooldown=2)
        agg, kb, kq = make_inputs(n)
        for t in (120, 216):  # UTC day 1 and day 2 (both past warmup)
            agg["total_base"][t] = 400.0; agg["taker_buy"][t] = 20.0
            agg["taker_sell"][t] = 380.0; agg["total_quote"][t] = 40000.0
            kb[t] = 400.0; kq[t] = 40000.0
            for j in range(t - 3, t + 1):
                agg["close"][j] = 100.0 - (j - (t - 4))
        build = c01.build_symbol(symbol="AAA", b34_rows=b34_rows("AAA", agg, kb, kq, cfg),
                                 agg=agg, config=cfg)
        self.assertEqual(build["signals"][120]["reason"], "ENTRY_REQUESTED")
        self.assertEqual(build["signals"][216]["reason"], "ENTRY_REQUESTED")


class CoverageAndForcedFlatTests(unittest.TestCase):
    def test_coverage_gap_blocks_entry(self):
        n = 110; cfg = frozen_config(n); t = 100
        agg, kb, kq = spike(n, t, buy=False, up=False)
        kb[t] = agg["total_base"][t] * 1.02   # >0.5% base gap -> not clean
        build = c01.build_symbol(symbol="AAA", b34_rows=b34_rows("AAA", agg, kb, kq, cfg),
                                 agg=agg, config=cfg)
        self.assertEqual(build["signals"][t]["coverage_clean"], "false")
        self.assertEqual(build["signals"][t]["requested_exposure"], 0)

    def test_recovery_requires_two_consecutive_clean_bars(self):
        n = 110; cfg = frozen_config(n); t = 100
        agg, kb, kq = spike(n, t, buy=False, up=False)
        kb[t - 1] = agg["total_base"][t - 1] * 1.02   # only 1 clean at t
        build = c01.build_symbol(symbol="AAA", b34_rows=b34_rows("AAA", agg, kb, kq, cfg),
                                 agg=agg, config=cfg)
        self.assertEqual(build["signals"][t]["entry_coverage_ok"], "false")
        self.assertEqual(build["signals"][t]["requested_exposure"], 0)

    def test_data_quality_exit_closes_open_position(self):
        n = 120; cfg = frozen_config(n); t = 100
        agg, kb, kq = spike(n, t, buy=False, up=False)
        kb[102] = agg["total_base"][102] * 1.02   # unclean while position open (executes at 101)
        build = c01.build_symbol(symbol="AAA", b34_rows=b34_rows("AAA", agg, kb, kq, cfg),
                                 agg=agg, config=cfg)
        self.assertEqual(build["signals"][102]["executed_exposure"], 1)
        self.assertEqual(build["signals"][102]["data_quality_exit"], "true")
        self.assertEqual(build["signals"][102]["requested_exposure"], 0)
        self.assertEqual(build["signals"][103]["executed_exposure"], 0)

    def test_forced_flat_bar_has_zero_execution(self):
        n = 200; cfg = frozen_config(n)
        agg, kb, kq = spike(n, 92, buy=False, up=False)
        build = c01.build_symbol(symbol="AAA", b34_rows=b34_rows("AAA", agg, kb, kq, cfg),
                                 agg=agg, config=cfg)
        self.assertTrue(c01.backtester.is_forced_flat_bar(int(agg["opens"][95])))
        self.assertEqual(build["signals"][95]["forced_flat"], "true")
        self.assertEqual(build["signals"][95]["executed_exposure"], 0)

    def test_non_train_rows_are_rejected(self):
        n = 110; cfg = frozen_config(n); agg, kb, kq = make_inputs(n)
        rows = b34_rows("AAA", agg, kb, kq, cfg, split="VALIDATION")
        with self.assertRaises(c01.CandidateIntegrityError):
            c01.build_symbol(symbol="AAA", b34_rows=rows, agg=agg, config=cfg)


class EngineSeamTests(unittest.TestCase):
    def test_engine_replay_matches_build_and_no_violations(self):
        n = 200; cfg = frozen_config(n); t = 100
        agg, kb, kq = spike(n, t, buy=True, up=True)     # SHORT reversal
        rows = engine_rows("BTCUSDT", agg, kb, kq, cfg)
        build = c01.build_symbol(symbol="BTCUSDT", b34_rows=rows, agg=agg, config=cfg)
        b34cfg = synthetic_b34_config()
        for scenario in ("BASE", "ADVERSE"):
            engine = c01.backtester.run_backtest(
                rows, build["targets"], symbol="BTCUSDT",
                config=c01._scenario_b34_config(b34cfg, cfg, scenario))
            eng_exec = [int(r["executed_exposure"]) for r in engine["rows"]]
            build_exec = [s["executed_exposure"] for s in build["signals"]]
            self.assertEqual(eng_exec, build_exec)
            tech = c01.derive_technical_violations(build, engine["rows"], cfg)
            self.assertEqual(sum(tech[f] for f in c01.TECHNICAL_COUNT_FIELDS[:c01._PER_RUN_FIELDS]), 0)
            summ = c01.summarize_result(scenario=scenario, symbol="BTCUSDT", build=build,
                                        engine_result=engine, config=cfg, fingerprint="x" * 16,
                                        execution_commit_sha="a" * 40)
            self.assertGreaterEqual(summ["entries"], 1)
            self.assertLessEqual(summ["maximum_holding_bars"], 2)
            self.assertEqual(summ["short_bars"], 2)

    def test_scenarios_differ_only_in_slippage_not_exposure(self):
        n = 200; cfg = frozen_config(n)
        agg, kb, kq = spike(n, 100, buy=True, up=True)
        rows = engine_rows("BTCUSDT", agg, kb, kq, cfg)
        build = c01.build_symbol(symbol="BTCUSDT", b34_rows=rows, agg=agg, config=cfg)
        b34cfg = synthetic_b34_config()
        base = c01.backtester.run_backtest(rows, build["targets"], symbol="BTCUSDT",
                                           config=c01._scenario_b34_config(b34cfg, cfg, "BASE"))
        adverse = c01.backtester.run_backtest(rows, build["targets"], symbol="BTCUSDT",
                                              config=c01._scenario_b34_config(b34cfg, cfg, "ADVERSE"))
        base_path = [(r["requested_exposure"], r["executed_exposure"]) for r in base["rows"]]
        adv_path = [(r["requested_exposure"], r["executed_exposure"]) for r in adverse["rows"]]
        self.assertEqual(base_path, adv_path)
        self.assertNotEqual(base["summary"]["total_slippage"], adverse["summary"]["total_slippage"])

    def test_cooldown_violation_is_detected_by_guard(self):
        # An explicit path that re-enters within the cooldown window must be flagged,
        # while the same path spaced one bar further apart must not be.
        n = 40; cfg = frozen_config(n, max_daily=99, cooldown=16)

        def path(entry2_decision: int):
            requested = [0] * n
            executed = [0] * n
            # Entry 1: decision at 10, executed 11-12 (hold 2), closed (flat) at 13.
            requested[10] = 1; requested[11] = 1
            executed[11] = 1; executed[12] = 1
            # Entry 2: decision at entry2_decision, executed next bar for one bar, then flat.
            requested[entry2_decision] = 1
            executed[entry2_decision + 1] = 1
            signals, ledger = [], []
            for i in range(n):
                row = {"symbol": "AAA", "split_label": "TRAIN", "bar_open_ms": i * INTERVAL,
                       "decision_time_ms": i * INTERVAL + INTERVAL,
                       "requested_exposure": requested[i], "executed_exposure": executed[i],
                       "forced_flat": "false"}
                signals.append(dict(row)); ledger.append(dict(row))
            return signals, ledger

        # last close is at bar 13; decision at 29 -> 29-13=16 (<=16) is a violation.
        bad_signals, bad_ledger = path(entry2_decision=29)
        bad = c01.derive_technical_violations({"signals": bad_signals}, bad_ledger, cfg)
        self.assertGreaterEqual(bad["cooldown_violations"], 1)
        # decision at 30 -> 30-13=17 (>16) is legal: no cooldown violation.
        ok_signals, ok_ledger = path(entry2_decision=30)
        ok = c01.derive_technical_violations({"signals": ok_signals}, ok_ledger, cfg)
        self.assertEqual(ok["cooldown_violations"], 0)


class ParameterIdentityAndReproducibilityTests(unittest.TestCase):
    def test_btc_and_eth_use_identical_parameters(self):
        n = 130; cfg = frozen_config(n); t = 100
        agg, kb, kq = spike(n, t, buy=True, up=True)
        b_btc = c01.build_symbol(symbol="BTCUSDT", b34_rows=b34_rows("BTCUSDT", agg, kb, kq, cfg),
                                 agg=agg, config=cfg)
        b_eth = c01.build_symbol(symbol="ETHUSDT", b34_rows=b34_rows("ETHUSDT", agg, kb, kq, cfg),
                                 agg=agg, config=cfg)
        self.assertEqual(b_btc["targets"], b_eth["targets"])   # locked parameters, no per-symbol tuning

    def test_reproducible_signals(self):
        n = 120; cfg = frozen_config(n); t = 100
        agg, kb, kq = spike(n, t, buy=False, up=False)
        b1 = c01.build_symbol(symbol="AAA", b34_rows=b34_rows("AAA", agg, kb, kq, cfg), agg=agg, config=cfg)
        b2 = c01.build_symbol(symbol="AAA", b34_rows=b34_rows("AAA", agg, kb, kq, cfg), agg=agg, config=cfg)
        self.assertEqual(b1["signals_csv_bytes"], b2["signals_csv_bytes"])


class FrozenConfigIntegrityTests(unittest.TestCase):
    def test_repo_config_matches_schema_and_frozen_rule(self):
        config, _ = c01.load_config_and_schema()   # validates against the fail-closed schema
        self.assertEqual(config["candidate"]["candidate_id"], "B51-C01-FLOW-EXHAUSTION")
        self.assertEqual(config["campaign"]["campaign_id"], "B5.1-RAPID-2026-01")
        self.assertEqual(config["campaign"]["campaign_slot"], 1)
        self.assertEqual(config["campaign"]["campaign_slots_total"], 3)
        self.assertIs(config["campaign"]["independent_train_evidence"], False)
        self.assertEqual(config["entry"]["direction"], "REVERSAL")
        self.assertEqual(config["entry"]["flow_z_long_max"], "-2.0")
        self.assertEqual(config["entry"]["flow_z_short_min"], "2.0")
        self.assertEqual(config["entry"]["volume_z_min"], "1.0")
        self.assertEqual(config["strategy"]["max_hold_bars"], 2)
        self.assertEqual(config["strategy"]["cooldown_bars"], 16)
        self.assertEqual(config["strategy"]["max_daily_entries_per_symbol"], 1)
        self.assertEqual(config["features"]["reused_from"], "B5-C06-FLOW15-MICRO")
        self.assertEqual(config["coverage_policy"]["reused_from"], "B5-C06-FLOW15-MICRO")

    def test_all_unsafe_authorizations_are_false(self):
        config, _ = c01.load_config_and_schema()
        auth = config["authorizations"]
        for key in ("validation_consumption_allowed", "test_consumption_allowed",
                    "strategy_search_allowed", "optimization_allowed", "retuning_allowed",
                    "testnet_allowed", "shadow_allowed", "live_allowed", "trading_allowed",
                    "real_money_allowed"):
            self.assertIs(auth[key], False, key)

    def test_fingerprint_is_deterministic_and_distinct_from_c06(self):
        config, _ = c01.load_config_and_schema()
        fp1 = c01.candidate_fingerprint(config)
        fp2 = c01.candidate_fingerprint(config)
        self.assertEqual(fp1, fp2)
        self.assertEqual(len(fp1), 64)
        c06_config, _ = c06.load_config_and_schema()
        self.assertNotEqual(fp1, c06.candidate_fingerprint(c06_config))

    def test_expected_artifact_contract_is_nineteen(self):
        config, _ = c01.load_config_and_schema()
        self.assertEqual(len(c01.EXPECTED_ARTIFACT_PATHS), 19)
        self.assertEqual(config["output"]["artifact_count_excluding_manifest"], 19)


if __name__ == "__main__":
    unittest.main()
