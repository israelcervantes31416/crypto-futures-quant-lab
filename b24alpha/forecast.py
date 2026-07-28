"""Regularized real-return forecasts with causal expanding walk-forward fits."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .panel import DAY_MS, M15_MS, Panel


class B24ForecastError(RuntimeError):
    pass


@dataclass(frozen=True)
class Fold:
    index: int
    calibration_start: int
    calibration_end: int
    evaluation_start: int
    evaluation_end: int
    purge_bars: int


@dataclass(frozen=True)
class RidgeModel:
    names: tuple[str, ...]
    mean: np.ndarray
    scale: np.ndarray
    lower: np.ndarray
    upper: np.ndarray
    coefficients: np.ndarray
    intercept: float
    residual_rmse: float
    samples: int

    def predict(self, matrix: np.ndarray) -> np.ndarray:
        clipped = np.clip(matrix, self.lower, self.upper)
        standardized = (clipped - self.mean) / self.scale
        return standardized @ self.coefficients + self.intercept


@dataclass(frozen=True)
class ForecastBundle:
    expected_return: np.ndarray
    uncertainty: np.ndarray
    horizon_bars: np.ndarray
    folds: tuple[Fold, ...]
    diagnostics: dict


def forward_return(close: np.ndarray, horizon_bars: int) -> np.ndarray:
    out = np.full(close.shape, np.nan, dtype=np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        out[:-horizon_bars] = (
            close[horizon_bars:] / close[:-horizon_bars] - 1.0
        )
    return out


def build_folds(panel: Panel, *, purge_bars: int = 92) -> tuple[Fold, ...]:
    """Seven expanding six-month evaluations after 18 months calibration."""
    train_start_ms = int(np.datetime64("2020-01-01T00:00:00").astype(
        "datetime64[ms]").astype(np.int64))
    boundaries = [
        "2021-07-01", "2022-01-01", "2022-07-01", "2023-01-01",
        "2023-07-01", "2024-01-01", "2024-07-01", "2025-01-01",
    ]
    boundary_ms = [
        int(np.datetime64(value + "T00:00:00").astype(
            "datetime64[ms]").astype(np.int64))
        for value in boundaries
    ]
    first_calibration = int(np.searchsorted(panel.opens, train_start_ms))
    folds = []
    for index, (start_ms, end_ms) in enumerate(
        zip(boundary_ms, boundary_ms[1:])
    ):
        evaluation_start = int(np.searchsorted(panel.opens, start_ms))
        evaluation_end = int(np.searchsorted(panel.opens, end_ms))
        calibration_end = evaluation_start - purge_bars
        if calibration_end <= first_calibration:
            raise B24ForecastError("insufficient calibration after purge")
        folds.append(Fold(
            index=index,
            calibration_start=first_calibration,
            calibration_end=calibration_end,
            evaluation_start=evaluation_start,
            evaluation_end=evaluation_end,
            purge_bars=purge_bars,
        ))
    return tuple(folds)


def _stack(
    features: dict[str, np.ndarray],
    names: tuple[str, ...],
    indices: np.ndarray,
) -> np.ndarray:
    return np.column_stack([
        features[name][indices].reshape(-1)
        for name in names
    ])


def _fit_ridge(
    matrix: np.ndarray,
    target: np.ndarray,
    *,
    names: tuple[str, ...],
    ridge: float,
) -> RidgeModel:
    valid = np.isfinite(matrix).all(axis=1) & np.isfinite(target)
    x = matrix[valid]
    y = target[valid]
    if x.shape[0] < max(5_000, x.shape[1] * 100):
        raise B24ForecastError(f"insufficient ridge samples: {x.shape[0]}")
    lower = np.quantile(x, 0.01, axis=0)
    upper = np.quantile(x, 0.99, axis=0)
    x = np.clip(x, lower, upper)
    mean = np.mean(x, axis=0)
    scale = np.std(x, axis=0)
    scale = np.where(scale > 1e-12, scale, 1.0)
    z = (x - mean) / scale
    y_lower, y_upper = np.quantile(y, [0.005, 0.995])
    y = np.clip(y, y_lower, y_upper)
    intercept = float(np.mean(y))
    centered = y - intercept
    gram = z.T @ z
    regularizer = np.eye(z.shape[1]) * float(ridge)
    coefficients = np.linalg.solve(
        gram + regularizer, z.T @ centered
    )
    residual = centered - z @ coefficients
    return RidgeModel(
        names=names,
        mean=mean,
        scale=scale,
        lower=lower,
        upper=upper,
        coefficients=coefficients,
        intercept=intercept,
        residual_rmse=float(np.sqrt(np.mean(residual * residual))),
        samples=int(x.shape[0]),
    )


def _decision_indices(start: int, end: int) -> np.ndarray:
    indices = np.arange(start, end, dtype=np.int64)
    return indices[indices % 4 == 3]


def _calibration_samples(
    panel: Panel,
    features: dict[str, np.ndarray],
    names: tuple[str, ...],
    target: np.ndarray,
    *,
    start: int,
    end: int,
    maximum_samples: int = 300_000,
) -> tuple[np.ndarray, np.ndarray]:
    decisions = _decision_indices(start, end)
    matrix = _stack(features, names, decisions)
    y = target[decisions].reshape(-1)
    universe = panel.universe_mask()[decisions].reshape(-1)
    valid = universe & np.isfinite(matrix).all(axis=1) & np.isfinite(y)
    chosen = np.flatnonzero(valid)
    if chosen.size > maximum_samples:
        chosen = chosen[-maximum_samples:]
    return matrix[chosen], y[chosen]


def _ensemble_for_fold(
    panel: Panel,
    features: dict[str, np.ndarray],
    *,
    names: tuple[str, ...],
    target: np.ndarray,
    fold: Fold,
    ridge: float,
) -> list[RidgeModel]:
    windows_days = (180, 365, None)
    models = []
    for days in windows_days:
        start = fold.calibration_start
        if days is not None:
            cutoff = panel.opens[fold.calibration_end - 1] - days * DAY_MS
            start = max(start, int(np.searchsorted(panel.opens, cutoff)))
        x, y = _calibration_samples(
            panel,
            features,
            names,
            target,
            start=start,
            end=fold.calibration_end,
        )
        models.append(_fit_ridge(x, y, names=names, ridge=ridge))
    return models


def build_forecasts(
    panel: Panel,
    features: dict[str, np.ndarray],
    *,
    candidate_id: str,
    feature_names: tuple[str, ...],
    horizons: tuple[int, ...] = (16, 32, 48),
    ridge: float,
) -> ForecastBundle:
    folds = build_folds(panel)
    expected = np.full(
        (panel.bars, len(panel.symbols)), np.nan, dtype=np.float32
    )
    uncertainty = np.full_like(expected, np.nan)
    chosen_horizon = np.zeros(expected.shape, dtype=np.int16)
    diagnostics = {
        "candidate_id": candidate_id,
        "feature_names": list(feature_names),
        "horizons": list(horizons),
        "ridge": ridge,
        "folds": [],
    }
    close = panel.field("close")
    mask = panel.universe_mask()
    for fold in folds:
        decisions = _decision_indices(
            fold.evaluation_start, fold.evaluation_end
        )
        x_eval = _stack(features, feature_names, decisions)
        valid_x = np.isfinite(x_eval).all(axis=1)
        horizon_predictions = []
        horizon_uncertainties = []
        fold_diag = {"fold": fold.index, "horizons": {}}
        for horizon in horizons:
            target = forward_return(close, horizon)
            models = _ensemble_for_fold(
                panel,
                features,
                names=feature_names,
                target=target,
                fold=fold,
                ridge=ridge,
            )
            predictions = np.full(
                (x_eval.shape[0], len(models)), np.nan
            )
            for column, model in enumerate(models):
                predictions[valid_x, column] = model.predict(
                    x_eval[valid_x]
                )
            median = np.nanmedian(predictions, axis=1)
            dispersion = (
                np.nanmedian(
                    np.abs(predictions - median[:, None]), axis=1
                ) * 1.4826
            )
            mean_error = np.median([
                model.residual_rmse / np.sqrt(max(model.samples, 1))
                for model in models
            ])
            sigma = 1.2816 * dispersion + mean_error
            horizon_predictions.append(median)
            horizon_uncertainties.append(sigma)
            fold_diag["horizons"][str(horizon)] = {
                "samples": [model.samples for model in models],
                "residual_rmse": [
                    model.residual_rmse for model in models
                ],
                "coefficient_norm": [
                    float(np.linalg.norm(model.coefficients))
                    for model in models
                ],
            }
        prediction_cube = np.column_stack(horizon_predictions)
        uncertainty_cube = np.column_stack(horizon_uncertainties)
        lower_edge = np.abs(prediction_cube) - uncertainty_cube
        best = np.nanargmax(
            np.where(np.isfinite(lower_edge), lower_edge, -np.inf),
            axis=1,
        )
        rows = np.repeat(decisions, len(panel.symbols))
        columns = np.tile(np.arange(len(panel.symbols)), decisions.size)
        eligible = (
            valid_x
            & mask[decisions].reshape(-1)
            & np.isfinite(lower_edge[np.arange(lower_edge.shape[0]), best])
        )
        selected_prediction = prediction_cube[
            np.arange(prediction_cube.shape[0]), best
        ]
        selected_uncertainty = uncertainty_cube[
            np.arange(uncertainty_cube.shape[0]), best
        ]
        selected_horizon = np.asarray(horizons, dtype=np.int16)[best]
        expected[rows[eligible], columns[eligible]] = (
            selected_prediction[eligible]
        )
        uncertainty[rows[eligible], columns[eligible]] = (
            selected_uncertainty[eligible]
        )
        chosen_horizon[rows[eligible], columns[eligible]] = (
            selected_horizon[eligible]
        )
        diagnostics["folds"].append(fold_diag)
        print(
            f"forecast {candidate_id} fold={fold.index} "
            f"eligible={int(eligible.sum())}",
            flush=True,
        )
    return ForecastBundle(
        expected_return=expected,
        uncertainty=uncertainty,
        horizon_bars=chosen_horizon,
        folds=folds,
        diagnostics=diagnostics,
    )
