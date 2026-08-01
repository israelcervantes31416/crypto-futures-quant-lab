"""Exactly three fixed B28 candidate families."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from b25engine.folds import Fold

from .contracts import FAMILY_SPECS, PRIMARY_HORIZON_BARS
from .features import FeatureBundle
from .mathutils import RidgeFit, fit_ridge


@dataclass(frozen=True)
class FamilyPrediction:
    family: str
    expected_return: np.ndarray
    sigma: np.ndarray
    uncertainty: np.ndarray
    change_probability: np.ndarray
    diagnostics: dict


def _safe_predict(fit: RidgeFit, values: np.ndarray) -> np.ndarray:
    out = np.full(values.shape[0], np.nan, dtype=np.float64)
    valid = np.all(np.isfinite(values), axis=1)
    if np.any(valid):
        out[valid] = fit.predict(values[valid])
    return out


def _sample_matrix(
    arrays: tuple[np.ndarray, ...], rows: np.ndarray
) -> np.ndarray:
    return np.column_stack(
        [array[rows].reshape(-1) for array in arrays]
    )


def _sample_target(target: np.ndarray, rows: np.ndarray) -> np.ndarray:
    return target[rows].reshape(-1)


def _rows_for_fold(
    bundle: FeatureBundle, fold: Fold
) -> tuple[np.ndarray, np.ndarray]:
    decisions = bundle.decision_rows
    fit_rows = decisions[
        (decisions >= fold.outer_fit_start)
        & (decisions < fold.outer_fit_end)
    ]
    evaluation_rows = decisions[
        (decisions >= fold.evaluation_start)
        & (decisions < fold.evaluation_end)
    ]
    return fit_rows, evaluation_rows


def _fit_hawkes_count_model(
    bundle: FeatureBundle,
    rows: np.ndarray,
    target_count: np.ndarray,
    *,
    penalty: float,
) -> RidgeFit:
    count_features = (
        np.log1p(bundle.hawkes_buy_state),
        np.log1p(bundle.hawkes_sell_state),
        bundle.mark_imbalance,
        bundle.flow_imbalance,
        bundle.volatility_4h,
    )
    x = _sample_matrix(count_features, rows)
    next_log_count = np.full(target_count.shape, np.nan)
    next_log_count[:-1] = np.log1p(target_count[1:])
    y = _sample_target(next_log_count, rows)
    return fit_ridge(x, y, penalty=penalty, minimum_observations=1_000)


def predict_family_h(
    bundle: FeatureBundle, folds: tuple[Fold, ...]
) -> FamilyPrediction:
    shape = bundle.flow_imbalance.shape
    mu = np.full(shape, np.nan)
    sigma = np.full(shape, np.nan)
    uncertainty = np.full(shape, np.nan)
    change = np.zeros(shape)
    fold_diagnostics = []
    penalty = float(FAMILY_SPECS["H"]["ridge_penalty"])
    target = bundle.targets[PRIMARY_HORIZON_BARS]
    for fold in folds:
        fit_rows, evaluation_rows = _rows_for_fold(bundle, fold)
        buy_fit = _fit_hawkes_count_model(
            bundle, fit_rows, bundle.buy_count, penalty=penalty
        )
        sell_fit = _fit_hawkes_count_model(
            bundle, fit_rows, bundle.sell_count, penalty=penalty
        )
        all_rows = np.concatenate([fit_rows, evaluation_rows])
        count_x = _sample_matrix(
            (
                np.log1p(bundle.hawkes_buy_state),
                np.log1p(bundle.hawkes_sell_state),
                bundle.mark_imbalance,
                bundle.flow_imbalance,
                bundle.volatility_4h,
            ),
            all_rows,
        )
        predicted_buy = np.expm1(
            np.clip(_safe_predict(buy_fit, count_x), 0.0, 30.0)
        )
        predicted_sell = np.expm1(
            np.clip(_safe_predict(sell_fit, count_x), 0.0, 30.0)
        )
        with np.errstate(invalid="ignore", divide="ignore"):
            intensity_imbalance = (
                (predicted_buy - predicted_sell)
                / np.maximum(predicted_buy + predicted_sell, 1.0)
            )
            expected_flow = np.log1p(predicted_buy) - np.log1p(predicted_sell)
        rows_count = all_rows.size
        columns = shape[1]
        raw_flow = bundle.flow_imbalance[all_rows].reshape(-1)
        flow_state = bundle.flow_state[all_rows].reshape(-1)
        mark = bundle.mark_imbalance[all_rows].reshape(-1)
        vol = bundle.volatility_4h[all_rows].reshape(-1)
        excitation_surprise = intensity_imbalance - raw_flow
        flow_acceleration = raw_flow - flow_state
        symbol_one_hot = np.tile(
            np.eye(columns), (all_rows.size, 1)
        )
        return_x = np.column_stack(
            [
                intensity_imbalance,
                expected_flow,
                excitation_surprise,
                raw_flow,
                flow_state,
                flow_acceleration,
                mark,
                intensity_imbalance * vol,
                symbol_one_hot,
            ]
        )
        fit_samples = fit_rows.size * columns
        fit_target = target[fit_rows]
        finite_target = np.isfinite(fit_target)
        target_count = finite_target.sum(axis=1)
        fit_market = np.divide(
            np.nansum(fit_target, axis=1),
            target_count,
            out=np.full(fit_target.shape[0], np.nan),
            where=target_count > 0,
        )
        fit_residual_target = (
            fit_target - fit_market[:, None]
        ).reshape(-1)
        return_fit = fit_ridge(
            return_x[:fit_samples],
            fit_residual_target,
            penalty=penalty,
            minimum_observations=1_000,
        )
        evaluation_x = return_x[fit_samples:]
        predicted = _safe_predict(return_fit, evaluation_x).reshape(
            evaluation_rows.size, columns
        )
        with np.errstate(invalid="ignore"):
            predicted = predicted - np.nanmean(
                predicted, axis=1
            )[:, None]
        mu[evaluation_rows] = predicted
        sigma[evaluation_rows] = return_fit.residual_std
        count_uncertainty = (
            buy_fit.residual_std + sell_fit.residual_std
        ) / 2.0
        uncertainty[evaluation_rows] = (
            1.2815515655446004
            * return_fit.residual_std
            * (1.0 + 0.05 * count_uncertainty)
        )
        fold_diagnostics.append(
            {
                "fold": fold.index,
                "buy_count_fit_observations": buy_fit.observations,
                "sell_count_fit_observations": sell_fit.observations,
                "return_fit_observations": return_fit.observations,
                "return_residual_std": return_fit.residual_std,
                "buy_self_excitation_scaled": float(
                    buy_fit.coefficient[1]
                ),
                "buy_from_sell_excitation_scaled": float(
                    buy_fit.coefficient[2]
                ),
                "sell_from_buy_excitation_scaled": float(
                    sell_fit.coefficient[1]
                ),
                "sell_self_excitation_scaled": float(
                    sell_fit.coefficient[2]
                ),
                "evaluation_rows": int(rows_count - fit_rows.size),
            }
        )
    return FamilyPrediction(
        family="H",
        expected_return=mu,
        sigma=sigma,
        uncertainty=uncertainty,
        change_probability=change,
        diagnostics={
            "outputs": [
                "buy_intensity",
                "sell_intensity",
                "intensity_imbalance",
                "excitation_summary",
                "expected_near_future_flow",
                "fit_uncertainty",
            ],
            "folds": fold_diagnostics,
        },
    )


def _state_observations(bundle: FeatureBundle) -> tuple[np.ndarray, ...]:
    oi_available = np.isfinite(bundle.oi_change_4h).astype(np.float64)
    return (
        bundle.returns_1h,
        bundle.returns_4h,
        bundle.flow_state,
        bundle.premium_change_4h,
        bundle.funding_24h,
        np.nan_to_num(bundle.oi_change_4h, nan=0.0),
        oi_available,
        bundle.liquidity_z,
        bundle.volatility_4h,
    )


def predict_family_s(
    bundle: FeatureBundle, folds: tuple[Fold, ...]
) -> FamilyPrediction:
    shape = bundle.flow_imbalance.shape
    mu = np.full(shape, np.nan)
    sigma = np.full(shape, np.nan)
    uncertainty = np.full(shape, np.nan)
    change = np.full(shape, np.nan)
    regime_age = np.full(shape, np.nan)
    fold_diagnostics = []
    penalty = float(FAMILY_SPECS["S"]["ridge_penalty"])
    persistence = float(FAMILY_SPECS["S"]["state_persistence"])
    target = bundle.targets[PRIMARY_HORIZON_BARS]
    observations = _state_observations(bundle)
    columns = shape[1]
    calibration_bars = 96 * 90
    for fold in folds:
        all_fit_rows, evaluation_rows = _rows_for_fold(bundle, fold)
        calibration_start = fold.outer_fit_end - calibration_bars
        model_rows = all_fit_rows[all_fit_rows < calibration_start]
        calibration_rows = all_fit_rows[
            all_fit_rows >= calibration_start
        ]
        measurement_fit = fit_ridge(
            _sample_matrix(observations, model_rows),
            _sample_target(target, model_rows),
            penalty=penalty,
            minimum_observations=1_000,
        )
        sequence_rows = np.concatenate(
            [all_fit_rows, evaluation_rows]
        )
        measurement = _safe_predict(
            measurement_fit,
            _sample_matrix(observations, sequence_rows),
        ).reshape(sequence_rows.size, columns)
        observation_variance = max(
            measurement_fit.residual_std**2, 1e-12
        )
        process_variance = observation_variance * 0.02
        latent = np.full(measurement.shape, np.nan)
        latent_variance = np.full(measurement.shape, np.nan)
        cp_values = np.full(measurement.shape, np.nan)
        age_values = np.full(measurement.shape, np.nan)
        for column in range(columns):
            state = 0.0
            variance = observation_variance
            age = 0
            initialized = False
            for local_index, measured in enumerate(
                measurement[:, column]
            ):
                if not np.isfinite(measured):
                    continue
                if not initialized:
                    state = float(measured)
                    initialized = True
                predicted_state = persistence * state
                predicted_variance = (
                    persistence * persistence * variance
                    + process_variance
                )
                innovation = measured - predicted_state
                innovation_scale = np.sqrt(
                    predicted_variance + observation_variance
                )
                standardized = abs(innovation) / max(
                    innovation_scale, 1e-12
                )
                cp = 1.0 - np.exp(
                    -0.5 * max(standardized - 2.0, 0.0) ** 2
                )
                robust_weight = min(
                    1.0, 2.5 / max(standardized, 1e-12)
                )
                effective_observation_variance = (
                    observation_variance / robust_weight
                )
                if cp > 0.50:
                    predicted_variance += 4.0 * process_variance
                    age = 0
                else:
                    age += 1
                gain = predicted_variance / (
                    predicted_variance + effective_observation_variance
                )
                state = predicted_state + gain * innovation
                variance = max(
                    (1.0 - gain) * predicted_variance, 1e-12
                )
                latent[local_index, column] = state
                latent_variance[local_index, column] = variance
                cp_values[local_index, column] = cp
                age_values[local_index, column] = age

        calibration_offset = int(
            np.searchsorted(all_fit_rows, calibration_rows[0])
        )
        calibration_length = calibration_rows.size
        calibration_slice = slice(
            calibration_offset,
            calibration_offset + calibration_length,
        )
        calibration_x = np.column_stack(
            [
                latent[calibration_slice].reshape(-1),
                np.sqrt(
                    latent_variance[calibration_slice]
                ).reshape(-1),
                cp_values[calibration_slice].reshape(-1),
            ]
        )
        calibration_y = _sample_target(target, calibration_rows)
        calibration_fit = fit_ridge(
            calibration_x,
            calibration_y,
            penalty=4.0,
            minimum_observations=1_000,
        )
        calibration_prediction = _safe_predict(
            calibration_fit, calibration_x
        )
        calibration_valid = (
            np.isfinite(calibration_y)
            & np.isfinite(calibration_prediction)
        )
        calibration_residual = (
            calibration_y[calibration_valid]
            - calibration_prediction[calibration_valid]
        )
        downside_radius = float(
            np.quantile(np.abs(calibration_residual), 0.90)
        )
        evaluation_offset = all_fit_rows.size
        evaluation_x = np.column_stack(
            [
                latent[evaluation_offset:].reshape(-1),
                np.sqrt(
                    latent_variance[evaluation_offset:]
                ).reshape(-1),
                cp_values[evaluation_offset:].reshape(-1),
            ]
        )
        calibrated_prediction = _safe_predict(
            calibration_fit, evaluation_x
        ).reshape(evaluation_rows.size, columns)
        mu[evaluation_rows] = calibrated_prediction
        sigma[evaluation_rows] = calibration_fit.residual_std
        uncertainty[evaluation_rows] = downside_radius
        change[evaluation_rows] = cp_values[evaluation_offset:]
        regime_age[evaluation_rows] = age_values[evaluation_offset:]
        fold_diagnostics.append(
            {
                "fold": fold.index,
                "measurement_fit_observations": (
                    measurement_fit.observations
                ),
                "calibration_fit_observations": (
                    calibration_fit.observations
                ),
                "observation_residual_std": (
                    measurement_fit.residual_std
                ),
                "calibration_residual_std": (
                    calibration_fit.residual_std
                ),
                "downside_radius_90": downside_radius,
                "process_variance": process_variance,
                "evaluation_rows": int(evaluation_rows.size),
            }
        )
    return FamilyPrediction(
        family="S",
        expected_return=mu,
        sigma=sigma,
        uncertainty=uncertainty,
        change_probability=change,
        diagnostics={
            "outputs": [
                "filtered_latent_pressure",
                "filtered_uncertainty",
                "change_point_probability",
                "regime_age",
                "long_short_flat_score",
            ],
            "regime_age_summary": {
                "finite": int(np.isfinite(regime_age).sum()),
                "median": (
                    float(np.nanmedian(regime_age))
                    if np.isfinite(regime_age).any()
                    else None
                ),
                "maximum": (
                    float(np.nanmax(regime_age))
                    if np.isfinite(regime_age).any()
                    else None
                ),
            },
            "folds": fold_diagnostics,
        },
    )


def _lead_lag_matrix_for_symbol(
    bundle: FeatureBundle, rows: np.ndarray, column: int
) -> np.ndarray:
    market_1h = np.nanmean(bundle.returns_1h[rows], axis=1)
    residual_1h = bundle.returns_1h[rows, column] - market_1h
    btc_innovation = (
        bundle.returns_1h[rows, 0]
        - bundle.returns_4h[rows, 0] / 4.0
    )
    eth_innovation = (
        bundle.returns_1h[rows, 1]
        - bundle.returns_4h[rows, 1] / 4.0
    )
    oi = bundle.oi_change_4h[rows, column]
    return np.column_stack(
        [
            bundle.returns_15m[rows, column],
            bundle.returns_1h[rows, column],
            bundle.returns_4h[rows, column],
            residual_1h,
            market_1h,
            bundle.returns_15m[rows, 0],
            bundle.returns_1h[rows, 0],
            btc_innovation,
            bundle.returns_15m[rows, 1],
            bundle.returns_1h[rows, 1],
            eth_innovation,
            bundle.flow_imbalance[rows, column],
            bundle.flow_imbalance[rows, 0],
            bundle.premium_change_4h[rows, column],
            np.nan_to_num(oi, nan=0.0),
            np.isfinite(oi).astype(np.float64),
            bundle.volatility_4h[rows, column],
            bundle.liquidity_z[rows, column],
        ]
    )


def predict_family_l(
    bundle: FeatureBundle, folds: tuple[Fold, ...]
) -> FamilyPrediction:
    shape = bundle.flow_imbalance.shape
    mu = np.full(shape, np.nan)
    sigma = np.full(shape, np.nan)
    uncertainty = np.full(shape, np.nan)
    change = np.zeros(shape)
    fold_diagnostics = []
    penalty = float(FAMILY_SPECS["L"]["ridge_penalty"])
    quantile = float(FAMILY_SPECS["L"]["conformal_quantile"])
    target = bundle.targets[PRIMARY_HORIZON_BARS]
    calibration_bars = 96 * 90
    for fold in folds:
        all_fit_rows, evaluation_rows = _rows_for_fold(bundle, fold)
        calibration_start = fold.outer_fit_end - calibration_bars
        model_rows = all_fit_rows[all_fit_rows < calibration_start]
        calibration_rows = all_fit_rows[all_fit_rows >= calibration_start]
        symbol_diagnostics = []
        for column, symbol in enumerate(bundle.data.symbols):
            model_x = _lead_lag_matrix_for_symbol(
                bundle, model_rows, column
            )
            model_y = target[model_rows, column]
            model_valid = np.isfinite(model_y) & np.all(
                np.isfinite(model_x), axis=1
            )
            if int(model_valid.sum()) < 300:
                symbol_diagnostics.append(
                    {
                        "symbol": symbol,
                        "status": "ABSTAIN_INSUFFICIENT_HISTORY",
                        "fit_observations": int(model_valid.sum()),
                    }
                )
                continue
            fit = fit_ridge(
                model_x,
                model_y,
                penalty=penalty,
                minimum_observations=300,
            )
            calibration_x = _lead_lag_matrix_for_symbol(
                bundle, calibration_rows, column
            )
            calibration_y = target[calibration_rows, column]
            calibration_prediction = _safe_predict(
                fit, calibration_x
            )
            valid = np.isfinite(calibration_y) & np.isfinite(
                calibration_prediction
            )
            residual = (
                calibration_y[valid]
                - calibration_prediction[valid]
            )
            if residual.size < 100:
                raise RuntimeError(
                    f"L fold {fold.index} {symbol} has only "
                    f"{residual.size} conformal residuals"
                )
            residual_std = float(
                max(np.sqrt(np.mean(residual * residual)), 1e-8)
            )
            conformal_radius = float(
                np.quantile(np.abs(residual), quantile)
            )
            evaluation_prediction = _safe_predict(
                fit,
                _lead_lag_matrix_for_symbol(
                    bundle, evaluation_rows, column
                ),
            )
            mu[evaluation_rows, column] = evaluation_prediction
            sigma[evaluation_rows, column] = residual_std
            uncertainty[evaluation_rows, column] = (
                conformal_radius
            )
            symbol_diagnostics.append(
                {
                    "symbol": symbol,
                    "fit_observations": fit.observations,
                    "calibration_observations": int(residual.size),
                    "calibration_residual_std": residual_std,
                    "conformal_radius": conformal_radius,
                }
            )
        fold_diagnostics.append(
            {
                "fold": fold.index,
                "conformal_quantile": quantile,
                "symbols": symbol_diagnostics,
                "evaluation_rows": int(evaluation_rows.size),
            }
        )
    return FamilyPrediction(
        family="L",
        expected_return=mu,
        sigma=sigma,
        uncertainty=uncertainty,
        change_probability=change,
        diagnostics={
            "outputs": [
                "expected_return",
                "probability_covering_round_trip_cost",
                "downside_quantile",
                "conformity_radius",
                "long_short_flat_decision",
            ],
            "folds": fold_diagnostics,
        },
    )


def predict_all(
    bundle: FeatureBundle, folds: tuple[Fold, ...]
) -> dict[str, FamilyPrediction]:
    return {
        "H": predict_family_h(bundle, folds),
        "S": predict_family_s(bundle, folds),
        "L": predict_family_l(bundle, folds),
    }
