"""OOF-only, regime-aware mixture-of-experts router."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class RouterFit:
    expert_weights: np.ndarray
    horizon_weights: np.ndarray
    expert_scores: np.ndarray
    horizon_scores: np.ndarray
    diagnostics: dict


def _softmax(values: np.ndarray, axis: int = -1) -> np.ndarray:
    finite = np.isfinite(values)
    maximum = np.max(np.where(finite, values, -np.inf), axis=axis, keepdims=True)
    safe_maximum = np.where(np.isfinite(maximum), maximum, 0.0)
    shifted = np.where(finite, values - safe_maximum, -np.inf)
    output = np.exp(np.clip(shifted, -50.0, 50.0))
    output = np.where(finite, output, 0.0)
    total = output.sum(axis=axis, keepdims=True)
    return np.divide(
        output,
        total,
        out=np.zeros_like(output),
        where=total > 0.0,
    )


def _shrunk_weights(raw: np.ndarray, valid: np.ndarray, shrinkage: float) -> np.ndarray:
    count = valid.sum(axis=-1, keepdims=True)
    uniform = np.divide(
        valid,
        count,
        out=np.zeros_like(raw),
        where=count > 0,
    )
    out = (1.0 - shrinkage) * raw + shrinkage * uniform
    total = out.sum(axis=-1, keepdims=True)
    return np.divide(out, total, out=np.zeros_like(out), where=total > 0)


def fit_router(
    *,
    predictions: np.ndarray,
    outcomes: np.ndarray,
    costs: np.ndarray,
    regime_probabilities: np.ndarray,
    compatibility: np.ndarray,
    minimum_effective_samples: float = 200.0,
    temperature: float = 1.5,
    shrinkage_to_uniform: float = 0.20,
) -> RouterFit:
    """Fit router weights on an inner OOF window.

    Parameters
    ----------
    predictions
        ``(horizons, experts, observations)`` OOF expected returns.
    outcomes
        ``(horizons, observations)`` realized open-to-open returns.
    costs
        ``(observations,)`` executable round-trip cost.
    regime_probabilities
        ``(observations, regimes)`` causal regime posterior.
    compatibility
        ``(regimes, experts)`` structural prior in [0,1].
    """
    predictions = np.asarray(predictions, dtype=np.float64)
    outcomes = np.asarray(outcomes, dtype=np.float64)
    costs = np.asarray(costs, dtype=np.float64)
    regimes = np.asarray(regime_probabilities, dtype=np.float64)
    compatibility = np.asarray(compatibility, dtype=np.float64)
    if predictions.ndim != 3:
        raise ValueError("predictions must be (horizons, experts, observations)")
    horizons, experts, observations = predictions.shape
    if outcomes.shape != (horizons, observations):
        raise ValueError("outcomes shape mismatch")
    if costs.shape != (observations,):
        raise ValueError("cost shape mismatch")
    if regimes.shape[0] != observations or compatibility.shape != (
        regimes.shape[1],
        experts,
    ):
        raise ValueError("router regime/compatibility shape mismatch")
    if np.max(np.abs(regimes.sum(axis=1) - 1.0)) > 1e-5:
        raise ValueError("regime probabilities must sum to one")

    state_count = regimes.shape[1]
    scores = np.full((state_count, horizons, experts), -np.inf)
    effective = np.zeros_like(scores)
    for state in range(state_count):
        state_weight = regimes[:, state]
        for horizon in range(horizons):
            outcome = outcomes[horizon]
            for expert in range(experts):
                forecast = predictions[horizon, expert]
                usable = (
                    np.isfinite(forecast)
                    & np.isfinite(outcome)
                    & np.isfinite(costs)
                )
                weight = np.where(usable, state_weight, 0.0)
                n_eff = float(
                    weight.sum() ** 2 / max(float(np.square(weight).sum()), 1e-12)
                )
                effective[state, horizon, expert] = n_eff
                if (
                    n_eff < minimum_effective_samples
                    or compatibility[state, expert] <= 0.0
                ):
                    continue
                realised = np.sign(forecast[usable]) * outcome[usable] - costs[usable]
                w = weight[usable]
                total = float(w.sum())
                mean = float(np.sum(w * realised) / max(total, 1e-12))
                variance = float(
                    np.sum(w * np.square(realised - mean)) / max(total, 1e-12)
                )
                information = mean / max(np.sqrt(variance / n_eff), 1e-8)
                direction = np.sign(forecast[usable])
                hit = float(
                    np.sum(w * (direction == np.sign(outcome[usable]))) / max(total, 1e-12)
                )
                scores[state, horizon, expert] = (
                    np.clip(information, -5.0, 5.0)
                    + 0.5 * np.clip((hit - 0.5) / 0.05, -2.0, 2.0)
                    + np.log(max(compatibility[state, expert], 1e-6))
                )

    raw_expert = _softmax(scores / max(temperature, 1e-6), axis=-1)
    valid_expert = np.isfinite(scores).astype(np.float64)
    expert_weights = _shrunk_weights(
        raw_expert, valid_expert, shrinkage_to_uniform
    )

    horizon_scores = np.full((state_count, horizons), -np.inf)
    for state in range(state_count):
        state_weight = regimes[:, state]
        for horizon in range(horizons):
            weights = expert_weights[state, horizon]
            prediction = np.nansum(
                predictions[horizon] * weights[:, None], axis=0
            )
            available = np.isfinite(predictions[horizon])
            mass = np.sum(available * weights[:, None], axis=0)
            prediction = np.divide(
                prediction,
                mass,
                out=np.full(observations, np.nan),
                where=mass > 0.0,
            )
            usable = (
                np.isfinite(prediction)
                & np.isfinite(outcomes[horizon])
                & np.isfinite(costs)
            )
            w = np.where(usable, state_weight, 0.0)
            n_eff = float(w.sum() ** 2 / max(float(np.square(w).sum()), 1e-12))
            if n_eff < minimum_effective_samples:
                continue
            realised = (
                np.sign(prediction[usable]) * outcomes[horizon, usable]
                - costs[usable]
            )
            wu = w[usable]
            mean = float(np.sum(wu * realised) / max(float(wu.sum()), 1e-12))
            variance = float(
                np.sum(wu * np.square(realised - mean))
                / max(float(wu.sum()), 1e-12)
            )
            horizon_scores[state, horizon] = np.clip(
                mean / max(np.sqrt(variance / n_eff), 1e-8), -5.0, 5.0
            )
    raw_horizon = _softmax(
        horizon_scores / max(temperature, 1e-6), axis=-1
    )
    valid_horizon = np.isfinite(horizon_scores).astype(np.float64)
    horizon_weights = _shrunk_weights(
        raw_horizon, valid_horizon, shrinkage_to_uniform
    )
    diagnostics = {
        "fit_source": "INNER_VALIDATION_OOF_ONLY",
        "in_sample_stacking": False,
        "minimum_effective_samples": minimum_effective_samples,
        "temperature": temperature,
        "shrinkage_to_uniform": shrinkage_to_uniform,
        "entropy_regularization": True,
        "expert_weight_sum_error": float(
            np.max(
                np.abs(
                    expert_weights.sum(axis=-1)
                    - (expert_weights.sum(axis=-1) > 0.0)
                )
            )
        ),
        "horizon_weight_sum_error": float(
            np.max(
                np.abs(
                    horizon_weights.sum(axis=-1)
                    - (horizon_weights.sum(axis=-1) > 0.0)
                )
            )
        ),
        "effective_samples": effective.tolist(),
    }
    return RouterFit(
        expert_weights=expert_weights,
        horizon_weights=horizon_weights,
        expert_scores=scores,
        horizon_scores=horizon_scores,
        diagnostics=diagnostics,
    )


def apply_router(
    *,
    mu: np.ndarray,
    se_mu: np.ndarray,
    sigma: np.ndarray,
    regime_probabilities: np.ndarray,
    fit: RouterFit,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, dict]:
    """Apply frozen state weights to evaluation forecasts.

    Returns a single action-value distribution plus per-observation effective
    horizon weights.  Both experts and all horizons remain present; no horizon
    is selected once per fold.
    """
    mu = np.asarray(mu, dtype=np.float64)
    se_mu = np.asarray(se_mu, dtype=np.float64)
    sigma = np.asarray(sigma, dtype=np.float64)
    regimes = np.asarray(regime_probabilities, dtype=np.float64)
    if mu.shape != se_mu.shape or mu.shape != sigma.shape or mu.ndim != 3:
        raise ValueError("forecast arrays must match (horizons, experts, observations)")
    horizons, experts, observations = mu.shape
    if regimes.shape[0] != observations:
        raise ValueError("router application observation mismatch")
    state_expert = np.einsum(
        "nr,rhe->nhe", regimes, fit.expert_weights, optimize=True
    )
    state_horizon = regimes @ fit.horizon_weights

    combined_mu = np.full((horizons, observations), np.nan)
    combined_se = np.full_like(combined_mu, np.nan)
    combined_sigma = np.full_like(combined_mu, np.nan)
    for horizon in range(horizons):
        weights = state_expert[:, horizon, :].T
        valid = np.isfinite(mu[horizon])
        effective = weights * valid
        mass = effective.sum(axis=0)
        normalized = np.divide(
            effective,
            mass,
            out=np.zeros_like(effective),
            where=mass > 0.0,
        )
        mean = np.nansum(normalized * mu[horizon], axis=0)
        se_variance = np.nansum(
            np.square(normalized) * np.square(se_mu[horizon]), axis=0
        )
        predictive_second = np.nansum(
            normalized
            * (
                np.square(sigma[horizon])
                + np.square(mu[horizon])
            ),
            axis=0,
        )
        combined_mu[horizon] = np.where(mass > 0.0, mean, np.nan)
        combined_se[horizon] = np.where(
            mass > 0.0,
            np.sqrt(np.maximum(se_variance, 0.0)),
            np.nan,
        )
        combined_sigma[horizon] = np.where(
            mass > 0.0,
            np.sqrt(np.maximum(predictive_second - mean * mean, 1e-12)),
            np.nan,
        )

    valid_horizon = np.isfinite(combined_mu)
    horizon_mass = state_horizon.T * valid_horizon
    total = horizon_mass.sum(axis=0)
    horizon_weight = np.divide(
        horizon_mass,
        total,
        out=np.zeros_like(horizon_mass),
        where=total > 0.0,
    )
    final_mu = np.nansum(horizon_weight * combined_mu, axis=0)
    final_se = np.sqrt(
        np.maximum(
            np.nansum(np.square(horizon_weight) * np.square(combined_se), axis=0),
            0.0,
        )
    )
    predictive_second = np.nansum(
        horizon_weight
        * (np.square(combined_sigma) + np.square(combined_mu)),
        axis=0,
    )
    final_sigma = np.sqrt(
        np.maximum(predictive_second - final_mu * final_mu, 1e-12)
    )
    final_mu[total <= 0.0] = np.nan
    final_se[total <= 0.0] = np.nan
    final_sigma[total <= 0.0] = np.nan
    diagnostics = {
        "expert_weights_are_state_conditional": True,
        "horizon_weights_are_state_conditional": True,
        "all_horizons_jointly_combined": True,
        "zero_future_performance_inputs": True,
    }
    return final_mu, final_se, final_sigma, horizon_weight, diagnostics
