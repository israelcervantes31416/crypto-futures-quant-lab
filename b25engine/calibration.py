"""Calibration diagnostics.  An uncalibrated probability cannot size a position."""
from __future__ import annotations

import numpy as np


def coverage(
    outcome: np.ndarray, lower: np.ndarray, upper: np.ndarray
) -> dict:
    valid = np.isfinite(outcome) & np.isfinite(lower) & np.isfinite(upper)
    if not valid.any():
        return {"samples": 0, "coverage": None, "mean_width": None}
    inside = (outcome[valid] >= lower[valid]) & (outcome[valid] <= upper[valid])
    return {
        "samples": int(valid.sum()),
        "coverage": float(inside.mean()),
        "mean_width": float(np.mean(upper[valid] - lower[valid])),
    }


def pinball_loss(
    outcome: np.ndarray, prediction: np.ndarray, tau: float
) -> float:
    valid = np.isfinite(outcome) & np.isfinite(prediction)
    if not valid.any():
        return float("nan")
    error = outcome[valid] - prediction[valid]
    return float(np.mean(np.maximum(tau * error, (tau - 1.0) * error)))


def brier_score(probability: np.ndarray, event: np.ndarray) -> float:
    valid = np.isfinite(probability) & np.isfinite(event)
    if not valid.any():
        return float("nan")
    return float(np.mean((probability[valid] - event[valid]) ** 2))


def log_score(probability: np.ndarray, event: np.ndarray) -> float:
    valid = np.isfinite(probability) & np.isfinite(event)
    if not valid.any():
        return float("nan")
    clipped = np.clip(probability[valid], 1e-6, 1.0 - 1e-6)
    outcome = event[valid]
    return float(
        -np.mean(outcome * np.log(clipped) + (1.0 - outcome) * np.log(1.0 - clipped))
    )


def reliability_table(
    probability: np.ndarray, event: np.ndarray, *, bins: int = 10
) -> list[dict]:
    valid = np.isfinite(probability) & np.isfinite(event)
    p = probability[valid]
    y = event[valid]
    if p.size == 0:
        return []
    edges = np.linspace(0.0, 1.0, bins + 1)
    slot = np.clip(np.digitize(p, edges[1:-1]), 0, bins - 1)
    table = []
    for index in range(bins):
        mask = slot == index
        if not mask.any():
            continue
        table.append(
            {
                "bin": [float(edges[index]), float(edges[index + 1])],
                "count": int(mask.sum()),
                "mean_predicted": float(p[mask].mean()),
                "observed_frequency": float(y[mask].mean()),
            }
        )
    return table


def expected_calibration_error(
    probability: np.ndarray, event: np.ndarray, *, bins: int = 10
) -> float:
    table = reliability_table(probability, event, bins=bins)
    total = sum(row["count"] for row in table)
    if not total:
        return float("nan")
    return float(
        sum(
            row["count"]
            / total
            * abs(row["mean_predicted"] - row["observed_frequency"])
            for row in table
        )
    )


def calibration_report(
    *,
    outcome: np.ndarray,
    distribution,
    threshold: np.ndarray,
    quantiles: tuple[float, ...] = (0.05, 0.25, 0.50, 0.75, 0.95),
) -> dict:
    """Full battery for one predictive distribution against realised outcomes."""
    report: dict = {"quantile_coverage": {}, "pinball": {}}
    for tau in quantiles:
        prediction = distribution.quantile(tau)
        valid = np.isfinite(outcome) & np.isfinite(prediction)
        report["quantile_coverage"][f"{tau:.2f}"] = (
            float(np.mean(outcome[valid] <= prediction[valid]))
            if valid.any()
            else None
        )
        report["pinball"][f"{tau:.2f}"] = pinball_loss(outcome, prediction, tau)
    central = coverage(
        outcome, distribution.quantile(0.05), distribution.quantile(0.95)
    )
    report["central_90_coverage"] = central
    probability = distribution.probability_above(threshold)
    event = (outcome > threshold).astype(np.float64)
    event[~np.isfinite(outcome)] = np.nan
    report["brier"] = brier_score(probability, event)
    report["log_score"] = log_score(probability, event)
    report["expected_calibration_error"] = expected_calibration_error(
        probability, event
    )
    report["reliability"] = reliability_table(probability, event)
    valid = np.isfinite(outcome) & np.isfinite(distribution.mu)
    report["mean_forecast_bias"] = (
        float(np.mean(distribution.mu[valid] - outcome[valid]))
        if valid.any()
        else None
    )
    report["mean_absolute_error"] = (
        float(np.mean(np.abs(distribution.mu[valid] - outcome[valid])))
        if valid.any()
        else None
    )
    if valid.sum() > 2:
        report["information_coefficient"] = float(
            np.corrcoef(distribution.mu[valid], outcome[valid])[0, 1]
        )
    else:
        report["information_coefficient"] = None
    report["mean_se_mu"] = (
        float(np.nanmean(distribution.se_mu)) if distribution.se_mu.size else None
    )
    report["mean_sigma"] = (
        float(np.nanmean(distribution.sigma)) if distribution.sigma.size else None
    )
    return report
