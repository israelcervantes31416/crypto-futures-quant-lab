"""Pruebas focales B6.2 — riesgo, kill switch, checkpoint, reconciliación y recuperación.

Offline y deterministas. No red, exchanges, testnet ni live.
"""
from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from b6paper import config as cfg
from b6paper.checkpoint import CheckpointStore, CheckpointError
from b6paper.engine import CrashInjected, PaperEngine, RecoveryError
from b6paper.events import OrderIntent, EVENT_SCHEMA_VERSION
from b6paper.journal import Journal
from b6paper.killswitch import KillSwitch
from b6paper.portfolio import Portfolio
from b6paper.reconcile import reconcile
from b6paper.risk import RiskEngine
from b6paper.strategy import SyntheticPulseStrategy, build_strategy, FLAT

ROOT = Path(__file__).resolve().parents[1]
DAY0 = 1768780800000  # 2026-01-19T00:00:00Z
INTERVAL = 900000
DAY_MS = 86400000
SYMBOLS = ["BTCUSDT", "ETHUSDT"]


def bar(symbol, bar_open_ms, open_=100, close=100):
    hi = max(open_, close) + 1
    lo = min(open_, close) - 1
    return {"symbol": symbol, "bar_open_ms": bar_open_ms, "open": str(open_),
            "high": str(hi), "low": str(lo), "close": str(close)}


def load_config():
    return cfg.load_config(ROOT)


def source_of(records, gap_tol=0):
    from b6paper.replay import ReplayBarSource
    return ReplayBarSource(records, symbols=SYMBOLS, interval_ms=INTERVAL,
                           gap_tolerance_intervals=gap_tol)


def input_ref(records):
    return {"schema": "track-b-b6-paper-input-reference-v1", "source_kind": "TEST",
            "source_relative": "in_memory", "symbols": SYMBOLS,
            "input_content_sha256": source_of(records).content_sha256()}


def run(records, *, run_id, strategy, tmp, crash_after=None):
    engine = PaperEngine(config=load_config(), run_id=run_id, runs_root=Path(tmp),
                         strategy=strategy, crash_after=crash_after)
    return engine.run(source_of(records), input_reference=input_ref(records))


class RiskEngineUnitTests(unittest.TestCase):
    def _risk(self, tmp):
        portfolio = Portfolio(symbols=SYMBOLS, fee_per_side="0.0005",
                              slippage_bps_per_side={"BTCUSDT": 1, "ETHUSDT": 2})
        ks = KillSwitch(Path(tmp) / "kill_switch.flag")
        risk = RiskEngine(load_config()["risk"], symbols=SYMBOLS, portfolio=portfolio, kill_switch=ks)
        risk.roll_day(0)
        return portfolio, ks, risk

    def _intent(self, symbol, frm, to):
        return OrderIntent(EVENT_SCHEMA_VERSION, "r", symbol, DAY0, frm, to, "TARGET")

    def test_entry_allowed_reduction_always_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, ks, risk = self._risk(tmp)
            self.assertEqual(risk.authorize(self._intent("BTCUSDT", 0, 1)), (True, "OK"))
            ks.activate("MANUAL_FILE")
            self.assertEqual(risk.authorize(self._intent("BTCUSDT", 0, 1)), (False, "KILL_SWITCH_ACTIVE"))
            self.assertEqual(risk.authorize(self._intent("BTCUSDT", 1, 0)), (True, "OK"))

    def test_per_symbol_and_total_daily_order_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, _, risk = self._risk(tmp)
            risk.restore_counters(current_day=0, total=8, by_symbol={"BTCUSDT": 8, "ETHUSDT": 0})
            self.assertEqual(risk.authorize(self._intent("BTCUSDT", 0, 1))[1], "MAX_ORDERS_PER_SYMBOL_PER_DAY")
            risk.restore_counters(current_day=0, total=12, by_symbol={"BTCUSDT": 6, "ETHUSDT": 6})
            self.assertEqual(risk.authorize(self._intent("BTCUSDT", 0, 1))[1], "MAX_TOTAL_ORDERS_PER_DAY")

    def test_breaches_activate_kill_switch(self):
        with tempfile.TemporaryDirectory() as tmp:
            portfolio, ks, risk = self._risk(tmp)
            # fuerza una caída de equity de la posición long
            portfolio.roll_day(0)
            portfolio.register_fill("BTCUSDT", 1, DAY0)
            portfolio.account_bar(symbol="BTCUSDT", executed_exposure=1, mark_open="100",
                                  mark_close="80", fee_cost=__import__("decimal").Decimal("0"),
                                  slippage_cost=__import__("decimal").Decimal("0"))
            activated = risk.check_breaches()
            self.assertTrue(ks.active)
            self.assertTrue(set(activated) & {"DRAWDOWN_LIMIT", "DAILY_LOSS_LIMIT"})

    def test_is_stale(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, _, risk = self._risk(tmp)
            self.assertFalse(risk.is_stale(2))
            self.assertTrue(risk.is_stale(3))


class KillSwitchUnitTests(unittest.TestCase):
    def test_activate_idempotent_and_persist(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "kill_switch.flag"
            ks = KillSwitch(path)
            self.assertTrue(ks.activate("DAILY_LOSS_LIMIT"))
            self.assertFalse(ks.activate("DRAWDOWN_LIMIT"))  # ya activo, no cambia
            self.assertEqual(ks.reason, "DAILY_LOSS_LIMIT")
            self.assertTrue(path.exists())
            # reinicio: un nuevo kill switch detecta el flag persistente
            fresh = KillSwitch(path)
            self.assertTrue(fresh.refresh_manual())

    def test_restore_never_reactivates_silently(self):
        with tempfile.TemporaryDirectory() as tmp:
            ks = KillSwitch(Path(tmp) / "flag")
            ks.restore(active=False, reason=None)
            self.assertFalse(ks.active)
            ks.restore(active=True, reason="RECONCILIATION_FAIL")
            self.assertTrue(ks.active)


class CheckpointUnitTests(unittest.TestCase):
    def test_write_read_roundtrip_and_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = CheckpointStore(Path(tmp) / "checkpoint.json")
            self.assertIsNone(store.read())
            state = {"schema": "track-b-b6-paper-checkpoint-v1", "run_id": "r", "equity": "1"}
            store.write(state)
            self.assertEqual(store.read()["run_id"], "r")
            (Path(tmp) / "checkpoint.json").write_text("{not json", encoding="utf-8")
            with self.assertRaises(CheckpointError):
                store.read()


class ForcedFlatTests(unittest.TestCase):
    def test_forced_flat_closes_and_zero_overnight(self):
        # 23:00, 23:15, 23:30, 23:45 (forced-flat), 00:00 día siguiente
        base = DAY0 + 82800000
        records = [bar("BTCUSDT", base + i * INTERVAL) for i in range(5)]
        program = {"BTCUSDT": {1: 1}}  # abre long en 23:00, fill 23:15
        with tempfile.TemporaryDirectory() as tmp:
            result = run(records, run_id="ff", strategy=SyntheticPulseStrategy(program=program), tmp=tmp)
            events = [e["event"] for e in Journal.read_all(result.run_dir / "events.jsonl")]
        self.assertEqual(result.summary["overnight_positions"], 0)
        self.assertEqual(result.summary["final_positions"]["BTCUSDT"], 0)
        self.assertTrue(any(e["event_type"] == "FORCED_FLAT" for e in events))
        # posición cerrada exactamente en la barra 23:45 (offset canónico)
        self.assertTrue(cfg.is_forced_flat_bar(DAY0 + 85500000))


class KillSwitchIntegrationTests(unittest.TestCase):
    def test_pending_entry_is_cancelled_when_manual_kill_switch_appears(self):
        class ArmFlagThenEnter(SyntheticPulseStrategy):
            def __init__(self, flag_path):
                super().__init__(program={})
                self.flag_path = flag_path

            def target_exposure(self, symbol, symbol_bar_index, market_bar):
                if symbol_bar_index == 1:
                    self.flag_path.write_text("manual\n", encoding="ascii")
                    return 1
                return 0

        records = [bar("BTCUSDT", DAY0 + i * INTERVAL) for i in range(3)]
        with tempfile.TemporaryDirectory() as tmp:
            run_id = "ks-pending"
            flag = Path(tmp) / run_id / "kill_switch.flag"
            result = run(
                records, run_id=run_id, strategy=ArmFlagThenEnter(flag), tmp=tmp)
            events = [e["event"] for e in Journal.read_all(
                result.run_dir / "events.jsonl")]
        self.assertTrue(result.kill_switch_active)
        self.assertEqual(result.summary["fill_count"], 0)
        self.assertEqual(result.summary["final_positions"]["BTCUSDT"], 0)
        cancelled = [e for e in events if e["event_type"] == "ORDER_REJECTED"
                     and e["reason_code"] == "KILL_SWITCH_ACTIVE"
                     and "client_order_id" in e["payload"]]
        self.assertEqual(len(cancelled), 1)

    def test_loss_drop_activates_kill_switch_and_flattens(self):
        records = [bar("BTCUSDT", DAY0 + i * INTERVAL) for i in range(6)]
        records[2] = bar("BTCUSDT", DAY0 + 2 * INTERVAL, open_=100, close=80)  # -20% con long
        program = {"BTCUSDT": {1: 1, 4: 1}}  # intenta long en bar1 y reintentar en bar4
        with tempfile.TemporaryDirectory() as tmp:
            result = run(records, run_id="ks", strategy=SyntheticPulseStrategy(program=program), tmp=tmp)
            events = [e["event"] for e in Journal.read_all(result.run_dir / "events.jsonl")]
            self.assertTrue(result.kill_switch_active)
            self.assertTrue(any(e["event_type"] == "KILL_SWITCH_ACTIVATED" for e in events))
            self.assertEqual(result.summary["final_positions"]["BTCUSDT"], 0)
            # con kill switch activo la decisión fuerza flat: no se abre una NUEVA entrada
            # (solo existe la entrada long inicial; el reintento del bar4 no genera orden).
            entry_orders = [e for e in events if e["event_type"] == "ORDER_ACCEPTED"
                            and abs(int(e["payload"]["to_exposure"])) > abs(int(e["payload"]["from_exposure"]))]
            self.assertEqual(len(entry_orders), 1)
            # el flag persiste para el siguiente reinicio
            self.assertTrue((result.run_dir / "kill_switch.flag").exists())


class ReconciliationTests(unittest.TestCase):
    def _run_and_load(self, tmp):
        records = [bar("BTCUSDT", DAY0 + i * INTERVAL) for i in range(12)]
        result = run(records, run_id="rc", strategy=SyntheticPulseStrategy(), tmp=tmp)
        entries = Journal.read_all(result.run_dir / "events.jsonl")
        checkpoint = CheckpointStore(result.run_dir / "checkpoint.json").read()
        return result, entries, checkpoint

    def test_reconciliation_passes_on_consistent_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, _, _ = self._run_and_load(tmp)
        self.assertEqual(result.reconciliation_state, "RECONCILIATION_PASS")
        self.assertEqual(result.state, "COMPLETE")

    def test_position_mismatch_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, entries, checkpoint = self._run_and_load(tmp)
        corrupt = copy.deepcopy(checkpoint)
        corrupt["positions"]["BTCUSDT"] = 1  # inconsistente con los fills
        result = reconcile(entries=entries, checkpoint=corrupt, live_positions=checkpoint["positions"],
                           live_equity=checkpoint["equity"],
                           live_realized_pnl=checkpoint["daily_realized_pnl"],
                           live_open_order_ids=set(), overnight_positions=0,
                           daily_counters=checkpoint["daily_counters"], symbols=SYMBOLS, run_id="rc")
        self.assertEqual(result.state, "RECONCILIATION_FAIL")

    def test_journal_checkpoint_sequence_mismatch_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, entries, checkpoint = self._run_and_load(tmp)
        corrupt = copy.deepcopy(checkpoint)
        corrupt["last_sequence_number"] = checkpoint["last_sequence_number"] - 1
        result = reconcile(entries=entries, checkpoint=corrupt, live_positions=checkpoint["positions"],
                           live_equity=checkpoint["equity"],
                           live_realized_pnl=checkpoint["daily_realized_pnl"],
                           live_open_order_ids=set(), overnight_positions=0,
                           daily_counters=checkpoint["daily_counters"], symbols=SYMBOLS, run_id="rc")
        self.assertEqual(result.state, "RECONCILIATION_FAIL")

    def test_duplicate_fill_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, entries, checkpoint = self._run_and_load(tmp)
        fill_entry = next(e for e in entries if e["event"]["event_type"] == "FILL_CREATED")
        tampered = entries + [copy.deepcopy(fill_entry)]
        result = reconcile(entries=tampered, checkpoint=checkpoint, live_positions=checkpoint["positions"],
                           live_equity=checkpoint["equity"],
                           live_realized_pnl=checkpoint["daily_realized_pnl"],
                           live_open_order_ids=set(), overnight_positions=0,
                           daily_counters=checkpoint["daily_counters"], symbols=SYMBOLS, run_id="rc")
        self.assertEqual(result.state, "RECONCILIATION_FAIL")
        self.assertTrue(any("filled more than once" in m or "duplicate fill" in m for m in result.mismatches))

    def test_run_id_and_realized_pnl_mismatches_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, entries, checkpoint = self._run_and_load(tmp)
        for field, value in (("run_id", "wrong-run"),
                             ("daily_realized_pnl", "999")):
            with self.subTest(field=field):
                corrupt = copy.deepcopy(checkpoint)
                corrupt[field] = value
                result = reconcile(
                    entries=entries, checkpoint=corrupt,
                    live_positions=checkpoint["positions"],
                    live_equity=checkpoint["equity"],
                    live_realized_pnl=checkpoint["daily_realized_pnl"],
                    live_open_order_ids=set(), overnight_positions=0,
                    daily_counters=checkpoint["daily_counters"],
                    symbols=SYMBOLS, run_id="rc")
                self.assertEqual(result.state, "RECONCILIATION_FAIL")

    def test_malformed_checkpoint_state_fails_without_exception(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, entries, checkpoint = self._run_and_load(tmp)
        corrupt = copy.deepcopy(checkpoint)
        corrupt["positions"] = "invalid"
        corrupt["overnight_positions"] = "invalid"
        result = reconcile(
            entries=entries, checkpoint=corrupt,
            live_positions=checkpoint["positions"],
            live_equity=checkpoint["equity"],
            live_realized_pnl=checkpoint["daily_realized_pnl"],
            live_open_order_ids=set(), overnight_positions=0,
            daily_counters=checkpoint["daily_counters"],
            symbols=SYMBOLS, run_id="rc")
        self.assertEqual(result.state, "RECONCILIATION_FAIL")


class RecoveryTests(unittest.TestCase):
    def _program(self):
        return {"BTCUSDT": {1: 1, 2: 1, 3: 1, 4: 0, 6: -1, 7: -1, 8: -1, 9: 0}}

    def _records(self):
        return [bar("BTCUSDT", DAY0 + i * INTERVAL) for i in range(12)]

    def _resume(self, records, run_id, runs_root):
        engine = PaperEngine(config=load_config(), run_id=run_id, runs_root=runs_root,
                             strategy=SyntheticPulseStrategy(program=self._program()), allow_overwrite=True)
        return engine.resume(source_of(records), input_reference=input_ref(records))

    def test_crash_after_order_accepted_produces_exactly_one_fill(self):
        records = self._records()
        with tempfile.TemporaryDirectory() as base, tempfile.TemporaryDirectory() as unint:
            uninterrupted = run(records, run_id="rec", strategy=SyntheticPulseStrategy(program=self._program()), tmp=unint)
            engine = PaperEngine(config=load_config(), run_id="rec", runs_root=Path(base),
                                 strategy=SyntheticPulseStrategy(program=self._program()),
                                 crash_after=("ORDER_ACCEPTED", 1))
            with self.assertRaises(CrashInjected):
                engine.run(source_of(records), input_reference=input_ref(records))
            resumed = self._resume(records, "rec", Path(base))
            self.assertEqual(resumed.state, "COMPLETE")
            self.assertEqual(resumed.summary["fill_count"], uninterrupted.summary["fill_count"])
            self.assertEqual((resumed.run_dir / "fills.csv").read_bytes(),
                             (uninterrupted.run_dir / "fills.csv").read_bytes())
            self.assertEqual((resumed.run_dir / "orders.csv").read_bytes(),
                             (uninterrupted.run_dir / "orders.csv").read_bytes())
            self.assertEqual(resumed.summary["final_positions"], uninterrupted.summary["final_positions"])
            self.assertEqual(resumed.summary["equity"], uninterrupted.summary["equity"])

    def test_crash_after_fill_does_not_duplicate_fill(self):
        records = self._records()
        with tempfile.TemporaryDirectory() as base, tempfile.TemporaryDirectory() as unint:
            uninterrupted = run(records, run_id="rec2", strategy=SyntheticPulseStrategy(program=self._program()), tmp=unint)
            engine = PaperEngine(config=load_config(), run_id="rec2", runs_root=Path(base),
                                 strategy=SyntheticPulseStrategy(program=self._program()),
                                 crash_after=("FILL_CREATED", 1))
            with self.assertRaises(CrashInjected):
                engine.run(source_of(records), input_reference=input_ref(records))
            resumed = PaperEngine(config=load_config(), run_id="rec2", runs_root=Path(base),
                                  strategy=SyntheticPulseStrategy(program=self._program()), allow_overwrite=True)
            result = resumed.resume(source_of(records), input_reference=input_ref(records))
            self.assertEqual(result.summary["fill_count"], uninterrupted.summary["fill_count"])
            self.assertEqual((result.run_dir / "fills.csv").read_bytes(),
                             (uninterrupted.run_dir / "fills.csv").read_bytes())
            # exactamente un fill por orden: sin ids de fill duplicados
            fill_ids = [e["event"]["payload"]["fill_id"]
                        for e in Journal.read_all(result.run_dir / "events.jsonl")
                        if e["event"]["event_type"] == "FILL_CREATED"]
            self.assertEqual(len(fill_ids), len(set(fill_ids)))

    def test_recovery_reconstructs_same_state(self):
        records = self._records()
        with tempfile.TemporaryDirectory() as base, tempfile.TemporaryDirectory() as unint:
            uninterrupted = run(records, run_id="rec3", strategy=SyntheticPulseStrategy(program=self._program()), tmp=unint)
            engine = PaperEngine(config=load_config(), run_id="rec3", runs_root=Path(base),
                                 strategy=SyntheticPulseStrategy(program=self._program()),
                                 crash_after=("ORDER_ACCEPTED", 2))
            with self.assertRaises(CrashInjected):
                engine.run(source_of(records), input_reference=input_ref(records))
            resumed = self._resume(records, "rec3", Path(base))
            self.assertEqual(resumed.reconciliation_state, "RECONCILIATION_PASS")
            for name in ("orders.csv", "fills.csv", "positions.csv"):
                self.assertEqual((resumed.run_dir / name).read_bytes(),
                                 (uninterrupted.run_dir / name).read_bytes(), name)

    def test_journal_corruption_refuses_resume_and_arms_kill_switch(self):
        records = self._records()
        with tempfile.TemporaryDirectory() as base:
            engine = PaperEngine(config=load_config(), run_id="corr", runs_root=Path(base),
                                 strategy=SyntheticPulseStrategy(program=self._program()),
                                 crash_after=("ORDER_ACCEPTED", 1))
            with self.assertRaises(CrashInjected):
                engine.run(source_of(records), input_reference=input_ref(records))
            journal_path = Path(base) / "corr" / "events.jsonl"
            lines = journal_path.read_text(encoding="utf-8").splitlines()
            tampered = json.loads(lines[2]); tampered["event"]["reason_code"] = "X"
            lines[2] = json.dumps(tampered, sort_keys=True, separators=(",", ":"))
            journal_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            resumed = PaperEngine(config=load_config(), run_id="corr", runs_root=Path(base),
                                  strategy=SyntheticPulseStrategy(program=self._program()), allow_overwrite=True)
            with self.assertRaises(RecoveryError):
                resumed.resume(source_of(records), input_reference=input_ref(records))
            self.assertTrue((Path(base) / "corr" / "kill_switch.flag").exists())

    def test_config_hash_mismatch_blocks_resume(self):
        records = self._records()
        with tempfile.TemporaryDirectory() as base:
            engine = PaperEngine(config=load_config(), run_id="cfg", runs_root=Path(base),
                                 strategy=SyntheticPulseStrategy(program=self._program()),
                                 crash_after=("ORDER_ACCEPTED", 2))
            with self.assertRaises(CrashInjected):
                engine.run(source_of(records), input_reference=input_ref(records))
            ckpt_path = Path(base) / "cfg" / "checkpoint.json"
            doc = json.loads(ckpt_path.read_text(encoding="utf-8"))
            doc["config_sha256"] = "0" * 64
            ckpt_path.write_text(json.dumps(doc, sort_keys=True, indent=2) + "\n", encoding="utf-8")
            resumed = PaperEngine(config=load_config(), run_id="cfg", runs_root=Path(base),
                                  strategy=SyntheticPulseStrategy(program=self._program()), allow_overwrite=True)
            with self.assertRaises(RecoveryError):
                resumed.resume(source_of(records), input_reference=input_ref(records))
            self.assertTrue((Path(base) / "cfg" / "kill_switch.flag").exists())

    def test_checkpoint_decode_failure_blocks_resume_and_arms_kill_switch(self):
        records = self._records()
        with tempfile.TemporaryDirectory() as base:
            engine = PaperEngine(
                config=load_config(), run_id="bad-checkpoint", runs_root=Path(base),
                strategy=SyntheticPulseStrategy(program=self._program()),
                crash_after=("ORDER_ACCEPTED", 2))
            with self.assertRaises(CrashInjected):
                engine.run(source_of(records), input_reference=input_ref(records))
            checkpoint_path = Path(base) / "bad-checkpoint" / "checkpoint.json"
            checkpoint_path.write_text("{not-json", encoding="ascii")
            resumed = PaperEngine(
                config=load_config(), run_id="bad-checkpoint", runs_root=Path(base),
                strategy=SyntheticPulseStrategy(program=self._program()),
                allow_overwrite=True)
            with self.assertRaises(RecoveryError):
                resumed.resume(source_of(records), input_reference=input_ref(records))
            self.assertTrue(
                (Path(base) / "bad-checkpoint" / "kill_switch.flag").exists())

    def test_input_identity_mismatch_blocks_resume(self):
        records = self._records()
        with tempfile.TemporaryDirectory() as base:
            engine = PaperEngine(
                config=load_config(), run_id="input-id", runs_root=Path(base),
                strategy=SyntheticPulseStrategy(program=self._program()),
                crash_after=("ORDER_ACCEPTED", 1))
            with self.assertRaises(CrashInjected):
                engine.run(source_of(records), input_reference=input_ref(records))
            altered = copy.deepcopy(records)
            altered[-1]["close"] = "101"
            resumed = PaperEngine(
                config=load_config(), run_id="input-id", runs_root=Path(base),
                strategy=SyntheticPulseStrategy(program=self._program()),
                allow_overwrite=True)
            with self.assertRaises(RecoveryError):
                resumed.resume(source_of(altered), input_reference=input_ref(altered))


if __name__ == "__main__":
    unittest.main()
