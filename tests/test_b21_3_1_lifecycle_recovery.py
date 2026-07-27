"""B21.3.1 — reproduction and regression guards for the premature-exit P0.

The frozen champion emits entry signals only on hourly closes.  The runtime
evaluates every 15 minutes.  B21.3 closed any open position whose symbol was
absent from ``decision.targets``, so a position opened at 16:00 was closed at
16:15.  These tests encode the corrected contract: absence of a *new entry
signal* is never an exit instruction.
"""
from __future__ import annotations

import math
import tempfile
import unittest
from pathlib import Path

from b21_3bot.market import Kline
from b21_3bot.runtime import Runtime
from b21_3bot.safety import AccountLease, PositionRisk
from b21_3bot.strategy import FrozenChampion
from b21_3bot.telemetry import OpenTrade

M15 = 900_000
HOUR = 3_600_000
DAY = 86_400_000
HISTORY_BARS = 2977
DAY_INDEX = 20_500
SLOT_1600 = DAY_INDEX * DAY + 64 * M15
SLOT_1615 = SLOT_1600 + M15
SLOT_1630 = SLOT_1600 + 2 * M15
SLOT_1645 = SLOT_1600 + 3 * M15


def build_history(symbol: str, *, day_drift: float, noise: float = 0.0005,
                  seed: int = 7, end_slot: int = SLOT_1600,
                  count: int = HISTORY_BARS) -> list[Kline]:
    """Deterministic history whose final bar closes exactly at ``end_slot``."""
    last_open = end_slot - M15
    start = last_open - (count - 1) * M15
    price = 100.0
    values: list[Kline] = []
    state = seed
    day_of_end = end_slot // DAY
    for index in range(count):
        opened = start + index * M15
        state = (state * 1103515245 + 12345) % 2147483648
        step = noise if (state >> 16) % 2 else -noise
        if opened // DAY == day_of_end:
            step += day_drift
        price *= math.exp(step)
        values.append(Kline(
            symbol=symbol, interval="15m", open_time_ms=opened,
            close_time_ms=opened + M15 - 1,
            open=price * (1 - noise / 4), high=price * (1 + noise),
            low=price * (1 - noise), close=price,
            volume=10_000, quote_volume=5_000_000,
            taker_buy_base=5_000, closed=True))
    return values


def histories_at(slot: int) -> dict[str, list[Kline]]:
    return {
        "BTCUSDT": build_history("BTCUSDT", day_drift=0.00030, end_slot=slot),
        "ETHUSDT": build_history(
            "ETHUSDT", day_drift=0.00002, seed=99, end_slot=slot),
    }


def latest_for(history: list[Kline]) -> dict:
    close = history[-1].close
    return {
        "bid_price": close * 0.99995, "ask_price": close * 1.00005,
        "bid_quantity": 500, "ask_quantity": 500,
        "funding_rate": 0.0, "mark_price": close,
    }


class _Lease(AccountLease):
    """Valid Demo lease stub; never performs input/output."""

    def assert_valid(self, now_ms: int) -> None:  # noqa: D102
        return None


_ORDER_SURFACE = (
    "submit", "order", "algo", "cancel", "close", "flatten", "protect",
    "market", "reduce", "leverage", "margin",
)


class _Adapter:
    """Adapter placeholder: reads are inert, any order surface call fails."""

    def __init__(self) -> None:
        self.rest = None
        self.entries_blocked_reason = None
        self.symbols = ("BTCUSDT", "ETHUSDT")

    def __getattr__(self, name):  # pragma: no cover - defensive
        if any(token in name.casefold() for token in _ORDER_SURFACE):
            raise AssertionError(
                f"reproduction must not transmit orders ({name})")
        return None


def make_runtime(root: Path, slot: int, *, now_ms: int | None = None):
    """Runtime seeded at ``slot`` with one open BTCUSDT LONG position."""
    stamp = int(now_ms if now_ms is not None else slot + 5_000)
    runtime = Runtime(root=root, now_ms=lambda: stamp)
    values = histories_at(slot)
    for symbol, history in values.items():
        runtime.market.seed(symbol, history)
        runtime.market.latest[symbol].update(latest_for(history))
    runtime.mode = "DEMO"
    runtime.adapter = _Adapter()
    runtime.lease = _Lease(
        lease_id="test", owner_pid=1, issued_ms=stamp,
        expires_ms=stamp + 3_600_000,
        authenticated_host="https://demo-fapi.binance.com",
        account_reconciled=True, config_sha256="test")
    runtime.operational_state = "RUNNING"
    return runtime, values


def seed_open_position(runtime, values, *, entry_slot: int = SLOT_1600,
                       initial_risk_usdt: float = 5.0):
    entry_price = float(values["BTCUSDT"][-1].close)
    trade = OpenTrade(
        trade_id="b21-3-1-repro-trade",
        signal_event_id="b21-3-1-repro-signal",
        decision_id="b21-3-1-repro-decision",
        symbol="BTCUSDT", side="LONG",
        engine="B21_3_OPERATIONAL_CHAMPION",
        entry_regime="DIRECTIONAL",
        entry_time_ms=entry_slot,
        entry_price=entry_price,
        quantity=0.01,
        initial_risk_usdt=float(initial_risk_usdt),
        leverage_level=3, leverage=4,
        risk_fraction=0.01, maximum_notional_fraction=0.225,
        initial_margin_usdt=25.0)
    runtime.ledger.open_trade(trade)
    runtime.risk.positions["BTCUSDT"] = PositionRisk(
        symbol="BTCUSDT", side="LONG", notional=entry_price * 0.01,
        open_risk_fraction=0.01, first_fill_ms=entry_slot,
        entry_price=entry_price, current_price=entry_price,
        leverage_level=3)
    return trade


def record_closes(runtime) -> list[dict]:
    """Intercept close decisions without exercising exchange mechanics."""
    closes: list[dict] = []

    def _capture(trade, *, reason, reference_price=None, **kwargs):
        closes.append({
            "symbol": trade.symbol, "reason": reason,
            "reference_price": reference_price})
        return None

    runtime._confirmed_close = _capture
    return closes


SLOT_CONTEXT = {
    "slot_ms": 0, "status": "PASS",
    "decision_eligible_count": 2,
    "decision_eligible_symbols": ["BTCUSDT", "ETHUSDT"],
}


class PrematureExitReproductionTests(unittest.TestCase):
    """P0: an hourly entry must survive the following quarter-hour slots."""

    def test_entry_window_is_hourly_and_off_hour_targets_are_empty(self):
        """Precondition of the defect, asserted explicitly."""
        on_hour = histories_at(SLOT_1600)
        champion = FrozenChampion(symbol_order=tuple(sorted(on_hour)))
        decision = champion.evaluate(
            on_hour, {s: latest_for(h) for s, h in on_hour.items()},
            SLOT_1600, eligible_symbols=set(on_hour))
        self.assertFalse(decision.abstained)
        self.assertIn("BTCUSDT", decision.entry_targets)
        self.assertEqual(len(decision.entry_signals), 1)
        self.assertEqual(decision.entry_signals[0].engine, "DAY_TSMOM")
        for slot in (SLOT_1615, SLOT_1630, SLOT_1645):
            off_hour = histories_at(slot)
            fresh = FrozenChampion(symbol_order=tuple(sorted(off_hour)))
            later = fresh.evaluate(
                off_hour, {s: latest_for(h) for s, h in off_hour.items()},
                slot, eligible_symbols=set(off_hour))
            self.assertEqual(
                later.entry_targets, {},
                "off-hour slots legitimately have no new entry signal")
            self.assertTrue(later.abstained)

    def test_position_opened_on_hour_survives_next_quarter_slots(self):
        """CENTRAL non-negotiable contract of B21.3.1."""
        for slot, label in (
                (SLOT_1615, "16:15"), (SLOT_1630, "16:30"),
                (SLOT_1645, "16:45")):
            with self.subTest(slot=label):
                with tempfile.TemporaryDirectory() as directory:
                    runtime, values = make_runtime(Path(directory), slot)
                    seed_open_position(runtime, values)
                    closes = record_closes(runtime)
                    decision = runtime._process_decision(
                        slot, slot_context={**SLOT_CONTEXT, "slot_ms": slot},
                        allow_entries=False)
                    self.assertEqual(
                        decision.entry_targets, {},
                        "fixture must exercise the off-hour path")
                    self.assertEqual(
                        closes, [],
                        f"{label}: absence of a new entry signal must never "
                        f"close an open position (observed {closes})")
                    self.assertIn(
                        "BTCUSDT", runtime.ledger.open,
                        f"{label}: position must still be held")

    def test_hold_action_is_explicit_and_journalled(self):
        """Every open position receives an explicit action every slot."""
        with tempfile.TemporaryDirectory() as directory:
            runtime, values = make_runtime(Path(directory), SLOT_1615)
            seed_open_position(runtime, values)
            record_closes(runtime)
            runtime._process_decision(
                SLOT_1615,
                slot_context={**SLOT_CONTEXT, "slot_ms": SLOT_1615},
                allow_entries=False)
            plans = runtime.latest_position_plans
            self.assertIn("BTCUSDT", plans)
            self.assertEqual(plans["BTCUSDT"]["action"], "HOLD")
            self.assertEqual(
                plans["BTCUSDT"]["exit_reason"], None)
            kinds = [
                record["payload"]
                for record in runtime.journal.records()
                if record["kind"] == "POSITION_ACTION"
                and record["payload"].get("action")]
            self.assertTrue(
                any(row["action"] == "HOLD" for row in kinds),
                "the HOLD decision must be durably journalled")

    def test_premature_exit_does_not_reappear_after_restart(self):
        """Restart with an open position must still hold on the next slot."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime, values = make_runtime(root, SLOT_1600)
            seed_open_position(runtime, values)
            runtime._checkpoint()

            stamp = SLOT_1615 + 5_000
            recovered = Runtime(root=root, now_ms=lambda: stamp)
            later = histories_at(SLOT_1615)
            for symbol, history in later.items():
                recovered.market.seed(symbol, history)
                recovered.market.latest[symbol].update(latest_for(history))
            recovered._restore_checkpoint(recovered.checkpoint.load())
            recovered.mode = "DEMO"
            recovered.adapter = _Adapter()
            recovered.lease = runtime.lease
            recovered.operational_state = "RUNNING"
            self.assertIn(
                "BTCUSDT", recovered.ledger.open,
                "the open position must survive the checkpoint round trip")
            closes = record_closes(recovered)
            recovered._process_decision(
                SLOT_1615,
                slot_context={**SLOT_CONTEXT, "slot_ms": SLOT_1615},
                allow_entries=False)
            self.assertEqual(
                closes, [],
                f"restart must not resurrect the premature exit ({closes})")
            self.assertIn("BTCUSDT", recovered.ledger.open)


class ExitDispatchTests(unittest.TestCase):
    """A legitimate exit must actually reach the exchange path.

    Added after mutation testing: disabling exit dispatch entirely
    (``for plan in []``) survived the first version of this suite, which means
    a position could have been held forever with unbounded risk and no test
    would have noticed.
    """

    HARD_CAP_SLOT = SLOT_1600 + 23 * HOUR

    def _runtime_past_hard_cap(self, directory: Path):
        slot = SLOT_1615
        runtime, values = make_runtime(Path(directory), slot)
        # entry far enough in the past that the 23h hard cap has elapsed
        seed_open_position(runtime, values, entry_slot=slot - 23 * HOUR)
        return runtime, slot

    def test_hard_cap_exit_is_actually_dispatched(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, slot = self._runtime_past_hard_cap(directory)
            closes = record_closes(runtime)
            runtime._process_decision(
                slot, slot_context={**SLOT_CONTEXT, "slot_ms": slot},
                allow_entries=False)
            self.assertEqual(
                len(closes), 1,
                f"exactly one exit must be dispatched (got {closes})")
            self.assertEqual(
                closes[0]["symbol"], "BTCUSDT")
            self.assertEqual(
                closes[0]["reason"], "HARD_CAP_23H_FROM_FIRST_FILL")
            plan = runtime.latest_position_plans["BTCUSDT"]
            self.assertEqual(plan["action"], "EXIT_HARD_CAP")

    def test_exit_is_not_duplicated_and_keeps_its_original_reason(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, slot = self._runtime_past_hard_cap(directory)
            closes = record_closes(runtime)
            runtime._process_decision(
                slot, slot_context={**SLOT_CONTEXT, "slot_ms": slot},
                allow_entries=False)
            runtime._process_decision(
                slot + M15,
                slot_context={**SLOT_CONTEXT, "slot_ms": slot + M15},
                allow_entries=False)
            reasons = {row["reason"] for row in closes}
            self.assertEqual(
                reasons, {"HARD_CAP_23H_FROM_FIRST_FILL"},
                "a retry must never relabel the in-flight exit")
            plan = runtime.latest_position_plans["BTCUSDT"]
            self.assertIn("EXIT_ALREADY_REQUESTED", plan["blocks"])

    def test_forced_flat_exit_is_dispatched(self):
        with tempfile.TemporaryDirectory() as directory:
            slot = DAY_INDEX * DAY + DAY - M15   # the 23:45 decision
            runtime, values = make_runtime(Path(directory), slot)
            seed_open_position(runtime, values, entry_slot=slot - 4 * HOUR)
            closes = record_closes(runtime)
            runtime._process_decision(
                slot, slot_context={**SLOT_CONTEXT, "slot_ms": slot},
                allow_entries=False)
            self.assertEqual(len(closes), 1)
            self.assertIn("FORCED_FLAT", closes[0]["reason"])

    def test_restart_mid_exit_never_abandons_or_relabels_the_exit(self):
        """The durable book carries EXIT_REQUESTED across a restart.

        Added after mutation testing: discarding the holding book on restore
        survived the suite, yet it loses the in-flight exit state.  A stop
        exit issued at 16:15 would then be re-planned as HOLD at 16:30 once
        price recovered above the stop, silently abandoning an exit that was
        already dispatched to the exchange.
        """
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime, values = make_runtime(root, SLOT_1615)
            entry_price = float(values["BTCUSDT"][-1].close)
            # stop roughly 2 units below entry: 0.01 qty * 200 = 2.0 USDT risk
            seed_open_position(
                runtime, values, initial_risk_usdt=0.01 * 2.0)
            runtime.market.latest["BTCUSDT"]["mark_price"] = entry_price - 3.0
            closes = record_closes(runtime)
            runtime._process_decision(
                SLOT_1615,
                slot_context={**SLOT_CONTEXT, "slot_ms": SLOT_1615},
                allow_entries=False)
            self.assertEqual(len(closes), 1)
            self.assertEqual(closes[0]["reason"], "STOP_LEVEL_REACHED")
            runtime._checkpoint()

            stamp = SLOT_1630 + 5_000
            recovered = Runtime(root=root, now_ms=lambda: stamp)
            later = histories_at(SLOT_1630)
            for symbol, history in later.items():
                recovered.market.seed(symbol, history)
                recovered.market.latest[symbol].update(latest_for(history))
            recovered._restore_checkpoint(recovered.checkpoint.load())
            recovered.mode = "DEMO"
            recovered.adapter = _Adapter()
            recovered.lease = runtime.lease
            recovered.operational_state = "RUNNING"
            # price recovers well above the stop: a stateless recompute would
            # now say HOLD and the dispatched exit would be abandoned
            recovered.market.latest["BTCUSDT"]["mark_price"] = (
                entry_price + 5.0)
            resumed_closes = record_closes(recovered)
            recovered._process_decision(
                SLOT_1630,
                slot_context={**SLOT_CONTEXT, "slot_ms": SLOT_1630},
                allow_entries=False)
            plan = recovered.latest_position_plans["BTCUSDT"]
            self.assertEqual(
                plan["action"], "EXIT_STOP",
                "the in-flight exit must survive the restart")
            self.assertEqual(plan["exit_reason"], "STOP_LEVEL_REACHED")
            self.assertIn("EXIT_ALREADY_REQUESTED", plan["blocks"])
            self.assertEqual(
                {row["reason"] for row in resumed_closes},
                {"STOP_LEVEL_REACHED"})

    def test_exit_actions_are_journalled_with_their_reason(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, slot = self._runtime_past_hard_cap(directory)
            record_closes(runtime)
            runtime._process_decision(
                slot, slot_context={**SLOT_CONTEXT, "slot_ms": slot},
                allow_entries=False)
            exits = [
                record["payload"] for record in runtime.journal.records()
                if record["kind"] == "POSITION_ACTION"
                and record["payload"].get("action") == "EXIT_HARD_CAP"]
            self.assertEqual(len(exits), 1)
            self.assertEqual(
                exits[0]["exit_reason"], "HARD_CAP_23H_FROM_FIRST_FILL")
            self.assertEqual(exits[0]["symbol"], "BTCUSDT")


class AbstentionHonestyTests(unittest.TestCase):
    """Diagnostics must not claim an edge was evaluated when it was not."""

    def test_off_hour_abstention_is_not_a_false_edge_claim(self):
        off_hour = histories_at(SLOT_1615)
        champion = FrozenChampion(symbol_order=tuple(sorted(off_hour)))
        decision = champion.evaluate(
            off_hour, {s: latest_for(h) for s, h in off_hour.items()},
            SLOT_1615, eligible_symbols=set(off_hour))
        self.assertTrue(decision.abstained)
        self.assertEqual(
            decision.abstention_reason, "OUTSIDE_ENTRY_WINDOW",
            "off-hour slots evaluate no entry candidate, so claiming "
            "'no positive net edge' would be a diagnostic falsehood")
        self.assertTrue(decision.ranking, "ranking stays fully observable")


if __name__ == "__main__":
    unittest.main()
