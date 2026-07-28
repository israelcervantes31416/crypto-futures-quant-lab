"""Frozen B23 hypothesis and its registered comparators."""
from __future__ import annotations

import numpy as np

from b22lab.data import forward_return
from b22lab.forecast import fit_forecast, stack_features

from .backtest import estimated_roundtrip_bps


MAIN_FEATURES = (
    "return_4h", "return_12h", "return_24h",
    "residual_z_4h", "residual_z_24h",
    "flow_imbalance_4h", "funding_mean_24h",
    "basis_mark_index", "vol_compression_ratio", "log_adv_usd",
)
NO_RESIDUAL_FEATURES = tuple(
    name for name in MAIN_FEATURES if not name.startswith("residual_"))
HORIZON_BARS = 48


def fit_prediction_bundle(
        panel, features, fold, *, feature_names=MAIN_FEATURES,
        single_model: bool = False, permuted: bool = False,
        seed: int = 20260728) -> dict:
    target = forward_return(panel.field("close"), bars_ahead=HORIZON_BARS)
    fit_target = target.copy()
    if permuted:
        rng = np.random.default_rng(seed + int(fold.index))
        window = fit_target[:fold.calibration_end].reshape(-1)
        finite = np.flatnonzero(np.isfinite(window))
        replacement = window[finite].copy()
        rng.shuffle(replacement)
        window[finite] = replacement
    eligibility = panel.universe_mask() & np.isfinite(panel.field("close"))
    endpoints = (
        [fold.calibration_end] if single_model else [
            max(1, fold.calibration_end // 3),
            max(1, 2 * fold.calibration_end // 3),
            fold.calibration_end,
        ])
    models = [
        fit_forecast(
            features, fit_target, names=feature_names,
            calibration_slice=slice(0, endpoint),
            horizon_bars=HORIZON_BARS,
            ridge_lambda=10.0, eligibility=eligibility)
        for endpoint in endpoints
    ]
    matrix = stack_features(features, feature_names, slice(None))
    predictions = np.stack([
        model.predict(matrix).reshape(panel.bars, len(panel.symbols))
        for model in models
    ])
    median = np.median(predictions, axis=0)
    positive = np.sum(predictions > 0, axis=0)
    negative = np.sum(predictions < 0, axis=0)
    stability = np.maximum(positive, negative) / predictions.shape[0]
    return {
        "prediction": median,
        "stability": stability,
        "models": [{
            "samples": model.samples,
            "in_sample_ic": model.in_sample_ic,
            "calibration_endpoint": endpoint,
        } for model, endpoint in zip(models, endpoints)],
        "feature_names": list(feature_names),
        "permuted": bool(permuted),
    }


class ForecastPolicy:
    def __init__(
            self, bundle, *, variant_id: str,
            minimum_edge_bps: float = 4.0,
            require_stability: bool = True):
        self.bundle = bundle
        self.variant_id = variant_id
        self.minimum_edge_bps = float(minimum_edge_bps)
        self.require_stability = bool(require_stability)

    def prepare(self, view, first_bar, last_bar):
        self.view = view

    def entries(self, bar, eligible):
        if bar % 4 != 3:
            return []
        rows = []
        for column in eligible:
            prediction = float(self.bundle["prediction"][bar, column])
            stability = float(self.bundle["stability"][bar, column])
            if not np.isfinite(prediction):
                continue
            if self.require_stability and stability < 0.67:
                continue
            edge_bps = abs(prediction) * 10_000.0
            required = estimated_roundtrip_bps(
                float(self.view.spread_bps[bar, column])) + (
                self.minimum_edge_bps)
            if edge_bps <= required:
                continue
            rows.append((
                column, 1 if prediction > 0 else -1,
                edge_bps - required, HORIZON_BARS, self.variant_id))
        rows.sort(key=lambda row: -row[2])
        return rows

    def exit_reason(self, bar, position):
        held = bar - position.entry_index
        if held >= position.horizon_bars:
            return "FORECAST_HORIZON"
        if held < 4:
            return None
        prediction = float(
            self.bundle["prediction"][bar, position.column])
        if not np.isfinite(prediction):
            return "FORECAST_UNAVAILABLE"
        if np.sign(prediction) != position.side:
            return "EDGE_SIGN_FLIP"
        remaining = max(0.0, 1.0 - held / position.horizon_bars)
        remaining_edge = abs(prediction) * remaining * 10_000.0
        one_way = estimated_roundtrip_bps(
            float(self.view.spread_bps[bar, position.column])) / 2.0
        if remaining_edge <= one_way + 2.0:
            return "EDGE_BELOW_EXIT_COST"
        return None


class MomentumBaselinePolicy:
    def prepare(self, view, first_bar, last_bar):
        self.view = view
        self.last_day = None

    def entries(self, bar, eligible):
        if bar % 4 != 3:
            return []
        day = int(self.view.panel.opens[bar] // 86_400_000)
        if self.last_day == day:
            return []
        self.last_day = day
        rows = []
        returns = self.view.features["return_24h"][bar]
        for column in eligible:
            value = float(returns[column])
            if np.isfinite(value) and value != 0:
                rows.append((
                    column, 1 if value > 0 else -1,
                    abs(value), HORIZON_BARS,
                    "BASELINE_24H_CROSS_SECTIONAL_MOMENTUM"))
        rows.sort(key=lambda row: -row[2])
        return rows[:3]

    def exit_reason(self, bar, position):
        if bar - position.entry_index >= position.horizon_bars:
            return "BASELINE_HORIZON"
        return None

