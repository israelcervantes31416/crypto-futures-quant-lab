"""Calibrated predictive distributions, and the separation B24 collapsed.

B24 computed one number called ``uncertainty``:

    sigma = 1.2816 * MAD(3 ensemble predictions) + median(RMSE / sqrt(n))

and subtracted it from the point forecast to obtain a "lower bound".  Both terms
are wrong for that purpose.  ``RMSE / sqrt(n)`` with n = 300,000 is the standard
error of an *unconditional mean* and is numerically ~0; the ensemble MAD measures
disagreement between three calibration windows, not the spread of a future
return.  The resulting "lower bound" was the point forecast, so the admissibility
test had no statistical content.

Two different objects are needed and are kept separate here:

* **Estimation uncertainty** ``se_mu(x)``: how badly we may have mis-estimated the
  *conditional mean*.  Used for admissibility.  Estimated with a time-block
  cluster-robust sandwich covariance, which absorbs both the serial dependence of
  overlapping horizons and the cross-sectional dependence of 40 symbols observed
  at the same timestamp.
* **Predictive dispersion** ``sigma(x)`` plus an empirical law of standardised
  residuals.  Used for probabilities, stop risk, CVaR and sizing.  Calibrated by
  split conformal on an inner window the fit never saw.

A quantile of the outcome distribution is not a confidence bound on the mean, and
using one where the other belongs is what made B24's gate vacuous.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

SCALE_FEATURE_NAMES = (
    "log_rv_daily",
    "log_rv_weekly",
    "log_rv_monthly",
    "ewma_vol_24h",
)


class B25DistributionError(RuntimeError):
    pass


# --------------------------------------------------------------------------
# Conditional mean with block cluster-robust estimation uncertainty
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class MeanModel:
    names: tuple[str, ...]
    centre: np.ndarray
    scale: np.ndarray
    winsor_low: np.ndarray
    winsor_high: np.ndarray
    coefficients: np.ndarray
    intercept: float
    covariance: np.ndarray
    residual_scale: float
    samples: int
    clusters: int
    ridge: float

    def design(self, matrix: np.ndarray) -> np.ndarray:
        clipped = np.clip(matrix, self.winsor_low, self.winsor_high)
        return (clipped - self.centre) / self.scale

    def mean(self, matrix: np.ndarray) -> np.ndarray:
        return self.design(matrix) @ self.coefficients + self.intercept

    def mean_standard_error(self, matrix: np.ndarray) -> np.ndarray:
        """sqrt(x' V x) with V the cluster-robust covariance of the coefficients."""
        z = self.design(matrix)
        quadratic = np.einsum("ij,jk,ik->i", z, self.covariance, z)
        return np.sqrt(np.maximum(quadratic, 0.0))


def fit_mean_model(
    matrix: np.ndarray,
    target: np.ndarray,
    cluster: np.ndarray,
    *,
    names: tuple[str, ...],
    ridge: float,
    minimum_samples: int = 20_000,
    minimum_clusters: int = 40,
) -> MeanModel:
    valid = np.isfinite(matrix).all(axis=1) & np.isfinite(target) & np.isfinite(cluster)
    x = matrix[valid].astype(np.float64)
    y = target[valid].astype(np.float64)
    groups = cluster[valid].astype(np.int64)
    if x.shape[0] < minimum_samples:
        raise B25DistributionError(f"insufficient samples: {x.shape[0]}")
    unique = np.unique(groups)
    if unique.size < minimum_clusters:
        raise B25DistributionError(f"insufficient time clusters: {unique.size}")

    winsor_low = np.quantile(x, 0.005, axis=0)
    winsor_high = np.quantile(x, 0.995, axis=0)
    x = np.clip(x, winsor_low, winsor_high)
    centre = x.mean(axis=0)
    scale = x.std(axis=0)
    scale = np.where(scale > 1e-12, scale, 1.0)
    z = (x - centre) / scale

    # The target is winsorised only in the extreme tails: a 20-sigma print is a
    # real event for a perpetual, but it must not choose the coefficients.
    low, high = np.quantile(y, [0.001, 0.999])
    y = np.clip(y, low, high)
    intercept = float(y.mean())
    centred = y - intercept

    gram = z.T @ z
    regulariser = np.eye(z.shape[1]) * float(ridge)
    inverse = np.linalg.inv(gram + regulariser)
    coefficients = inverse @ (z.T @ centred)
    residual = centred - z @ coefficients

    # Cluster-robust meat: sum of outer products of per-cluster score vectors.
    order = np.argsort(groups, kind="stable")
    sorted_groups = groups[order]
    boundaries = np.flatnonzero(np.diff(sorted_groups)) + 1
    score = z[order] * residual[order][:, None]
    cumulative = np.vstack(
        [np.zeros((1, score.shape[1])), np.cumsum(score, axis=0)]
    )
    edges = np.concatenate([[0], boundaries, [score.shape[0]]])
    block_scores = cumulative[edges[1:]] - cumulative[edges[:-1]]
    meat = block_scores.T @ block_scores
    clusters = int(edges.size - 1)
    correction = clusters / max(clusters - 1, 1)
    covariance = inverse @ meat @ inverse * correction

    return MeanModel(
        names=names,
        centre=centre,
        scale=scale,
        winsor_low=winsor_low,
        winsor_high=winsor_high,
        coefficients=coefficients,
        intercept=intercept,
        covariance=covariance,
        residual_scale=float(np.std(residual)),
        samples=int(x.shape[0]),
        clusters=clusters,
        ridge=float(ridge),
    )


# --------------------------------------------------------------------------
# Conditional scale (HAR-style multiplicative variance of the forecast error)
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class ScaleModel:
    kind: str
    coefficients: np.ndarray
    intercept: float
    correction: float
    samples: int

    def sigma(self, matrix: np.ndarray) -> np.ndarray:
        log_variance = matrix @ self.coefficients + self.intercept
        return np.exp(0.5 * np.clip(log_variance + self.correction, -60.0, 6.0))


def fit_scale_model(
    scale_design: np.ndarray,
    residual: np.ndarray,
    *,
    kind: str,
    ridge: float = 5.0,
) -> ScaleModel:
    """log(residual^2) regressed on log volatility state: a conditional scale."""
    with np.errstate(divide="ignore", invalid="ignore"):
        target = np.log(np.maximum(residual * residual, 1e-24))
    valid = np.isfinite(scale_design).all(axis=1) & np.isfinite(target)
    x = scale_design[valid].astype(np.float64)
    y = target[valid].astype(np.float64)
    if x.shape[0] < 5_000:
        raise B25DistributionError(f"insufficient scale samples: {x.shape[0]}")
    means = x.mean(axis=0)
    centred = x - means
    intercept = float(y.mean())
    gram = centred.T @ centred + np.eye(x.shape[1]) * float(ridge)
    coefficients = np.linalg.solve(gram, centred.T @ (y - intercept))
    fitted = centred @ coefficients + intercept

    # Regressing log(e^2) estimates log(sigma^2) + E[log z^2], and for a standard
    # normal z that offset is -1.27, so exp(0.5 * fit) would understate sigma by
    # about 47%.  Rather than assume normality, the correction is set so that the
    # standardised residuals have unit variance by construction -- which is exactly
    # the property the conformal law downstream depends on.
    raw_sigma = np.exp(0.5 * np.clip(fitted, -60.0, 6.0))
    with np.errstate(invalid="ignore", divide="ignore"):
        standardised = residual[valid] / np.where(raw_sigma > 1e-18, raw_sigma, np.nan)
    usable = standardised[np.isfinite(standardised)]
    if usable.size < 1_000:
        raise B25DistributionError("insufficient residuals to calibrate the scale")
    factor = float(np.std(usable))
    correction = 2.0 * float(np.log(max(factor, 1e-12)))
    return ScaleModel(
        kind=kind,
        coefficients=coefficients,
        intercept=float(intercept - means @ coefficients),
        correction=correction,
        samples=int(x.shape[0]),
    )


class ConstantScaleModel(ScaleModel):
    """Baseline scale: one number.  The HAR scale model must beat this."""


def constant_scale(residual: np.ndarray, width: int) -> ScaleModel:
    finite = residual[np.isfinite(residual)]
    if finite.size < 1_000:
        raise B25DistributionError("insufficient residuals for constant scale")
    value = float(np.std(finite))
    return ScaleModel(
        kind="CONSTANT",
        coefficients=np.zeros(width),
        intercept=float(2.0 * np.log(max(value, 1e-12))),
        correction=0.0,
        samples=int(finite.size),
    )


# --------------------------------------------------------------------------
# Empirical law of standardised residuals, calibrated by split conformal
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class ResidualLaw:
    """Sorted standardised residuals from a window the fit never saw."""

    sorted_values: np.ndarray
    samples: int
    source: str

    @classmethod
    def from_residuals(
        cls, residual: np.ndarray, sigma: np.ndarray, *, source: str
    ) -> "ResidualLaw":
        with np.errstate(invalid="ignore", divide="ignore"):
            standardised = residual / np.where(sigma > 1e-15, sigma, np.nan)
        finite = standardised[np.isfinite(standardised)]
        if finite.size < 2_000:
            raise B25DistributionError(
                f"insufficient conformal calibration sample: {finite.size}"
            )
        return cls(np.sort(finite), int(finite.size), source)

    def quantile(self, probability: float | np.ndarray) -> np.ndarray:
        return np.quantile(self.sorted_values, probability)

    def cdf(self, value: np.ndarray) -> np.ndarray:
        position = np.searchsorted(self.sorted_values, value, side="right")
        return position / float(self.samples)

    def expected_shortfall(self, probability: float) -> float:
        cut = max(1, int(np.floor(self.samples * probability)))
        return float(np.mean(self.sorted_values[:cut]))

    def summary(self) -> dict:
        return {
            "samples": self.samples,
            "source": self.source,
            "mean": float(np.mean(self.sorted_values)),
            "std": float(np.std(self.sorted_values)),
            "skew": float(
                np.mean((self.sorted_values - np.mean(self.sorted_values)) ** 3)
                / max(np.std(self.sorted_values) ** 3, 1e-18)
            ),
            "q05": float(np.quantile(self.sorted_values, 0.05)),
            "q50": float(np.quantile(self.sorted_values, 0.50)),
            "q95": float(np.quantile(self.sorted_values, 0.95)),
        }


@dataclass(frozen=True)
class PredictiveDistribution:
    """Location-scale predictive law with separated estimation uncertainty."""

    mu: np.ndarray
    sigma: np.ndarray
    se_mu: np.ndarray
    law: ResidualLaw

    def lower_confidence_mean(self, z: float) -> np.ndarray:
        """One-sided lower confidence bound on the *conditional mean*."""
        return self.mu - z * self.se_mu

    def probability_above(self, threshold: np.ndarray) -> np.ndarray:
        with np.errstate(invalid="ignore", divide="ignore"):
            standardised = (threshold - self.mu) / np.where(
                self.sigma > 1e-15, self.sigma, np.nan
            )
        return 1.0 - self.law.cdf(standardised)

    def quantile(self, probability: float) -> np.ndarray:
        return self.mu + self.sigma * float(self.law.quantile(probability))

    def expected_shortfall(self, probability: float) -> np.ndarray:
        return self.mu + self.sigma * self.law.expected_shortfall(probability)

    def shrunk_mean(self) -> np.ndarray:
        """Empirical-Bayes shrinkage toward zero by the signal-to-noise ratio."""
        signal = self.mu * self.mu
        noise = self.se_mu * self.se_mu
        with np.errstate(invalid="ignore", divide="ignore"):
            weight = signal / np.maximum(signal + noise, 1e-30)
        return self.mu * weight


def week_clusters(opens: np.ndarray, rows: np.ndarray, columns: int) -> np.ndarray:
    """Calendar-week cluster id repeated across symbols.

    Clustering on time (not on symbol) is deliberate: at a given timestamp all 40
    perpetuals share the market factor, and overlapping 23-hour labels share
    outcomes.  A time cluster absorbs both.
    """
    week = (np.asarray(opens)[rows] // (7 * 86_400_000)).astype(np.int64)
    return np.repeat(week, columns)
