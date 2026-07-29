from dataclasses import replace
import unittest

import numpy as np

from b24alpha.audit import audit_replay
from b24alpha.costs import BASE_EXECUTABLE, OPTIMISTIC_EXECUTABLE
from b24alpha.decision import entry_is_admissible, hold_should_exit
from b24alpha.forecast import Fold, ForecastBundle
from b24alpha.metrics import compute_metrics
from b24alpha.panel import FIELDS, M15_MS, Panel
from b24alpha.replay import ReplayConfig, run_replay


def synthetic_panel(bars=300):
    symbols = ("BTCUSDT", "ETHUSDT")
    opens = np.arange(bars, dtype=np.int64) * M15_MS
    base = 100.0 + np.arange(bars, dtype=float) * 0.02
    close = np.column_stack([base, base * 1.01])
    arrays = {field: np.full((bars, 2), np.nan) for field in FIELDS}
    arrays["open"] = close.copy()
    arrays["high"] = close * 1.002
    arrays["low"] = close * 0.998
    arrays["close"] = close
    arrays["volume"][:] = 10_000.0
    arrays["quote_volume"][:] = 10_000_000.0
    arrays["trade_count"][:] = 5_000.0
    arrays["taker_buy_base"][:] = 5_000.0
    arrays["taker_buy_quote"][:] = 5_000_000.0
    arrays["mark_close"] = close.copy()
    arrays["index_close"] = close.copy()
    arrays["premium_close"][:] = 0.0
    arrays["funding_applied"][:] = 0.0
    month = str(int(opens[0]))
    return Panel(
        dataset_id="synthetic",
        manifest_sha256="a" * 64,
        symbols=symbols,
        opens=opens,
        arrays=arrays,
        universe_monthly={int(month): symbols},
        split="TRAIN",
    )


def synthetic_bundle(panel, expected_value=0.05):
    expected = np.full((panel.bars, len(panel.symbols)), np.nan, np.float32)
    uncertainty = np.full_like(expected, np.nan)
    horizon = np.zeros(expected.shape, np.int16)
    expected[51, 0] = expected_value
    uncertainty[51, 0] = 0.001
    horizon[51, 0] = 16
    return ForecastBundle(
        expected_return=expected,
        uncertainty=uncertainty,
        horizon_bars=horizon,
        folds=(Fold(0, 0, 40, 50, 200, 4),),
        diagnostics={"synthetic": True},
    )


class B24DecisionTests(unittest.TestCase):
    def test_negative_lower_bound_never_enters(self):
        self.assertFalse(entry_is_admissible(
            expected_return=0.001,
            uncertainty=0.002,
            cost=BASE_EXECUTABLE,
            spread_bps=1.0,
            participation=0.001,
            safety_margin_bps=4.0,
        ))

    def test_hold_compares_net_hold_to_exit(self):
        self.assertTrue(hold_should_exit(
            side=1,
            expected_return=-0.01,
            uncertainty=0.001,
            exit_cost_fraction=0.0007,
            safety_margin_bps=4.0,
        ))
        self.assertFalse(hold_should_exit(
            side=1,
            expected_return=0.03,
            uncertainty=0.001,
            exit_cost_fraction=0.0007,
            safety_margin_bps=4.0,
        ))


class B24ReplayTests(unittest.TestCase):
    def test_entry_executes_after_signal_and_hard_cap_closes(self):
        panel = synthetic_panel()
        config = replace(
            ReplayConfig(),
            hard_cap_bars=4,
            minimum_hold_bars=1,
        )
        result = run_replay(
            panel,
            synthetic_bundle(panel),
            candidate_id="SYNTHETIC",
            cost=BASE_EXECUTABLE,
            config=config,
        )
        self.assertEqual(len(result.trades), 1)
        trade = result.trades[0]
        self.assertEqual(trade.entry_index, trade.signal_index + 1)
        self.assertLessEqual(trade.duration_bars, config.hard_cap_bars)
        self.assertEqual(trade.exit_reason, "HARD_CAP")
        self.assertLessEqual(result.accounting_error_max, 1e-12)
        audit = audit_replay(
            result, panel, cost=BASE_EXECUTABLE, config=config
        )
        self.assertTrue(audit["valid"], audit)

    def test_lcb_below_cost_produces_no_trade(self):
        panel = synthetic_panel()
        result = run_replay(
            panel,
            synthetic_bundle(panel, expected_value=0.001),
            candidate_id="SYNTHETIC",
        )
        self.assertEqual(result.trades, [])
        self.assertGreater(
            result.rejected.get("LCB_DOES_NOT_CLEAR_COST", 0), 0
        )

    def test_positive_funding_cost_is_booked_for_long(self):
        panel = synthetic_panel()
        panel.arrays["funding_applied"][54, 0] = 0.001
        config = replace(ReplayConfig(), hard_cap_bars=4)
        result = run_replay(
            panel,
            synthetic_bundle(panel),
            candidate_id="SYNTHETIC",
            config=config,
        )
        self.assertGreater(result.trades[0].funding_usdt, 0.0)
        audit = audit_replay(
            result, panel, cost=BASE_EXECUTABLE, config=config
        )
        self.assertTrue(audit["valid"], audit)

    def test_fee_omission_mutation_is_detected(self):
        panel = synthetic_panel()
        config = replace(ReplayConfig(), hard_cap_bars=4)
        result = run_replay(
            panel,
            synthetic_bundle(panel),
            candidate_id="SYNTHETIC",
            config=config,
        )
        original = result.trades[0]
        mutated = replace(
            original,
            fees_usdt=0.0,
            net_usdt=(
                original.gross_usdt
                - original.slippage_usdt
                - original.funding_usdt
            ),
        )
        result.trades[0] = mutated
        audit = audit_replay(
            result, panel, cost=BASE_EXECUTABLE, config=config
        )
        self.assertFalse(audit["valid"])
        self.assertGreater(audit["maximum_fee_recalculation_error"], 0.0)

    def test_funding_omission_mutation_is_detected(self):
        panel = synthetic_panel()
        panel.arrays["funding_applied"][54, 0] = 0.001
        config = replace(ReplayConfig(), hard_cap_bars=4)
        result = run_replay(
            panel,
            synthetic_bundle(panel),
            candidate_id="SYNTHETIC",
            config=config,
        )
        original = result.trades[0]
        mutated = replace(
            original,
            funding_usdt=0.0,
            net_usdt=(
                original.gross_usdt
                - original.fees_usdt
                - original.slippage_usdt
            ),
        )
        result.trades[0] = mutated
        audit = audit_replay(
            result, panel, cost=BASE_EXECUTABLE, config=config
        )
        self.assertFalse(audit["valid"])
        self.assertGreater(
            audit["maximum_funding_recalculation_error"], 0.0
        )

    def test_reduced_cost_mutation_is_detected(self):
        panel = synthetic_panel()
        config = replace(ReplayConfig(), hard_cap_bars=4)
        result = run_replay(
            panel,
            synthetic_bundle(panel),
            candidate_id="SYNTHETIC",
            config=config,
        )
        audit = audit_replay(
            result, panel, cost=OPTIMISTIC_EXECUTABLE, config=config
        )
        self.assertFalse(audit["valid"])
        self.assertGreater(audit["maximum_fee_recalculation_error"], 0.0)

    def test_economic_breakdowns_cover_required_dimensions(self):
        panel = synthetic_panel()
        config = replace(ReplayConfig(), hard_cap_bars=4)
        result = run_replay(
            panel,
            synthetic_bundle(panel),
            candidate_id="SYNTHETIC",
            config=config,
        )
        metrics = compute_metrics(result, panel, result.trades and (
            Fold(0, 0, 40, 50, 200, 4),
        ) or ())
        for key in (
            "net_by_quarter",
            "net_by_week",
            "net_by_entry_hour_utc",
            "net_by_market_regime",
            "net_by_volatility_bucket",
            "net_by_liquidity_bucket",
            "net_by_funding_bucket",
        ):
            self.assertTrue(metrics[key], key)


if __name__ == "__main__":
    unittest.main()
