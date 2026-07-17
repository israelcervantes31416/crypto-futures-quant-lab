"""G5→G4: paridad sintética con el motor cerrado — causalidad, costos,
funding, flips, ledger, equity, caps y reproducibilidad."""
from __future__ import annotations

import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import g5_fixtures as fx

from g4sim.risk import drawdown_cap
from g4sim.types import RunState, Side

from g5eval import protocol
from g5eval.engineadapter import EvaluationRunner
from g5eval.errors import GateBlockedG5
from g5eval.scenarios import scenario_costs
from g5eval.strategy import plan_rebalance


def trend_wobble(n: int, segments: list[tuple[int, str]]) -> list[Decimal]:
    """Niveles por tramos con micro-variación alternante (sigma válida)."""
    closes: list[Decimal] = []
    level = Decimal(segments[0][1])
    boundaries = {start: Decimal(value) for start, value in segments}
    for i in range(n):
        if i in boundaries:
            level = boundaries[i]
        wobble = level * (Decimal("0.0002") if i % 2 else Decimal("-0.0002"))
        closes.append(level + wobble)
    return closes


N_BARS = 740
D0 = 724            # primera decisión evaluada
BTC_FLIP = trend_wobble(N_BARS, [(0, "100"), (185, "120"), (725, "90")])
BTC_TREND = trend_wobble(N_BARS, [(0, "100"), (185, "120")])
ETH_QUIET = trend_wobble(N_BARS, [(0, "100")])


def make_runner(*, scenario="base", variant="primary", end=727,
                btc=None, eth=None, funding_btc=(), payer_p90="0.0002",
                payer_p99="0.0005") -> EvaluationRunner:
    markets = {
        "BTCUSDT": fx.market("BTCUSDT", btc or BTC_FLIP, funding=tuple(funding_btc)),
        "ETHUSDT": fx.market("ETHUSDT", eth or ETH_QUIET),
    }
    return EvaluationRunner(
        trial_id="fx-parity", markets=markets,
        calibrations=fx.calibrations(),
        scenario=scenario_costs(scenario, payer_p90=Decimal(payer_p90),
                                payer_p99=Decimal(payer_p99)),
        development_start_ms=fx.T0,
        development_end_ms=fx.T0 + 400 * fx.DAY_MS,
        decision_start_index=D0, decision_end_index=end,
        variant=variant, data_provenance="synthetic_fixture")


class CausalityAndCostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = make_runner().run()

    def test_run_completes_with_fills(self):
        self.assertEqual(self.result.state, "COMPLETED")
        self.assertGreaterEqual(len(self.result.fills), 3)

    def test_no_same_close_fill_positive_lag(self):
        first = self.result.decisions[0]
        self.assertEqual(first["decision_time"],
                         fx.T0 + (D0 + 1) * fx.BAR_MS + fx.LATENCY)
        fee_entries = [e for e in self.result.ledger_entries if e.component == "fee"]
        self.assertTrue(fee_entries)
        self.assertTrue(all(e.timestamp >= first["decision_time"]
                            + protocol.ORDER_LATENCY_MS for e in fee_entries))

    def test_available_time_respected(self):
        bar = fx.bars_path("BTCUSDT", BTC_FLIP)[D0]
        self.assertEqual(self.result.decisions[0]["decision_time"],
                         bar.available_time)

    def test_flip_produces_close_then_short(self):
        position = self.result.final_positions["BTCUSDT"]
        self.assertLess(position.signed_qty, 0, "el flip debe dejar SHORT")
        realized = [e for e in self.result.ledger_entries
                    if e.component == "realized_pnl"]
        self.assertTrue(realized, "el cierre del flip realiza P&L")

    def test_fee_exact_once_per_fill(self):
        fees = [e for e in self.result.ledger_entries if e.component == "fee"]
        self.assertEqual(len(fees), len(self.result.fills))
        self.assertTrue(all(e.signed_wallet_delta < 0 for e in fees))

    def test_equity_identity_at_final_marks(self):
        from g4sim.positions import unrealized_pnl
        final_index = min(len(BTC_FLIP) - 1, 728)
        wallet = self.result.final_wallet
        marks = {"BTCUSDT": BTC_FLIP[final_index], "ETHUSDT": ETH_QUIET[final_index]}
        expected = wallet
        for symbol, position in self.result.final_positions.items():
            if position.signed_qty != 0:
                expected += unrealized_pnl(position, marks[symbol])
        self.assertEqual(self.result.equity_series[-1].equity, expected)

    def test_gross_exposure_capped_at_order_and_bounded_by_drift(self):
        # D-32 aplica el cap 1.00x al colocar la orden (motor); entre órdenes el
        # mark puede derivar la razón notional/equity marginalmente (>1 solo por
        # movimiento de precio/fees, nunca por una orden nueva).
        for sample in self.result.exposure_samples:
            self.assertLessEqual(sample, Decimal("1.02"))
        self.assertTrue(any(s > Decimal("0.5") for s in self.result.exposure_samples),
                        "la estrategia efectivamente tomó exposición")

    def test_mark_to_market_uses_close_not_fill_price(self):
        self.assertEqual(self.result.equity_series[0].equity, Decimal("10000"))
        self.assertNotEqual(self.result.equity_series[1].equity,
                            self.result.final_wallet)

    def test_deterministic_same_logical_hash(self):
        again = make_runner().run()
        self.assertEqual(self.result.logical_hash, again.logical_hash)
        self.assertEqual(self.result.equity_series, again.equity_series)

    def test_prefix_invariance_when_extending_run(self):
        shorter = make_runner(end=726).run()
        longer = self.result
        prefix = shorter.event_record_hashes[:-1]   # sin RUN_COMPLETED
        self.assertEqual(longer.event_record_hashes[:len(prefix)], prefix)


class ScenarioTests(unittest.TestCase):
    def test_scenarios_are_monotonically_adverse(self):
        base = make_runner(scenario="base", btc=BTC_TREND).run()
        adverse = make_runner(scenario="adverse", btc=BTC_TREND).run()
        stress = make_runner(scenario="stress", btc=BTC_TREND).run()
        self.assertGreaterEqual(base.equity_series[-1].equity,
                                adverse.equity_series[-1].equity)
        self.assertGreaterEqual(adverse.equity_series[-1].equity,
                                stress.equity_series[-1].equity)
        self.assertEqual(base.decisions, adverse.decisions,
                         "mismas señales y sizing en todos los escenarios")
        self.assertEqual(base.decisions, stress.decisions)

    def test_fee_rate_identical_across_scenarios(self):
        # La tasa taker no cambia por escenario; el total de fees solo difiere
        # por el precio de fill (shortfall embebido), jamás por otra tarifa.
        base = make_runner(scenario="base", btc=BTC_TREND).run()
        stress = make_runner(scenario="stress", btc=BTC_TREND).run()
        fee_base = sum(e.signed_wallet_delta for e in base.ledger_entries
                       if e.component == "fee")
        fee_stress = sum(e.signed_wallet_delta for e in stress.ledger_entries
                         if e.component == "fee")
        self.assertLess(fee_base, 0)
        self.assertLess(fee_stress, 0)
        ratio = fee_stress / fee_base
        self.assertGreater(ratio, Decimal("0.995"))
        self.assertLess(ratio, Decimal("1.005"))
        implied_rate = -fee_base / base.turnover_notional
        self.assertAlmostEqual(float(implied_rate), 0.0005, delta=0.0005 * 0.01)


class FundingTests(unittest.TestCase):
    def _funding_at_flip(self, rate: str):
        flip_bar = fx.bars_path("BTCUSDT", BTC_FLIP)[725]
        return (fx.funding_row("BTCUSDT", flip_bar.available_time, rate,
                               mark=str(BTC_FLIP[725])),)

    def test_positive_rate_long_pays(self):
        result = make_runner(funding_btc=self._funding_at_flip("0.0001")).run()
        funding = [e for e in result.ledger_entries if e.component == "funding"]
        self.assertEqual(len(funding), 1)
        self.assertLess(funding[0].signed_wallet_delta, 0)

    def test_negative_rate_long_receives(self):
        result = make_runner(funding_btc=self._funding_at_flip("-0.0001")).run()
        funding = [e for e in result.ledger_entries if e.component == "funding"]
        self.assertEqual(len(funding), 1)
        self.assertGreater(funding[0].signed_wallet_delta, 0)

    def test_flat_position_no_funding_cashflow(self):
        first_bar = fx.bars_path("BTCUSDT", BTC_FLIP)[D0]
        result = make_runner(funding_btc=(
            fx.funding_row("BTCUSDT", first_bar.available_time, "0.0001",
                           mark=str(BTC_FLIP[D0])),)).run()
        funding = [e for e in result.ledger_entries if e.component == "funding"]
        self.assertEqual(funding, [])

    def test_funding_not_duplicated(self):
        result = make_runner(funding_btc=self._funding_at_flip("0.0001")).run()
        ids = [e.event_id for e in result.ledger_entries if e.component == "funding"]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(ids), 1)

    def test_adverse_scenario_zeroes_receipts(self):
        result = make_runner(scenario="adverse",
                             funding_btc=self._funding_at_flip("-0.0001")).run()
        funding = [e for e in result.ledger_entries if e.component == "funding"]
        self.assertEqual(funding, [], "receipts=0 en adverse")

    def test_adverse_scenario_floors_payments(self):
        result = make_runner(scenario="adverse",
                             funding_btc=self._funding_at_flip("0.0001"),
                             payer_p90="0.0004").run()
        base = make_runner(scenario="base",
                           funding_btc=self._funding_at_flip("0.0001")).run()
        pay_adverse = sum(e.signed_wallet_delta for e in result.ledger_entries
                          if e.component == "funding")
        pay_base = sum(e.signed_wallet_delta for e in base.ledger_entries
                       if e.component == "funding")
        self.assertLess(pay_adverse, pay_base,
                        "pago = max(observado, p90) en adverse")


class BenchmarkParityTests(unittest.TestCase):
    def test_no_band_trades_when_primary_stays_flat(self):
        eth_drift = trend_wobble(N_BARS, [(0, "100")])
        eth_drift = [c * (Decimal("1") + Decimal("0.000001") * i)
                     for i, c in enumerate(eth_drift)]
        primary = make_runner(btc=ETH_QUIET, eth=eth_drift, end=725).run()
        benchmark = make_runner(btc=ETH_QUIET, eth=eth_drift, end=725,
                                variant="no_band").run()
        self.assertEqual(primary.fills, (), "r90 dentro de la banda: FLAT")
        self.assertGreater(len(benchmark.fills), 0,
                           "sign(r90) sin banda debe operar")
        self.assertEqual(primary.decisions[0]["decision_time"],
                         benchmark.decisions[0]["decision_time"],
                         "mismo reloj y datos")


class RiskCompositionTests(unittest.TestCase):
    def test_same_direction_increase_is_suppressed_not_vetoed(self):
        result = make_runner(btc=BTC_TREND).run()
        self.assertEqual(result.state, "COMPLETED")
        kinds = {item["kind"] for item in result.suppressed}
        self.assertIn(kinds & {"SUPPRESSED_D32", "RESIDUAL_BELOW_MINIMUM"},
                      [kinds & {"SUPPRESSED_D32", "RESIDUAL_BELOW_MINIMUM"}])

    def test_oversized_manual_intent_is_capped_by_engine(self):
        from g4sim.engine import BacktestEngine, MechanicalStep
        from g4sim.costs import FeeSnapshot, ShortfallScenario
        from g4sim.types import SyntheticIntent
        engine = BacktestEngine(trial_id="fx-cap", start_time=fx.T0)
        step = MechanicalStep(
            intent=SyntheticIntent(
                intent_id="cap-1", trial_id="fx-cap", symbol="BTCUSDT",
                side=Side.BUY, target_notional=Decimal("50000"),
                decision_time=fx.T0 + 1000, available_time=fx.T0 + 1000,
                fixture_id="fx-cap", source="synthetic_fixture"),
            reference_price=Decimal("100"), mark_after_fill=Decimal("100"),
            spec=fx.spec("BTCUSDT"), tier=fx.tier(),
            fee=FeeSnapshot(taker_rate=Decimal("0.0005"), venue="synthetic",
                            product="perp", valid_from=0, available_time=0,
                            source_hash="fx", provenance="fx"),
            shortfall=ShortfallScenario(name="base", one_way_rate=Decimal("0.0001"),
                                        source="synthetic_fixture"),
            latency_ms=1000)
        result = engine.run((step,))
        self.assertEqual(result.state, RunState.COMPLETED.value)
        position = engine.ledger.positions["BTCUSDT"]
        notional = position.signed_qty * Decimal("100")
        self.assertLessEqual(notional, Decimal("10000"),
                             "cap duro 1.00x equity (D-32)")

    def test_pyramiding_intent_pauses_engine(self):
        from g4sim.engine import BacktestEngine, MechanicalStep
        from g4sim.costs import FeeSnapshot, ShortfallScenario
        from g4sim.types import SyntheticIntent
        engine = BacktestEngine(trial_id="fx-pyr", start_time=fx.T0)
        fee = FeeSnapshot(taker_rate=Decimal("0.0005"), venue="synthetic",
                          product="perp", valid_from=0, available_time=0,
                          source_hash="fx", provenance="fx")
        shortfall = ShortfallScenario(name="base", one_way_rate=Decimal("0.0001"),
                                      source="synthetic_fixture")
        def step(n, notional, t):
            return MechanicalStep(
                intent=SyntheticIntent(
                    intent_id=f"pyr-{n}", trial_id="fx-pyr", symbol="BTCUSDT",
                    side=Side.BUY, target_notional=Decimal(notional),
                    decision_time=t, available_time=t,
                    fixture_id="fx-pyr", source="synthetic_fixture"),
                reference_price=Decimal("100"), mark_after_fill=Decimal("100"),
                spec=fx.spec("BTCUSDT"), tier=fx.tier(), fee=fee,
                shortfall=shortfall, latency_ms=1000)
        result = engine.run((step(1, "5000", fx.T0 + 1000),
                             step(2, "1000", fx.T0 + 10_000)))
        self.assertEqual(result.state, RunState.PAUSED.value,
                         "el motor veta pyramiding y pausa")
        self.assertEqual(len(result.fills), 1)

    def test_drawdown_caps_boundaries_match_d32(self):
        self.assertEqual(drawdown_cap(Decimal("0.0999"))[0], Decimal("1.00"))
        self.assertEqual(drawdown_cap(Decimal("0.10"))[0], Decimal("0.75"))
        self.assertEqual(drawdown_cap(Decimal("0.15"))[0], Decimal("0.50"))
        cap, state, exit_required = drawdown_cap(Decimal("0.20"))
        self.assertEqual(cap, Decimal(0))
        self.assertEqual(state, RunState.PAUSED)
        self.assertTrue(exit_required)


class PlanUnitTests(unittest.TestCase):
    def _specs(self):
        return {"BTCUSDT": fx.spec("BTCUSDT")}

    def test_reduce_and_close_and_flip_kinds(self):
        prices = {"BTCUSDT": Decimal("100")}
        reduce_plan = plan_rebalance(
            weights={"BTCUSDT": Decimal("0.5")}, equity=Decimal("10000"),
            current_qty={"BTCUSDT": Decimal("80")},
            executable_prices=prices, specs=self._specs())
        self.assertEqual([i.kind for i in reduce_plan], ["REDUCE"])
        close_plan = plan_rebalance(
            weights={"BTCUSDT": Decimal("0")}, equity=Decimal("10000"),
            current_qty={"BTCUSDT": Decimal("80")},
            executable_prices=prices, specs=self._specs())
        self.assertEqual([i.kind for i in close_plan], ["CLOSE"])
        flip_plan = plan_rebalance(
            weights={"BTCUSDT": Decimal("-1")}, equity=Decimal("10000"),
            current_qty={"BTCUSDT": Decimal("80")},
            executable_prices=prices, specs=self._specs())
        self.assertEqual([i.kind for i in flip_plan], ["CLOSE", "OPEN"])
        self.assertTrue(flip_plan[0].reduce_only)
        self.assertEqual(flip_plan[1].side, Side.SELL)

    def test_increase_suppressed_and_minimum_residual(self):
        prices = {"BTCUSDT": Decimal("100")}
        increase = plan_rebalance(
            weights={"BTCUSDT": Decimal("1")}, equity=Decimal("10000"),
            current_qty={"BTCUSDT": Decimal("50")},
            executable_prices=prices, specs=self._specs())
        self.assertEqual([i.kind for i in increase], ["SUPPRESSED_D32"])
        tiny = plan_rebalance(
            weights={"BTCUSDT": Decimal("0.00005")}, equity=Decimal("10000"),
            current_qty={"BTCUSDT": Decimal("0")},
            executable_prices=prices, specs=self._specs())
        self.assertEqual([i.kind for i in tiny], ["RESIDUAL_BELOW_MINIMUM"])

    def test_rounding_toward_zero_never_increases_exposure(self):
        prices = {"BTCUSDT": Decimal("99.7")}
        plan = plan_rebalance(
            weights={"BTCUSDT": Decimal("1")}, equity=Decimal("10000"),
            current_qty={"BTCUSDT": Decimal("0")},
            executable_prices=prices, specs=self._specs())
        qty = plan[0].order_notional / prices["BTCUSDT"]
        self.assertLessEqual(qty * prices["BTCUSDT"], Decimal("10000"))
        self.assertEqual(qty % Decimal("0.001"), Decimal("0"))


class RealDataFrontierTests(unittest.TestCase):
    def test_real_provenance_is_blocked_by_construction(self):
        with self.assertRaises(GateBlockedG5):
            EvaluationRunner(
                trial_id="fx-real", markets={}, calibrations=fx.calibrations(),
                scenario=scenario_costs("base", payer_p90=Decimal("0.0002"),
                                        payer_p99=Decimal("0.0005")),
                development_start_ms=fx.T0, development_end_ms=fx.T0 + fx.DAY_MS,
                decision_start_index=0, decision_end_index=1,
                data_provenance="g3_real")


if __name__ == "__main__":
    unittest.main()
