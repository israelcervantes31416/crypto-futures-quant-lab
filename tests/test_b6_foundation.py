"""Pruebas focales B6.1 — foundation paper local.

Offline y deterministas. No red, exchanges, testnet ni live.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from b6paper import config as cfg
from b6paper.artifacts import RunArtifactError
from b6paper.broker import BrokerError, PaperBroker, client_order_id
from b6paper.engine import PaperEngine
from b6paper.events import OrderIntent, EVENT_SCHEMA_VERSION
from b6paper.journal import Journal, JournalError
from b6paper.portfolio import Portfolio
from b6paper.replay import ReplayError, ReplayBarSource
from b6paper.strategy import (SyntheticPulseStrategy, StrategyError, build_strategy,
                              FLAT, SYNTHETIC_PULSE)

ROOT = Path(__file__).resolve().parents[1]
DAY0 = 1768780800000  # 2026-01-19T00:00:00Z, aligned start away from 23:45
INTERVAL = 900000
SYMBOLS = ["BTCUSDT", "ETHUSDT"]


def bar(symbol: str, bar_open_ms: int, price: int = 100, split: str = "TRAIN") -> dict:
    return {"symbol": symbol, "bar_open_ms": bar_open_ms, "open": str(price),
            "high": str(price + 1), "low": str(price - 1), "close": str(price),
            "split_label": split}


def contiguous(symbols, count, start=DAY0, price=100) -> list[dict]:
    records = []
    for index in range(count):
        for symbol in symbols:
            records.append(bar(symbol, start + index * INTERVAL, price))
    return records


def source(records, gap_tol=0) -> ReplayBarSource:
    return ReplayBarSource(records, symbols=SYMBOLS, interval_ms=INTERVAL,
                           gap_tolerance_intervals=gap_tol)


def load_config() -> dict:
    return cfg.load_config(ROOT)


def run_engine(records, *, run_id, strategy, tmp, gap_tol=0):
    engine = PaperEngine(config=load_config(), run_id=run_id, runs_root=Path(tmp),
                         strategy=strategy)
    ref = {"schema": "track-b-b6-paper-input-reference-v1", "source_kind": "TEST",
           "source_relative": "in_memory", "symbols": SYMBOLS,
           "input_content_sha256": source(records, gap_tol).content_sha256()}
    return engine.run(source(records, gap_tol), input_reference=ref)


class ConfigFreezeTests(unittest.TestCase):
    def test_frozen_config_hash_matches(self) -> None:
        config = load_config()
        self.assertEqual(cfg.canonical_config_sha256(config), cfg.FROZEN_CONFIG_SHA256)
        self.assertIs(config["paper_system"]["network_allowed"], False)
        self.assertIs(config["authorizations"]["economic_strategy_allowed"], False)

    def test_forced_flat_bar_is_2345_utc(self) -> None:
        self.assertTrue(cfg.is_forced_flat_bar(DAY0 + (23 * 60 + 45) * 60000))
        self.assertFalse(cfg.is_forced_flat_bar(DAY0))


class FlatStrategyTests(unittest.TestCase):
    def test_flat_produces_zero_orders_and_fills(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = run_engine(contiguous(SYMBOLS, 12), run_id="flat-1",
                                strategy=build_strategy(FLAT), tmp=tmp)
        self.assertEqual(result.state, "COMPLETE")
        self.assertEqual(result.summary["order_count"], 0)
        self.assertEqual(result.summary["fill_count"], 0)
        self.assertEqual(result.summary["final_positions"], {"BTCUSDT": 0, "ETHUSDT": 0})
        self.assertEqual(result.summary["equity"], "1")
        self.assertNotIn("ORDER_ACCEPTED", result.event_counts)
        self.assertNotIn("SIGNAL_CREATED", result.event_counts)


class SyntheticAuthorizationTests(unittest.TestCase):
    def test_synthetic_requires_explicit_flag(self) -> None:
        with self.assertRaises(StrategyError):
            build_strategy(SYNTHETIC_PULSE, allow_synthetic_test_signal=False)
        strategy = build_strategy(SYNTHETIC_PULSE, allow_synthetic_test_signal=True)
        self.assertEqual(strategy.name, SYNTHETIC_PULSE)
        self.assertIs(strategy.economic_strategy, False)

    def test_unknown_strategy_rejected(self) -> None:
        with self.assertRaises(StrategyError):
            build_strategy("MOMENTUM_ALPHA", allow_synthetic_test_signal=True)


class LifecycleTests(unittest.TestCase):
    def _events(self, run_dir: Path) -> list[dict]:
        return [entry["event"] for entry in Journal.read_all(run_dir / "events.jsonl")]

    def test_signal_fills_next_bar_never_same_bar(self) -> None:
        strategy = SyntheticPulseStrategy()
        with tempfile.TemporaryDirectory() as tmp:
            result = run_engine(contiguous(["BTCUSDT"], 12), run_id="pulse-1",
                                strategy=strategy, tmp=tmp)
            events = self._events(result.run_dir)
        orders = {e["payload"]["client_order_id"]: e for e in events if e["event_type"] == "ORDER_ACCEPTED"}
        fills = {e["payload"]["client_order_id"]: e for e in events if e["event_type"] == "FILL_CREATED"}
        self.assertTrue(orders and fills)
        for order_id, order in orders.items():
            fill = fills[order_id]
            self.assertEqual(fill["payload"]["fill_bar_open_ms"],
                             order["payload"]["decision_bar_open_ms"] + INTERVAL)
            # nunca same-bar: el fill ocurre estrictamente después de la decisión
            self.assertGreater(fill["payload"]["fill_bar_open_ms"],
                               order["payload"]["decision_bar_open_ms"])

    def test_close_order_returns_to_flat(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = run_engine(contiguous(["BTCUSDT"], 12), run_id="pulse-2",
                                strategy=SyntheticPulseStrategy(), tmp=tmp)
        self.assertEqual(result.summary["final_positions"]["BTCUSDT"], 0)
        self.assertTrue(any(f["to_exposure"] == 0 for f in result.fills))

    def test_client_order_id_is_deterministic(self) -> None:
        self.assertEqual(
            client_order_id("r", "BTCUSDT", DAY0, 0, 1), "b6ord-BTCUSDT-{}-0to1".format(DAY0))
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            first = run_engine(contiguous(["BTCUSDT"], 12), run_id="det", strategy=SyntheticPulseStrategy(), tmp=a)
            second = run_engine(contiguous(["BTCUSDT"], 12), run_id="det", strategy=SyntheticPulseStrategy(), tmp=b)
            self.assertEqual(
                (first.run_dir / "orders.csv").read_bytes(),
                (second.run_dir / "orders.csv").read_bytes())


class PortfolioTransitionTests(unittest.TestCase):
    def test_direct_reversal_is_blocked(self) -> None:
        portfolio = Portfolio(symbols=SYMBOLS, fee_per_side="0.0005",
                              slippage_bps_per_side={"BTCUSDT": 1, "ETHUSDT": 2})
        self.assertEqual(portfolio.can_transition(1, -1), (False, "DIRECT_REVERSAL_BLOCKED"))
        self.assertEqual(portfolio.can_transition(-1, 1), (False, "DIRECT_REVERSAL_BLOCKED"))
        self.assertEqual(portfolio.can_transition(0, 1)[0], True)
        self.assertEqual(portfolio.can_transition(1, 0)[0], True)

    def test_engine_rejects_direct_reversal(self) -> None:
        program = {"BTCUSDT": {1: 1, 2: -1}}
        with tempfile.TemporaryDirectory() as tmp:
            result = run_engine(contiguous(["BTCUSDT"], 6), run_id="rev",
                                strategy=SyntheticPulseStrategy(program=program), tmp=tmp)
            events = [e["event"] for e in Journal.read_all(result.run_dir / "events.jsonl")]
        rejected = [e for e in events if e["event_type"] == "ORDER_REJECTED"]
        self.assertTrue(any(e["reason_code"] == "DIRECT_REVERSAL_BLOCKED" for e in rejected))


class BrokerGuardTests(unittest.TestCase):
    def test_no_double_order_and_no_double_fill(self) -> None:
        broker = PaperBroker("run", interval_ms=INTERVAL)
        intent = OrderIntent(EVENT_SCHEMA_VERSION, "run", "BTCUSDT", DAY0, 0, 1, "TARGET")
        order = broker.create_order(intent)
        with self.assertRaises(BrokerError):
            broker.create_order(intent)  # mismo client_order_id -> conflicto
        from decimal import Decimal
        broker.fill_order(order, fill_price="100", fill_bar_open_ms=DAY0 + INTERVAL,
                          turnover=Decimal("1"), fee_cost=Decimal("0"), slippage_cost=Decimal("0"))
        with self.assertRaises(BrokerError):
            broker.fill_order(order, fill_price="100", fill_bar_open_ms=DAY0 + INTERVAL,
                              turnover=Decimal("1"), fee_cost=Decimal("0"), slippage_cost=Decimal("0"))


class ReplayValidationTests(unittest.TestCase):
    def test_duplicate_bar_detected_without_duplicate_work(self) -> None:
        records = contiguous(["BTCUSDT"], 12)
        with_dup = records[:5] + [dict(records[4])] + records[5:]
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            clean = run_engine(records, run_id="c", strategy=SyntheticPulseStrategy(), tmp=a)
            dup = run_engine(with_dup, run_id="c", strategy=SyntheticPulseStrategy(), tmp=b)
        self.assertEqual(dup.summary["duplicate_count"], 1)
        self.assertEqual(clean.summary["order_count"], dup.summary["order_count"])
        self.assertEqual(clean.summary["fill_count"], dup.summary["fill_count"])

    def test_out_of_order_halts(self) -> None:
        # BTC avanza a DAY0+5I; luego llega una barra nueva (no vista) con timestamp
        # anterior al último global -> regresión temporal, no duplicado.
        records = contiguous(["BTCUSDT"], 6)
        records.append(bar("ETHUSDT", DAY0))  # timestamp < último global, símbolo nuevo
        with tempfile.TemporaryDirectory() as tmp:
            result = run_engine(records, run_id="ooo", strategy=build_strategy(FLAT), tmp=tmp)
        self.assertEqual(result.state, "HALTED")
        self.assertEqual(result.halt_reason, "OUT_OF_ORDER")

    def test_gap_halts(self) -> None:
        records = [bar("BTCUSDT", DAY0), bar("BTCUSDT", DAY0 + 3 * INTERVAL)]
        with tempfile.TemporaryDirectory() as tmp:
            result = run_engine(records, run_id="gap", strategy=build_strategy(FLAT), tmp=tmp)
        self.assertEqual(result.state, "HALTED")
        self.assertEqual(result.halt_reason, "GAP")

    def test_invalid_ohlc_halts(self) -> None:
        bad = [bar("BTCUSDT", DAY0)]
        bad.append({"symbol": "BTCUSDT", "bar_open_ms": DAY0 + INTERVAL,
                    "open": "0", "high": "1", "low": "0", "close": "1"})  # open no positivo
        with tempfile.TemporaryDirectory() as tmp:
            result = run_engine(bad, run_id="ohlc", strategy=build_strategy(FLAT), tmp=tmp)
        self.assertEqual(result.state, "HALTED")
        self.assertEqual(result.halt_reason, "NONFINITE_OR_NONPOSITIVE_OHLC")

    def test_misaligned_timestamp_halts(self) -> None:
        records = [bar("BTCUSDT", DAY0), bar("BTCUSDT", DAY0 + INTERVAL + 1)]
        with tempfile.TemporaryDirectory() as tmp:
            result = run_engine(records, run_id="mis", strategy=build_strategy(FLAT), tmp=tmp)
        self.assertEqual(result.state, "HALTED")
        self.assertIn(result.halt_reason, {"MISALIGNED_TIMESTAMP", "MISALIGNED_STEP"})

    def test_validation_test_oos_splits_inaccessible(self) -> None:
        for split in ("VALIDATION", "TEST", "OOS"):
            with self.assertRaises(ReplayError):
                ReplayBarSource([bar("BTCUSDT", DAY0, split=split)], symbols=SYMBOLS,
                                interval_ms=INTERVAL)

    def test_forbidden_partition_path_is_rejected_before_csv_access(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            forbidden = Path(tmp) / "OOS" / "missing.csv"
            with self.assertRaises(ReplayError):
                ReplayBarSource.from_csv(
                    forbidden, symbols=SYMBOLS, interval_ms=INTERVAL)

    def test_timestamps_are_utc_bar_derived(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = run_engine(contiguous(["BTCUSDT"], 6), run_id="ts",
                                strategy=SyntheticPulseStrategy(), tmp=tmp)
            events = Journal.read_all(result.run_dir / "events.jsonl")
        opens = {DAY0 + i * INTERVAL for i in range(6)}
        for entry in events:
            timestamp = entry["event"]["timestamp_ms"]
            self.assertIsInstance(timestamp, int)
            self.assertIn(timestamp, opens)


class JournalManifestTests(unittest.TestCase):
    def test_journal_hash_chain_valid_and_tamper_detected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = run_engine(contiguous(["BTCUSDT"], 12), run_id="j",
                                strategy=SyntheticPulseStrategy(), tmp=tmp)
            path = result.run_dir / "events.jsonl"
            entries = Journal.verify_chain(path)
            self.assertTrue(entries)
            lines = path.read_text(encoding="utf-8").splitlines()
            tampered = json.loads(lines[3])
            tampered["event"]["reason_code"] = "TAMPERED"
            lines[3] = json.dumps(tampered, sort_keys=True, separators=(",", ":"))
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            with self.assertRaises(JournalError):
                Journal.verify_chain(path)

    def test_manifest_is_exact_and_hashes_match(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = run_engine(contiguous(SYMBOLS, 8), run_id="m",
                                strategy=build_strategy(FLAT), tmp=tmp)
            run_dir = result.run_dir
            listed = {entry["relative_path"] for entry in result.manifest["artifacts"]}
            self.assertEqual(listed, {
                "config.snapshot.json", "input_reference.json", "events.jsonl",
                "orders.csv", "fills.csv", "positions.csv", "run_summary.json"})
            from b2data import artifacts as art
            for entry in result.manifest["artifacts"]:
                target = run_dir / entry["relative_path"]
                self.assertEqual(art.sha256_file(target), entry["sha256"])
                self.assertEqual(target.stat().st_size, entry["byte_size"])

    def test_no_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_engine(contiguous(["BTCUSDT"], 4), run_id="dup", strategy=build_strategy(FLAT), tmp=tmp)
            with self.assertRaises(RunArtifactError):
                run_engine(contiguous(["BTCUSDT"], 4), run_id="dup", strategy=build_strategy(FLAT), tmp=tmp)


class DeterminismTests(unittest.TestCase):
    def test_same_input_same_deterministic_hash(self) -> None:
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            first = run_engine(contiguous(SYMBOLS, 12), run_id="same",
                               strategy=SyntheticPulseStrategy(), tmp=a)
            second = run_engine(contiguous(SYMBOLS, 12), run_id="same",
                                strategy=SyntheticPulseStrategy(), tmp=b)
            self.assertEqual(first.manifest["deterministic_content_sha256"],
                             second.manifest["deterministic_content_sha256"])
            for name in ("events.jsonl", "orders.csv", "fills.csv", "positions.csv", "run_summary.json"):
                self.assertEqual((first.run_dir / name).read_bytes(),
                                 (second.run_dir / name).read_bytes(), name)


class NoTradingSurfaceTests(unittest.TestCase):
    def test_package_has_no_trading_or_network_surface(self) -> None:
        # Los tokens prohibidos se ensamblan por fragmentos para que su literal
        # NO aparezca en el fuente de este test (que el propio validador escanea).
        def frag(*parts: str) -> str:
            return "".join(parts)
        forbidden = [
            frag("listen", "key"), frag("user", "data", "stream"),
            frag("x-mbx-", "api", "key"), frag("ok-access-", "key"),
            frag("/sapi/", "v1/"), frag("/fapi/v1/", "order"),
            frag("/fapi/v1/", "batch", "orders"), frag("/api/v5/", "trade"),
            frag("with", "draw"), frag("binance", ".com"), frag("okx", ".com"),
            frag("bybit", ".com"), frag("api", "_key"), frag("secret", "="),
        ]
        package = ROOT / "b6paper"
        for path in sorted(package.glob("*.py")):
            text = path.read_text(encoding="utf-8").lower()
            for token in forbidden:
                self.assertNotIn(token, text, f"{path.name} contains forbidden token")


if __name__ == "__main__":
    unittest.main()
