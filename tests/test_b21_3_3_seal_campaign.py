"""B21.3.3 — sellar la campaña sólo sobre una cuenta verificadamente limpia.

Sellar es el acto que decide dónde empieza la campaña natural, y por tanto qué
pérdidas cuentan como suyas. B21.3.2 fijó el baseline ANTES de los probes y por
eso la pérdida técnica se atribuía a una estrategia que no había operado.

Dos exigencias, y las dos se comprueban aquí:

* se sella con el equity REAL observado contra el exchange en ese momento, no
  con una cifra recordada;
* se rechaza si la cuenta no está limpia. Sellar sobre una posición viva fijaría
  el baseline encima de ella y volvería a mezclar lo técnico con lo natural.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from b21_3bot.runtime import Runtime

EQUITY_AFTER_PROBE = 4996.30112853
PROBE_NET = -1.34702063


class _Rest:
    base_url = "https://demo-fapi.binance.com"

    def __init__(self, *, equity=EQUITY_AFTER_PROBE, positions=(),
                 orders=(), algos=()):
        self._equity = equity
        self._positions = list(positions)
        self._orders = list(orders)
        self._algos = list(algos)

    def account(self):
        return {"totalMarginBalance": f"{self._equity:.8f}"}

    def positions(self, *_a, **_k):
        return list(self._positions)

    def open_orders(self, symbol=None):
        return list(self._orders)

    def open_algo_orders(self, symbol=None):
        return list(self._algos)


class _Adapter:
    def __init__(self, rest):
        self.rest = rest
        self.entries_blocked_reason = None
        self.symbols = ("BTCUSDT", "ETHUSDT")


def runtime_with(rest, root: Path):
    runtime = Runtime(mode="DEMO", root=root, now_ms=lambda: 1785200000000)
    runtime.adapter = _Adapter(rest)
    runtime.bootstrap = lambda: None
    return runtime


class SealRefusalTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def test_a_live_position_refuses_the_seal(self):
        rest = _Rest(positions=[
            {"symbol": "BTCUSDT", "positionAmt": "0.002"}])
        runtime = runtime_with(rest, self.root)
        result = runtime.seal_campaign(campaign_id="c1")
        self.assertEqual(result["status"], "REFUSED")
        self.assertEqual(result["reason"], "ACCOUNT_NOT_FLAT")
        self.assertIsNone(
            runtime.campaign_boundary,
            "una frontera sellada sobre una posicion viva no vale nada")

    def test_an_open_order_refuses_the_seal(self):
        rest = _Rest(orders=[{"symbol": "BTCUSDT", "clientOrderId": "x"}])
        runtime = runtime_with(rest, self.root)
        self.assertEqual(runtime.seal_campaign()["status"], "REFUSED")

    def test_an_open_algo_refuses_the_seal(self):
        rest = _Rest(algos=[{"symbol": "BTCUSDT", "clientAlgoId": "b21-3-x"}])
        runtime = runtime_with(rest, self.root)
        self.assertEqual(runtime.seal_campaign()["status"], "REFUSED")

    def test_a_refusal_is_journalled_with_its_checks(self):
        rest = _Rest(positions=[
            {"symbol": "BTCUSDT", "positionAmt": "0.002"}])
        runtime = runtime_with(rest, self.root)
        runtime.seal_campaign()
        gates = [
            record for record in runtime.journal.records()
            if record["kind"] == "GATE"
            and record["payload"].get("reason") == "ACCOUNT_NOT_FLAT"]
        self.assertTrue(gates, "un rechazo tiene que dejar rastro")
        self.assertIn("checks", gates[-1]["payload"])


class SealSuccessTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.runtime = runtime_with(_Rest(), self.root)

    def test_a_clean_account_seals_at_the_real_equity(self):
        result = self.runtime.seal_campaign(
            campaign_id="b21-3-3-campaign-1", after_probe="hold-probe-1")
        self.assertEqual(result["status"], "PASS")
        self.assertAlmostEqual(
            self.runtime.campaign_boundary.baseline_equity,
            EQUITY_AFTER_PROBE, places=8,
            msg="el baseline es lo que el exchange dice ahora")

    def test_the_strategy_starts_provably_at_zero(self):
        result = self.runtime.seal_campaign(campaign_id="c1")
        zero = result["strategy_zero_state"]
        self.assertTrue(zero["strategy_starts_at_zero"])
        self.assertEqual(zero["closed_trades"], 0)
        self.assertAlmostEqual(zero["net_pnl"], 0.0, places=12)
        self.assertEqual(zero["consecutive_losses"], 0)

    def test_the_technical_history_is_preserved_not_erased(self):
        from b21_3bot.telemetry import OpenTrade

        probe = OpenTrade(
            trade_id="hold-probe-1", signal_event_id="s",
            decision_id="B21-3-2-HOLDPROBE-1", symbol="BTCUSDT", side="LONG",
            engine="B21_3_2_TECHNICAL_PROBE",
            entry_regime="TECHNICAL_HOLD_PROBE", entry_time_ms=1785190000000,
            entry_price=100.0, quantity=1.0, initial_risk_usdt=1.0,
            leverage_level=1, leverage=2, risk_fraction=0.0,
            maximum_notional_fraction=0.0, initial_margin_usdt=10.0)
        self.runtime.technical_ledger.open_trade(probe)
        self.runtime.technical_ledger.close_trade(
            "BTCUSDT", exit_time_ms=1785190600000,
            exit_price=100.0 + PROBE_NET, exit_regime="TECHNICAL_HOLD_PROBE",
            exit_reason="TECHNICAL_PROBE_CLOSE", fees=0.0)
        before = self.runtime.technical_net_pnl()
        result = self.runtime.seal_campaign(campaign_id="c1")
        self.assertAlmostEqual(
            self.runtime.technical_net_pnl(), before, places=12,
            msg="sellar no borra la historia tecnica, la deja fuera")
        self.assertAlmostEqual(
            result["technical_net_before_boundary"], before, places=12)

    def test_the_boundary_survives_a_restart(self):
        self.runtime.seal_campaign(campaign_id="b21-3-3-campaign-1")
        restarted = Runtime(
            mode="DEMO", root=self.root, now_ms=lambda: 1785200600000)
        restarted._restore_checkpoint(restarted.checkpoint.load())
        self.assertIsNotNone(restarted.campaign_boundary)
        self.assertEqual(
            restarted.campaign_boundary.campaign_id, "b21-3-3-campaign-1")
        self.assertAlmostEqual(
            restarted.campaign_boundary.baseline_equity, EQUITY_AFTER_PROBE,
            places=8)

    def test_the_seal_is_journalled(self):
        self.runtime.seal_campaign(campaign_id="c1")
        sealed = [
            record for record in self.runtime.journal.records()
            if record["kind"] == "CAMPAIGN_BOUNDARY"]
        self.assertTrue(sealed, "el acto de sellar es un hecho durable")

    def test_resealing_supersedes_instead_of_being_discarded(self):
        """Un segundo sellado es un hecho nuevo, no un duplicado a descartar.

        Con el identificador derivado solo del campaign_id, un re-sellado con
        datos corregidos se descartaba por repetido: el checkpoint guardaba la
        frontera buena y el journal -- que es la autoridad -- conservaba la
        vieja. Dos fuentes discrepando sobre que perdidas pertenecen a la
        campana es exactamente lo que esta mision existe para impedir.
        """
        self.runtime.seal_campaign(campaign_id="c1")
        self.runtime.now_ms = lambda: 1785200600000
        self.runtime.seal_campaign(
            campaign_id="c1", probe_net_before=PROBE_NET,
            probe_net_source="informe-de-migracion")
        sealed = [
            record for record in self.runtime.journal.records()
            if record["kind"] == "CAMPAIGN_BOUNDARY"]
        self.assertEqual(
            len(sealed), 2, "el segundo sellado tiene que quedar registrado")
        last = sealed[-1]["payload"]
        self.assertAlmostEqual(
            last["probe_net_before_boundary"], PROBE_NET, places=8)
        self.assertEqual(last["probe_net_source"], "informe-de-migracion")
        self.assertAlmostEqual(
            self.runtime.campaign_boundary.probe_net_before_boundary,
            PROBE_NET, places=8,
            msg="journal y estado en memoria tienen que decir lo mismo")


if __name__ == "__main__":
    unittest.main()
