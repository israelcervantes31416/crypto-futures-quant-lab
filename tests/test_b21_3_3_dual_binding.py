"""B21.3.3 — la reconciliación dual tiene que ser VINCULANTE, no informativa.

Auditando mi propio cableado encontré que un FAIL del lado estrategia se
proyectaba en el status y se journalizaba, pero **no bloqueaba entradas**. El
bloqueo real dependía sólo de ``accounting_pass``, que es la comprobación
heredada de B21.3.2 y que:

* pasa incondicionalmente mientras haya cualquier posición abierta;
* usa una tolerancia de 0.05 USDT, cinco veces la de atribución;
* compara contra ``ledger.initial_equity``, no contra el baseline de campaña.

Es decir: la contaminación exacta de B21.3.2 -- probe acreditado a la estrategia
con cero órdenes naturales -- habría vuelto a pasar con las entradas abiertas.
Una reconciliación que detecta y deja seguir no es una reconciliación.
"""
from __future__ import annotations

import unittest

from b21_3bot.accounting import (
    ACCOUNTING_ATTRIBUTION_FAILURE, RECONCILIATION_LATCH_REASONS,
    AccountAttributionLedger, CampaignBoundary, dual_reconciliation)

BASELINE = 4997.64814916
EQUITY_AFTER_PROBE = 4996.30112853
PROBE_NET = -1.34702063


def account_report(*, buckets, equity):
    ledger = AccountAttributionLedger(baseline_equity=BASELINE)
    for bucket, amount in buckets:
        ledger.attribute(bucket, amount, reason="prueba")
    return ledger.reconcile(exchange_equity=equity)


class DualFailureIsBindingTests(unittest.TestCase):
    """El motivo de bloqueo por atribución existe y es desbloqueable en foco."""

    def test_the_blocking_reason_exists_and_names_attribution(self):
        self.assertEqual(
            ACCOUNTING_ATTRIBUTION_FAILURE, "ACCOUNTING_ATTRIBUTION_FAILURE")

    def test_it_is_focally_unlatchable_and_nothing_else_is(self):
        self.assertIn(
            ACCOUNTING_ATTRIBUTION_FAILURE, RECONCILIATION_LATCH_REASONS,
            "se recupera con las mismas precondiciones que exigen "
            "strategy_attribution_pass, asi que puede levantarse en foco")
        for lethal in ("DRAWDOWN_KILL", "DAILY_LOSS_KILL", "KILL_SWITCH",
                       "PROTECTION_FAILURE", "RESIZE_UNCONFIRMED"):
            self.assertNotIn(lethal, RECONCILIATION_LATCH_REASONS)

    def test_the_contamination_produces_a_dual_failure(self):
        report = account_report(
            buckets=[("NATURAL_STRATEGY", PROBE_NET)],
            equity=EQUITY_AFTER_PROBE)
        dual = dual_reconciliation(
            account_report=report, strategy_net=PROBE_NET,
            strategy_closed_trades=1, natural_orders=0, natural_fills=0)
        self.assertEqual(dual["status"], "FAIL")
        self.assertEqual(
            dual["account"]["status"], "PASS",
            "la cuenta cuadra: es precisamente por eso que hace falta el "
            "lado estrategia, porque una PASS de cuenta lo tapaba")

    def test_the_legacy_check_would_have_let_it_pass(self):
        """Documenta por qué ``accounting_pass`` no basta como guardia.

        Con una posición abierta la comprobación heredada pasa sin mirar nada,
        y su tolerancia es cinco veces mayor que la de atribución.
        """
        open_positions = 1
        legacy_pass = bool(open_positions) or abs(PROBE_NET) <= 0.05
        self.assertTrue(
            legacy_pass, "esto es el defecto, no el comportamiento deseado")
        self.assertGreater(0.05, 0.01, "tolerancia heredada mas laxa")


class ReadOnlyRest:
    """REST de sólo lectura: cualquier superficie de órdenes es un fallo."""

    base_url = "https://demo-fapi.binance.com"

    def __init__(self, *, equity, positions=()):
        self._equity = float(equity)
        self._positions = list(positions)
        self.calls: list[str] = []

    def account(self):
        self.calls.append("account")
        return {
            "totalMarginBalance": f"{self._equity:.8f}",
            "totalWalletBalance": f"{self._equity:.8f}",
            "availableBalance": f"{self._equity:.8f}",
        }

    def positions(self):
        self.calls.append("positions")
        return list(self._positions)

    def open_orders(self):
        self.calls.append("open_orders")
        return []

    def open_algo_orders(self):
        self.calls.append("open_algo_orders")
        return []

    def __getattr__(self, name):
        raise AssertionError(f"esta prueba no transmite ordenes ({name})")


class RecordingOwner:
    def __init__(self):
        self.renewals = 0

    def renew(self, result):
        self.renewals += 1
        return None


class RuntimeBlocksOnDualFailureTests(unittest.TestCase):
    """FAIL dual ⇒ entradas bloqueadas de verdad, por la ruta real."""

    def _runtime(self, root, *, contaminate: bool):
        """Reproduce fielmente el estado de B21.3.2.

        La clave es que la comprobación heredada CUADRA: la variación de equity
        del exchange y el P&L local del ledger coinciden al céntimo, porque la
        pérdida del probe está dentro del ledger de estrategia. Con eso, el
        único mecanismo capaz de ver el problema es la pregunta del lado
        estrategia: ¿de dónde salió ese P&L si no hubo ni una orden natural?
        """
        from tests.test_b21_3_1_lifecycle_recovery import (
            SLOT_1615, make_runtime)
        from tests.test_b21_3_3_runtime_wiring import probe_trade

        runtime, _ = make_runtime(root, SLOT_1615)
        runtime.adapter.rest = ReadOnlyRest(equity=EQUITY_AFTER_PROBE)
        runtime.owner = RecordingOwner()
        runtime.last_reconcile_ms = 0
        runtime.attribution.baseline_equity = BASELINE
        runtime.ledger.initial_equity = BASELINE
        runtime.ledger.peak_equity = BASELINE
        runtime.ledger.day_start_equity = BASELINE
        runtime.campaign_boundary = CampaignBoundary.seal(
            campaign_id="b21-3-3-binding", exchange_equity=BASELINE,
            now_ms=SLOT_1615, probe_net_before=0.0)
        if contaminate:
            # El defecto exacto de B21.3.2: el probe acreditado a la estrategia.
            # Se inyecta saltandose la guarda estructural a proposito, para
            # comprobar que la reconciliacion lo detiene aunque haya entrado.
            trade = probe_trade()
            runtime.ledger.open[trade.symbol] = trade
            exit_price = trade.entry_price + PROBE_NET / trade.quantity
            runtime.ledger.close_trade(
                trade.symbol, exit_time_ms=SLOT_1615 + 600_000,
                exit_price=exit_price, exit_regime="TECHNICAL_HOLD_PROBE",
                exit_reason="TECHNICAL_PROBE_CLOSE", fees=0.0)
            runtime.attribution.attribute(
                "NATURAL_STRATEGY", PROBE_NET,
                reason="contaminacion de B21.3.2")
        else:
            runtime.attribution.attribute(
                "TECHNICAL_PROBE", PROBE_NET, reason="probe tecnico")
        return runtime

    def test_the_legacy_check_reconciles_perfectly_in_this_scenario(self):
        """Fija que el escenario es el difícil, no uno cómodo.

        Si la comprobación heredada fallara aquí, este test no estaría probando
        que el veredicto dual sea vinculante: estaría probando otra cosa.
        """
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            runtime = self._runtime(Path(tmp), contaminate=True)
            runtime._reconcile()
            economics = runtime.account["economic_reconciliation"]
            self.assertAlmostEqual(
                economics["difference"], 0.0, places=6,
                msg="la contabilidad heredada cuadra al centimo")
            self.assertEqual(economics["strategy_status"], "FAIL")

    def test_contamination_blocks_entries_through_the_real_path(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            runtime = self._runtime(Path(tmp), contaminate=True)
            runtime._reconcile()
            self.assertEqual(
                runtime.risk.entries_blocked_reason,
                ACCOUNTING_ATTRIBUTION_FAILURE,
                "la ruta real tiene que cerrar entradas, no solo reportar")
            self.assertEqual(
                runtime.adapter.entries_blocked_reason,
                ACCOUNTING_ATTRIBUTION_FAILURE,
                "el adapter tambien: es quien rechaza transmitir")
            self.assertEqual(
                runtime.account["economic_reconciliation"]["status"], "FAIL")
            self.assertEqual(
                runtime.account["dual_reconciliation"]["account"]["status"],
                "PASS",
                "la cuenta cuadra; sin el lado estrategia esto habria pasado")
            self.assertEqual(
                runtime.owner.renewals, 0,
                "no se renueva el lease con la contabilidad contaminada")

    def test_a_clean_attribution_leaves_entries_open(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            runtime = self._runtime(Path(tmp), contaminate=False)
            runtime._reconcile()
            self.assertIsNone(
                runtime.risk.entries_blocked_reason,
                "la misma perdida atribuida al probe no bloquea nada")
            self.assertEqual(
                runtime.account["economic_reconciliation"]["status"], "PASS")
            self.assertEqual(runtime.owner.renewals, 1)

    def test_the_block_is_latched_and_journaled(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            runtime = self._runtime(Path(tmp), contaminate=True)
            runtime._reconcile()
            self.assertEqual(
                runtime.reconciliation_latch.latched_reason,
                ACCOUNTING_ATTRIBUTION_FAILURE,
                "un bloqueo que no queda enganchado se pierde al reiniciar")
            kinds = [
                record["payload"].get("action")
                for record in runtime.journal.records()
                if record["kind"] == "GATE"]
            self.assertIn("LATCH", kinds)

    def test_it_does_not_unlock_while_the_strategy_still_fails(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            runtime = self._runtime(Path(tmp), contaminate=True)
            base = runtime.now_ms()
            for step in range(4):
                # El reloj avanza como en produccion: si no, los identificadores
                # de journal se repetirian y el journal lo rechazaria.
                stamp = base + step * 20_000
                runtime.now_ms = lambda stamp=stamp: stamp
                runtime.last_reconcile_ms = 0
                runtime._reconcile()
            preconditions = runtime.account["reconciliation_unlock"]
            self.assertFalse(preconditions["strategy_attribution_pass"])
            self.assertEqual(
                preconditions["consecutive_pass"], 0,
                "un FAIL repetido no acumula racha")
            self.assertEqual(
                runtime.risk.entries_blocked_reason,
                ACCOUNTING_ATTRIBUTION_FAILURE,
                "sigue bloqueado mientras la contabilidad siga mal")


if __name__ == "__main__":
    unittest.main()


class BlockKindTests(unittest.TestCase):
    """Un arranque no es un problema de contabilidad.

    El estado decía ``ECONOMIC_CAMPAIGN_BLOCKED`` porque el proceso aún no había
    completado su primer ciclo de decisión. Las entradas sí estaban cerradas,
    así que el bloqueo era real; lo que era falso era el diagnóstico. Un estado
    que exagera se acaba ignorando igual que uno que esconde, y entonces el
    bloqueo que sí importa pasa desapercibido.
    """

    def test_an_accounting_failure_is_economic(self):
        from b21_3bot.accounting import is_economic_block

        self.assertTrue(is_economic_block(ACCOUNTING_ATTRIBUTION_FAILURE))
        self.assertTrue(is_economic_block("RECONCILIATION_FAILURE"))
        self.assertTrue(is_economic_block("DUAL_RECONCILIATION_FAIL"))
        self.assertTrue(is_economic_block("NO_CAMPAIGN_BOUNDARY"))

    def test_a_latched_economic_reason_is_still_economic(self):
        from b21_3bot.accounting import is_economic_block

        self.assertTrue(
            is_economic_block(f"LATCHED:{ACCOUNTING_ATTRIBUTION_FAILURE}"))

    def test_an_operational_degradation_is_not_economic(self):
        from b21_3bot.accounting import is_economic_block

        for reason in ("DEGRADED_NO_LIVE_DECISION_CYCLE",
                       "DEGRADED_UNIVERSE_INCOMPLETE", "PROTECTION_FAILURE",
                       "RESIZE_UNCONFIRMED", "DRAWDOWN_KILL"):
            with self.subTest(reason=reason):
                self.assertFalse(is_economic_block(reason))

    def test_the_runtime_labels_the_kind_of_block(self):
        import tempfile
        from pathlib import Path

        from b21_3bot.runtime import Runtime

        with tempfile.TemporaryDirectory() as tmp:
            runtime = Runtime(root=Path(tmp), now_ms=lambda: 1785200000000)
            runtime.campaign_boundary = CampaignBoundary.seal(
                campaign_id="c1", exchange_equity=BASELINE,
                now_ms=1785199000000)
            runtime.risk.entries_blocked_reason = (
                "DEGRADED_NO_LIVE_DECISION_CYCLE")
            state = runtime.economic_campaign_state()
            self.assertEqual(state["economic_campaign_state"], "BLOCKED")
            self.assertEqual(state["block_kind"], "OPERATIONAL")
            self.assertEqual(state["economic_block_reasons"], [])
            runtime.risk.entries_blocked_reason = (
                ACCOUNTING_ATTRIBUTION_FAILURE)
            economic = runtime.economic_campaign_state()
            self.assertEqual(economic["block_kind"], "ECONOMIC")
            self.assertIn(
                ACCOUNTING_ATTRIBUTION_FAILURE,
                economic["economic_block_reasons"])
