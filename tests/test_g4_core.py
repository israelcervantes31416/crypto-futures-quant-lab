from __future__ import annotations

import json
import subprocess
import sys
import unittest
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

from g4sim.allocation import cap_absolute_targets
from g4sim.clock import SimulationClock
from g4sim.events import EventEnvelope, EventLog
from g4sim.fixtures import (FIXTURES, FIXTURES_BY_ID, GOLDEN_FIXTURE_IDS,
                            verify_catalog)
from g4sim.gatekeeper import Gatekeeper, reject_real_or_prohibited_input
from g4sim.sizing import adverse_price, round_qty_toward_zero, target_quantity
from g4sim.types import (ConfigInvalid, DataInvalid, EventType, GateBlocked,
                         InstrumentSpec, InvariantBreach, Side,
                         canonical_json_bytes, decimal, logical_hash)


ROOT = Path(__file__).resolve().parents[1]


def spec(**changes) -> InstrumentSpec:
    values = dict(symbol="BTCUSDT", venue="synthetic",
                  tick_size=Decimal("0.1"), step_size=Decimal("0.001"),
                  min_qty=Decimal("0.001"), max_qty=Decimal("100"),
                  min_notional=Decimal("5"), contract_multiplier=Decimal("1"),
                  valid_from=0, valid_to=None, available_time=0,
                  source_hash="spec-hash")
    values.update(changes)
    return InstrumentSpec(**values)


class CanonicalValueTests(unittest.TestCase):
    def test_decimal_rejects_float_bool_and_nonfinite(self):
        for value in (1.0, True, "NaN", "Infinity"):
            with self.subTest(value=value), self.assertRaises(ConfigInvalid):
                decimal(value)

    def test_decimal_normalizes_signed_zero(self):
        self.assertEqual(decimal("-0.000"), Decimal(0))

    def test_canonical_json_is_sorted_utf8_and_newline_terminated(self):
        payload = canonical_json_bytes({"z": Decimal("1.2300"), "á": 2})
        self.assertEqual(payload, '{"z":"1.23","á":2}\n'.encode())

    def test_hash_ignores_mapping_insertion_order(self):
        self.assertEqual(logical_hash({"a": 1, "b": 2}),
                         logical_hash({"b": 2, "a": 1}))

    def test_hash_rejects_float(self):
        with self.assertRaises(ConfigInvalid):
            logical_hash({"economic": 0.1})


class ClockAndEventTests(unittest.TestCase):
    def _event(self, log, kind, time, sequence, previous=None):
        return EventEnvelope.build(
            event_type=kind, event_time=time, available_time=time,
            sequence=sequence, symbol="BTCUSDT", venue="synthetic",
            source="synthetic_fixture", source_hash="source", trial_id="trial",
            correlation_id="trial", causation_id=None, payload={"n": sequence},
            previous_hash=previous,
        )

    def test_clock_is_monotonic(self):
        clock = SimulationClock(10)
        clock.advance_to(11)
        with self.assertRaises(DataInvalid):
            clock.advance_to(10)

    def test_clock_rejects_int64_overflow(self):
        clock = SimulationClock(0)
        with self.assertRaises(DataInvalid):
            clock.advance_to(9_223_372_036_854_775_808)

    def test_event_log_enforces_same_timestamp_priority(self):
        clock = SimulationClock(100)
        log = EventLog(clock)
        risk = self._event(log, EventType.RISK_CHECK, 100, 1)
        log.append(risk)
        intent = self._event(log, EventType.DIRECTION_INTENT_SYNTHETIC, 100, 2,
                             risk.record_hash)
        log.append(intent)
        log.verify()

    def test_event_log_rejects_reverse_priority(self):
        clock = SimulationClock(100)
        log = EventLog(clock)
        intent = self._event(log, EventType.DIRECTION_INTENT_SYNTHETIC, 100, 1)
        log.append(intent)
        risk = self._event(log, EventType.RISK_CHECK, 100, 2, intent.record_hash)
        with self.assertRaisesRegex(InvariantBreach, "causal order"):
            log.append(risk)

    def test_event_log_rejects_duplicate(self):
        clock = SimulationClock(100)
        log = EventLog(clock)
        item = self._event(log, EventType.RISK_CHECK, 100, 1)
        log.append(item)
        with self.assertRaisesRegex(InvariantBreach, "duplicate"):
            log.append(item)

    def test_event_log_detects_historical_edit(self):
        clock = SimulationClock(100)
        log = EventLog(clock)
        item = self._event(log, EventType.RISK_CHECK, 100, 1)
        log.append(item)
        log._events[0] = replace(item, payload={"edited": True})
        with self.assertRaisesRegex(InvariantBreach, "edited"):
            log.verify()

    def test_prefix_hash_is_stable_before_append(self):
        clock = SimulationClock(100)
        log = EventLog(clock)
        first = self._event(log, EventType.RISK_CHECK, 100, 1)
        log.append(first)
        prefix = first.record_hash
        second = self._event(log, EventType.DIRECTION_INTENT_SYNTHETIC, 100, 2,
                             first.record_hash)
        log.append(second)
        self.assertEqual(log.events[0].record_hash, prefix)


class SizingAndAllocationTests(unittest.TestCase):
    def test_quantity_rounds_toward_zero_both_signs(self):
        self.assertEqual(round_qty_toward_zero(Decimal("1.239"), Decimal("0.01")),
                         Decimal("1.23"))
        self.assertEqual(round_qty_toward_zero(Decimal("-1.239"), Decimal("0.01")),
                         Decimal("-1.23"))

    def test_price_rounding_is_adverse(self):
        self.assertEqual(adverse_price(Decimal("100.01"), Decimal("0.1"), Side.BUY),
                         Decimal("100.1"))
        self.assertEqual(adverse_price(Decimal("100.09"), Decimal("0.1"), Side.SELL),
                         Decimal("100.0"))

    def test_minimum_notional_rejects(self):
        self.assertEqual(target_quantity(Decimal("4"), Decimal("100"), spec()), Decimal(0))

    def test_sizing_never_exceeds_target(self):
        quantity = target_quantity(Decimal("1000"), Decimal("333.37"), spec())
        self.assertLessEqual(quantity * Decimal("333.37"), Decimal("1000"))

    def test_portfolio_cap_has_no_diversification_credit(self):
        result = cap_absolute_targets({"BTCUSDT": Decimal("8000"),
                                       "ETHUSDT": Decimal("-8000")},
                                      Decimal("10000"))
        self.assertEqual(sum(map(abs, result.values())), Decimal("10000"))
        self.assertEqual(result["BTCUSDT"], Decimal("5000"))
        self.assertEqual(result["ETHUSDT"], Decimal("-5000"))


class FixtureAndGateTests(unittest.TestCase):
    def test_catalog_contract(self):
        result = verify_catalog()
        self.assertEqual(result["fixtures"], 60)
        self.assertEqual(result["golden"], 12)

    def test_every_fixture_has_complete_independent_contract(self):
        for fixture in FIXTURES:
            with self.subTest(fixture=fixture.fixture_id):
                self.assertTrue(fixture.input)
                self.assertTrue(fixture.expected_output)
                self.assertTrue(fixture.requirement_ids)
                self.assertFalse(fixture.oracle["engine_generated"])
                self.assertEqual(fixture.fixture_hash,
                                 logical_hash({k: v for k, v in fixture.__dict__.items()
                                               if k != "fixture_hash"}))

    def test_fixture_ids_are_dense_and_golden_are_known(self):
        self.assertEqual([f.fixture_id for f in FIXTURES],
                         [f"G4-FX-{n:03d}" for n in range(1, 61)])
        self.assertTrue(set(GOLDEN_FIXTURE_IDS).issubset(FIXTURES_BY_ID))

    def test_repository_gatekeeper_accepts_authorized_synthetic_g4(self):
        result = Gatekeeper(ROOT).verify_repository_gates()
        self.assertFalse(result["g5_authorized"])
        self.assertEqual(result["g2_hash"],
                         "4164934b91fa0bd42ba8b1d7698cdd34b6f746b4c1aaece6e52c4ad6e5c1db3b")

    def test_gatekeeper_allows_audited_fixture_on_main_after_merge(self):
        Gatekeeper(ROOT).authorize_trial(
            category="mechanical_fixture", synthetic=True,
            input_descriptor={"fixture_id": "G4-FX-001", "synthetic": True},
            code_commit="abc123", branch="main")

    def test_gatekeeper_rejects_unregistered_branch(self):
        with self.assertRaises(GateBlocked):
            Gatekeeper(ROOT).authorize_trial(
                category="mechanical_fixture", synthetic=True,
                input_descriptor={"fixture_id": "G4-FX-001", "synthetic": True},
                code_commit="abc123", branch="feature/unregistered")

    def test_real_paths_endpoints_and_selection_are_blocked(self):
        for descriptor in ("data/normalized/x.parquet", "https://exchange.invalid",
                           {"category": "selection_trial"}, {"model": "TSMOM r90"}):
            with self.subTest(descriptor=descriptor), self.assertRaises(GateBlocked):
                reject_real_or_prohibited_input(descriptor)

    def test_cli_requires_yes_for_write_commands(self):
        result = subprocess.run([sys.executable, "-m", "g4sim.cli", "run-fixture",
                                 "G4-FX-001"], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("explicit --yes", result.stdout)

    def test_cli_self_check_is_offline_and_g5_blocked(self):
        result = subprocess.run([sys.executable, "-m", "g4sim.cli", "self-check"],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertFalse(payload["network"])
        self.assertFalse(payload["g5_authorized"])


if __name__ == "__main__":
    unittest.main()
