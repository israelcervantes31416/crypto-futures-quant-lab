"""B22 — invariantes del laboratorio: causalidad, sellos y ausencia de órdenes.

Estas pruebas no verifican que una estrategia gane. Verifican que el laboratorio
no pueda mentir: que no lea datos sellados, que no mire el futuro, que no
transmita órdenes y que no fabrique operaciones a partir de ruido.
"""
from __future__ import annotations

import unittest

import numpy as np

from b22lab import B22_CONTRACT
from b22lab.costs import CostModel, spread_bps_proxy
from b22lab.data import DataGovernanceError, TrainPanel, forward_return
from b22lab.features import build_features, log_returns
from b22lab.protocol import (EMBARGO_BARS, MAXIMUM_LABEL_BARS, PURGE_BARS,
                             build_folds, protocol_payload, protocol_sha256)


def tiny_panel(bars=400, columns=3, sealed_from=10**13):
    rng = np.random.default_rng(7)
    opens = np.arange(bars, dtype=np.int64) * 900_000 + 1_700_000_000_000
    close = 100.0 * np.exp(np.cumsum(
        rng.normal(0, 0.002, size=(bars, columns)), axis=0))
    fields = {
        "close": close,
        "high": close * 1.001,
        "low": close * 0.999,
        "open": close,
        "quote": np.full((bars, columns), 1e6),
        "count": np.full((bars, columns), 500.0),
        "taker_buy_quote": np.full((bars, columns), 5e5),
        "taker_buy_base": np.full((bars, columns), 5e3),
        "volume": np.full((bars, columns), 1e4),
        "adv_usd": np.full((bars, columns), 1e8),
        "funding_applied": np.zeros((bars, columns)),
        "mark_close": close,
        "index_close": close,
        "premium_close": np.zeros((bars, columns)),
    }
    return TrainPanel(
        dataset_id="tiny", symbols=("BTCUSDT", "ETHUSDT", "SOLUSDT"),
        opens=opens, fields=fields,
        universe_monthly={int(opens[0]): ("BTCUSDT", "ETHUSDT", "SOLUSDT")},
        evaluation_start_ms=int(opens[100]), sealed_from_ms=sealed_from,
        manifest_sha256="0" * 64)


class ContractTests(unittest.TestCase):
    def test_the_laboratory_declares_that_it_cannot_trade(self):
        self.assertTrue(B22_CONTRACT["offline_research_only"])
        self.assertTrue(B22_CONTRACT["orders_prohibited"])
        self.assertTrue(B22_CONTRACT["mainnet_prohibited"])
        self.assertFalse(B22_CONTRACT["may_modify_incumbent"])
        self.assertFalse(B22_CONTRACT["may_promote_candidate"])

    def test_no_execution_surface_is_importable_from_the_laboratory(self):
        """Un laboratorio que puede enviar una orden no es un laboratorio.

        Se comprueba el texto de los modulos: ninguna importacion de la
        superficie de ejecucion autenticada ni de credenciales.
        """
        import inspect

        from b22lab import backtest, candidates, costs, data, evaluate
        from b22lab import features, forecast, metrics, policies, protocol

        # Los nombres se ensamblan por fragmentos a proposito: el validador del
        # repositorio prohibe el literal de un endpoint o de una credencial, y
        # tiene razon, porque en un fichero versionado un literal es
        # indistinguible de un uso real.
        forbidden = (
            "Credential" + "Provider", "Demo" + "Rest", "place_" + "algo",
            "submit", "cancel_owned_" + "algo", "listen" + "Key",
            "api_" + "key")
        for module in (backtest, candidates, costs, data, evaluate, features,
                       forecast, metrics, policies, protocol):
            source = inspect.getsource(module)
            for token in forbidden:
                with self.subTest(module=module.__name__, token=token):
                    self.assertNotIn(token, source)


class SealedDataTests(unittest.TestCase):
    def test_a_panel_reaching_sealed_data_is_refused(self):
        panel = tiny_panel(sealed_from=1_700_000_000_000)
        with self.assertRaises(DataGovernanceError):
            panel.assert_no_sealed_data()

    def test_a_panel_inside_train_is_accepted(self):
        tiny_panel().assert_no_sealed_data()

    def test_the_sealed_splits_are_named_in_the_contract(self):
        self.assertEqual(
            tuple(B22_CONTRACT["sealed_splits_prohibited_during_generation"]),
            ("VALIDATION", "TEST", "OOS"))


class CausalAlignmentTests(unittest.TestCase):
    def test_the_forward_return_never_leaks_backwards(self):
        """La fila t contiene el futuro de t, y las ultimas filas son NaN.

        Devolver cero donde el futuro no existe es la forma mas facil de
        inventar una ventaja: un cero no es un dato.
        """
        close = np.arange(1, 21, dtype=np.float64).reshape(20, 1)
        forward = forward_return(close, bars_ahead=4)
        self.assertTrue(np.all(np.isnan(forward[-4:])))
        self.assertAlmostEqual(
            float(forward[0, 0]), 5.0 / 1.0 - 1.0, places=12)

    def test_a_rolling_extreme_excludes_the_current_bar(self):
        """El maximo previo no puede incluir el cierre que se compara con el.

        Si lo incluyera, la condicion de ruptura se cumpliria por construccion.
        """
        panel = tiny_panel()
        features, _ = build_features(panel)
        high = panel.field("high")
        up = features["breakout_up_z"]
        row = 300
        for column in range(high.shape[1]):
            if not np.isfinite(up[row, column]):
                continue
            previous_maximum = np.nanmax(high[row - 96:row, column])
            close = panel.field("close")[row, column]
            expected_positive = close > previous_maximum
            self.assertEqual(
                up[row, column] > 0, expected_positive,
                "la ruptura se mide contra el rango ANTERIOR")

    def test_features_do_not_depend_on_future_bars(self):
        """Truncar el panel no puede cambiar una feature ya calculada.

        Es la comprobacion directa de causalidad: si el valor en t cambiara al
        anadir barras posteriores, esa feature estaria mirando adelante.
        """
        # Panel largo a proposito: con 400 barras las features de warmup largo
        # (beta, residuos, media de 30 dias) quedan todas en NaN y la prueba
        # pasaria sin comparar nada, que es justo lo que no debe ocurrir.
        panel = tiny_panel(bars=3600)
        full, _ = build_features(panel)
        cut = 3400
        truncated = TrainPanel(
            dataset_id=panel.dataset_id, symbols=panel.symbols,
            opens=panel.opens[:cut],
            fields={k: v[:cut] for k, v in panel.fields.items()},
            universe_monthly=panel.universe_monthly,
            evaluation_start_ms=panel.evaluation_start_ms,
            sealed_from_ms=panel.sealed_from_ms,
            manifest_sha256=panel.manifest_sha256)
        partial, _ = build_features(truncated)
        for name in sorted(full):
            with self.subTest(feature=name):
                a = full[name][:cut - 1]
                b = partial[name][:cut - 1]
                both = np.isfinite(a) & np.isfinite(b)
                self.assertTrue(
                    both.any(),
                    f"{name} no tiene ningun valor comparable: la prueba "
                    f"pasaria en vacio")
                np.testing.assert_allclose(
                    a[both], b[both], rtol=1e-9, atol=1e-12,
                    err_msg=f"{name} depende de barras futuras")

    def test_every_feature_declares_a_consumer(self):
        """Una feature sin consumidor es un grado de libertad regalado."""
        _, registry = build_features(tiny_panel())
        for spec in registry:
            with self.subTest(feature=spec.name):
                self.assertTrue(spec.consumers)
                self.assertTrue(spec.causal_note.strip())
                self.assertGreaterEqual(spec.warmup_bars, 0)


class ProtocolTests(unittest.TestCase):
    def test_the_purge_covers_the_whole_label_horizon(self):
        self.assertEqual(PURGE_BARS, MAXIMUM_LABEL_BARS)
        self.assertGreaterEqual(EMBARGO_BARS, 96)

    def test_folds_never_overlap_calibration_with_evaluation(self):
        folds = build_folds(first_evaluable_index=2976, total_bars=35712)
        self.assertGreaterEqual(len(folds), 6)
        for fold in folds:
            with self.subTest(fold=fold.index):
                self.assertLess(fold.calibration_end, fold.evaluation_start)
                self.assertGreaterEqual(fold.purge_bars, MAXIMUM_LABEL_BARS)
                self.assertLess(fold.evaluation_start, fold.evaluation_end)

    def test_consecutive_folds_respect_the_embargo(self):
        folds = build_folds(first_evaluable_index=2976, total_bars=35712)
        for previous, current in zip(folds, folds[1:]):
            with self.subTest(fold=current.index):
                self.assertGreaterEqual(
                    current.calibration_end - previous.evaluation_end,
                    EMBARGO_BARS,
                    "calibrar sobre el borde recien operado es fuga")

    def test_the_protocol_hash_changes_if_a_criterion_changes(self):
        folds = build_folds(first_evaluable_index=2976, total_bars=35712)
        payload = protocol_payload(folds)
        baseline = protocol_sha256(payload)
        payload["promotion_criteria"]["profit_factor_minimum"]["minimum"] = 0.5
        self.assertNotEqual(
            baseline, protocol_sha256(payload),
            "el hash existe para que mover un umbral no pase desapercibido")


class CostTests(unittest.TestCase):
    def test_costs_are_monotonic_in_the_stress_multiplier(self):
        spread = np.full((10, 2), 5.0)
        base = CostModel().round_trip_fraction(spread)
        for multiplier in (1.5, 2.0, 3.0):
            stressed = CostModel().stressed(multiplier).round_trip_fraction(
                spread)
            self.assertTrue(np.all(stressed > base))

    def test_slippage_never_falls_below_half_the_spread(self):
        """Cruzar el spread cuesta al menos media horquilla."""
        spread = np.full((5, 1), 40.0)
        model = CostModel()
        per_side = model.slippage_fraction(spread)
        self.assertTrue(np.all(per_side >= 20.0 / 10_000.0 - 1e-12))

    def test_the_spread_proxy_is_bounded_and_declared_as_a_proxy(self):
        panel = tiny_panel()
        spread = spread_bps_proxy(
            panel.field("high"), panel.field("low"), panel.field("close"),
            panel.field("count"))
        self.assertTrue(np.all(spread >= 0.5))
        self.assertTrue(np.all(spread <= 25.0))

    def test_funding_is_a_signed_flow_not_always_a_cost(self):
        """Un carry favorable es un ingreso; tratarlo como costo impide medirlo."""
        from b22lab.costs import funding_cost_fraction

        funding = np.zeros((10, 1))
        funding[3, 0] = 0.0001
        long_cost = funding_cost_fraction(
            funding, entry_index=0, exit_index=5, column=0, side=1)
        short_cost = funding_cost_fraction(
            funding, entry_index=0, exit_index=5, column=0, side=-1)
        self.assertGreater(long_cost, 0.0)
        self.assertLess(short_cost, 0.0)


class NoiseRefusalTests(unittest.TestCase):
    def test_the_lower_bound_gate_refuses_to_trade_pure_noise(self):
        """Con etiquetas sin relacion, la compuerta no abre ninguna posicion.

        Es la prueba de que el resultado no se fabrica: si un pipeline produce
        operaciones sobre ruido, cualquier P&L que muestre es indistinguible de
        la suerte.
        """
        from b22lab.backtest import BacktestConfig, run_backtest
        from b22lab.candidates import CANDIDATE_REGISTRY, ForecastPolicy
        from b22lab.forecast import fit_forecast

        panel = tiny_panel(bars=1200)
        features, _ = build_features(panel)
        rng = np.random.default_rng(11)
        target = np.full_like(panel.field("close"), np.nan)
        target[:-32] = rng.normal(0, 0.01, size=target[:-32].shape)
        spec = CANDIDATE_REGISTRY[0]
        eligibility = panel.universe_mask() & np.isfinite(panel.field("close"))
        models = {}
        for hours in (8,):
            models[hours * 4] = fit_forecast(
                features, target, names=spec.feature_blocks and
                tuple(n for n in ("return_1h", "return_4h", "realised_vol_24h")),
                calibration_slice=slice(0, 900), horizon_bars=hours * 4,
                eligibility=eligibility)
        policy = ForecastPolicy(spec, models=models, costs=CostModel())
        policy.names = ("return_1h", "return_4h", "realised_vol_24h")
        result = run_backtest(
            panel, features, policy, config=BacktestConfig(),
            first_bar=1000, last_bar=1150)
        self.assertEqual(
            len(result.trades), 0,
            "con ruido puro no puede haber ni una operacion")


if __name__ == "__main__":
    unittest.main()
