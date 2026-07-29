"""B22 — pronóstico multi-horizonte con incertidumbre, calibrado en el fold.

El defecto central del incumbent es que no pronostica: su "ventaja bruta" es un
z-score multiplicado por una constante. Este módulo sustituye eso por una
estimación de retorno futuro que puede estar equivocada de forma medible.

Deliberadamente simple, y por escrito: **ridge regression** sobre features
estandarizadas dentro del fold, más **cuantiles empíricos del residuo** para la
incertidumbre. No hay boosting, ni redes, ni RL. El criterio de complejidad del
protocolo obliga a que cada capa se pague, así que la línea base tiene que ser lo
más simple que pueda funcionar; si el ridge no encuentra señal, un modelo con más
capacidad encontrará sobre todo ruido, y lo hará de forma más convincente.

Todo se calibra con datos que terminan antes del inicio de la evaluación, con la
purga del protocolo en medio. La estandarización también: usar la media y la
desviación del conjunto completo es fuga, silenciosa pero fuga.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

BARS_PER_HOUR = 4

#: Horizontes candidatos, en horas. El motor no elige uno al entrar: estima
#: todos y la decisión compara valor esperado neto entre ellos.
FORECAST_HORIZONS_HOURS = (1, 2, 4, 8, 12, 23)


@dataclass
class FittedForecast:
    """Modelo ajustado en un fold, listo para aplicar hacia delante."""

    horizon_bars: int
    feature_names: tuple
    mean: np.ndarray
    scale: np.ndarray
    coefficients: np.ndarray
    intercept: float
    residual_quantiles: dict
    residual_sigma: float
    samples: int
    in_sample_ic: float

    def predict(self, matrix: np.ndarray) -> np.ndarray:
        standardised = (matrix - self.mean) / self.scale
        standardised = np.nan_to_num(standardised, nan=0.0)
        return standardised @ self.coefficients + self.intercept

    def lower_bound(self, prediction: np.ndarray, *,
                    quantile: float = 0.25) -> np.ndarray:
        """Límite inferior del retorno esperado.

        Se desplaza el pronóstico por el cuantil del residuo, no por una
        desviación típica simétrica: la distribución de retornos de cripto no es
        simétrica y suponerlo regala precisamente la cola que hace daño.
        """
        offset = self.residual_quantiles.get(quantile)
        if offset is None:
            offset = -self.residual_sigma
        return prediction + float(offset)


def stack_features(features: dict, names, bar_slice) -> np.ndarray:
    """Apila features en una matriz (muestras × features) para un tramo."""
    columns = [features[name][bar_slice].reshape(-1) for name in names]
    return np.column_stack(columns)


def fit_forecast(features: dict, target: np.ndarray, *, names,
                 calibration_slice, horizon_bars: int,
                 ridge_lambda: float = 10.0,
                 quantiles=(0.05, 0.10, 0.25),
                 eligibility: np.ndarray | None = None) -> FittedForecast:
    """Ajusta un ridge causal y mide sus residuos dentro del fold."""
    matrix = stack_features(features, names, calibration_slice)
    y = target[calibration_slice].reshape(-1)
    if eligibility is not None:
        mask_eligible = eligibility[calibration_slice].reshape(-1)
    else:
        mask_eligible = np.ones(y.shape, dtype=bool)
    valid = (
        np.isfinite(y) & mask_eligible
        & np.isfinite(matrix).all(axis=1))
    matrix = matrix[valid]
    y = y[valid]
    if matrix.shape[0] < 500:
        raise ValueError("muestra de calibracion insuficiente")

    mean = matrix.mean(axis=0)
    scale = matrix.std(axis=0)
    scale = np.where(scale > 1e-12, scale, 1.0)
    standardised = (matrix - mean) / scale
    # Ridge cerrado. La regularizacion se escala con el numero de muestras para
    # que el mismo lambda signifique lo mismo en folds de distinto tamano.
    gram = standardised.T @ standardised
    penalty = ridge_lambda * matrix.shape[0] / 1000.0
    gram += penalty * np.eye(gram.shape[0])
    coefficients = np.linalg.solve(gram, standardised.T @ (y - y.mean()))
    intercept = float(y.mean())
    fitted = standardised @ coefficients + intercept
    residuals = y - fitted
    order = np.argsort(fitted)
    ic = float(_rank_correlation(fitted, y)) if fitted.size > 10 else 0.0
    del order
    return FittedForecast(
        horizon_bars=int(horizon_bars),
        feature_names=tuple(names),
        mean=mean, scale=scale, coefficients=coefficients,
        intercept=intercept,
        residual_quantiles={
            float(q): float(np.quantile(residuals, q)) for q in quantiles},
        residual_sigma=float(residuals.std()),
        samples=int(matrix.shape[0]),
        in_sample_ic=ic)


def _rank_correlation(a: np.ndarray, b: np.ndarray) -> float:
    """Correlación de Spearman sin scipy."""
    valid = np.isfinite(a) & np.isfinite(b)
    if valid.sum() < 10:
        return 0.0
    ra = _rankdata(a[valid])
    rb = _rankdata(b[valid])
    ra = ra - ra.mean()
    rb = rb - rb.mean()
    denominator = np.sqrt((ra * ra).sum() * (rb * rb).sum())
    if denominator <= 0:
        return 0.0
    return float((ra * rb).sum() / denominator)


def _rankdata(values: np.ndarray) -> np.ndarray:
    order = np.argsort(values, kind="mergesort")
    ranks = np.empty(values.shape[0], dtype=np.float64)
    ranks[order] = np.arange(1, values.shape[0] + 1, dtype=np.float64)
    return ranks


def information_coefficient(prediction: np.ndarray,
                            realised: np.ndarray) -> float:
    """IC fuera de muestra: correlación de rangos entre pronóstico y realidad.

    Es la medida honesta de si el modelo sabe algo. Un IC de 0.01 sobre muchas
    observaciones puede ser explotable; un IC de 0.00 significa que cualquier
    resultado positivo del backtest vino de la gestión de la posición o del
    azar, no de la predicción.
    """
    return _rank_correlation(prediction.reshape(-1), realised.reshape(-1))
