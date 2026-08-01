"""Integrated B29 layers: marked Hawkes, robust latent state, and CUSUM."""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .data import BUCKETS_PER_DAY

DECAYS = np.asarray(
    [math.exp(-5.0 / 15.0), math.exp(-5.0 / 180.0)], dtype=np.float64
)
RIDGE = 2.0
EPS = 1e-9


@dataclass(frozen=True)
class HawkesFit:
    baseline: np.ndarray
    coefficient: np.ndarray
    branching: np.ndarray
    spectral_radius_raw: float
    spectral_radius: float
    train_log_likelihood: float
    decays: np.ndarray


@dataclass(frozen=True)
class LatentFit:
    center: np.ndarray
    scale: np.ndarray
    phi: np.ndarray
    process_variance: np.ndarray
    observation_variance: np.ndarray
    cusum_threshold: float


def group_slices(rows: int):
    if rows % BUCKETS_PER_DAY:
        raise ValueError("event-clock rows do not form complete UTC days")
    for start in range(0, rows, BUCKETS_PER_DAY):
        yield slice(start, start + BUCKETS_PER_DAY)


def exponential_mark_states(log_marks: np.ndarray) -> np.ndarray:
    """State immediately before each bucket, reset at every symbol-day."""
    rows = len(log_marks)
    states = np.zeros((rows, 2, 4), dtype=np.float32)
    for section in group_slices(rows):
        current = np.zeros((2, 4), dtype=np.float64)
        for index in range(section.start, section.stop):
            states[index] = current
            current = DECAYS[:, None] * current + log_marks[index]
    return states


def fit_hawkes(
    counts: np.ndarray,
    log_marks: np.ndarray,
    states: np.ndarray,
    train_mask: np.ndarray,
) -> HawkesFit:
    """Regularized nonnegative least-squares quasi-likelihood Hawkes fit."""
    sampled = np.flatnonzero(train_mask)[::3]
    if len(sampled) < 10_000:
        sampled = np.flatnonzero(train_mask)
    x_raw = states[sampled].reshape(len(sampled), 8).astype(np.float64)
    y = counts[sampled].astype(np.float64)
    scale = np.maximum(np.mean(x_raw, axis=0), 1e-6)
    x = x_raw / scale
    design = np.column_stack([np.ones(len(x)), x])
    gram = design.T @ design
    penalty = np.eye(9) * RIDGE
    penalty[0, 0] = 0.0
    rhs = design.T @ y
    fitted = np.linalg.solve(gram + penalty, rhs)
    fitted = np.maximum(fitted, 0.0)
    baseline = np.maximum(fitted[0], 1e-6)
    coefficient = (fitted[1:, :] / scale[:, None]).T.reshape(4, 2, 4)
    train_counts = counts[train_mask]
    train_marks = log_marks[train_mask]
    mark_per_event = np.divide(
        train_marks.sum(axis=0),
        np.maximum(train_counts.sum(axis=0), 1),
    )
    branching = np.zeros((4, 4), dtype=np.float64)
    for target in range(4):
        for source in range(4):
            branching[target, source] = sum(
                coefficient[target, kernel, source]
                * mark_per_event[source]
                / (1.0 - DECAYS[kernel])
                for kernel in range(2)
            )
    raw_radius = float(max(abs(np.linalg.eigvals(branching))))
    if raw_radius > 0.92:
        factor = 0.92 / raw_radius
        coefficient *= factor
        branching *= factor
    radius = float(max(abs(np.linalg.eigvals(branching))))
    prediction = baseline + np.einsum(
        "nks,iks->ni", states[sampled], coefficient
    )
    prediction = np.maximum(prediction, 1e-7)
    log_likelihood = float(
        np.sum(y * np.log(prediction) - prediction)
    )
    return HawkesFit(
        baseline=baseline,
        coefficient=coefficient,
        branching=branching,
        spectral_radius_raw=raw_radius,
        spectral_radius=radius,
        train_log_likelihood=log_likelihood,
        decays=DECAYS.copy(),
    )


def hawkes_features(
    fit: HawkesFit, states: np.ndarray, log_marks: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Expected 30-second/5-minute counts and causal pressure summaries."""
    post = (
        states.astype(np.float64) * DECAYS[None, :, None]
        + log_marks[:, None, :]
    )
    expected = []
    for steps in (6, 60):
        kernel_sums = (1.0 - DECAYS**steps) / (1.0 - DECAYS)
        value = steps * fit.baseline + np.einsum(
            "nks,iks,k->ni", post, fit.coefficient, kernel_sums
        )
        expected.append(np.maximum(value, 1e-7))
    intensity = expected[0]
    summaries = []
    for value in expected:
        spot = (value[:, 0] - value[:, 1]) / (
            value[:, 0] + value[:, 1] + EPS
        )
        perp = (value[:, 2] - value[:, 3]) / (
            value[:, 2] + value[:, 3] + EPS
        )
        summaries.extend([spot, perp, spot - perp])
    total_spot = np.log1p(expected[1][:, 0] + expected[1][:, 1])
    total_perp = np.log1p(expected[1][:, 2] + expected[1][:, 3])
    pressure = np.column_stack(
        [*summaries, total_spot, total_perp, total_spot - total_perp]
    ).astype(np.float32)
    return intensity.astype(np.float32), pressure


def base_observations(arrays: dict[str, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """Causal raw measurements and flow features, reset across sampled days."""
    rows = len(arrays["counts"])
    observations = np.zeros((rows, 6), dtype=np.float32)
    raw_features = np.zeros((rows, 12), dtype=np.float32)
    signed_marks = np.column_stack(
        [
            arrays["log_marks"][:, 0] - arrays["log_marks"][:, 1],
            arrays["log_marks"][:, 2] - arrays["log_marks"][:, 3],
        ]
    )
    for section in group_slices(rows):
        spot_price = arrays["price"][section, 0]
        perp_price = arrays["price"][section, 1]
        spot_return = np.zeros(BUCKETS_PER_DAY)
        perp_return = np.zeros(BUCKETS_PER_DAY)
        spot_return[1:] = np.diff(np.log(spot_price))
        perp_return[1:] = np.diff(np.log(perp_price))
        basis = np.log(perp_price / spot_price) * 10_000.0
        marks = signed_marks[section]
        short = np.zeros((BUCKETS_PER_DAY, 2))
        medium = np.zeros((BUCKETS_PER_DAY, 2))
        volatility = np.zeros(BUCKETS_PER_DAY)
        short_decay = math.exp(-5.0 / 60.0)
        medium_decay = math.exp(-5.0 / 300.0)
        vol_decay = math.exp(-5.0 / 300.0)
        for offset in range(BUCKETS_PER_DAY):
            if offset:
                short[offset] = short_decay * short[offset - 1]
                medium[offset] = medium_decay * medium[offset - 1]
                volatility[offset] = vol_decay * volatility[offset - 1]
            short[offset] += marks[offset]
            medium[offset] += marks[offset]
            volatility[offset] += abs(perp_return[offset]) * 10_000.0
        metrics = arrays["metrics"][section]
        oi_change = np.zeros(BUCKETS_PER_DAY)
        valid_oi = np.isfinite(metrics[:, 0]) & (metrics[:, 0] > 0)
        last_oi = None
        for offset in range(BUCKETS_PER_DAY):
            if valid_oi[offset]:
                current = metrics[offset, 0]
                if last_oi is not None and current != last_oi:
                    oi_change[offset] = math.log(current / last_oi) * 10_000.0
                last_oi = current
        crowding = np.log(np.maximum(metrics[:, 4], 1e-6))
        perp_notional = arrays["log_marks"][section, 2:4].sum(axis=1)
        adverse = np.abs(perp_return) * 10_000.0 / np.sqrt(1.0 + perp_notional)
        common_return = 0.5 * (spot_return + perp_return) * 10_000.0
        observations[section] = np.column_stack(
            [
                common_return,
                basis,
                short[:, 0] - short[:, 1],
                adverse,
                crowding,
                volatility,
            ]
        )
        premium = arrays["premium"][section] * 10_000.0
        mark_index = np.log(
            arrays["mark"][section] / arrays["index"][section]
        ) * 10_000.0
        raw_features[section] = np.column_stack(
            [
                short[:, 0],
                short[:, 1],
                short[:, 0] - short[:, 1],
                medium[:, 0],
                medium[:, 1],
                medium[:, 0] - medium[:, 1],
                basis,
                premium,
                mark_index,
                oi_change,
                crowding,
                volatility,
            ]
        )
    return observations, raw_features


def _robust_center_scale(
    values: np.ndarray, mask: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    selected = values[mask]
    center = np.nanmedian(selected, axis=0)
    deviation = np.nanmedian(np.abs(selected - center), axis=0) * 1.4826
    scale = np.where(np.isfinite(deviation) & (deviation > 1e-6), deviation, 1.0)
    return center, scale


def fit_latent(
    observations: np.ndarray,
    hawkes_pressure: np.ndarray,
    train_mask: np.ndarray,
) -> LatentFit:
    combined = observations.copy().astype(np.float64)
    combined[:, 2] = hawkes_pressure[:, 2]
    center, scale = _robust_center_scale(combined, train_mask)
    normalized = np.nan_to_num((combined - center) / scale)
    dimension = combined.shape[1]
    phi = np.zeros(dimension)
    innovation = []
    for column in range(dimension):
        numer = 0.0
        denom = 0.0
        residuals = []
        for section in group_slices(len(normalized)):
            indices = np.arange(section.start + 1, section.stop)
            keep = train_mask[indices] & train_mask[indices - 1]
            current = normalized[indices[keep], column]
            previous = normalized[indices[keep] - 1, column]
            numer += float(previous @ current)
            denom += float(previous @ previous)
        phi[column] = np.clip(numer / max(denom, EPS), 0.80, 0.9995)
        for section in group_slices(len(normalized)):
            indices = np.arange(section.start + 1, section.stop)
            keep = train_mask[indices] & train_mask[indices - 1]
            residuals.extend(
                (
                    normalized[indices[keep], column]
                    - phi[column] * normalized[indices[keep] - 1, column]
                ).tolist()
            )
        innovation.append(np.asarray(residuals))
    q = np.asarray(
        [
            max((np.nanmedian(np.abs(row)) * 1.4826) ** 2, 1e-4)
            for row in innovation
        ]
    )
    q = np.clip(q, 1e-4, 0.5)
    r = np.clip(1.0 - q, 0.25, 2.0)
    preliminary_z, _, standardized = robust_filter(
        combined, center, scale, phi, q, r
    )
    del preliminary_z
    scores = cusum_scores(standardized)
    threshold = float(np.quantile(scores[train_mask], 0.995))
    threshold = max(threshold, 4.0)
    return LatentFit(
        center=center,
        scale=scale,
        phi=phi,
        process_variance=q,
        observation_variance=r,
        cusum_threshold=threshold,
    )


def robust_filter(
    observations: np.ndarray,
    center: np.ndarray,
    scale: np.ndarray,
    phi: np.ndarray,
    process_variance: np.ndarray,
    observation_variance: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    normalized = np.nan_to_num((observations - center) / scale)
    rows = len(normalized)
    dimension = normalized.shape[1]
    filtered = np.zeros((rows, dimension), dtype=np.float32)
    uncertainty = np.zeros((rows, dimension), dtype=np.float32)
    standardized = np.zeros(rows, dtype=np.float32)
    nu = 5.0
    for section in group_slices(rows):
        state = np.zeros(dimension)
        variance = np.ones(dimension)
        for index in range(section.start, section.stop):
            predicted = phi * state
            predicted_variance = phi * phi * variance + process_variance
            residual = normalized[index] - predicted
            total_variance = predicted_variance + observation_variance
            weight = (nu + 1.0) / (
                nu + residual * residual / np.maximum(total_variance, EPS)
            )
            effective_r = observation_variance / np.maximum(weight, 0.05)
            gain = predicted_variance / (predicted_variance + effective_r)
            state = predicted + gain * residual
            variance = np.maximum((1.0 - gain) * predicted_variance, 1e-6)
            filtered[index] = state
            uncertainty[index] = np.sqrt(variance)
            standardized[index] = residual[0] / math.sqrt(total_variance[0])
    return filtered, uncertainty, standardized


def cusum_scores(standardized_residual: np.ndarray) -> np.ndarray:
    scores = np.zeros(len(standardized_residual), dtype=np.float32)
    for section in group_slices(len(scores)):
        positive = 0.0
        negative = 0.0
        for index in range(section.start, section.stop):
            residual = float(standardized_residual[index])
            positive = max(0.0, positive + residual - 0.5)
            negative = max(0.0, negative - residual - 0.5)
            scores[index] = max(positive, negative)
    return scores


def latent_features(
    fit: LatentFit,
    observations: np.ndarray,
    hawkes_pressure: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    combined = observations.copy().astype(np.float64)
    combined[:, 2] = hawkes_pressure[:, 2]
    state, uncertainty, standardized = robust_filter(
        combined,
        fit.center,
        fit.scale,
        fit.phi,
        fit.process_variance,
        fit.observation_variance,
    )
    score = cusum_scores(standardized)
    probability = np.clip(score / fit.cusum_threshold, 0.0, 1.0)
    return state, uncertainty, probability


def robust_ridge(
    x: np.ndarray, y: np.ndarray, *, ridge: float = 8.0
) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """Huber IRLS ridge with train-only robust scaling and dispersion."""
    center, scale = _robust_center_scale(x, np.ones(len(x), dtype=bool))
    normalized = np.nan_to_num((x - center) / scale)
    design = np.column_stack([np.ones(len(x)), normalized])
    weights = np.ones(len(x))
    beta = np.zeros(design.shape[1])
    penalty = np.eye(design.shape[1]) * ridge
    penalty[0, 0] = 0.0
    for _ in range(8):
        weighted = design * np.sqrt(weights[:, None])
        rhs = design.T @ (weights * y)
        beta = np.linalg.solve(weighted.T @ weighted + penalty, rhs)
        residual = y - design @ beta
        sigma = max(float(np.median(np.abs(residual)) * 1.4826), 1.0)
        standardized = np.abs(residual) / (1.5 * sigma)
        weights = np.where(standardized <= 1.0, 1.0, 1.0 / standardized)
    residual = y - design @ beta
    sigma = max(float(np.median(np.abs(residual)) * 1.4826) * 1.25, 1.0)
    return beta, center, scale, sigma


def ridge_predict(
    fit: tuple[np.ndarray, np.ndarray, np.ndarray, float], x: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    beta, center, scale, sigma = fit
    normalized = np.nan_to_num((x - center) / scale)
    design = np.column_stack([np.ones(len(x)), normalized])
    prediction = design @ beta
    dispersion = np.full(len(x), sigma)
    return prediction, dispersion
