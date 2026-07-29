"""Pruebas focales del bot B13 (sin red, sin dataset, sin órdenes)."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from b13bot import engine as eng
from b13bot import paper as pp
from b13bot.events15 import Bar15Rejected, BarGuard15, bar_from_rest_kline, \
    parse_ws_kline_15m
from b13bot.journal13 import CheckpointStore13, HashChainJournal, JournalError, \
    ProcessedBarsLedger
from b13bot.risk13 import KillSwitch13, RiskEngine13, RiskViolation
from b13bot.runner13 import BotError, load_candidate, strategy_sha256, \
    write_start_marker

M15 = 900_000
DAY = 86_400_000

COSTS = {
    "taker_fee_per_side": "0.0005",
    "equity_notional_usdt": "100000",
    "max_participation_of_bar_quote_volume": "0.01",
    "impact_coeff_base_bps": "15",
    "scenarios": {"TAKER_BASE": {"spread_mult": "1.0", "slippage_mult": "1.0"},
                  "TAKER_ADVERSE": {"spread_mult": "2.0", "slippage_mult": "2.5"}},
}


def synthetic_panel(days: int = 33, S: int = 4, seed: int = 7):
    rng = np.random.default_rng(seed)
    n = days * 96
    opens = np.arange(n, dtype=np.int64) * M15 + 1_735_689_600_000
    r = rng.normal(0, 0.002, size=(n, S))
    close = 100.0 * np.exp(np.cumsum(r, axis=0))
    high = close * (1 + np.abs(rng.normal(0, 0.001, size=(n, S))))
    low = close * (1 - np.abs(rng.normal(0, 0.001, size=(n, S))))
    quote = np.full((n, S), 5e6) * (1 + np.abs(rng.normal(0, 0.2, size=(n, S))))
    adv = np.full((n, S), 4.8e8)
    return {"opens": opens, "close": close, "high": high, "low": low,
            "quote": quote, "adv_usd": adv}


class TestFrozenConfig(unittest.TestCase):
    def test_load_candidate_frozen_and_prohibitions(self):
        candidate, digest = load_candidate()
        self.assertEqual(candidate["classification"], "FORWARD_CANDIDATE_FROZEN")
        self.assertEqual(len(digest), 64)
        self.assertFalse(candidate["market"]["orders_allowed"])
        self.assertTrue(candidate["market"]["mainnet_orders_blocked"])
        legs = candidate["strategy"]["legs"]
        self.assertEqual(legs[0]["params"]["z_entry"], 1.25)
        self.assertEqual(legs[1]["params"]["compression_factor"], 0.6)
        self.assertEqual(sum(l["scale"] for l in legs), 1.0)


class TestEvents15(unittest.TestCase):
    def _msg(self, **kw):
        k = {"s": "BTCUSDT", "i": "15m", "x": True, "t": 900_000_000_000,
             "T": 900_000_000_000 + M15 - 1, "o": "10", "h": "11", "l": "9",
             "c": "10.5", "v": "3", "q": "31.5"}
        k.update(kw)
        return {"e": "kline", "E": k["t"] + M15, "k": k}

    def test_parse_closed_ok(self):
        bar = parse_ws_kline_15m(self._msg(), allowed_symbols=("BTCUSDT",),
                                 generation=1,
                                 now_wall_ms=900_000_000_000 + M15 + 1000)
        self.assertEqual(bar.symbol, "BTCUSDT")
        self.assertEqual(bar.quote, 31.5)

    def test_open_candle_is_heartbeat(self):
        self.assertIsNone(parse_ws_kline_15m(
            self._msg(x=False), allowed_symbols=("BTCUSDT",), generation=1,
            now_wall_ms=900_000_000_000 + M15))

    def test_rejections(self):
        with self.assertRaises(Bar15Rejected):
            parse_ws_kline_15m(self._msg(s="EVILUSDT"),
                               allowed_symbols=("BTCUSDT",), generation=1,
                               now_wall_ms=900_000_000_000 + M15)
        with self.assertRaises(Bar15Rejected):
            parse_ws_kline_15m(self._msg(t=900_000_000_001),
                               allowed_symbols=("BTCUSDT",), generation=1,
                               now_wall_ms=900_000_000_000 + M15)
        with self.assertRaises(Bar15Rejected):
            parse_ws_kline_15m(self._msg(h="8"),
                               allowed_symbols=("BTCUSDT",), generation=1,
                               now_wall_ms=900_000_000_000 + M15)

    def test_guard_duplicate_and_gap(self):
        guard = BarGuard15(["BTCUSDT"])
        row = [900_000_000_000, "10", "11", "9", "10.5", "3", 0, "31.5"]
        bar = bar_from_rest_kline(row, symbol="BTCUSDT", generation=0)
        self.assertEqual(guard.classify(bar), ("OK", 0))
        guard.commit(bar)
        self.assertEqual(guard.classify(bar), ("DUPLICATE", 0))
        row2 = [900_000_000_000 + 3 * M15, "10", "11", "9", "10.5", "3", 0, "31.5"]
        bar2 = bar_from_rest_kline(row2, symbol="BTCUSDT", generation=0)
        self.assertEqual(guard.classify(bar2), ("GAP", 2))


class TestPaperParity(unittest.TestCase):
    """El paper realtime debe reproducir EXACTAMENTE el simulador B10."""

    def test_step_sequence_matches_offline_simulate(self):
        from b10alpha.backtest import simulate
        mats = synthetic_panel(days=4, S=3, seed=11)
        n, S = mats["close"].shape
        rng = np.random.default_rng(3)
        decided = np.zeros((n, S))
        for t in range(0, n, 7):
            decided[t:t + 5, rng.integers(0, S)] = rng.choice([-0.125, -0.0625,
                                                               0.0625, 0.125])
        # cierre forzoso como en el ensamblador (fila flat antes del fin de día)
        day = mats["opens"] // DAY
        for t in range(n - 2):
            if day[t + 1] != day[t + 2]:
                decided[t] = 0.0
        funding = np.zeros((n, S))
        funding[::32] = 0.0001
        config = {"costs": COSTS}
        offline = {}
        for sc in ("TAKER_BASE", "TAKER_ADVERSE"):
            offline[sc] = simulate(mats["opens"], mats["close"], mats["quote"],
                                   mats["adv_usd"], funding, decided, config, sc)
        state = pp.PaperState(["A", "B", "C"], COSTS)
        nets = {sc: [] for sc in pp.SCENARIOS}
        for t in range(n):
            target = decided[t - 1] if t > 0 else np.zeros(S)
            out = state.process_bar(bar_open_ms=int(mats["opens"][t]),
                                    target=target.copy(),
                                    close=mats["close"][t], quote=mats["quote"][t],
                                    adv_usd=mats["adv_usd"][t], funding=funding[t])
            for sc in pp.SCENARIOS:
                nets[sc].append(out[sc]["net"])
        for sc in pp.SCENARIOS:
            np.testing.assert_allclose(np.array(nets[sc]),
                                       offline[sc]["pnl_net_series"],
                                       rtol=0, atol=1e-12)
            self.assertAlmostEqual(state.equity[sc] - 1.0,
                                   offline[sc]["net_return"], places=12)

    def test_forced_flat_at_day_boundary(self):
        state = pp.PaperState(["A"], COSTS)
        t0 = 1_735_689_600_000
        state.process_bar(bar_open_ms=t0, target=np.array([0.0]),
                          close=np.array([100.0]), quote=np.array([1e7]),
                          adv_usd=np.array([5e8]), funding=np.zeros(1))
        state.process_bar(bar_open_ms=t0 + M15, target=np.array([0.125]),
                          close=np.array([101.0]), quote=np.array([1e7]),
                          adv_usd=np.array([5e8]), funding=np.zeros(1))
        self.assertAlmostEqual(state.held["TAKER_BASE"][0], 0.125)
        # primera barra del día siguiente: target no cero DEBE forzarse a flat
        state.process_bar(bar_open_ms=t0 + DAY, target=np.array([0.125]),
                          close=np.array([102.0]), quote=np.array([1e7]),
                          adv_usd=np.array([5e8]), funding=np.zeros(1))
        self.assertEqual(state.overnight_positions(), 0)

    def test_snapshot_restore_roundtrip(self):
        state = pp.PaperState(["A", "B"], COSTS)
        t0 = 1_735_689_600_000
        for t in range(5):
            state.process_bar(bar_open_ms=t0 + t * M15,
                              target=np.array([0.0625, -0.0625]) if t else np.zeros(2),
                              close=np.array([100.0 + t, 50.0 - t]),
                              quote=np.array([1e7, 1e7]),
                              adv_usd=np.array([5e8, 5e8]), funding=np.zeros(2))
        restored = pp.PaperState.restore(state.snapshot(), COSTS)
        np.testing.assert_array_equal(restored.held["TAKER_BASE"],
                                      state.held["TAKER_BASE"])
        self.assertEqual(restored.equity, state.equity)
        self.assertEqual(restored.trades, state.trades)


class TestEngineSynthetic(unittest.TestCase):
    def _history(self, mats, symbols):
        history = {}
        for i, s in enumerate(symbols):
            history[s] = {f: mats[f][:, i] for f in
                          ("close", "high", "low", "quote", "adv_usd")}
        return history

    def test_flat_rule_uses_time_not_array_edge(self):
        candidate, _ = load_candidate()
        mats = synthetic_panel(days=33, S=4)
        symbols = ["A", "B", "C", "D"]
        # ventana que termina en la fila 23:30 (t+1 es la última barra del día)
        n = mats["opens"].size
        end = n - 2  # fila 23:30 del último día sintético
        grid = mats["opens"][:end]
        history = {s: {f: mats[f][:end, i] for f in
                       ("close", "high", "low", "quote", "adv_usd")}
                   for i, s in enumerate(symbols)}
        decision = eng.decision_row(candidate, symbols, history, grid,
                                    set(symbols))
        self.assertEqual(decision["targets"], {},
                         "la fila 23:30 debe decidir flat (cierre forzoso)")

    def test_daymom_entry_appears_at_16(self):
        candidate, _ = load_candidate()
        symbols = ["A", "B", "C", "D"]
        mats = synthetic_panel(days=33, S=4, seed=5)
        # inyecta tendencia fuerte intradía en el símbolo 0 el último día
        n = mats["opens"].size
        last_day_start = n - 96
        drift = np.linspace(0, 0.12, 96)
        mats["close"][last_day_start:, 0] *= np.exp(drift)
        mats["high"][last_day_start:, 0] *= np.exp(drift)
        mats["low"][last_day_start:, 0] *= np.exp(drift)
        # ventana que termina en la barra que CIERRA a las 16:00 UTC
        rows_16 = [t for t in range(last_day_start, n)
                   if (int(mats["opens"][t]) + M15) % 3_600_000 == 0
                   and ((int(mats["opens"][t]) + M15) // 3_600_000) % 24 == 16]
        end = rows_16[0] + 1
        grid = mats["opens"][:end]
        history = {s: {f: mats[f][:end, i] for f in
                       ("close", "high", "low", "quote", "adv_usd")}
                   for i, s in enumerate(symbols)}
        decision = eng.decision_row(candidate, symbols, history, grid, set(symbols))
        self.assertIn("A", decision["targets"])
        self.assertGreater(decision["targets"]["A"], 0)
        self.assertLessEqual(abs(decision["targets"]["A"]), 0.125 + 1e-12)


class TestJournalAndLedger(unittest.TestCase):
    def test_chain_append_verify_and_tamper(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "journal.jsonl"
            journal = HashChainJournal(path)
            journal.append("A", {"x": 1})
            journal.append("B", {"y": 2})
            self.assertTrue(journal.verify_chain()["ok"])
            lines = path.read_text(encoding="utf-8").splitlines()
            tampered = json.loads(lines[0])
            tampered["payload"]["x"] = 999
            lines[0] = json.dumps(tampered, sort_keys=True)
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            self.assertFalse(HashChainJournal(path).verify_chain()["ok"])

    def test_checkpoint_roundtrip_and_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = CheckpointStore13(Path(tmp) / "checkpoint.json")
            store.write({"run_id": "r1", "value": 42})
            doc = store.read()
            self.assertEqual(doc["value"], 42)
            raw = json.loads((Path(tmp) / "checkpoint.json").read_text())
            raw["value"] = 43
            (Path(tmp) / "checkpoint.json").write_text(json.dumps(raw))
            with self.assertRaises(JournalError):
                store.read()

    def test_exact_once_ledger(self):
        ledger = ProcessedBarsLedger()
        ledger.mark("BTCUSDT", 1000 * M15)
        self.assertTrue(ledger.is_duplicate("BTCUSDT", 1000 * M15))
        self.assertTrue(ledger.is_duplicate("BTCUSDT", 999 * M15))
        with self.assertRaises(JournalError):
            ledger.mark("BTCUSDT", 1000 * M15)
        restored = ProcessedBarsLedger(ledger.snapshot())
        self.assertTrue(restored.is_duplicate("BTCUSDT", 1000 * M15))

    def test_official_marker_rejects_new_run_id(self):
        candidate, digest = load_candidate()
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp) / "marker.jsonl"
            with mock.patch("b13bot.runner13.START_MARKER_PATH", marker):
                write_start_marker(
                    config_sha256=digest,
                    strategy_sha256_value=strategy_sha256(candidate),
                    git_commit="abc", run_id="run-1")
                with self.assertRaises(BotError):
                    write_start_marker(
                        config_sha256=digest,
                        strategy_sha256_value=strategy_sha256(candidate),
                        git_commit="abc", run_id="run-2")


class TestRisk(unittest.TestCase):
    def _engine(self, tmp):
        limits = {"max_gross_exposure": 1.0, "max_symbol_weight": 0.125,
                  "daily_loss_kill_fraction": 0.03,
                  "shadow_drawdown_kill_fraction": 0.10,
                  "max_turnover_per_day": 4.0, "stale_data_kill_seconds": 1800,
                  "consecutive_losing_days_alert": 8,
                  "min_bar_coverage_for_signal": 0.8,
                  "kill_switch_final_state": "FLAT"}
        kill = KillSwitch13(Path(tmp) / "kill.flag")
        return RiskEngine13(limits, kill), kill

    def test_target_caps(self):
        with tempfile.TemporaryDirectory() as tmp:
            risk, _ = self._engine(tmp)
            risk.check_targets(np.array([0.125, -0.125, 0.0625]))
            with self.assertRaises(RiskViolation):
                risk.check_targets(np.array([0.2]))
            with self.assertRaises(RiskViolation):
                risk.check_targets(np.full(9, 0.125))

    def test_daily_loss_and_dd_kill(self):
        with tempfile.TemporaryDirectory() as tmp:
            risk, kill = self._engine(tmp)
            with self.assertRaises(RiskViolation):
                risk.after_bar(day_net=-0.031, drawdown=0.01, turnover=0.1,
                               stale_seconds=0)
            self.assertTrue(kill.active)
        with tempfile.TemporaryDirectory() as tmp:
            risk, kill = self._engine(tmp)
            with self.assertRaises(RiskViolation):
                risk.after_bar(day_net=0.0, drawdown=0.11, turnover=0.1,
                               stale_seconds=0)
            self.assertTrue(kill.active)

    def test_stale_and_turnover_kill(self):
        with tempfile.TemporaryDirectory() as tmp:
            risk, kill = self._engine(tmp)
            with self.assertRaises(RiskViolation):
                risk.after_bar(day_net=0.0, drawdown=0.0, turnover=5.0,
                               stale_seconds=0)
            self.assertTrue(kill.active)
        with tempfile.TemporaryDirectory() as tmp:
            risk, kill = self._engine(tmp)
            with self.assertRaises(RiskViolation):
                risk.after_bar(day_net=0.0, drawdown=0.0, turnover=0.1,
                               stale_seconds=2000)
            self.assertTrue(kill.active)

    def test_kill_switch_clear_requires_ack(self):
        with tempfile.TemporaryDirectory() as tmp:
            kill = KillSwitch13(Path(tmp) / "kill.flag")
            kill.activate("TEST")
            with self.assertRaises(RiskViolation):
                kill.clear_with_operator_ack("please")
            kill.clear_with_operator_ack("OPERATOR_ACK_CLEAR")
            self.assertFalse(kill.active)


class TestDemoDryRun(unittest.TestCase):
    def test_dry_run_blocks_mainnet_and_transmits_nothing(self):
        from b13bot.demo_dryrun import demo_dry_run
        calls = []

        def transport(method, url, headers, body, timeout):
            calls.append(url)
            if url.endswith("/fapi/v1/exchangeInfo"):
                return {"symbols": [{"symbol": "BTCUSDT", "filters": [
                    {"filterType": "LOT_SIZE", "stepSize": "0.001",
                     "minQty": "0.001"},
                    {"filterType": "MIN_NOTIONAL", "notional": "20"}]}]}
            if url.endswith("/fapi/v1/ticker/price"):
                return [{"symbol": "BTCUSDT", "price": "50000"}]
            raise AssertionError(f"URL inesperada: {url}")

        result = demo_dry_run(transport=transport, log=lambda *a, **k: None)
        self.assertEqual(result["mainnet_auth_block"], "BLOCKED_OK")
        self.assertEqual(result["orders_transmitted"], 0)
        self.assertFalse(result["second_canary_allowed"])
        self.assertTrue(result["canary_consumption_evidence_present"])
        for url in calls:
            self.assertNotIn("/order", url)
            self.assertTrue(url.startswith("https://demo-fapi.binance.com"))
        viable = [i for i in result["dry_intents"] if i["status"] == "VIABLE"]
        for intent in viable:
            self.assertFalse(intent["order_transmitted"])
            notional = float(intent["dry_notional"])
            self.assertGreaterEqual(notional, float(intent["min_notional"]))


class TestGateLogic(unittest.TestCase):
    def test_gate_running_until_minimums(self):
        from b13bot.report13 import gate_progress
        with tempfile.TemporaryDirectory() as tmp:
            journal = HashChainJournal(Path(tmp) / "journal.jsonl")
            t0 = 1_784_764_800_000
            for t in range(96):
                journal.append("EXECUTION", {
                    "slot_ms": t0 + t * M15, "trades_cum": 1,
                    "scenarios": {"TAKER_BASE": {"net": 0.0001, "gross": 0.0001,
                                                 "cost": 0.0, "funding": 0.0,
                                                 "turnover": 0.01},
                                  "TAKER_ADVERSE": {"net": 0.00008,
                                                    "gross": 0.0001, "cost": 0.0,
                                                    "funding": 0.0,
                                                    "turnover": 0.01}}})
            journal.append("DECISION", {"slot_ms": t0, "targets": {"BTCUSDT": 0.0625},
                                        "on_hour": True, "hour_utc_close": 16,
                                        "diagnostics": {}})
            candidate, _ = load_candidate()
            progress = gate_progress(Path(tmp), candidate)
            self.assertEqual(progress["classification"], "FORWARD_SHADOW_RUNNING")
            self.assertFalse(progress["evaluable"])


if __name__ == "__main__":
    unittest.main()
