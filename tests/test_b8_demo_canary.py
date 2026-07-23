"""B8.4 — pruebas focales de readonly/canary Demo y su evidencia.

No tocan credenciales reales ni la red: usan archivos temporales y mocks. La
ejecución autenticada real (readonly) y el canary quedan fuera de la suite.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from b2data import artifacts as art
from b8realtime.demo_auth import (CONFIRMATION_NAME, CONFIRMATION_VALUE,
                                   DemoCredentialError, EnvFileCredentialProvider)

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = REPO_ROOT / "schemas" / "track_b_b8_demo_canary_result.schema.json"
EVIDENCE_PATH = REPO_ROOT / "docs" / "gates" / "b8" / "evidence" / "B8_DEMO_CANARY_RESULT_2026-07-22.json"


def _write_env(directory: str, body: str) -> Path:
    path = Path(directory) / "binance-demo.env"
    path.write_text(body, encoding="utf-8")
    return path


class B8DemoConfirmationFileTests(unittest.TestCase):
    def test_three_variable_file_loads_and_marks_confirmation(self):
        with tempfile.TemporaryDirectory() as temp:
            path = _write_env(
                temp,
                "BINANCE_DEMO_API_KEY=unit-key\n"
                "BINANCE_DEMO_API_SECRET=unit-sec\n"
                f"{CONFIRMATION_NAME}={CONFIRMATION_VALUE}\n",
            )
            provider = EnvFileCredentialProvider(path)
            credentials = provider.load()
            self.assertTrue(provider.confirmation_present)
            self.assertNotIn("unit", repr(credentials))
            self.assertNotIn("unit", str(credentials))

    def test_two_variable_file_still_loads_without_confirmation(self):
        with tempfile.TemporaryDirectory() as temp:
            path = _write_env(
                temp,
                "BINANCE_DEMO_API_KEY=unit-key\nBINANCE_DEMO_API_SECRET=unit-sec\n",
            )
            provider = EnvFileCredentialProvider(path)
            provider.load()
            self.assertFalse(provider.confirmation_present)

    def test_wrong_confirmation_value_is_rejected_fail_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            path = _write_env(
                temp,
                "BINANCE_DEMO_API_KEY=unit-key\n"
                "BINANCE_DEMO_API_SECRET=unit-sec\n"
                f"{CONFIRMATION_NAME}=I_WANT_REAL_MONEY\n",
            )
            with self.assertRaisesRegex(DemoCredentialError, "confirmation token"):
                EnvFileCredentialProvider(path).load()

    def test_duplicate_confirmation_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = _write_env(
                temp,
                "BINANCE_DEMO_API_KEY=unit-key\n"
                "BINANCE_DEMO_API_SECRET=unit-sec\n"
                f"{CONFIRMATION_NAME}={CONFIRMATION_VALUE}\n"
                f"{CONFIRMATION_NAME}={CONFIRMATION_VALUE}\n",
            )
            with self.assertRaises(DemoCredentialError):
                EnvFileCredentialProvider(path).load()

    def test_ambiguous_name_still_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = _write_env(
                temp,
                "BINANCE_API_KEY=prohibited\nBINANCE_DEMO_API_SECRET=x\n",
            )
            with self.assertRaisesRegex(DemoCredentialError, "ambiguous"):
                EnvFileCredentialProvider(path).load()

    def test_export_confirmation_bridges_file_token_to_env(self):
        with tempfile.TemporaryDirectory() as temp:
            path = _write_env(
                temp,
                "BINANCE_DEMO_API_KEY=unit-key\n"
                "BINANCE_DEMO_API_SECRET=unit-sec\n"
                f"{CONFIRMATION_NAME}={CONFIRMATION_VALUE}\n",
            )
            provider = EnvFileCredentialProvider(path)
            provider.load()
            previous = os.environ.get(CONFIRMATION_NAME)
            try:
                os.environ.pop(CONFIRMATION_NAME, None)
                self.assertTrue(provider.export_confirmation())
                self.assertEqual(os.environ.get(CONFIRMATION_NAME), CONFIRMATION_VALUE)
            finally:
                if previous is None:
                    os.environ.pop(CONFIRMATION_NAME, None)
                else:
                    os.environ[CONFIRMATION_NAME] = previous

    def test_export_confirmation_noop_without_file_token(self):
        with tempfile.TemporaryDirectory() as temp:
            path = _write_env(
                temp,
                "BINANCE_DEMO_API_KEY=unit-key\nBINANCE_DEMO_API_SECRET=unit-sec\n",
            )
            provider = EnvFileCredentialProvider(path)
            provider.load()
            previous = os.environ.get(CONFIRMATION_NAME)
            try:
                os.environ.pop(CONFIRMATION_NAME, None)
                self.assertFalse(provider.export_confirmation())
                self.assertIsNone(os.environ.get(CONFIRMATION_NAME))
            finally:
                if previous is not None:
                    os.environ[CONFIRMATION_NAME] = previous


class B8DemoCanaryEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        self.evidence = json.loads(EVIDENCE_PATH.read_text(encoding="utf-8"))

    def test_evidence_validates_against_schema(self):
        errors = art.validate_json_schema(self.evidence, self.schema)
        self.assertEqual(errors, [], f"evidence schema errors: {errors[:5]}")

    def test_readonly_recorded_pass_and_flat(self):
        readonly = self.evidence["readonly"]
        self.assertTrue(readonly["executed"])
        self.assertEqual(readonly["result"], "PASS")
        self.assertEqual(readonly["orders_submitted"], 0)
        self.assertTrue(readonly["positions_flat"])
        self.assertEqual(readonly["open_orders_count"], 0)
        self.assertEqual(readonly["position_mode"], "ONE_WAY")

    def test_canary_consumed_recovered_and_rerun_prohibited(self):
        canary = self.evidence["canary"]
        self.assertTrue(canary["executed"])
        self.assertEqual(canary["state"], "CONSUMED_RECOVERED")
        self.assertEqual(canary["attempts_started"], 1)
        self.assertFalse(canary["rerun_allowed"])
        self.assertTrue(canary["exact_once_slot_consumed"])
        self.assertTrue(canary["canary_consumed"])
        self.assertTrue(canary["entry_executed"])
        self.assertFalse(canary["automated_exit_completed"])
        self.assertTrue(canary["manual_recovery_required"])
        self.assertTrue(canary["manual_recovery_completed"])
        self.assertTrue(canary["final_flat"])
        self.assertEqual(canary["entry_final_state"], "FILLED")
        self.assertEqual(canary["exit_final_state"], "MANUAL_EXCHANGE_CLOSE")
        halt = canary["execution_halt"]
        self.assertEqual(halt["exception"], "DemoUserStreamError")
        self.assertEqual(halt["entry_fill_qty"], "0.011")
        self.assertFalse(halt["close_order_created"])
        self.assertFalse(halt["close_order_sent"])
        self.assertEqual(halt["user_stream_events_journaled"], 0)
        recovery = canary["recovery_verification"]
        self.assertTrue(recovery["manual_close_by_user"])
        self.assertEqual(recovery["positions"], {"BTCUSDT": "0", "ETHUSDT": "0"})
        self.assertEqual(recovery["open_orders_count"], 0)
        self.assertEqual(recovery["reconciliation"], "PASS")

    def test_safety_invariants_all_false_except_flat(self):
        safety = self.evidence["safety_invariants"]
        self.assertFalse(safety["real_money_used"])
        self.assertFalse(safety["mainnet_authenticated_requests"])
        self.assertFalse(safety["mainnet_orders"])
        self.assertFalse(safety["validation_consumed"])
        self.assertFalse(safety["test_consumed"])
        self.assertFalse(safety["oos_consumed"])
        self.assertFalse(safety["economic_strategy_used"])
        self.assertTrue(safety["position_final_flat"])


class B8CanaryPreflightRiskTests(unittest.TestCase):
    """Reproduce el halt RiskError del 2026-07-23 y prueba el fix autorizado."""

    def test_btcusdt_min_notional_exceeds_hard_cap_reproduces_halt(self):
        # Filtros reales observados en el venue Demo (público, no sensible):
        # MIN_NOTIONAL 50 USDT > hard cap 25 -> inviable a cualquier precio.
        from decimal import Decimal
        from b8realtime.risk import RiskError, minimum_demo_quantity
        with self.assertRaisesRegex(RiskError, "MINIMUM_NOTIONAL_EXCEEDS_HARD_CAP"):
            minimum_demo_quantity(
                price=Decimal("65685"), min_qty=Decimal("0.0001"),
                step_size=Decimal("0.0001"), min_notional=Decimal("50"),
                hard_cap=Decimal("25"))

    def test_ethusdt_minimum_fits_under_hard_cap(self):
        from decimal import Decimal
        from b8realtime.risk import minimum_demo_quantity
        quantity = minimum_demo_quantity(
            price=Decimal("1923"), min_qty=Decimal("0.001"),
            step_size=Decimal("0.001"), min_notional=Decimal("20"),
            hard_cap=Decimal("25"))
        self.assertEqual(quantity, Decimal("0.011"))
        self.assertLessEqual(quantity * Decimal("1923"), Decimal("25"))

    def test_frozen_config_now_selects_ethusdt(self):
        from b8realtime import config as cfg
        document = cfg.load_config()
        self.assertEqual(document["demo"]["symbol"], "ETHUSDT")
        self.assertEqual(document["demo"]["max_notional_usdt"], "25")
        self.assertEqual(document["demo"]["leverage"], 1)


class _CanaryRest:
    """Mock REST con filtros configurables; cuenta cada orden enviada."""

    def __init__(self, symbol, min_qty, step, notional, mark):
        self.symbol = symbol
        self.filters = [
            {"filterType": "LOT_SIZE", "minQty": min_qty, "stepSize": step},
            {"filterType": "MIN_NOTIONAL", "notional": notional},
        ]
        self.mark = mark
        self.place_calls = []
        self.leverage_calls = []
        self.margin_calls = []

    def position_mode(self):
        return {"dualSidePosition": False}

    def set_leverage_one(self, symbol):
        self.leverage_calls.append(symbol)
        return {"leverage": 1}

    def set_isolated(self, symbol):
        self.margin_calls.append(symbol)
        return {"code": 200}

    def exchange_info(self):
        return {"symbols": [{"symbol": self.symbol, "filters": self.filters}]}

    def mark_price(self, _symbol):
        return {"markPrice": self.mark}

    def place_market_order(self, **kwargs):
        self.place_calls.append(kwargs)
        return {"status": "FILLED", "executedQty": kwargs["quantity"],
                "avgPrice": self.mark, "orderId": len(self.place_calls)}


class B8CanaryNoOrderBeforeGuardsTests(unittest.TestCase):
    def _execution(self, rest):
        from b8realtime.demo_orders import BinanceDemoExecution
        from b8realtime.risk import RiskEngine
        from tests.test_b8_realtime_shadow_demo import (FakeKillSwitch, FakeUserStream,
                                                         FlatReconciler)
        kill = FakeKillSwitch()
        execution = BinanceDemoExecution(
            rest, FakeUserStream(), FlatReconciler(), RiskEngine(kill), kill)
        return execution, kill

    def test_no_order_is_sent_when_minimum_exceeds_hard_cap(self):
        from b8realtime.risk import RiskError
        rest = _CanaryRest("BTCUSDT", "0.0001", "0.0001", "50", "65685")
        execution, kill = self._execution(rest)
        with patch.dict(os.environ, {"DEMO_ORDER_CONFIRMATION": "TESTNET_ONLY_NO_REAL_MONEY"}):
            with self.assertRaisesRegex(RiskError, "MINIMUM_NOTIONAL_EXCEEDS_HARD_CAP"):
                execution.run_canary(run_id="halt-repro", armed=True, symbol="BTCUSDT")
        self.assertEqual(rest.place_calls, [])          # ninguna orden salió
        self.assertEqual(execution.orders, {})           # ningún clientOrderId armado
        self.assertFalse(execution.opening_submitted)
        self.assertFalse(kill.active)                    # el halt no armó el kill switch

    def test_ethusdt_canary_opens_and_closes_reduce_only_under_cap(self):
        from decimal import Decimal
        rest = _CanaryRest("ETHUSDT", "0.001", "0.001", "20", "1923")
        execution, kill = self._execution(rest)
        with patch.dict(os.environ, {"DEMO_ORDER_CONFIRMATION": "TESTNET_ONLY_NO_REAL_MONEY"}):
            result = execution.run_canary(run_id="eth-canary", armed=True, symbol="ETHUSDT")
        self.assertEqual(result["state"], "COMPLETE")
        self.assertEqual(result["symbol"], "ETHUSDT")
        self.assertEqual(len(rest.place_calls), 2)
        self.assertEqual({call["symbol"] for call in rest.place_calls}, {"ETHUSDT"})
        self.assertFalse(rest.place_calls[0]["reduce_only"])
        self.assertTrue(rest.place_calls[1]["reduce_only"])
        self.assertEqual(rest.leverage_calls, ["ETHUSDT"])
        self.assertEqual(rest.margin_calls, ["ETHUSDT"])
        self.assertLessEqual(Decimal(result["notional"]), Decimal("25"))
        self.assertFalse(kill.active)

    def test_unapproved_symbol_is_rejected_before_any_request(self):
        from b8realtime.demo_orders import DemoExecutionError
        rest = _CanaryRest("DOGEUSDT", "1", "1", "5", "0.1")
        execution, _ = self._execution(rest)
        with patch.dict(os.environ, {"DEMO_ORDER_CONFIRMATION": "TESTNET_ONLY_NO_REAL_MONEY"}):
            with self.assertRaisesRegex(DemoExecutionError, "unapproved Demo canary symbol"):
                execution.run_canary(run_id="bad-symbol", armed=True, symbol="DOGEUSDT")
        self.assertEqual(rest.place_calls, [])
        self.assertEqual(rest.leverage_calls, [])


class B8CanaryHaltEvidenceTests(unittest.TestCase):
    def test_preflight_halt_history_preserved(self):
        evidence = json.loads(EVIDENCE_PATH.read_text(encoding="utf-8"))
        canary = evidence["canary"]
        self.assertEqual(canary["symbol"], "ETHUSDT")
        halts = canary["preflight_halts"]
        self.assertEqual(len(halts), 1)
        halt = halts[0]
        self.assertEqual(halt["exception"], "RiskError")
        self.assertEqual(halt["reason_code"], "MINIMUM_NOTIONAL_EXCEEDS_HARD_CAP")
        self.assertEqual(halt["orders_submitted"], 0)
        self.assertEqual(halt["client_order_ids_generated"], 0)
        # el halt de preflight NO consumió el intento; el consumo posterior
        # (execution_halt) sí, y queda registrado con attempts_started=1
        self.assertFalse(halt["slot_consumed"])
        self.assertEqual(canary["attempts_started"], 1)
        self.assertFalse(canary["rerun_allowed"])


class _FailingStream:
    """Stream que muere tras la apertura: reproduce el halt del 2026-07-23."""
    healthy = True

    def __init__(self):
        self.wait_calls = []

    def order_update(self, _client_order_id):
        return None

    def wait_for_order(self, client_order_id, **_kwargs):
        from b8realtime.demo_user_stream import DemoUserStreamError
        self.wait_calls.append(client_order_id)
        raise DemoUserStreamError("Demo user stream receive failed: WebSocketTimeoutException")


class _SequencedReconciler:
    """Devuelve resultados en secuencia: flat inicial -> residual -> flat final."""

    def __init__(self, results):
        self.results = list(results)
        self.calls = []

    def reconcile(self, *, require_flat=False):
        self.calls.append(require_flat)
        return self.results.pop(0)


def _recon(flat: bool, eth: str):
    from b8realtime.demo_reconcile import ReconciliationResult
    return ReconciliationResult(
        "PASS", {"BTCUSDT": "0", "ETHUSDT": eth}, (), flat,
        "REST_RECONCILED" if flat else "NON_FLAT_OR_OPEN_ORDERS")


class _RecoveryRest(_CanaryRest):
    """Apertura ACK (NEW) sin evento de stream; cierre FILLED; query REST FILLED."""

    def __init__(self):
        super().__init__("ETHUSDT", "0.001", "0.001", "20", "1923")
        self.query_calls = []

    def place_market_order(self, **kwargs):
        self.place_calls.append(kwargs)
        if kwargs["reduce_only"]:
            return {"status": "FILLED", "executedQty": kwargs["quantity"],
                    "avgPrice": self.mark, "orderId": len(self.place_calls)}
        return {"status": "NEW", "executedQty": "0",
                "orderId": len(self.place_calls)}

    def query_order(self, symbol, client_order_id):
        self.query_calls.append((symbol, client_order_id))
        return {"status": "FILLED", "executedQty": "0.011",
                "avgPrice": self.mark, "orderId": 11}


class B8StreamLossRecoveryTests(unittest.TestCase):
    """Fix B8.5: pérdida del user stream tras apertura confirmada -> fail-closed."""

    def _execution(self, rest, reconciler, marker=None):
        from b8realtime.demo_orders import BinanceDemoExecution
        from b8realtime.risk import RiskEngine
        from tests.test_b8_realtime_shadow_demo import FakeKillSwitch
        kill = FakeKillSwitch()
        stream = _FailingStream()
        execution = BinanceDemoExecution(
            rest, stream, reconciler, RiskEngine(kill), kill,
            consumed_marker=marker)
        return execution, kill, stream

    def test_stream_loss_after_fill_recovers_via_rest_and_closes_reduce_only(self):
        rest = _RecoveryRest()
        reconciler = _SequencedReconciler([
            _recon(True, "0"),        # precondición inicial require_flat
            _recon(False, "0.011"),   # reconciliación de recuperación: residual
            _recon(True, "0"),        # final tras cierre reduceOnly
        ])
        execution, kill, stream = self._execution(rest, reconciler)
        with patch.dict(os.environ, {"DEMO_ORDER_CONFIRMATION": "TESTNET_ONLY_NO_REAL_MONEY"}):
            result = execution.run_canary(run_id="stream-loss", armed=True, symbol="ETHUSDT")
        # (1) no-resend: exactamente una apertura y un cierre
        openings = [c for c in rest.place_calls if not c["reduce_only"]]
        closings = [c for c in rest.place_calls if c["reduce_only"]]
        self.assertEqual(len(openings), 1)
        self.assertEqual(len(closings), 1)
        # (2) reconciliación REST por clientOrderId de la apertura
        self.assertEqual(len(rest.query_calls), 1)
        self.assertEqual(rest.query_calls[0][0], "ETHUSDT")
        self.assertEqual(rest.query_calls[0][1], openings[0]["client_order_id"])
        # (3)(4) reconcilió position risk y detectó exposición residual
        self.assertIn(False, reconciler.calls)  # reconcile(require_flat=False)
        # (5) kill switch activado por exposición residual sin stream
        self.assertTrue(kill.active)
        self.assertEqual(kill.reason, "USER_STREAM_LOST_WITH_EXPOSURE")
        # (6) el único paso posterior fue el cierre reduceOnly del mismo intento
        self.assertTrue(result["user_stream_lost"])
        self.assertEqual(result["state"], "COMPLETE")
        self.assertEqual(result["closing_state"], "CLOSED")
        self.assertTrue(result["final_reconciliation"]["flat"])

    def test_second_canary_is_rejected_when_slot_consumed(self):
        rest = _RecoveryRest()
        with tempfile.TemporaryDirectory() as temp:
            marker = Path(temp) / "demo_canary.consumed.json"
            marker.write_text('{"attempts_started": 1, "rerun_allowed": false}',
                              encoding="utf-8")
            execution, _, _ = self._execution(rest, _SequencedReconciler([]), marker)
            from b8realtime.demo_orders import DemoExecutionError
            with patch.dict(os.environ, {"DEMO_ORDER_CONFIRMATION": "TESTNET_ONLY_NO_REAL_MONEY"}):
                with self.assertRaisesRegex(DemoExecutionError, "already consumed"):
                    execution.run_canary(run_id="second-attempt", armed=True, symbol="ETHUSDT")
        self.assertEqual(rest.place_calls, [])   # ninguna request de orden
        self.assertEqual(rest.leverage_calls, [])

    def test_marker_persists_attempts_started_at_first_submission(self):
        rest = _RecoveryRest()
        reconciler = _SequencedReconciler([
            _recon(True, "0"), _recon(False, "0.011"), _recon(True, "0"),
        ])
        with tempfile.TemporaryDirectory() as temp:
            marker = Path(temp) / "demo_canary.consumed.json"
            execution, _, _ = self._execution(rest, reconciler, marker)
            with patch.dict(os.environ, {"DEMO_ORDER_CONFIRMATION": "TESTNET_ONLY_NO_REAL_MONEY"}):
                execution.run_canary(run_id="persist-check", armed=True, symbol="ETHUSDT")
            payload = json.loads(marker.read_text(encoding="utf-8"))
            self.assertEqual(payload["attempts_started"], 1)
            self.assertFalse(payload["rerun_allowed"])
            self.assertEqual(payload["symbol"], "ETHUSDT")
            self.assertTrue(payload["opening_client_order_id"].startswith("b8-op-"))

    def test_local_consumed_marker_matches_consumed_attempt(self):
        marker = REPO_ROOT / "data" / "track_b" / "b8realtime" / "runs" / "demo_canary.consumed.json"
        if not marker.is_file():
            self.skipTest("local consumed marker not present (external data)")
        payload = json.loads(marker.read_text(encoding="utf-8"))
        self.assertEqual(payload["run_id"], "b8-shadow-20260723T070506Z")
        self.assertEqual(payload["attempts_started"], 1)
        self.assertFalse(payload["rerun_allowed"])
        self.assertEqual(payload["opening_client_order_id"], "b8-op-fb180bb4b0087c4c29d8")


if __name__ == "__main__":
    unittest.main()
