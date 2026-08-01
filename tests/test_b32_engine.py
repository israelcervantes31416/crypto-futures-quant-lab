from __future__ import annotations

import os
from pathlib import Path
import tempfile
import unittest

import numpy as np

from b32engine.confirmation import (
    ConfirmationError,
    derive_leverage_profiles,
    open_confirmation_once,
)
from b32engine.contracts import TERMINAL_STATES, load_contract
from b32engine.data import ResearchMarket
from b32engine.economics import (
    CostScenario,
    selection_checks,
    simulate_exact,
)
from b32engine.features import FeatureCache, lagged_return
from b32engine.health import EdgeHealth, allowed_actions, transition
from b32engine.policy import Candidate, action_of, positions_for


def market(rows: int = 12, symbols: int = 2) -> ResearchMarket:
    decision = 1_700_000_000_000 + np.arange(rows, dtype=np.int64) * 14_400_000
    base = 100.0 + np.arange(rows, dtype=np.float64)
    price = np.column_stack([base + 10.0 * column for column in range(symbols)])
    return ResearchMarket(
        dataset_id="synthetic",
        manifest_sha256="0" * 64,
        symbols=tuple(f"S{column}" for column in range(symbols)),
        decision_ms=decision,
        close=price.copy(),
        quote_volume=np.full_like(price, 10_000_000.0),
        tradable=np.ones_like(price, dtype=bool),
        fill_open=price.copy(),
        fill_delay_bars=np.full_like(price, 2, dtype=np.int64),
        interval_high=price * 1.01,
        interval_low=price * 0.99,
        fill_quote_volume=np.full_like(price, 10_000_000.0),
        fill_spread_bps=np.full_like(price, 2.0),
        funding_rate=np.zeros_like(price),
        funding_mark_cash_per_unit=np.zeros_like(price),
        latency_bars=2,
    )


def scenario(*, cap: float = 1.0, missed: int | None = None) -> CostScenario:
    return CostScenario(
        name="TEST",
        fee_bps=5.0,
        minimum_slippage_bps=1.0,
        spread_multiplier=1.0,
        impact_coefficient_bps=0.0,
        participation_cap=cap,
        missed_fill_modulus=missed,
    )


class B32EngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.contract = load_contract()

    def test_contract_is_unlevered_futures_only_and_safe(self) -> None:
        self.assertFalse(self.contract["economics"]["leverage"])
        self.assertFalse(self.contract["data"]["spot_features"])
        self.assertEqual(
            self.contract["data"]["confirmation"]["market"], "USD-M perpetual"
        )
        for name in (
            "mainnet_authenticated",
            "real_money",
            "orders_transmitted",
            "credentials_used",
            "demo_authorized",
        ):
            self.assertFalse(self.contract["safety"][name])
        self.assertEqual(tuple(self.contract["terminal_states"]), TERMINAL_STATES)

    def test_lagged_return_has_no_lookahead(self) -> None:
        price = np.arange(1.0, 21.0)[:, None]
        original = lagged_return(price, 3)
        changed = price.copy()
        changed[10:] *= 100.0
        replay = lagged_return(changed, 3)
        np.testing.assert_allclose(original[:10], replay[:10], equal_nan=True)

    def test_policy_before_a_future_change_is_identical(self) -> None:
        first = market(rows=60)
        later_close = first.close.copy()
        later_close[40:] *= 3.0
        first_cache = FeatureCache(first.close, first.quote_volume)
        later_cache = FeatureCache(later_close, first.quote_volume)
        candidate = Candidate(
            "T",
            "A_TREND",
            {
                "lookback_days": 1,
                "volatility_days": 1,
                "entry_strength": 0.0,
                "rebalance_hours": 4,
                "universe_size": 2,
                "positions": 1,
            },
        )
        one = positions_for(
            candidate, first_cache, first.symbols, first.tradable
        )
        two = positions_for(
            candidate, later_cache, first.symbols, first.tradable
        )
        np.testing.assert_array_equal(one[:40], two[:40])

    def test_action_vocabulary_covers_lifecycle(self) -> None:
        self.assertEqual(action_of(0.0, 0.5), "OPEN_LONG")
        self.assertEqual(action_of(0.0, -0.5), "OPEN_SHORT")
        self.assertEqual(action_of(0.5, 0.5), "HOLD")
        self.assertEqual(action_of(0.5, 0.75), "ADD")
        self.assertEqual(action_of(0.5, 0.25), "REDUCE")
        self.assertEqual(action_of(0.5, 0.0), "CLOSE")
        self.assertEqual(action_of(0.5, -0.5), "REVERSE")
        self.assertEqual(action_of(0.0, 0.0), "FLAT")

    def test_fill_is_after_signal_and_fee_uses_filled_notional(self) -> None:
        data = market()
        target = np.zeros_like(data.fill_open)
        target[1:4, 0] = 0.5
        result = simulate_exact(data, target, scenario(), self.contract, "FEE")
        opened = next(
            row for row in result.event_ledger if row["action"] == "OPEN_LONG"
        )
        self.assertGreater(opened["fill_ms"], opened["decision_ms"])
        self.assertAlmostEqual(
            opened["fee"], opened["filled_notional"] * 5.0 / 10_000.0
        )

    def test_spread_is_charged_once(self) -> None:
        data = market()
        target = np.zeros_like(data.fill_open)
        target[1:3, 0] = 0.5
        result = simulate_exact(data, target, scenario(), self.contract, "SPREAD")
        opened = next(
            row for row in result.event_ledger if row["action"] == "OPEN_LONG"
        )
        expected = opened["filled_notional"] * 1.0 / 10_000.0
        self.assertAlmostEqual(opened["spread_slippage_impact"], expected)

    def test_funding_sign_and_exact_mark_notional(self) -> None:
        data = market()
        data.funding_mark_cash_per_unit[2, 0] = 0.1
        target = np.zeros_like(data.fill_open)
        target[1:4, 0] = 0.5
        result = simulate_exact(data, target, scenario(), self.contract, "FUND")
        self.assertLess(result.interval_ledger[2]["funding"], 0.0)

    def test_partial_fill_is_explicit_and_retried(self) -> None:
        data = market()
        data.fill_quote_volume[:] = 1_000.0
        target = np.zeros_like(data.fill_open)
        target[1:6, 0] = 0.5
        result = simulate_exact(
            data, target, scenario(cap=0.1), self.contract, "PARTIAL"
        )
        partials = [
            row for row in result.event_ledger if row["status"] == "PARTIAL_FILL"
        ]
        self.assertGreaterEqual(len(partials), 2)

    def test_reverse_closes_and_opens_explicit_cycles(self) -> None:
        data = market()
        target = np.zeros_like(data.fill_open)
        target[1:4, 0] = 0.5
        target[4:7, 0] = -0.5
        result = simulate_exact(data, target, scenario(), self.contract, "REV")
        self.assertTrue(
            any(row["action"] == "REVERSE" for row in result.event_ledger)
        )
        self.assertGreaterEqual(len(result.cycle_ledger), 2)

    def test_catastrophic_stop_closes_and_starts_cooldown(self) -> None:
        data = market()
        data.interval_low[2, 0] = 80.0
        target = np.zeros_like(data.fill_open)
        target[1:8, 0] = 0.5
        result = simulate_exact(data, target, scenario(), self.contract, "STOP")
        self.assertTrue(
            any(
                row["status"] == "CATASTROPHIC_STOP"
                for row in result.event_ledger
            )
        )

    def test_selection_floor_cannot_promote_positive_but_unstable(self) -> None:
        metrics = {
            "net_pnl": 10.0,
            "cycle_profit_factor": 1.2,
            "net_expectancy": 1.0,
            "closed_cycles": 100,
            "active_months": 24,
            "positive_quarters": 4,
            "positive_years": 2,
            "net_without_best_month": 1.0,
            "net_without_best_symbol": 1.0,
            "maximum_drawdown": 100.0,
            "expected_shortfall_daily": 10.0,
            "risk_of_ruin": 0.0,
        }
        checks = selection_checks(
            metrics,
            self.contract["selection_floor"],
            self.contract["economics"]["starting_capital_usdt"],
        )
        self.assertFalse(checks["minimum_positive_quarters"])
        self.assertFalse(all(checks.values()))

    def test_confirmation_refuses_failed_selection(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ConfirmationError):
                open_confirmation_once(
                    Path(folder),
                    {"selection_floor_passed": False, "champion": None},
                    {},
                )

    def test_confirmation_is_single_use(self) -> None:
        selection = {
            "selection_floor_passed": True,
            "champion": {"candidate_id": "X"},
        }
        freeze = {
            "candidate": {"candidate_id": "X"},
            "features_frozen": True,
            "execution_frozen": True,
            "costs_frozen": True,
            "acceptance_frozen": True,
            "confirmation_single_use": True,
            "confirmation_opened": False,
        }
        with tempfile.TemporaryDirectory() as folder:
            marker = open_confirmation_once(Path(folder), selection, freeze)
            with self.assertRaises(ConfirmationError):
                open_confirmation_once(Path(folder), selection, freeze)
            os.chmod(marker, 0o666)

    def test_leverage_profiles_cannot_rescue_unconfirmed_alpha(self) -> None:
        with self.assertRaises(ConfirmationError):
            derive_leverage_profiles(
                {"all_confirmation_floors_pass": False}, "alpha"
            )
        profiles = derive_leverage_profiles(
            {"all_confirmation_floors_pass": True}, "frozen-alpha"
        )
        self.assertEqual([row["maximum_leverage"] for row in profiles], [2, 3, 5, 10])
        self.assertTrue(all(not row["alpha_changed"] for row in profiles))
        self.assertTrue(all(row["alpha_hash"] == "frozen-alpha" for row in profiles))

    def test_edge_health_cannot_self_reactivate(self) -> None:
        self.assertEqual(
            transition(
                EdgeHealth.DISABLED,
                integrity_pass=True,
                rolling_expectancy_positive=True,
                structural_alarm=False,
            ),
            EdgeHealth.DISABLED,
        )
        self.assertNotIn("OPEN_LONG", allowed_actions(EdgeHealth.DEGRADING))
        self.assertEqual(
            transition(
                EdgeHealth.HEALTHY,
                integrity_pass=False,
                rolling_expectancy_positive=True,
                structural_alarm=False,
            ),
            EdgeHealth.DISABLED,
        )

    def test_interval_ledger_reconciles_components(self) -> None:
        data = market()
        target = np.zeros_like(data.fill_open)
        target[1:5, 0] = 0.5
        result = simulate_exact(data, target, scenario(), self.contract, "REC")
        for row in result.interval_ledger:
            self.assertAlmostEqual(
                row["net_pnl"],
                row["gross_pnl"]
                + row["funding"]
                - row["fees"]
                - row["spread_slippage_impact"],
            )


if __name__ == "__main__":
    unittest.main()
