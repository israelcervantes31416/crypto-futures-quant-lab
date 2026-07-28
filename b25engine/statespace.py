"""Switching dynamic linear model for the market factor and the idiosyncratic state.

B24's "dynamic factor" candidate was a 30-day rolling OLS beta.  A rolling
regression has no state equation, no state uncertainty, and reacts to a break by
averaging over it for a full window.  This module is an actual state-space model:

    observation:  r_it = b1_it * r_btc,t + b2_it * r_eth,t + v_it
    state:        b_it = b_i,t-1 + w_it,          w ~ N(0, Q)
    variance:     v_it ~ N(0, V_it * m_{s_t}),    s_t in {CALM, TURBULENT}

filtered online with a collapsed Markov-switching observation variance, an
adaptive EWMA estimate of ``V``, and a second local-level DLM on the innovation
that yields an idiosyncratic drift with its own posterior variance.

Everything is strictly causal: the value written at bar ``t`` uses the state
predicted from bars ``< t`` and the observation at ``t``, and every quantity a
feature consumes is the *prediction* formed before ``t`` is seen.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class SwitchingDLMConfig:
    #: Random-walk variance of the factor loadings, per 15-minute bar.
    beta_process_variance: float = 2.5e-7
    #: Random-walk variance of the idiosyncratic drift.
    drift_process_variance: float = 1.0e-11
    #: Half-life of the adaptive observation-variance estimate, in bars.
    observation_variance_half_life: int = 96 * 7
    #: Variance multiplier of the turbulent state.
    turbulent_variance_multiple: float = 9.0
    #: Persistence of each regime under the 2-state Markov chain.
    regime_persistence: float = 0.995
    initial_beta_variance: float = 0.25
    initial_observation_variance: float = 1.0e-5
    minimum_observation_variance: float = 1.0e-9
    maximum_absolute_beta: float = 4.0


@dataclass(frozen=True)
class StateEstimates:
    """All arrays are (bars, symbols) and causal at their own bar."""

    beta_btc: np.ndarray
    beta_eth: np.ndarray
    beta_state_uncertainty: np.ndarray
    factor_explained_return: np.ndarray
    idiosyncratic_innovation: np.ndarray
    idiosyncratic_drift: np.ndarray
    idiosyncratic_drift_uncertainty: np.ndarray
    innovation_z: np.ndarray
    observation_volatility: np.ndarray
    turbulent_posterior: np.ndarray


def _log_normal_density(error: np.ndarray, variance: np.ndarray) -> np.ndarray:
    return -0.5 * (np.log(2.0 * np.pi * variance) + error * error / variance)


def run_switching_dlm(
    returns: np.ndarray,
    factor_returns: np.ndarray,
    *,
    config: SwitchingDLMConfig = SwitchingDLMConfig(),
) -> StateEstimates:
    """Filter every symbol jointly against a common two-column factor.

    ``returns`` is (bars, symbols) of 15-minute log returns; ``factor_returns`` is
    (bars, 2), the BTC and ETH log returns.  Bars where a symbol is unobserved only
    advance the state equation, which correctly inflates its uncertainty instead of
    pretending the gap did not happen.
    """
    bars, symbols = returns.shape
    if factor_returns.shape != (bars, 2):
        raise ValueError("factor_returns must be (bars, 2)")

    alpha = 1.0 - np.exp(np.log(0.5) / float(config.observation_variance_half_life))
    persistence = float(config.regime_persistence)
    transition = np.array(
        [[persistence, 1.0 - persistence], [1.0 - persistence, persistence]]
    )
    multiples = np.array([1.0, float(config.turbulent_variance_multiple)])

    b1 = np.zeros(symbols)
    b2 = np.zeros(symbols)
    p11 = np.full(symbols, config.initial_beta_variance)
    p12 = np.zeros(symbols)
    p22 = np.full(symbols, config.initial_beta_variance)
    variance = np.full(symbols, config.initial_observation_variance)
    drift = np.zeros(symbols)
    drift_variance = np.full(symbols, 1.0e-8)
    regime = np.tile(np.array([0.5, 0.5]), (symbols, 1))
    started = np.zeros(symbols, dtype=bool)

    out_beta_btc = np.full((bars, symbols), np.nan)
    out_beta_eth = np.full((bars, symbols), np.nan)
    out_uncertainty = np.full((bars, symbols), np.nan)
    out_explained = np.full((bars, symbols), np.nan)
    out_innovation = np.full((bars, symbols), np.nan)
    out_drift = np.full((bars, symbols), np.nan)
    out_drift_uncertainty = np.full((bars, symbols), np.nan)
    out_innovation_z = np.full((bars, symbols), np.nan)
    out_volatility = np.full((bars, symbols), np.nan)
    out_turbulent = np.full((bars, symbols), np.nan)

    limit = float(config.maximum_absolute_beta)

    for index in range(bars):
        f1 = factor_returns[index, 0]
        f2 = factor_returns[index, 1]
        factor_ok = np.isfinite(f1) and np.isfinite(f2)

        # --- state equation: always advances, observed or not ----------------
        p11 += config.beta_process_variance
        p22 += config.beta_process_variance
        drift_variance += config.drift_process_variance
        regime = regime @ transition

        # --- what we believed *before* seeing bar t (this is the feature) ----
        out_beta_btc[index] = np.where(started, b1, np.nan)
        out_beta_eth[index] = np.where(started, b2, np.nan)
        out_uncertainty[index] = np.where(started, p11 + p22, np.nan)
        out_drift[index] = np.where(started, drift, np.nan)
        out_drift_uncertainty[index] = np.where(started, drift_variance, np.nan)
        out_volatility[index] = np.where(started, np.sqrt(variance), np.nan)
        out_turbulent[index] = np.where(started, regime[:, 1], np.nan)

        row = returns[index]
        observed = np.isfinite(row)
        if not factor_ok:
            continue
        active = observed
        if not active.any():
            continue

        predicted = b1 * f1 + b2 * f2
        error = np.where(active, row - predicted, 0.0)
        fp1 = p11 * f1 + p12 * f2
        fp2 = p12 * f1 + p22 * f2
        signal_variance = f1 * fp1 + f2 * fp2

        base = np.maximum(variance, config.minimum_observation_variance)
        state_variance = signal_variance[:, None] + base[:, None] * multiples[None, :]
        log_density = _log_normal_density(error[:, None], state_variance)
        weights = regime * np.exp(log_density - log_density.max(axis=1, keepdims=True))
        total = weights.sum(axis=1, keepdims=True)
        posterior = np.where(total > 0, weights / np.maximum(total, 1e-300), regime)
        regime = np.where(active[:, None], posterior, regime)

        effective = base * (posterior * multiples[None, :]).sum(axis=1)
        innovation_variance = signal_variance + effective
        innovation_variance = np.maximum(innovation_variance, 1e-18)

        gain1 = np.where(active, fp1 / innovation_variance, 0.0)
        gain2 = np.where(active, fp2 / innovation_variance, 0.0)
        b1 = np.clip(b1 + gain1 * error, -limit, limit)
        b2 = np.clip(b2 + gain2 * error, -limit, limit)
        p11 = np.where(active, p11 - gain1 * fp1, p11)
        p12 = np.where(active, p12 - gain1 * fp2, p12)
        p22 = np.where(active, p22 - gain2 * fp2, p22)
        p11 = np.maximum(p11, 1e-12)
        p22 = np.maximum(p22, 1e-12)

        variance = np.where(
            active,
            np.maximum(
                (1.0 - alpha) * variance + alpha * error * error,
                config.minimum_observation_variance,
            ),
            variance,
        )

        # --- local-level DLM on the idiosyncratic surprise -------------------
        drift_signal = drift_variance + effective
        drift_gain = np.where(active, drift_variance / np.maximum(drift_signal, 1e-18), 0.0)
        drift = drift + drift_gain * (error - drift)
        drift_variance = np.where(
            active, np.maximum(drift_variance - drift_gain * drift_variance, 1e-16),
            drift_variance,
        )

        out_explained[index] = np.where(active, predicted, np.nan)
        out_innovation[index] = np.where(active, error, np.nan)
        out_innovation_z[index] = np.where(
            active, error / np.sqrt(innovation_variance), np.nan
        )
        started |= active

    return StateEstimates(
        beta_btc=out_beta_btc,
        beta_eth=out_beta_eth,
        beta_state_uncertainty=out_uncertainty,
        factor_explained_return=out_explained,
        idiosyncratic_innovation=out_innovation,
        idiosyncratic_drift=out_drift,
        idiosyncratic_drift_uncertainty=out_drift_uncertainty,
        innovation_z=out_innovation_z,
        observation_volatility=out_volatility,
        turbulent_posterior=out_turbulent,
    )


def state_contract(config: SwitchingDLMConfig) -> dict:
    return {
        "model": "switching dynamic linear model (Kalman) on BTC/ETH factors",
        "state": ["beta_btc", "beta_eth"],
        "state_equation": "random walk",
        "observation_variance": "adaptive EWMA with 2-state Markov switching",
        "collapsed_switching": True,
        "secondary_model": "local-level DLM on the idiosyncratic innovation",
        "rolling_ols_used": False,
        "beta_process_variance": config.beta_process_variance,
        "drift_process_variance": config.drift_process_variance,
        "observation_variance_half_life_bars":
            config.observation_variance_half_life,
        "turbulent_variance_multiple": config.turbulent_variance_multiple,
        "regime_persistence": config.regime_persistence,
        "causality": "value at bar t is the prediction formed before t is observed",
    }
