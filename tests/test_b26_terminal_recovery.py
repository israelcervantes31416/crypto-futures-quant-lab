from __future__ import annotations

from dataclasses import replace
import hashlib
import json
import unittest

import numpy as np

from b25engine.audit import audit_replay
from b25engine.clock import HARD_CAP_BARS
from b25engine.costs import BASE_TAKER_EXECUTABLE
from b25engine.folds import Fold
from b25engine.replay import (
    EvaluationMode,
    ReplayConfig,
    SignalBundle,
)
from b26engine.replay import run_replay
from b25engine.synthetic import build_context, build_panel, normal_law
from b26engine.terminal import (
    B26TerminalError,
    executable_horizon,
    executable_next_open,
    horizon_masks,
    routed_outcome,
    safe_horizon_outcomes,
)


def _fold(bars: int) -> tuple[Fold, ...]:
    return (
        Fold(
            index=0,
            outer_fit_start=0,
            outer_fit_end=0,
            inner_fit_end=0,
            inner_validation_start=0,
            inner_validation_end=0,
            evaluation_start=0,
            evaluation_end=bars,
            purge_bars=0,
            embargo_bars=0,
        ),
    )


def _signals(panel, points: dict[tuple[int, int], float]) -> SignalBundle:
    shape = (panel.bars, len(panel.symbols))
    mu = np.full(shape, np.nan, dtype=np.float64)
    se = np.full(shape, np.nan, dtype=np.float64)
    sigma = np.full(shape, np.nan, dtype=np.float64)
    for (row, column), value in points.items():
        mu[row, column] = value
        se[row, column] = 0.0001
        sigma[row, column] = 0.005
    return SignalBundle(
        mu=mu,
        se_mu=se,
        sigma=sigma,
        horizon_bars={0: 48},
        laws={0: normal_law()},
        folds=_fold(panel.bars),
        diagnostics={"synthetic": "b26-terminal"},
    )


def _run(panel, points, *, config: ReplayConfig | None = None):
    context = build_context(panel, stop_fraction=0.07)
    result = run_replay(
        panel,
        _signals(panel, points),
        context,
        candidate_id="B26-TERMINAL-TEST",
        scenario=BASE_TAKER_EXECUTABLE,
        mode=EvaluationMode.FOLD_ISOLATED,
        config=config
        or ReplayConfig(
            maximum_positions=1,
            maximum_same_direction=1,
            maximum_aggregate_absolute_beta=50.0,
            minimum_notional_usdt=10.0,
        ),
    )
    return context, result


class HorizonMaskTests(unittest.TestCase):
    def test_empty_one_row_and_two_row_panels_are_total(self):
        for bars in (0, 1, 2):
            open_ = np.ones((bars, 2), dtype=np.float64)
            self.assertEqual(executable_next_open(open_).shape, open_.shape)
            outcomes, masks = safe_horizon_outcomes(
                open_, np.arange(bars, dtype=np.int64)
            )
            self.assertEqual(outcomes.shape, (4, bars * 2))
            self.assertFalse(masks.any())
            self.assertTrue(np.isnan(outcomes).all())

    def test_minimal_original_rows_plus_one_mutation_is_refused(self):
        open_ = np.array([[100.0], [101.0]])
        rows = np.array([1], dtype=np.int64)
        outcomes, masks = safe_horizon_outcomes(open_, rows, (1,))
        self.assertFalse(masks.any())
        self.assertTrue(np.isnan(outcomes).all())
        with self.assertRaises(IndexError):
            # Mutation: the original implementation indexed this directly.
            _ = open_[rows + 1]

    def test_four_hour_can_exist_when_twenty_three_hour_does_not(self):
        open_ = np.full((60, 1), 100.0)
        masks = horizon_masks(open_)
        self.assertTrue(masks["executable_4h"][40, 0])
        self.assertFalse(masks["executable_23h"][40, 0])
        self.assertGreater(
            masks["executable_4h"].sum(),
            masks["executable_23h"].sum(),
        )

    def test_multiple_assets_and_early_delisting_are_cell_specific(self):
        open_ = np.full((120, 3), 100.0)
        open_[50:, 1] = np.nan
        open_[80:, 2] = np.nan
        mask = executable_horizon(open_, 16)
        self.assertTrue(mask[60, 0])
        self.assertFalse(mask[60, 1])
        self.assertTrue(mask[60, 2])
        self.assertFalse(mask[70, 2])

    def test_incomplete_positive_weight_label_is_never_accepted(self):
        outcomes = np.array([[0.01], [np.nan]])
        executable = np.array([[True], [False]])
        weights = np.array([[0.5], [0.5]])
        value, valid = routed_outcome(outcomes, executable, weights)
        self.assertFalse(valid[0])
        self.assertTrue(np.isnan(value[0]))

    def test_no_requested_index_can_leave_random_panel(self):
        generator = np.random.default_rng(20260728)
        for bars in range(0, 150):
            open_ = generator.lognormal(size=(bars, 4))
            if bars:
                open_[generator.random(open_.shape) < 0.1] = np.nan
            rows = np.arange(bars, dtype=np.int64)
            outcomes, masks = safe_horizon_outcomes(open_, rows)
            self.assertEqual(outcomes.shape, masks.shape)
            self.assertTrue(np.isnan(outcomes[~masks]).all())

    def test_invalid_decision_row_is_not_clipped(self):
        with self.assertRaises(B26TerminalError):
            safe_horizon_outcomes(
                np.ones((2, 1)), np.array([2], dtype=np.int64), (1,)
            )


class ReplayTerminalTests(unittest.TestCase):
    @staticmethod
    def _panel(
        bars: int = 12,
        *,
        symbols=("AAAUSDT",),
        funding=None,
        open_=None,
        close=None,
    ):
        if close is None:
            close = np.linspace(100.0, 102.0, bars).reshape(-1, 1)
            close = np.repeat(close, len(symbols), axis=1)
        return build_panel(
            np.asarray(close, dtype=np.float64),
            symbols=symbols,
            open_=open_,
            funding=funding,
        )

    def test_last_long_and_short_signals_are_not_executable(self):
        for mu in (0.20, -0.20):
            panel = self._panel()
            _, result = _run(panel, {(panel.bars - 1, 0): mu})
            self.assertEqual(result.trades, [])
            self.assertEqual(
                result.rejected.get("NOT_EXECUTABLE_END_OF_PANEL"), 1
            )
            self.assertEqual(result.diagnostics["not_executable_end_of_panel"], 1)

    def test_pending_entry_at_end_is_cancelled_explicitly(self):
        panel = self._panel()
        _, result = _run(
            panel,
            {(panel.bars - 2, 0): 0.20},
            config=ReplayConfig(
                entry_delay_bars=2,
                maximum_positions=1,
                maximum_same_direction=1,
                maximum_aggregate_absolute_beta=50.0,
                minimum_notional_usdt=10.0,
            ),
        )
        self.assertEqual(result.trades, [])
        self.assertEqual(
            result.rejected.get("NOT_EXECUTABLE_END_OF_PANEL"), 1
        )

    def test_open_position_closes_once_at_real_terminal_open_with_fee(self):
        panel = self._panel()
        context, result = _run(panel, {(3, 0): 0.20})
        self.assertEqual(len(result.trades), 1)
        trade = result.trades[0]
        self.assertEqual(trade.entry_index, 4)
        self.assertEqual(trade.exit_index, panel.bars - 1)
        self.assertEqual(trade.exit_reason, "TERMINAL_FORCED_FLAT")
        self.assertEqual(trade.exit_price_source, "OPEN")
        self.assertEqual(trade.exit_price, panel.field("open")[-1, 0])
        self.assertGreater(trade.fees_usdt, 0.0)
        self.assertAlmostEqual(
            trade.gross_usdt
            - trade.fees_usdt
            - trade.execution_usdt
            - trade.funding_usdt,
            trade.net_usdt,
            places=10,
        )
        audit = audit_replay(
            result,
            panel,
            scenario=BASE_TAKER_EXECUTABLE,
            config=ReplayConfig(
                maximum_positions=1,
                maximum_same_direction=1,
                maximum_aggregate_absolute_beta=50.0,
                minimum_notional_usdt=10.0,
            ),
            context=context,
        )
        self.assertTrue(audit["valid"], audit)

    def test_terminal_funding_is_charged_once_and_never_anticipated(self):
        funding = np.zeros((12, 1))
        funding[8, 0] = 0.001
        funding[11, 0] = 0.002
        panel = self._panel(funding=funding)
        _, result = _run(panel, {(3, 0): 0.20})
        trade = result.trades[0]
        self.assertEqual(trade.funding_events, 1)
        self.assertGreater(trade.funding_usdt, 0.0)
        # Settlement on the terminal bar occurs at its close, after the position
        # was closed at that bar's open, and therefore must not be charged.
        anticipated = trade.entry_notional * 0.002
        self.assertLess(trade.funding_usdt, anticipated)

    def test_hard_cap_exactly_at_last_bar_uses_exchange_time(self):
        bars = 4 + HARD_CAP_BARS + 1
        panel = self._panel(bars=bars)
        _, result = _run(panel, {(3, 0): 0.20})
        self.assertEqual(len(result.trades), 1)
        self.assertEqual(result.trades[0].exit_index, bars - 1)
        self.assertEqual(result.trades[0].exit_reason, "HARD_CAP_23H")

    def test_hard_cap_after_panel_is_not_invented(self):
        panel = self._panel(bars=20)
        _, result = _run(panel, {(3, 0): 0.20})
        self.assertEqual(len(result.trades), 1)
        self.assertEqual(result.trades[0].exit_reason, "TERMINAL_FORCED_FLAT")
        self.assertLess(result.trades[0].duration_bars, HARD_CAP_BARS)

    def test_terminal_gap_uses_last_real_causal_price(self):
        close = np.linspace(100.0, 102.0, 12).reshape(-1, 1)
        open_ = close.copy()
        open_[-1, 0] = np.nan
        close[-1, 0] = np.nan
        panel = self._panel(close=close, open_=open_)
        _, result = _run(panel, {(3, 0): 0.20})
        self.assertEqual(len(result.trades), 1)
        trade = result.trades[0]
        self.assertEqual(trade.exit_reason, "TERMINAL_FORCED_FLAT")
        self.assertEqual(trade.exit_price_source, "LAST_OBSERVED_CLOSE")
        self.assertEqual(trade.exit_price, panel.field("close")[-2, 0])

    def test_no_next_open_for_delisted_asset_creates_no_phantom_trade(self):
        panel = self._panel(symbols=("AAAUSDT", "DELISTUSDT"))
        panel.arrays["open"][-1, 1] = np.nan
        panel.arrays["close"][-1, 1] = np.nan
        _, result = _run(panel, {(panel.bars - 2, 1): 0.20})
        self.assertEqual(result.trades, [])
        self.assertEqual(result.rejected.get("NEXT_OPEN_NOT_EXECUTABLE"), 1)

    def test_terminal_ledger_is_deterministic_and_has_no_double_close(self):
        panel = self._panel()
        _, first = _run(panel, {(3, 0): 0.20})
        _, second = _run(panel, {(3, 0): 0.20})
        fingerprint = lambda result: hashlib.sha256(
            json.dumps(
                [trade.__dict__ for trade in result.trades],
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()
        self.assertEqual(fingerprint(first), fingerprint(second))
        self.assertEqual(len(first.trades), 1)
        self.assertEqual(
            sum(t.exit_reason == "TERMINAL_FORCED_FLAT" for t in first.trades),
            1,
        )

    def test_omit_or_duplicate_terminal_close_mutations_break_accounting(self):
        panel = self._panel()
        context, result = _run(panel, {(3, 0): 0.20})
        config = ReplayConfig(
            maximum_positions=1,
            maximum_same_direction=1,
            maximum_aggregate_absolute_beta=50.0,
            minimum_notional_usdt=10.0,
        )
        for trades in ([], result.trades + result.trades):
            mutated = replace(result, trades=trades)
            report = audit_replay(
                mutated,
                panel,
                scenario=BASE_TAKER_EXECUTABLE,
                config=config,
                context=context,
            )
            self.assertFalse(report["valid"])


if __name__ == "__main__":
    unittest.main()
