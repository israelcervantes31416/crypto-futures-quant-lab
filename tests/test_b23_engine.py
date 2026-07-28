import unittest
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from b23lab.backtest import estimated_roundtrip_bps, run_backtest


@dataclass
class TinyPanel:
    symbols: tuple
    opens: np.ndarray
    fields: dict

    def field(self, name):
        return self.fields[name]

    def universe_mask(self):
        return np.ones(
            (self.opens.size, len(self.symbols)), dtype=bool)


class ScriptedPolicy:
    def prepare(self, view, first_bar, last_bar):
        return None

    def entries(self, bar, eligible):
        if bar == 1:
            return [(0, 1, 100.0, 48, "SCRIPTED")]
        return []

    def exit_reason(self, bar, position):
        return "SCRIPTED_EXIT" if bar == 3 else None


def tiny_panel(*, stop=False):
    bars = 8
    opens = np.arange(bars, dtype=np.int64) * 900_000
    opening = np.asarray(
        [100.0, 101.0, 102.0, 103.0, 104.0, 105.0, 106.0, 107.0]
    )[:, None]
    close = opening + 0.5
    high = close + 0.5
    low = opening - 0.5
    if stop:
        low[2, 0] = 95.0
    fields = {
        "open": opening,
        "high": high,
        "low": low,
        "close": close,
        "quote": np.full((bars, 1), 1_000_000.0),
        "funding_applied": np.zeros((bars, 1)),
        "count": np.full((bars, 1), 10_000.0),
    }
    features = {"realised_vol_24h": np.full((bars, 1), 0.001)}
    return TinyPanel(("BTCUSDT",), opens, fields), features


class B23NextBarEngineTests(unittest.TestCase):
    def test_entry_and_discretionary_exit_fill_next_open(self):
        panel, features = tiny_panel()
        result = run_backtest(
            panel, features, ScriptedPolicy(),
            first_bar=0, last_bar=7)
        self.assertEqual(len(result.trades), 1)
        trade = result.trades[0]
        self.assertEqual(trade.signal_index, 1)
        self.assertEqual(trade.entry_index, 2)
        self.assertEqual(trade.entry_price, 102.0)
        self.assertEqual(trade.exit_signal_index, 3)
        self.assertEqual(trade.exit_index, 4)
        self.assertEqual(trade.exit_price, 104.0)

    def test_stop_can_act_in_entry_bar_without_same_close_fill(self):
        panel, features = tiny_panel(stop=True)
        result = run_backtest(
            panel, features, ScriptedPolicy(),
            first_bar=0, last_bar=7)
        self.assertEqual(len(result.trades), 1)
        trade = result.trades[0]
        self.assertEqual(trade.entry_index, 2)
        self.assertEqual(trade.exit_index, 2)
        self.assertEqual(trade.exit_reason, "STOP")
        self.assertLess(trade.exit_price, trade.entry_price)

    def test_trade_ledger_reconciles_exactly(self):
        panel, features = tiny_panel()
        trade = run_backtest(
            panel, features, ScriptedPolicy(),
            first_bar=0, last_bar=7).trades[0]
        recomputed = (
            trade.gross_usdt - trade.fees_usdt
            - trade.slippage_usdt - trade.funding_usdt)
        self.assertAlmostEqual(recomputed, trade.net_usdt, places=12)

    def test_dynamic_cost_includes_fee_spread_and_impact(self):
        cost = estimated_roundtrip_bps(
            4.0, participation=0.001)
        self.assertGreater(cost, 10.0 + 2.0 * 2.0)
        self.assertGreater(
            estimated_roundtrip_bps(4.0, stress=2.0), cost)

    def test_engine_package_does_not_import_execution_adapter(self):
        import b23lab.backtest as module

        source = Path(module.__file__).read_text(encoding="utf-8").lower()
        for token in (
            "b21_3bot.execution",
            "b21_3bot.lifecycle",
            "create_order(",
            "place_order(",
        ):
            self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
