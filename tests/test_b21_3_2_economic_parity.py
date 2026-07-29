"""B21.3.2 — economic parity between replay and runtime.

B21.3.1 established lifecycle parity only and declared
``economic_parity_established=false``.  Parity of *arithmetic* is now
structural: the replay drives the runtime's own ``EconomicLedger`` and the
runtime's own ``PortfolioRiskAnalytics.size``, so fee, funding, slippage and
P&L cannot diverge by construction.  What these tests verify is that the
structural claim actually holds, that the exchange-side model (quantisation,
minimum notional, leverage brackets, partial fills) is enforced, and that the
resulting economics are computed the way the reported metrics claim.
"""
from __future__ import annotations

import contextlib
import math
import unittest

from b21_3bot.config import RUNTIME_CONTRACT as _CONTRACT
from b21_3bot.replay import (
    CostModel, EconomicReplay, ExchangeFilters, LifecycleReplay)
from b21_3bot.risk_analytics import PortfolioRiskAnalytics
from b21_3bot.telemetry import EconomicLedger, OpenTrade

SLOT = 20_500 * 86_400_000 + 64 * 900_000
M15 = 900_000
HOUR = 3_600_000


#: B21.3.3 desactivo el de-risk de la campana natural: su utilidad economica no
#: esta evaluada y cada reduccion paga una comision taker. Estas pruebas siguen
#: siendo valiosas y no se borran: verifican el MECANISMO -- aritmetica del
#: disparo, realizacion economica en el replay, no borrar un de-risk fijado por
#: otro -- con el interruptor puesto explicitamente. Asi, el dia que se evalue y
#: se reactive, el mecanismo ya esta probado; y la decision de tenerlo apagado
#: por defecto se prueba aparte, en test_b21_3_3_de_risk_decision.py.
@contextlib.contextmanager
def de_risk_enabled():
    from b21_3bot.config import RUNTIME_CONTRACT

    previous = RUNTIME_CONTRACT["de_risk_enabled"]
    RUNTIME_CONTRACT["de_risk_enabled"] = True
    try:
        yield
    finally:
        RUNTIME_CONTRACT["de_risk_enabled"] = previous


class _Plan:
    def __init__(self, symbol, side, *, level=3, leverage=4):
        self.symbol = symbol
        self.side = side
        self.leverage_level = level
        self.leverage = leverage
        self.action = f"OPEN_{side}"
        self.target_notional_fraction = 0.2
        self.risk_fraction = 0.01


def replay(**kwargs) -> EconomicReplay:
    return EconomicReplay(symbols=("BTCUSDT", "ETHUSDT"), **kwargs)


def _bar(*, close=100.0, quote_volume=50_000_000.0):
    from b21_3bot.market import Kline

    return Kline(
        symbol="BTCUSDT", interval="15m", open_time_ms=SLOT,
        close_time_ms=SLOT + M15 - 1, open=close, high=close * 1.01,
        low=close * 0.99, close=close, volume=quote_volume / close,
        quote_volume=quote_volume, taker_buy_base=1.0)


class SharedAccountingTests(unittest.TestCase):
    def test_replay_uses_the_runtime_ledger_type(self):
        engine = replay()
        self.assertIsInstance(engine.ledger, EconomicLedger)
        self.assertIsInstance(engine.analytics, PortfolioRiskAnalytics)

    def test_net_pnl_matches_the_runtime_ledger_arithmetic(self):
        """Same fills through the ledger must give the same net P&L."""
        engine = replay()
        opened = engine.open_economic(
            _Plan("BTCUSDT", "LONG"), price=100.0, volatility=0.004,
            quote_volume=50_000_000.0, slot_ms=SLOT)
        self.assertIsNotNone(opened)
        trade = opened["trade"]
        engine.close_economic(
            "BTCUSDT", price=104.0, slot_ms=SLOT + 4 * HOUR,
            exit_reason="EXIT_MAX_HORIZON")
        closed = engine.ledger.closed[-1]

        # independent recomputation through a fresh runtime ledger
        mirror = EconomicLedger()
        mirror_trade = OpenTrade(**{
            **trade.__dict__, "fees": trade.fees, "slippage": trade.slippage})
        mirror.open_trade(mirror_trade)
        exit_notional = trade.quantity * 104.0
        mirror_closed = mirror.close_trade(
            "BTCUSDT", exit_time_ms=SLOT + 4 * HOUR, exit_price=104.0,
            exit_regime="REPLAY", exit_reason="EXIT_MAX_HORIZON",
            fees=trade.fees + engine.costs.fee(exit_notional),
            funding=engine.costs.funding(exit_notional, 4 * HOUR),
            slippage=trade.slippage + engine.costs.slippage(exit_notional))
        self.assertAlmostEqual(
            closed.net_pnl, mirror_closed.net_pnl, places=12)
        self.assertAlmostEqual(
            closed.gross_pnl, mirror_closed.gross_pnl, places=12)
        self.assertAlmostEqual(closed.fees, mirror_closed.fees, places=12)
        self.assertAlmostEqual(
            closed.funding, mirror_closed.funding, places=12)
        self.assertAlmostEqual(
            closed.slippage, mirror_closed.slippage, places=12)

    def test_costs_reduce_net_below_gross(self):
        engine = replay()
        engine.open_economic(
            _Plan("BTCUSDT", "LONG"), price=100.0, volatility=0.004,
            quote_volume=50_000_000.0, slot_ms=SLOT)
        engine.close_economic(
            "BTCUSDT", price=101.0, slot_ms=SLOT + 2 * HOUR,
            exit_reason="EXIT_MAX_HORIZON")
        closed = engine.ledger.closed[-1]
        self.assertLess(closed.net_pnl, closed.gross_pnl)
        self.assertGreater(closed.fees, 0.0)
        self.assertGreater(closed.slippage, 0.0)
        self.assertGreater(closed.funding, 0.0)

    def test_short_side_pnl_has_the_correct_sign(self):
        engine = replay()
        engine.open_economic(
            _Plan("BTCUSDT", "SHORT"), price=100.0, volatility=0.004,
            quote_volume=50_000_000.0, slot_ms=SLOT)
        engine.close_economic(
            "BTCUSDT", price=96.0, slot_ms=SLOT + 2 * HOUR,
            exit_reason="EXIT_MAX_HORIZON")
        closed = engine.ledger.closed[-1]
        self.assertGreater(
            closed.gross_pnl, 0.0,
            "a SHORT that falls must be a gross profit")


class ExchangeConstraintTests(unittest.TestCase):
    def test_quantity_is_quantised_to_the_step(self):
        engine = replay(filters=ExchangeFilters(step_size=0.01))
        opened = engine.open_economic(
            _Plan("BTCUSDT", "LONG"), price=100.0, volatility=0.004,
            quote_volume=50_000_000.0, slot_ms=SLOT)
        quantity = opened["trade"].quantity
        self.assertAlmostEqual(
            quantity, round(quantity / 0.01) * 0.01, places=9)

    def test_below_minimum_notional_is_rejected_not_traded(self):
        engine = replay(
            filters=ExchangeFilters(minimum_notional=10_000_000.0))
        opened = engine.open_economic(
            _Plan("BTCUSDT", "LONG"), price=100.0, volatility=0.004,
            quote_volume=50_000_000.0, slot_ms=SLOT)
        self.assertIsNone(opened)
        self.assertEqual(engine.ledger.open, {})
        self.assertEqual(
            engine.rejected[-1]["reason"], "BELOW_MIN_NOTIONAL")

    def test_leverage_bracket_caps_the_applied_leverage(self):
        engine = replay(filters=ExchangeFilters(maximum_leverage=2))
        opened = engine.open_economic(
            _Plan("BTCUSDT", "LONG", level=5, leverage=6), price=100.0,
            volatility=0.004, quote_volume=50_000_000.0, slot_ms=SLOT)
        self.assertEqual(opened["trade"].leverage, 2)
        self.assertAlmostEqual(
            opened["trade"].initial_margin_usdt,
            opened["notional"] / 2, places=9)

    def test_partial_fill_reduces_the_position_and_is_flagged(self):
        engine = replay(partial_fill_fraction=0.4)
        opened = engine.open_economic(
            _Plan("BTCUSDT", "LONG"), price=100.0, volatility=0.004,
            quote_volume=50_000_000.0, slot_ms=SLOT)
        self.assertTrue(opened["partial"])
        self.assertLess(
            opened["trade"].quantity, opened["sizing"]["quantity"])

    def test_liquidity_cap_limits_the_notional(self):
        big = replay()
        small = replay()
        rich = big.open_economic(
            _Plan("BTCUSDT", "LONG"), price=100.0, volatility=0.004,
            quote_volume=500_000_000.0, slot_ms=SLOT)
        thin = small.open_economic(
            _Plan("BTCUSDT", "LONG"), price=100.0, volatility=0.004,
            quote_volume=100_000.0, slot_ms=SLOT)
        self.assertIsNotNone(rich)
        if thin is not None:
            self.assertLess(thin["notional"], rich["notional"])
        else:
            self.assertTrue(small.rejected)

    def test_level_zero_never_opens(self):
        engine = replay()
        self.assertIsNone(
            engine.open_economic(
                _Plan("BTCUSDT", "LONG", level=0, leverage=1), price=100.0,
                volatility=0.004, quote_volume=50_000_000.0, slot_ms=SLOT))


class ReportedMetricsTests(unittest.TestCase):
    def _two_trades(self, engine, first_exit, second_exit):
        engine.open_economic(
            _Plan("BTCUSDT", "LONG"), price=100.0, volatility=0.004,
            quote_volume=50_000_000.0, slot_ms=SLOT)
        engine.close_economic(
            "BTCUSDT", price=first_exit, slot_ms=SLOT + 2 * HOUR,
            exit_reason="EXIT_MAX_HORIZON")
        engine.open_economic(
            _Plan("ETHUSDT", "LONG"), price=50.0, volatility=0.004,
            quote_volume=50_000_000.0, slot_ms=SLOT + 3 * HOUR)
        engine.close_economic(
            "ETHUSDT", price=second_exit, slot_ms=SLOT + 5 * HOUR,
            exit_reason="EXIT_MAX_HORIZON")

    def test_expectancy_profit_factor_and_drawdown_are_consistent(self):
        engine = replay()
        self._two_trades(engine, 106.0, 48.0)
        report = engine.economic_report()
        closed = engine.ledger.closed
        net = sum(row.net_pnl for row in closed)
        self.assertEqual(report["round_trips"], 2)
        self.assertAlmostEqual(report["net_pnl"], net, places=12)
        self.assertAlmostEqual(report["expectancy"], net / 2, places=12)
        wins = sum(row.net_pnl for row in closed if row.net_pnl > 0)
        losses = -sum(row.net_pnl for row in closed if row.net_pnl < 0)
        self.assertAlmostEqual(
            report["profit_factor"], wins / losses, places=12)
        self.assertGreaterEqual(report["max_drawdown_fraction"], 0.0)
        self.assertEqual(report["long_round_trips"], 2)
        self.assertEqual(report["short_round_trips"], 0)

    def test_all_losses_give_profit_factor_zero_and_negative_net(self):
        engine = replay()
        self._two_trades(engine, 97.0, 48.0)
        report = engine.economic_report()
        self.assertLess(report["net_pnl"], 0.0)
        self.assertEqual(report["profit_factor"], 0.0)
        self.assertGreater(report["max_drawdown_fraction"], 0.0)

    def test_stressed_costs_worsen_the_result(self):
        base = replay()
        stressed = replay(costs=CostModel().stressed(1.5))
        for engine in (base, stressed):
            self._two_trades(engine, 101.0, 50.5)
        self.assertLess(
            stressed.economic_report()["net_pnl"],
            base.economic_report()["net_pnl"],
            "costs x1.5 must reduce net P&L, never improve it")

    def test_parity_claim_is_asserted_with_its_basis(self):
        report = replay().economic_report()
        self.assertTrue(report["economic_parity_established"])
        self.assertIn("EconomicLedger", report["economic_parity_basis"])

    def test_lifecycle_replay_still_declares_no_economic_parity(self):
        """The lifecycle-only replay must not overclaim."""
        lifecycle = LifecycleReplay(symbols=("BTCUSDT", "ETHUSDT"))
        self.assertFalse(
            lifecycle.report()["economic_parity_established"])


class ProtectiveStopTests(unittest.TestCase):
    """A stop fires intrabar, before any decision is taken at the close.

    Checking stops only at the slots where the resolver happens to choose an
    exit would silently hold a position through its own stop and settle it
    later at a friendlier price, inflating every reported number.  Found by
    inspection of the replay before its results were used for anything.
    """

    def _opened(self, *, side="LONG", stop_offset=0.97):
        engine = replay()
        opened = engine.open_economic(
            _Plan("BTCUSDT", side), price=100.0, volatility=0.01,
            quote_volume=50_000_000.0, slot_ms=SLOT)
        self.assertIsNotNone(opened)
        record = engine.book.records.get("BTCUSDT")
        if record is None:
            from b21_3bot.intent import PositionRecord

            trade = opened["trade"]
            engine.book.open(PositionRecord(
                trade_id=trade.trade_id, symbol="BTCUSDT", side=side,
                entry_intent_slot=SLOT, first_fill_ms=SLOT, last_fill_ms=SLOT,
                average_entry_price=100.0,
                original_quantity=trade.quantity,
                current_quantity=trade.quantity,
                isolated_margin=opened["sizing"]["isolated_margin"],
                leverage=int(opened["sizing"]["leverage"]),
                leverage_level=int(opened["sizing"]["leverage_level"]),
                initial_risk_fraction=0.01, current_risk_fraction=0.01,
                current_stop=100.0 * stop_offset,
                entry_regime="REPLAY", lifecycle_state="HELD",
                last_action="OPEN_LONG"))
        return engine

    def test_a_long_stop_fires_when_the_bar_trades_through_it(self):
        engine = self._opened()
        stop = engine.book.records["BTCUSDT"].current_stop
        fired = engine.settle_stops(
            slot_ms=SLOT + M15,
            latest={"BTCUSDT": {"low_price": stop - 0.5,
                                "high_price": 101.0,
                                "mark_price": 100.5}})
        self.assertEqual(len(fired), 1)
        self.assertNotIn(
            "BTCUSDT", engine.ledger.open,
            "a breached stop must close the position, not be ignored")
        closed = engine.ledger.closed[-1]
        self.assertEqual(closed.exit_reason, "EXIT_STOP_HIT")
        self.assertAlmostEqual(closed.exit_price, stop, places=9)

    def test_the_fill_is_at_the_stop_not_at_the_friendlier_mark(self):
        engine = self._opened()
        stop = engine.book.records["BTCUSDT"].current_stop
        engine.settle_stops(
            slot_ms=SLOT + M15,
            latest={"BTCUSDT": {"low_price": stop - 5.0,
                                "high_price": 102.0,
                                "mark_price": 101.5}})
        closed = engine.ledger.closed[-1]
        self.assertAlmostEqual(closed.exit_price, stop, places=9)
        self.assertLess(
            closed.net_pnl, 0.0,
            "a long stopped out below entry cannot book a profit")

    def test_a_short_stop_fires_on_the_high_not_the_low(self):
        engine = self._opened(side="SHORT", stop_offset=1.03)
        stop = engine.book.records["BTCUSDT"].current_stop
        untouched = engine.settle_stops(
            slot_ms=SLOT + M15,
            latest={"BTCUSDT": {"low_price": 90.0, "high_price": stop - 0.5,
                                "mark_price": 95.0}})
        self.assertEqual(untouched, [], "a short is not stopped by a low")
        fired = engine.settle_stops(
            slot_ms=SLOT + 2 * M15,
            latest={"BTCUSDT": {"low_price": 99.0, "high_price": stop + 0.5,
                                "mark_price": 101.0}})
        self.assertEqual(len(fired), 1)
        self.assertEqual(
            engine.ledger.closed[-1].exit_reason, "EXIT_STOP_HIT")

    def test_an_untouched_stop_leaves_the_position_open(self):
        engine = self._opened()
        stop = engine.book.records["BTCUSDT"].current_stop
        fired = engine.settle_stops(
            slot_ms=SLOT + M15,
            latest={"BTCUSDT": {"low_price": stop + 0.5,
                                "high_price": 101.0,
                                "mark_price": 100.5}})
        self.assertEqual(fired, [])
        self.assertIn("BTCUSDT", engine.ledger.open)

    def test_a_missing_bar_range_never_invents_a_stop_fill(self):
        engine = self._opened()
        fired = engine.settle_stops(
            slot_ms=SLOT + M15, latest={"BTCUSDT": {"mark_price": 100.0}})
        self.assertEqual(
            fired, [],
            "without a bar range the replay must not guess a stop fill")

    def test_stops_fired_is_reported(self):
        engine = self._opened()
        stop = engine.book.records["BTCUSDT"].current_stop
        engine.settle_stops(
            slot_ms=SLOT + M15,
            latest={"BTCUSDT": {"low_price": stop - 1.0, "high_price": 100.0,
                                "mark_price": 99.0}})
        engine.stops_fired += 1
        self.assertEqual(engine.economic_report()["stops_fired"], 1)


class EquityTrackingTests(unittest.TestCase):
    """A close must move the equity, or the loss state can never fire.

    Found by reading a completed 30-day replay: 31 round trips had gone through
    and ``final_equity`` was still exactly the starting balance.  The live
    runtime learns its equity from the exchange via ``reconcile_equity``; a
    replay has no exchange, so nothing was crediting the result. The
    consequence was not cosmetic: the loss state never registered a drawdown,
    so the de-risk overlay the live runtime DOES apply stayed inert and the
    replay silently reported the economics of a bot that never trims.
    """

    def _closed(self, *, exit_price):
        engine = replay()
        opened = engine.open_economic(
            _Plan("BTCUSDT", "LONG"), price=100.0, volatility=0.01,
            quote_volume=50_000_000.0, slot_ms=SLOT)
        self.assertIsNotNone(opened)
        before = float(engine.ledger.current_equity)
        result = engine.close_economic(
            "BTCUSDT", price=exit_price, slot_ms=SLOT + 2 * HOUR,
            exit_reason="EXIT_MAX_HORIZON")
        return engine, before, result["closed"]

    def test_a_winning_close_raises_equity_by_its_net(self):
        engine, before, closed = self._closed(exit_price=110.0)
        self.assertGreater(closed.net_pnl, 0.0)
        self.assertAlmostEqual(
            float(engine.ledger.current_equity), before + closed.net_pnl,
            places=9)

    def test_a_losing_close_lowers_equity_and_registers_drawdown(self):
        engine, before, closed = self._closed(exit_price=90.0)
        self.assertLess(closed.net_pnl, 0.0)
        self.assertAlmostEqual(
            float(engine.ledger.current_equity), before + closed.net_pnl,
            places=9)
        self.assertGreater(
            engine.loss_state()["drawdown"], 0.0,
            "a realised loss must be visible to the loss state")

    def test_the_peak_only_ratchets_upward(self):
        engine, _, _ = self._closed(exit_price=110.0)
        peak = float(engine.ledger.peak_equity)
        engine.open_economic(
            _Plan("ETHUSDT", "LONG"), price=100.0, volatility=0.01,
            quote_volume=50_000_000.0, slot_ms=SLOT + 3 * HOUR)
        engine.close_economic(
            "ETHUSDT", price=95.0, slot_ms=SLOT + 5 * HOUR,
            exit_reason="EXIT_MAX_HORIZON")
        self.assertAlmostEqual(
            float(engine.ledger.peak_equity), peak, places=9,
            msg="a loss must not lower the peak, or drawdown reads as zero")
        self.assertGreater(engine.loss_state()["drawdown"], 0.0)

    def test_a_large_realised_loss_activates_the_de_risk_overlay(self):
        """The end-to-end consequence: equity moves, so de-risk can engage."""
        with de_risk_enabled():
            engine = replay(equity=5_000.0)
            engine.ledger.initial_equity = 5_000.0
            engine.ledger.current_equity = 5_000.0
            engine.ledger.peak_equity = 5_000.0
            engine.ledger.open["BTCUSDT"] = OpenTrade(
                trade_id="t", signal_event_id="s", decision_id="d",
                symbol="BTCUSDT", side="LONG", engine="e", entry_regime="r",
                entry_time_ms=SLOT, entry_price=100.0, quantity=1.0,
                initial_risk_usdt=3.0, leverage_level=3, leverage=4,
                risk_fraction=0.01, maximum_notional_fraction=0.2,
                initial_margin_usdt=25.0)
            self.assertEqual(engine.de_risk_now(), set())
            threshold = engine.drawdown_kill * float(
                _CONTRACT["de_risk_threshold_fraction_of_kill"])
            engine.ledger.current_equity = 5_000.0 * (1 - threshold)
            self.assertIn(
                "BTCUSDT", engine.de_risk_now(),
                "once the equity actually moves, the overlay must engage")


class LossStateParityTests(unittest.TestCase):
    """The replay must de-risk on the same trigger the runtime uses.

    Wiring loss-state de-risk into the runtime made the runtime trim exposure
    during a losing state.  A replay that ignored that would report the
    economics of a bot that never trims — which is not the bot that runs.
    """

    def test_no_loss_means_no_de_risk(self):
        engine = replay()
        self.assertEqual(engine.de_risk_now(), set())

    def test_a_drawdown_past_the_trigger_de_risks(self):
        with de_risk_enabled():
            engine = replay(equity=5_000.0)
            engine.ledger.peak_equity = 5_000.0
            engine.ledger.current_equity = 5_000.0 * (
                1 - engine.drawdown_kill
                * float(_CONTRACT["de_risk_threshold_fraction_of_kill"]))
            engine.ledger.open["BTCUSDT"] = OpenTrade(
                trade_id="t", signal_event_id="s", decision_id="d",
                symbol="BTCUSDT", side="LONG", engine="e", entry_regime="r",
                entry_time_ms=SLOT, entry_price=100.0, quantity=1.0,
                initial_risk_usdt=1.0, leverage_level=3, leverage=4,
                risk_fraction=0.01, maximum_notional_fraction=0.2,
                initial_margin_usdt=25.0)
            self.assertIn("BTCUSDT", engine.de_risk_now())

    def test_the_trigger_matches_the_runtime_contract(self):
        engine = replay()
        report = engine.economic_report()
        self.assertEqual(
            report["de_risk_threshold_fraction_of_kill"],
            float(_CONTRACT["de_risk_threshold_fraction_of_kill"]),
            "replay and runtime must read the same declared trigger")

    def test_de_risk_is_reported_so_it_cannot_be_silent(self):
        engine = replay()
        self.assertEqual(engine.economic_report()["de_risk_slots"], 0)


class PartialResizeRealisationTests(unittest.TestCase):
    """A consumed RESIZE_DOWN plan must move money, not just a field.

    PositionBook.apply_plan records the action but never reduces the quantity —
    the runtime's reduction happens when it sends the reduceOnly order. A replay
    that consumed the plan without realising it would keep the full size to the
    exit, so the reduction would cost nothing and protect nothing.
    """

    class _Intent:
        def __init__(self, plans):
            self.plans = plans

    class _Plan:
        def __init__(self, symbol, target):
            self.symbol = symbol
            self.action = "RESIZE_DOWN"
            self.target_quantity = target

    def _engine_with_position(self, *, quantity=1.0, entry=100.0):
        engine = EconomicReplay(
            symbols=("BTCUSDT",), filters=ExchangeFilters(
                step_size=0.001, minimum_quantity=0.001,
                minimum_notional=5.0))
        trade = OpenTrade(
            trade_id="t1", signal_event_id="s", decision_id="d",
            symbol="BTCUSDT", side="LONG", engine="e", entry_regime="r",
            entry_time_ms=SLOT, entry_price=entry, quantity=quantity,
            initial_risk_usdt=quantity * entry * 0.03,
            leverage_level=3, leverage=4, risk_fraction=0.01,
            maximum_notional_fraction=0.2,
            initial_margin_usdt=quantity * entry / 4,
            fees=engine.costs.fee(quantity * entry))
        engine.ledger.open_trade(trade)
        from b21_3bot.intent import PositionRecord

        engine.book.open(PositionRecord(
            trade_id="t1", symbol="BTCUSDT", side="LONG",
            entry_intent_slot=SLOT, first_fill_ms=SLOT, last_fill_ms=SLOT,
            average_entry_price=entry, original_quantity=quantity,
            current_quantity=quantity, isolated_margin=quantity * entry / 4,
            leverage=4, leverage_level=3, initial_risk_fraction=0.01,
            current_risk_fraction=0.01, current_stop=entry * 0.97,
            entry_regime="REPLAY", lifecycle_state="HELD",
            last_action="OPEN_LONG"))
        return engine

    def _resize(self, engine, *, price, target=0.5):
        return engine.settle_resizes(
            self._Intent({"BTCUSDT": self._Plan("BTCUSDT", target)}),
            slot_ms=SLOT + M15,
            latest={"BTCUSDT": {"mark_price": price}})

    def test_the_position_actually_shrinks(self):
        engine = self._engine_with_position()
        realised = self._resize(engine, price=101.0)
        self.assertEqual(len(realised), 1)
        self.assertAlmostEqual(
            engine.ledger.open["BTCUSDT"].quantity, 0.5, places=6)
        self.assertAlmostEqual(
            engine.book.records["BTCUSDT"].current_quantity, 0.5, places=6)
        self.assertEqual(engine.book.records["BTCUSDT"].resize_count, 1)

    def test_a_profitable_reduction_credits_equity_after_costs(self):
        engine = self._engine_with_position()
        before = float(engine.ledger.current_equity)
        realised = self._resize(engine, price=110.0)
        self.assertGreater(realised[0]["net"], 0.0)
        self.assertLess(
            realised[0]["net"], 0.5 * (110.0 - 100.0),
            "the realised amount must be net of costs, not gross")
        self.assertAlmostEqual(
            float(engine.ledger.current_equity),
            before + realised[0]["net"], places=9)

    def test_a_losing_reduction_debits_equity(self):
        engine = self._engine_with_position()
        before = float(engine.ledger.current_equity)
        realised = self._resize(engine, price=99.0)
        self.assertLess(realised[0]["net"], 0.0)
        self.assertLess(float(engine.ledger.current_equity), before)

    def test_the_realised_amount_is_reported_and_included_in_net(self):
        engine = self._engine_with_position()
        realised = self._resize(engine, price=110.0)
        report = engine.economic_report()
        self.assertEqual(report["partial_reductions"], 1)
        self.assertAlmostEqual(
            report["net_pnl_from_partial_de_risks"], realised[0]["net"],
            places=9)
        self.assertAlmostEqual(
            report["net_pnl"],
            report["net_pnl_from_round_trips"]
            + report["net_pnl_from_partial_de_risks"], places=9)

    def test_a_dust_remainder_is_refused_like_the_runtime_refuses_it(self):
        engine = self._engine_with_position(quantity=0.002, entry=100.0)
        realised = self._resize(engine, price=100.0, target=0.001)
        self.assertEqual(
            realised, [],
            "a remainder below the exchange minimum is not a resize")
        self.assertAlmostEqual(
            engine.ledger.open["BTCUSDT"].quantity, 0.002, places=6)
        self.assertTrue(
            any("RESIZE_REFUSED" in row["reason"]
                for row in engine.rejected))

    def test_the_realisation_records_when_it_happened(self):
        """A partial that loses its timestamp loses its audit trail."""
        engine = self._engine_with_position()
        realised = self._resize(engine, price=101.0)
        self.assertEqual(realised[0]["slot_ms"], SLOT + M15)
        self.assertEqual(
            engine.book.records["BTCUSDT"].last_action_slot, SLOT + M15)

    def test_remaining_risk_scales_down_with_the_position(self):
        engine = self._engine_with_position()
        risk_before = float(engine.ledger.open["BTCUSDT"].initial_risk_usdt)
        self._resize(engine, price=101.0)
        self.assertAlmostEqual(
            float(engine.ledger.open["BTCUSDT"].initial_risk_usdt),
            risk_before * 0.5, places=9)


class StepDrivesSettlementTests(unittest.TestCase):
    """The call sites in ``step``, not only the helpers they call.

    Added after mutation testing: deleting the settle_stops and settle_resizes
    calls from step left the suite green, because every test invoked those
    helpers directly — the same blind spot as the protection-repair call site.
    """

    def _seeded(self, *, quantity=1.0, entry=100.0, stop=97.0, side="LONG"):
        from b21_3bot.intent import PositionRecord

        engine = EconomicReplay(
            symbols=("BTCUSDT", "ETHUSDT"),
            filters=ExchangeFilters(
                step_size=0.001, minimum_quantity=0.001,
                minimum_notional=5.0))
        trade = OpenTrade(
            trade_id="t1", signal_event_id="s", decision_id="d",
            symbol="BTCUSDT", side=side, engine="e", entry_regime="r",
            entry_time_ms=SLOT, entry_price=entry, quantity=quantity,
            initial_risk_usdt=quantity * entry * 0.03,
            leverage_level=3, leverage=4, risk_fraction=0.01,
            maximum_notional_fraction=0.2,
            initial_margin_usdt=quantity * entry / 4,
            fees=engine.costs.fee(quantity * entry))
        engine.ledger.open_trade(trade)
        engine.book.open(PositionRecord(
            trade_id="t1", symbol="BTCUSDT", side=side,
            entry_intent_slot=SLOT, first_fill_ms=SLOT, last_fill_ms=SLOT,
            average_entry_price=entry, original_quantity=quantity,
            current_quantity=quantity, isolated_margin=quantity * entry / 4,
            leverage=4, leverage_level=3, initial_risk_fraction=0.01,
            current_risk_fraction=0.01, current_stop=stop,
            entry_regime="REPLAY", lifecycle_state="HELD",
            last_action="OPEN_LONG"))
        return engine

    def _bar(self, *, low, high, mark):
        return {
            "BTCUSDT": {"low_price": low, "high_price": high,
                        "mark_price": mark, "bid_price": mark * 0.9999,
                        "ask_price": mark * 1.0001,
                        "bid_quantity": 100.0, "ask_quantity": 100.0,
                        "funding_rate": 0.0},
        }

    def test_step_fires_a_breached_stop_without_being_asked(self):
        engine = self._seeded()
        result = engine.step(
            slot_ms=SLOT + M15, histories={}, latest=self._bar(
                low=96.0, high=101.0, mark=100.0),
            eligible_symbols=set(), equity=engine.equity)
        self.assertEqual(
            [row["symbol"] for row in result["stops_fired"]], ["BTCUSDT"])
        self.assertNotIn("BTCUSDT", engine.ledger.open)
        self.assertEqual(
            engine.ledger.closed[-1].exit_reason, "EXIT_STOP_HIT")
        self.assertAlmostEqual(
            engine.ledger.closed[-1].exit_price, 97.0, places=9)
        self.assertEqual(engine.stops_fired, 1)

    def test_step_leaves_an_untouched_stop_alone(self):
        engine = self._seeded()
        result = engine.step(
            slot_ms=SLOT + M15, histories={}, latest=self._bar(
                low=98.0, high=101.0, mark=100.0),
            eligible_symbols=set(), equity=engine.equity)
        self.assertEqual(result["stops_fired"], [])
        self.assertIn("BTCUSDT", engine.ledger.open)

    def test_step_realises_a_resize_the_resolver_asked_for(self):
        with de_risk_enabled():
            engine = self._seeded(quantity=1.0)
            # The resolver only asks once the loss state warrants it, so drive the
            # loss state rather than hand-crafting a plan.
            engine.ledger.peak_equity = 5_000.0
            engine.ledger.current_equity = 5_000.0 * (
                1 - engine.drawdown_kill
                * float(_CONTRACT["de_risk_threshold_fraction_of_kill"]))
            engine.book.records["BTCUSDT"].minimum_hold_until = SLOT
            result = engine.step(
                slot_ms=SLOT + 5 * HOUR, histories={}, latest=self._bar(
                    low=99.5, high=101.0, mark=100.0),
                eligible_symbols=set(), equity=engine.equity)
            self.assertIn("BTCUSDT", result["de_risk_symbols"])
            plan = result["intent"].plan_for("BTCUSDT")
            if plan is not None and plan.action == "RESIZE_DOWN":
                self.assertEqual(
                    [row["symbol"] for row in result["resizes"]], ["BTCUSDT"],
                    "a RESIZE_DOWN the resolver asked for must move money")
                self.assertLess(
                    engine.ledger.open["BTCUSDT"].quantity, 1.0)
                self.assertEqual(engine.partial_reductions, 1)
            else:  # pragma: no cover - guards the premise, never skips silently
                self.fail(
                    "the loss state must make the resolver ask for RESIZE_DOWN; "
                    f"it asked for {plan.action if plan else None}")


class VolatilityParityTests(unittest.TestCase):
    def test_replay_volatility_is_the_runtime_estimator(self):
        """Not a lookalike formula: the runtime's own one, or sizing diverges."""
        import numpy as np

        from b21_3bot.market import Kline
        from b21_3bot.risk_analytics import _returns

        bars = [
            Kline(symbol="BTCUSDT", interval="15m",
                  open_time_ms=SLOT + index * M15,
                  close_time_ms=SLOT + index * M15 + M15 - 1,
                  open=100.0 + index * 0.1, high=101.0 + index * 0.1,
                  low=99.0 + index * 0.1,
                  close=100.0 + index * 0.1 + (0.3 if index % 3 else -0.2),
                  volume=10.0, quote_volume=1_000.0, taker_buy_base=5.0)
            for index in range(200)]
        expected = float(np.std(_returns(bars)[-96:]))
        self.assertAlmostEqual(
            EconomicReplay._volatility_from(bars), expected, places=12)

    def test_insufficient_history_falls_back_without_raising(self):
        self.assertGreater(EconomicReplay._volatility_from([]), 0.0)


class SizingBasisTests(unittest.TestCase):
    def test_the_equity_passed_to_step_is_the_sizing_basis(self):
        """An ignored parameter is how a wrong position size gets shipped."""
        engine = replay(equity=5_000.0)
        engine._histories = {"BTCUSDT": [_bar(quote_volume=80_000_000.0)]}
        engine._open_from_plan(
            _Plan("BTCUSDT", "LONG"), latest={
                "BTCUSDT": {"ask_price": 100.0, "mark_price": 100.0}},
            slot_ms=SLOT, equity=20_000.0)
        self.assertAlmostEqual(
            engine.equity, 20_000.0, places=6,
            msg="the caller's equity must drive sizing, not be discarded")
        self.assertIn("BTCUSDT", engine.ledger.open)
        big = engine.ledger.open["BTCUSDT"].quantity

        smaller = replay(equity=5_000.0)
        smaller._histories = {"BTCUSDT": [_bar(quote_volume=80_000_000.0)]}
        smaller._open_from_plan(
            _Plan("BTCUSDT", "LONG"), latest={
                "BTCUSDT": {"ask_price": 100.0, "mark_price": 100.0}},
            slot_ms=SLOT, equity=5_000.0)
        self.assertLess(
            smaller.ledger.open["BTCUSDT"].quantity, big,
            "four times the equity must not size the same position")

    def test_a_zero_equity_does_not_wipe_the_basis(self):
        engine = replay(equity=5_000.0)
        engine._histories = {"BTCUSDT": [_bar(quote_volume=80_000_000.0)]}
        engine._open_from_plan(
            _Plan("BTCUSDT", "LONG"), latest={
                "BTCUSDT": {"ask_price": 100.0, "mark_price": 100.0}},
            slot_ms=SLOT, equity=0.0)
        self.assertAlmostEqual(engine.equity, 5_000.0, places=6)


class DeterminismTests(unittest.TestCase):
    def test_identical_inputs_give_identical_economics(self):
        def run():
            engine = replay()
            engine.open_economic(
                _Plan("BTCUSDT", "LONG"), price=100.0, volatility=0.004,
                quote_volume=50_000_000.0, slot_ms=SLOT)
            engine.close_economic(
                "BTCUSDT", price=103.0, slot_ms=SLOT + 3 * HOUR,
                exit_reason="EXIT_MAX_HORIZON")
            report = engine.economic_report()
            return (report["net_pnl"], report["expectancy"],
                    report["profit_factor"])

        self.assertEqual(run(), run())

    def test_no_nan_or_inf_in_reported_economics(self):
        engine = replay()
        engine.open_economic(
            _Plan("BTCUSDT", "LONG"), price=100.0, volatility=0.004,
            quote_volume=50_000_000.0, slot_ms=SLOT)
        engine.close_economic(
            "BTCUSDT", price=100.0, slot_ms=SLOT + HOUR,
            exit_reason="EXIT_MAX_HORIZON")
        report = engine.economic_report()
        for key in ("net_pnl", "expectancy", "max_drawdown_fraction",
                    "calmar", "win_rate"):
            self.assertTrue(
                math.isfinite(float(report[key])), f"{key} is not finite")


if __name__ == "__main__":
    unittest.main()
